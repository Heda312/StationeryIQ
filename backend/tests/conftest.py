"""Fixture bersama untuk test suite terisolasi (mocked) backend StationeryIQ."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app import auth as auth_module
from app import config as config_module
from app.config import reset_settings_cache
from app.database import clear_db_cache
from app.main import reset_rate_limiter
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
        "OLLAMA_BASE_URL",
        "BYOK_BASE_URL",
        "BYOK_API_KEY",
        "LOCAL_EMBEDDING_BASE_URL",
        "API_EMBEDDING_BASE_URL",
        "API_EMBEDDING_API_KEY",
        "LOCAL_LLM_BASE_URL",
        "API_LLM_BASE_URL",
        "API_LLM_API_KEY",
        "ALLOWED_ORIGINS",
        "ADMIN_PIN",
        "ADMIN_PIN_STORE_PATH",
        "AUTH_SECRET_KEY",
        "SERVE_FRONTEND",
        "FRONTEND_DIR",
        "LOCAL_LLM_MAX_CONCURRENCY",
    ):
        monkeypatch.delenv(key, raising=False)

    monkeypatch.setenv("SUPABASE_URL", "")
    monkeypatch.setenv("ADMIN_PIN_STORE_PATH", "")
    monkeypatch.setenv("BYOK_BASE_URL", "https://byok.example.com/v1")
    monkeypatch.setenv("BYOK_API_KEY", "test-byok-key")

    # Paksa default konfigurasi 1-pintu saat test agar independen dari pilihan runtime user di config.py
    monkeypatch.setattr(config_module, "DEFAULT_EMBEDDING_PROVIDER", "local")
    monkeypatch.setattr(config_module, "DEFAULT_LLM_PROVIDER", "local")
    monkeypatch.setattr(config_module, "DEFAULT_LLM_FALLBACK_TO_API", False)

    reset_settings_cache()
    clear_db_cache()
    auth_module.reset_auth_state()
    reset_rate_limiter()
    yield
    reset_settings_cache()
    clear_db_cache()
    auth_module.reset_auth_state()
    reset_rate_limiter()


@pytest.fixture()
def client() -> TestClient:
    return TestClient(app)
