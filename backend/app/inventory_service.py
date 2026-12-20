"""Layanan Manajemen Inventory StationeryIQ: CRUD (3 tabel), Sync Embedding, & Impor/Ekspor CSV/Excel."""

from __future__ import annotations

import io
import logging
import re
import threading
import time
import uuid
from typing import Any, Literal

import pandas as pd

from app import database
from app.domain import normalize_product
from app.excel_export import (
    DATA_HEADER_ROW,
    DATA_IMPORT_HEADER_MAP,
    DATA_SHEET,
    build_inventory_excel_bytes,
)
from app.rag.clients import EmbeddingError, embed_query, embed_texts

logger = logging.getLogger("stationeryiq.inventory")

# Sinonim kategori bawaan agar search_document selalu konsisten dengan scripts/ingest_inventory.py
SERAGAM_SYNONYMS: dict[str, list[str]] = {
    "Baju": ["kemeja", "baju sekolah", "seragam atasan", "atasan sekolah"],
    "Celana": ["celana sekolah", "seragam bawahan", "bawahan sekolah"],
    "Rok": ["rok sekolah", "seragam bawahan", "bawahan sekolah"],
}

EXPORT_COLUMNS: list[str] = [
    "variant_id",
    "product_id",
    "dataset_type",
    "category",
    "base_name",
    "brand_or_name",
    "variant_value",
    "variant_type",
    "price",
    "stock_store",
    "stock_inv",
    "stock_home",
    "total_stock",
    "min_stock",
    "stock_status",
]

TEMPLATE_COLUMNS: list[str] = [
    "variant_id",
    "product_id",
    "dataset_type",
    "category",
    "base_name",
    "brand_or_name",
    "variant_value",
    "variant_type",
    "price",
    "stock_store",
    "stock_inv",
    "stock_home",
    "min_stock",
]

# Cache server-side untuk preview import 2-tahap (TTL 10 menit)
_IMPORT_LOCK = threading.Lock()
_PENDING_IMPORTS: dict[str, dict[str, Any]] = {}
_IMPORT_TTL_SECONDS = 600
MAX_IMPORT_FILE_BYTES = 5 * 1024 * 1024  # Batas ukuran unggah 5 MB (anti-DoS memori)
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _sanitize_spreadsheet_cell(val: Any) -> Any:
    """Cegah CSV / Excel Formula Injection pada teks yang diekspor."""
    if isinstance(val, str) and val and val[0] in _FORMULA_PREFIXES:
        return "'" + val
    return val


class InventoryNotFoundError(LookupError):
    """Varian/produk tidak ditemukan di database."""


class InventoryValidationError(ValueError):
    """Input mutasi atau file import tidak valid."""


# =============================================================================
# 1. Helper Pembentukan Dokumen Pencarian, ID Otomatis, & Embedding Graceful
# =============================================================================


def normalize_dataset_type(raw: Any) -> Literal["ATK", "SERAGAM"]:
    val = str(raw or "").strip().upper()
    if val in {"ATK", "ALAT TULIS"}:
        return "ATK"
    if val in {"SERAGAM", "SERAGAM SEKOLAH", "BAJU", "PAKAIAN"}:
        return "SERAGAM"
    raise InventoryValidationError(
        f"Tipe katalog '{raw}' tidak valid. Gunakan 'ATK' atau 'SERAGAM'."
    )


def default_variant_type(dataset_type: str, raw_type: Any = None) -> str:
    cleaned = str(raw_type or "").strip().lower()
    if cleaned in {"size", "variant_name"}:
        return cleaned
    return "size" if dataset_type == "SERAGAM" else "variant_name"


def build_search_document(
    *,
    dataset_type: str,
    category: str,
    brand_or_name: str,
    variant_value: str,
    synonyms: list[str] | None = None,
) -> str:
    """Bangun teks `search_document` konsisten dengan `scripts/ingest_inventory.py`."""
    syns = list(synonyms or [])
    if not syns and dataset_type == "SERAGAM":
        syns = SERAGAM_SYNONYMS.get(category, ["seragam sekolah"])
    syn_str = ", ".join(s.strip() for s in syns if str(s).strip())

    if dataset_type == "SERAGAM":
        doc = f"{brand_or_name} ukuran {variant_value} | kategori: {category} seragam sekolah"
    else:
        doc = f"{category} {brand_or_name} {variant_value} | kategori: {category}"

    if syn_str:
        doc += f" | sinonim: {syn_str}"
    return doc.strip()


def _try_embed_single(search_doc: str) -> tuple[list[float] | None, str | None]:
    """Hasilkan vektor embedding tunggal; jika layanan embedding mati, kembalikan warning."""
    try:
        vec = embed_query(search_doc)
        return [round(float(x), 6) for x in vec], None
    except (EmbeddingError, RuntimeError, Exception) as exc:  # noqa: BLE001
        logger.warning("Auto-embedding dilewati saat simpan inventory: %s", exc)
        return None, (
            "Data tersimpan, namun sinkronisasi vektor AI (embedding) tertunda karena "
            "layanan embedding tidak terjangkau. Gunakan tombol 'Sync Embedding' nanti."
        )


