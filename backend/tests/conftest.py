"""Fixture bersama untuk test suite terisolasi (mocked) backend StationeryIQ."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import reset_settings_cache
from app.db.client import clear_db_cache
from main import app

SAMPLE_MATCHED_ITEM: dict[str, Any] = {
    "variant_id": "VAR-001",
    "product_id": "PROD-001",
    "dataset_type": "SERAGAM",
    "category": "Baju",
    "base_name": "Seragam Putih SD",
    "brand_or_name": "Seragam Putih Pendek",
    "variant_value": "M",
    "variant_type": "size",
    "price": 45000.0,
    "stock_store": 5,
    "stock_inv": 7,
    "stock_home": 0,
    "total_stock": 12,
    "min_stock": 5,
    "stock_status": "TERSEDIA",
    "score": 0.82,
}


@pytest.fixture(autouse=True)
def isolated_mock_env(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Paksa mode mock & bersihkan cache agar test tidak pernah menyentuh Supabase / Ollama / API asli."""
    for key in (
        "SUPABASE_URL",
        "SUPABASE_SERVICE_ROLE_KEY",
        "SUPABASE_SECRET_KEY",
        "SUPABASE_KEY",
        "EMBEDDING_PROVIDER",
        "EMBEDDING_DIM",
        "EMBEDDING_TIMEOUT_SECONDS",
        "LOCAL_EMBEDDING_BASE_URL",
        "LOCAL_EMBEDDING_MODEL",
        "LOCAL_EMBEDDING_API_KEY",
        "API_EMBEDDING_BASE_URL",
        "API_EMBEDDING_API_KEY",
        "API_EMBEDDING_MODEL",
        "LLM_PROVIDER",
        "LOCAL_LLM_BASE_URL",
        "LOCAL_LLM_MODEL",
        "LOCAL_LLM_API_KEY",
        "LOCAL_LLM_MAX_TOKENS",
        "API_LLM_BASE_URL",
        "API_LLM_API_KEY",
        "API_LLM_MODEL",
        "API_LLM_MAX_TOKENS",
        "LLM_FALLBACK_TO_API",
        "LLM_TEMPERATURE",
        "LLM_TIMEOUT_SECONDS",
        "RAG_MIN_SCORE",
        "ALLOWED_ORIGINS",
    ):
        monkeypatch.delenv(key, raising=False)

    monkeypatch.setenv("SUPABASE_URL", "")
    monkeypatch.setenv("EMBEDDING_PROVIDER", "local")
    monkeypatch.setenv("API_EMBEDDING_MODEL", "test-api-embedding")
    monkeypatch.setenv("API_EMBEDDING_API_KEY", "test-emb-key")
    monkeypatch.setenv("LLM_PROVIDER", "local")
    monkeypatch.setenv("LOCAL_LLM_MODEL", "test-local-model")
    monkeypatch.setenv("API_LLM_MODEL", "test-api-model")
    monkeypatch.setenv("API_LLM_API_KEY", "test-api-key")

    reset_settings_cache()
    clear_db_cache()
    yield
    reset_settings_cache()
    clear_db_cache()


@pytest.fixture()
def client() -> TestClient:
    return TestClient(app)
