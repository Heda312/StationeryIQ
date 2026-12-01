"""
StationeryIQ — Modul RAG Sederhana (FastEmbed + Supabase Hybrid Search + OpenAI-Compatible LLM)

Mendukung 2 mode LLM lewat satu protokol yang sama (/chat/completions):
1. Local LLM  : base_url = http://127.0.0.1:8080/v1 (llama-server / Ollama), api_key = "local"
2. Cloud API  : base_url = https://api.groq.com/openai/v1 (atau OpenAI / Gemini / OpenRouter), api_key = token pemilik toko

Dependency:
    pip install fastapi httpx fastembed supabase python-dotenv
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import time
from dataclasses import dataclass
from functools import lru_cache
from typing import Any
from urllib.parse import urlparse

import httpx
from fastembed import TextEmbedding
from supabase import Client, create_client

EMBEDDING_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"

# Antrean 1-per-1 khusus Local LLM agar VPS gratisan (CPU-only) tidak OOM/hang
_LOCAL_LLM_SEMAPHORE = asyncio.Semaphore(1)

SYSTEM_PROMPT = """Kamu adalah Retail Copilot, asisten pengecekan stok untuk karyawan Toko Anugrah (ATK & seragam sekolah).
Aturan wajib:
1. Jawab HANYA berdasarkan data JSON katalog yang diberikan. JANGAN pernah mengarang angka stok, harga, atau ukuran.
2. Jawab singkat, jelas, ramah, dan langsung ke inti dalam Bahasa Indonesia.
3. Selalu sebutkan stok di toko (stock_store) dan stok cadangan di gudang/rumah (stock_backup) secara terpisah jika relevan.
4. Jika total_stock = 0, sampaikan dengan jelas bahwa stok sedang HABIS.
5. Jika produk/ukuran yang dicari tidak ada di data JSON, katakan dengan jujur bahwa data tidak ditemukan."""


@dataclass
class LLMConfig:
    base_url: str
    api_key: str = "local"
    model: str = "gemma-4-E2B-it"
    temperature: float = 0.1
    max_tokens: int = 256

    @classmethod
    def from_env(cls) -> "LLMConfig":
        return cls(
            base_url=os.getenv("LLM_BASE_URL", "http://127.0.0.1:8080/v1").rstrip("/"),
            api_key=os.getenv("LLM_API_KEY", "local"),
            model=os.getenv("LLM_MODEL", "gemma-4-E2B-it"),
        )

    @property
    def is_local(self) -> bool:
        host = (urlparse(self.base_url).hostname or "").lower()
        return host in {"127.0.0.1", "localhost", "0.0.0.0", "llama-server", "ollama"}


@lru_cache(maxsize=1)
def get_embedder() -> TextEmbedding:
    return TextEmbedding(model_name=EMBEDDING_MODEL)


@lru_cache(maxsize=1)
def get_supabase() -> Client:
    url = os.getenv("SUPABASE_URL", "").rstrip("/")
    key = os.getenv("SUPABASE_SERVICE_ROLE_KEY") or os.getenv("SUPABASE_SECRET_KEY", "")
    if not url or not key:
        raise RuntimeError("Set SUPABASE_URL dan SUPABASE_SERVICE_ROLE_KEY di .env")
    return create_client(url, key)


def extract_filters(query: str) -> dict[str, Any]:
    """Pre-router ringan untuk mengekstrak ukuran seragam & jenis dataset."""
    q = query.lower().strip()
    filters: dict[str, Any] = {}

    # Deteksi ukuran seragam: mis. "ukuran 10", "size 14 1/2", "no 26", "uk L6"
    size_match = re.search(
        r"\b(?:ukuran|size|uk|no\.?|nomor)\s*[:=]?\s*(\d+\s*1/2|l\d+|x{0,2}[sml]|\d{1,2})\b",
        q,
        flags=re.IGNORECASE,
    )
    if size_match:
        filters["filter_size"] = size_match.group(1).upper().replace("  ", " ").strip()

    # Deteksi dataset jika eksplisit
    if any(w in q for w in ("seragam", "baju", "celana", "rok", "pramuka", "siaga")):
        filters["filter_dataset"] = "SERAGAM"

    return filters


def is_invalid_query(query: str) -> bool:
    """Guardrail input kosong atau simbol acak tanpa huruf/angka."""
    cleaned = re.sub(r"[^a-zA-Z0-9]", "", query or "")
    return len(cleaned) < 2


def retrieve_inventory(query: str, match_count: int = 5) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Hybrid search (tsvector + pg_trgm + pgvector RRF) via RPC Supabase."""
    filters = extract_filters(query)
    q_vec = next(get_embedder().embed([query])).tolist()
    sb = get_supabase()

    params = {
        "query_text": query,
        "query_embedding": q_vec,
        "match_count": match_count,
        "filter_dataset": filters.get("filter_dataset"),
        "filter_size": filters.get("filter_size"),
        "only_available": False,
    }
    rows = sb.rpc("hybrid_search_inventory", params).execute().data or []

    # Jika filter ukuran spesifik tidak ketemu, coba cari ulang tanpa filter ukuran
    # agar bot bisa tetap menginformasikan ukuran lain yang tersedia
    if not rows and filters.get("filter_size"):
        params["filter_size"] = None
        rows = sb.rpc("hybrid_search_inventory", params).execute().data or []
        filters["size_fallback"] = True

    return rows, filters