def _try_embed_batch(
    docs: list[str],
    batch_size: int = 32,
) -> tuple[list[list[float] | None], bool, str | None]:
    """Hasilkan batch vektor embedding secara graceful untuk import massal."""
    if not docs:
        return [], True, None
    results: list[list[float] | None] = []
    try:
        for start in range(0, len(docs), batch_size):
            chunk = docs[start : start + batch_size]
            vectors = embed_texts(chunk)
            for vec in vectors:
                results.append([round(float(x), 6) for x in vec])
        return results, True, None
    except (EmbeddingError, RuntimeError, Exception) as exc:  # noqa: BLE001
        logger.warning("Batch auto-embedding dilewati saat import: %s", exc)
        return (
            [None] * len(docs),
            False,
            ("Semua data berhasil diimpor, namun sinkronisasi embedding AI tertunda "
            "(pastikan Ollama/embedding aktif lalu klik 'Sync Embedding')."),
        )


def _generate_next_ids(
    existing_items: list[dict[str, Any]],
    dataset_type: str,
    requested_product_id: str | None = None,
    requested_variant_id: str | None = None,
) -> tuple[str, str]:
    """Buat `product_id` dan `variant_id` berurutan bila tidak diisi secara manual."""
    prefix = "SER" if dataset_type == "SERAGAM" else "ATK"
    existing_pids = {str(x.get("product_id") or "").strip() for x in existing_items}
    existing_vids = {str(x.get("variant_id") or "").strip() for x in existing_items}

    pid = (requested_product_id or "").strip()
    if not pid:
        max_num = 0
        pattern = re.compile(rf"^{prefix}(\d+)$", re.IGNORECASE)
        for existing in existing_pids:
            m = pattern.match(existing)
            if m:
                max_num = max(max_num, int(m.group(1)))
        pid = f"{prefix}{max_num + 1:03d}"
        while pid in existing_pids:
            max_num += 1
            pid = f"{prefix}{max_num + 1:03d}"

    vid = (requested_variant_id or "").strip()
    if not vid:
        sub_idx = 1
        while f"{pid}-{sub_idx:02d}" in existing_vids:
            sub_idx += 1
        vid = f"{pid}-{sub_idx:02d}"

    return pid, vid


def _upsert_stocks_supabase(
    client: Any,
    variant_id: str,
    stock_store: int,
    stock_inv: int,
    stock_home: int,
) -> None:
    rows = [
        {"variant_id": variant_id, "stock_source": "stock_store", "quantity": max(0, int(stock_store))},
        {"variant_id": variant_id, "stock_source": "stock_inv", "quantity": max(0, int(stock_inv))},
        {"variant_id": variant_id, "stock_source": "stock_home", "quantity": max(0, int(stock_home))},
    ]
    client.table("inventory_stocks").upsert(rows, on_conflict="variant_id,stock_source").execute()


def _validate_numeric_fields(
    *,
    price: float,
    stock_store: int,
    stock_inv: int,
    stock_home: int,
    min_stock: int,
) -> None:
    if price < 0:
        raise InventoryValidationError("Harga tidak boleh bernilai negatif.")
    if stock_store < 0 or stock_inv < 0 or stock_home < 0:
        raise InventoryValidationError("Jumlah stok (Toko/Gudang/Rumah) tidak boleh negatif.")
    if min_stock < 0:
        raise InventoryValidationError("Batas stok minimum (min_stock) tidak boleh negatif.")


# =============================================================================
# 2. Operasi CRUD Inventory (Create, Update, Adjust Stock, Delete)
# =============================================================================


