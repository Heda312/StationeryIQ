"""Kontrak Schema Pydantic terpusat untuk seluruh endpoint `/api/v1/*` StationeryIQ."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from app.domain import StockStatus


class HealthResponse(BaseModel):
    status: str = Field(..., examples=["ok"])
    db: str = Field(..., examples=["supabase"])
    embedding_provider: Literal["local", "api"] = Field(..., examples=["local"])
    embedding_model: str = Field(..., examples=["qwen3-embedding:0.6b"])
    llm_provider: Literal["local", "api"] = Field(..., examples=["api"])
    llm_model: str = Field(..., examples=["cbai/deepseek-v4.1-flash"])
    pin_required: bool = Field(default=False)
    missing_embeddings: int = Field(default=0)


class AuthStatusResponse(BaseModel):
    pin_required: bool
    unlocked: bool
    expires_at: int | None = None
    remaining_seconds: int = 0
    session_ttl_seconds: int = 600
    session_ttl_minutes: int = 10


class AuthUnlockRequest(BaseModel):
    pin: str = Field(..., min_length=1, max_length=128)


class AuthUnlockResponse(BaseModel):
    status: Literal["ok"] = "ok"
    token: str
    expires_in: int
    expires_at: int


class AuthChangePinRequest(BaseModel):
    current_pin: str | None = Field(default=None, max_length=128)
    new_pin: str = Field(..., min_length=4, max_length=64)
    confirm_pin: str = Field(..., min_length=4, max_length=64)


class AuthSettingsUpdateRequest(BaseModel):
    session_ttl_minutes: int = Field(..., ge=1, le=120, description="Durasi timeout sesi CRUD dalam menit (1–120).")


class AuthSettingsResponse(BaseModel):
    status: Literal["ok"] = "ok"
    session_ttl_minutes: int
    session_ttl_seconds: int
    token: str
    expires_in: int
    expires_at: int


class AuthLockResponse(BaseModel):
    status: Literal["ok"] = "ok"
    message: str = "Sesi admin telah dikunci."


class InventoryProduct(BaseModel):
    variant_id: str
    product_id: str = ""
    dataset_type: str = ""
    category: str = ""
    base_name: str
    brand_or_name: str
    variant_value: str
    variant_type: str
    price: float
    stock_store: int
    stock_inv: int
    stock_home: int
    total_stock: int
    min_stock: int
    stock_status: StockStatus


class MatchedProduct(InventoryProduct):
    score: float


class ProductsResponse(BaseModel):
    count: int
    items: list[InventoryProduct]


class LowStockResponse(BaseModel):
    count: int
    items: list[InventoryProduct]


class CategoriesResponse(BaseModel):
    count: int
    items: list[str]


class InventoryCreateRequest(BaseModel):
    variant_id: str | None = Field(default=None, max_length=64)
    product_id: str | None = Field(default=None, max_length=64)
    dataset_type: Literal["ATK", "SERAGAM"] = Field(default="ATK")
    category: str = Field(..., min_length=1, max_length=100)
    base_name: str | None = Field(default=None, max_length=200)
    brand_or_name: str = Field(..., min_length=1, max_length=200)
    variant_value: str = Field(default="Standar", max_length=100)
    variant_type: Literal["size", "variant_name"] | None = None
    price: float = Field(..., ge=0)
    stock_store: int = Field(default=0, ge=0)
    stock_inv: int = Field(default=0, ge=0)
    stock_home: int = Field(default=0, ge=0)
    min_stock: int = Field(default=5, ge=0)
    category_synonyms: list[str] | None = None


class InventoryUpdateRequest(BaseModel):
    dataset_type: Literal["ATK", "SERAGAM"] | None = None
    category: str | None = Field(default=None, min_length=1, max_length=100)
    base_name: str | None = Field(default=None, max_length=200)
    brand_or_name: str | None = Field(default=None, min_length=1, max_length=200)
    variant_value: str | None = Field(default=None, max_length=100)
    variant_type: Literal["size", "variant_name"] | None = None
    price: float | None = Field(default=None, ge=0)
    stock_store: int | None = Field(default=None, ge=0)
    stock_inv: int | None = Field(default=None, ge=0)
    stock_home: int | None = Field(default=None, ge=0)
    min_stock: int | None = Field(default=None, ge=0)


class StockAdjustRequest(BaseModel):
    mode: Literal["delta", "set"] = Field(default="delta")
    stock_store: int | None = None
    stock_inv: int | None = None
    stock_home: int | None = None


class InventoryMutationResponse(BaseModel):
    status: Literal["ok"] = "ok"
    item: InventoryProduct
    embedding_synced: bool = True
    warning: str | None = None


class InventoryDeleteResponse(BaseModel):
    status: Literal["ok"] = "ok"
    deleted: InventoryProduct


class EmbeddingSyncResponse(BaseModel):
    status: Literal["ok"] = "ok"
    synced_count: int
    remaining_count: int


class ImportRowError(BaseModel):
    row: int
    message: str


class ImportPreviewRow(InventoryProduct):
    action: Literal["create", "update"]


class ImportPreviewResponse(BaseModel):
    import_id: str
    filename: str
    total_rows: int
    valid_count: int
    new_count: int
    update_count: int
    error_count: int
    errors: list[ImportRowError]
    preview_rows: list[ImportPreviewRow]


class ImportCommitRequest(BaseModel):
    import_id: str = Field(..., min_length=1, max_length=128)


class ImportCommitResponse(BaseModel):
    status: Literal["ok"] = "ok"
    created: int
    updated: int
    total: int
    embedding_synced: bool = True
    warning: str | None = None


class LLMOverride(BaseModel):
    provider: Literal["local", "api"] | None = Field(
        default=None,
        description="Opsional switch cepat 'local' (Ollama) atau 'api' (BYOK OpenAI-compatible).",
        examples=["local"],
    )
    base_url: str | None = Field(
        default=None,
        description="Opsional override base URL endpoint OpenAI-compatible (BYOK).",
    )
    api_key: str | None = Field(
        default=None,
        description="Opsional override API key untuk mode BYOK.",
    )
    model: str | None = Field(
        default=None,
        description="Opsional override nama model LLM.",
    )


class LLMProfileSummary(BaseModel):
    model: str
    base_url_configured: bool
    api_key_configured: bool = False
    base_url_hint: str = ""


class LLMConfigResponse(BaseModel):
    default_provider: Literal["local", "api"]
    local: LLMProfileSummary
    api: LLMProfileSummary


class LLMModelsFetchRequest(BaseModel):
    provider: Literal["local", "api"] | None = None
    base_url: str | None = Field(default=None, max_length=500)
    api_key: str | None = Field(default=None, max_length=500)


class LLMModelItem(BaseModel):
    id: str
    owned_by: str = ""


class LLMModelsFetchResponse(BaseModel):
    status: Literal["ok"] = "ok"
    provider: Literal["local", "api"]
    base_url: str
    count: int
    models: list[LLMModelItem]


class ChatRequest(BaseModel):
    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "session_id": "toko-anugrah-01",
                    "message": "Cek stok seragam putih SD ukuran M",
                }
            ]
        }
    }

    session_id: str | None = Field(
        default=None,
        max_length=128,
        pattern=r"^[a-zA-Z0-9._-]+$",
        description="ID sesi percakapan untuk menyimpan dan memuat riwayat chat.",
        examples=["toko-anugrah-01"],
    )
    message: str = Field(
        ...,
        max_length=1000,
        description="Pertanyaan terkait stok, harga, ukuran, atau operasional/bisnis toko.",
        examples=["Cek stok seragam putih SD ukuran M"],
    )
    llm: LLMOverride | None = Field(
        default=None,
        description="Opsional (kosongkan untuk memakai default config.py): override BYOK per-request.",
    )


class PendingActionDiffItem(BaseModel):
    field: str
    label: str
    before: str
    after: str


class PendingActionPayload(BaseModel):
    action_id: str
    action_type: Literal["create", "update", "adjust_stock", "delete"]
    target_variant_id: str | None = None
    target_label: str
    summary: str
    diff: list[PendingActionDiffItem]
    requires_extra_confirm: bool = False
    expires_in_seconds: int = 300
    status: Literal["pending", "executed", "cancelled", "expired"] = "pending"


class ActionConfirmRequest(BaseModel):
    session_id: str | None = Field(default=None, max_length=128)
    confirm_delete: bool = Field(default=False)


class ActionExecutionResponse(BaseModel):
    status: Literal["executed", "cancelled"]
    action_id: str
    action_type: Literal["create", "update", "adjust_stock", "delete"]
    message: str
    item: InventoryProduct | None = None
    embedding_synced: bool = True
    warning: str | None = None


class ChatMeta(BaseModel):
    model: str
    provider: Literal["local", "api"] = "local"
    intent: Literal["inventory", "general", "inventory_crud"] = "inventory"
    latency_ms: int
    is_fallback: bool
    session_id: str | None = None
    session_request_count: int = 0
    max_session_requests: int = 15
    session_rotated: bool = False
    session_limit_reached: bool = False


class ChatResponse(BaseModel):
    status: Literal["success", "error"]
    answer: str
    matched_products: list[MatchedProduct]
    meta: ChatMeta
    pending_action: PendingActionPayload | None = None


class ChatSessionSummary(BaseModel):
    session_id: str
    title: str
    message_count: int
    last_message_at: str = ""
    is_full: bool = False


class ChatSessionsResponse(BaseModel):
    count: int
    max_session_requests: int = 15
    items: list[ChatSessionSummary]


class ChatHistoryItem(BaseModel):
    id: int | None = None
    session_id: str | None = None
    user_query: str
    extracted_filters: dict[str, Any] = Field(default_factory=dict)
    retrieved_variant_ids: list[str] = Field(default_factory=list)
    bot_reply: str
    model_name: str
    latency_ms: int | None = None
    is_fallback: bool
    created_at: str | None = None


class ChatHistoryResponse(BaseModel):
    session_id: str
    count: int
    items: list[ChatHistoryItem]
