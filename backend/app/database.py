"""Layer akses database Supabase: client singleton, inventaris, chat log, & fallback mock."""

from __future__ import annotations

import copy
import logging
import threading
from datetime import UTC, datetime
from functools import lru_cache
from typing import Any, Literal

from supabase import Client, create_client

from app.config import get_settings
from app.domain import normalize_product

logger = logging.getLogger("stationeryiq.database")

# =============================================================================
# 1. Data Mock Fallback (untuk dev lokal tanpa kredensial Supabase & CI)
# =============================================================================

MOCK_PRODUCTS: list[dict[str, Any]] = [
    {
        "variant_id": "MOCK-ATK-001",
        "product_id": "PROD-ATK-001",
        "dataset_type": "ATK",
        "category": "Alat Tulis",
        "base_name": "Pulpen Gel (Standard)",
        "brand_or_name": "Standard AE7",
        "variant_value": "Hitam 0.5mm",
        "variant_type": "variant_name",
        "price": 3500.0,
        "stock_store": 14,
        "stock_inv": 10,
        "stock_home": 0,
        "total_stock": 24,
        "min_stock": 5,
        "stock_status": "TERSEDIA",
    },
    {
        "variant_id": "MOCK-ATK-002",
        "product_id": "PROD-ATK-002",
        "dataset_type": "ATK",
        "category": "Buku & Kertas",
        "base_name": "Buku Tulis (Sinar Dunia)",
        "brand_or_name": "Sinar Dunia",
        "variant_value": "38 Lembar",
        "variant_type": "variant_name",
        "price": 4000.0,
        "stock_store": 2,
        "stock_inv": 1,
        "stock_home": 0,
        "total_stock": 3,
        "min_stock": 10,
        "stock_status": "MENIPIS",
    },
    {
        "variant_id": "MOCK-SER-001",
        "product_id": "PROD-SER-001",
        "dataset_type": "SERAGAM",
        "category": "Baju",
        "base_name": "Seragam Putih SD Pendek",
        "brand_or_name": "Seragam Putih SD Pendek",
        "variant_value": "M",
        "variant_type": "size",
        "price": 45000.0,
        "stock_store": 0,
        "stock_inv": 0,
        "stock_home": 0,
        "total_stock": 0,
        "min_stock": 5,
        "stock_status": "HABIS",
    },
]

MOCK_CATEGORIES: list[str] = ["Alat Tulis", "Baju", "Buku & Kertas"]

# Store mock mutable di memori agar CRUD/Import & riwayat chat berfungsi saat dev/test tanpa Supabase
_MOCK_LOCK = threading.RLock()
_MOCK_STORE: list[dict[str, Any]] = copy.deepcopy(MOCK_PRODUCTS)
_MOCK_CHAT_LOGS: list[dict[str, Any]] = []


def get_mock_lock() -> threading.RLock:
    """Kembalikan lock re-entrant untuk operasi baca/tulis store mock secara thread-safe."""
    return _MOCK_LOCK


def get_mock_store() -> list[dict[str, Any]]:
    """Kembalikan list mutable data mock aktif."""
    return _MOCK_STORE


def reset_mock_store() -> None:
    """Kembalikan store mock ke kondisi awal MOCK_PRODUCTS."""
    with _MOCK_LOCK:
        _MOCK_STORE.clear()
        _MOCK_STORE.extend(copy.deepcopy(MOCK_PRODUCTS))
        _MOCK_CHAT_LOGS.clear()


# =============================================================================
# 2. Supabase Client Singleton & Pagination Helper
# =============================================================================


@lru_cache(maxsize=1)
def get_supabase_client() -> Client | None:
    """Kembalikan singleton Supabase Client, atau None jika kredensial .env belum diisi."""
    sb_cfg = get_settings().supabase
    if not sb_cfg.is_configured:
        return None
    return create_client(sb_cfg.url, sb_cfg.key)


def require_supabase_client() -> Client:
    """Kembalikan Supabase Client atau raise RuntimeError jika kredensial kosong."""
    client = get_supabase_client()
    if client is None:
        raise RuntimeError(
            "Kredensial Supabase belum dikonfigurasi. "
            "Set SUPABASE_URL dan SUPABASE_SERVICE_ROLE_KEY / SUPABASE_SECRET_KEY / SUPABASE_KEY di .env."
        )
    return client


