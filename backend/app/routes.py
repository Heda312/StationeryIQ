"""Router API v1 — Kontrak Resmi untuk Integrasi Frontend (RAG Chat, Inventory CRUD, Impor/Ekspor, & Auth PIN)."""

from __future__ import annotations

import asyncio
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, UploadFile
from fastapi.responses import Response

from app import auth, database, inventory_service, sessions
from app.config import get_settings
from app.inventory_service import InventoryNotFoundError, InventoryValidationError
from app.rag import run_chat_pipeline
from app.rag.clients import EmbeddingError, ModelFetchError, fetch_available_models
from app.rag.crud_actions import cancel_pending_action, confirm_pending_action
from app.schemas import (
    ActionConfirmRequest,
    ActionExecutionResponse,
    AuthChangePinRequest,
    AuthLockResponse,
    AuthSettingsResponse,
    AuthSettingsUpdateRequest,
    AuthStatusResponse,
    AuthUnlockRequest,
    AuthUnlockResponse,
    CategoriesResponse,
    ChatHistoryResponse,
    ChatRequest,
    ChatResponse,
    ChatSessionsResponse,
    EmbeddingSyncResponse,
    HealthResponse,
    ImportCommitRequest,
    ImportCommitResponse,
    ImportPreviewResponse,
    InventoryCreateRequest,
    InventoryDeleteResponse,
    InventoryMutationResponse,
    InventoryUpdateRequest,
    LLMConfigResponse,
    LLMModelItem,
    LLMModelsFetchRequest,
    LLMModelsFetchResponse,
    LLMProfileSummary,
    LowStockResponse,
    ProductsResponse,
    StockAdjustRequest,
)

router = APIRouter(prefix="/api/v1")


# =============================================================================
# 1. Health & Auth PIN Opsional
# =============================================================================


@router.get("/health", response_model=HealthResponse, tags=["Health"])
def health_v1() -> HealthResponse:
    settings = get_settings()
    return HealthResponse(
        status="ok",
        db=database.get_db_mode(),
        embedding_provider=settings.embedding.active.provider,
        embedding_model=settings.embedding.active.model,
        llm_provider=settings.llm.active.provider,
        llm_model=settings.llm.active.model,
        pin_required=auth.is_pin_required(),
        missing_embeddings=database.count_missing_embeddings(),
    )


@router.get("/auth/status", response_model=AuthStatusResponse, tags=["Auth"])
def auth_status_v1(
    authorization: str | None = Header(default=None),
    x_admin_token: str | None = Header(default=None),
) -> AuthStatusResponse:
    token = auth.extract_token_from_headers(authorization=authorization, x_admin_token=x_admin_token)
    unlocked, expires_at, remaining = auth.inspect_admin_token(token)
    ttl_seconds = auth.get_effective_session_ttl_seconds()
    return AuthStatusResponse(
        pin_required=auth.is_pin_required(),
        unlocked=unlocked,
        expires_at=expires_at,
        remaining_seconds=remaining,
        session_ttl_seconds=ttl_seconds,
        session_ttl_minutes=max(1, round(ttl_seconds / 60)),
    )


@router.post("/auth/unlock", response_model=AuthUnlockResponse, tags=["Auth"])
def auth_unlock_v1(payload: AuthUnlockRequest, request: Request) -> AuthUnlockResponse:
    client_ip = auth.client_ip_from_request(request)
    token, expires_in, expires_at = auth.verify_pin_and_issue_token(payload.pin, client_ip=client_ip)
    return AuthUnlockResponse(status="ok", token=token, expires_in=expires_in, expires_at=expires_at)


@router.post("/auth/lock", response_model=AuthLockResponse, tags=["Auth"])
def auth_lock_v1(
    authorization: str | None = Header(default=None),
    x_admin_token: str | None = Header(default=None),
) -> AuthLockResponse:
    token = auth.extract_token_from_headers(authorization=authorization, x_admin_token=x_admin_token)
    auth.revoke_admin_token(token)
    return AuthLockResponse(status="ok", message="Sesi admin telah dikunci dan token dicabut.")


