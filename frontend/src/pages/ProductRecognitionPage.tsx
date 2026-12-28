import React, { useEffect, useState } from 'react';
import { CheckCircle2, Edit3, ScanBarcode, ScanSearch, Search, Upload, Video, AlertTriangle, ImagePlus } from 'lucide-react';
import { api } from '../services/api';
import { useAuth } from '../context/AuthContext';
import { useLanguage } from '../context/LanguageContext';
import { resolveMediaUrl, resolveProductImage } from '../utils/media';
import type { Detection, Product, ShelfInspection, Store } from '../types';
import { Badge, Button, Card, CardHeader, conditionVariant, EmptyState, formatDateTime, LoadingSpinner, Modal, Notice, PageHeader, SafeImage } from '../components/UI';

export const ProductRecognitionPage: React.FC = () => {
  const { user } = useAuth();
  const { t } = useLanguage();
  const [detections, setDetections] = useState<Detection[]>([]);
  const [products, setProducts] = useState<Product[]>([]);
  const [stores, setStores] = useState<Store[]>([]);
  const [selectedStore, setSelectedStore] = useState<number>(0);
  const [loading, setLoading] = useState(true);
  const [filter, setFilter] = useState<'all' | 'unverified' | 'verified'>('all');
  const [editing, setEditing] = useState<Detection | null>(null);
  const [selectedProdId, setSelectedProdId] = useState<string>('');
  const [customLabel, setCustomLabel] = useState('');
  const [customCategory, setCustomCategory] = useState('');
  const [isMisplaced, setIsMisplaced] = useState(false);
  const [saving, setSaving] = useState(false);

  // Automatic Photo/Video Recognition (no manual product name required)
  const [autoResult, setAutoResult] = useState<ShelfInspection | null>(null);
  const [analyzingAuto, setAnalyzingAuto] = useState(false);
  const [autoRunOcr, setAutoRunOcr] = useState(true);
  const [refUploadBusy, setRefUploadBusy] = useState<number | null>(null);
  const [infoMsg, setInfoMsg] = useState('');

  // Barcode scanner
  const [barcodeResult, setBarcodeResult] = useState<any>(null);
  const [manualCode, setManualCode] = useState('');
  const [error, setError] = useState('');

  const loadData = async () => {
    setLoading(true);
    try {
      const q = filter === 'all' ? '' : `?verified=${filter === 'verified'}`;
      const [dets, prods, sts] = await Promise.all([
        api.get<Detection[]>(`/api/monitoring/detections${q}`),
        api.get<Product[]>('/api/products'),
        api.get<Store[]>('/api/stores'),
      ]);
      setDetections(dets);
      setProducts(prods);
      setStores(sts);
      if (sts.length > 0 && !selectedStore) setSelectedStore(sts[0].id);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  const handleAutoAnalyzeUpload = async (e: React.ChangeEvent<HTMLInputElement>, isVideo: boolean) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    setError('');
    setInfoMsg('');
    setAnalyzingAuto(true);
    try {
      const form = new FormData();
      form.append('file', file);
      form.append('store_id', String(selectedStore || stores[0]?.id || 1));
      form.append('run_ocr', String(autoRunOcr));
      const endpoint = isVideo ? '/api/monitoring/analyze-video' : '/api/monitoring/analyze-image';
      const res = await api.post<ShelfInspection>(endpoint, form);
      setAutoResult(res);
      setInfoMsg(
        isVideo
          ? `Video analyzed (${res.metadata?.video?.selected_frames ?? 1} representative frame(s) extracted).`
          : `Image analyzed automatically with ${res.detection_engine}.`
      );
      await loadData();
    } catch (err: any) {
      setError(err.message || 'Automatic analysis failed.');
    } finally {
      setAnalyzingAuto(false);
    }
  };

  const handleReferenceImageUpload = async (productId: number, e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    setRefUploadBusy(productId);
    setError('');
    try {
      const form = new FormData();
      form.append('file', file);
      await api.post(`/api/products/${productId}/reference-image`, form);
      setInfoMsg('Reference product image saved for visual similarity matching.');
      await loadData();
    } catch (err: any) {
      setError(err.message || 'Reference image upload failed.');
    } finally {
      setRefUploadBusy(null);
    }
  };

  useEffect(() => {
    loadData();
  }, [filter]);

  const openVerify = (d: Detection) => {
    setEditing(d);
    setSelectedProdId(d.product_id ? String(d.product_id) : '');
    setCustomLabel(d.detected_label);
    setCustomCategory(d.detected_category);
    setIsMisplaced(d.is_misplaced);
  };

  const saveVerify = async () => {
    if (!editing) return;
    setSaving(true);
    try {
      await api.put(`/api/monitoring/detections/${editing.id}/verify`, {
        product_id: selectedProdId ? Number(selectedProdId) : null,
        detected_label: customLabel,
        detected_category: customCategory,
        is_misplaced: isMisplaced,
        is_verified: true,
      });
      setEditing(null);
      loadData();
    } catch (e: any) {
      setError(e.message);
    } finally {
      setSaving(false);
    }
  };

  const handleBarcodeUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setError('');
    try {
      const form = new FormData();
      form.append('file', file);
      const res = await api.post('/api/products/scan-barcode', form);
      setBarcodeResult(res);
    } catch (err: any) {
      setError(err.message);
    }
  };

  const handleManualLookup = async () => {
    if (!manualCode.trim()) return;
    try {
      const res = await api.get(`/api/products/lookup-barcode/${encodeURIComponent(manualCode.trim())}`);
      setBarcodeResult({ manual: true, ...res });
    } catch (err: any) {
      setError(err.message);
    }
  };

  return (
    <div>
      <PageHeader
        title={t('page.recognition.title')}
        subtitle="Review, correct, and verify AI-detected shelf products or scan barcodes/QR codes."
      />

      {error && <Notice variant="error" className="mb-4">{error}</Notice>}
      {infoMsg && <Notice variant="success" className="mb-4">{infoMsg}</Notice>}

      {/* Automatic Photo & Video Recognition (Zero manual product names required) */}
      <Card className="mb-6">
        <CardHeader
          title="Automatic Photo & Video Shelf Recognition"
          subtitle="Upload a shelf photo or video without entering product names beforehand. Uncertain items are flagged as Unknown / Needs Review."
          action={
            stores.length > 0 && (
              <select
                value={selectedStore}
                onChange={(e) => setSelectedStore(Number(e.target.value))}
                aria-label="Select store for analysis"
                className="px-2.5 py-1.5 text-xs border border-slate-300 rounded-lg bg-white"
              >
                {stores.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
              </select>
            )
          }
        />
        <div className="p-5 space-y-4">
          <div className="flex flex-wrap items-center gap-3">
            <label className={`inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-[#7851A9] hover:bg-[#4B286D] text-white text-sm font-medium cursor-pointer transition-colors ${analyzingAuto ? 'opacity-60 pointer-events-none' : ''}`}>
              <ScanSearch className="w-4 h-4" /> Upload Shelf Photo (Auto-Detect)
              <input type="file" accept="image/*" onChange={(e) => handleAutoAnalyzeUpload(e, false)} className="hidden" />
            </label>
            <label className={`inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-white hover:bg-[#F3EDF8] text-[#4B286D] border border-[#E6D9F2] text-sm font-medium cursor-pointer transition-colors ${analyzingAuto ? 'opacity-60 pointer-events-none' : ''}`}>
              <Video className="w-4 h-4" /> Upload Shelf Video (Multi-Frame)
              <input type="file" accept="video/*" onChange={(e) => handleAutoAnalyzeUpload(e, true)} className="hidden" />
            </label>
            <label className="flex items-center gap-2 text-xs text-slate-600 cursor-pointer">
              <input type="checkbox" checked={autoRunOcr} onChange={(e) => setAutoRunOcr(e.target.checked)} className="rounded border-slate-300" />
              Enable OCR label &amp; shelf text reading (uses EasyOCR/Tesseract if installed)
            </label>
          </div>

          {analyzingAuto && <LoadingSpinner label="Analyzing uploaded shelf media and matching catalog..." />}

          {autoResult && !analyzingAuto && (
            <div className="rounded-xl border border-[#E6D9F2] bg-[#F3EDF8]/50 p-4 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <p className="text-sm font-semibold text-[#4B286D]">
                    Inspection #{autoResult.id} — {autoResult.auto_shelf?.identified ? autoResult.auto_shelf.shelf_name : autoResult.shelf_name}
                  </p>
                  <p className="text-xs text-slate-500">
                    Engine: {autoResult.detection_engine} &bull; OCR: {autoResult.ocr_status_label || autoResult.ocr_engine} &bull; {autoResult.processing_time_ms} ms
                  </p>
                </div>
                <div className="flex flex-wrap gap-1.5">
                  <Badge variant={conditionVariant(autoResult.condition_status)}>{autoResult.condition_status}</Badge>
                  <Badge variant="emerald">Catalog Matched: {autoResult.matched_count ?? 0}</Badge>
                  <Badge variant="purple">Needs Review: {autoResult.needs_review_count ?? 0}</Badge>
                  <Badge variant="red">Empty Gaps: {autoResult.empty_spaces_count}</Badge>
                </div>
              </div>

              <div className="grid md:grid-cols-2 gap-4">
                {autoResult.original_image_path && (
                  <div>
                    <p className="text-[11px] font-semibold text-slate-600 mb-1">Original / Keyframe</p>
                    <SafeImage
                      src={resolveMediaUrl(autoResult.original_image_path)}
                      alt="Uploaded shelf keyframe"
                      className="w-full h-56 object-contain rounded-lg bg-slate-100 border border-slate-200"
                      fallbackClassName="w-full h-56 rounded-lg border border-slate-200"
                    />
                  </div>
                )}
                {autoResult.annotated_image_path && (
                  <div>
                    <p className="text-[11px] font-semibold text-slate-600 mb-1">Annotated Detections &amp; Empty Gaps</p>
                    <SafeImage
                      src={resolveMediaUrl(autoResult.annotated_image_path)}
                      alt="Annotated shelf recognition"
                      className="w-full h-56 object-contain rounded-lg bg-slate-100 border border-slate-200"
                      fallbackClassName="w-full h-56 rounded-lg border border-slate-200"
                    />
                  </div>
                )}
              </div>

              {autoResult.metadata?.video?.frame_summaries?.length > 1 && (
                <div>
                  <p className="text-xs font-semibold text-[#4B286D] mb-2">Extracted Video Representative Frames</p>
                  <div className="grid sm:grid-cols-3 gap-3">
                    {autoResult.metadata.video.frame_summaries.map((fs: any) => (
                      <div key={fs.index} className="rounded-lg border border-slate-200 bg-white overflow-hidden text-[11px]">
                        <SafeImage
                          src={resolveMediaUrl(fs.annotated_url || fs.image_url)}
                          alt={`Frame at ${fs.timestamp_sec}s`}
                          className="w-full h-24 object-cover bg-slate-100"
                          fallbackClassName="w-full h-24"
                        />
                        <div className="p-2 flex items-center justify-between">
                          <span>{fs.timestamp_sec}s {fs.is_primary ? '(Primary)' : ''}</span>
                          <Badge variant={conditionVariant(fs.condition_status)}>{fs.condition_status}</Badge>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {autoResult.matched_inventory && autoResult.matched_inventory.length > 0 && (
                <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-xs">
                  <p className="font-semibold text-emerald-900 mb-1">Matched Inventory Records (Read-Only Reference)</p>
                  <ul className="space-y-1 text-emerald-800">
                    {autoResult.matched_inventory.map((mi) => (
                      <li key={mi.product_id}>
                        <strong>{mi.product_name}</strong> ({mi.product_sku}) &bull; Status: {mi.availability_status} &bull; Registered: {mi.registered_quantity}, Visible Est: {mi.estimated_visible_quantity} ({Math.round(mi.confidence * 100)}% via {mi.match_method})
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {/* Automatic Section & Shelf/Rack/Aisle Classification */}
              <div className="grid sm:grid-cols-2 gap-3 text-xs">
                <div className="rounded-lg border border-[#E6D9F2] bg-white p-3">
                  <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Detected Section</p>
                  <div className="flex items-center justify-between gap-2 mt-1">
                    <span className="font-semibold text-[#4B286D]">
                      {autoResult.section_info?.section || 'Unknown / Uncertain'}
                    </span>
                    <Badge variant={autoResult.section_info?.identified ? 'emerald' : 'slate'}>
                      {autoResult.section_info?.identified
                        ? `${Math.round((autoResult.section_info.confidence || 0) * 100)}%`
                        : 'Uncertain'}
                    </Badge>
                  </div>
                  <p className="text-[10px] text-slate-500 mt-0.5">
                    Method: {autoResult.section_info?.method || 'none'}
                  </p>
                </div>
                <div className="rounded-lg border border-[#E6D9F2] bg-white p-3">
                  <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Shelf / Rack / Aisle (OCR)</p>
                  <p className="font-semibold text-slate-800 mt-1">
                    {[
                      autoResult.location_info?.aisle,
                      autoResult.location_info?.rack,
                      autoResult.location_info?.shelf_label || (autoResult.auto_shelf?.identified ? autoResult.auto_shelf.shelf_name : null),
                    ].filter(Boolean).join(' • ') || 'Not determinable from image signage'}
                  </p>
                  <p className="text-[10px] text-slate-500 mt-0.5">
                    Source: {autoResult.location_info?.source === 'ocr' ? 'OCR Signage' : 'No readable location label'}
                  </p>
                </div>
              </div>

              {/* Separate Identified vs Unknown / Needs Review Detections */}
              {autoResult.detections && autoResult.detections.length > 0 && (() => {
                const known = autoResult.detections.filter((d) => Boolean(d.product_id));
                const unknown = autoResult.detections.filter((d) => !d.product_id);
                return (
                  <div className="grid md:grid-cols-2 gap-3 text-xs">
                    <div className="rounded-lg border border-emerald-200 bg-white p-3">
                      <p className="font-semibold text-emerald-800 mb-1.5">Identified Products ({known.length})</p>
                      {known.length === 0 ? (
                        <p className="text-[11px] text-slate-500">No high-confidence catalog SKU matches found yet.</p>
                      ) : (
                        <ul className="space-y-1 text-[11px] text-slate-700">
                          {known.slice(0, 8).map((d) => (
                            <li key={d.id} className="flex items-center justify-between gap-2">
                              <span className="truncate font-medium">{d.product_name || d.detected_label} {d.detected_brand ? `(${d.detected_brand})` : ''}</span>
                              <Badge variant="emerald">{Math.round(d.confidence * 100)}%</Badge>
                            </li>
                          ))}
                        </ul>
                      )}
                    </div>
                    <div className="rounded-lg border border-[#E6D9F2] bg-white p-3">
                      <p className="font-semibold text-[#4B286D] mb-1.5">Unknown / Needs Review ({unknown.length})</p>
                      {unknown.length === 0 ? (
                        <p className="text-[11px] text-slate-500">All detected items were matched cleanly.</p>
                      ) : (
                        <p className="text-[11px] text-slate-600 leading-relaxed">
                          {unknown.length} region(s) could not be confidently identified from OCR, barcodes, or reference images. Review them in the grid below and assign the correct SKU via <strong>Verify / Correct</strong>.
                        </p>
                      )}
                    </div>
                  </div>
                );
              })()}

              <p className="text-xs text-slate-700">{autoResult.summary}</p>
            </div>
          )}

          {user?.role === 'admin' && (
            <details className="pt-2 border-t border-slate-100">
              <summary className="text-xs font-medium text-[#7851A9] cursor-pointer inline-flex items-center gap-1.5">
                <ImagePlus className="w-3.5 h-3.5" /> Manage Product Reference Images for Visual Similarity Matching ({products.filter((p) => p.image_url).length}/{products.length} configured)
              </summary>
              <div className="mt-3 grid sm:grid-cols-2 lg:grid-cols-3 gap-2">
                {products.map((p) => (
                  <div key={p.id} className="flex items-center justify-between gap-2 p-2 rounded-lg border border-slate-200 bg-slate-50 text-xs">
                    <div className="min-w-0">
                      <p className="font-medium text-slate-900 truncate">{p.name}</p>
                      <p className="text-[10px] text-slate-500">{p.image_url ? 'Reference image attached' : 'No reference image'}</p>
                    </div>
                    <label className="px-2 py-1 rounded bg-white border border-slate-300 hover:bg-[#F3EDF8] text-[#4B286D] text-[10px] font-medium cursor-pointer shrink-0">
                      {refUploadBusy === p.id ? 'Uploading...' : p.image_url ? 'Replace' : 'Upload'}
                      <input type="file" accept="image/*" className="hidden" onChange={(e) => handleReferenceImageUpload(p.id, e)} />
                    </label>
                  </div>
                ))}
              </div>
            </details>
          )}
        </div>
      </Card>

      {/* Barcode / QR Quick Scanner */}
      <Card className="mb-6">
        <CardHeader title="Barcode & QR Code Scanner" subtitle="Upload an image containing a barcode/QR code or look up an SKU manually" />
        <div className="p-5 flex flex-wrap items-center gap-3">
          <label className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-sm font-medium cursor-pointer">
            <Upload className="w-4 h-4" /> Scan Barcode / QR Image
            <input type="file" accept="image/*" onChange={handleBarcodeUpload} className="hidden" />
          </label>
          <div className="flex items-center gap-2 flex-1 min-w-[240px] max-w-md">
            <input
              type="text"
              value={manualCode}
              onChange={(e) => setManualCode(e.target.value)}
              placeholder="Enter barcode or SKU (e.g., RS-BIS-001)"
              className="flex-1 px-3 py-2 text-sm border border-slate-300 rounded-lg focus:ring-2 focus:ring-teal-500"
            />
            <Button variant="secondary" onClick={handleManualLookup}>
              <Search className="w-4 h-4" /> Lookup
            </Button>
          </div>
          {barcodeResult && (
            <div className="w-full mt-2 bg-slate-50 border border-slate-200 rounded-xl p-3 text-xs">
              {barcodeResult.manual ? (
                barcodeResult.found ? (
                  <p className="text-emerald-700">
                    Found: <strong>{barcodeResult.product.name}</strong> ({barcodeResult.product.sku}) &mdash; ₹{barcodeResult.product.price.toFixed(2)} &bull; {barcodeResult.product.category}
                  </p>
                ) : (
                  <p className="text-amber-700">No catalog product matched code <code>{barcodeResult.code}</code>.</p>
                )
              ) : (
                <div>
                  <p className="text-slate-600 mb-1">Engine: <code>{barcodeResult.engine}</code> &mdash; {barcodeResult.note}</p>
                  {barcodeResult.codes?.map((c: any, idx: number) => (
                    <p key={idx} className="font-medium text-slate-900">
                      [{c.type}] {c.value} {c.product ? `→ ${c.product.name} (₹${c.product.price})` : '(not in catalog)'}
                    </p>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      </Card>

      {/* Filters */}
      <div className="flex gap-2 mb-4">
        {(['all', 'unverified', 'verified'] as const).map((f) => (
          <Button key={f} size="sm" variant={filter === f ? 'primary' : 'secondary'} onClick={() => setFilter(f)} className="capitalize">
            {f}
          </Button>
        ))}
      </div>

      <Card>
        {loading ? (
          <LoadingSpinner />
        ) : detections.length === 0 ? (
          <EmptyState icon={<ScanBarcode className="w-6 h-6" />} title="No detections found" description="Analyze a shelf image on the Shelf Monitoring page to populate detections." />
        ) : (
          <div className="grid sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4 p-5">
            {detections.map((d) => {
              const img = resolveProductImage(d.crop_image_path, {
                isDemo: d.is_demo_data,
                label: d.product_name || d.detected_label,
                category: d.detected_category,
              });
              return (
              <div key={d.id} className="border border-slate-200 rounded-xl overflow-hidden bg-white flex flex-col">
                <div className="aspect-[16/10] bg-slate-100 relative overflow-hidden">
                  {img.src && (
                    <SafeImage
                      src={img.src}
                      alt={d.detected_label}
                      className="w-full h-full object-cover"
                      fallbackClassName="w-full h-full"
                    />
                  )}
                  <div className="absolute top-2 right-2 flex gap-1">
                    {img.isStockDemoPhoto && <Badge variant="purple">{t('common.demoPhoto')}</Badge>}
                    <Badge variant={d.is_verified ? 'emerald' : d.needs_review ? 'purple' : 'amber'}>
                      {d.is_verified ? 'Verified' : d.needs_review ? 'Needs Review' : 'Review'}
                    </Badge>
                  </div>
                </div>
                <div className="p-3.5 flex-1 flex flex-col gap-1.5">
                  <p className="text-sm font-semibold text-slate-900 line-clamp-1">{d.product_name || d.detected_label}</p>
                  <p className="text-xs text-slate-500">
                    {d.detected_category} {d.detected_brand ? `• ${d.detected_brand}` : ''}
                  </p>
                  <div className="flex flex-wrap gap-1.5 text-[11px] text-slate-600 mt-1">
                    <span className="bg-slate-100 px-2 py-0.5 rounded">Conf: {Math.round(d.confidence * 100)}%</span>
                    <span className="bg-slate-100 px-2 py-0.5 rounded">{d.zone}</span>
                    {d.is_misplaced && <Badge variant="amber"><AlertTriangle className="w-3 h-3 mr-0.5" /> Misplaced?</Badge>}
                    {d.product_sku && <span className="bg-teal-50 text-teal-700 px-2 py-0.5 rounded">{d.product_sku}</span>}
                  </div>
                  <p className="text-[11px] text-slate-400 mt-auto pt-2">{d.shelf_name} &bull; {formatDateTime(d.created_at)}</p>
                  <Button variant="secondary" size="sm" onClick={() => openVerify(d)} className="mt-2 w-full">
                    {d.is_verified ? <><CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" /> Edit Verification</> : <><Edit3 className="w-3.5 h-3.5" /> Verify / Correct</>}
                  </Button>
                </div>
              </div>
              );
            })}
          </div>
        )}
      </Card>

      <Modal open={!!editing} onClose={() => setEditing(null)} title="Verify / Correct Product Detection">
        {editing && (
          <div className="space-y-4">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Match to Catalog Product</label>
              <select
                value={selectedProdId}
                onChange={(e) => {
                  const val = e.target.value;
                  setSelectedProdId(val);
                  const prod = products.find((p) => String(p.id) === val);
                  if (prod) {
                    setCustomLabel(prod.name);
                    setCustomCategory(prod.category);
                  }
                }}
                className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg"
              >
                <option value="">-- Unlinked / Custom --</option>
                {products.map((p) => <option key={p.id} value={p.id}>{p.name} ({p.sku})</option>)}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Label</label>
              <input value={customLabel} onChange={(e) => setCustomLabel(e.target.value)} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Category</label>
              <input value={customCategory} onChange={(e) => setCustomCategory(e.target.value)} className="w-full px-3 py-2 text-sm border border-slate-300 rounded-lg" />
            </div>
            <label className="flex items-center gap-2 text-xs text-slate-700">
              <input type="checkbox" checked={isMisplaced} onChange={(e) => setIsMisplaced(e.target.checked)} />
              Flag as misplaced on shelf
            </label>
            <div className="flex justify-end gap-2 pt-2">
              <Button variant="secondary" onClick={() => setEditing(null)}>Cancel</Button>
              <Button onClick={saveVerify} loading={saving}>Save Verification</Button>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
};
