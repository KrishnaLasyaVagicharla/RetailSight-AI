"""HuggingFace Sentence-Transformers + FAISS persistent RAG retrieval pipeline with honest NumPy/TF-IDF fallback."""
from __future__ import annotations
import importlib.util
import json
from pathlib import Path
import time
from typing import Any
import numpy as np
from sqlalchemy.orm import Session
from app.database.config import settings
from app.models.models import (
    Alert,
    ExpiryRecord,
    Inventory,
    PriceVerificationRecord,
    Product,
    RestockingTask,
    Shelf,
    ShelfInspection,
    Store,
)
from app.monitoring.metrics import (
    RAG_INDEX_CHUNKS_GAUGE,
    record_rag_failure,
    record_rag_retrieval,
)

_embedder = None
_embedder_attempted = False
_embedder_error: str | None = None
_faiss_index = None
_faiss_chunks: list[dict[str, Any]] = []
_tfidf_vocab: dict[str, int] = {}
_tfidf_idf: np.ndarray | None = None
_tfidf_matrix: np.ndarray | None = None

_STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "has", "he",
    "in", "is", "it", "its", "of", "on", "that", "the", "to", "was", "were", "will", "with",
}


def _tokenize(text: str) -> list[str]:
    import re
    return [t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in _STOP_WORDS and len(t) > 1]


