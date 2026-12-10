"""Pydantic Request/Response Schemas untuk kontrak OpenAPI StationeryIQ."""

from app.schemas.chat import (
    ChatHistoryItem,
    ChatHistoryResponse,
    ChatMeta,
    ChatRequest,
    ChatResponse,
    LegacyChatRequest,
    LegacyChatResponse,
    LLMOverride,
)
from app.schemas.common import HealthResponse
from app.schemas.inventory import (
    CategoriesResponse,
    InventoryProduct,
    LowStockProduct,
    LowStockResponse,
    MatchedProduct,
    ProductsResponse,
)

__all__ = [
    "CategoriesResponse",
    "ChatHistoryItem",
    "ChatHistoryResponse",
    "ChatMeta",
    "ChatRequest",
    "ChatResponse",
    "HealthResponse",
    "InventoryProduct",
    "LLMOverride",
    "LegacyChatRequest",
    "LegacyChatResponse",
    "LowStockProduct",
    "LowStockResponse",
    "MatchedProduct",
    "ProductsResponse",
]
