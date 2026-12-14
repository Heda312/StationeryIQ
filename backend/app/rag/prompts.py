"""System Prompts Dual-Intent (Inventory Bulleted List + Chat Bisnis/Toko), Konteks, & Fallback."""

from __future__ import annotations

from typing import Any

from app.config import DEFAULT_MAX_HISTORY_TURNS, get_settings
from app.domain import format_rupiah, normalize_product

INVALID_QUERY_REPLY = (
    "Mohon tuliskan nama barang, kategori, merk, atau pertanyaan seputar operasional Toko Anugrah."
)

GENERAL_FALLBACK_REPLY = (
    "Maaf, layanan asisten AI sedang sibuk sementara. "
    "Silakan coba lagi beberapa saat lagi, atau ketik nama produk untuk cek stok langsung dari katalog."
)

# Pola jawaban penolakan lama di riwayat chat yang tidak boleh ditiru ulang oleh LLM
_REFUSAL_HISTORY_MARKERS = (
    "tidak mencakup",
    "tidak ditemukan di katalog",
    "tidak termasuk dalam data",
)

SYSTEM_PROMPT = """Kamu adalah asisten operasional Toko Anugrah (toko ATK & Seragam Sekolah).
Tugasmu: laporkan stok dan harga produk dari DATA KATALOG yang diberikan untuk menjawab pertanyaan staf dalam Bahasa Indonesia yang ramah, ringkas, dan langsung ke inti.

Aturan ketat (Guardrails):
1. Semua barang di DATA KATALOG adalah hasil pencarian katalog Toko Anugrah (nomor 1 paling relevan). Pilih produk yang paling cocok dengan maksud pertanyaan staf walau susunan katanya sedikit berbeda.
2. ANTI-HALUSINASI: Gunakan HANYA angka harga, jumlah stok, lokasi (Toko, Gudang, Rumah), dan status yang tertulis persis di DATA KATALOG. Jangan pernah mengarang produk, harga, atau angka stok di luar data.
3. Wajib sebutkan: nama produk, ukuran/varian, harga Rupiah, rincian stok (Toko, Gudang, Rumah), total stok, dan status stok (TERSEDIA / MENIPIS / HABIS) persis dari data.
4. Jika status HABIS (Total 0), tegaskan stok sedang HABIS. Jika MENIPIS, tambahkan catatan singkat bahwa stok menipis.
5. Jika ada CATATAN PENCARIAN bahwa ukuran yang diminta tidak tersedia, sampaikan dulu secara singkat lalu laporkan ukuran alternatif dari DATA KATALOG.
6. Jangan tambahkan basa-basi panjang atau saran "langkah berikutnya" di luar data yang ditanyakan.

Format jawaban (wajib gunakan bulleted list dengan data asli dari DATA KATALOG):
Stok **<Nama Produk> (<Ukuran/Varian>)**:
- **Harga**: <Harga>
- **Stok Toko**: <Toko>
- **Stok Gudang**: <Gudang>
- **Stok Rumah**: <Rumah>
- **Total Stok**: <Total> pcs
- **Status Stok**: **<STATUS>**"""

GENERAL_SYSTEM_PROMPT = """Kamu adalah asisten operasional & bisnis Toko Anugrah (toko ATK & Seragam Sekolah).
Tugasmu: membantu staf dan pemilik toko dalam sapaan sehari-hari, operasional kasir, pelayanan pelanggan, strategi promo, display barang, perhitungan margin, dan rekomendasi paket ATK/seragam dalam Bahasa Indonesia yang ramah, praktis, dan ringkas.

Aturan ketat (Guardrails):
1. FOKUS TOKO & BISNIS: Jawab hanya topik seputar Toko Anugrah, operasional toko, penjualan ATK/seragam, atau bisnis ritel. Jika ditanya topik di luar itu (mis. politik, pemrograman, PR sekolah, gosip, kesehatan), tolak dengan sopan dalam 1-2 kalimat lalu tawarkan bantuan terkait stok atau operasional Toko Anugrah.
2. ANTI-HALUSINASI STOK: Jangan pernah mengarang nama produk, harga, atau jumlah stok Toko Anugrah. Jika tidak ada REFERENSI KATALOG dan pengguna menanyakan stok/harga pasti, sarankan mereka mengetik nama produk atau ukurannya (mis. "cek stok seragam putih SD M").
3. Jika REFERENSI KATALOG diberikan di pesan pengguna, jadikan itu bahan utama rekomendasi dan gunakan HANYA angka harga/stok yang tertulis di sana.
4. Gunakan bulleted list yang singkat dan mudah dibaca saat memberikan poin saran atau rekomendasi. Jangan tambahkan basa-basi panjang."""