@router.post(
    "/auth/change-pin",
    response_model=AuthUnlockResponse,
    tags=["Auth"],
    dependencies=[Depends(auth.require_admin_auth)],
)
def auth_change_pin_v1(payload: AuthChangePinRequest, request: Request) -> AuthUnlockResponse:
    client_ip = auth.client_ip_from_request(request)
    token, expires_in, expires_at = auth.change_admin_pin(
        current_pin=payload.current_pin,
        new_pin=payload.new_pin,
        confirm_pin=payload.confirm_pin,
        client_ip=client_ip,
    )
    return AuthUnlockResponse(status="ok", token=token, expires_in=expires_in, expires_at=expires_at)


@router.put(
    "/auth/settings",
    response_model=AuthSettingsResponse,
    tags=["Auth"],
    dependencies=[Depends(auth.require_admin_auth)],
)
def auth_update_settings_v1(payload: AuthSettingsUpdateRequest) -> AuthSettingsResponse:
    mins, token, expires_in, expires_at = auth.update_session_ttl_minutes(payload.session_ttl_minutes)
    return AuthSettingsResponse(
        status="ok",
        session_ttl_minutes=mins,
        session_ttl_seconds=mins * 60,
        token=token,
        expires_in=expires_in,
        expires_at=expires_at,
    )


@router.get("/llm/config", response_model=LLMConfigResponse, tags=["AI Settings"])
def llm_config_v1() -> LLMConfigResponse:
    """Kembalikan ringkasan konfigurasi LLM default server (tanpa mengekspos API key)."""
    llm_cfg = get_settings().llm
    return LLMConfigResponse(
        default_provider=llm_cfg.default_provider,
        local=LLMProfileSummary(
            model=llm_cfg.local.model,
            base_url_configured=bool(llm_cfg.local.base_url),
            api_key_configured=True,
            base_url_hint=llm_cfg.local.base_url,
        ),
        api=LLMProfileSummary(
            model=llm_cfg.api.model,
            base_url_configured=bool(llm_cfg.api.base_url),
            api_key_configured=bool(llm_cfg.api.api_key),
            base_url_hint=llm_cfg.api.base_url,
        ),
    )


@router.post("/llm/models", response_model=LLMModelsFetchResponse, tags=["AI Settings"])
async def llm_fetch_models_v1(payload: LLMModelsFetchRequest) -> LLMModelsFetchResponse:
    """Ambil daftar model yang tersedia dari endpoint Local Ollama atau Cloud API BYOK."""
    settings = get_settings()
    resolved = settings.llm.resolve(payload.model_dump(exclude_none=True))
    try:
        items = await fetch_available_models(resolved)
    except ModelFetchError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return LLMModelsFetchResponse(
        status="ok",
        provider=resolved.provider,
        base_url=resolved.base_url,
        count=len(items),
        models=[LLMModelItem(**m) for m in items],
    )


# =============================================================================
# 2. RAG Chat & Safe Chatbot CRUD Confirmation
# =============================================================================


@router.post("/chat", response_model=ChatResponse, tags=["RAG Chat"])
async def chat_v1(
    payload: ChatRequest,
    client_id: str | None = Depends(sessions.optional_client_id),
) -> ChatResponse:
    result = await run_chat_pipeline(
        session_id=payload.session_id,
        user_query=payload.message,
        llm_override=payload.llm.model_dump(exclude_none=True) if payload.llm else None,
        client_id=client_id,
    )
    return ChatResponse(**result)


@router.post(
    "/chat/actions/{action_id}/confirm",
    response_model=ActionExecutionResponse,
    tags=["RAG Chat"],
    dependencies=[Depends(auth.require_admin_auth)],
)
async def confirm_chat_action_v1(
    action_id: str,
    payload: ActionConfirmRequest | None = None,
    client_id: str | None = Depends(sessions.optional_client_id),
) -> ActionExecutionResponse:
    req = payload or ActionConfirmRequest()
    try:
        res = await asyncio.to_thread(
            confirm_pending_action,
            action_id,
            session_id=req.session_id,
            client_id=client_id,
            confirm_delete=req.confirm_delete,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except InventoryNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except InventoryValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Gagal mengeksekusi perubahan ke database: {exc}",
        ) from exc
    return ActionExecutionResponse(**res)


