"""Orkestrator Pipeline Dual-Intent: Guardrail -> History -> Intent Router -> RAG/Chat -> Audit Log."""

from __future__ import annotations

import asyncio
import logging
import re
import time
from typing import Any, Literal

from app import sessions
from app.config import LLMEndpointConfig, get_settings
from app.database import count_session_turns, fetch_recent_turns, insert_chat_log
from app.domain import to_matched_product_dict
from app.rag.clients import EmbeddingError, generate_llm_reply
from app.rag.crud_actions import plan_crud_proposal
from app.rag.intent import IntentType, classify_intent
from app.rag.prompts import (
    GENERAL_FALLBACK_REPLY,
    INVALID_QUERY_REPLY,
    build_db_fallback_answer,
    build_general_messages,
    build_rag_messages,
)
from app.rag.retriever import RetrievalError, retrieve_inventory

logger = logging.getLogger("stationeryiq.rag.pipeline")


def is_invalid_query(query: str | None) -> bool:
    """Guardrail 1: tolak input kosong, < 2 karakter alfanumerik, atau simbol acak."""
    return len(re.sub(r"[^a-zA-Z0-9]", "", query or "")) < 2


def _pick_last_user_query(history: list[dict[str, Any]]) -> str | None:
    for turn in reversed(history):
        q = str(turn.get("user_query") or "").strip()
        if q and not is_invalid_query(q):
            return q
    return None


async def _finish(
    *,
    t0: float,
    cfg: LLMEndpointConfig,
    intent: IntentType,
    answer: str,
    items: list[dict[str, Any]],
    is_fallback: bool,
    status: Literal["success", "error"] = "success",
    log_session_id: str | None = None,
    log_query: str | None = None,
    log_filters: dict[str, Any] | None = None,
    write_log: bool = True,
    pending_action: dict[str, Any] | None = None,
    active_session_id: str | None = None,
    session_request_count: int = 0,
    max_session_requests: int = 15,
    session_rotated: bool = False,
) -> dict[str, Any]:
    """Bangun payload ChatResponse seragam dan simpan audit log secara non-blocking."""
    latency_ms = int((time.perf_counter() - t0) * 1000)
    if write_log and log_query is not None:
        await asyncio.to_thread(
            insert_chat_log,
            log_session_id,
            log_query,
            log_filters or {},
            items,
            answer,
            cfg.model,
            latency_ms,
            is_fallback,
        )
    return {
        "status": status,
        "answer": answer,
        "matched_products": [to_matched_product_dict(i) for i in items],
        "meta": {
            "model": cfg.model,
            "provider": cfg.provider,
            "intent": intent,
            "latency_ms": latency_ms,
            "is_fallback": is_fallback,
            "session_id": active_session_id,
            "session_request_count": session_request_count,
            "max_session_requests": max_session_requests,
            "session_rotated": session_rotated,
            "session_limit_reached": session_request_count >= max_session_requests,
        },
        "pending_action": pending_action,
    }


