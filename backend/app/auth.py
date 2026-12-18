"""Proteksi PIN Admin opsional berbasis token HMAC-SHA256 stateless.

Jika `ADMIN_PIN` di `backend/.env` kosong, semua endpoint mutasi langsung diizinkan.
Jika `ADMIN_PIN` diisi, klien melakukan unlock via `POST /api/v1/auth/unlock` untuk
memperoleh token sementara dan mengirimkannya melalui header `X-Admin-Token` atau
`Authorization: Bearer <token>`.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import time

from fastapi import Header, HTTPException

from app.config import get_settings

# Secret per-proses agar token otomatis tidak valid setelah server restart bila secret env kosong.
_PROCESS_SECRET = secrets.token_hex(32)


def _signing_key(admin_pin: str) -> bytes:
    raw = f"{_PROCESS_SECRET}:{admin_pin}".encode()
    return hashlib.sha256(raw).digest()


def issue_admin_token() -> tuple[str, int]:
    """Terbitkan token sesi admin bertanda tangan HMAC dengan masa berlaku TTL."""
    auth_cfg = get_settings().auth
    ttl = max(60, int(auth_cfg.token_ttl_seconds))
    exp = int(time.time()) + ttl
    nonce = secrets.token_hex(8)
    payload = f"{exp}.{nonce}"
    sig = hmac.new(_signing_key(auth_cfg.admin_pin), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{payload}.{sig}", ttl


def verify_admin_token(token: str | None) -> bool:
    """Validasi token HMAC admin (tanda tangan & waktu kedaluwarsa)."""
    auth_cfg = get_settings().auth
    if not auth_cfg.is_pin_required:
        return True
    if not token:
        return False

    parts = token.strip().split(".")
    if len(parts) != 3:
        return False

    exp_str, nonce, provided_sig = parts
    try:
        exp = int(exp_str)
    except ValueError:
        return False

    if exp < int(time.time()):
        return False

    payload = f"{exp_str}.{nonce}"
    expected_sig = hmac.new(
        _signing_key(auth_cfg.admin_pin), payload.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(provided_sig, expected_sig)


def extract_token_from_headers(
    authorization: str | None = None,
    x_admin_token: str | None = None,
) -> str | None:
    """Ambil token admin dari header X-Admin-Token atau Authorization: Bearer."""
    if x_admin_token and x_admin_token.strip():
        return x_admin_token.strip()
    if authorization:
        cleaned = authorization.strip()
        if cleaned.lower().startswith("bearer "):
            return cleaned[7:].strip()
    return None


def verify_pin_and_issue_token(pin: str) -> tuple[str, int]:
    """Cocokkan PIN dengan `ADMIN_PIN` di env (constant-time) lalu terbitkan token."""
    auth_cfg = get_settings().auth
    if not auth_cfg.is_pin_required:
        return issue_admin_token()

    cleaned_pin = (pin or "").strip()
    if not cleaned_pin or not hmac.compare_digest(cleaned_pin, auth_cfg.admin_pin):
        raise HTTPException(status_code=401, detail="PIN Admin salah. Silakan coba lagi.")

    return issue_admin_token()


def require_admin_auth(
    authorization: str | None = Header(default=None),
    x_admin_token: str | None = Header(default=None),
) -> None:
    """Dependency FastAPI untuk melindungi endpoint tulis saat `ADMIN_PIN` aktif."""
    auth_cfg = get_settings().auth
    if not auth_cfg.is_pin_required:
        return

    token = extract_token_from_headers(authorization=authorization, x_admin_token=x_admin_token)
    if not verify_admin_token(token):
        raise HTTPException(
            status_code=401,
            detail="Sesi admin terkunci. Masukkan PIN Admin terlebih dahulu untuk mengubah data.",
        )
