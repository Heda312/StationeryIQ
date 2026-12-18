"""Pusat Konfigurasi 1 Pintu Backend StationeryIQ.

Aturan sederhana:
- Pilihan mode (`local`/`api`), nama model, & tuning RAG/LLM -> HANYA diatur di file ini.
- Kredensial, URL endpoint, & CORS -> dibaca dari `backend/.env`.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlparse

from dotenv import load_dotenv

logger = logging.getLogger("stationeryiq.config")

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
# override=False agar variabel environment dari Docker / systemd selalu menang atas .env lokal
load_dotenv(BACKEND_DIR / ".env", override=False)

# =============================================================================
# KONFIGURASI 1 PINTU (Ubah di sini saja — tidak perlu duplikasi di .env)
# =============================================================================

# 1. Mode Aktif: "local" (Ollama) atau "api" (BYOK OpenAI-Compatible)
DEFAULT_EMBEDDING_PROVIDER: Literal["local", "api"] = "local"
DEFAULT_LLM_PROVIDER: Literal["local", "api"] = "api"
DEFAULT_LLM_FALLBACK_TO_API = False

# 2. Model Local (Ollama)ara
DEFAULT_OLLAMA_BASE_URL = "http://127.0.0.1:11434/v1"
DEFAULT_OLLAMA_API_KEY = "ollama"
DEFAULT_LOCAL_EMBEDDING_MODEL = "qwen3-embedding:0.6b"
DEFAULT_LOCAL_LLM_MODEL = "Qwen3.5-0.8B:latest"
DEFAULT_LOCAL_LLM_MAX_TOKENS = 512
DEFAULT_LOCAL_LLM_TIMEOUT_SECONDS = 60.0

# 3. Model API BYOK (base_url & api_key diambil dari backend/.env: BYOK_BASE_URL & BYOK_API_KEY)
DEFAULT_API_EMBEDDING_MODEL = "text-embedding-3-small"
DEFAULT_API_LLM_MODEL = "cbai/deepseek-v4.1-flash"
DEFAULT_API_LLM_MAX_TOKENS = 512
DEFAULT_API_LLM_TIMEOUT_SECONDS = 30.0

# 4. Tuning Embedding, LLM, & RAG
EXPECTED_EMBEDDING_DIM = 1024
DEFAULT_EMBEDDING_TIMEOUT_SECONDS = 30.0
DEFAULT_LLM_TEMPERATURE = 0.3
DEFAULT_RAG_MIN_SCORE = 0.35
DEFAULT_RAG_TOP_K = 5
DEFAULT_MAX_HISTORY_TURNS = 6  # 6 turn = 12 pesan (6 user + 6 assistant)
DEFAULT_MAX_SESSION_REQUESTS = 15  # Auto-buka sesi chat baru setiap 15 request agar hemat token
DEFAULT_ADMIN_SESSION_TTL_SECONDS = 600  # 10 menit default timeout sesi CRUD Admin (bisa diubah dari UI)

# Port dev frontend lokal populer (Vite, Next.js/CRA, Live Server, Vue)
DEFAULT_ALLOWED_ORIGINS: tuple[str, ...] = (
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:4173",
    "http://127.0.0.1:4173",
    "http://localhost:5500",
    "http://127.0.0.1:5500",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:8002",
    "http://127.0.0.1:8002",
    "http://localhost:8080",
    "http://127.0.0.1:8080",
)

_LOCAL_HOSTS = {"127.0.0.1", "localhost", "0.0.0.0", "ollama", "host.docker.internal"}


def _env_str(name: str, default: str = "") -> str:
    cleaned = (os.getenv(name) or "").strip()
    return cleaned or default


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int, *, minimum: int = 1, maximum: int = 32) -> int:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        val = int(raw.strip())
    except ValueError:
        return default
    return max(minimum, min(val, maximum))


def _resolve_frontend_dir() -> str:
    explicit = _env_str("FRONTEND_DIR")
    if explicit:
        return explicit
    for candidate in (REPO_ROOT / "frontend", BACKEND_DIR / "frontend"):
        if (candidate / "index.html").is_file():
            return str(candidate)
    return ""


def is_local_url(url: str) -> bool:
    """Periksa apakah URL mengarah ke host Ollama lokal."""
    return (urlparse(url).hostname or "").lower() in _LOCAL_HOSTS


def normalize_supabase_url(raw_url: str) -> str:
    """Pastikan SUPABASE_URL berbentuk https://<ref>.supabase.co (tanpa /rest/v1)."""
    url = (raw_url or "").strip().strip('"').strip("'").rstrip("/")
    if not url:
        return ""
    parsed = urlparse(url)
    if parsed.scheme in {"http", "https"} and parsed.netloc and (parsed.path or "").rstrip("/"):
        logger.warning("SUPABASE_URL mengandung path tambahan; dinormalisasi ke root host.")
        return f"{parsed.scheme}://{parsed.netloc}"
    return url