def create_inventory_item(data: dict[str, Any]) -> dict[str, Any]:
    """Tambah varian barang baru ke `products`, `product_variants`, & `inventory_stocks`."""
    dataset_type = normalize_dataset_type(data.get("dataset_type") or "ATK")
    category = str(data.get("category") or "").strip()
    brand_or_name = str(data.get("brand_or_name") or "").strip()
    variant_value = str(data.get("variant_value") or "").strip() or "Standar"
    base_name = str(data.get("base_name") or "").strip() or (
        brand_or_name if dataset_type == "SERAGAM" else f"{category} ({brand_or_name})"
    )
    variant_type = default_variant_type(dataset_type, data.get("variant_type"))

    if not category:
        raise InventoryValidationError("Kategori barang wajib diisi.")
    if not brand_or_name:
        raise InventoryValidationError("Nama / merk barang wajib diisi.")

    price = round(float(data.get("price") or 0), 2)
    stock_store = int(data.get("stock_store") or 0)
    stock_inv = int(data.get("stock_inv") or 0)
    stock_home = int(data.get("stock_home") or 0)
    min_stock = int(data.get("min_stock") or 0)
    _validate_numeric_fields(
        price=price,
        stock_store=stock_store,
        stock_inv=stock_inv,
        stock_home=stock_home,
        min_stock=min_stock,
    )

    existing = database.fetch_products()
    product_id, variant_id = _generate_next_ids(
        existing,
        dataset_type=dataset_type,
        requested_product_id=data.get("product_id"),
        requested_variant_id=data.get("variant_id"),
    )

    if any(str(x.get("variant_id") or "").lower() == variant_id.lower() for x in existing):
        raise InventoryValidationError(f"SKU / variant_id '{variant_id}' sudah terdaftar.")

    synonyms = data.get("category_synonyms")
    if isinstance(synonyms, str):
        synonyms = [s.strip() for s in synonyms.split(",") if s.strip()]
    elif not isinstance(synonyms, list):
        synonyms = SERAGAM_SYNONYMS.get(category, []) if dataset_type == "SERAGAM" else []

    client = database.get_supabase_client()
    if client is None:
        new_item = normalize_product(
            {
                "variant_id": variant_id,
                "product_id": product_id,
                "dataset_type": dataset_type,
                "category": category,
                "base_name": base_name,
                "brand_or_name": brand_or_name,
                "variant_value": variant_value,
                "variant_type": variant_type,
                "price": price,
                "stock_store": stock_store,
                "stock_inv": stock_inv,
                "stock_home": stock_home,
                "min_stock": min_stock,
            }
        )
        with database.get_mock_lock():
            database.get_mock_store().append(new_item)
        return {"item": new_item, "embedding_synced": True, "warning": None}

    search_doc = build_search_document(
        dataset_type=dataset_type,
        category=category,
        brand_or_name=brand_or_name,
        variant_value=variant_value,
        synonyms=synonyms,
    )
    embedding_vec, warning = _try_embed_single(search_doc)

    # 1. Upsert products (pertahankan jika product_id sudah ada)
    client.table("products").upsert(
        {
            "product_id": product_id,
            "dataset_type": dataset_type,
            "category": category,
            "base_name": base_name,
            "category_synonyms": synonyms,
        },
        on_conflict="product_id",
    ).execute()

    # 2. Insert product_variants
    variant_row: dict[str, Any] = {
        "variant_id": variant_id,
        "product_id": product_id,
        "brand_or_name": brand_or_name,
        "variant_value": variant_value,
        "variant_type": variant_type,
        "price": price,
        "search_document": search_doc,
        "min_stock": min_stock,
    }
    if embedding_vec is not None:
        variant_row["embedding"] = embedding_vec
    client.table("product_variants").insert(variant_row).execute()

    # 3. Upsert 3 lokasi stok
    _upsert_stocks_supabase(client, variant_id, stock_store, stock_inv, stock_home)

    saved = normalize_product(
        {
            "variant_id": variant_id,
            "product_id": product_id,
            "dataset_type": dataset_type,
            "category": category,
            "base_name": base_name,
            "brand_or_name": brand_or_name,
            "variant_value": variant_value,
            "variant_type": variant_type,
            "price": price,
            "stock_store": stock_store,
            "stock_inv": stock_inv,
            "stock_home": stock_home,
            "min_stock": min_stock,
        }
    )
    return {
        "item": saved,
        "embedding_synced": embedding_vec is not None,
        "warning": warning,
    }