def clear_db_cache() -> None:
    """Bersihkan cache Supabase client dan reset store mock (untuk unit test)."""
    cache_clear = getattr(get_supabase_client, "cache_clear", None)
    if callable(cache_clear):
        cache_clear()
    reset_mock_store()


def get_db_mode() -> Literal["supabase", "mock"]:
    """Kembalikan 'supabase' bila kredensial terpasang, selain itu 'mock'."""
    return "supabase" if get_supabase_client() is not None else "mock"


def fetch_all_rows(
    client: Client,
    table: str,
    columns: str,
    page_size: int = 1000,
) -> list[dict[str, Any]]:
    """Ambil seluruh baris tabel dengan pagination range agar tidak terpotong limit 1000 PostgREST."""
    rows: list[dict[str, Any]] = []
    start = 0
    while True:
        res = client.table(table).select(columns).range(start, start + page_size - 1).execute()
        batch = res.data or []
        rows.extend(batch)
        if len(batch) < page_size:
            break
        start += page_size
    return rows


# =============================================================================
# 3. Repository Inventaris (products, product_variants, inventory_stocks, RPC)
# =============================================================================


def _load_live_inventory(client: Client) -> list[dict[str, Any]]:
    """Gabungkan products + product_variants + agregasi live inventory_stocks di Python."""
    products = fetch_all_rows(client, "products", "product_id,dataset_type,category,base_name")
    variants = fetch_all_rows(
        client,
        "product_variants",
        "variant_id,product_id,brand_or_name,variant_value,variant_type,price,min_stock",
    )
    stocks = fetch_all_rows(client, "inventory_stocks", "variant_id,stock_source,quantity")

    products_by_id = {str(p["product_id"]): p for p in products}
    stock_map: dict[str, dict[str, int]] = {}
    for row in stocks:
        vid = str(row["variant_id"])
        source = str(row.get("stock_source") or "")
        qty = int(row.get("quantity") or 0)
        bucket = stock_map.setdefault(
            vid,
            {"stock_store": 0, "stock_inv": 0, "stock_home": 0, "total_stock": 0},
        )
        if source in {"stock_store", "stock_inv", "stock_home"}:
            bucket[source] += qty
        bucket["total_stock"] += qty

    items: list[dict[str, Any]] = []
    for var in variants:
        vid = str(var["variant_id"])
        pid = str(var["product_id"])
        prod = products_by_id.get(pid, {})
        st = stock_map.get(
            vid,
            {"stock_store": 0, "stock_inv": 0, "stock_home": 0, "total_stock": 0},
        )
        brand_or_name = str(var.get("brand_or_name") or "")
        items.append(
            normalize_product(
                {
                    "variant_id": vid,
                    "product_id": pid,
                    "dataset_type": prod.get("dataset_type") or "",
                    "category": prod.get("category") or "",
                    "base_name": prod.get("base_name") or brand_or_name,
                    "brand_or_name": brand_or_name,
                    "variant_value": var.get("variant_value") or "",
                    "variant_type": var.get("variant_type") or "",
                    "price": var.get("price") or 0.0,
                    "min_stock": var.get("min_stock") or 0,
                    **st,
                }
            )
        )
    return items


def _match_query(rows: list[dict[str, Any]], q: str | None) -> list[dict[str, Any]]:
    if not q or not q.strip():
        return rows
    ql = q.strip().lower()
    return [
        row
        for row in rows
        if ql
        in " ".join(
            str(row.get(k) or "")
            for k in ("base_name", "brand_or_name", "variant_value", "category")
        ).lower()
    ]


def fetch_products(q: str | None = None) -> list[dict[str, Any]]:
    """Ambil daftar stok varian produk (dengan filter substring opsional q)."""
    client = get_supabase_client()
    if client is None:
        with _MOCK_LOCK:
            items = [normalize_product(dict(row)) for row in _MOCK_STORE]
    else:
        items = _load_live_inventory(client)
    return _match_query(items, q)


