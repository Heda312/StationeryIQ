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


class ChatMeta(BaseModel):
    model: str
    provider: Literal["local", "api"] = "local"
    intent: Literal["inventory", "general"] = "inventory"
    latency_ms: int
    is_fallback: bool


class ChatResponse(BaseModel):
    status: Literal["success", "error"]
    answer: str
    matched_products: list[MatchedProduct]
    meta: ChatMeta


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