def update_inventory_item(variant_id: str, data: dict[str, Any]) -> dict[str, Any]:
    """Perbarui detail varian, harga, stok, atau metadata produk berdasarkan `variant_id`."""
    current = database.fetch_product_by_variant_id(variant_id)
    if current is None:
        raise InventoryNotFoundError(f"Varian '{variant_id}' tidak ditemukan.")

    actual_vid = current["variant_id"]
    actual_pid = current["product_id"]

    dataset_type = (
        normalize_dataset_type(data["dataset_type"])
        if data.get("dataset_type") is not None
        else current["dataset_type"]
    )
    category = (
        str(data["category"]).strip()
        if data.get("category") is not None
        else current["category"]
    )
    brand_or_name = (
        str(data["brand_or_name"]).strip()
        if data.get("brand_or_name") is not None
        else current["brand_or_name"]
    )
    variant_value = (
        str(data["variant_value"]).strip()
        if data.get("variant_value") is not None
        else current["variant_value"]
    )
    base_name = (
        str(data["base_name"]).strip()
        if data.get("base_name") is not None
        else current["base_name"]
    )
    variant_type = (
        default_variant_type(dataset_type, data["variant_type"])
        if data.get("variant_type") is not None
        else current["variant_type"]
    )

    if not category:
        raise InventoryValidationError("Kategori barang tidak boleh kosong.")
    if not brand_or_name:
        raise InventoryValidationError("Nama / merk barang tidak boleh kosong.")

    price = round(float(data["price"]), 2) if data.get("price") is not None else float(current["price"])
    stock_store = (
        int(data["stock_store"])
        if data.get("stock_store") is not None
        else int(current["stock_store"])
    )
    stock_inv = (
        int(data["stock_inv"])
        if data.get("stock_inv") is not None
        else int(current["stock_inv"])
    )
    stock_home = (
        int(data["stock_home"])
        if data.get("stock_home") is not None
        else int(current["stock_home"])
    )
    min_stock = (
        int(data["min_stock"])
        if data.get("min_stock") is not None
        else int(current["min_stock"])
    )
    _validate_numeric_fields(
        price=price,
        stock_store=stock_store,
        stock_inv=stock_inv,
        stock_home=stock_home,
        min_stock=min_stock,
    )

    client = database.get_supabase_client()
    if client is None:
        updated = normalize_product(
            {
                "variant_id": actual_vid,
                "product_id": actual_pid,
                "dataset_type": dataset_type,
                "category": category,
                "base_name": base_name,
                "brand_or_name": brand_or_name,
                "variant_value": variant_value,
                "variant_type": variant_type,
                "price": price,
                "stock_store": stock_store,
                "stock_inv": stock_inv,
                "stock_home": stock_home,
                "min_stock": min_stock,
            }
        )
        with database.get_mock_lock():
            store = database.get_mock_store()
            for idx, row in enumerate(store):
                if str(row.get("variant_id") or "").lower() == actual_vid.lower():
                    store[idx] = updated
                    break
        return {"item": updated, "embedding_synced": True, "warning": None}

    # Cek apakah field teks berubah (hanya re-embed bila teks pencarian berubah!)
    text_changed = (
        dataset_type != current["dataset_type"]
        or category != current["category"]
        or brand_or_name != current["brand_or_name"]
        or variant_value != current["variant_value"]
        or base_name != current["base_name"]
    )

    product_changed = (
        dataset_type != current["dataset_type"]
        or category != current["category"]
        or base_name != current["base_name"]
    )
    if product_changed and actual_pid:
        client.table("products").update(
            {
                "dataset_type": dataset_type,
                "category": category,
                "base_name": base_name,
            }
        ).eq("product_id", actual_pid).execute()

    variant_update: dict[str, Any] = {
        "brand_or_name": brand_or_name,
        "variant_value": variant_value,
        "variant_type": variant_type,
        "price": price,
        "min_stock": min_stock,
    }
    embedding_synced = True
    warning: str | None = None

    if text_changed:
        search_doc = build_search_document(
            dataset_type=dataset_type,
            category=category,
            brand_or_name=brand_or_name,
            variant_value=variant_value,
        )
        variant_update["search_document"] = search_doc
        embedding_vec, warning = _try_embed_single(search_doc)
        if embedding_vec is not None:
            variant_update["embedding"] = embedding_vec
        else:
            variant_update["embedding"] = None
            embedding_synced = False

    variant_changed = (
        text_changed
        or variant_type != current["variant_type"]
        or price != float(current["price"])
        or min_stock != int(current["min_stock"])
    )
    if variant_changed:
        client.table("product_variants").update(variant_update).eq("variant_id", actual_vid).execute()

    stocks_changed = (
        stock_store != current["stock_store"]
        or stock_inv != current["stock_inv"]
        or stock_home != current["stock_home"]
    )
    if stocks_changed:
        _upsert_stocks_supabase(client, actual_vid, stock_store, stock_inv, stock_home)

    saved = normalize_product(
        {
            "variant_id": actual_vid,
            "product_id": actual_pid,
            "dataset_type": dataset_type,
            "category": category,
            "base_name": base_name,
            "brand_or_name": brand_or_name,
            "variant_value": variant_value,
            "variant_type": variant_type,
            "price": price,
            "stock_store": stock_store,
            "stock_inv": stock_inv,
            "stock_home": stock_home,
            "min_stock": min_stock,
        }
    )
    return {"item": saved, "embedding_synced": embedding_synced, "warning": warning}


def adjust_inventory_stock(
    variant_id: str,
    *,
    mode: Literal["set", "delta"] = "delta",
    stock_store: int | None = None,
    stock_inv: int | None = None,
    stock_home: int | None = None,
) -> dict[str, Any]:
    """Sesuaikan stok per lokasi secara ultra-cepat (1 read indexed + 1 upsert stok saja)."""
    current = database.fetch_product_by_variant_id(variant_id)
    if current is None:
        raise InventoryNotFoundError(f"Varian '{variant_id}' tidak ditemukan.")

    actual_vid = current["variant_id"]
    cur_store = int(current["stock_store"])
    cur_inv = int(current["stock_inv"])
    cur_home = int(current["stock_home"])

    if mode == "delta":
        new_store = cur_store + int(stock_store or 0)
        new_inv = cur_inv + int(stock_inv or 0)
        new_home = cur_home + int(stock_home or 0)
    else:
        new_store = cur_store if stock_store is None else int(stock_store)
        new_inv = cur_inv if stock_inv is None else int(stock_inv)
        new_home = cur_home if stock_home is None else int(stock_home)

    if new_store < 0 or new_inv < 0 or new_home < 0:
        raise InventoryValidationError(
            f"Penyesuaian ditolak: hasil stok tidak boleh negatif "
            f"(Toko={new_store}, Gudang={new_inv}, Rumah={new_home})."
        )

    updated = normalize_product(
        {
            **current,
            "stock_store": new_store,
            "stock_inv": new_inv,
            "stock_home": new_home,
            "total_stock": None,
            "stock_status": None,
        }
    )

    client = database.get_supabase_client()
    if client is None:
        with database.get_mock_lock():
            store = database.get_mock_store()
            for idx, row in enumerate(store):
                if str(row.get("variant_id") or "").lower() == actual_vid.lower():
                    store[idx] = updated
                    break
        return {"item": updated, "embedding_synced": True, "warning": None}

    changed_rows: list[dict[str, Any]] = []
    if new_store != cur_store:
        changed_rows.append(
            {"variant_id": actual_vid, "stock_source": "stock_store", "quantity": new_store}
        )
    if new_inv != cur_inv:
        changed_rows.append(
            {"variant_id": actual_vid, "stock_source": "stock_inv", "quantity": new_inv}
        )
    if new_home != cur_home:
        changed_rows.append(
            {"variant_id": actual_vid, "stock_source": "stock_home", "quantity": new_home}
        )
    if changed_rows:
        client.table("inventory_stocks").upsert(
            changed_rows, on_conflict="variant_id,stock_source"
        ).execute()

    return {"item": updated, "embedding_synced": True, "warning": None}