def _row_from_embedded_variant(row: dict[str, Any]) -> dict[str, Any]:
    """Konversi 1 baris hasil embedded join `product_variants` + `products` + `inventory_stocks`."""
    prod_raw = row.get("products")
    prod = prod_raw[0] if isinstance(prod_raw, list) and prod_raw else (prod_raw or {})
    stocks_raw = row.get("inventory_stocks") or []

    bucket = {"stock_store": 0, "stock_inv": 0, "stock_home": 0, "total_stock": 0}
    for st in stocks_raw:
        source = str(st.get("stock_source") or "")
        qty = int(st.get("quantity") or 0)
        if source in {"stock_store", "stock_inv", "stock_home"}:
            bucket[source] += qty
        bucket["total_stock"] += qty

    brand_or_name = str(row.get("brand_or_name") or "")
    return normalize_product(
        {
            "variant_id": str(row.get("variant_id") or ""),
            "product_id": str(row.get("product_id") or ""),
            "dataset_type": prod.get("dataset_type") or "",
            "category": prod.get("category") or "",
            "base_name": prod.get("base_name") or brand_or_name,
            "brand_or_name": brand_or_name,
            "variant_value": row.get("variant_value") or "",
            "variant_type": row.get("variant_type") or "",
            "price": row.get("price") or 0.0,
            "min_stock": row.get("min_stock") or 0,
            **bucket,
        }
    )


def fetch_product_by_variant_id(variant_id: str) -> dict[str, Any] | None:
    """Ambil 1 varian produk secara cepat via single indexed query (bukan full-table scan)."""
    target = (variant_id or "").strip()
    if not target:
        return None

    client = get_supabase_client()
    if client is None:
        with _MOCK_LOCK:
            for row in _MOCK_STORE:
                if str(row.get("variant_id") or "").strip().lower() == target.lower():
                    return normalize_product(dict(row))
        return None

    select_cols = (
        "variant_id,product_id,brand_or_name,variant_value,variant_type,price,min_stock,"
        "products(product_id,dataset_type,category,base_name),"
        "inventory_stocks(stock_source,quantity)"
    )
    try:
        res = (
            client.table("product_variants")
            .select(select_cols)
            .eq("variant_id", target)
            .limit(1)
            .execute()
        )
        rows = res.data or []
        if not rows:
            res = (
                client.table("product_variants")
                .select(select_cols)
                .ilike("variant_id", target)
                .limit(1)
                .execute()
            )
            rows = res.data or []
        return _row_from_embedded_variant(rows[0]) if rows else None
    except Exception as exc:  # noqa: BLE001
        logger.warning("Embedded lookup gagal (%s), fallback ke fetch_products.", exc)
        for item in fetch_products():
            if str(item.get("variant_id") or "").strip().lower() == target.lower():
                return item
        return None


def fetch_categories() -> list[str]:
    """Ambil daftar kategori unik dari tabel products (urut alfabet)."""
    client = get_supabase_client()
    if client is None:
        with _MOCK_LOCK:
            cats = {
                str(r.get("category") or "").strip()
                for r in _MOCK_STORE
                if str(r.get("category") or "").strip()
            }
        return sorted(cats, key=str.lower)
    rows = fetch_all_rows(client, "products", "category")
    categories = sorted(
        {str(r.get("category") or "").strip() for r in rows if str(r.get("category") or "").strip()},
        key=str.lower,
    )
    return categories


def count_missing_embeddings() -> int:
    """Hitung jumlah varian di Supabase yang kolom embedding-nya masih NULL."""
    client = get_supabase_client()
    if client is None:
        return 0
    try:
        res = (
            client.table("product_variants")
            .select("variant_id", count="exact")
            .is_("embedding", "null")
            .execute()
        )
        if res.count is not None:
            return int(res.count)
        return len(res.data or [])
    except Exception as exc:  # noqa: BLE001
        logger.warning("Gagal menghitung missing embeddings: %s", exc)
        return 0


