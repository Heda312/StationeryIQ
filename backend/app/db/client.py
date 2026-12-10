"""Manajemen koneksi singleton Supabase Client & helper pagination PostgREST."""

from __future__ import annotations

from functools import lru_cache
from typing import Any, Literal

from supabase import Client, create_client

from app.core.config import get_settings


@lru_cache(maxsize=1)
def get_supabase_client() -> Client | None:
    """Kembalikan singleton Supabase Client, atau None jika kredensial .env belum diisi."""
    sb_cfg = get_settings().supabase
    if not sb_cfg.is_configured:
        return None
    return create_client(sb_cfg.url, sb_cfg.key)


def require_supabase_client() -> Client:
    """Kembalikan Supabase Client atau raise RuntimeError jika kredensial kosong."""
    client = get_supabase_client()
    if client is None:
        raise RuntimeError(
            "Kredensial Supabase belum dikonfigurasi. "
            "Set SUPABASE_URL dan SUPABASE_SERVICE_ROLE_KEY / SUPABASE_SECRET_KEY / SUPABASE_KEY di .env."
        )
    return client


def clear_db_cache() -> None:
    """Bersihkan cache Supabase client (berguna saat pengujian unit test)."""
    get_supabase_client.cache_clear()


def get_db_mode() -> Literal["supabase", "mock"]:
    """Kembalikan 'supabase' bila kredensial terpasang, selain itu 'mock'."""
    return "supabase" if get_supabase_client() is not None else "mock"


def fetch_all_rows(
    client: Client,
    table: str,
    columns: str,
    page_size: int = 1000,
) -> list[dict[str, Any]]:
    """Ambil seluruh baris tabel dengan pagination range agar tidak terpotong limit 1000 PostgREST."""
    rows: list[dict[str, Any]] = []
    start = 0
    while True:
        res = client.table(table).select(columns).range(start, start + page_size - 1).execute()
        batch = res.data or []
        rows.extend(batch)
        if len(batch) < page_size:
            break
        start += page_size
    return rows
