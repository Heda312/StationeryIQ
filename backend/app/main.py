"""FastAPI Application Factory & Middleware Setup untuk StationeryIQ."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.legacy import router as legacy_router
from app.api.v1 import router as v1_router
from app.core.config import get_settings

_LOCAL_ORIGIN_PREFIXES = ("http://localhost", "http://127.0.0.1")


def _build_local_origin_regex(origins: tuple[str, ...]) -> str | None:
    """Izinkan sembarang port localhost/127.0.0.1 saat mode dev lokal agar Vite/Next/LiveServer bebas port."""
    if not origins or "*" in origins:
        return None
    if all(o.startswith(_LOCAL_ORIGIN_PREFIXES) for o in origins):
        return r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$"
    return None


def create_app() -> FastAPI:
    """Bangun instance FastAPI beserta konfigurasi CORS dari `get_settings()`."""
    settings = get_settings()

    application = FastAPI(
        title="StationeryIQ API",
        description="Retail Copilot RAG & Inventory API untuk Toko Anugrah (ATK & Seragam Sekolah).",
        version="1.0.0",
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors.allowed_origins),
        allow_origin_regex=_build_local_origin_regex(settings.cors.allowed_origins),
        allow_credentials=settings.cors.allow_credentials,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    application.include_router(v1_router)
    application.include_router(legacy_router)
    return application


app = create_app()
