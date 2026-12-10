"""System Prompt Anti-Halusinasi, Penyusun Konteks Inventaris Ringkas, & Fallback Teks Deterministik."""

from __future__ import annotations

from typing import Any

from app.core.config import DEFAULT_MAX_HISTORY_TURNS, get_settings
from app.domain.inventory import compute_stock_status, format_rupiah

INVALID_QUERY_REPLY = (
    "Mohon tuliskan nama barang, kategori, merk, atau ukuran seragam yang ingin dicek stoknya."
)

SYSTEM_PROMPT = """Kamu adalah StationeryIQ, asisten pengecekan stok, harga, dan ukuran untuk staf Toko Anugrah (ATK & Seragam Sekolah).

ATURAN WAJIB:
1. DATA INVENTARIS pada pesan pengguna adalah hasil pencarian katalog yang SUDAH relevan (diurutkan dari yang paling cocok di nomor 1). Pengguna sering memakai istilah sehari-hari (mis. "seragam putih rok" merujuk ke "Rok Putih Panjang" pada jenis SERAGAM). JANGAN menolak hanya karena perbedaan kata — langsung jawab menggunakan produk yang cocok dari DATA INVENTARIS.
2. Jawab HANYA memakai angka stok, harga, nama produk, dan ukuran dari DATA INVENTARIS. DILARANG mengarang atau mengubah angka.
3. Untuk setiap produk relevan yang disebutkan, cantumkan persis: nama produk & ukuran/varian, status stok (HABIS / MENIPIS / TERSEDIA), total stok beserta rincian lokasi (Toko, Gudang, Rumah), dan harga Rupiah persis seperti di data.
4. Jika status HABIS (Total 0), tegaskan stok sedang HABIS. Jika MENIPIS, tambahkan catatan singkat bahwa stok menipis.
5. Jika ada CATATAN PENCARIAN bahwa ukuran yang diminta tidak ditemukan, sampaikan dulu dengan jujur bahwa ukuran tersebut tidak ada, lalu tawarkan ukuran alternatif dari DATA INVENTARIS.
6. Hanya tolak jika pertanyaan jelas di luar katalog ATK & seragam Toko Anugrah.
7. Gunakan Bahasa Indonesia yang ramah, ringkas, rapi, dan langsung ke inti."""


def format_inventory_context(
    items: list[dict[str, Any]],
    filters: dict[str, Any] | None = None,
) -> str:
    """Format daftar hasil retrieval menjadi daftar teks terstruktur ringkas agar cepat & akurat di LLM lokal."""
    lines: list[str] = []
    if filters and filters.get("size_fallback") and filters.get("size"):
        lines.append(
            f"CATATAN PENCARIAN: Ukuran spesifik '{filters['size']}' tidak ditemukan; "
            "daftar berikut adalah ukuran/varian alternatif yang paling relevan."
        )

    for idx, item in enumerate(items, start=1):
        name = str(item.get("brand_or_name") or item.get("base_name") or "Produk").strip()
        base_name = str(item.get("base_name") or "").strip()
        label = (
            f"{name} ({base_name})"
            if base_name and base_name.lower() != name.lower()
            else name
        )
        dataset_type = str(item.get("dataset_type") or "-").strip()
        category = str(item.get("category") or "-").strip()
        variant = str(item.get("variant_value") or "-").strip()
        price_str = format_rupiah(item.get("price"))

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

        lines.append(
            f"{idx}. {label} | Jenis: {dataset_type} | Kategori: {category} | "
            f"Ukuran/Varian: {variant} | Harga: {price_str} | Status: {status} | "
            f"Stok: Total {total_stock} (Toko: {stock_store}, Gudang: {stock_inv}, Rumah: {stock_home})"
        )

    return "\n".join(lines)


def build_rag_messages(
    query: str,
    items: list[dict[str, Any]],
    history: list[dict[str, Any]] | None = None,
    filters: dict[str, Any] | None = None,
    max_history_turns: int | None = None,
) -> list[dict[str, str]]:
    """Susun array messages format OpenAI (SYSTEM + maks N history non-fallback + konteks & pertanyaan)."""
    messages: list[dict[str, str]] = [{"role": "system", "content": SYSTEM_PROMPT}]
    turns_limit = (
        max_history_turns
        if max_history_turns is not None
        else (get_settings().rag.max_history_turns or DEFAULT_MAX_HISTORY_TURNS)
    )

    if history:
        # Abaikan riwayat fallback/penolakan agar tidak meracuni pola jawaban LLM berikutnya
        clean_history = [turn for turn in history if not turn.get("is_fallback")]
        recent_history = clean_history[-turns_limit:]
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
