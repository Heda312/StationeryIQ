"""Repository akses inventaris (products, product_variants, inventory_stocks, & RPC hybrid search)."""

from __future__ import annotations

from typing import Any

from supabase import Client

from app.db.client import fetch_all_rows, get_supabase_client, require_supabase_client
from app.db.mock_data import MOCK_KATEGORI, MOCK_STOK
from app.domain.inventory import compute_stock_status


def _load_live_inventory(client: Client) -> list[dict[str, Any]]:
    """Gabungkan products + product_variants + agregasi live inventory_stocks di Python."""
    products = fetch_all_rows(
        client,
        "products",
        "product_id,dataset_type,category,base_name",
    )
    variants = fetch_all_rows(
        client,
        "product_variants",
        "variant_id,product_id,brand_or_name,variant_value,variant_type,price,min_stock",
    )
    stocks = fetch_all_rows(
        client,
        "inventory_stocks",
        "variant_id,stock_source,quantity",
    )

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
        price = float(var.get("price") or 0)
        min_stock = int(var.get("min_stock") or 0)
        total_stock = st["total_stock"]
        brand_or_name = str(var.get("brand_or_name") or "")
        variant_value = str(var.get("variant_value") or "")
        category = str(prod.get("category") or "")
        base_name = str(prod.get("base_name") or brand_or_name)
        display_name = f"{brand_or_name} ({variant_value})" if variant_value else brand_or_name

        items.append(
            {
                "variant_id": vid,
                "product_id": pid,
                "dataset_type": str(prod.get("dataset_type") or ""),
                "category": category,
                "base_name": base_name,
                "brand_or_name": brand_or_name,
                "variant_value": variant_value,
                "variant_type": str(var.get("variant_type") or ""),
                "price": price,
                "stock_store": st["stock_store"],
                "stock_inv": st["stock_inv"],
                "stock_home": st["stock_home"],
                "total_stock": total_stock,
                "min_stock": min_stock,
                "stock_status": compute_stock_status(total_stock, min_stock),
                # Field kompatibilitas untuk klien legacy
                "nama": display_name,
                "kategori": category,
                "stok": total_stock,
                "harga": price,
            }
        )

    return items


def _match_query(rows: list[dict[str, Any]], q: str | None) -> list[dict[str, Any]]:
    if not q or not q.strip():
        return rows
    ql = q.strip().lower()
    matched: list[dict[str, Any]] = []
    for row in rows:
        haystack = " ".join(
            str(row.get(k) or "")
            for k in ("base_name", "brand_or_name", "variant_value", "category", "nama")
        ).lower()
        if ql in haystack:
            matched.append(row)
    return matched


def fetch_stok(q: str | None = None) -> list[dict[str, Any]]:
    """Ambil daftar stok varian produk (dengan filter substring opsional q)."""
    client = get_supabase_client()
    if client is None:
        return _match_query(MOCK_STOK, q)
    items = _load_live_inventory(client)
    return _match_query(items, q)


def fetch_kategori() -> list[str]:
    """Ambil daftar kategori unik dari tabel products."""
    client = get_supabase_client()
    if client is None:
        return list(MOCK_KATEGORI)
    rows = fetch_all_rows(client, "products", "category")
    seen: set[str] = set()
    categories: list[str] = []
    for row in rows:
        cat = str(row.get("category") or "").strip()
        if cat and cat not in seen:
            seen.add(cat)
            categories.append(cat)
    categories.sort(key=str.lower)
    return categories


def fetch_low_stock(limit: int = 50) -> list[dict[str, Any]]:
    """Ambil daftar varian dengan total_stock <= min_stock (diurutkan dari HABIS ke MENIPIS)."""
    items = fetch_stok()
    low_items = [
        item
        for item in items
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
    params = {
        "query_text": query_text,
        "query_embedding": query_embedding,
        "filter_dataset_type": dataset_type,
        "filter_size": size,
        "match_count": match_count,
    }
    response = sb.rpc("hybrid_search_inventory", params).execute()
    return response.data or []
