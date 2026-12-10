"""Unit & pipeline tests untuk guardrails, pembersihan <think>, history follow-up, & fallback LLM."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.core.config import reset_settings_cache
from app.rag import llm as llm_module
from app.rag import pipeline as pipeline_module
from app.rag.llm import clean_llm_reply
from tests.conftest import SAMPLE_MATCHED_ITEM


def test_clean_llm_reply_strips_think_tags():
    raw = "<think>cek stok dulu...</think>\n\nStok tersedia 12 pcs (Rp45.000)."
    assert clean_llm_reply(raw) == "Stok tersedia 12 pcs (Rp45.000)."


def test_chat_v1_invalid_input_guardrail(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    called = False

    def _should_not_run(*args, **kwargs):
        nonlocal called
        called = True
        return [], {}

    monkeypatch.setattr(pipeline_module, "retrieve_inventory", _should_not_run)

    res = client.post("/api/v1/chat", json={"session_id": "s1", "message": "??"})
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "success"
    assert body["matched_products"] == []
    assert body["meta"]["is_fallback"] is True
    assert called is False


def test_chat_v1_not_found_guardrail(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    llm_called = False

    async def _fake_llm(*args, **kwargs):
        nonlocal llm_called
        llm_called = True
        return "seharusnya tidak dipanggil"

    monkeypatch.setattr(
        pipeline_module,
        "retrieve_inventory",
        lambda q, top_k=5: ([], {"dataset_type": None, "size": None}),
    )
    monkeypatch.setattr(llm_module, "call_llm", _fake_llm)

    res = client.post("/api/v1/chat", json={"session_id": "s1", "message": "resep nasi goreng"})
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "success"
    assert body["matched_products"] == []
    assert body["meta"]["is_fallback"] is True
    assert "tidak ditemukan" in body["answer"].lower()
    assert llm_called is False


def test_chat_v1_llm_error_falls_back_to_live_db_summary(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    async def _failing_llm(*args, **kwargs):
        raise RuntimeError("Rate limit 429")

    monkeypatch.setattr(
        pipeline_module,
        "retrieve_inventory",
        lambda q, top_k=5: ([SAMPLE_MATCHED_ITEM], {"dataset_type": "SERAGAM", "size": "M"}),
    )
    monkeypatch.setattr(llm_module, "call_llm", _failing_llm)

    res = client.post("/api/v1/chat", json={"session_id": "s-err", "message": "seragam putih M"})
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "success"
    assert body["meta"]["is_fallback"] is True
    assert len(body["matched_products"]) == 1
    assert "Toko: 5" in body["answer"]
    assert "Rp45.000" in body["answer"]


def test_chat_v1_history_followup_retrieval_fallback(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    seen_queries: list[str] = []

    def _fake_retrieve(q: str, top_k: int = 5):
        seen_queries.append(q)
        if "seragam putih" in q.lower():
            return [SAMPLE_MATCHED_ITEM], {"dataset_type": "SERAGAM", "size": "M"}
        return [], {"dataset_type": None, "size": "M"}

    async def _fake_llm(messages, cfg):
        return "Stok ukuran M tersedia 12 pcs."

    monkeypatch.setattr(
        pipeline_module,
        "fetch_recent_turns",
        lambda sid, limit=4: [{"user_query": "cek seragam putih SD", "bot_reply": "Tersedia."}],
    )
    monkeypatch.setattr(pipeline_module, "retrieve_inventory", _fake_retrieve)
    monkeypatch.setattr(llm_module, "call_llm", _fake_llm)

    res = client.post(
        "/api/v1/chat", json={"session_id": "s-follow", "message": "kalau ukuran M?"}
    )
    assert res.status_code == 200
    body = res.json()
    assert body["meta"]["is_fallback"] is False
    assert len(seen_queries) == 2
    assert "cek seragam putih SD" in seen_queries[1]


def test_chat_v1_override_provider_and_optional_api_fallback(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    seen_providers: list[str] = []

    async def _fake_llm(messages, cfg):
        seen_providers.append(cfg.provider)
        if cfg.provider == "local":
            raise RuntimeError("Ollama offline")
        return "Jawaban dari Cloud API LLM: stok tersedia 12 pcs."

    monkeypatch.setattr(
        pipeline_module,
        "retrieve_inventory",
        lambda q, top_k=5: ([SAMPLE_MATCHED_ITEM], {"dataset_type": "SERAGAM", "size": "M"}),
    )
    monkeypatch.setattr(llm_module, "call_llm", _fake_llm)

    # 1. Override per-request ke mode 'api'
    res_override = client.post(
        "/api/v1/chat",
        json={"session_id": "s-api", "message": "seragam putih M", "llm": {"provider": "api"}},
    )
    assert res_override.status_code == 200
    body_override = res_override.json()
    assert body_override["meta"]["provider"] == "api"
    assert body_override["meta"]["is_fallback"] is False
    assert "Cloud API LLM" in body_override["answer"]

    # 2. Mode default 'local' gagal -> otomatis fallback ke Cloud API jika LLM_FALLBACK_TO_API=true
    monkeypatch.setenv("LLM_FALLBACK_TO_API", "true")
    reset_settings_cache()
    seen_providers.clear()

    res_fb = client.post(
        "/api/v1/chat",
        json={"session_id": "s-fb", "message": "seragam putih M"},
    )
    assert res_fb.status_code == 200
    body_fb = res_fb.json()
    assert seen_providers == ["local", "api"]
    assert body_fb["meta"]["provider"] == "api"
    assert body_fb["meta"]["is_fallback"] is False
