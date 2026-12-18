"""Klien AI OpenAI-Compatible (Local Ollama & Cloud BYOK API) untuk Embedding & LLM."""

from __future__ import annotations

import asyncio
import logging
import re
from typing import Any
from urllib.parse import urlparse

import httpx
from openai import AsyncOpenAI

from app.config import (
    EXPECTED_EMBEDDING_DIM,
    EmbeddingEndpointConfig,
    LLMEndpointConfig,
    LLMSettings,
    get_settings,
)

logger = logging.getLogger("stationeryiq.rag.clients")

# Antrean khusus Local LLM agar CPU/RAM lokal tidak OOM saat banyak sesi bersamaan.
# Untuk Cloud API (provider='api'), seluruh sesi berjalan paralel penuh tanpa antrean.
_LOCAL_LLM_SEMAPHORE_LIMIT: int = 0
_LOCAL_LLM_SEMAPHORE: asyncio.Semaphore | None = None
_THINK_TAG_PATTERN = re.compile(r"<think>.*?</think>\s*", flags=re.DOTALL | re.IGNORECASE)


def _get_local_llm_semaphore() -> asyncio.Semaphore:
    global _LOCAL_LLM_SEMAPHORE, _LOCAL_LLM_SEMAPHORE_LIMIT
    limit = max(1, int(get_settings().server.local_llm_max_concurrency))
    if _LOCAL_LLM_SEMAPHORE is None or _LOCAL_LLM_SEMAPHORE_LIMIT != limit:
        _LOCAL_LLM_SEMAPHORE = asyncio.Semaphore(limit)
        _LOCAL_LLM_SEMAPHORE_LIMIT = limit
    return _LOCAL_LLM_SEMAPHORE


class EmbeddingError(RuntimeError):
    """Error saat menghasilkan vektor embedding dari Ollama lokal atau Cloud API."""


class ModelFetchError(RuntimeError):
    """Error saat mengambil daftar model dari endpoint OpenAI-compatible / Ollama."""


_BLOCKED_METADATA_HOSTS = {
    "169.254.169.254",
    "169.254.170.2",
    "metadata.google.internal",
    "metadata.goog",
}


