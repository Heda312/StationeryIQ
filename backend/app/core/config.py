"""Single Source of Truth untuk seluruh konfigurasi backend StationeryIQ (.env).

Seluruh pembacaan environment variable dipusatkan di file ini agar:
1. Tidak ada `os.getenv()` atau `load_dotenv()` yang tersebar di modul lain.
2. Urutan prioritas, nilai default, dan tipe data terlihat jelas di satu tempat.
3. Mudah di-reset saat pengujian unit test menggunakan `reset_settings_cache()`.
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

# Pastikan .env di folder backend/ termuat walau server dijalankan dari root repo
BACKEND_DIR = Path(__file__).resolve().parents[2]
ENV_FILE_PATH = BACKEND_DIR / ".env"
load_dotenv(ENV_FILE_PATH)

# -----------------------------------------------------------------------------
# Konstanta Default Terpusat (Dual-Mode: Local Ollama + Cloud API OpenAI-Compatible)
# -----------------------------------------------------------------------------

DEFAULT_OLLAMA_BASE_URL = "http://127.0.0.1:11434/v1"
DEFAULT_OLLAMA_API_KEY = "ollama"

DEFAULT_EMBEDDING_PROVIDER: Literal["local", "api"] = "local"
DEFAULT_LOCAL_EMBEDDING_BASE_URL = DEFAULT_OLLAMA_BASE_URL
DEFAULT_LOCAL_EMBEDDING_MODEL = "qwen3-embedding:0.6b"
DEFAULT_LOCAL_EMBEDDING_API_KEY = DEFAULT_OLLAMA_API_KEY
DEFAULT_API_EMBEDDING_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai"
DEFAULT_API_EMBEDDING_MODEL = "gemini-embedding-001"
EXPECTED_EMBEDDING_DIM = 1024
DEFAULT_EMBEDDING_TIMEOUT_SECONDS = 30.0

DEFAULT_LLM_PROVIDER: Literal["local", "api"] = "local"
DEFAULT_LOCAL_LLM_BASE_URL = DEFAULT_OLLAMA_BASE_URL
DEFAULT_LOCAL_LLM_MODEL = "qwen2.5:0.5b"
DEFAULT_LOCAL_LLM_API_KEY = DEFAULT_OLLAMA_API_KEY
DEFAULT_LOCAL_LLM_MAX_TOKENS = 512

DEFAULT_API_LLM_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai"
DEFAULT_API_LLM_MODEL = "gemini-2.5-flash"
DEFAULT_API_LLM_MAX_TOKENS = 350

DEFAULT_LLM_TEMPERATURE = 0.3
DEFAULT_LOCAL_LLM_TIMEOUT_SECONDS = 60.0
DEFAULT_API_LLM_TIMEOUT_SECONDS = 30.0

DEFAULT_RAG_MIN_SCORE = 0.35
DEFAULT_RAG_TOP_K = 5
DEFAULT_MAX_HISTORY_TURNS = 4

# Port dev frontend populer (Vite, Next.js/CRA, Live Server, Vue/Webpack)
DEFAULT_ALLOWED_ORIGINS: tuple[str, ...] = (
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:4173",
    "http://127.0.0.1:4173",
    "http://localhost:5500",
    "http://127.0.0.1:5500",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:8080",
    "http://127.0.0.1:8080",
)

_LOCAL_HOSTS = {"127.0.0.1", "localhost", "0.0.0.0", "ollama"}


# -----------------------------------------------------------------------------
# Helper Parsing & Normalisasi
# -----------------------------------------------------------------------------


def _env_str(name: str, default: str = "") -> str:
    val = os.getenv(name)
    if val is None:
        return default
    cleaned = val.strip()
    return cleaned if cleaned else default


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int) -> int:
    raw = _env_str(name)
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        logger.warning("Env %s='%s' bukan integer valid; memakai default %d.", name, raw, default)
        return default


def _env_float(name: str, default: float) -> float:
    raw = _env_str(name)
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        logger.warning("Env %s='%s' bukan angka valid; memakai default %s.", name, raw, default)
        return default


def is_local_url(url: str) -> bool:
    """Periksa apakah URL mengarah ke host Ollama lokal."""
    host = (urlparse(url).hostname or "").lower()
    return host in _LOCAL_HOSTS


def normalize_supabase_url(raw_url: str) -> str:
    """Bersihkan SUPABASE_URL agar selalu berbentuk https://<ref>.supabase.co (tanpa /rest/v1)."""
    url = (raw_url or "").strip().strip('"').strip("'").rstrip("/")
    if not url:
        return ""
    parsed = urlparse(url)
    if parsed.scheme in {"http", "https"} and parsed.netloc:
        path = (parsed.path or "").rstrip("/")
        if path:
            logger.warning(
                "SUPABASE_URL mengandung path tambahan ('%s'); otomatis dinormalisasi ke root '%s://%s'.",
                path,
                parsed.scheme,
                parsed.netloc,
            )
            return f"{parsed.scheme}://{parsed.netloc}"
    return url