def fetch_low_stock(limit: int = 50) -> list[dict[str, Any]]:
    """Ambil daftar varian dengan total_stock <= min_stock (diurutkan dari HABIS ke MENIPIS)."""
    low_items = [
        item
        for item in fetch_products()
        if int(item.get("total_stock") or 0) <= int(item.get("min_stock") or 0)
    ]
    low_items.sort(
        key=lambda x: (
            int(x.get("total_stock") or 0),
            str(x.get("brand_or_name") or "").lower(),
            str(x.get("variant_value") or "").lower(),
        )
    )
    return low_items[: max(1, min(limit, 200))]


def call_hybrid_search_rpc(
    query_text: str,
    query_embedding: list[float],
    dataset_type: str | None,
    size: str | None,
    match_count: int,
) -> list[dict[str, Any]]:
    """Panggil fungsi PostgreSQL RPC `public.hybrid_search_inventory` di Supabase."""
    sb = require_supabase_client()
    response = sb.rpc(
        "hybrid_search_inventory",
        {
            "query_text": query_text,
            "query_embedding": query_embedding,
            "filter_dataset_type": dataset_type,
            "filter_size": size,
            "match_count": match_count,
        },
    ).execute()
    return response.data or []


# =============================================================================
# 4. Repository Riwayat & Audit Log Chat (`public.rag_chat_logs`)
# =============================================================================


def fetch_recent_turns(
    session_id: str | None,
    limit: int | None = None,
) -> list[dict[str, Any]]:
    """Ambil maks N riwayat percakapan terakhir untuk konteks LLM (urut kronologis lama -> baru)."""
    if not session_id or not session_id.strip():
        return []
    clean_sid = session_id.strip()
    max_turns = get_settings().rag.max_history_turns
    effective_limit = max(1, min(limit if limit is not None else max_turns, max_turns))

    client = get_supabase_client()
    if client is None:
        with _MOCK_LOCK:
            matched = [
                dict(row)
                for row in _MOCK_CHAT_LOGS
                if row.get("session_id") == clean_sid and not row.get("is_fallback")
            ]
        return matched[-effective_limit:]

    try:
        res = (
            client.table("rag_chat_logs")
            .select(
                "user_query,bot_reply,extracted_filters,retrieved_variant_ids,"
                "is_fallback,created_at"
            )
            .eq("session_id", clean_sid)
            .eq("is_fallback", False)
            .order("created_at", desc=True)
            .limit(effective_limit)
            .execute()
        )
        rows = res.data or []
        rows.reverse()
        return rows
    except Exception as exc:  # noqa: BLE001
        logger.warning("Gagal membaca riwayat chat sesi %s: %s", session_id, exc)
        return []


def count_session_turns(session_id: str | None) -> int:
    """Hitung jumlah request chat pada satu `session_id` (tidak termasuk log audit konfirmasi CRUD)."""
    if not session_id or not session_id.strip():
        return 0
    clean_sid = session_id.strip()
    client = get_supabase_client()
    if client is None:
        with _MOCK_LOCK:
            return sum(
                1
                for row in _MOCK_CHAT_LOGS
                if row.get("session_id") == clean_sid
                and not str(row.get("user_query") or "").startswith("[CONFIRM_CRUD:")
            )
    try:
        res = (
            client.table("rag_chat_logs")
            .select("id", count="exact")
            .eq("session_id", clean_sid)
            .not_.like("user_query", "[CONFIRM_CRUD:%")
            .execute()
        )
        if res.count is not None:
            return int(res.count)
        return len(res.data or [])
    except Exception as exc:  # noqa: BLE001
        logger.warning("Gagal menghitung jumlah turn sesi %s: %s", session_id, exc)
        return 0