def _parse_allowed_origins(raw: str) -> tuple[str, ...]:
    origins = tuple(
        o.strip().rstrip("/") if o.strip() != "*" else "*"
        for o in (raw or "").split(",")
        if o.strip()
    )
    return origins or DEFAULT_ALLOWED_ORIGINS


def _clean_override(val: Any) -> str:
    """Bersihkan nilai override request & abaikan placeholder bawaan Swagger UI ('string')."""
    if val is None:
        return ""
    text = str(val).strip()
    return "" if text.lower() == "string" else text


@dataclass(frozen=True)
class SupabaseSettings:
    url: str
    key: str

    @property
    def is_configured(self) -> bool:
        return bool(self.url and self.key)


@dataclass(frozen=True)
class EmbeddingEndpointConfig:
    provider: Literal["local", "api"]
    base_url: str
    api_key: str
    model: str
    dimensions: int
    timeout_seconds: float

    @property
    def is_local(self) -> bool:
        return self.provider == "local" or is_local_url(self.base_url)


@dataclass(frozen=True)
class EmbeddingSettings:
    default_provider: Literal["local", "api"]
    local: EmbeddingEndpointConfig
    api: EmbeddingEndpointConfig
    dimensions: int

    @property
    def active(self) -> EmbeddingEndpointConfig:
        return self.api if self.default_provider == "api" else self.local


@dataclass(frozen=True)
class LLMEndpointConfig:
    provider: Literal["local", "api"]
    base_url: str
    api_key: str
    model: str
    max_tokens: int
    temperature: float
    timeout_seconds: float

    @property
    def is_local(self) -> bool:
        return self.provider == "local" or is_local_url(self.base_url)


@dataclass(frozen=True)
class LLMSettings:
    default_provider: Literal["local", "api"]
    local: LLMEndpointConfig
    api: LLMEndpointConfig
    fallback_to_api: bool

    @property
    def active(self) -> LLMEndpointConfig:
        return self.api if self.default_provider == "api" else self.local

    def resolve(self, override: dict[str, Any] | None = None) -> LLMEndpointConfig:
        """Pilih profil LLM aktif dan terapkan override BYOK opsional per-request."""
        if not override:
            return self.active

        raw_provider = _clean_override(override.get("provider")).lower()
        if raw_provider in {"api", "cloud", "remote"}:
            cfg = self.api
        elif raw_provider == "local":
            cfg = self.local
        else:
            cfg = self.active

        base_url = _clean_override(override.get("base_url")).rstrip("/")
        api_key = _clean_override(override.get("api_key"))
        model = _clean_override(override.get("model"))

        if base_url and base_url.startswith(("http://", "https://")):
            if raw_provider in {"api", "cloud", "remote"}:
                resolved_provider: Literal["local", "api"] = "api"
            elif raw_provider == "local":
                resolved_provider = "local"
            else:
                resolved_provider = "local" if is_local_url(base_url) else "api"
            cfg = replace(cfg, base_url=base_url, provider=resolved_provider)
        if api_key:
            cfg = replace(cfg, api_key=api_key)
        if model:
            cfg = replace(cfg, model=model)
        if cfg.is_local and not cfg.api_key:
            cfg = replace(cfg, api_key=DEFAULT_OLLAMA_API_KEY)
        return cfg


@dataclass(frozen=True)
class RAGSettings:
    min_score: float = DEFAULT_RAG_MIN_SCORE
    top_k: int = DEFAULT_RAG_TOP_K
    max_history_turns: int = DEFAULT_MAX_HISTORY_TURNS
    max_session_requests: int = DEFAULT_MAX_SESSION_REQUESTS


@dataclass(frozen=True)
class CORSSettings:
    allowed_origins: tuple[str, ...]
    allow_credentials: bool


@dataclass(frozen=True)
class AuthSettings:
    admin_pin: str = ""
    token_ttl_seconds: int = DEFAULT_ADMIN_SESSION_TTL_SECONDS  # 10 menit
    pin_store_path: str = ""
    secret_key: str = ""

    @property
    def is_pin_required(self) -> bool:
        return bool(self.admin_pin)


@dataclass(frozen=True)
class ServerSettings:
    serve_frontend: bool = True
    frontend_dir: str = ""
    local_llm_max_concurrency: int = 1


