"""API Routers Package (v1 & legacy compatibility)."""

from app.api.legacy import router as legacy_router
from app.api.v1 import router as v1_router

__all__ = ["legacy_router", "v1_router"]
