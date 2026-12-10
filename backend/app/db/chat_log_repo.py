"""Repository akses tabel `public.rag_chat_logs` (riwayat percakapan & audit log RAG)."""

from __future__ import annotations

import logging
from typing import Any

from app.core.config import get_settings
from app.db.client import get_supabase_client

logger = logging.getLogger("stationeryiq.db.chat_logs")


def fetch_recent_turns(
    session_id: str | None,
    limit: int | None = None,
) -> list[dict[str, Any]]:
    """Ambil maks N riwayat percakapan terakhir untuk konteks LLM (urut kronologis lama -> baru)."""
    if not session_id or not session_id.strip():
        return []
    client = get_supabase_client()
    if client is None:
        return []

    max_turns = get_settings().rag.max_history_turns
    effective_limit = max(1, min(limit if limit is not None else max_turns, max_turns))

    try:
        res = (
            client.table("rag_chat_logs")
            .select("user_query,bot_reply,is_fallback,created_at")
            .eq("session_id", session_id.strip())
            .eq("is_fallback", False)
            .order("created_at", desc=True)
            .limit(effective_limit)
            .execute()
        )
        rows = res.data or []
        rows.reverse()
        return rows
    except Exception as exc:  # noqa: BLE001
        logger.warning("Gagal membaca riwayat chat sesi %s: %s", session_id, exc)
        return []


def fetch_session_history(session_id: str, limit: int = 20) -> list[dict[str, Any]]:
    """Ambil daftar riwayat percakapan lengkap untuk endpoint `/api/v1/chat/history` (terbaru dulu)."""
    clean_sid = (session_id or "").strip()
    if not clean_sid:
        return []
    client = get_supabase_client()
    if client is None:
        return []

    capped_limit = max(1, min(int(limit), 100))
    res = (
        client.table("rag_chat_logs")
        .select(
            "id,session_id,user_query,extracted_filters,retrieved_variant_ids,"
            "bot_reply,model_name,latency_ms,is_fallback,created_at"
        )
        .eq("session_id", clean_sid)
        .order("created_at", desc=True)
        .limit(capped_limit)
        .execute()
    )
    return res.data or []


def insert_chat_log(
    session_id: str | None,
    user_query: str,
    extracted_filters: dict[str, Any],
    items: list[dict[str, Any]],
    bot_reply: str,
    model_name: str,
    latency_ms: int,
    is_fallback: bool,
) -> None:
    """Simpan log interaksi ke `public.rag_chat_logs` tanpa menggagalkan respons utama bila gagal."""
    client = get_supabase_client()
    if client is None:
        return
    try:
        client.table("rag_chat_logs").insert(
            {
                "session_id": session_id.strip() if session_id and session_id.strip() else None,
                "user_query": user_query,
                "extracted_filters": extracted_filters,
                "retrieved_variant_ids": [
                    str(item["variant_id"]) for item in items if item.get("variant_id")
                ],
                "bot_reply": bot_reply,
                "model_name": model_name,
                "latency_ms": latency_ms,
                "is_fallback": is_fallback,
            }
        ).execute()
    except Exception as exc:  # noqa: BLE001
        logger.warning("Gagal menyimpan log ke rag_chat_logs: %s", exc)
