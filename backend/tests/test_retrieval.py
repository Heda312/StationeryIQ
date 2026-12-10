"""Unit tests untuk filter extraction, OpenAI-compatible embeddings (Ollama/API), & retrieval."""

from __future__ import annotations

from typing import Any, Self

import httpx
import pytest

from app.core.config import get_settings, reset_settings_cache
from app.rag import embeddings as embeddings_module
from app.rag import retriever
from app.rag.embeddings import (
    EmbeddingError,
    embed_query,
    embed_texts,
    extract_vectors_from_openai_payload,
)
from app.rag.filters import extract_query_filters
from tests.conftest import SAMPLE_MATCHED_ITEM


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
    # ATK dengan "no 10" tidak boleh di-hard-filter sebagai ukuran seragam
    assert extract_query_filters("isi staples no 10 ada?") == {
        "dataset_type": "ATK",
        "size": None,
    }
    # Campuran ATK + SERAGAM -> dataset_type None agar kedua katalog dicari
    assert extract_query_filters("cek pulpen dan baju pramuka") == {
        "dataset_type": None,
        "size": None,
    }


def test_openai_embedding_payload_extraction():
    # Item direspons dengan urutan index terbalik -> harus otomatis diurutkan berdasarkan index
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

    # Dimensi salah -> harus gagal
    with pytest.raises(EmbeddingError, match="Dimensi embedding tidak cocok"):
        extract_vectors_from_openai_payload(
            {"data": [{"index": 0, "embedding": [0.1] * 384}]},
            expected_count=1,
            expected_dim=1024,
        )

    # Jumlah vektor salah -> harus gagal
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

    monkeypatch.setattr(embeddings_module.httpx, "Client", _FakeClient)

    # 1. Mode local (Ollama): tidak mengirim field 'dimensions', memanggil /v1/embeddings lokal
    vec = embed_query("baju pramuka ukuran 10")
    assert len(vec) == 1024
    assert captured[-1]["url"] == "http://127.0.0.1:11434/v1/embeddings"
    assert captured[-1]["json"]["model"] == "qwen3-embedding:0.6b"
    assert "dimensions" not in captured[-1]["json"]

    # 2. Mode api (Cloud OpenAI-compatible): mengirim field 'dimensions' & Bearer token
    monkeypatch.setenv("EMBEDDING_PROVIDER", "api")
    reset_settings_cache()
    vecs = embed_texts(["pulpen biru", "buku tulis"])
    assert len(vecs) == 2
    assert captured[-1]["url"].endswith("/embeddings")
    assert captured[-1]["json"]["model"] == "test-api-embedding"
    assert captured[-1]["json"]["dimensions"] == 1024
    assert captured[-1]["headers"]["Authorization"] == "Bearer test-emb-key"

    # 3. Mode api tanpa API_EMBEDDING_API_KEY -> langsung gagal jelas sebelum HTTP call
    monkeypatch.setenv("API_EMBEDDING_API_KEY", "")
    reset_settings_cache()
    with pytest.raises(EmbeddingError, match="API_EMBEDDING_API_KEY"):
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

    monkeypatch.setattr(embeddings_module.httpx, "Client", _OfflineClient)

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
        if size is not None:
            return []
        return [SAMPLE_MATCHED_ITEM]

    monkeypatch.setattr(retriever, "embed_query", lambda text: [0.1] * 1024)
    monkeypatch.setattr(retriever, "call_hybrid_search_rpc", _fake_rpc)

    valid, filters = retriever.retrieve_inventory("seragam putih ukuran XXL")
    assert len(valid) == 1
    assert calls == [("SERAGAM", "XXL"), ("SERAGAM", None)]
    assert filters["size_fallback"] is True
