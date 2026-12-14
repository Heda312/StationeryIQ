"""Aturan domain inventaris Toko Anugrah: status stok deterministik, format Rupiah, & normalisasi."""

from __future__ import annotations

from typing import Any, Literal

StockStatus = Literal["HABIS", "MENIPIS", "TERSEDIA"]


def compute_stock_status(total_stock: int | None, min_stock: int | None = 0) -> StockStatus:
    """Hitung status stok secara deterministik di Python (HABIS / MENIPIS / TERSEDIA)."""
    total = max(0, int(total_stock or 0))
    minimum = max(0, int(min_stock or 0))
    if total <= 0:
        return "HABIS"
    if minimum > 0 and total <= minimum:
        return "MENIPIS"
    return "TERSEDIA"


def format_rupiah(price: float | None) -> str:
    """Format angka harga ke format Rupiah Indonesia, mis. 12500 -> 'Rp12.500'."""
    if price is None:
        return "Harga belum tersedia"
    return f"Rp{round(float(price)):,}".replace(",", ".")


def normalize_product(
    item: dict[str, Any],
    *,
    include_score: bool = False,
) -> dict[str, Any]:
    """Normalisasi dictionary varian produk agar selalu konsisten dengan kontrak API."""
    stock_store = int(item.get("stock_store") or 0)
    stock_inv = int(item.get("stock_inv") or 0)
    stock_home = int(item.get("stock_home") or 0)
    raw_total = item.get("total_stock")
    total_stock = int(raw_total) if raw_total is not None else (stock_store + stock_inv + stock_home)
    min_stock = int(item.get("min_stock") or 0)

    raw_status = item.get("stock_status")
    status: StockStatus = (
        raw_status
        if raw_status in {"HABIS", "MENIPIS", "TERSEDIA"}
        else compute_stock_status(total_stock, min_stock)
    )

    normalized: dict[str, Any] = {
        "variant_id": str(item.get("variant_id") or ""),
        "product_id": str(item.get("product_id") or ""),
        "dataset_type": str(item.get("dataset_type") or ""),
        "category": str(item.get("category") or ""),
        "base_name": str(item.get("base_name") or ""),
        "brand_or_name": str(item.get("brand_or_name") or ""),
        "variant_value": str(item.get("variant_value") or ""),
        "variant_type": str(item.get("variant_type") or ""),
        "price": float(item.get("price") or 0.0),
        "stock_store": stock_store,
        "stock_inv": stock_inv,
        "stock_home": stock_home,
        "total_stock": total_stock,
        "min_stock": min_stock,
        "stock_status": status,
    }
    if include_score:
        normalized["score"] = round(float(item.get("score") or 0.0), 4)
    return normalized


def to_matched_product_dict(item: dict[str, Any]) -> dict[str, Any]:
    """Normalisasi item retrieval agar cocok dengan kontrak MatchedProduct (termasuk score)."""
    return normalize_product(item, include_score=True)
