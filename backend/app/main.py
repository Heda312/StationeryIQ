"""FastAPI Application Factory, CORS, Security Headers, & Rate Limiting Middleware."""

from __future__ import annotations

import threading
import time
from collections import deque
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from app.config import get_settings
from app.routes import health_v1
from app.routes import router as v1_router
from app.schemas import HealthResponse
from app.sessions import CLIENT_ID_COOKIE_NAME

_LOCAL_ORIGIN_PREFIXES = ("http://localhost", "http://127.0.0.1")

# Sliding-window rate limiter per (IP, Client Session) & ceiling agregat per IP
# Mendukung banyak sesi bersamaan di balik 1 Wi-Fi/NAT kantor tanpa saling memblokir.
_RL_LOCK = threading.Lock()
_RL_BUCKETS: dict[tuple[str, str, str], deque[float]] = {}
_RL_WINDOW_SECONDS = 60.0
_RL_MAX_BUCKETS = 2048
_RL_LIMITS: dict[str, int] = {
    "auth": 20,       # /api/v1/auth/* (ditambah brute-force lockout 5x gagal di auth.py)
    "expensive": 45,  # /chat, /import, /sync-embeddings per sesi
    "general": 240,   # endpoint read/CRUD standar per sesi
}
_RL_IP_CEILING_MULTIPLIER: dict[str, int] = {
    "auth": 3,
    "expensive": 5,
    "general": 5,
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
        or path == "/api/v1/llm/models"
        or path.startswith("/api/v1/products/import/")
        or path == "/api/v1/products/sync-embeddings"
    ):
        return "expensive"
    return "general"


def _prune_stale_buckets(cutoff: float) -> None:
    stale = [k for k, dq in _RL_BUCKETS.items() if not dq or dq[-1] < cutoff]
    for k in stale:
        _RL_BUCKETS.pop(k, None)


def _check_bucket(key: tuple[str, str, str], limit: int, now: float, cutoff: float) -> bool:
    dq = _RL_BUCKETS.get(key)
    if dq is None:
        dq = deque()
        _RL_BUCKETS[key] = dq
    while dq and dq[0] < cutoff:
        dq.popleft()
    if len(dq) >= limit:
        return True
    dq.append(now)
    return False


def _is_rate_limited(client_ip: str, bucket_name: str, client_id: str | None = None) -> bool:
    limit = _RL_LIMITS.get(bucket_name, 240)
    now = time.monotonic()
    cutoff = now - _RL_WINDOW_SECONDS
    clean_cid = (client_id or "").strip()[:64] or "-"

    with _RL_LOCK:
        if len(_RL_BUCKETS) > _RL_MAX_BUCKETS:
            _prune_stale_buckets(cutoff)

        # 1. Batas per-sesi (IP + Client-Id)
        session_key = (client_ip, clean_cid, bucket_name)
        if _check_bucket(session_key, limit, now, cutoff):
            return True

        # 2. Ceiling agregat per-IP jika menggunakan Client-Id (anti-spoofing rotasi header)
        if clean_cid != "-":
            ip_limit = limit * _RL_IP_CEILING_MULTIPLIER.get(bucket_name, 5)
            ip_key = (client_ip, "*", bucket_name)
            if _check_bucket(ip_key, ip_limit, now, cutoff):
                return True

    return False


def _mount_frontend_routes(application: FastAPI, frontend_root: Path) -> None:
    """Daftarkan route GET statis eksak untuk seluruh aset `frontend/` (bebas path-traversal & tidak bentrok 405)."""
    index_file = frontend_root / "index.html"
    if not index_file.is_file():
        return

    def _make_file_handler(target: Path):
        headers = (
            {"Cache-Control": "no-store, no-cache, must-revalidate", "Pragma": "no-cache"}
            if target.suffix.lower() in {".html", ".js", ".css"}
            else {}
        )

        def _serve_file() -> FileResponse:
            return FileResponse(target, headers=headers)

        return _serve_file

    application.add_api_route(
        "/",
        _make_file_handler(index_file),
        methods=["GET"],
        include_in_schema=False,
    )

    root_resolved = frontend_root.resolve()
    for asset in sorted(root_resolved.rglob("*")):
        if not asset.is_file():
            continue
        rel = asset.relative_to(root_resolved).as_posix()
        if not rel or rel.startswith((".", "api/")):
            continue
        application.add_api_route(
            f"/{rel}",
            _make_file_handler(asset),
            methods=["GET"],
            include_in_schema=False,
        )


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
        path = request.url.path
        # 1. Rate limiting untuk endpoint API (bukan aset statis frontend / preflight OPTIONS)
        if request.method != "OPTIONS" and path.startswith("/api/"):
            forwarded = request.headers.get("x-forwarded-for")
            client_ip = (
                forwarded.split(",")[0].strip()
                if forwarded
                else (request.client.host if request.client else "unknown")
            )
            client_id = (
                request.headers.get("x-client-id")
                or request.cookies.get(CLIENT_ID_COOKIE_NAME)
                or None
            )
            bucket = _rate_bucket_for_path(path)
            if _is_rate_limited(client_ip, bucket, client_id=client_id):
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
        if path.startswith("/api/v1/auth/"):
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
        expose_headers=["Content-Disposition"],
    )

    application.include_router(v1_router)
    # Alias healthcheck ringan untuk PaaS / Docker tanpa mengotori Swagger UI
    application.add_api_route(
        "/health",
        health_v1,
        methods=["GET"],
        response_model=HealthResponse,
        include_in_schema=False,
    )

    # Sajikan Frontend statis (same-origin) untuk Docker all-in-one / single-server
    if settings.server.serve_frontend and settings.server.frontend_dir:
        _mount_frontend_routes(application, Path(settings.server.frontend_dir))

    return application


app = create_app()