@router.post(
    "/chat/actions/{action_id}/cancel",
    response_model=ActionExecutionResponse,
    tags=["RAG Chat"],
)
async def cancel_chat_action_v1(
    action_id: str,
    payload: ActionConfirmRequest | None = None,
    client_id: str | None = Depends(sessions.optional_client_id),
) -> ActionExecutionResponse:
    req = payload or ActionConfirmRequest()
    try:
        res = await asyncio.to_thread(
            cancel_pending_action,
            action_id,
            session_id=req.session_id,
            client_id=client_id,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except InventoryNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except InventoryValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return ActionExecutionResponse(**res)


@router.get("/chat/sessions", response_model=ChatSessionsResponse, tags=["RAG Chat"])
async def chat_sessions_v1(
    limit: int = Query(default=20, ge=1, le=50, description="Maksimal jumlah daftar sesi."),
    client_id: str | None = Depends(sessions.optional_client_id),
) -> ChatSessionsResponse:
    settings = get_settings()
    try:
        rows = await asyncio.to_thread(database.fetch_chat_sessions, limit, client_id)
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail="Gagal membaca daftar riwayat sesi chat. Coba lagi.",
        ) from exc
    return ChatSessionsResponse(
        count=len(rows),
        max_session_requests=settings.rag.max_session_requests,
        items=rows,
    )


@router.get("/chat/history", response_model=ChatHistoryResponse, tags=["RAG Chat"])
async def chat_history_v1(
    session_id: str = Query(
        ...,
        min_length=1,
        max_length=128,
        pattern=r"^[a-zA-Z0-9._-]+$",
        description="ID sesi percakapan.",
    ),
    limit: int = Query(default=20, ge=1, le=100, description="Maksimal jumlah riwayat."),
    client_id: str | None = Depends(sessions.optional_client_id),
) -> ChatHistoryResponse:
    sessions.assert_session_owner(client_id, session_id)
    try:
        rows = await asyncio.to_thread(database.fetch_session_history, session_id, limit)
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail="Gagal membaca riwayat percakapan. Coba lagi.",
        ) from exc
    return ChatHistoryResponse(session_id=session_id.strip(), count=len(rows), items=rows)


# =============================================================================
# 3. Inventory Read, Export, Import, Embedding Sync, & CRUD
# =============================================================================


@router.get("/categories", response_model=CategoriesResponse, tags=["Inventory"])
async def list_categories_v1() -> CategoriesResponse:
    try:
        items = await asyncio.to_thread(database.fetch_categories)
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
    stock_status: str | None = Query(default=None, description="Filter status stok: TERSEDIA, MENIPIS, HABIS."),
    limit: int = Query(default=100, ge=1, le=1000, description="Maksimal jumlah item yang dikembalikan."),
) -> ProductsResponse:
    try:
        rows = await asyncio.to_thread(database.fetch_products, q)
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail="Gagal membaca data produk inventaris. Coba lagi.",
        ) from exc

    rows = inventory_service.filter_inventory_rows(
        rows,
        category=category,
        dataset_type=dataset_type,
        stock_status=stock_status,
    )
    sliced = rows[:limit]
    return ProductsResponse(count=len(sliced), items=sliced)


@router.get("/products/low-stock", response_model=LowStockResponse, tags=["Inventory"])
async def low_stock_v1(
    limit: int = Query(default=50, ge=1, le=200, description="Maksimal jumlah varian stok menipis."),
) -> LowStockResponse:
    try:
        rows = await asyncio.to_thread(database.fetch_low_stock, limit)
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail="Gagal membaca daftar stok menipis. Coba lagi.",
        ) from exc
    return LowStockResponse(count=len(rows), items=rows)


@router.get("/products/export", tags=["Inventory"])
async def export_products_v1(
    format: Literal["csv", "xlsx"] = Query(default="xlsx", description="Format file ekspor: csv atau xlsx."),
    q: str | None = Query(default=None, max_length=200),
    category: str | None = Query(default=None, max_length=100),
    dataset_type: str | None = Query(default=None),
    stock_status: str | None = Query(default=None),
) -> Response:
    try:
        content, media_type, filename = await asyncio.to_thread(
            inventory_service.export_inventory_bytes,
            fmt=format,
            q=q,
            category=category,
            dataset_type=dataset_type,
            stock_status=stock_status,
        )
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Gagal mengekspor data inventory: {exc}") from exc

    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/products/import/template", tags=["Inventory"])
