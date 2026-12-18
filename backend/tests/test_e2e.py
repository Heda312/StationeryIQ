"""Suite uji E2E & input ekstrem (TSK-FS-06): batas payload, kueri beruntun, & kontrak UI."""

from __future__ import annotations

import asyncio
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from app import database
from app.main import app as fastapi_app
from app.rag import clients as clients_module
from app.rag import pipeline as pipeline_module
from tests.conftest import SAMPLE_MATCHED_ITEM

# =============================================================================
# 1. Validasi Input Ekstrem & Batas Kontrak HTTP
# =============================================================================


@pytest.mark.parametrize(
    "raw_message",
    [
        "",
        "   ",
        "\t\n",
        "a",
        "?",
        "!!!???...",
        "@#$%^&*()",
        "1",
    ],
)
def test_chat_rejects_empty_and_random_symbol_inputs_gracefully(
    client: TestClient,
    raw_message: str,
):
    res = client.post("/api/v1/chat", json={"session_id": "e2e-edge", "message": raw_message})
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "success"
    assert body["matched_products"] == []
    assert body["meta"]["is_fallback"] is True
    assert body["answer"].strip() != ""


def test_chat_rejects_overlong_message_and_session_id(client: TestClient):
    res_msg = client.post("/api/v1/chat", json={"message": "a" * 1001})
    assert res_msg.status_code == 422

    res_sid = client.post(
        "/api/v1/chat",
        json={"session_id": "s" * 129, "message": "Cek stok pulpen"},
    )
    assert res_sid.status_code == 422


def test_chat_rejects_malformed_json_and_missing_message(client: TestClient):
    res_bad_json = client.post(
        "/api/v1/chat",
        content="{bukan-json",
        headers={"Content-Type": "application/json"},
    )
    assert res_bad_json.status_code == 422

    res_missing = client.post("/api/v1/chat", json={"session_id": "e2e-missing"})
    assert res_missing.status_code == 422


def test_inventory_endpoints_validate_query_bounds_and_db_errors(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
):
    assert client.get("/api/v1/products", params={"limit": 0}).status_code == 422
    assert client.get("/api/v1/products", params={"limit": 1001}).status_code == 422
    assert client.get("/api/v1/products/low-stock", params={"limit": 0}).status_code == 422
    assert client.get("/api/v1/chat/history").status_code == 422

    def _boom(*args: Any, **kwargs: Any):
        raise RuntimeError("simulasi gangguan supabase")

    monkeypatch.setattr(database, "fetch_products", _boom)
    res_503 = client.get("/api/v1/products")
    assert res_503.status_code == 503
    assert "detail" in res_503.json()


# =============================================================================
# 2. Alur E2E Frontend Boot + Chat + Fallback + Beban Beruntun
# =============================================================================


def test_e2e_frontend_boot_and_chat_with_product_cards(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
):
    # Simulasi urutan boot halaman frontend: health -> categories -> low-stock -> history
    health = client.get("/api/v1/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    cats = client.get("/api/v1/categories")
    assert cats.status_code == 200
    assert cats.json()["count"] >= 1

    low_stock = client.get("/api/v1/products/low-stock")
    assert low_stock.status_code == 200
    assert all(
        item["stock_status"] in {"HABIS", "MENIPIS"} for item in low_stock.json()["items"]
    )

    history = client.get("/api/v1/chat/history", params={"session_id": "e2e-boot-01"})
    assert history.status_code == 200
    assert history.json()["session_id"] == "e2e-boot-01"

    # Simulasi chat stok dengan LLM gagal -> harus tetap sukses via fallback DB + kartu produk utuh
    async def _failing_llm(messages, cfg):
        raise TimeoutError("LLM timeout simulasi")

    monkeypatch.setattr(
        pipeline_module,
        "retrieve_inventory",
        lambda q, top_k=5: ([SAMPLE_MATCHED_ITEM], {"dataset_type": "SERAGAM", "size": "M"}),
    )
    monkeypatch.setattr(clients_module, "call_llm", _failing_llm)

    chat = client.post(
        "/api/v1/chat",
        json={"session_id": "e2e-boot-01", "message": "Cek stok seragam putih SD ukuran M"},
    )
    assert chat.status_code == 200
    payload = chat.json()
    assert payload["status"] == "success"
    assert payload["meta"]["is_fallback"] is True
    assert len(payload["matched_products"]) == 1
    card = payload["matched_products"][0]
    assert card["stock_store"] == 5
    assert card["stock_inv"] == 7
    assert card["stock_home"] == 0
    assert card["total_stock"] == 12
    assert card["stock_status"] == "TERSEDIA"


def test_e2e_burst_concurrent_chat_requests_no_crash(monkeypatch: pytest.MonkeyPatch):
    async def _fast_llm(messages, cfg):
        await asyncio.sleep(0.01)
        return "Stok Seragam Putih Pendek ukuran M tersedia 12 pcs, harga Rp45.000."

    monkeypatch.setattr(
        pipeline_module,
        "retrieve_inventory",
        lambda q, top_k=5: ([SAMPLE_MATCHED_ITEM], {"dataset_type": "SERAGAM", "size": "M"}),
    )
    monkeypatch.setattr(clients_module, "call_llm", _fast_llm)

    async def _run_burst() -> list[httpx.Response]:
        transport = httpx.ASGITransport(app=fastapi_app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
            tasks = [
                ac.post(
                    "/api/v1/chat",
                    json={
                        "session_id": f"e2e-burst-{idx}",
                        "message": f"Cek stok seragam putih SD ukuran M #{idx}",
                    },
                )
                for idx in range(6)
            ]
            return await asyncio.gather(*tasks)

    responses = asyncio.run(_run_burst())
    assert len(responses) == 6
    for res in responses:
        assert res.status_code == 200
        body = res.json()
        assert body["status"] == "success"
        assert len(body["matched_products"]) == 1