def validate_llm_base_url(url: str) -> str:
    """Validasi dasar base URL outbound (hanya http/https & blokir metadata cloud SSRF)."""
    cleaned = (url or "").strip().rstrip("/")
    parsed = urlparse(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("Base URL harus diawali http:// atau https:// dengan host yang valid.")
    if parsed.hostname.lower() in _BLOCKED_METADATA_HOSTS:
        raise ValueError("Host Base URL tersebut tidak diizinkan.")
    return cleaned


def _parse_models_payload(payload: Any) -> list[dict[str, str]]:
    """Ekstrak daftar model dari respons OpenAI `/models`, Ollama `/api/tags`, atau list JSON."""
    raw_items: list[Any] = []
    if isinstance(payload, dict):
        if isinstance(payload.get("data"), list):
            raw_items = payload["data"]
        elif isinstance(payload.get("models"), list):
            raw_items = payload["models"]
    elif isinstance(payload, list):
        raw_items = payload

    seen: set[str] = set()
    models: list[dict[str, str]] = []
    for entry in raw_items:
        model_id = ""
        owned_by = ""
        if isinstance(entry, str):
            model_id = entry.strip()
        elif isinstance(entry, dict):
            model_id = str(entry.get("id") or entry.get("name") or entry.get("model") or "").strip()
            owned_by = str(entry.get("owned_by") or entry.get("provider") or "").strip()
        if not model_id or model_id in seen:
            continue
        seen.add(model_id)
        models.append({"id": model_id, "owned_by": owned_by})
        if len(models) >= 500:
            break

    models.sort(key=lambda m: m["id"].lower())
    return models


async def fetch_available_models(cfg: LLMEndpointConfig) -> list[dict[str, str]]:
    """Ambil daftar model tersedia dari `<base_url>/models` (dengan fallback Ollama `/api/tags`)."""
    if not cfg.base_url:
        raise ModelFetchError("Base URL belum diatur. Isi Base URL terlebih dahulu.")
    try:
        base_url = validate_llm_base_url(cfg.base_url)
    except ValueError as exc:
        raise ModelFetchError(str(exc)) from exc

    if cfg.provider == "api" and not cfg.api_key:
        raise ModelFetchError(
            "API Key belum diatur untuk mode API. Isi API Key atau konfigurasikan BYOK_API_KEY di server."
        )

    headers = {"Accept": "application/json"}
    if cfg.api_key:
        headers["Authorization"] = f"Bearer {cfg.api_key}"

    models_url = f"{base_url}/models"
    try:
        async with httpx.AsyncClient(timeout=12.0, follow_redirects=True) as client:
            resp = await client.get(models_url, headers=headers)
            if resp.status_code == 404 and cfg.is_local:
                # Fallback ke endpoint native Ollama `/api/tags`
                parsed = urlparse(base_url)
                tags_url = f"{parsed.scheme}://{parsed.netloc}/api/tags"
                resp = await client.get(tags_url, headers=headers)
            resp.raise_for_status()
            payload = resp.json()
    except httpx.ConnectError as exc:
        if cfg.is_local:
            raise ModelFetchError(
                f"Tidak dapat terhubung ke Ollama di {base_url}. Pastikan service Ollama sedang berjalan."
            ) from exc
        raise ModelFetchError(f"Tidak dapat terhubung ke endpoint {base_url}: {exc}") from exc
    except httpx.TimeoutException as exc:
        raise ModelFetchError(f"Waktu tunggu habis (timeout) saat mengambil daftar model dari {base_url}.") from exc
    except httpx.HTTPStatusError as exc:
        code = exc.response.status_code
        if code in {401, 403}:
            raise ModelFetchError(f"Autentikasi gagal (HTTP {code}). Periksa kembali API Key Anda.") from exc
        if code == 404:
            raise ModelFetchError(
                f"Endpoint daftar model ({models_url}) tidak ditemukan (HTTP 404). Anda tetap bisa mengetik nama model secara manual."
            ) from exc
        detail = exc.response.text.strip()[:160]
        raise ModelFetchError(f"Endpoint mengembalikan HTTP {code}: {detail}") from exc
    except ValueError as exc:
        raise ModelFetchError(f"Respons dari {models_url} bukan JSON valid.") from exc

    models = _parse_models_payload(payload)
    if not models:
        raise ModelFetchError(
            f"Tidak ada model yang dikembalikan oleh {models_url}."
        )
    return models


# =============================================================================
# 1. Embedding Client (OpenAI-Compatible `/embeddings`)
# =============================================================================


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

    indexed: list[tuple[int, dict[str, Any]]] = []
    for fallback_idx, item in enumerate(raw_data):
        if not isinstance(item, dict):
            raise EmbeddingError("Elemen di 'data' embeddings tidak valid.")
        raw_idx = item.get("index", fallback_idx)
        indexed.append((raw_idx if isinstance(raw_idx, int) else fallback_idx, item))
    indexed.sort(key=lambda pair: pair[0])

    vectors: list[list[float]] = []
    for _, item in indexed:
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
    """Hasilkan daftar vektor embedding via endpoint OpenAI-compatible (Local Ollama / Cloud API)."""
    cleaned = [(t or "").strip() for t in texts]
    if not cleaned or any(not t for t in cleaned):
        raise EmbeddingError("Daftar teks embedding tidak boleh kosong.")

    endpoint = cfg or get_settings().embedding.active
    if endpoint.provider == "api" and not endpoint.base_url:
        raise EmbeddingError(
            "Base URL embedding API belum diset (set BYOK_BASE_URL atau API_EMBEDDING_BASE_URL "
            "di backend/.env untuk DEFAULT_EMBEDDING_PROVIDER='api')."
        )
    if endpoint.provider == "api" and not endpoint.api_key:
        raise EmbeddingError(
            "API key embedding belum diset (set BYOK_API_KEY atau API_EMBEDDING_API_KEY "
            "di backend/.env untuk DEFAULT_EMBEDDING_PROVIDER='api')."
        )

    url = f"{endpoint.base_url.rstrip('/')}/embeddings"
    headers = {"Content-Type": "application/json"}
    if endpoint.api_key:
        headers["Authorization"] = f"Bearer {endpoint.api_key}"

    body: dict[str, Any] = {"model": endpoint.model, "input": cleaned}
    # Sertakan 'dimensions' pada Cloud API agar cocok dengan kolom pgvector; Ollama memakai dimensi native.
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
        raise EmbeddingError(f"Respons dari endpoint embedding ({url}) bukan JSON valid.") from exc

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


# =============================================================================
# 2. LLM Chat Completion Client (OpenAI SDK + Auto-Fallback)
# =============================================================================


def clean_llm_reply(text: str) -> str:
    """Bersihkan tag reasoning (<think>...</think>) jika model lokal (mis. Qwen3) mengeluarkannya."""
    cleaned = _THINK_TAG_PATTERN.sub("", text or "").strip()
    if not cleaned and text:
        cleaned = re.sub(r"</?think>", "", text, flags=re.IGNORECASE).strip()
    return cleaned


async def call_llm(messages: list[dict[str, str]], cfg: LLMEndpointConfig) -> str:
    """Panggil satu endpoint OpenAI-compatible menggunakan AsyncOpenAI SDK."""
    if not cfg.base_url:
        raise RuntimeError(
            "Base URL LLM belum diset (set BYOK_BASE_URL di backend/.env atau kirim base_url via override)."
        )
    if not cfg.api_key:
        raise RuntimeError(
            "API key LLM belum diset (set BYOK_API_KEY di backend/.env atau kirim api_key via override)."
        )

    async def _send() -> str:
        async with AsyncOpenAI(
            api_key=cfg.api_key,
            base_url=cfg.base_url,
            timeout=cfg.timeout_seconds,
            max_retries=1,
        ) as client:
            request_kwargs: dict[str, object] = {
                "model": cfg.model,
                "messages": messages,
                "temperature": cfg.temperature,
                "max_tokens": cfg.max_tokens,
            }
            if cfg.is_local:
                # Nonaktifkan mode thinking pada Ollama (Qwen3/Qwen3.5) agar content tidak kosong
                request_kwargs["extra_body"] = {"reasoning_effort": "none"}

            completion = await client.chat.completions.create(**request_kwargs)  # type: ignore[arg-type]
            content = completion.choices[0].message.content if completion.choices else None
            cleaned = clean_llm_reply(content or "")
            if not cleaned:
                raise RuntimeError("Respons LLM kosong.")
            return cleaned

    if cfg.is_local:
        async with _get_local_llm_semaphore():
            return await _send()
    return await _send()


async def generate_llm_reply(
    messages: list[dict[str, str]],
    cfg: LLMEndpointConfig,
    llm_settings: LLMSettings,
    allow_api_fallback: bool,
) -> tuple[str, LLMEndpointConfig]:
    """Panggil LLM utama; jika mode local gagal & DEFAULT_LLM_FALLBACK_TO_API=True, coba Cloud API."""
    try:
        return await call_llm(messages, cfg), cfg
    except Exception as exc:
        root_cause = getattr(exc, "__cause__", None) or exc
        logger.warning(
            "LLM call gagal (%s) [provider=%s, model=%s, base_url=%s]: %s",
            type(exc).__name__,
            cfg.provider,
            cfg.model,
            cfg.base_url,
            root_cause,
        )
        if allow_api_fallback and cfg.is_local:
            api_cfg = llm_settings.api
            if api_cfg.base_url and api_cfg.api_key and not api_cfg.is_local:
                logger.info(
                    "Mencoba fallback ke Cloud API LLM [model=%s, base_url=%s]...",
                    api_cfg.model,
                    api_cfg.base_url,
                )
                return await call_llm(messages, api_cfg), api_cfg
        raise