def _format_context(rows: list[dict[str, Any]]) -> str:
    compact = [
        {
            "variant_id": r["variant_id"],
            "kategori": r["category"],
            "nama_atau_merk": r["brand_or_name"],
            "varian_atau_ukuran": r["variant_value"],
            "harga_rp": int(r["price"]),
            "stok_toko": r["stock_store"],
            "stok_cadangan": r["stock_backup"],
            "lokasi_cadangan": "gudang" if r["backup_source"] == "stock_inv" else "rumah",
            "total_stok": r["total_stock"],
            "status": r["stock_status"],
        }
        for r in rows
    ]
    return json.dumps(compact, ensure_ascii=False, indent=2)


async def _call_llm(query: str, context_json: str, cfg: LLMConfig) -> str:
    endpoint = f"{cfg.base_url.rstrip('/')}/chat/completions"
    headers = {"Content-Type": "application/json"}
    if cfg.api_key:
        headers["Authorization"] = f"Bearer {cfg.api_key}"

    payload = {
        "model": cfg.model,
        "temperature": cfg.temperature,
        "max_tokens": cfg.max_tokens,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": (
                    f"Pertanyaan karyawan: {query}\n\n"
                    f"Data katalog Toko Anugrah:\n{context_json}"
                ),
            },
        ],
    }

    async def _send() -> str:
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(endpoint, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
            return data["choices"][0]["message"]["content"].strip()

    # Hanya antrekan jika memakai Local LLM di VPS
    if cfg.is_local:
        async with _LOCAL_LLM_SEMAPHORE:
            return await _send()
    return await _send()


def _save_log(
    session_id: str | None,
    query: str,
    filters: dict[str, Any],
    rows: list[dict[str, Any]],
    reply: str,
    model_name: str,
    latency_ms: int,
    is_fallback: bool,
) -> None:
    try:
        get_supabase().table("rag_chat_logs").insert(
            {
                "session_id": session_id,
                "user_query": query,
                "extracted_filters": filters,
                "retrieved_variant_ids": [r["variant_id"] for r in rows],
                "bot_reply": reply,
                "model_name": model_name,
                "latency_ms": latency_ms,
                "is_fallback": is_fallback,
            }
        ).execute()
    except Exception:
        # Logging gagal tidak boleh menghentikan respons chat ke karyawan
        pass


async def answer_query(
    query: str,
    session_id: str | None = None,
    llm_override: dict[str, str] | None = None,
) -> dict[str, Any]:
    """
    Entry point utama untuk dipanggil dari endpoint POST /chat di FastAPI.

    llm_override (opsional dari setting pemilik toko):
        {"base_url": "https://api.groq.com/openai/v1", "api_key": "gsk_...", "model": "llama-3.1-8b-instant"}
    """
    t0 = time.perf_counter()
    cfg = LLMConfig.from_env()
    if llm_override:
        if llm_override.get("base_url"):
            cfg.base_url = llm_override["base_url"].rstrip("/")
        if llm_override.get("api_key"):
            cfg.api_key = llm_override["api_key"]
        if llm_override.get("model"):
            cfg.model = llm_override["model"]

    # 1. Guardrail input kosong / acak
    if is_invalid_query(query):
        reply = "Mohon tuliskan nama barang, kategori, atau ukuran seragam yang ingin dicek stoknya."
        return {"reply": reply, "items": [], "is_fallback": True, "model": cfg.model, "latency_ms": 0}

    # 2. Hybrid retrieval di Supabase (dijalankan di thread agar tidak memblokir event loop)
    rows, filters = await asyncio.to_thread(retrieve_inventory, query, 5)

    # 3. Guardrail barang tidak ditemukan (hindari halusinasi)
    top_sem = rows[0]["semantic_score"] if rows else 0.0
    top_rrf = rows[0]["rrf_score"] if rows else 0.0
    if not rows or (top_sem < 0.35 and top_rrf < 0.015):
        reply = (
            f"Maaf, barang untuk pencarian \"{query}\" tidak ditemukan di katalog Toko Anugrah. "
            "Coba sebutkan nama produk, merk, atau ukuran seragam yang lebih spesifik."
        )
        latency_ms = int((time.perf_counter() - t0) * 1000)
        await asyncio.to_thread(_save_log, session_id, query, filters, [], reply, cfg.model, latency_ms, True)
        return {"reply": reply, "items": [], "is_fallback": True, "model": cfg.model, "latency_ms": latency_ms}

    # 4. Generate jawaban dari LLM (Local atau Cloud API sesuai cfg)
    context_json = _format_context(rows)
    try:
        reply = await _call_llm(query, context_json, cfg)
        is_fallback = False
    except Exception as exc:
        # Fallback aman jika LLM sedang mati/timeout: tetap tampilkan data stok mentah dari DB
        ringkas = "; ".join(
            f"{r['brand_or_name']} ({r['variant_value']}): toko {r['stock_store']}, "
            f"cadangan {r['stock_backup']} (Rp{int(r['price']):,})"
            for r in rows[:3]
        )
        reply = f"Layanan AI sedang sibuk ({type(exc).__name__}), berikut data langsung dari katalog: {ringkas}."
        is_fallback = True

    latency_ms = int((time.perf_counter() - t0) * 1000)
    await asyncio.to_thread(_save_log, session_id, query, filters, rows, reply, cfg.model, latency_ms, is_fallback)

    return {
        "reply": reply,
        "items": rows,
        "is_fallback": is_fallback,
        "model": cfg.model,
        "provider": "local" if cfg.is_local else "api",
        "latency_ms": latency_ms,
    }


# =============================================================================
# CONTOH PEMASANGAN DI backend/main.py (tinggal ganti stub POST /chat)
# =============================================================================
# from pydantic import BaseModel
# from rag import answer_query
#
# class LLMOverride(BaseModel):
#     base_url: str | None = None
#     api_key: str | None = None
#     model: str | None = None
#
# class ChatRequest(BaseModel):
#     message: str
#     session_id: str | None = None
#     llm: LLMOverride | None = None  # opsional: diisi jika pemilik pilih mode API / ganti model
#
# @app.post("/chat")
# async def chat(req: ChatRequest):
#     return await answer_query(
#         query=req.message,
#         session_id=req.session_id,
#         llm_override=req.llm.model_dump(exclude_none=True) if req.llm else None,
#     )