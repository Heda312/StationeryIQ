"""Orkestrator Utama Pipeline RAG: Guardrail -> History -> Retrieval -> Prompt -> LLM -> Audit Log."""

from __future__ import annotations

import asyncio
import logging
import re
import time
from typing import Any

from app.core.config import get_settings
from app.db.chat_log_repo import fetch_recent_turns, insert_chat_log
from app.domain.inventory import to_matched_product_dict
from app.rag.embeddings import EmbeddingError
from app.rag.llm import generate_llm_reply
from app.rag.prompts import (
    INVALID_QUERY_REPLY,
    build_db_fallback_answer,
    build_rag_messages,
)
from app.rag.retriever import RetrievalError, retrieve_inventory

logger = logging.getLogger("stationeryiq.rag.pipeline")


def is_invalid_query(query: str | None) -> bool:
    """Guardrail input kosong, terlalu pendek (< 2 huruf/angka), atau simbol acak."""
    cleaned = re.sub(r"[^a-zA-Z0-9]", "", query or "")
    return len(cleaned) < 2


def _pick_last_user_query(history: list[dict[str, Any]]) -> str | None:
    """Ambil query bermakna terakhir dari histori untuk membantu pertanyaan lanjutan singkat."""
    for turn in reversed(history):
        q = str(turn.get("user_query") or "").strip()
        if q and not is_invalid_query(q):
            return q
    return None


async def run_chat_pipeline(
    session_id: str | None,
    user_query: str,
    top_k: int | None = None,
    llm_override: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Jalankan pipeline RAG end-to-end dan kembalikan payload sesuai kontrak ChatResponse."""
    t0 = time.perf_counter()
    settings = get_settings()
    effective_top_k = settings.rag.top_k if top_k is None else int(top_k)
    cfg = settings.llm.resolve(llm_override)
    cleaned_query = (user_query or "").strip()

    # 1. Guardrail 1: input kosong / terlalu pendek / simbol acak (hemat kuota embedding & LLM)
    if is_invalid_query(cleaned_query):
        latency_ms = int((time.perf_counter() - t0) * 1000)
        return {
            "status": "success",
            "answer": INVALID_QUERY_REPLY,
            "matched_products": [],
            "meta": {
                "model": cfg.model,
                "provider": cfg.provider,
                "latency_ms": latency_ms,
                "is_fallback": True,
            },
        }

    # 2. Ambil maks N riwayat terakhir sesi (jika session_id diberikan)
    history = await asyncio.to_thread(
        fetch_recent_turns,
        session_id,
        settings.rag.max_history_turns,
    )

    # 3. Hybrid retrieval di Supabase (+ ekspansi konteks dari histori jika hasil awal kosong)
    try:
        items, filters = await asyncio.to_thread(retrieve_inventory, cleaned_query, effective_top_k)

        if not items and history:
            prev_query = _pick_last_user_query(history)
            if prev_query and prev_query.lower() != cleaned_query.lower():
                combined_query = f"{prev_query} {cleaned_query}"
                retry_items, retry_filters = await asyncio.to_thread(
                    retrieve_inventory,
                    combined_query,
                    effective_top_k,
                )
                if retry_items:
                    items = retry_items
                    filters = retry_filters
                    filters["history_followup"] = True
    except (EmbeddingError, RetrievalError, RuntimeError) as exc:
        logger.error("Retrieval pipeline error: %s", exc)
        latency_ms = int((time.perf_counter() - t0) * 1000)
        error_reply = (
            "Maaf, layanan pencarian katalog sedang mengalami kendala koneksi sementara. "
            "Silakan coba lagi beberapa saat lagi."
        )
        await asyncio.to_thread(
            insert_chat_log,
            session_id,
            cleaned_query,
            {},
            [],
            error_reply,
            cfg.model,
            latency_ms,
            True,
        )
        return {
            "status": "error",
            "answer": error_reply,
            "matched_products": [],
            "meta": {
                "model": cfg.model,
                "provider": cfg.provider,
                "latency_ms": latency_ms,
                "is_fallback": True,
            },
        }

    # 4. Guardrail 2: produk tidak ditemukan -> fallback sopan tanpa membuang kuota LLM
    if not items:
        fallback_reply = (
            f'Maaf, barang untuk pencarian "{cleaned_query}" tidak ditemukan di katalog Toko Anugrah. '
            "Coba sebutkan nama produk, merk, kategori (ATK/seragam), atau ukuran yang lebih spesifik."
        )
        latency_ms = int((time.perf_counter() - t0) * 1000)
        await asyncio.to_thread(
            insert_chat_log,
            session_id,
            cleaned_query,
            filters,
            [],
            fallback_reply,
            cfg.model,
            latency_ms,
            True,
        )
        return {
            "status": "success",
            "answer": fallback_reply,
            "matched_products": [],
            "meta": {
                "model": cfg.model,
                "provider": cfg.provider,
                "latency_ms": latency_ms,
                "is_fallback": True,
            },
        }

    # 5. Bangun prompt anti-halusinasi + panggil LLM (Local / API + fallback aman data DB)
    messages = build_rag_messages(
        cleaned_query,
        items,
        history=history,
        filters=filters,
        max_history_turns=settings.rag.max_history_turns,
    )
    allow_api_fallback = settings.llm.fallback_to_api and not llm_override
    used_cfg = cfg
    try:
        answer, used_cfg = await generate_llm_reply(
            messages,
            cfg,
            llm_settings=settings.llm,
            allow_api_fallback=allow_api_fallback,
        )
        is_fallback = False
    except Exception:  # noqa: BLE001
        answer = build_db_fallback_answer(items, filters=filters)
        is_fallback = True

    latency_ms = int((time.perf_counter() - t0) * 1000)
    await asyncio.to_thread(
        insert_chat_log,
        session_id,
        cleaned_query,
        filters,
        items,
        answer,
        used_cfg.model,
        latency_ms,
        is_fallback,
    )

    return {
        "status": "success",
        "answer": answer,
        "matched_products": [to_matched_product_dict(i) for i in items],
        "meta": {
            "model": used_cfg.model,
            "provider": used_cfg.provider,
            "latency_ms": latency_ms,
            "is_fallback": is_fallback,
        },
    }