@dataclass(frozen=True)
class Settings:
    supabase: SupabaseSettings
    embedding: EmbeddingSettings
    llm: LLMSettings
    rag: RAGSettings
    cors: CORSSettings
    auth: AuthSettings
    server: ServerSettings = ServerSettings()

    @classmethod
    def from_env(cls) -> Settings:
        ollama_url = _env_str("OLLAMA_BASE_URL", DEFAULT_OLLAMA_BASE_URL)
        byok_url = _env_str("BYOK_BASE_URL")
        byok_key = _env_str("BYOK_API_KEY")
        origins = _parse_allowed_origins(os.getenv("ALLOWED_ORIGINS", ""))

        return cls(
            supabase=SupabaseSettings(
                url=normalize_supabase_url(os.getenv("SUPABASE_URL", "")),
                key=(
                    _env_str("SUPABASE_SERVICE_ROLE_KEY")
                    or _env_str("SUPABASE_SECRET_KEY")
                    or _env_str("SUPABASE_KEY")
                ),
            ),
            embedding=EmbeddingSettings(
                default_provider="api" if DEFAULT_EMBEDDING_PROVIDER == "api" else "local",
                dimensions=EXPECTED_EMBEDDING_DIM,
                local=EmbeddingEndpointConfig(
                    provider="local",
                    base_url=_env_str("LOCAL_EMBEDDING_BASE_URL", ollama_url).rstrip("/"),
                    api_key=DEFAULT_OLLAMA_API_KEY,
                    model=DEFAULT_LOCAL_EMBEDDING_MODEL,
                    dimensions=EXPECTED_EMBEDDING_DIM,
                    timeout_seconds=DEFAULT_EMBEDDING_TIMEOUT_SECONDS,
                ),
                api=EmbeddingEndpointConfig(
                    provider="api",
                    base_url=_env_str("API_EMBEDDING_BASE_URL", byok_url).rstrip("/"),
                    api_key=_env_str("API_EMBEDDING_API_KEY", byok_key),
                    model=DEFAULT_API_EMBEDDING_MODEL,
                    dimensions=EXPECTED_EMBEDDING_DIM,
                    timeout_seconds=DEFAULT_EMBEDDING_TIMEOUT_SECONDS,
                ),
            ),
            llm=LLMSettings(
                default_provider="api" if DEFAULT_LLM_PROVIDER == "api" else "local",
                fallback_to_api=DEFAULT_LLM_FALLBACK_TO_API,
                local=LLMEndpointConfig(
                    provider="local",
                    base_url=_env_str("LOCAL_LLM_BASE_URL", ollama_url).rstrip("/"),
                    api_key=DEFAULT_OLLAMA_API_KEY,
                    model=DEFAULT_LOCAL_LLM_MODEL,
                    max_tokens=DEFAULT_LOCAL_LLM_MAX_TOKENS,
                    temperature=DEFAULT_LLM_TEMPERATURE,
                    timeout_seconds=DEFAULT_LOCAL_LLM_TIMEOUT_SECONDS,
                ),
                api=LLMEndpointConfig(
                    provider="api",
                    base_url=_env_str("API_LLM_BASE_URL", byok_url).rstrip("/"),
                    api_key=_env_str("API_LLM_API_KEY", byok_key),
                    model=DEFAULT_API_LLM_MODEL,
                    max_tokens=DEFAULT_API_LLM_MAX_TOKENS,
                    temperature=DEFAULT_LLM_TEMPERATURE,
                    timeout_seconds=DEFAULT_API_LLM_TIMEOUT_SECONDS,
                ),
            ),
            rag=RAGSettings(
                min_score=DEFAULT_RAG_MIN_SCORE,
                top_k=DEFAULT_RAG_TOP_K,
                max_history_turns=DEFAULT_MAX_HISTORY_TURNS,
                max_session_requests=DEFAULT_MAX_SESSION_REQUESTS,
            ),
            cors=CORSSettings(
                allowed_origins=origins,
                allow_credentials="*" not in origins,
            ),
            auth=AuthSettings(
                admin_pin=_env_str("ADMIN_PIN", ""),
                token_ttl_seconds=DEFAULT_ADMIN_SESSION_TTL_SECONDS,
                pin_store_path=(
                    os.getenv("ADMIN_PIN_STORE_PATH").strip()
                    if os.getenv("ADMIN_PIN_STORE_PATH") is not None
                    else str(BACKEND_DIR / ".admin_pin.json")
                ),
                secret_key=_env_str("AUTH_SECRET_KEY", ""),
            ),
            server=ServerSettings(
                serve_frontend=_env_bool("SERVE_FRONTEND", True),
                frontend_dir=_resolve_frontend_dir(),
                local_llm_max_concurrency=_env_int(
                    "LOCAL_LLM_MAX_CONCURRENCY", 1, minimum=1, maximum=16
                ),
            ),
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Ambil singleton Settings aktif (di-cache untuk performa runtime)."""
    return Settings.from_env()


def reset_settings_cache() -> None:
    """Bersihkan cache Settings (untuk unit test)."""
    get_settings.cache_clear()
