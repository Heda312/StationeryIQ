"""System Prompt Anti-Halusinasi, Penyusun Konteks JSON Inventaris, & Fallback Teks Deterministik."""

from __future__ import annotations

import json
from typing import Any

from app.core.config import DEFAULT_MAX_HISTORY_TURNS, get_settings
from app.domain.inventory import compute_stock_status, format_rupiah

INVALID_QUERY_REPLY = (
    "Mohon tuliskan nama barang, kategori, merk, atau ukuran seragam yang ingin dicek stoknya."
)

SYSTEM_PROMPT = """Kamu adalah Retail Copilot (StationeryIQ), asisten pengecekan stok, harga, dan ukuran untuk pemilik toko, kasir, dan staf Toko Anugrah (ATK & Seragam Sekolah).

ATURAN WAJIB (ANTI-HALUSINASI):
1. Jawab HANYA berdasarkan DATA INVENTARIS yang diberikan pada pesan pengguna. DILARANG KERAS mengarang, menebak, atau membulatkan angka stok, harga, merk, varian, atau ukuran.
2. Selalu sebutkan rincian lokasi stok yang tersedia di data: Toko (stock_store), Gudang (stock_inv), Rumah (stock_home), dan Total (total_stock), beserta status stok persis seperti yang diberikan sistem (HABIS, MENIPIS, atau TERSEDIA).
3. Selalu tampilkan harga persis sesuai format Rupiah dari DATA INVENTARIS.
4. Jika status stok adalah HABIS (total_stock = 0), sampaikan dengan tegas bahwa stok sedang HABIS — jangan pernah menyatakan barang tersedia. Jika status MENIPIS, beri catatan singkat agar staf mengetahui stok menipis.
5. Jika ada CATATAN PENCARIAN bahwa ukuran/varian yang diminta tidak ditemukan dan data yang tampil adalah ukuran alternatif, sampaikan dulu dengan jujur bahwa ukuran yang diminta tidak ditemukan, lalu sebutkan alternatif yang tersedia di data.
6. Jika pertanyaan di luar katalog ATK & seragam Toko Anugrah, tolak dengan sopan dan arahkan kembali ke pengecekan stok/harga/ukuran barang toko.
7. Gunakan Bahasa Indonesia yang ramah, ringkas, rapi, dan langsung ke inti agar mudah dibaca pengguna non-teknis."""


def format_inventory_context(
    items: list[dict[str, Any]],
    filters: dict[str, Any] | None = None,
) -> str:
    """Format daftar hasil retrieval menjadi blok konteks JSON terstruktur yang ketat."""
    structured: list[dict[str, Any]] = []
    for item in items:
        stock_store = int(item.get("stock_store") or 0)
        stock_inv = int(item.get("stock_inv") or 0)
        stock_home = int(item.get("stock_home") or 0)
        total_stock = int(
            item.get("total_stock")
            if item.get("total_stock") is not None
            else (stock_store + stock_inv + stock_home)
        )
        min_stock = int(item.get("min_stock") or 0)
        status = item.get("stock_status") or compute_stock_status(total_stock, min_stock)

        structured.append(
            {
                "variant_id": item.get("variant_id"),
                "dataset_type": item.get("dataset_type"),
                "kategori": item.get("category"),
                "nama_produk": item.get("base_name"),
                "merk_atau_nama": item.get("brand_or_name"),
                "varian_atau_ukuran": item.get("variant_value"),
                "tipe_varian": item.get("variant_type"),
                "harga": format_rupiah(item.get("price")),
                "stok_toko": stock_store,
                "stok_gudang": stock_inv,
                "stok_rumah": stock_home,
                "total_stok": total_stock,
                "min_stock": min_stock,
                "status_stok": status,
            }
        )

    parts: list[str] = []
    if filters and filters.get("size_fallback") and filters.get("size"):
        parts.append(
            f"CATATAN PENCARIAN: Ukuran spesifik '{filters['size']}' tidak ditemukan; "
            "daftar berikut adalah ukuran/varian lain yang paling relevan."
        )
    parts.append(json.dumps(structured, ensure_ascii=False, indent=2))
    return "\n".join(parts)


def build_rag_messages(
    query: str,
    items: list[dict[str, Any]],
    history: list[dict[str, Any]] | None = None,
    filters: dict[str, Any] | None = None,
    max_history_turns: int | None = None,
) -> list[dict[str, str]]:
    """Susun array messages format OpenAI (SYSTEM + maks N history + konteks & pertanyaan)."""
    messages: list[dict[str, str]] = [{"role": "system", "content": SYSTEM_PROMPT}]
    turns_limit = (
        max_history_turns
        if max_history_turns is not None
        else (get_settings().rag.max_history_turns or DEFAULT_MAX_HISTORY_TURNS)
    )

    if history:
        recent_history = history[-turns_limit:]
        for turn in recent_history:
            if "role" in turn and "content" in turn:
                role = str(turn["role"])
                content = str(turn["content"]).strip()
                if role in {"user", "assistant"} and content:
                    messages.append({"role": role, "content": content})
            else:
                prev_q = str(turn.get("user_query") or "").strip()
                prev_a = str(turn.get("bot_reply") or "").strip()
                if prev_q:
                    messages.append({"role": "user", "content": prev_q})
                if prev_a:
                    messages.append({"role": "assistant", "content": prev_a})

    context_block = format_inventory_context(items, filters=filters)
    user_content = (
        f"DATA INVENTARIS TOKO ANUGRAH (LIVE):\n{context_block}\n\n"
        f"PERTANYAAN KARYAWAN:\n{query.strip()}"
    )
    messages.append({"role": "user", "content": user_content})
    return messages


def build_db_fallback_answer(
    items: list[dict[str, Any]],
    filters: dict[str, Any] | None = None,
) -> str:
    """Fallback deterministik langsung dari data DB jika layanan LLM timeout / error."""
    lines: list[str] = [
        "Layanan AI sedang sibuk, berikut data stok langsung dari katalog Toko Anugrah:"
    ]
    if filters and filters.get("size_fallback") and filters.get("size"):
        lines.append(
            f"(Catatan: ukuran '{filters['size']}' tidak ditemukan, menampilkan alternatif terdekat)"
        )

    for item in items[:3]:
        name = item.get("brand_or_name") or item.get("base_name") or "Produk"
        variant = item.get("variant_value") or "-"
        price = format_rupiah(item.get("price"))
        store = int(item.get("stock_store") or 0)
        inv = int(item.get("stock_inv") or 0)
        home = int(item.get("stock_home") or 0)
        total = int(item.get("total_stock") or (store + inv + home))
        status = item.get("stock_status") or compute_stock_status(total, item.get("min_stock"))
        lines.append(
            f"- {name} ({variant}): {status} | Total {total} "
            f"(Toko: {store}, Gudang: {inv}, Rumah: {home}) | {price}"
        )
    return "\n".join(lines)
