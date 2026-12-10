"""Core application configuration and shared infrastructure utilities."""

from app.core.config import (
    DEFAULT_ALLOWED_ORIGINS,
    DEFAULT_LOCAL_EMBEDDING_MODEL,
    DEFAULT_LOCAL_LLM_MODEL,
    DEFAULT_OLLAMA_BASE_URL,
    EXPECTED_EMBEDDING_DIM,
    CORSSettings,
    EmbeddingEndpointConfig,
    EmbeddingSettings,
    LLMEndpointConfig,
    LLMSettings,
    RAGSettings,
    Settings,
    SupabaseSettings,
    get_settings,
    normalize_supabase_url,
    reset_settings_cache,
)

__all__ = [
    "DEFAULT_ALLOWED_ORIGINS",
    "DEFAULT_LOCAL_EMBEDDING_MODEL",
    "DEFAULT_LOCAL_LLM_MODEL",
    "DEFAULT_OLLAMA_BASE_URL",
    "EXPECTED_EMBEDDING_DIM",
    "CORSSettings",
    "EmbeddingEndpointConfig",
    "EmbeddingSettings",
    "LLMEndpointConfig",
    "LLMSettings",
    "RAGSettings",
    "Settings",
    "SupabaseSettings",
    "get_settings",
    "normalize_supabase_url",
    "reset_settings_cache",
]
