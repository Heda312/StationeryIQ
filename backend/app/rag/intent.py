"""Analisis Query Ringan (0 ms): Ekstraksi Filter Katalog & Klasifikasi Dual-Intent."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Literal

IntentType = Literal["inventory", "general", "inventory_crud"]

# =============================================================================
# 1. Kamus Keyword & Pola Regex
# =============================================================================

_SERAGAM_KEYWORDS: tuple[str, ...] = (
    "seragam", "baju", "kemeja", "celana", "rok", "pramuka", "siaga", "penggalang",
    "atasan", "bawahan", "dasi", "topi", "sabuk", "gesper", "ikat pinggang",
    "kaos kaki", "jilbab", "kerudung",
)

_ATK_KEYWORDS: tuple[str, ...] = (
    "atk", "pulpen", "bolpoin", "ballpoint", "pena", "pensil", "penghapus", "stip",
    "rautan", "serutan", "penggaris", "buku", "kertas", "hvs", "folio", "spidol",
    "stabilo", "highlighter", "lem", "gunting", "cutter", "lakban", "selotip",
    "isolasi", "stapler", "staples", "steples", "hekler", "klip", "paperclip",
    "binder", "map", "folder", "amplop", "tip-ex", "tipex", "tipe-x", "correction",
    "tinta", "kalkulator", "jangka", "busur", "crayon", "krayon", "cat air", "kuas",
    "plastisin", "origami", "sticky note", "post-it", "label", "nota", "kwitansi",
    "faktur", "papan jalan", "clipboard", "tempat pensil", "kotak pensil",
)

_CRUD_COMMAND_PHRASES: tuple[str, ...] = (
    "tambah stok", "tambahkan stok", "naikkan stok", "kurangi stok", "kurangin stok",
    "potong stok", "set stok", "ubah stok", "ganti stok", "update stok",
    "stok masuk", "stok keluar", "restock", "restok",
    "ubah harga", "ganti harga", "update harga", "naikkan harga", "turunkan harga", "set harga",
    "ubah min stok", "ubah minimum stok", "set min stok", "update min stok",
    "edit produk", "edit barang", "edit varian", "ubah data", "update data",
    "ubah produk", "ubah barang", "update produk", "update barang",
    "tambah produk", "tambah barang", "tambahkan produk", "tambahkan barang",
    "buat produk", "buat barang", "input produk", "input barang",
    "daftarkan produk", "daftarkan barang", "tambah varian", "tambahkan varian",
    "add product", "create product", "update stock", "update price",
    "hapus produk", "hapus barang", "hapus varian", "hapus sku",
    "delete produk", "delete barang", "delete varian", "delete sku",
)

_ADVISORY_QUESTION_PREFIXES: tuple[str, ...] = (
    "cara ", "bagaimana ", "gimana ", "tips ", "trik ", "strategi ", "mengapa ", "kenapa ",
)

_EXPLICIT_INVENTORY_TERMS: tuple[str, ...] = (
    "cek stok", "check stok", "berapa stok", "sisa stok", "stok berapa", "stoknya",
    "harga berapa", "berapa harga", "harganya", "ada stok", "masih ada", "ready stok",
    "stok habis", "stok menipis", "cari barang", "cari produk", "cek harga",
    "cek barang", "cek produk", "di gudang", "di toko", "di rumah",
    "stok", "stock", "harga", "price", "ready", "tersedia", "habis", "menipis",
    "katalog", "varian", "ukuran", "size",
)

_GREETING_PHRASES: tuple[str, ...] = (
    "selamat pagi", "selamat siang", "selamat sore", "selamat malam",
    "terima kasih", "makasih", "thanks", "thank you",
    "siapa kamu", "kamu siapa", "bisa bantu apa", "apa kabar",
)

_GREETING_WORDS: tuple[str, ...] = (
    "halo", "hallo", "hello", "hai", "hi", "hey", "pagi", "siang", "sore", "malam",
    "assalamualaikum", "permisi", "tes", "test", "ping",
)

_BUSINESS_ADVICE_WORDS: tuple[str, ...] = (
    "tips", "trik", "strategi", "promo", "promosi", "diskon", "bundling", "bundle",
    "display", "pajang", "margin", "profit", "untung", "keuntungan", "laba", "omzet",
    "omset", "penjualan", "jualan", "pelanggan", "pembeli", "customer", "komplain",
    "keluhan", "supplier", "pemasok", "kulakan", "pembukuan", "keuangan", "modal",
    "karyawan", "kasir", "operasional", "bisnis", "usaha", "marketing", "iklan",
    "caption", "konten", "ide", "saran", "rekomendasi", "rekomendasikan",
    "bagaimana", "gimana", "kenapa", "mengapa", "cara", "buatkan", "bikin", "susun",
    "jelaskan",
)

_EXPLICIT_SIZE_PATTERN = re.compile(
    r"\b(?:ukuran|ukurannya|size|uk\.?|no\.?|nomor)\s*[:=]?\s*"
    r"(xxxl|xxl|xl|xs|l\d{1,2}|\d{1,2}\s*1/2|[sml]|\d{1,2})\b",
    flags=re.IGNORECASE,
)
_IMPLICIT_CLOTHING_SIZE_PATTERN = re.compile(r"\b(xxxl|xxl|xl|xs|l\d{1,2})\b", flags=re.IGNORECASE)
_STANDALONE_SML_PATTERN = re.compile(r"(?:^|\s)(s|m|l)(?:\s*$|[?!.,])", flags=re.IGNORECASE)
_FOLLOWUP_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"^\s*(?:kalau|kalo|yg|yang)\s+", flags=re.IGNORECASE),
    re.compile(r"\b(?:ukuran|size|no\.?|nomor|warna|merk|merek|lain|lainnya)\b", flags=re.IGNORECASE),
)


def _contains_any(text_lower: str, terms: tuple[str, ...]) -> bool:
    for term in terms:
        if " " in term:
            if term in text_lower:
                return True
        elif re.search(rf"\b{re.escape(term)}\b", text_lower):
            return True
    return False


def _normalize_size(raw: str) -> str:
    return re.sub(r"\s+", " ", raw.strip()).upper()


# =============================================================================
# 2. Ekstraksi Filter Katalog (`dataset_type` & `size`)
# =============================================================================


def extract_query_filters(query: str) -> dict[str, Any]:
    """Ekstrak filter `dataset_type` ('ATK' | 'SERAGAM' | None) dan `size` (str | None)."""
    q = (query or "").strip()
    q_lower = q.lower()

    has_seragam = _contains_any(q_lower, _SERAGAM_KEYWORDS)
    has_atk = _contains_any(q_lower, _ATK_KEYWORDS)

    dataset_type: str | None = None
    if has_seragam and not has_atk:
        dataset_type = "SERAGAM"
    elif has_atk and not has_seragam:
        dataset_type = "ATK"

    size: str | None = None
    # Jangan jadikan nomor ATK (mis. "isi staples no 10", "kertas ukuran A4") sebagai filter size seragam
    if dataset_type != "ATK":
        if explicit := _EXPLICIT_SIZE_PATTERN.search(q):
            size = _normalize_size(explicit.group(1))
        elif implicit := _IMPLICIT_CLOTHING_SIZE_PATTERN.search(q):
            size = _normalize_size(implicit.group(1))
        elif dataset_type == "SERAGAM" and (sml := _STANDALONE_SML_PATTERN.search(q)):
            size = _normalize_size(sml.group(1))

    return {"dataset_type": dataset_type, "size": size}


# =============================================================================
# 3. Klasifikasi Dual-Intent (`inventory` vs `general` + Soft-RAG)
# =============================================================================


@dataclass(frozen=True)
class IntentDecision:
    """Hasil klasifikasi intent beserta flag apakah perlu Soft-RAG katalog."""

    intent: IntentType
    use_soft_rag: bool = False
    reason: str = ""


def _last_turn_was_inventory(history: list[dict[str, Any]] | None) -> bool:
    if not history:
        return False
    last = history[-1]
    extracted = last.get("extracted_filters")
    if isinstance(extracted, dict) and extracted.get("intent") in {"inventory", "general"}:
        return extracted["intent"] == "inventory"
    return bool(last.get("retrieved_variant_ids"))


def classify_intent(
    query: str,
    history: list[dict[str, Any]] | None = None,
) -> IntentDecision:
    """Klasifikasikan query ke 'inventory' (RAG ketat) atau 'general' (Chat Bisnis/Toko)."""
    cleaned = (query or "").strip()
    q_lower = cleaned.lower()
    words = re.findall(r"[a-zA-Z0-9]+", q_lower)

    filters = extract_query_filters(cleaned)
    has_catalog_entity = bool(filters.get("dataset_type") or filters.get("size"))
    has_explicit_inv = _contains_any(q_lower, _EXPLICIT_INVENTORY_TERMS)
    has_business_advice = _contains_any(q_lower, _BUSINESS_ADVICE_WORDS)
    has_crud_command = _contains_any(q_lower, _CRUD_COMMAND_PHRASES) and not q_lower.startswith(
        _ADVISORY_QUESTION_PREFIXES
    )
    has_greeting = _contains_any(q_lower, _GREETING_PHRASES) or (
        len(words) <= 4 and _contains_any(q_lower, _GREETING_WORDS)
    )

    # 0. Perintah mutasi inventaris eksplisit (CRUD via chatbot wajib konfirmasi)
    if has_crud_command:
        return IntentDecision(intent="inventory_crud", use_soft_rag=False, reason="crud_command")

    # 1. Sapaan murni tanpa sinyal inventaris
    if has_greeting and not has_explicit_inv and not has_catalog_entity:
        return IntentDecision(intent="general", use_soft_rag=False, reason="greeting")

    # 2. Tanya bisnis/strategi/rekomendasi (+ Soft-RAG jika menyebut produk katalog)
    if has_business_advice and not has_explicit_inv:
        if has_catalog_entity:
            return IntentDecision(
                intent="general", use_soft_rag=True, reason="advisory_with_catalog_context"
            )
        return IntentDecision(intent="general", use_soft_rag=False, reason="business_advice")

    # 3. Cek stok/harga/katalog eksplisit
    if has_explicit_inv:
        return IntentDecision(intent="inventory", use_soft_rag=False, reason="explicit_inventory")

    # 4. Menyebut entitas produk ATK/Seragam atau ukuran pakaian
    if has_catalog_entity:
        return IntentDecision(intent="inventory", use_soft_rag=False, reason="catalog_entity")

    # 5. Pertanyaan lanjutan singkat setelah percakapan stok
    if (
        len(words) <= 5
        and _last_turn_was_inventory(history)
        and any(p.search(cleaned) for p in _FOLLOWUP_PATTERNS)
    ):
        return IntentDecision(intent="inventory", use_soft_rag=False, reason="inventory_followup")

    # 6. Default obrolan umum -> 'general' (ditangani Soft Guardrail di system prompt)
    return IntentDecision(intent="general", use_soft_rag=False, reason="general_chat")
