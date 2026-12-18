"""FastAPI Application Factory, CORS, Security Headers, & Rate Limiting Middleware."""

from __future__ import annotations

import threading
import time
from collections import deque

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.routes import health_v1
from app.routes import router as v1_router
from app.schemas import HealthResponse

_LOCAL_ORIGIN_PREFIXES = ("http://localhost", "http://127.0.0.1")

# Sliding-window rate limiter per IP & kategori endpoint (mencegah DoS / abuse API)
_RL_LOCK = threading.Lock()
_RL_BUCKETS: dict[tuple[str, str], deque[float]] = {}
_RL_WINDOW_SECONDS = 60.0
_RL_LIMITS: dict[str, int] = {
    "auth": 20,      # /api/v1/auth/* (ditambah brute-force lockout 5x gagal di auth.py)
    "expensive": 45,  # /chat, /import, /sync-embeddings
    "general": 240,  # endpoint read/CRUD standar
}


def reset_rate_limiter() -> None:
    """Bersihkan bucket rate limiter (untuk unit test)."""
    with _RL_LOCK:
        _RL_BUCKETS.clear()


def _rate_bucket_for_path(path: str) -> str:
    if path.startswith("/api/v1/auth/"):
        return "auth"
    if (
        path == "/api/v1/chat"
        or path.startswith("/api/v1/products/import/")
        or path == "/api/v1/products/sync-embeddings"
    ):
        return "expensive"
    return "general"


def _is_rate_limited(client_ip: str, bucket_name: str) -> bool:
    limit = _RL_LIMITS.get(bucket_name, 240)
    now = time.monotonic()
    key = (client_ip, bucket_name)
    with _RL_LOCK:
        dq = _RL_BUCKETS.get(key)
        if dq is None:
            dq = deque()
            _RL_BUCKETS[key] = dq
        cutoff = now - _RL_WINDOW_SECONDS
        while dq and dq[0] < cutoff:
            dq.popleft()
        if len(dq) >= limit:
            return True
        dq.append(now)
    return False


def _build_local_origin_regex(origins: tuple[str, ...]) -> str | None:
    """Izinkan sembarang port localhost/127.0.0.1 saat dev lokal agar bebas port."""
    if not origins or "*" in origins:
        return None
    if all(o.startswith(_LOCAL_ORIGIN_PREFIXES) for o in origins):
        return r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$"
    return None


def create_app() -> FastAPI:
    """Bangun instance FastAPI beserta CORS, Security Headers, Rate Limiter, & router `/api/v1/*`."""
    settings = get_settings()

    application = FastAPI(
        title="StationeryIQ API",
        description="Retail Copilot Dual-Intent RAG & Secured Inventory Management API untuk Toko Anugrah.",
        version="2.0.0",
    )

    @application.middleware("http")
    async def security_and_rate_limit_middleware(request: Request, call_next):
        # 1. Rate limiting per IP (kecuali preflight OPTIONS)
        if request.method != "OPTIONS":
            forwarded = request.headers.get("x-forwarded-for")
            client_ip = (
                forwarded.split(",")[0].strip()
                if forwarded
                else (request.client.host if request.client else "unknown")
            )
            bucket = _rate_bucket_for_path(request.url.path)
            if _is_rate_limited(client_ip, bucket):
                return JSONResponse(
                    status_code=429,
                    content={"detail": "Terlalu banyak permintaan. Mohon tunggu sebentar lalu coba lagi."},
                )

        response = await call_next(request)

        # 2. HTTP Security Headers defensif (anti-MIME sniffing, anti-clickjacking, privasi referrer)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy", "geolocation=(), microphone=(), camera=()"
        )
        if request.url.path.startswith("/api/v1/auth/"):
            response.headers["Cache-Control"] = "no-store"
            response.headers["Pragma"] = "no-cache"
        return response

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
