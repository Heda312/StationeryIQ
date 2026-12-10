"""Schema umum untuk pemeriksaan kesehatan layanan (Health Check)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str = Field(..., examples=["ok"])
    db: str = Field(..., examples=["supabase"])
    embedding_provider: Literal["local", "api"] = Field(..., examples=["local"])
    embedding_model: str = Field(..., examples=["qwen3-embedding:0.6b"])
    llm_provider: Literal["local", "api"] = Field(..., examples=["local"])
    llm_model: str = Field(..., examples=["qwen2.5:0.5b"])