def _fit_tfidf(texts: list[str]) -> tuple[dict[str, int], np.ndarray, np.ndarray]:
    vocab: dict[str, int] = {}
    tokenized = [_tokenize(t) for t in texts]
    for toks in tokenized:
        for tok in toks:
            if tok not in vocab:
                vocab[tok] = len(vocab)
    n_docs = len(texts)
    n_terms = max(len(vocab), 1)
    tf = np.zeros((n_docs, n_terms), dtype="float32")
    df = np.zeros(n_terms, dtype="float32")
    for i, toks in enumerate(tokenized):
        if not toks:
            continue
        seen = set()
        for tok in toks:
            j = vocab[tok]
            tf[i, j] += 1.0
            seen.add(j)
        for j in seen:
            df[j] += 1.0
        tf[i] /= len(toks)
    idf = np.log((1.0 + n_docs) / (1.0 + df)) + 1.0
    mat = tf * idf
    norms = np.linalg.norm(mat, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    mat = (mat / norms).astype("float32")
    return vocab, idf.astype("float32"), mat


def _transform_tfidf(query: str, vocab: dict[str, int], idf: np.ndarray) -> np.ndarray:
    vec = np.zeros(len(idf), dtype="float32")
    toks = _tokenize(query)
    if not toks:
        return vec
    for tok in toks:
        if tok in vocab:
            vec[vocab[tok]] += 1.0
    vec = (vec / len(toks)) * idf
    norm = float(np.linalg.norm(vec))
    if norm > 0:
        vec /= norm
    return vec


def _check_native_rag_backends() -> tuple[bool, bool, str | None]:
    """Check availability via find_spec without importing torch/transformers/faiss on /health."""
    st_ok = importlib.util.find_spec("sentence_transformers") is not None
    faiss_ok = importlib.util.find_spec("faiss") is not None
    missing: list[str] = []
    if not st_ok:
        missing.append("sentence_transformers unavailable")
    if not faiss_ok:
        missing.append("faiss unavailable")
    return st_ok, faiss_ok, "; ".join(missing) if missing else None


def get_rag_status() -> dict[str, Any]:
    st_ok, faiss_ok, err_msg = _check_native_rag_backends()
    idx_file = settings.faiss_path / "index.faiss"
    fallback_file = settings.faiss_path / "tfidf_matrix.npy"
    chunks_file = settings.faiss_path / "chunks.json"
    chunk_count = 0
    if chunks_file.exists():
        try:
            chunk_count = len(json.loads(chunks_file.read_text(encoding="utf-8")))
        except Exception:
            chunk_count = 0

    active_engine = "sentence_transformers+faiss" if (st_ok and faiss_ok) else "tfidf_numpy_fallback"
    return {
        "sentence_transformers_ready": st_ok,
        "faiss_ready": faiss_ok,
        "active_engine": active_engine,
        "embedding_model": settings.EMBEDDING_MODEL,
        "faiss_index_path": str(settings.faiss_path),
        "index_persisted": (idx_file.exists() or fallback_file.exists()) and chunks_file.exists(),
        "indexed_chunks": chunk_count,
        "ready": True,
        "native_error": err_msg,
    }


def _get_embedder():
    global _embedder, _embedder_attempted, _embedder_error
    if _embedder is not None:
        return _embedder
    if _embedder_attempted:
        return None
    _embedder_attempted = True
    try:
        from sentence_transformers import SentenceTransformer  # type: ignore

        _embedder = SentenceTransformer(settings.EMBEDDING_MODEL)
    except Exception as exc:
        _embedder_error = str(exc)
        _embedder = None
    return _embedder


def encode_texts(texts: list[str]) -> np.ndarray:
    """Generate L2-normalized dense embeddings using Sentence-Transformers."""
    embedder = _get_embedder()
    if embedder is None:
        raise RuntimeError(
            f"SentenceTransformer model '{settings.EMBEDDING_MODEL}' unavailable: {_embedder_error}"
        )
    vecs = embedder.encode(texts, normalize_embeddings=True, convert_to_numpy=True)
    return np.asarray(vecs, dtype="float32")


def _chunk_text(text: str, max_chars: int = 420) -> list[str]:
    text = text.strip()
    if not text:
        return []
    if len(text) <= max_chars:
        return [text]
    chunks: list[str] = []
    cur = ""
    for part in text.replace("\n", ". ").split(". "):
        part = part.strip()
        if not part:
            continue
        candidate = f"{cur}. {part}" if cur else part
        if len(candidate) <= max_chars:
            cur = candidate
        else:
            if cur:
                chunks.append(cur)
            cur = part[:max_chars]
    if cur:
        chunks.append(cur)
    return chunks


def extract_application_chunks(db: Session) -> list[dict[str, Any]]:
    """Extract factual RetailSight AI records from the live database into RAG chunks."""
    docs: list[dict[str, Any]] = []

    def add_doc(source_type: str, source_id: str, label: str, text: str):
        for idx, c in enumerate(_chunk_text(text)):
            docs.append({
                "chunk_id": f"{source_type}:{source_id}:{idx}",
                "source_type": source_type,
                "source_id": source_id,
                "label": label,
                "text": c,
            })

    add_doc(
        "guide",
        "system",
        "RetailSight System Overview",
        "RetailSight AI monitors retail shelves using YOLO/OpenCV detection, empty-space analysis, "
        "barcode/QR scanning, expiry monitoring, price verification, restocking recommendations, and PDF reporting.",
    )

    for st in db.query(Store).all():
        add_doc(
            "store",
            str(st.id),
            f"Store {st.code}",
            f"Store '{st.name}' (Code: {st.code}) located in {st.city}, {st.address}. Manager: {st.manager_name}.",
        )

    for sh in db.query(Shelf).all():
        store_name = sh.store.name if sh.store else f"Store #{sh.store_id}"
        add_doc(
            "shelf",
            str(sh.id),
            f"Shelf {sh.code}",
            f"Shelf '{sh.name}' (Code: {sh.code}) in {store_name}, Aisle {sh.aisle}, Section {sh.section}. "
            f"Capacity: {sh.capacity}. Current condition: {sh.condition_status}.",
        )

    for p in db.query(Product).filter(Product.is_active == True).all():
        add_doc(
            "product",
            str(p.id),
            f"Product {p.sku}",
            f"Product '{p.name}' (SKU: {p.sku}, Brand: {p.brand}, Category: {p.category}). "
            f"Price: Rs. {p.price:.2f} per {p.unit}. Minimum stock threshold: {p.min_stock_threshold}. {p.description}",
        )

    for inv in db.query(Inventory).all():
        pname = inv.product.name if inv.product else f"Product #{inv.product_id}"
        psku = inv.product.sku if inv.product else "-"
        sname = inv.shelf.name if inv.shelf else "Unassigned"
        stname = inv.store.name if inv.store else f"Store #{inv.store_id}"
        add_doc(
            "inventory",
            str(inv.id),
            f"Inventory {psku}",
            f"Inventory for {pname} (SKU: {psku}) at {stname}, Shelf {sname}: "
            f"Warehouse registered quantity = {inv.registered_quantity}, Visually estimated shelf quantity = {inv.estimated_visible_quantity}, "
            f"Minimum threshold = {inv.min_stock_threshold}, Status = {inv.availability_status}.",
        )

    for ins in db.query(ShelfInspection).order_by(ShelfInspection.created_at.desc()).limit(25).all():
        sname = ins.shelf.name if ins.shelf else "General Shelf"
        demo_tag = " [Seeded Demo]" if ins.is_demo_data else ""
        add_doc(
            "inspection",
            str(ins.id),
            f"Inspection #{ins.id}",
            f"Shelf Inspection #{ins.id}{demo_tag} on {sname}: Condition = {ins.condition_status}, "
            f"Detected objects/regions = {ins.total_detected}, Empty zones = {ins.empty_spaces_count}, "
            f"Misplaced = {ins.misplaced_count}, Engine = {ins.detection_engine}. Summary: {ins.summary}",
        )

    for al in db.query(Alert).order_by(Alert.created_at.desc()).limit(30).all():
        add_doc(
            "alert",
            str(al.id),
            f"Alert #{al.id}",
            f"Alert [{al.severity.upper()} | {al.status}] ({al.alert_type}): {al.title}. {al.description}",
        )

    for rt in db.query(RestockingTask).limit(30).all():
        pname = rt.product.name if rt.product else f"Product #{rt.product_id}"
        add_doc(
            "restocking",
            str(rt.id),
            f"Restock {pname}",
            f"Restocking task ({rt.status}, Priority: {rt.priority}) for {pname}: "
            f"Visible qty = {rt.current_visible_qty}, Warehouse qty = {rt.registered_qty}, "
            f"Suggested restock = +{rt.suggested_qty}. Reason: {rt.reason}",
        )

    for exp in db.query(ExpiryRecord).limit(30).all():
        pname = exp.product.name if exp.product else f"Product #{exp.product_id}"
        add_doc(
            "expiry",
            str(exp.id),
            f"Expiry {pname}",
            f"Expiry record for {pname} (Batch {exp.batch_code or 'N/A'}): "
            f"Expiry date = {exp.expiry_date.isoformat()}, Verification = {exp.verification_status}. {exp.notes}",
        )

    for pm in db.query(PriceVerificationRecord).limit(30).all():
        pname = pm.product.name if pm.product else f"Product #{pm.product_id}"
        add_doc(
            "pricing",
            str(pm.id),
            f"Price {pname}",
            f"Price verification for {pname}: Catalog price = Rs. {pm.registered_price:.2f}, "
            f"Shelf tag price = Rs. {pm.extracted_price:.2f}, Mismatch = {pm.is_mismatch}, Status = {pm.verification_status}.",
        )

    return docs


def rebuild_index(db: Session) -> dict[str, Any]:
    """Rebuild and persist vector index (FAISS+SentenceTransformers, or pure NumPy TF-IDF fallback if native DLLs blocked)."""
    global _faiss_index, _faiss_chunks, _tfidf_vocab, _tfidf_idf, _tfidf_matrix
    t0 = time.perf_counter()
    chunks = extract_application_chunks(db)
    if not chunks:
        return {"indexed_chunks": 0, "duration_ms": 0, "engine": "none"}

    settings.faiss_path.mkdir(parents=True, exist_ok=True)
    (settings.faiss_path / "chunks.json").write_text(json.dumps(chunks, ensure_ascii=False, indent=2), encoding="utf-8")
    _faiss_chunks = chunks

    st_ok, faiss_ok, _ = _check_native_rag_backends()
    if st_ok and faiss_ok:
        try:
            import faiss  # type: ignore

            embeddings = encode_texts([c["text"] for c in chunks])
            dim = embeddings.shape[1]
            index = faiss.IndexFlatIP(dim)
            index.add(embeddings)
            faiss.write_index(index, str(settings.faiss_path / "index.faiss"))
            _faiss_index = index
            meta = {"engine": "sentence_transformers+faiss", "embedding_model": settings.EMBEDDING_MODEL, "dim": dim, "chunk_count": len(chunks)}
            (settings.faiss_path / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
            return {"indexed_chunks": len(chunks), "dim": dim, "engine": meta["engine"], "duration_ms": round((time.perf_counter() - t0) * 1000, 2)}
        except Exception:
            pass

    # Pure NumPy TF-IDF fallback (works even under Windows Application Control)
    vocab, idf, mat = _fit_tfidf([c["text"] for c in chunks])
    np.save(str(settings.faiss_path / "tfidf_matrix.npy"), mat)
    np.save(str(settings.faiss_path / "tfidf_idf.npy"), idf)
    (settings.faiss_path / "tfidf_vocab.json").write_text(json.dumps(vocab), encoding="utf-8")
    _tfidf_vocab = vocab
    _tfidf_idf = idf
    _tfidf_matrix = mat
    dim = int(mat.shape[1])
    meta = {"engine": "tfidf_numpy_fallback", "dim": dim, "chunk_count": len(chunks)}
    (settings.faiss_path / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return {"indexed_chunks": len(chunks), "dim": dim, "engine": meta["engine"], "duration_ms": round((time.perf_counter() - t0) * 1000, 2)}


def _load_persisted_index(db: Session | None) -> bool:
    global _faiss_index, _faiss_chunks, _tfidf_vocab, _tfidf_idf, _tfidf_matrix
    if (_faiss_index is not None or _tfidf_matrix is not None) and _faiss_chunks:
        return True
    chunks_file = settings.faiss_path / "chunks.json"
    if not chunks_file.exists():
        return False
    try:
        _faiss_chunks = json.loads(chunks_file.read_text(encoding="utf-8"))
        st_ok, faiss_ok, _ = _check_native_rag_backends()
        idx_file = settings.faiss_path / "index.faiss"
        if st_ok and faiss_ok and idx_file.exists():
            import faiss  # type: ignore

            _faiss_index = faiss.read_index(str(idx_file))
            return True
        mat_file = settings.faiss_path / "tfidf_matrix.npy"
        idf_file = settings.faiss_path / "tfidf_idf.npy"
        vocab_file = settings.faiss_path / "tfidf_vocab.json"
        if mat_file.exists() and idf_file.exists() and vocab_file.exists() and _faiss_chunks:
            _tfidf_vocab = json.loads(vocab_file.read_text(encoding="utf-8"))
            _tfidf_idf = np.load(str(idf_file))
            _tfidf_matrix = np.load(str(mat_file))
            return True
    except Exception:
        pass
    return False


def retrieve_top_k(
    query: str,
    db: Session | None = None,
    k: int | None = None,
) -> tuple[list[dict[str, Any]], float]:
    """Embed query and retrieve top-k relevant RetailSight chunks."""
    top_k = k or settings.RAG_TOP_K
    t0 = time.perf_counter()
    try:
        if not _load_persisted_index(db):
            if db is None:
                return [], 0.0
            rebuild_index(db)

        if not _faiss_chunks:
            return [], 0.0

        results: list[dict[str, Any]] = []
        if _faiss_index is not None:
            q_vec = encode_texts([query])
            limit = min(top_k, len(_faiss_chunks))
            scores, indices = _faiss_index.search(q_vec, limit)
            for score, idx in zip(scores[0], indices[0]):
                if 0 <= idx < len(_faiss_chunks):
                    item = dict(_faiss_chunks[idx])
                    item["score"] = round(float(score), 4)
                    results.append(item)
        elif _tfidf_idf is not None and _tfidf_matrix is not None:
            q_vec = _transform_tfidf(query, _tfidf_vocab, _tfidf_idf)
            scores = (_tfidf_matrix @ q_vec).ravel()
            top_idx = np.argsort(scores)[::-1][:min(top_k, len(_faiss_chunks))]
            for idx in top_idx:
                item = dict(_faiss_chunks[int(idx)])
                item["score"] = round(float(scores[int(idx)]), 4)
                results.append(item)

        elapsed = time.perf_counter() - t0
        RAG_INDEX_CHUNKS_GAUGE.set(len(_faiss_chunks))
        record_rag_retrieval(
            elapsed_sec=elapsed,
            chunk_count=len(results),
            scores=[r.get("score", 0.0) for r in results if "score" in r],
            index_size=len(_faiss_chunks),
        )
        return results, elapsed
    except Exception:
        elapsed = time.perf_counter() - t0
        record_rag_failure("retrieval_error")
        return [], elapsed
