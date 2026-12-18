"""Manajemen isolasi sesi anonim (multi-session tanpa akun) berbasis `X-Client-Id` / cookie.

Desain:
- Aplikasi tidak memerlukan akun/login, namun setiap browser/perangkat memiliki `client_id`
  anonim unik (format: `^[a-zA-Z0-9-]{6,64}$`, tanpa karakter wildcard SQL `_` atau `%`).
- Seluruh `session_id` chat dinamespace-kan sebagai `<client_id>.<chat_token>` sehingga:
  1. Riwayat & daftar sesi (`/api/v1/chat/sessions` & `/api/v1/chat/history`) terisolasi ketat
     per browser/perangkat tanpa perlu migrasi skema tabel `rag_chat_logs`.
  2. Auto-rotasi 15 request mempertahankan prefix `<client_id>.` agar sesi baru tetap milik
     perangkat yang sama.
  3. Pending CRUD action chatbot & batch preview impor CSV/Excel terikat ke `client_id`
     pembuatnya sehingga sesi lain tidak dapat mengeksekusi/membatalkan aksi milik orang lain.
- Jika header `X-Client-Id` dan cookie tidak dikirim (mis. curl/Swagger/test lama), fungsi
  tetap berjalan kompatibel secara mundur.
"""

from __future__ import annotations

import re
import uuid

from fastapi import Cookie, Header, HTTPException

CLIENT_ID_COOKIE_NAME = "stationeryiq_client_id"
_CLIENT_ID_RE = re.compile(r"^[a-zA-Z0-9-]{6,64}$")
_MAX_SESSION_ID_LEN = 128


def normalize_client_id(raw: str | None) -> str | None:
    """Validasi dan bersihkan nilai `client_id`; kembalikan None jika kosong."""
    if raw is None:
        return None
    cleaned = raw.strip()
    if not cleaned:
        return None
    if not _CLIENT_ID_RE.match(cleaned):
        raise HTTPException(
            status_code=400,
            detail="Format X-Client-Id tidak valid (gunakan 6-64 karakter huruf, angka, atau tanda '-').",
        )
    return cleaned


def optional_client_id(
    x_client_id: str | None = Header(default=None, alias="X-Client-Id"),
    cookie_client_id: str | None = Cookie(default=None, alias=CLIENT_ID_COOKIE_NAME),
) -> str | None:
    """Dependency FastAPI untuk mengekstrak `client_id` anonim dari header atau cookie."""
    if x_client_id and x_client_id.strip():
        return normalize_client_id(x_client_id)
    if cookie_client_id and cookie_client_id.strip():
        return normalize_client_id(cookie_client_id)
    return None


def extract_client_prefix(session_id: str | None) -> str | None:
    """Ambil prefix `client_id` dari `session_id` berformat `<client_id>.<chat_token>`."""
    cleaned = (session_id or "").strip()
    if "." not in cleaned:
        return None
    prefix, _, rest = cleaned.partition(".")
    if rest and _CLIENT_ID_RE.match(prefix):
        return prefix
    return None


def session_belongs_to_client(client_id: str | None, session_id: str | None) -> bool:
    """Periksa apakah `session_id` berada dalam kepemilikan `client_id`."""
    if not client_id:
        return True
    cleaned = (session_id or "").strip()
    if not cleaned:
        return False
    return cleaned.startswith(f"{client_id}.")


def assert_session_owner(client_id: str | None, session_id: str | None) -> None:
    """Tolak akses 403 bila `client_id` mencoba membaca/mengakses sesi milik browser lain."""
    if client_id and not session_belongs_to_client(client_id, session_id):
        raise HTTPException(
            status_code=403,
            detail="Sesi percakapan ini bukan milik sesi browser Anda.",
        )


def scope_session_id(client_id: str | None, session_id: str | None) -> str:
    """Pastikan `session_id` terikat ke `client_id` aktif (atau buat baru bila kosong)."""
    cleaned = (session_id or "").strip()
    if not client_id:
        return cleaned or f"anugrah-{uuid.uuid4()}"

    prefix = f"{client_id}."
    if not cleaned:
        return f"{prefix}{uuid.uuid4().hex[:12]}"

    if cleaned.startswith(prefix):
        return cleaned

    # Jika session_id sudah memiliki prefix client lain (`<other_client>.<chat>`), tolak!
    other_owner = extract_client_prefix(cleaned)
    if other_owner and other_owner != client_id:
        raise HTTPException(
            status_code=403,
            detail="Sesi percakapan ini milik perangkat/sesi lain dan tidak dapat diakses.",
        )

    # Session lama tanpa namespace -> bungkus aman dengan prefix client aktif
    scoped = f"{prefix}{cleaned}"
    return scoped[:_MAX_SESSION_ID_LEN]


def rotate_session_id(client_id: str | None, current_session_id: str | None = None) -> str:
    """Buat `session_id` baru saat auto-rotasi 15 request sambil mempertahankan `client_id`."""
    owner = client_id or extract_client_prefix(current_session_id)
    if owner:
        return f"{owner}.{uuid.uuid4().hex[:12]}"
    return f"anugrah-{uuid.uuid4()}"
