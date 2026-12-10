"""Unit tests untuk pusat konfigurasi tunggal `app.core.config`."""

from __future__ import annotations

import pytest

from app.core.config import (
    DEFAULT_LOCAL_EMBEDDING_MODEL,
    DEFAULT_LOCAL_LLM_MODEL,
    EXPECTED_EMBEDDING_DIM,
    get_settings,
    normalize_supabase_url,
    reset_settings_cache,
)
from app.main import _build_local_origin_regex


def test_normalize_supabase_url():
    assert (
        normalize_supabase_url("https://abc123.supabase.co/rest/v1/")
        == "https://abc123.supabase.co"
    )
    assert (
        normalize_supabase_url("https://abc123.supabase.co/")
        == "https://abc123.supabase.co"
    )
    assert (
        normalize_supabase_url("  'https://abc123.supabase.co'  ")
        == "https://abc123.supabase.co"
    )


def test_embedding_settings_dual_mode(monkeypatch: pytest.MonkeyPatch):
    settings = get_settings()
    emb_local = settings.embedding.active
    assert emb_local.provider == "local"
    assert emb_local.is_local is True
    assert emb_local.base_url == "http://127.0.0.1:11434/v1"
    assert emb_local.model == DEFAULT_LOCAL_EMBEDDING_MODEL == "qwen3-embedding:0.6b"
    assert emb_local.dimensions == EXPECTED_EMBEDDING_DIM == 1024

    # Switch ke mode Cloud API + custom dimensi
    monkeypatch.setenv("EMBEDDING_PROVIDER", "api")
    monkeypatch.setenv("EMBEDDING_DIM", "768")
    reset_settings_cache()

    emb_api = get_settings().embedding.active
    assert emb_api.provider == "api"
    assert emb_api.is_local is False
    assert emb_api.model == "test-api-embedding"
    assert emb_api.api_key == "test-emb-key"
    assert emb_api.dimensions == 768


def test_llm_settings_dual_mode_and_override(monkeypatch: pytest.MonkeyPatch):
    settings = get_settings()
    cfg_local = settings.llm.resolve()
    assert cfg_local.provider == "local"
    assert cfg_local.model == "test-local-model"
    assert cfg_local.base_url == "http://127.0.0.1:11434/v1"

    # Pastikan default model lokal bila LOCAL_LLM_MODEL tidak diset di env adalah qwen2.5:0.5b
    monkeypatch.delenv("LOCAL_LLM_MODEL", raising=False)
    reset_settings_cache()
    assert get_settings().llm.local.model == DEFAULT_LOCAL_LLM_MODEL == "qwen2.5:0.5b"

    monkeypatch.setenv("LOCAL_LLM_MODEL", "test-local-model")
    reset_settings_cache()
    settings = get_settings()

    # Placeholder Swagger ("string") tidak boleh menimpa config .env
    cfg_swagger = settings.llm.resolve(
        {"provider": "local", "base_url": "string", "api_key": "string", "model": "string"}
    )
    assert cfg_swagger.provider == "local"
    assert cfg_swagger.base_url == "http://127.0.0.1:11434/v1"
    assert cfg_swagger.model == "test-local-model"

    # Override ke profil API
    cfg_api = settings.llm.resolve({"provider": "api"})
    assert cfg_api.provider == "api"
    assert cfg_api.model == "test-api-model"
    assert cfg_api.api_key == "test-api-key"

    # Switch default via env
    monkeypatch.setenv("LLM_PROVIDER", "api")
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
    # Pada origin produksi, regex localhost otomatis dimatikan agar tetap ketat
    assert _build_local_origin_regex(prod_cors.allowed_origins) is None