def fetch_chat_sessions(
    limit: int = 20,
    client_id: str | None = None,
) -> list[dict[str, Any]]:
    """Ambil daftar sesi percakapan terbaru dari `rag_chat_logs` (terisolasi per `client_id` bila ada)."""
    capped = max(1, min(int(limit), 50))
    max_req = get_settings().rag.max_session_requests
    clean_cid = (client_id or "").strip() or None
    prefix = f"{clean_cid}." if clean_cid else None
    client = get_supabase_client()

    if client is None:
        with _MOCK_LOCK:
            raw_rows = [
                dict(r)
                for r in reversed(_MOCK_CHAT_LOGS)
                if not prefix or str(r.get("session_id") or "").strip().startswith(prefix)
            ]
    else:
        try:
            query = (
                client.table("rag_chat_logs")
                .select("session_id,user_query,created_at")
                .not_.is_("session_id", "null")
            )
            if prefix:
                query = query.like("session_id", f"{prefix}%")
            res = query.order("created_at", desc=True).limit(500).execute()
            raw_rows = res.data or []
        except Exception as exc:  # noqa: BLE001
            logger.warning("Gagal membaca daftar sesi chat: %s", exc)
            return []

    sessions_map: dict[str, dict[str, Any]] = {}
    for row in raw_rows:
        sid = str(row.get("session_id") or "").strip()
        if not sid:
            continue
        if prefix and not sid.startswith(prefix):
            continue
        q = str(row.get("user_query") or "").strip()
        is_audit = q.startswith("[CONFIRM_CRUD:")
        ts = str(row.get("created_at") or "")
        entry = sessions_map.get(sid)
        if entry is None:
            entry = {
                "session_id": sid,
                "title": "Percakapan Tanpa Judul" if is_audit else (q[:80] or "Percakapan"),
                "message_count": 0 if is_audit else 1,
                "last_message_at": ts,
            }
            sessions_map[sid] = entry
        else:
            if not is_audit:
                entry["message_count"] += 1
                if q:
                    # Iterasi desc -> judul paling awal akan menimpa sehingga title = pertanyaan pertama sesi
                    entry["title"] = q[:80]

    ordered = list(sessions_map.values())[:capped]
    for item in ordered:
        item["is_full"] = item["message_count"] >= max_req
    return ordered


def fetch_session_history(session_id: str, limit: int = 20) -> list[dict[str, Any]]:
    """Ambil daftar riwayat percakapan lengkap untuk `/api/v1/chat/history` (terbaru dulu)."""
    clean_sid = (session_id or "").strip()
    if not clean_sid:
        return []
    capped_limit = max(1, min(int(limit), 100))
    client = get_supabase_client()
    if client is None:
        with _MOCK_LOCK:
            matched = [dict(row) for row in _MOCK_CHAT_LOGS if row.get("session_id") == clean_sid]
        matched.reverse()
        return matched[:capped_limit]

    res = (
        client.table("rag_chat_logs")
        .select(
            "id,session_id,user_query,extracted_filters,retrieved_variant_ids,"
            "bot_reply,model_name,latency_ms,is_fallback,created_at"
        )
        .eq("session_id", clean_sid)
        .order("created_at", desc=True)
        .limit(capped_limit)
        .execute()
    )
    return res.data or []


def insert_chat_log(
    session_id: str | None,
    user_query: str,
    extracted_filters: dict[str, Any],
    items: list[dict[str, Any]],
    bot_reply: str,
    model_name: str,
    latency_ms: int,
    is_fallback: bool,
) -> None:
    """Simpan log interaksi ke `public.rag_chat_logs` tanpa menggagalkan respons utama bila gagal."""
    clean_sid = session_id.strip() if session_id and session_id.strip() else None
    record = {
        "session_id": clean_sid,
        "user_query": user_query,
        "extracted_filters": extracted_filters,
        "retrieved_variant_ids": [
            str(item["variant_id"]) for item in items if item.get("variant_id")
        ],
        "bot_reply": bot_reply,
        "model_name": model_name,
        "latency_ms": latency_ms,
        "is_fallback": is_fallback,
    }
    client = get_supabase_client()
    if client is None:
        with _MOCK_LOCK:
            _MOCK_CHAT_LOGS.append(
                {
                    "id": len(_MOCK_CHAT_LOGS) + 1,
                    **record,
                    "created_at": datetime.now(UTC).isoformat(),
                }
            )
        return
    try:
        client.table("rag_chat_logs").insert(record).execute()
    except Exception as exc:  # noqa: BLE001
        logger.warning("Gagal menyimpan log ke rag_chat_logs: %s", exc)
