"""Tests untuk kontrak HTTP `/api/v1/*`, CORS, dan pusat konfigurasi 1 pintu `app.config`."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from app import config as config_module
from app import database
from app.config import (
    DEFAULT_API_EMBEDDING_MODEL,
    DEFAULT_API_LLM_MODEL,
    DEFAULT_LOCAL_EMBEDDING_MODEL,
    DEFAULT_LOCAL_LLM_MODEL,
    EXPECTED_EMBEDDING_DIM,
    get_settings,
    normalize_supabase_url,
    reset_settings_cache,
)
from app.main import _build_local_origin_regex
from app.rag import clients as clients_module
from app.rag import pipeline as pipeline_module
from tests.conftest import SAMPLE_MATCHED_ITEM

# =============================================================================
# 1. HTTP Endpoint Contracts (`/api/v1/*` + `/health`)
# =============================================================================


def test_health_endpoints(client: TestClient):
    for path in ("/health", "/api/v1/health"):
        res = client.get(path)
        assert res.status_code == 200
        body = res.json()
        assert body["status"] == "ok"
        assert body["db"] == "mock"
        assert body["embedding_provider"] == "local"
        assert body["embedding_model"] == DEFAULT_LOCAL_EMBEDDING_MODEL
        assert body["llm_provider"] == "local"
        assert body["llm_model"] == DEFAULT_LOCAL_LLM_MODEL


def test_legacy_routes_removed(client: TestClient):
    assert client.get("/stok").status_code == 404
    assert client.get("/kategori").status_code == 404
    assert client.post("/chat", json={"message": "halo"}).status_code == 404


def test_v1_categories_and_products_endpoints(client: TestClient):
    res_cat = client.get("/api/v1/categories")
    assert res_cat.status_code == 200
    cat_body = res_cat.json()
    assert cat_body["count"] == 3
    assert "Alat Tulis" in cat_body["items"]

    res_prod = client.get(
        "/api/v1/products",
        params={"dataset_type": "ATK", "category": "Alat Tulis"},
    )
    assert res_prod.status_code == 200
    prod_body = res_prod.json()
    assert prod_body["count"] == 1
    assert prod_body["items"][0]["variant_id"] == "MOCK-ATK-001"


def test_low_stock_endpoint(client: TestClient):
    res = client.get("/api/v1/products/low-stock")
    assert res.status_code == 200
    body = res.json()
    assert body["count"] == 2
    assert [item["stock_status"] for item in body["items"]] == ["HABIS", "MENIPIS"]


def test_chat_v1_success(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    saved_logs: list[dict[str, Any]] = []

    async def _fake_llm(messages, cfg):
        return "Stok Seragam Putih Pendek ukuran M TERSEDIA total 12 (Toko: 5, Gudang: 7, Rumah: 0), harga Rp45.000."

    def _fake_save_log(
        session_id,
        user_query,
        extracted_filters,
        items,
        bot_reply,
        model_name,
        latency_ms,
        is_fallback,
    ):
        saved_logs.append(
            {
                "session_id": session_id,
                "user_query": user_query,
                "variant_ids": [i["variant_id"] for i in items],
                "is_fallback": is_fallback,
            }
        )

    monkeypatch.setattr(
        pipeline_module,
        "retrieve_inventory",
        lambda q, top_k=5: ([SAMPLE_MATCHED_ITEM], {"dataset_type": "SERAGAM", "size": "M"}),
    )
    monkeypatch.setattr(clients_module, "call_llm", _fake_llm)
    monkeypatch.setattr(pipeline_module, "insert_chat_log", _fake_save_log)

    res = client.post(
        "/api/v1/chat",
        json={"session_id": "toko-anugrah-01", "message": "Cek stok seragam putih SD ukuran M"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "success"
    assert "Rp45.000" in body["answer"]
    assert len(body["matched_products"]) == 1
    assert body["matched_products"][0]["variant_id"] == "VAR-001"
    assert body["meta"]["intent"] == "inventory"
    assert body["meta"]["is_fallback"] is False
    assert len(saved_logs) == 1
    assert saved_logs[0]["variant_ids"] == ["VAR-001"]


def test_chat_history_endpoint(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(
        database,
        "fetch_session_history",
        lambda session_id, limit=20: [
            {
                "id": 1,
                "session_id": session_id,
                "user_query": "stok pulpen?",
                "extracted_filters": {"dataset_type": "ATK", "size": None},
                "retrieved_variant_ids": ["VAR-001"],
                "bot_reply": "Tersedia 24 pcs.",
                "model_name": "cbai/deepseek-v4.1-flash",
                "latency_ms": 420,
                "is_fallback": False,
                "created_at": "2026-12-10T09:00:00Z",
            }
        ],
    )

    res = client.get(
        "/api/v1/chat/history",
        params={"session_id": "toko-anugrah-01", "limit": 10},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["session_id"] == "toko-anugrah-01"
    assert body["count"] == 1
    assert body["items"][0]["user_query"] == "stok pulpen?"


# =============================================================================
# 2. Konfigurasi 1 Pintu, BYOK Override, & CORS
# =============================================================================


def test_normalize_supabase_url():
    assert (
        normalize_supabase_url("https://abc123.supabase.co/rest/v1/")
        == "https://abc123.supabase.co"
    )
    assert normalize_supabase_url("https://abc123.supabase.co/") == "https://abc123.supabase.co"
    assert (
        normalize_supabase_url("  'https://abc123.supabase.co'  ")
        == "https://abc123.supabase.co"
    )


def test_embedding_settings_dual_mode(monkeypatch: pytest.MonkeyPatch):
    emb_local = get_settings().embedding.active
    assert emb_local.provider == "local"
    assert emb_local.is_local is True
    assert emb_local.base_url == "http://127.0.0.1:11434/v1"
    assert emb_local.model == DEFAULT_LOCAL_EMBEDDING_MODEL == "qwen3-embedding:0.6b"
    assert emb_local.dimensions == EXPECTED_EMBEDDING_DIM == 1024

    monkeypatch.setattr(config_module, "DEFAULT_EMBEDDING_PROVIDER", "api")
    monkeypatch.setattr(config_module, "EXPECTED_EMBEDDING_DIM", 768)
    reset_settings_cache()

    emb_api = get_settings().embedding.active
    assert emb_api.provider == "api"
    assert emb_api.is_local is False
    assert emb_api.base_url == "https://byok.example.com/v1"
    assert emb_api.model == DEFAULT_API_EMBEDDING_MODEL
    assert emb_api.api_key == "test-byok-key"
    assert emb_api.dimensions == 768


def test_llm_settings_dual_mode_and_override(monkeypatch: pytest.MonkeyPatch):
    settings = get_settings()
    cfg_local = settings.llm.resolve()
    assert cfg_local.provider == "local"
    assert cfg_local.model == DEFAULT_LOCAL_LLM_MODEL
    assert cfg_local.base_url == "http://127.0.0.1:11434/v1"

    # Pemilihan mode & model hanya dari config.py, bukan dari env variable
    monkeypatch.setenv("LLM_PROVIDER", "api")
    monkeypatch.setenv("LOCAL_LLM_MODEL", "should-be-ignored")
    monkeypatch.setenv("API_LLM_MODEL", "should-be-ignored-api")
    reset_settings_cache()
    settings = get_settings()
    assert settings.llm.active.provider == "local"
    assert settings.llm.local.model == DEFAULT_LOCAL_LLM_MODEL
    assert settings.llm.api.model == DEFAULT_API_LLM_MODEL

    # Placeholder Swagger ("string") tidak boleh menimpa config
    cfg_swagger = settings.llm.resolve(
        {"provider": "local", "base_url": "string", "api_key": "string", "model": "string"}
    )
    assert cfg_swagger.provider == "local"
    assert cfg_swagger.base_url == "http://127.0.0.1:11434/v1"
    assert cfg_swagger.model == DEFAULT_LOCAL_LLM_MODEL

    # Override ke profil API (BYOK dari .env)
    cfg_api = settings.llm.resolve({"provider": "api"})
    assert cfg_api.provider == "api"
    assert cfg_api.base_url == "https://byok.example.com/v1"
    assert cfg_api.model == DEFAULT_API_LLM_MODEL
    assert cfg_api.api_key == "test-byok-key"

    # Override BYOK langsung per-request
    cfg_byok_req = settings.llm.resolve(
        {
            "base_url": "https://custom.myproxy.id/v1/",
            "api_key": "sk-my-own-key",
            "model": "my-custom-model",
        }
    )
    assert cfg_byok_req.provider == "api"
    assert cfg_byok_req.base_url == "https://custom.myproxy.id/v1"
    assert cfg_byok_req.api_key == "sk-my-own-key"
    assert cfg_byok_req.model == "my-custom-model"

    # Switch default via 1 pintu (config.py)
    monkeypatch.setattr(config_module, "DEFAULT_LLM_PROVIDER", "api")
    reset_settings_cache()
    assert get_settings().llm.active.provider == "api"


def test_cors_settings_and_local_regex(monkeypatch: pytest.MonkeyPatch):
    default_cors = get_settings().cors
    assert "http://localhost:5173" in default_cors.allowed_origins
    assert default_cors.allow_credentials is True
    assert _build_local_origin_regex(default_cors.allowed_origins) is not None

    monkeypatch.setenv("ALLOWED_ORIGINS", "https://stationeryiq.vercel.app, https://toko.id/")
    reset_settings_cache()
    prod_cors = get_settings().cors
    assert prod_cors.allowed_origins == ("https://stationeryiq.vercel.app", "https://toko.id")
    assert _build_local_origin_regex(prod_cors.allowed_origins) is None
