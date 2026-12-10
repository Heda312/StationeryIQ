"""Database & Repository Layer untuk Supabase (plus fallback data mock untuk dev/CI)."""

from app.db.chat_log_repo import (
    fetch_recent_turns,
    fetch_session_history,
    insert_chat_log,
)
from app.db.client import (
    clear_db_cache,
    fetch_all_rows,
    get_db_mode,
    get_supabase_client,
    require_supabase_client,
)
from app.db.inventory_repo import (
    call_hybrid_search_rpc,
    fetch_kategori,
    fetch_low_stock,
    fetch_stok,
)

__all__ = [
    "call_hybrid_search_rpc",
    "clear_db_cache",
    "fetch_all_rows",
    "fetch_kategori",
    "fetch_low_stock",
    "fetch_recent_turns",
    "fetch_session_history",
    "fetch_stok",
    "get_db_mode",
    "get_supabase_client",
    "insert_chat_log",
    "require_supabase_client",
]