def delete_inventory_item(variant_id: str) -> dict[str, Any]:
    """Hapus satu varian barang beserta baris stoknya (dan master product jika tidak ada varian lain)."""
    current = database.fetch_product_by_variant_id(variant_id)
    if current is None:
        raise InventoryNotFoundError(f"Varian '{variant_id}' tidak ditemukan.")

    actual_vid = current["variant_id"]
    actual_pid = current["product_id"]

    client = database.get_supabase_client()
    if client is None:
        with database.get_mock_lock():
            store = database.get_mock_store()
            store[:] = [
                row for row in store if str(row.get("variant_id") or "").lower() != actual_vid.lower()
            ]
        return {"deleted": current}

    # 1. Hapus stok terkait
    client.table("inventory_stocks").delete().eq("variant_id", actual_vid).execute()
    # 2. Hapus varian
    client.table("product_variants").delete().eq("variant_id", actual_vid).execute()
    # 3. Bersihkan product master jika tidak ada lagi varian yang mengacu ke product_id ini
    if actual_pid:
        rem = (
            client.table("product_variants")
            .select("variant_id")
            .eq("product_id", actual_pid)
            .limit(1)
            .execute()
        )
        if not (rem.data or []):
            client.table("products").delete().eq("product_id", actual_pid).execute()

    return {"deleted": current}


def sync_missing_embeddings(limit: int = 100) -> dict[str, Any]:
    """Sinkronkan embedding yang masih NULL pada tabel `product_variants`."""
    client = database.get_supabase_client()
    if client is None:
        return {"synced_count": 0, "remaining_count": 0}

    capped = max(1, min(int(limit), 500))
    res = (
        client.table("product_variants")
        .select("variant_id,product_id,brand_or_name,variant_value,search_document")
        .is_("embedding", "null")
        .limit(capped)
        .execute()
    )
    rows = res.data or []
    if not rows:
        return {"synced_count": 0, "remaining_count": 0}

    docs = [
        str(r.get("search_document") or f"{r.get('brand_or_name', '')} {r.get('variant_value', '')}").strip()
        for r in rows
    ]
    vectors: list[list[float]] = []
    batch_size = 32
    for start in range(0, len(docs), batch_size):
        vectors.extend(embed_texts(docs[start : start + batch_size]))

    for row, vec in zip(rows, vectors):
        client.table("product_variants").update(
            {"embedding": [round(float(x), 6) for x in vec]}
        ).eq("variant_id", row["variant_id"]).execute()

    remaining = database.count_missing_embeddings()
    return {"synced_count": len(rows), "remaining_count": remaining}


# =============================================================================
# 3. Ekspor CSV / Excel & Download Template
# =============================================================================


def filter_inventory_rows(
    rows: list[dict[str, Any]],
    *,
    category: str | None = None,
    dataset_type: str | None = None,
    stock_status: str | None = None,
) -> list[dict[str, Any]]:
    filtered = rows
    if category and category.strip():
        cat_lower = category.strip().lower()
        filtered = [r for r in filtered if str(r.get("category") or "").strip().lower() == cat_lower]
    if dataset_type and dataset_type.strip():
        ds_upper = dataset_type.strip().upper()
        filtered = [
            r for r in filtered if str(r.get("dataset_type") or "").strip().upper() == ds_upper
        ]
    if stock_status and stock_status.strip():
        st_upper = stock_status.strip().upper()
        filtered = [
            r for r in filtered if str(r.get("stock_status") or "").strip().upper() == st_upper
        ]
    return filtered


def export_inventory_bytes(
    *,
    fmt: Literal["csv", "xlsx"] = "xlsx",
    q: str | None = None,
    category: str | None = None,
    dataset_type: str | None = None,
    stock_status: str | None = None,
) -> tuple[bytes, str, str]:
    """Ekspor data inventory (keseluruhan atau terfilter) ke CSV atau Laporan Excel (.xlsx) analitik."""
    rows = database.fetch_products(q)
    rows = filter_inventory_rows(
        rows,
        category=category,
        dataset_type=dataset_type,
        stock_status=stock_status,
    )
    stamp = time.strftime("%Y%m%d-%H%M")

    if fmt == "csv":
        safe_rows = [
            {col: _sanitize_spreadsheet_cell(r.get(col)) for col in EXPORT_COLUMNS}
            for r in rows
        ]
        df = (
            pd.DataFrame(safe_rows, columns=EXPORT_COLUMNS)
            if safe_rows
            else pd.DataFrame(columns=EXPORT_COLUMNS)
        )
        content = df.to_csv(index=False).encode("utf-8-sig")
        return content, "text/csv; charset=utf-8", f"inventory-stationeryiq-{stamp}.csv"

    xlsx_bytes = build_inventory_excel_bytes(
        rows,
        q=q,
        category=category,
        dataset_type=dataset_type,
        stock_status=stock_status,
    )
    return (
        xlsx_bytes,
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        f"laporan-inventory-stationeryiq-{stamp}.xlsx",
    )