def _parse_allowed_origins(raw: str) -> tuple[str, ...]:
    if not raw.strip():
        return DEFAULT_ALLOWED_ORIGINS
    origins = tuple(
        o.strip().rstrip("/") if o.strip() != "*" else "*"
        for o in raw.split(",")
        if o.strip()
    )
    return origins or DEFAULT_ALLOWED_ORIGINS


def _clean_override_field(val: Any) -> str:
    """Bersihkan nilai override request & abaikan placeholder bawaan Swagger UI ('string')."""
    if val is None:
        return ""
    text = str(val).strip()
    return "" if text.lower() == "string" else text


# -----------------------------------------------------------------------------
# Dataclasses Konfigurasi Terstruktur
# -----------------------------------------------------------------------------


@dataclass(frozen=True)
class SupabaseSettings:
    """Konfigurasi koneksi PostgreSQL + pgvector di Supabase."""

    url: str
    key: str

    @property
    def is_configured(self) -> bool:
        return bool(self.url and self.key)

    @classmethod
    def from_env(cls) -> SupabaseSettings:
        url = normalize_supabase_url(os.getenv("SUPABASE_URL", ""))
        key = (
            _env_str("SUPABASE_SERVICE_ROLE_KEY")
            or _env_str("SUPABASE_SECRET_KEY")
            or _env_str("SUPABASE_KEY")
        )
        return cls(url=url, key=key)


@dataclass(frozen=True)
class EmbeddingEndpointConfig:
    """Konfigurasi satu profil endpoint Embedding OpenAI-compatible ('local' Ollama atau 'api')."""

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
    """Konfigurasi Dual-Mode Embedding (Local Ollama + Cloud API OpenAI-compatible)."""

    default_provider: Literal["local", "api"]
    local: EmbeddingEndpointConfig
    api: EmbeddingEndpointConfig
    dimensions: int

    @property
    def active(self) -> EmbeddingEndpointConfig:
        return self.api if self.default_provider == "api" else self.local

    @property
    def provider(self) -> Literal["local", "api"]:
        return self.active.provider

    @property
    def model(self) -> str:
        return self.active.model

    @classmethod
    def from_env(cls) -> EmbeddingSettings:
        raw_provider = _env_str("EMBEDDING_PROVIDER", DEFAULT_EMBEDDING_PROVIDER).lower()
        default_provider: Literal["local", "api"] = (
            "api" if raw_provider in {"api", "cloud", "remote"} else "local"
        )
        dimensions = _env_int("EMBEDDING_DIM", EXPECTED_EMBEDDING_DIM)
        if dimensions <= 0:
            logger.warning(
                "Env EMBEDDING_DIM=%d tidak valid; memakai default %d.",
                dimensions,
                EXPECTED_EMBEDDING_DIM,
            )
            dimensions = EXPECTED_EMBEDDING_DIM
        timeout_seconds = _env_float(
            "EMBEDDING_TIMEOUT_SECONDS",
            DEFAULT_EMBEDDING_TIMEOUT_SECONDS,
        )

        local_cfg = EmbeddingEndpointConfig(
            provider="local",
            base_url=_env_str(
                "LOCAL_EMBEDDING_BASE_URL",
                DEFAULT_LOCAL_EMBEDDING_BASE_URL,
            ).rstrip("/"),
            api_key=_env_str("LOCAL_EMBEDDING_API_KEY", DEFAULT_LOCAL_EMBEDDING_API_KEY),
            model=_env_str("LOCAL_EMBEDDING_MODEL", DEFAULT_LOCAL_EMBEDDING_MODEL),
            dimensions=dimensions,
            timeout_seconds=timeout_seconds,
        )

        api_cfg = EmbeddingEndpointConfig(
            provider="api",
            base_url=_env_str(
                "API_EMBEDDING_BASE_URL",
                DEFAULT_API_EMBEDDING_BASE_URL,
            ).rstrip("/"),
            api_key=_env_str("API_EMBEDDING_API_KEY", ""),
            model=_env_str("API_EMBEDDING_MODEL", DEFAULT_API_EMBEDDING_MODEL),
            dimensions=dimensions,
            timeout_seconds=timeout_seconds,
        )

        return cls(
            default_provider=default_provider,
            local=local_cfg,
            api=api_cfg,
            dimensions=dimensions,
        )


