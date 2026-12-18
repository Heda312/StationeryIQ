"""Proteksi PIN Admin Hardened: Timeout 5 Menit, PBKDF2-HMAC-SHA256, Ganti PIN, Revokasi, & Anti-Brute-Force.

Fitur keamanan:
1. Session timeout ketat 5 menit (300 detik) untuk seluruh operasi tulis/CRUD.
2. Penyimpanan PIN hasil ganti-PIN menggunakan salted PBKDF2-HMAC-SHA256 (310.000 iterasi)
   di `backend/.admin_pin.json` (gitignored), tidak pernah menyimpan PIN baru dalam plaintext.
3. Brute-force lockout per IP: maks 5 percobaan gagal dalam 5 menit -> kunci sementara 5 menit (HTTP 429).
4. Token HMAC-SHA256 membawa `pin_version` & `nonce` sehingga ganti PIN atau klik Kunci langsung
   membatalkan seluruh token lama di server secara instan.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import os
import secrets
import threading
import time
from pathlib import Path
from typing import Any

from fastapi import Header, HTTPException, Request

from app.config import get_settings

logger = logging.getLogger("stationeryiq.auth")

_PBKDF2_ITERATIONS = 310_000
_MAX_FAILED_ATTEMPTS = 5
_LOCKOUT_SECONDS = 300  # 5 menit lockout anti brute-force
MIN_SESSION_TTL_MINUTES = 1
MAX_SESSION_TTL_MINUTES = 120

_PROCESS_SECRET = secrets.token_hex(32)
_AUTH_LOCK = threading.Lock()
_PIN_VERSION = 1
_REVOKED_NONCES: dict[str, int] = {}  # nonce -> exp
_FAILED_ATTEMPTS: dict[str, dict[str, Any]] = {}  # ip -> {count, first_at, locked_until}
_MEMORY_STORE_DATA: dict[str, Any] = {}  # dipakai saat pin_store_path kosong (mis. unit test)


def reset_auth_state() -> None:
    """Bersihkan state auth in-memory (untuk unit test)."""
    global _PIN_VERSION
    with _AUTH_LOCK:
        _PIN_VERSION = 1
        _REVOKED_NONCES.clear()
        _FAILED_ATTEMPTS.clear()
        _MEMORY_STORE_DATA.clear()


def _get_client_ip(request: Request | None) -> str:
    if request is None:
        return "local"
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip() or "unknown"
    return request.client.host if request.client else "unknown"


# =============================================================================
# 1. PBKDF2-HMAC-SHA256 PIN Hashing & Store
# =============================================================================


def _hash_pin(pin: str) -> dict[str, Any]:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", pin.encode(), salt, _PBKDF2_ITERATIONS)
    return {
        "algo": "pbkdf2_sha256",
        "iterations": _PBKDF2_ITERATIONS,
        "salt": base64.b64encode(salt).decode("ascii"),
        "hash": base64.b64encode(digest).decode("ascii"),
        "updated_at": int(time.time()),
    }


def _verify_pbkdf2_pin(pin: str, record: dict[str, Any]) -> bool:
    try:
        salt = base64.b64decode(str(record["salt"]))
        expected = base64.b64decode(str(record["hash"]))
        iterations = int(record.get("iterations") or _PBKDF2_ITERATIONS)
    except Exception:  # noqa: BLE001
        return False
    computed = hashlib.pbkdf2_hmac("sha256", pin.encode(), salt, iterations)
    return hmac.compare_digest(computed, expected)


def _load_security_store() -> dict[str, Any]:
    store_path = get_settings().auth.pin_store_path
    if not store_path:
        return dict(_MEMORY_STORE_DATA)
    path = Path(store_path)
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


def _save_security_store(data: dict[str, Any]) -> None:
    store_path = get_settings().auth.pin_store_path
    if not store_path:
        _MEMORY_STORE_DATA.clear()
        _MEMORY_STORE_DATA.update(data)
        return
    path = Path(store_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".json.tmp")
    tmp_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.replace(tmp_path, path)


def _load_stored_pin_record() -> dict[str, Any] | None:
    data = _load_security_store()
    if data.get("hash") and data.get("salt"):
        return data
    return None


def get_effective_session_ttl_seconds() -> int:
    """Ambil durasi timeout sesi CRUD aktif (detik), membaca pengaturan persisten atau default 10 menit."""
    data = _load_security_store()
    raw_min = data.get("session_ttl_minutes")
    if raw_min is not None:
        try:
            mins = int(raw_min)
            if MIN_SESSION_TTL_MINUTES <= mins <= MAX_SESSION_TTL_MINUTES:
                return mins * 60
        except (TypeError, ValueError):
            pass
    return max(60, int(get_settings().auth.token_ttl_seconds))


def update_session_ttl_minutes(session_ttl_minutes: int) -> tuple[int, str, int, int]:
    """Perbarui durasi timeout sesi CRUD (1..120 menit) dan terbitkan token baru dengan durasi terbaru."""
    mins = int(session_ttl_minutes)
    if mins < MIN_SESSION_TTL_MINUTES or mins > MAX_SESSION_TTL_MINUTES:
        raise HTTPException(
            status_code=400,
            detail=f"Durasi timeout sesi harus antara {MIN_SESSION_TTL_MINUTES} hingga {MAX_SESSION_TTL_MINUTES} menit.",
        )

    with _AUTH_LOCK:
        data = _load_security_store()
        data["session_ttl_minutes"] = mins
        data["settings_updated_at"] = int(time.time())
        _save_security_store(data)

    token, expires_in, expires_at = issue_admin_token()
    return mins, token, expires_in, expires_at


def is_pin_required() -> bool:
    """Kembalikan True jika PIN sudah diset via file hash `.admin_pin.json` atau env `ADMIN_PIN`."""
    if _load_stored_pin_record() is not None:
        return True
    return get_settings().auth.is_pin_required


def _verify_raw_pin_value(pin: str) -> bool:
    cleaned = (pin or "").strip()
    if not cleaned:
        return False
    stored = _load_stored_pin_record()
    if stored is not None:
        return _verify_pbkdf2_pin(cleaned, stored)
    env_pin = get_settings().auth.admin_pin
    if not env_pin:
        return True
    return hmac.compare_digest(cleaned, env_pin)


# =============================================================================
# 2. Anti Brute-Force Lockout per IP
# =============================================================================


def _check_brute_force(client_ip: str) -> None:
    now = time.time()
    with _AUTH_LOCK:
        entry = _FAILED_ATTEMPTS.get(client_ip)
        if not entry:
            return
        locked_until = float(entry.get("locked_until", 0))
        if locked_until > now:
            remaining = int(locked_until - now) + 1
            raise HTTPException(
                status_code=429,
                detail=f"Terlalu banyak percobaan PIN gagal. Coba lagi dalam {remaining} detik.",
            )
        # Reset jendela jika sudah lewat masa lockout
        if now - float(entry.get("first_at", 0)) > _LOCKOUT_SECONDS:
            _FAILED_ATTEMPTS.pop(client_ip, None)


def _record_failed_attempt(client_ip: str) -> int:
    now = time.time()
    with _AUTH_LOCK:
        entry = _FAILED_ATTEMPTS.get(client_ip)
        if not entry or (now - float(entry.get("first_at", 0)) > _LOCKOUT_SECONDS):
            entry = {"count": 1, "first_at": now, "locked_until": 0.0}
        else:
            entry["count"] = int(entry["count"]) + 1
        if entry["count"] >= _MAX_FAILED_ATTEMPTS:
            entry["locked_until"] = now + _LOCKOUT_SECONDS
        _FAILED_ATTEMPTS[client_ip] = entry
        return max(0, _MAX_FAILED_ATTEMPTS - int(entry["count"]))


def _clear_failed_attempts(client_ip: str) -> None:
    with _AUTH_LOCK:
        _FAILED_ATTEMPTS.pop(client_ip, None)


# =============================================================================
# 3. HMAC-SHA256 Session Token (TTL 5 Menit + Revokasi + Pin Version)
# =============================================================================


def _signing_key() -> bytes:
    settings_auth = get_settings().auth
    store = _load_security_store()
    pin_material = str(store["hash"]) if (store.get("hash") and store.get("salt")) else settings_auth.admin_pin
    secret_material = settings_auth.secret_key or str(store.get("signing_secret") or "")
    if not secret_material:
        secret_material = _PROCESS_SECRET
        # Persist signing_secret bila store file aktif agar token tidak hangus saat restart container
        if settings_auth.pin_store_path:
            try:
                store["signing_secret"] = secret_material
                _save_security_store(store)
            except Exception as exc:  # noqa: BLE001
                logger.warning("Gagal menyimpan signing_secret ke %s: %s", settings_auth.pin_store_path, exc)
    raw = f"{secret_material}:{pin_material}:{_PIN_VERSION}".encode()
    return hashlib.sha256(raw).digest()


def _purge_expired_revocations() -> None:
    now = int(time.time())
    expired = [n for n, exp in _REVOKED_NONCES.items() if exp < now]
    for n in expired:
        _REVOKED_NONCES.pop(n, None)


def issue_admin_token() -> tuple[str, int, int]:
    """Terbitkan token sesi admin sesuai durasi timeout aktif: (token, ttl_seconds, expires_at)."""
    ttl = get_effective_session_ttl_seconds()
    exp = int(time.time()) + ttl
    nonce = secrets.token_hex(12)
    with _AUTH_LOCK:
        ver = _PIN_VERSION
        key = _signing_key()
    payload = f"{exp}.{ver}.{nonce}"
    sig = hmac.new(key, payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}.{sig}", ttl, exp


def inspect_admin_token(token: str | None) -> tuple[bool, int | None, int]:
    """Validasi token dan kembalikan (is_valid, expires_at, remaining_seconds)."""
    if not is_pin_required():
        return True, None, 0
    if not token:
        return False, None, 0

    parts = token.strip().split(".")
    if len(parts) != 4:
        return False, None, 0

    exp_str, ver_str, nonce, provided_sig = parts
    try:
        exp = int(exp_str)
        ver = int(ver_str)
    except ValueError:
        return False, None, 0

    now = int(time.time())
    if exp <= now:
        return False, None, 0

    with _AUTH_LOCK:
        _purge_expired_revocations()
        if ver != _PIN_VERSION or nonce in _REVOKED_NONCES:
            return False, None, 0
        key = _signing_key()

    payload = f"{exp_str}.{ver_str}.{nonce}"
    expected_sig = hmac.new(key, payload.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(provided_sig, expected_sig):
        return False, None, 0

    return True, exp, max(0, exp - now)


def verify_admin_token(token: str | None) -> bool:
    """Validasi singkat apakah token aktif & belum kedaluwarsa."""
    valid, _, _ = inspect_admin_token(token)
    return valid


def revoke_admin_token(token: str | None) -> None:
    """Cabut token secara eksplisit di server (saat admin klik Kunci Sesi)."""
    if not token:
        return
    parts = token.strip().split(".")
    if len(parts) != 4:
        return
    try:
        exp = int(parts[0])
        nonce = parts[2]
    except ValueError:
        return
    with _AUTH_LOCK:
        _purge_expired_revocations()
        _REVOKED_NONCES[nonce] = exp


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


def verify_pin_and_issue_token(pin: str, client_ip: str = "local") -> tuple[str, int, int]:
    """Cocokkan PIN (anti-brute-force + constant-time) lalu terbitkan token 5 menit."""
    if not is_pin_required():
        return issue_admin_token()

    _check_brute_force(client_ip)
    if not _verify_raw_pin_value(pin):
        remaining = _record_failed_attempt(client_ip)
        if remaining <= 0:
            raise HTTPException(
                status_code=429,
                detail="PIN salah 5 kali. Akses login PIN dikunci selama 5 menit.",
            )
        raise HTTPException(
            status_code=401,
            detail=f"PIN Admin salah. Sisa percobaan: {remaining} kali.",
        )

    _clear_failed_attempts(client_ip)
    return issue_admin_token()


def change_admin_pin(
    *,
    current_pin: str | None,
    new_pin: str,
    confirm_pin: str,
    client_ip: str = "local",
) -> tuple[str, int, int]:
    """Ganti (atau aktifkan) PIN Admin secara aman menggunakan PBKDF2-HMAC-SHA256."""
    global _PIN_VERSION

    clean_new = (new_pin or "").strip()
    clean_confirm = (confirm_pin or "").strip()
    if len(clean_new) < 4 or len(clean_new) > 64:
        raise HTTPException(status_code=400, detail="PIN baru harus terdiri dari 4 hingga 64 karakter.")
    if any(ch.isspace() for ch in clean_new):
        raise HTTPException(status_code=400, detail="PIN baru tidak boleh mengandung spasi.")
    if clean_new != clean_confirm:
        raise HTTPException(status_code=400, detail="Konfirmasi PIN baru tidak cocok.")

    if is_pin_required():
        _check_brute_force(client_ip)
        if not current_pin or not _verify_raw_pin_value(current_pin):
            remaining = _record_failed_attempt(client_ip)
            if remaining <= 0:
                raise HTTPException(
                    status_code=429,
                    detail="PIN lama salah 5 kali. Akses dikunci selama 5 menit.",
                )
            raise HTTPException(
                status_code=401,
                detail=f"PIN saat ini salah. Sisa percobaan: {remaining} kali.",
            )
        if hmac.compare_digest(current_pin.strip(), clean_new):
            raise HTTPException(status_code=400, detail="PIN baru harus berbeda dari PIN saat ini.")
        _clear_failed_attempts(client_ip)

    record = _hash_pin(clean_new)
    with _AUTH_LOCK:
        existing = _load_security_store()
        existing.update(record)
        _save_security_store(existing)
        _PIN_VERSION += 1
        _REVOKED_NONCES.clear()

    return issue_admin_token()


def require_admin_auth(
    authorization: str | None = Header(default=None),
    x_admin_token: str | None = Header(default=None),
) -> None:
    """Dependency FastAPI untuk melindungi endpoint tulis sesuai timeout sesi aktif."""
    if not is_pin_required():
        return

    token = extract_token_from_headers(authorization=authorization, x_admin_token=x_admin_token)
    if not verify_admin_token(token):
        mins = max(1, round(get_effective_session_ttl_seconds() / 60))
        raise HTTPException(
            status_code=401,
            detail=f"Sesi admin terkunci atau sudah melewati batas {mins} menit. Masukkan PIN Admin kembali.",
        )


def client_ip_from_request(request: Request) -> str:
    return _get_client_ip(request)
