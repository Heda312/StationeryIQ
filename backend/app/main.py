"""FastAPI Application Factory & Middleware Setup untuk StationeryIQ."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.routes import health_v1
from app.routes import router as v1_router
from app.schemas import HealthResponse

_LOCAL_ORIGIN_PREFIXES = ("http://localhost", "http://127.0.0.1")


def _build_local_origin_regex(origins: tuple[str, ...]) -> str | None:
    """Izinkan sembarang port localhost/127.0.0.1 saat dev lokal agar bebas port."""
    if not origins or "*" in origins:
        return None
    if all(o.startswith(_LOCAL_ORIGIN_PREFIXES) for o in origins):
        return r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$"
    return None


def create_app() -> FastAPI:
    """Bangun instance FastAPI beserta konfigurasi CORS dan router resmi `/api/v1/*`."""
    settings = get_settings()

    application = FastAPI(
        title="StationeryIQ API",
        description="Retail Copilot Dual-Intent RAG & Inventory API untuk Toko Anugrah (ATK & Seragam).",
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
    # Alias healthcheck ringan untuk PaaS (Render/Docker) tanpa mengotori Swagger UI
    application.add_api_route(
        "/health",
        health_v1,
        methods=["GET"],
        response_model=HealthResponse,
        include_in_schema=False,
    )
    return application


app = create_app()
