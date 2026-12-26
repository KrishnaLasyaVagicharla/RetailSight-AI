"""Audited credential storage & RTSP URL sanitization utilities.

Encryption backend priority (NO custom cryptography is implemented):
1. `cryptography.fernet.Fernet` (cross-platform audited AEAD: AES-128-CBC + HMAC-SHA256).
2. Windows DPAPI (`CryptProtectData` / `CryptUnprotectData` via `crypt32.dll`),
   Microsoft's audited operating-system secret store.
3. If neither audited backend is available, raises `RuntimeError` rather than
   falling back to custom crypto or plaintext storage.
"""
from __future__ import annotations

import base64
import ctypes
from ctypes import wintypes
import hashlib
import json
import sys
from typing import Any
from urllib.parse import quote, urlsplit, urlunsplit

from app.database.config import settings

_FERNET_PREFIX = "fernet:v1:"
_DPAPI_PREFIX = "dpapi:v1:"


def _get_fernet_class():
    try:
        from cryptography.fernet import Fernet  # type: ignore
        return Fernet
    except Exception:
        return None


def _build_fernet():
    Fernet = _get_fernet_class()
    if Fernet is None:
        return None
    raw_key = (settings.CAMERA_CREDENTIAL_KEY or "").strip()
    if raw_key:
        try:
            return Fernet(raw_key.encode("utf-8"))
        except Exception:
            # Derive a valid Fernet key deterministically from the configured secret string
            digest = hashlib.sha256(raw_key.encode("utf-8")).digest()
            return Fernet(base64.urlsafe_b64encode(digest))
    digest = hashlib.sha256((settings.SECRET_KEY or "").encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def _dpapi_available() -> bool:
    return sys.platform == "win32"


class _DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _dpapi_protect(data: bytes) -> bytes:
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    buf = ctypes.create_string_buffer(data, len(data))
    blob_in = _DATA_BLOB(len(data), buf)
    blob_out = _DATA_BLOB()
    ok = crypt32.CryptProtectData(
        ctypes.byref(blob_in),
        "RetailSightCameraCredentials",
        None,
        None,
        None,
        0,
        ctypes.byref(blob_out),
    )
    if not ok:
        raise RuntimeError("Windows DPAPI CryptProtectData failed.")
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        kernel32.LocalFree(blob_out.pbData)


def _dpapi_unprotect(data: bytes) -> bytes:
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    buf = ctypes.create_string_buffer(data, len(data))
    blob_in = _DATA_BLOB(len(data), buf)
    blob_out = _DATA_BLOB()
    ok = crypt32.CryptUnprotectData(
        ctypes.byref(blob_in),
        None,
        None,
        None,
        None,
        0,
        ctypes.byref(blob_out),
    )
    if not ok:
        raise ValueError("Windows DPAPI decryption failed or credential blob was tampered with.")
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        kernel32.LocalFree(blob_out.pbData)


def get_vault_backend() -> str:
    """Return the active audited secret-storage backend identifier."""
    if _get_fernet_class() is not None:
        return "fernet"
    if _dpapi_available():
        return "windows_dpapi"
    return "unavailable"


def encrypt_json_payload(payload: dict[str, Any]) -> str:
    plaintext = json.dumps(payload, separators=(",", ":")).encode("utf-8")

    fernet = _build_fernet()
    if fernet is not None:
        token = fernet.encrypt(plaintext).decode("ascii")
        return f"{_FERNET_PREFIX}{token}"

    if _dpapi_available():
        protected = _dpapi_protect(plaintext)
        return f"{_DPAPI_PREFIX}{base64.urlsafe_b64encode(protected).decode('ascii')}"

    raise RuntimeError(
        "No audited credential encryption backend available. Install `cryptography` (`pip install cryptography`) "
        "to enable Fernet encryption on this platform."
    )


def decrypt_json_payload(token: str) -> dict[str, Any]:
    if not token:
        raise ValueError("Empty encrypted credential payload.")

    if token.startswith(_FERNET_PREFIX):
        fernet = _build_fernet()
        if fernet is None:
            raise RuntimeError("`cryptography` is required to decrypt Fernet-protected camera credentials.")
        raw = fernet.decrypt(token[len(_FERNET_PREFIX):].encode("ascii"))
        return json.loads(raw.decode("utf-8"))

    if token.startswith(_DPAPI_PREFIX):
        if not _dpapi_available():
            raise RuntimeError("Windows DPAPI credentials can only be decrypted on the originating Windows host.")
        raw_blob = base64.urlsafe_b64decode(token[len(_DPAPI_PREFIX):].encode("ascii"))
        raw = _dpapi_unprotect(raw_blob)
        return json.loads(raw.decode("utf-8"))

    raise ValueError("Unsupported or unrecognized credential storage format.")


def validate_rtsp_url(rtsp_url: str) -> str:
    cleaned = (rtsp_url or "").strip()
    parsed = urlsplit(cleaned)
    if parsed.scheme.lower() not in ("rtsp", "rtsps"):
        raise ValueError("Only rtsp:// or rtsps:// stream URLs are supported.")
    if not parsed.hostname:
        raise ValueError("RTSP URL must include a valid camera hostname or IP address.")
    return cleaned


def mask_rtsp_url(rtsp_url: str) -> str:
    """Return an RTSP URL with any embedded username/password stripped for safe display & logging."""
    try:
        parsed = urlsplit((rtsp_url or "").strip())
        if parsed.scheme.lower() not in ("rtsp", "rtsps") or not parsed.hostname:
            return "[invalid-rtsp-url]"
        host = parsed.hostname
        if ":" in host and not host.startswith("["):
            host = f"[{host}]"
        netloc = f"{host}:{parsed.port}" if parsed.port else host
        if parsed.username:
            netloc = f"***:***@{netloc}"
        return urlunsplit((parsed.scheme, netloc, parsed.path, parsed.query, ""))
    except Exception:
        return "[invalid-rtsp-url]"


def build_authenticated_rtsp_url(base_url: str, username: str = "", password: str = "") -> str:
    """Inject username/password into an RTSP URL safely only in memory when opening VideoCapture."""
    cleaned = validate_rtsp_url(base_url)
    if not username and not password:
        return cleaned
    parsed = urlsplit(cleaned)
    host = parsed.hostname or ""
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"
    netloc = f"{host}:{parsed.port}" if parsed.port else host
    user_enc = quote(username, safe="")
    pass_enc = quote(password, safe="")
    auth_prefix = f"{user_enc}:{pass_enc}@" if password else f"{user_enc}@"
    return urlunsplit((parsed.scheme, f"{auth_prefix}{netloc}", parsed.path, parsed.query, ""))
