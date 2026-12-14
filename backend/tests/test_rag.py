"""Tests untuk domain, prompt builder, dual-intent router, embeddings, retrieval, & RAG pipeline."""

from __future__ import annotations

from typing import Any, Self

import httpx
import pytest
from fastapi.testclient import TestClient

from app import config as config_module
from app import database
from app.config import (
    DEFAULT_API_EMBEDDING_MODEL,
    DEFAULT_LOCAL_EMBEDDING_MODEL,
    get_settings,
    reset_settings_cache,
)
from app.domain import compute_stock_status, format_rupiah
from app.rag import clients as clients_module
from app.rag import pipeline as pipeline_module
from app.rag import retriever
from app.rag.clients import (
    EmbeddingError,
    clean_llm_reply,
    embed_query,
    embed_texts,
    extract_vectors_from_openai_payload,
)
from app.rag.intent import classify_intent, extract_query_filters
from app.rag.prompts import (
    GENERAL_FALLBACK_REPLY,
    GENERAL_SYSTEM_PROMPT,
    build_general_messages,
    build_rag_messages,
    format_inventory_context,
)
from tests.conftest import SAMPLE_MATCHED_ITEM

# =============================================================================
# 1. Domain & Prompt Builder
# =============================================================================


def test_compute_stock_status():
    assert compute_stock_status(0, 5) == "HABIS"
    assert compute_stock_status(0, 0) == "HABIS"
    assert compute_stock_status(5, 5) == "MENIPIS"
    assert compute_stock_status(3, 5) == "MENIPIS"
    assert compute_stock_status(12, 5) == "TERSEDIA"
    assert compute_stock_status(4, 0) == "TERSEDIA"


def test_format_rupiah():
    assert format_rupiah(12500) == "Rp12.500"
    assert format_rupiah(45000.0) == "Rp45.000"
    assert format_rupiah(0) == "Rp0"
    assert format_rupiah(None) == "Harga belum tersedia"


def test_format_inventory_context_is_compact_and_complete():
    ctx = format_inventory_context([SAMPLE_MATCHED_ITEM])
    assert "1. Seragam Putih Pendek (Seragam Putih SD)" in ctx
    assert "Jenis: SERAGAM" in ctx
    assert "Ukuran/Varian: M" in ctx
    assert "Harga: Rp45.000" in ctx
    assert "Status: TERSEDIA" in ctx
    assert "Total 12 (Toko: 5, Gudang: 7, Rumah: 0)" in ctx


def test_build_rag_messages_caps_history_at_6_turns():
    history = [{"user_query": f"tanya {i}", "bot_reply": f"jawab {i}"} for i in range(8)]
    msgs = build_rag_messages(
        "Cek seragam M",
        [SAMPLE_MATCHED_ITEM],
        history=history,
        filters={"size": "XL", "size_fallback": True},
    )
    assert len(msgs) == 14
    assert msgs[0]["role"] == "system"
    assert msgs[1]["content"] == "tanya 2"
    assert "CATATAN PENCARIAN" in msgs[-1]["content"]
    assert "Rp45.000" in msgs[-1]["content"]


def test_build_rag_messages_skips_fallback_and_refusal_history_turns():
    history = [
        {"user_query": "stok tidak ada", "bot_reply": "Maaf tidak ditemukan", "is_fallback": True},
        {
            "user_query": "seragam putih rok M",
            "bot_reply": "Maaf, data inventaris yang diberikan tidak mencakup stok seragam putih rok ukuran M.",
            "is_fallback": False,
        },
        {"user_query": "stok pulpen", "bot_reply": "Pulpen tersedia 20 pcs.", "is_fallback": False},
    ]
    msgs = build_rag_messages("cek rok putih M", [SAMPLE_MATCHED_ITEM], history=history)
    assert len(msgs) == 4
    assert msgs[1]["content"] == "stok pulpen"
    assert msgs[2]["content"] == "Pulpen tersedia 20 pcs."


# =============================================================================
# 2. Filter Extraction, Embeddings, & Hybrid Retrieval
# =============================================================================


def test_extract_query_filters():
    assert extract_query_filters("Cek stok seragam putih SD ukuran M") == {
        "dataset_type": "SERAGAM",
        "size": "M",
    }
    assert extract_query_filters("baju pramuka no 14 1/2") == {
        "dataset_type": "SERAGAM",
        "size": "14 1/2",
    }
    assert extract_query_filters("celana panjang L6") == {
        "dataset_type": "SERAGAM",
        "size": "L6",
    }
    assert extract_query_filters("isi staples no 10 ada?") == {
        "dataset_type": "ATK",
        "size": None,
    }
    assert extract_query_filters("cek pulpen dan baju pramuka") == {
        "dataset_type": None,
        "size": None,
    }


