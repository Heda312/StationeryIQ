"""Router Legacy — Dipertahankan untuk kompatibilitas mundur dengan frontend skeleton awal."""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, HTTPException

from app.core.config import get_settings
from app.db import get_db_mode, inventory_repo
from app.rag.pipeline import run_chat_pipeline
from app.schemas.chat import LegacyChatRequest, LegacyChatResponse
from app.schemas.common import HealthResponse

router = APIRouter(tags=["Legacy"])


@router.get("/health", response_model=HealthResponse)
def health_legacy() -> HealthResponse:
    settings = get_settings()
    return HealthResponse(
        status="ok",
        db=get_db_mode(),
        embedding_provider=settings.embedding.active.provider,
        embedding_model=settings.embedding.active.model,
        llm_provider=settings.llm.active.provider,
        llm_model=settings.llm.active.model,
    )


@router.get("/stok")
async def list_stok_legacy(q: str | None = None) -> dict[str, Any]:
    try:
        items = await asyncio.to_thread(inventory_repo.fetch_stok, q)
        return {"items": items}
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail="Gagal membaca data stok. Coba lagi.",
        ) from exc


@router.get("/kategori")
async def list_kategori_legacy() -> dict[str, list[str]]:
    try:
        items = await asyncio.to_thread(inventory_repo.fetch_kategori)
        return {"items": items}
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail="Gagal membaca kategori. Coba lagi.",
        ) from exc


@router.post("/chat", response_model=LegacyChatResponse)
async def chat_legacy(payload: LegacyChatRequest) -> LegacyChatResponse:
    result = await run_chat_pipeline(
        session_id=payload.session_id,
        user_query=payload.message,
        llm_override=payload.llm.model_dump(exclude_none=True) if payload.llm else None,
    )
    return LegacyChatResponse(
        reply=result["answer"],
        answer=result["answer"],
        status=result["status"],
        matched_products=result["matched_products"],
        meta=result["meta"],
    )
