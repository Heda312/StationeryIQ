"""Router API v1 — Kontrak Resmi untuk Integrasi Frontend Modern (RAG Chat & Inventory)."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, HTTPException, Query

from app.core.config import get_settings
from app.db import chat_log_repo, get_db_mode, inventory_repo
from app.rag.pipeline import run_chat_pipeline
from app.schemas.chat import (
    ChatHistoryResponse,
    ChatRequest,
    ChatResponse,
)
from app.schemas.common import HealthResponse
from app.schemas.inventory import (
    CategoriesResponse,
    LowStockResponse,
    ProductsResponse,
)

router = APIRouter(prefix="/api/v1")


@router.get("/health", response_model=HealthResponse, tags=["Health"])
def health_v1() -> HealthResponse:
    settings = get_settings()
    return HealthResponse(
        status="ok",
        db=get_db_mode(),
        embedding_provider=settings.embedding.active.provider,
        embedding_model=settings.embedding.active.model,
        llm_provider=settings.llm.active.provider,
        llm_model=settings.llm.active.model,
    )


@router.post("/chat", response_model=ChatResponse, tags=["RAG Chat"])
async def chat_v1(payload: ChatRequest) -> ChatResponse:
    result = await run_chat_pipeline(
        session_id=payload.session_id,
        user_query=payload.message,
        llm_override=payload.llm.model_dump(exclude_none=True) if payload.llm else None,
    )
    return ChatResponse(**result)


@router.get("/chat/history", response_model=ChatHistoryResponse, tags=["RAG Chat"])
async def chat_history_v1(
    session_id: str = Query(..., min_length=1, max_length=128, description="ID sesi percakapan."),
    limit: int = Query(default=20, ge=1, le=100, description="Maksimal jumlah riwayat."),
) -> ChatHistoryResponse:
    try:
        rows = await asyncio.to_thread(chat_log_repo.fetch_session_history, session_id, limit)
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail="Gagal membaca riwayat percakapan. Coba lagi.",
        ) from exc
    return ChatHistoryResponse(session_id=session_id.strip(), count=len(rows), items=rows)


@router.get("/categories", response_model=CategoriesResponse, tags=["Inventory"])
async def list_categories_v1() -> CategoriesResponse:
    try:
        items = await asyncio.to_thread(inventory_repo.fetch_kategori)
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail="Gagal membaca daftar kategori. Coba lagi.",
        ) from exc
    return CategoriesResponse(count=len(items), items=items)


@router.get("/products", response_model=ProductsResponse, tags=["Inventory"])
async def list_products_v1(
    q: str | None = Query(default=None, max_length=200, description="Filter pencarian nama/merk/varian."),
    category: str | None = Query(default=None, max_length=100, description="Filter nama kategori persis."),
    dataset_type: str | None = Query(default=None, description="Filter katalog: ATK atau SERAGAM."),
    limit: int = Query(default=100, ge=1, le=1000, description="Maksimal jumlah item yang dikembalikan."),
) -> ProductsResponse:
    try:
        rows = await asyncio.to_thread(inventory_repo.fetch_stok, q)
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail="Gagal membaca data produk inventaris. Coba lagi.",
        ) from exc

    if category and category.strip():
        cat_lower = category.strip().lower()
        rows = [r for r in rows if str(r.get("category") or "").strip().lower() == cat_lower]
    if dataset_type and dataset_type.strip():
        ds_upper = dataset_type.strip().upper()
        rows = [r for r in rows if str(r.get("dataset_type") or "").strip().upper() == ds_upper]

    sliced = rows[:limit]
    return ProductsResponse(count=len(sliced), items=sliced)


@router.get("/products/low-stock", response_model=LowStockResponse, tags=["Inventory"])
async def low_stock_v1(
    limit: int = Query(default=50, ge=1, le=200, description="Maksimal jumlah varian stok menipis."),
) -> LowStockResponse:
    try:
        rows = await asyncio.to_thread(inventory_repo.fetch_low_stock, limit)
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail="Gagal membaca daftar stok menipis. Coba lagi.",
        ) from exc
    return LowStockResponse(count=len(rows), items=rows)