def build_template_bytes(fmt: Literal["csv", "xlsx"] = "xlsx") -> tuple[bytes, str, str]:
    """Hasilkan file template impor siap isi (2 baris contoh ATK & SERAGAM)."""
    sample_rows = [
        {
            "variant_id": "ATK901-01",
            "product_id": "ATK901",
            "dataset_type": "ATK",
            "category": "Pulpen",
            "base_name": "Pulpen (Joyko)",
            "brand_or_name": "Joyko",
            "variant_value": "GP-265 Hitam 0.5mm",
            "variant_type": "variant_name",
            "price": 3500,
            "stock_store": 20,
            "stock_inv": 40,
            "stock_home": 0,
            "min_stock": 10,
        },
        {
            "variant_id": "SER901-01",
            "product_id": "SER901",
            "dataset_type": "SERAGAM",
            "category": "Baju",
            "base_name": "Baju Putih SD Pendek",
            "brand_or_name": "Baju Putih SD Pendek",
            "variant_value": "M",
            "variant_type": "size",
            "price": 45000,
            "stock_store": 8,
            "stock_inv": 0,
            "stock_home": 12,
            "min_stock": 5,
        },
    ]
    df = pd.DataFrame(sample_rows, columns=TEMPLATE_COLUMNS)
    if fmt == "csv":
        return (
            df.to_csv(index=False).encode("utf-8-sig"),
            "text/csv; charset=utf-8",
            "template-import-stationeryiq.csv",
        )
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Template_Inventory")
    return (
        buf.getvalue(),
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "template-import-stationeryiq.xlsx",
    )


# =============================================================================
# 4. Impor CSV / Excel 2-Tahap (Preview + Validasi -> Konfirmasi Upsert)
# =============================================================================


def _purge_expired_imports() -> None:
    now = time.time()
    expired = [k for k, v in _PENDING_IMPORTS.items() if v.get("expires_at", 0) < now]
    for k in expired:
        _PENDING_IMPORTS.pop(k, None)


def _clean_cell_str(val: Any) -> str:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return ""
    text = str(val).strip()
    return "" if text.lower() == "nan" else text


def _parse_non_negative_int(val: Any, field_name: str) -> int:
    if val is None or (isinstance(val, float) and pd.isna(val)) or str(val).strip() == "":
        return 0
    try:
        parsed = round(float(str(val).replace(",", "").strip()))
    except ValueError as exc:
        raise InventoryValidationError(f"Kolom '{field_name}' bukan angka valid ({val}).") from exc
    if parsed < 0:
        raise InventoryValidationError(f"Kolom '{field_name}' tidak boleh negatif ({parsed}).")
    return int(parsed)


def _parse_non_negative_float(val: Any, field_name: str) -> float:
    if val is None or (isinstance(val, float) and pd.isna(val)) or str(val).strip() == "":
        raise InventoryValidationError(f"Kolom '{field_name}' wajib diisi.")
    cleaned = str(val).replace("Rp", "").replace("rp", "").replace(".", "").replace(",", ".").strip()
    # Jika string asli adalah angka desimal standar (mis. "45000.0"), pakai float langsung dulu
    try:
        num = float(val)
    except (ValueError, TypeError):
        try:
            num = float(cleaned)
        except ValueError as exc:
            raise InventoryValidationError(f"Kolom '{field_name}' bukan angka valid ({val}).") from exc
    if pd.isna(num) or num < 0:
        raise InventoryValidationError(f"Kolom '{field_name}' tidak boleh negatif ({val}).")
    return round(num, 2)