async def run_chat_pipeline(
    session_id: str | None,
    user_query: str,
    top_k: int | None = None,
    llm_override: dict[str, Any] | None = None,
    client_id: str | None = None,
) -> dict[str, Any]:
    """Jalankan pipeline Dual-Intent end-to-end sesuai kontrak ChatResponse."""
    t0 = time.perf_counter()
    settings = get_settings()
    effective_top_k = settings.rag.top_k if top_k is None else int(top_k)
    cfg = settings.llm.resolve(llm_override)
    cleaned_query = (user_query or "").strip()
    max_session_requests = max(1, int(settings.rag.max_session_requests))
    had_incoming_session = bool(session_id and session_id.strip())
    active_session_id = sessions.scope_session_id(client_id, session_id)
    session_rotated = False

    # 1. Guardrail 1: input tidak valid (hemat embedding & LLM)
    if is_invalid_query(cleaned_query):
        return await _finish(
            t0=t0,
            cfg=cfg,
            intent="general",
            answer=INVALID_QUERY_REPLY,
            items=[],
            is_fallback=True,
            write_log=False,
            active_session_id=active_session_id,
            session_request_count=0,
            max_session_requests=max_session_requests,
            session_rotated=False,
        )

    # 2. Cek batas 15 request per sesi (rotasi otomatis agar konteks tetap hemat token)
    prior_turns = (
        await asyncio.to_thread(count_session_turns, active_session_id)
        if had_incoming_session
        else 0
    )
    if prior_turns >= max_session_requests:
        active_session_id = sessions.rotate_session_id(client_id, active_session_id)
        session_rotated = True
        prior_turns = 0
        history: list[dict[str, Any]] = []
    else:
        history = await asyncio.to_thread(
            fetch_recent_turns,
            active_session_id,
            settings.rag.max_history_turns,
        )
    next_turn_count = prior_turns + 1
    decision = classify_intent(cleaned_query, history=history)
    allow_api_fallback = settings.llm.fallback_to_api and not llm_override

    # 3.0. Jalur Inventory CRUD: siapkan proposal + kartu konfirmasi wajib (TIDAK langsung menulis ke DB)
    if decision.intent == "inventory_crud":
        used_cfg = cfg
        try:
            answer, pending_action, matched_items, used_cfg = await plan_crud_proposal(
                session_id=active_session_id,
                client_id=client_id,
                user_query=cleaned_query,
                history=history,
                cfg=cfg,
                llm_settings=settings.llm,
                allow_api_fallback=allow_api_fallback,
            )
            is_fallback = False
        except Exception as exc:  # noqa: BLE001
            logger.error("CRUD proposal planning error: %s", exc)
            answer = (
                "Maaf, layanan AI sedang mengalami kendala saat menyusun pratinjau perubahan data. "
                "Anda dapat melakukan perubahan langsung melalui menu Manajemen Inventory."
            )
            pending_action = None
            matched_items = []
            is_fallback = True

        return await _finish(
            t0=t0,
            cfg=used_cfg,
            intent="inventory_crud",
            answer=answer,
            items=matched_items,
            is_fallback=is_fallback,
            log_session_id=active_session_id,
            log_query=cleaned_query,
            log_filters={
                "intent": "inventory_crud",
                "intent_reason": decision.reason,
                "action_id": pending_action["action_id"] if pending_action else None,
            },
            pending_action=pending_action,
            active_session_id=active_session_id,
            session_request_count=next_turn_count,
            max_session_requests=max_session_requests,
            session_rotated=session_rotated,
        )

    # 3A. Jalur General: Chat Bisnis/Toko (+ opsional Soft-RAG untuk rekomendasi)
    if decision.intent == "general":
        soft_items: list[dict[str, Any]] = []
        general_filters: dict[str, Any] = {
            "intent": "general",
            "intent_reason": decision.reason,
            "soft_rag": decision.use_soft_rag,
        }
        if decision.use_soft_rag:
            try:
                soft_items, retrieved_filters = await asyncio.to_thread(
                    retrieve_inventory, cleaned_query, effective_top_k
                )
                general_filters.update(retrieved_filters)
                general_filters["intent"] = "general"
            except (EmbeddingError, RetrievalError, RuntimeError) as exc:
                logger.warning("Soft-RAG dilewati karena error: %s", exc)

        messages = build_general_messages(
            cleaned_query,
            history=history,
            items=soft_items or None,
            max_history_turns=settings.rag.max_history_turns,
        )
        used_cfg = cfg
        try:
            answer, used_cfg = await generate_llm_reply(
                messages, cfg, llm_settings=settings.llm, allow_api_fallback=allow_api_fallback
            )
            is_fallback = False
        except Exception:  # noqa: BLE001
            answer, is_fallback = GENERAL_FALLBACK_REPLY, True

        return await _finish(
            t0=t0,
            cfg=used_cfg,
            intent="general",
            answer=answer,
            items=soft_items,
            is_fallback=is_fallback,
            log_session_id=active_session_id,
            log_query=cleaned_query,
            log_filters=general_filters,
            active_session_id=active_session_id,
            session_request_count=next_turn_count,
            max_session_requests=max_session_requests,
            session_rotated=session_rotated,
        )

    # 3B. Jalur Inventory: Hybrid retrieval di Supabase (+ ekspansi follow-up histori)
    try:
        items, filters = await asyncio.to_thread(retrieve_inventory, cleaned_query, effective_top_k)
        if not items and history:
            prev_query = _pick_last_user_query(history)
            if prev_query and prev_query.lower() != cleaned_query.lower():
                retry_items, retry_filters = await asyncio.to_thread(
                    retrieve_inventory, f"{prev_query} {cleaned_query}", effective_top_k
                )
                if retry_items:
                    items, filters = retry_items, retry_filters
                    filters["history_followup"] = True
        filters.update({"intent": "inventory", "intent_reason": decision.reason})
    except (EmbeddingError, RetrievalError, RuntimeError) as exc:
        logger.error("Retrieval pipeline error: %s", exc)
        return await _finish(
            t0=t0,
            cfg=cfg,
            intent="inventory",
            status="error",
            answer=(
                "Maaf, layanan pencarian katalog sedang mengalami kendala koneksi sementara. "
                "Silakan coba lagi beberapa saat lagi."
            ),
            items=[],
            is_fallback=True,
            log_session_id=active_session_id,
            log_query=cleaned_query,
            log_filters={"intent": "inventory"},
            active_session_id=active_session_id,
            session_request_count=next_turn_count,
            max_session_requests=max_session_requests,
            session_rotated=session_rotated,
        )

    # 4. Guardrail 2: produk tidak ditemukan di katalog -> hentikan sebelum LLM
    if not items:
        return await _finish(
            t0=t0,
            cfg=cfg,
            intent="inventory",
            answer=(
                f'Maaf, barang untuk pencarian "{cleaned_query}" tidak ditemukan di katalog Toko Anugrah. '
                "Coba sebutkan nama produk, merk, kategori (ATK/seragam), atau ukuran yang lebih spesifik."
            ),
            items=[],
            is_fallback=True,
            log_session_id=active_session_id,
            log_query=cleaned_query,
            log_filters=filters,
            active_session_id=active_session_id,
            session_request_count=next_turn_count,
            max_session_requests=max_session_requests,
            session_rotated=session_rotated,
        )

    # 5. Bangun prompt anti-halusinasi + panggil LLM (+ fallback deterministik dari DB)
    messages = build_rag_messages(
        cleaned_query,
        items,
        history=history,
        filters=filters,
        max_history_turns=settings.rag.max_history_turns,
    )
    used_cfg = cfg
    try:
        answer, used_cfg = await generate_llm_reply(
            messages, cfg, llm_settings=settings.llm, allow_api_fallback=allow_api_fallback
        )
        is_fallback = False
    except Exception:  # noqa: BLE001
        answer, is_fallback = build_db_fallback_answer(items, filters=filters), True

    return await _finish(
        t0=t0,
        cfg=used_cfg,
        intent="inventory",
        answer=answer,
        items=items,
        is_fallback=is_fallback,
        log_session_id=active_session_id,
        log_query=cleaned_query,
        log_filters=filters,
        active_session_id=active_session_id,
        session_request_count=next_turn_count,
        max_session_requests=max_session_requests,
        session_rotated=session_rotated,
    )