@dataclass(frozen=True)
class LLMEndpointConfig:
    """Konfigurasi satu profil endpoint LLM OpenAI-compatible ('local' Ollama atau 'api')."""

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
    """Konfigurasi Dual-Mode LLM (Local Ollama + Cloud API Gemini/Groq/OpenAI/dll)."""

    default_provider: Literal["local", "api"]
    local: LLMEndpointConfig
    api: LLMEndpointConfig
    fallback_to_api: bool

    @property
    def active(self) -> LLMEndpointConfig:
        return self.api if self.default_provider == "api" else self.local

    def resolve(self, override: dict[str, Any] | None = None) -> LLMEndpointConfig:
        """Pilih profil LLM aktif dan terapkan override opsional per-request."""
        if not override:
            return self.active

        raw_provider = _clean_override_field(override.get("provider")).lower()
        if raw_provider in {"api", "cloud", "remote"}:
            cfg = self.api
        elif raw_provider == "local":
            cfg = self.local
        else:
            cfg = self.active

        base_url = _clean_override_field(override.get("base_url")).rstrip("/")
        api_key = _clean_override_field(override.get("api_key"))
        model = _clean_override_field(override.get("model"))

        if base_url and base_url.startswith(("http://", "https://")):
            inferred_provider: Literal["local", "api"] = (
                "local" if is_local_url(base_url) else "api"
            )
            cfg = replace(cfg, base_url=base_url, provider=inferred_provider)
        if api_key:
            cfg = replace(cfg, api_key=api_key)
        if model:
            cfg = replace(cfg, model=model)
        if cfg.is_local and not cfg.api_key:
            cfg = replace(cfg, api_key=DEFAULT_LOCAL_LLM_API_KEY)

        return cfg

    @classmethod
    def from_env(cls) -> LLMSettings:
        raw_provider = _env_str("LLM_PROVIDER", DEFAULT_LLM_PROVIDER).lower()
        default_provider: Literal["local", "api"] = (
            "api" if raw_provider in {"api", "cloud", "remote"} else "local"
        )
        temperature = _env_float("LLM_TEMPERATURE", DEFAULT_LLM_TEMPERATURE)

        local_cfg = LLMEndpointConfig(
            provider="local",
            base_url=_env_str("LOCAL_LLM_BASE_URL", DEFAULT_LOCAL_LLM_BASE_URL).rstrip("/"),
            api_key=_env_str("LOCAL_LLM_API_KEY", DEFAULT_LOCAL_LLM_API_KEY),
            model=_env_str("LOCAL_LLM_MODEL", DEFAULT_LOCAL_LLM_MODEL),
            max_tokens=_env_int("LOCAL_LLM_MAX_TOKENS", DEFAULT_LOCAL_LLM_MAX_TOKENS),
            temperature=temperature,
            timeout_seconds=_env_float("LLM_TIMEOUT_SECONDS", DEFAULT_LOCAL_LLM_TIMEOUT_SECONDS),
        )

        api_cfg = LLMEndpointConfig(
            provider="api",
            base_url=_env_str("API_LLM_BASE_URL", DEFAULT_API_LLM_BASE_URL).rstrip("/"),
            api_key=_env_str("API_LLM_API_KEY", ""),
            model=_env_str("API_LLM_MODEL", DEFAULT_API_LLM_MODEL),
            max_tokens=_env_int("API_LLM_MAX_TOKENS", DEFAULT_API_LLM_MAX_TOKENS),
            temperature=temperature,
            timeout_seconds=_env_float("LLM_TIMEOUT_SECONDS", DEFAULT_API_LLM_TIMEOUT_SECONDS),
        )

        return cls(
            default_provider=default_provider,
            local=local_cfg,
            api=api_cfg,
            fallback_to_api=_env_bool("LLM_FALLBACK_TO_API", default=False),
        )


@dataclass(frozen=True)
class RAGSettings:
    """Parameter threshold retrieval & memori percakapan RAG."""

    min_score: float = DEFAULT_RAG_MIN_SCORE
    top_k: int = DEFAULT_RAG_TOP_K
    max_history_turns: int = DEFAULT_MAX_HISTORY_TURNS

    @classmethod
    def from_env(cls) -> RAGSettings:
        return cls(
            min_score=_env_float("RAG_MIN_SCORE", DEFAULT_RAG_MIN_SCORE),
            top_k=_env_int("RAG_TOP_K", DEFAULT_RAG_TOP_K),
            max_history_turns=_env_int("RAG_MAX_HISTORY_TURNS", DEFAULT_MAX_HISTORY_TURNS),
        )


@dataclass(frozen=True)
class CORSSettings:
    """Konfigurasi Cross-Origin Resource Sharing untuk koneksi Frontend."""

    allowed_origins: tuple[str, ...]
    allow_credentials: bool

    @classmethod
    def from_env(cls) -> CORSSettings:
        origins = _parse_allowed_origins(os.getenv("ALLOWED_ORIGINS", ""))
        return cls(
            allowed_origins=origins,
            allow_credentials="*" not in origins,
        )


@dataclass(frozen=True)
class Settings:
    """Container konfigurasi lengkap aplikasi StationeryIQ."""

    supabase: SupabaseSettings
    embedding: EmbeddingSettings
    llm: LLMSettings
    rag: RAGSettings
    cors: CORSSettings

    @classmethod
    def from_env(cls) -> Settings:
        return cls(
            supabase=SupabaseSettings.from_env(),
            embedding=EmbeddingSettings.from_env(),
            llm=LLMSettings.from_env(),
            rag=RAGSettings.from_env(),
            cors=CORSSettings.from_env(),
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Ambil singleton Settings aktif (di-cache untuk performa runtime)."""
    return Settings.from_env()


def reset_settings_cache() -> None:
    """Bersihkan cache Settings (dipakai saat unit test mengubah env via monkeypatch)."""
    get_settings.cache_clear()