def test_openai_embedding_payload_extraction():
    payload = {
        "object": "list",
        "data": [
            {"index": 1, "embedding": [0.2] * 1024},
            {"index": 0, "embedding": [0.1] * 1024},
        ],
    }
    vectors = extract_vectors_from_openai_payload(payload, expected_count=2, expected_dim=1024)
    assert len(vectors) == 2
    assert len(vectors[0]) == 1024
    assert vectors[0][0] == 0.1
    assert vectors[1][0] == 0.2

    with pytest.raises(EmbeddingError, match="Dimensi embedding tidak cocok"):
        extract_vectors_from_openai_payload(
            {"data": [{"index": 0, "embedding": [0.1] * 384}]},
            expected_count=1,
            expected_dim=1024,
        )

    with pytest.raises(EmbeddingError, match="Jumlah vektor embedding tidak sesuai"):
        extract_vectors_from_openai_payload(
            {"data": [{"index": 0, "embedding": [0.1] * 1024}]},
            expected_count=2,
            expected_dim=1024,
        )


def test_embed_texts_local_ollama_and_api_modes(monkeypatch: pytest.MonkeyPatch):
    captured: list[dict[str, Any]] = []

    class _FakeResponse:
        def __init__(self, count: int, dim: int) -> None:
            self._payload = {
                "data": [{"index": i, "embedding": [0.5] * dim} for i in range(count)]
            }

        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, Any]:
            return self._payload

    class _FakeClient:
        def __init__(self, timeout: float) -> None:
            self.timeout = timeout

        def __enter__(self) -> Self:
            return self

        def __exit__(self, exc_type, exc, tb) -> None:
            return None

        def post(self, url: str, headers: dict[str, str], json: dict[str, Any]) -> _FakeResponse:
            captured.append({"url": url, "headers": headers, "json": json})
            dim = int(json.get("dimensions", 1024))
            return _FakeResponse(count=len(json["input"]), dim=dim)

    monkeypatch.setattr(clients_module.httpx, "Client", _FakeClient)

    vec = embed_query("baju pramuka ukuran 10")
    assert len(vec) == 1024
    assert captured[-1]["url"] == "http://127.0.0.1:11434/v1/embeddings"
    assert captured[-1]["json"]["model"] == DEFAULT_LOCAL_EMBEDDING_MODEL
    assert "dimensions" not in captured[-1]["json"]

    monkeypatch.setattr(config_module, "DEFAULT_EMBEDDING_PROVIDER", "api")
    reset_settings_cache()
    vecs = embed_texts(["pulpen biru", "buku tulis"])
    assert len(vecs) == 2
    assert captured[-1]["url"].endswith("/embeddings")
    assert captured[-1]["json"]["model"] == DEFAULT_API_EMBEDDING_MODEL
    assert captured[-1]["json"]["dimensions"] == 1024
    assert captured[-1]["headers"]["Authorization"] == "Bearer test-byok-key"

    monkeypatch.setenv("BYOK_API_KEY", "")
    reset_settings_cache()
    with pytest.raises(EmbeddingError, match="BYOK_API_KEY"):
        embed_query("pulpen")


def test_embed_texts_ollama_connect_error_message(monkeypatch: pytest.MonkeyPatch):
    class _OfflineClient:
        def __init__(self, timeout: float) -> None:
            self.timeout = timeout

        def __enter__(self) -> Self:
            return self

        def __exit__(self, exc_type, exc, tb) -> None:
            return None

        def post(self, url: str, headers: dict[str, str], json: dict[str, Any]) -> Any:
            raise httpx.ConnectError("Connection refused")

    monkeypatch.setattr(clients_module.httpx, "Client", _OfflineClient)

    with pytest.raises(EmbeddingError, match="Ollama"):
        embed_query("pulpen", cfg=get_settings().embedding.local)


