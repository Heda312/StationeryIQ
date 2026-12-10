"""Schema Pydantic untuk percakapan RAG Chat, override LLM, dan riwayat sesi."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.inventory import MatchedProduct


class LLMOverride(BaseModel):
    provider: Literal["local", "api"] | None = Field(
        default=None,
        description="Pilih cepat 'local' (Ollama) atau 'api' (Gemini/Groq/OpenAI/dll).",
        examples=["local"],
    )
    base_url: str | None = Field(
        default=None,
        description="Opsional override endpoint OpenAI-compatible.",
    )
    api_key: str | None = Field(
        default=None,
        description="Opsional override API key untuk mode api.",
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
        description="Pertanyaan karyawan terkait stok, harga, atau ukuran produk.",
        examples=["Cek stok seragam putih SD ukuran M"],
    )
    llm: LLMOverride | None = Field(
        default=None,
        description="Opsional (kosongkan untuk memakai default .env): switch mode 'local' vs 'api'.",
    )


class ChatMeta(BaseModel):
    model: str
    provider: Literal["local", "api"] = "local"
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


class LegacyChatRequest(BaseModel):
    message: str = Field(default="", max_length=1000)
    session_id: str | None = Field(default=None, max_length=128)
    llm: LLMOverride | None = None


class LegacyChatResponse(BaseModel):
    reply: str
    answer: str
    status: Literal["success", "error"]
    matched_products: list[MatchedProduct]
    meta: ChatMeta
