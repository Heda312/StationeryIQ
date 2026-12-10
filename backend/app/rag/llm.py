"""Eksekusi LLM OpenAI-Compatible (Local Ollama & Cloud API) + Auto-Fallback."""

from __future__ import annotations

import asyncio
import logging
import re

from openai import AsyncOpenAI

from app.core.config import LLMEndpointConfig, LLMSettings

logger = logging.getLogger("stationeryiq.rag.llm")

# Antrean 1-per-1 khusus Local LLM agar CPU/RAM lokal tidak OOM atau hang saat request bersamaan
_LOCAL_LLM_SEMAPHORE = asyncio.Semaphore(1)

_THINK_TAG_PATTERN = re.compile(r"<think>.*?</think>\s*", flags=re.DOTALL | re.IGNORECASE)


def clean_llm_reply(text: str) -> str:
    """Bersihkan tag reasoning (<think>...</think>) jika model lokal (mis. Qwen3) mengeluarkannya."""
    cleaned = _THINK_TAG_PATTERN.sub("", text or "").strip()
    if not cleaned and text:
        # Jika terpotong di dalam <think> sebelum penutup, hapus tag pembuka agar tidak kosong
        cleaned = re.sub(r"</?think>", "", text, flags=re.IGNORECASE).strip()
    return cleaned


async def call_llm(messages: list[dict[str, str]], cfg: LLMEndpointConfig) -> str:
    """Panggil satu endpoint OpenAI-compatible menggunakan AsyncOpenAI SDK."""
    if not cfg.api_key:
        raise RuntimeError(
            "API key LLM belum diset (set API_LLM_API_KEY di .env untuk mode api)."
        )

    async def _send() -> str:
        async with AsyncOpenAI(
            api_key=cfg.api_key,
            base_url=cfg.base_url,
            timeout=cfg.timeout_seconds,
            max_retries=1,
        ) as client:
            completion = await client.chat.completions.create(
                model=cfg.model,
                messages=messages,  # type: ignore[arg-type]
                temperature=cfg.temperature,
                max_tokens=cfg.max_tokens,
            )
            content = completion.choices[0].message.content if completion.choices else None
            cleaned = clean_llm_reply(content or "")
            if not cleaned:
                raise RuntimeError("Respons LLM kosong.")
            return cleaned

    if cfg.is_local:
        async with _LOCAL_LLM_SEMAPHORE:
            return await _send()
    return await _send()


async def generate_llm_reply(
    messages: list[dict[str, str]],
    cfg: LLMEndpointConfig,
    llm_settings: LLMSettings,
    allow_api_fallback: bool,
) -> tuple[str, LLMEndpointConfig]:
    """Panggil LLM utama; jika mode local gagal dan LLM_FALLBACK_TO_API=true, otomatis coba Cloud API."""
    try:
        answer = await call_llm(messages, cfg)
        return answer, cfg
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
            if api_cfg.api_key and not api_cfg.is_local:
                logger.info(
                    "Mencoba fallback ke Cloud API LLM [model=%s, base_url=%s]...",
                    api_cfg.model,
                    api_cfg.base_url,
                )
                answer = await call_llm(messages, api_cfg)
                return answer, api_cfg
        raise