def test_retrieve_inventory_relaxes_size_filter_when_empty(monkeypatch: pytest.MonkeyPatch):
    calls: list[tuple[str | None, str | None]] = []

    def _fake_rpc(
        query_text: str,
        query_embedding: list[float],
        dataset_type: str | None,
        size: str | None,
        match_count: int,
    ) -> list[dict[str, Any]]:
        calls.append((dataset_type, size))
        return [] if size is not None else [SAMPLE_MATCHED_ITEM]

    monkeypatch.setattr(retriever, "embed_query", lambda text: [0.1] * 1024)
    monkeypatch.setattr(retriever, "call_hybrid_search_rpc", _fake_rpc)

    valid, filters = retriever.retrieve_inventory("seragam putih ukuran XXL")
    assert len(valid) == 1
    assert calls == [("SERAGAM", "XXL"), ("SERAGAM", None)]
    assert filters["size_fallback"] is True


# =============================================================================
# 3. Dual-Intent Router & Soft-RAG
# =============================================================================


def test_classify_intent_inventory_cases():
    for q in (
        "cek stok kulkas 2 pintu",
        "harga pulpen pilot berapa?",
        "seragam putih SD ukuran M",
        "pulpen standard",
        "stok buku tulis masih ready?",
    ):
        decision = classify_intent(q)
        assert decision.intent == "inventory", f"Expected inventory for: {q}"
        assert decision.use_soft_rag is False


def test_classify_intent_inventory_followup():
    history = [
        {
            "user_query": "cek stok seragam putih SD M",
            "bot_reply": "Stok tersedia 12 pcs.",
            "extracted_filters": {"intent": "inventory", "dataset_type": "SERAGAM", "size": "M"},
            "retrieved_variant_ids": ["VAR-001"],
        }
    ]
    assert classify_intent("kalau ukuran L?", history=history).intent == "inventory"


def test_classify_intent_general_and_soft_rag_cases():
    for q in (
        "Halo selamat pagi",
        "terima kasih ya",
        "tips meningkatkan penjualan toko saat tahun ajaran baru",
        "gimana cara hitung margin keuntungan 30%?",
        "resep nasi goreng",
    ):
        decision = classify_intent(q)
        assert decision.intent == "general", f"Expected general for: {q}"
        assert decision.use_soft_rag is False

    for q in (
        "rekomendasi paket ATK untuk anak SD",
        "tips promo seragam biar cepat laku",
        "saran bundling pulpen dan buku tulis",
    ):
        decision = classify_intent(q)
        assert decision.intent == "general", f"Expected general+soft_rag for: {q}"
        assert decision.use_soft_rag is True


def test_build_general_messages_with_and_without_soft_rag():
    plain_msgs = build_general_messages("tips display toko biar rapi")
    assert plain_msgs[0]["role"] == "system"
    assert plain_msgs[0]["content"] == GENERAL_SYSTEM_PROMPT
    assert plain_msgs[-1]["content"] == "tips display toko biar rapi"

    soft_msgs = build_general_messages("rekomendasi paket seragam", items=[SAMPLE_MATCHED_ITEM])
    assert "REFERENSI KATALOG TOKO ANUGRAH" in soft_msgs[-1]["content"]
    assert "Rp45.000" in soft_msgs[-1]["content"]