def preview_import_file(
    filename: str,
    raw_bytes: bytes,
    *,
    client_id: str | None = None,
) -> dict[str, Any]:
    """Tahap 1 Impor: baca CSV/XLSX, validasi baris, deteksi create/update, & simpan batch sementara."""
    if not raw_bytes:
        raise InventoryValidationError("File impor kosong.")
    if len(raw_bytes) > MAX_IMPORT_FILE_BYTES:
        raise InventoryValidationError("Ukuran file impor melebihi batas maksimal 5 MB.")

    lower_name = (filename or "").lower()
    try:
        if lower_name.endswith((".xlsx", ".xls")):
            with pd.ExcelFile(io.BytesIO(raw_bytes), engine="openpyxl") as xls:
                if DATA_SHEET in xls.sheet_names:
                    df = pd.read_excel(xls, sheet_name=DATA_SHEET, header=DATA_HEADER_ROW - 1)
                    df.columns = [
                        DATA_IMPORT_HEADER_MAP.get(str(c).strip().lower(), str(c).strip().lower())
                        for c in df.columns
                    ]
                    if "variant_id" in df.columns and "brand_or_name" in df.columns:
                        # Abaikan baris empty-state dari ekspor laporan 0 baris
                        df = df.dropna(subset=["variant_id", "brand_or_name"], how="all")
                        df = df[
                            ~df["variant_id"]
                            .astype(str)
                            .str.strip()
                            .str.lower()
                            .str.startswith("tidak ada data inventaris")
                        ]
                else:
                    df = pd.read_excel(xls, sheet_name=0)
        elif lower_name.endswith(".csv"):
            try:
                df = pd.read_csv(io.BytesIO(raw_bytes), encoding="utf-8-sig")
            except UnicodeDecodeError:
                df = pd.read_csv(io.BytesIO(raw_bytes), encoding="latin-1")
        else:
            raise InventoryValidationError("Format file tidak didukung. Unggah file .csv atau .xlsx.")
    except InventoryValidationError:
        raise
    except Exception as exc:
        raise InventoryValidationError(f"Gagal membaca file impor: {exc}") from exc

    if df.empty:
        raise InventoryValidationError("File tidak memiliki baris data untuk diimpor.")

    # Normalisasi nama kolom (lowercase + strip)
    df.columns = [str(c).strip().lower() for c in df.columns]

    existing_items = database.fetch_products()
    existing_by_vid = {
        str(item["variant_id"]).strip().lower(): item for item in existing_items if item.get("variant_id")
    }
    sim_existing = list(existing_items)

    valid_rows: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    new_count = 0
    update_count = 0
    seen_vids_in_file: set[str] = set()

    for idx, row in df.iterrows():
        row_num = int(idx) + 2  # baris 1 adalah header
        row_dict = row.to_dict()

        try:
            # Support alias kolom dari atk_cleaned.csv & seragam_cleaned.csv juga!
            raw_vid = _clean_cell_str(row_dict.get("variant_id"))
            raw_pid = _clean_cell_str(row_dict.get("product_id"))
            raw_brand = _clean_cell_str(
                row_dict.get("brand_or_name") or row_dict.get("product_name") or row_dict.get("nama")
            )
            raw_cat = _clean_cell_str(row_dict.get("category") or row_dict.get("kategori"))
            raw_val = _clean_cell_str(
                row_dict.get("variant_value")
                or row_dict.get("variant_name")
                or row_dict.get("size")
                or row_dict.get("varian")
            ) or "Standar"
            raw_ds = _clean_cell_str(row_dict.get("dataset_type") or row_dict.get("tipe"))
            if not raw_ds:
                # Infer dari kolom size atau prefix ID bila kosong
                if _clean_cell_str(row_dict.get("size")) or raw_vid.upper().startswith("SER"):
                    raw_ds = "SERAGAM"
                else:
                    raw_ds = "ATK"

            dataset_type = normalize_dataset_type(raw_ds)
            if not raw_cat:
                raise InventoryValidationError("Kolom 'category' wajib diisi.")
            if not raw_brand:
                raise InventoryValidationError("Kolom 'brand_or_name' (atau 'product_name') wajib diisi.")

            raw_price = row_dict.get("price")
            if (
                raw_price is None
                or (isinstance(raw_price, float) and pd.isna(raw_price))
                or str(raw_price).strip() == ""
            ):
                raw_price = row_dict.get("harga")
            price = _parse_non_negative_float(raw_price, "price")
            stock_store = _parse_non_negative_int(row_dict.get("stock_store"), "stock_store")
            stock_inv = _parse_non_negative_int(row_dict.get("stock_inv"), "stock_inv")
            stock_home = _parse_non_negative_int(row_dict.get("stock_home"), "stock_home")
            min_stock = _parse_non_negative_int(row_dict.get("min_stock"), "min_stock")

            existing_match = existing_by_vid.get(raw_vid.lower()) if raw_vid else None
            if existing_match:
                action = "update"
                pid = raw_pid or existing_match["product_id"]
                vid = existing_match["variant_id"]
            else:
                action = "create"
                pid, vid = _generate_next_ids(
                    sim_existing,
                    dataset_type=dataset_type,
                    requested_product_id=raw_pid,
                    requested_variant_id=raw_vid,
                )
                sim_existing.append({"product_id": pid, "variant_id": vid})

            if vid.lower() in seen_vids_in_file:
                raise InventoryValidationError(f"Duplikat variant_id '{vid}' di dalam file impor.")
            seen_vids_in_file.add(vid.lower())

            base_name = _clean_cell_str(row_dict.get("base_name")) or (
                raw_brand if dataset_type == "SERAGAM" else f"{raw_cat} ({raw_brand})"
            )
            variant_type = default_variant_type(dataset_type, row_dict.get("variant_type"))

            normalized = normalize_product(
                {
                    "variant_id": vid,
                    "product_id": pid,
                    "dataset_type": dataset_type,
                    "category": raw_cat,
                    "base_name": base_name,
                    "brand_or_name": raw_brand,
                    "variant_value": raw_val,
                    "variant_type": variant_type,
                    "price": price,
                    "stock_store": stock_store,
                    "stock_inv": stock_inv,
                    "stock_home": stock_home,
                    "min_stock": min_stock,
                }
            )
            if action == "create":
                new_count += 1
            else:
                update_count += 1
            valid_rows.append({"action": action, **normalized})
        except InventoryValidationError as exc:
            errors.append({"row": row_num, "message": str(exc)})

    import_id = uuid.uuid4().hex
    with _IMPORT_LOCK:
        _purge_expired_imports()
        _PENDING_IMPORTS[import_id] = {
            "rows": valid_rows,
            "new_count": new_count,
            "update_count": update_count,
            "client_id": (client_id or "").strip() or None,
            "expires_at": time.time() + _IMPORT_TTL_SECONDS,
        }

    return {
        "import_id": import_id,
        "filename": filename,
        "total_rows": len(df),
        "valid_count": len(valid_rows),
        "new_count": new_count,
        "update_count": update_count,
        "error_count": len(errors),
        "errors": errors[:50],
        "preview_rows": valid_rows[:50],
    }