async def import_template_v1(
    format: Literal["csv", "xlsx"] = Query(default="xlsx", description="Format template: csv atau xlsx."),
) -> Response:
    content, media_type, filename = await asyncio.to_thread(
        inventory_service.build_template_bytes,
        fmt=format,
    )
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post(
    "/products/import/preview",
    response_model=ImportPreviewResponse,
    tags=["Inventory"],
    dependencies=[Depends(auth.require_admin_auth)],
)
async def import_preview_v1(
    file: UploadFile,
    client_id: str | None = Depends(sessions.optional_client_id),
) -> ImportPreviewResponse:
    raw = await file.read()
    try:
        res = await asyncio.to_thread(
            inventory_service.preview_import_file,
            file.filename or "import.csv",
            raw,
            client_id=client_id,
        )
    except InventoryValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Gagal memproses pratinjau file: {exc}") from exc
    return ImportPreviewResponse(**res)


@router.post(
    "/products/import/commit",
    response_model=ImportCommitResponse,
    tags=["Inventory"],
    dependencies=[Depends(auth.require_admin_auth)],
)
async def import_commit_v1(
    payload: ImportCommitRequest,
    client_id: str | None = Depends(sessions.optional_client_id),
) -> ImportCommitResponse:
    try:
        res = await asyncio.to_thread(
            inventory_service.commit_import_batch,
            payload.import_id,
            client_id=client_id,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except InventoryNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except InventoryValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Gagal menyimpan batch impor: {exc}") from exc
    return ImportCommitResponse(**res)


@router.post(
    "/products/sync-embeddings",
    response_model=EmbeddingSyncResponse,
    tags=["Inventory"],
    dependencies=[Depends(auth.require_admin_auth)],
)
async def sync_embeddings_v1(
    limit: int = Query(default=100, ge=1, le=500),
) -> EmbeddingSyncResponse:
    try:
        res = await asyncio.to_thread(inventory_service.sync_missing_embeddings, limit)
    except EmbeddingError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Gagal sinkronisasi embedding: {exc}") from exc
    return EmbeddingSyncResponse(**res)


@router.post(
    "/products",
    response_model=InventoryMutationResponse,
    status_code=201,
    tags=["Inventory"],
    dependencies=[Depends(auth.require_admin_auth)],
)
async def create_product_v1(payload: InventoryCreateRequest) -> InventoryMutationResponse:
    try:
        res = await asyncio.to_thread(inventory_service.create_inventory_item, payload.model_dump())
    except InventoryValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Gagal menambah barang baru: {exc}") from exc
    return InventoryMutationResponse(**res)


@router.put(
    "/products/{variant_id}",
    response_model=InventoryMutationResponse,
    tags=["Inventory"],
    dependencies=[Depends(auth.require_admin_auth)],
)
async def update_product_v1(
    variant_id: str,
    payload: InventoryUpdateRequest,
) -> InventoryMutationResponse:
    try:
        res = await asyncio.to_thread(
            inventory_service.update_inventory_item,
            variant_id,
            payload.model_dump(exclude_unset=True),
        )
    except InventoryNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except InventoryValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Gagal memperbarui data barang: {exc}") from exc
    return InventoryMutationResponse(**res)


@router.patch(
    "/products/{variant_id}/stock",
    response_model=InventoryMutationResponse,
    tags=["Inventory"],
    dependencies=[Depends(auth.require_admin_auth)],
)
async def adjust_stock_v1(
    variant_id: str,
    payload: StockAdjustRequest,
) -> InventoryMutationResponse:
    try:
        res = await asyncio.to_thread(
            inventory_service.adjust_inventory_stock,
            variant_id,
            mode=payload.mode,
            stock_store=payload.stock_store,
            stock_inv=payload.stock_inv,
            stock_home=payload.stock_home,
        )
    except InventoryNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except InventoryValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Gagal menyesuaikan stok: {exc}") from exc
    return InventoryMutationResponse(**res)


@router.delete(
    "/products/{variant_id}",
    response_model=InventoryDeleteResponse,
    tags=["Inventory"],
    dependencies=[Depends(auth.require_admin_auth)],
)
async def delete_product_v1(variant_id: str) -> InventoryDeleteResponse:
    try:
        res = await asyncio.to_thread(inventory_service.delete_inventory_item, variant_id)
    except InventoryNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Gagal menghapus varian: {exc}") from exc
    return InventoryDeleteResponse(**res)