def test_pipeline_general_chat_skips_retrieval(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    retrieval_called = False
    captured_messages: list[dict[str, str]] = []

    def _should_not_retrieve(*args, **kwargs):
        nonlocal retrieval_called
        retrieval_called = True
        return [], {}

    async def _fake_llm(messages, cfg):
        captured_messages.extend(messages)
        return "- Letakkan produk terlaris sejajar mata pembeli."

    monkeypatch.setattr(pipeline_module, "retrieve_inventory", _should_not_retrieve)
    monkeypatch.setattr(clients_module, "call_llm", _fake_llm)

    res = client.post(
        "/api/v1/chat",
        json={"session_id": "s-biz", "message": "tips display toko biar makin ramai"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "success"
    assert body["matched_products"] == []
    assert body["meta"]["intent"] == "general"
    assert body["meta"]["is_fallback"] is False
    assert retrieval_called is False
    assert captured_messages[0]["content"] == GENERAL_SYSTEM_PROMPT


def test_pipeline_soft_rag_advisory_with_and_without_results(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    captured_user_prompts: list[str] = []

    async def _fake_llm(messages, cfg):
        captured_user_prompts.append(messages[-1]["content"])
        return "Berikut rekomendasi paket seragam untuk promo tahun ajaran baru."

    monkeypatch.setattr(clients_module, "call_llm", _fake_llm)
    monkeypatch.setattr(
        pipeline_module,
        "retrieve_inventory",
        lambda q, top_k=5: ([SAMPLE_MATCHED_ITEM], {"dataset_type": "SERAGAM", "size": None}),
    )
    res_with_items = client.post(
        "/api/v1/chat",
        json={"session_id": "s-adv-1", "message": "rekomendasi paket promo seragam SD"},
    )
    assert res_with_items.status_code == 200
    body1 = res_with_items.json()
    assert body1["meta"]["intent"] == "general"
    assert body1["meta"]["is_fallback"] is False
    assert len(body1["matched_products"]) == 1
    assert "REFERENSI KATALOG" in captured_user_prompts[-1]

    def _failing_retrieve(*args, **kwargs):
        raise RuntimeError("Supabase sementara sibuk")

    monkeypatch.setattr(pipeline_module, "retrieve_inventory", _failing_retrieve)
    res_empty = client.post(
        "/api/v1/chat",
        json={"session_id": "s-adv-2", "message": "rekomendasi paket promo seragam SD"},
    )
    assert res_empty.status_code == 200
    body2 = res_empty.json()
    assert body2["meta"]["intent"] == "general"
    assert body2["meta"]["is_fallback"] is False
    assert body2["matched_products"] == []
    assert "REFERENSI KATALOG" not in captured_user_prompts[-1]


def test_pipeline_general_chat_llm_error_fallback(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    async def _failing_llm(*args, **kwargs):
        raise TimeoutError("LLM timeout")

    monkeypatch.setattr(clients_module, "call_llm", _failing_llm)

    res = client.post("/api/v1/chat", json={"session_id": "s-err", "message": "Halo pagi!"})
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "success"
    assert body["answer"] == GENERAL_FALLBACK_REPLY
    assert body["meta"]["intent"] == "general"
    assert body["meta"]["is_fallback"] is True


def test_fetch_recent_turns_includes_intent_metadata(monkeypatch: pytest.MonkeyPatch):
    captured_select: list[str] = []

    class _FakeQuery:
        def select(self, cols: str):
            captured_select.append(cols)
            return self

        def eq(self, *args, **kwargs):
            return self

        def order(self, *args, **kwargs):
            return self

        def limit(self, *args, **kwargs):
            return self

        def execute(self):
            class _Res:
                def __init__(self) -> None:
                    self.data = [
                        {
                            "user_query": "cek seragam putih SD M",
                            "bot_reply": "Stok tersedia.",
                            "extracted_filters": {"intent": "inventory"},
                            "retrieved_variant_ids": ["VAR-001"],
                            "is_fallback": False,
                            "created_at": "2026-12-14T10:00:00Z",
                        }
                    ]

            return _Res()

    class _FakeClient:
        def table(self, name: str):
            assert name == "rag_chat_logs"
            return _FakeQuery()

    monkeypatch.setattr(database, "get_supabase_client", lambda: _FakeClient())

    turns = database.fetch_recent_turns("toko-anugrah-01")
    assert len(turns) == 1
    assert "extracted_filters" in captured_select[0]
    assert "retrieved_variant_ids" in captured_select[0]
    assert classify_intent("kalau ukuran L?", history=turns).intent == "inventory"


# =============================================================================
# 4. Guardrails, <think> Cleaning, History Follow-up, & LLM Fallback
# =============================================================================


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
    monkeypatch.setattr(clients_module, "call_llm", _fake_llm)

    res = client.post("/api/v1/chat", json={"session_id": "s1", "message": "cek stok kulkas 2 pintu"})
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "success"
    assert body["matched_products"] == []
    assert body["meta"]["intent"] == "inventory"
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
    monkeypatch.setattr(clients_module, "call_llm", _failing_llm)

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
    monkeypatch.setattr(clients_module, "call_llm", _fake_llm)

    res = client.post(
        "/api/v1/chat", json={"session_id": "s-follow", "message": "kalau ukuran M?"}
    )
    assert res.status_code == 200
    assert res.json()["meta"]["is_fallback"] is False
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
    monkeypatch.setattr(clients_module, "call_llm", _fake_llm)

    res_override = client.post(
        "/api/v1/chat",
        json={"session_id": "s-api", "message": "seragam putih M", "llm": {"provider": "api"}},
    )
    assert res_override.status_code == 200
    body_override = res_override.json()
    assert body_override["meta"]["provider"] == "api"
    assert body_override["meta"]["is_fallback"] is False
    assert "Cloud API LLM" in body_override["answer"]

    monkeypatch.setattr(config_module, "DEFAULT_LLM_FALLBACK_TO_API", True)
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