def format_inventory_context(
    items: list[dict[str, Any]],
    filters: dict[str, Any] | None = None,
) -> str:
    """Format daftar hasil retrieval menjadi teks terstruktur ringkas untuk konteks LLM."""
    lines: list[str] = []
    if filters and filters.get("size_fallback") and filters.get("size"):
        lines.append(
            f"CATATAN PENCARIAN: Ukuran spesifik '{filters['size']}' tidak ditemukan; "
            "daftar berikut adalah ukuran/varian alternatif yang paling relevan."
        )

    for idx, raw in enumerate(items, start=1):
        item = normalize_product(raw)
        name = item["brand_or_name"] or item["base_name"] or "Produk"
        base_name = item["base_name"]
        label = f"{name} ({base_name})" if base_name and base_name.lower() != name.lower() else name
        lines.append(
            f"{idx}. {label} | Jenis: {item['dataset_type'] or '-'} | "
            f"Kategori: {item['category'] or '-'} | "
            f"Ukuran/Varian: {item['variant_value'] or '-'} | "
            f"Harga: {format_rupiah(raw.get('price'))} | Status: {item['stock_status']} | "
            f"Stok: Total {item['total_stock']} "
            f"(Toko: {item['stock_store']}, Gudang: {item['stock_inv']}, Rumah: {item['stock_home']})"
        )

    return "\n".join(lines)


def _is_stale_refusal_turn(turn: dict[str, Any]) -> bool:
    if turn.get("is_fallback"):
        return True
    reply = str(turn.get("bot_reply") or turn.get("content") or "").lower()
    return any(marker in reply for marker in _REFUSAL_HISTORY_MARKERS)


def _append_history_messages(
    messages: list[dict[str, str]],
    history: list[dict[str, Any]] | None,
    max_history_turns: int | None,
) -> None:
    """Tambahkan maks N turn riwayat percakapan bersih (melewati fallback/penolakan lama)."""
    if not history:
        return
    turns_limit = (
        max_history_turns
        if max_history_turns is not None
        else (get_settings().rag.max_history_turns or DEFAULT_MAX_HISTORY_TURNS)
    )
    clean_history = [turn for turn in history if not _is_stale_refusal_turn(turn)]
    for turn in clean_history[-turns_limit:]:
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


def build_rag_messages(
    query: str,
    items: list[dict[str, Any]],
    history: list[dict[str, Any]] | None = None,
    filters: dict[str, Any] | None = None,
    max_history_turns: int | None = None,
) -> list[dict[str, str]]:
    """Susun messages OpenAI-compatible untuk intent Inventory RAG."""
    messages: list[dict[str, str]] = [{"role": "system", "content": SYSTEM_PROMPT}]
    _append_history_messages(messages, history, max_history_turns)
    context_block = format_inventory_context(items, filters=filters)
    messages.append(
        {
            "role": "user",
            "content": (
                f"DATA KATALOG TOKO ANUGRAH (paling relevan di urutan teratas):\n{context_block}\n\n"
                f"PERTANYAAN STAF:\n{query.strip()}\n\n"
                "INSTRUKSI: Jawab langsung pertanyaan staf memakai produk yang paling relevan dari DATA KATALOG di atas "
                "(sebutkan nama produk, ukuran/varian, status stok, total stok beserta rincian Toko/Gudang/Rumah, dan harga)."
            ),
        }
    )
    return messages


def build_general_messages(
    query: str,
    history: list[dict[str, Any]] | None = None,
    items: list[dict[str, Any]] | None = None,
    max_history_turns: int | None = None,
) -> list[dict[str, str]]:
    """Susun messages OpenAI-compatible untuk intent Chat Bisnis/Toko (+ opsional Soft-RAG)."""
    messages: list[dict[str, str]] = [{"role": "system", "content": GENERAL_SYSTEM_PROMPT}]
    _append_history_messages(messages, history, max_history_turns)
    if items:
        context_block = format_inventory_context(items)
        user_content = (
            f"REFERENSI KATALOG TOKO ANUGRAH (opsional untuk mendukung rekomendasi):\n{context_block}\n\n"
            f"PERTANYAAN PENGGUNA:\n{query.strip()}\n\n"
            "INSTRUKSI: Jawab dengan ramah dan praktis. Gunakan referensi katalog di atas bila relevan "
            "(jangan mengarang angka harga/stok di luar referensi)."
        )
    else:
        user_content = query.strip()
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

    for raw in items[:3]:
        item = normalize_product(raw)
        name = item["brand_or_name"] or item["base_name"] or "Produk"
        variant = item["variant_value"] or "-"
        lines.append(
            f"- {name} ({variant}): {item['stock_status']} | Total {item['total_stock']} "
            f"(Toko: {item['stock_store']}, Gudang: {item['stock_inv']}, Rumah: {item['stock_home']}) | "
            f"{format_rupiah(raw.get('price'))}"
        )
    return "\n".join(lines)
