"""Dual-Mode Embedding Client (OpenAI-Compatible): Local Ollama & Cloud API."""

from __future__ import annotations

from typing import Any

import httpx

from app.core.config import EXPECTED_EMBEDDING_DIM, EmbeddingEndpointConfig, get_settings


class EmbeddingError(RuntimeError):
    """Error saat menghasilkan vektor embedding dari Ollama lokal atau Cloud API."""


def extract_vectors_from_openai_payload(
    payload: Any,
    expected_count: int,
    expected_dim: int = EXPECTED_EMBEDDING_DIM,
) -> list[list[float]]:
    """Ekstrak dan validasi daftar vektor dari respons OpenAI-compatible `/embeddings`."""
    if not isinstance(payload, dict):
        raise EmbeddingError("Format respons endpoint embeddings bukan objek JSON.")

    raw_data = payload.get("data")
    if not isinstance(raw_data, list) or not raw_data:
        raise EmbeddingError("Field 'data' pada respons embeddings kosong atau tidak valid.")

    if len(raw_data) != expected_count:
        raise EmbeddingError(
            f"Jumlah vektor embedding tidak sesuai: dapat {len(raw_data)}, butuh {expected_count}."
        )

    indexed_items: list[tuple[int, dict[str, Any]]] = []
    for fallback_idx, item in enumerate(raw_data):
        if not isinstance(item, dict):
            raise EmbeddingError("Elemen di 'data' embeddings tidak valid.")
        raw_index = item.get("index", fallback_idx)
        idx = raw_index if isinstance(raw_index, int) else fallback_idx
        indexed_items.append((idx, item))

    indexed_items.sort(key=lambda pair: pair[0])

    vectors: list[list[float]] = []
    for _, item in indexed_items:
        raw_vec = item.get("embedding")
        if (
            not isinstance(raw_vec, list)
            or not raw_vec
            or not all(isinstance(v, (int, float)) for v in raw_vec)
        ):
            raise EmbeddingError("Vektor 'embedding' pada respons API tidak valid.")
        vector = [float(v) for v in raw_vec]
        if expected_dim > 0 and len(vector) != expected_dim:
            raise EmbeddingError(
                f"Dimensi embedding tidak cocok: dapat {len(vector)}, wajib {expected_dim}."
            )
        vectors.append(vector)

    return vectors


def embed_texts(
    texts: list[str],
    cfg: EmbeddingEndpointConfig | None = None,
) -> list[list[float]]:
    """Hasilkan daftar vektor embedding via endpoint OpenAI-compatible (Local Ollama atau Cloud API)."""
    cleaned = [(t or "").strip() for t in texts]
    if not cleaned or any(not t for t in cleaned):
        raise EmbeddingError("Daftar teks embedding tidak boleh kosong.")

    endpoint = cfg or get_settings().embedding.active
    if endpoint.provider == "api" and not endpoint.api_key:
        raise EmbeddingError(
            "API key embedding belum diset (set API_EMBEDDING_API_KEY di backend/.env "
            "untuk EMBEDDING_PROVIDER=api)."
        )

    url = f"{endpoint.base_url.rstrip('/')}/embeddings"
    headers = {"Content-Type": "application/json"}
    if endpoint.api_key:
        headers["Authorization"] = f"Bearer {endpoint.api_key}"

    body: dict[str, Any] = {
        "model": endpoint.model,
        "input": cleaned,
    }
    # Sertakan 'dimensions' pada Cloud API (mis. Gemini/OpenAI) agar cocok dengan kolom pgvector.
    # Untuk Ollama lokal, model memakai dimensi native-nya (mis. qwen3-embedding:0.6b = 1024-dim).
    if endpoint.provider == "api" and endpoint.dimensions > 0:
        body["dimensions"] = endpoint.dimensions

    try:
        with httpx.Client(timeout=endpoint.timeout_seconds) as client:
            response = client.post(url, headers=headers, json=body)
        response.raise_for_status()
        payload = response.json()
    except httpx.ConnectError as exc:
        if endpoint.is_local:
            raise EmbeddingError(
                f"Tidak dapat terhubung ke Ollama di {endpoint.base_url}. "
                f"Pastikan service Ollama berjalan (`ollama serve`) dan model '{endpoint.model}' tersedia."
            ) from exc
        raise EmbeddingError(
            f"Gagal terhubung ke endpoint embedding API ({endpoint.base_url}): {exc}"
        ) from exc
    except httpx.TimeoutException as exc:
        raise EmbeddingError(
            f"Timeout memanggil embedding [{endpoint.provider}:{endpoint.model}] di {endpoint.base_url}."
        ) from exc
    except httpx.HTTPStatusError as exc:
        detail = exc.response.text.strip()[:200]
        hint = (
            f" Pastikan model '{endpoint.model}' sudah di-pull di Ollama (`ollama pull {endpoint.model}`)."
            if endpoint.is_local and exc.response.status_code == 404
            else ""
        )
        raise EmbeddingError(
            f"Endpoint embedding [{endpoint.provider}:{endpoint.model}] mengembalikan "
            f"HTTP {exc.response.status_code}: {detail}.{hint}"
        ) from exc
    except ValueError as exc:
        raise EmbeddingError(
            f"Respons dari endpoint embedding ({url}) bukan JSON valid."
        ) from exc

    return extract_vectors_from_openai_payload(
        payload,
        expected_count=len(cleaned),
        expected_dim=endpoint.dimensions,
    )


def embed_query(
    text: str,
    cfg: EmbeddingEndpointConfig | None = None,
) -> list[float]:
    """Hasilkan satu vektor embedding query yang 100% selaras dengan script ingest_inventory.py."""
    cleaned = (text or "").strip()
    if not cleaned:
        raise EmbeddingError("Teks query embedding tidak boleh kosong.")
    return embed_texts([cleaned], cfg=cfg)[0]
