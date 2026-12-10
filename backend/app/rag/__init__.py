"""Modular RAG Engine untuk StationeryIQ (Toko Anugrah)."""

from app.rag.embeddings import (
    EmbeddingError,
    embed_query,
    embed_texts,
    extract_vectors_from_openai_payload,
)
from app.rag.filters import extract_query_filters
from app.rag.llm import call_llm, clean_llm_reply, generate_llm_reply
from app.rag.pipeline import is_invalid_query, run_chat_pipeline
from app.rag.prompts import (
    INVALID_QUERY_REPLY,
    SYSTEM_PROMPT,
    build_db_fallback_answer,
    build_rag_messages,
    format_inventory_context,
)
from app.rag.retriever import RetrievalError, retrieve_inventory

__all__ = [
    "INVALID_QUERY_REPLY",
    "SYSTEM_PROMPT",
    "EmbeddingError",
    "RetrievalError",
    "build_db_fallback_answer",
    "build_rag_messages",
    "call_llm",
    "clean_llm_reply",
    "embed_query",
    "embed_texts",
    "extract_query_filters",
    "extract_vectors_from_openai_payload",
    "format_inventory_context",
    "generate_llm_reply",
    "is_invalid_query",
    "retrieve_inventory",
    "run_chat_pipeline",
]
