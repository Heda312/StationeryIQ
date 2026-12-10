"""Integration tests untuk seluruh kontrak HTTP endpoint Legacy & `/api/v1/*`."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.db import chat_log_repo
from app.rag import llm as llm_module
from app.rag import pipeline as pipeline_module
from tests.conftest import SAMPLE_MATCHED_ITEM


def test_health_endpoints(client: TestClient):
    for path in ("/health", "/api/v1/health"):
        res = client.get(path)
        assert res.status_code == 200
        body = res.json()
        assert body["status"] == "ok"
        assert body["db"] == "mock"
        assert body["embedding_provider"] == "local"
        assert body["embedding_model"] == "qwen3-embedding:0.6b"
        assert body["llm_provider"] == "local"
        assert body["llm_model"] == "test-local-model"


def test_legacy_stok_and_kategori(client: TestClient):
    res_stok = client.get("/stok", params={"q": "standard"})
    assert res_stok.status_code == 200
    items = res_stok.json()["items"]
    assert len(items) == 1
    assert items[0]["variant_id"] == "MOCK-ATK-001"

    res_kat = client.get("/kategori")
    assert res_kat.status_code == 200
    assert "Alat Tulis" in res_kat.json()["items"]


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
    statuses = [item["stock_status"] for item in body["items"]]
    assert statuses == ["HABIS", "MENIPIS"]


def test_chat_v1_success_and_legacy_chat(client: TestClient, monkeypatch: pytest.MonkeyPatch):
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
    monkeypatch.setattr(llm_module, "call_llm", _fake_llm)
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
    assert body["meta"]["is_fallback"] is False
    assert len(saved_logs) == 1
    assert saved_logs[0]["variant_ids"] == ["VAR-001"]

    # Verifikasi legacy POST /chat ikut terhubung dan mengembalikan key 'reply'
    legacy_res = client.post("/chat", json={"message": "Cek stok seragam putih SD ukuran M"})
    assert legacy_res.status_code == 200
    assert "Rp45.000" in legacy_res.json()["reply"]


def test_chat_history_endpoint(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(
        chat_log_repo,
        "fetch_session_history",
        lambda session_id, limit=20: [
            {
                "id": 1,
                "session_id": session_id,
                "user_query": "stok pulpen?",
                "extracted_filters": {"dataset_type": "ATK", "size": None},
                "retrieved_variant_ids": ["VAR-001"],
                "bot_reply": "Tersedia 24 pcs.",
                "model_name": "gemini-2.5-flash",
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