def commit_import_batch(
    import_id: str,
    *,
    client_id: str | None = None,
) -> dict[str, Any]:
    """Tahap 2 Impor: eksekusi upsert massal dari batch preview yang telah divalidasi."""
    clean_cid = (client_id or "").strip() or None
    with _IMPORT_LOCK:
        _purge_expired_imports()
        batch = _PENDING_IMPORTS.get(import_id)
        if batch is None:
            raise InventoryNotFoundError(
                "Sesi pratinjau impor tidak ditemukan atau sudah kedaluwarsa. Unggah ulang file."
            )
        if batch.get("client_id") and batch["client_id"] != clean_cid:
            raise PermissionError(
                "Batch impor ini milik sesi browser lain dan tidak dapat dieksekusi dari sesi Anda."
            )
        _PENDING_IMPORTS.pop(import_id, None)

    rows: list[dict[str, Any]] = batch["rows"]
    if not rows:
        raise InventoryValidationError("Tidak ada baris valid untuk diimpor.")

    client = database.get_supabase_client()
    if client is None:
        with database.get_mock_lock():
            store = database.get_mock_store()
            by_vid = {str(r.get("variant_id") or "").lower(): idx for idx, r in enumerate(store)}
            created = 0
            updated = 0
            for r in rows:
                item = normalize_product(r)
                key = item["variant_id"].lower()
                if key in by_vid:
                    store[by_vid[key]] = item
                    updated += 1
                else:
                    store.append(item)
                    by_vid[key] = len(store) - 1
                    created += 1
        return {
            "created": created,
            "updated": updated,
            "total": created + updated,
            "embedding_synced": True,
            "warning": None,
        }

    # Bangun batch records untuk 3 tabel Supabase
    products_map: dict[str, dict[str, Any]] = {}
    variant_rows: list[dict[str, Any]] = []
    stock_rows: list[dict[str, Any]] = []
    docs: list[str] = []

    for r in rows:
        pid = r["product_id"]
        vid = r["variant_id"]
        ds = r["dataset_type"]
        cat = r["category"]
        syns = SERAGAM_SYNONYMS.get(cat, []) if ds == "SERAGAM" else []

        products_map[pid] = {
            "product_id": pid,
            "dataset_type": ds,
            "category": cat,
            "base_name": r["base_name"],
            "category_synonyms": syns,
        }
        doc = build_search_document(
            dataset_type=ds,
            category=cat,
            brand_or_name=r["brand_or_name"],
            variant_value=r["variant_value"],
            synonyms=syns,
        )
        docs.append(doc)
        variant_rows.append(
            {
                "variant_id": vid,
                "product_id": pid,
                "brand_or_name": r["brand_or_name"],
                "variant_value": r["variant_value"],
                "variant_type": r["variant_type"],
                "price": r["price"],
                "search_document": doc,
                "min_stock": r["min_stock"],
            }
        )
        stock_rows.extend(
            [
                {"variant_id": vid, "stock_source": "stock_store", "quantity": r["stock_store"]},
                {"variant_id": vid, "stock_source": "stock_inv", "quantity": r["stock_inv"]},
                {"variant_id": vid, "stock_source": "stock_home", "quantity": r["stock_home"]},
            ]
        )

    vectors, embedding_synced, warning = _try_embed_batch(docs)
    for vrow, vec in zip(variant_rows, vectors):
        if vec is not None:
            vrow["embedding"] = vec

    def _upsert_chunks(table: str, items: list[dict[str, Any]], on_conflict: str) -> None:
        for start in range(0, len(items), 100):
            client.table(table).upsert(items[start : start + 100], on_conflict=on_conflict).execute()

    _upsert_chunks("products", list(products_map.values()), "product_id")
    _upsert_chunks("product_variants", variant_rows, "variant_id")
    _upsert_chunks("inventory_stocks", stock_rows, "variant_id,stock_source")

    return {
        "created": int(batch["new_count"]),
        "updated": int(batch["update_count"]),
        "total": len(rows),
        "embedding_synced": embedding_synced,
        "warning": warning,
    }
