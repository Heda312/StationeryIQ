"""Schema Pydantic untuk produk, katalog inventaris, kategori, dan peringatan stok menipis."""

from __future__ import annotations

from pydantic import BaseModel

from app.domain.inventory import StockStatus


class InventoryProduct(BaseModel):
    variant_id: str
    product_id: str = ""
    dataset_type: str = ""
    category: str = ""
    base_name: str
    brand_or_name: str
    variant_value: str
    variant_type: str
    price: float
    stock_store: int
    stock_inv: int
    stock_home: int
    total_stock: int
    min_stock: int
    stock_status: StockStatus


class MatchedProduct(InventoryProduct):
    score: float


class LowStockProduct(InventoryProduct):
    pass


class LowStockResponse(BaseModel):
    count: int
    items: list[LowStockProduct]


class ProductsResponse(BaseModel):
    count: int
    items: list[InventoryProduct]


class CategoriesResponse(BaseModel):
    count: int
    items: list[str]
