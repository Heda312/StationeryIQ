"""Orkestrasi Hybrid Search Inventaris di Supabase dengan Relaksasi Filter Otomatis."""

from __future__ import annotations

from typing import Any

from app.core.config import get_settings
from app.db.inventory_repo import call_hybrid_search_rpc
from app.domain.inventory import to_matched_product_dict
from app.rag.embeddings import embed_query
from app.rag.filters import extract_query_filters


class RetrievalError(RuntimeError):
    """Error saat mengeksekusi hybrid search di Supabase."""


def _search_and_filter(
    query: str,
    query_embedding: list[float],
    dataset_type: str | None,
    size: str | None,
    top_k: int,
    threshold: float,
) -> list[dict[str, Any]]:
    try:
        rows = call_hybrid_search_rpc(
            query_text=query,
            query_embedding=query_embedding,
            dataset_type=dataset_type,
            size=size,
            match_count=top_k,
        )
    except RuntimeError:
        # Biarkan pesan kredensial Supabase belum dikonfigurasi tetap jelas
        raise
    except Exception as exc:
        raise RetrievalError(f"Gagal memanggil RPC hybrid_search_inventory: {exc}") from exc

    normalized = [to_matched_product_dict(r) for r in rows]
    return [r for r in normalized if r["score"] >= threshold]


def retrieve_inventory(
    query: str,
    top_k: int | None = None,
    min_score: float | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Jalankan hybrid search ke Supabase dengan 2-tahap relaksasi filter bila terlalu ketat."""
    rag_cfg = get_settings().rag
    effective_top_k = rag_cfg.top_k if top_k is None else int(top_k)
    threshold = rag_cfg.min_score if min_score is None else float(min_score)

    filters = extract_query_filters(query)
    query_embedding = embed_query(query)

    valid = _search_and_filter(
        query=query,
        query_embedding=query_embedding,
        dataset_type=filters["dataset_type"],
        size=filters["size"],
        top_k=effective_top_k,
        threshold=threshold,
    )

    # Retry 1: jika filter ukuran spesifik terlalu ketat, lepas filter_size
    if not valid and filters["size"] is not None:
        valid = _search_and_filter(
            query=query,
            query_embedding=query_embedding,
            dataset_type=filters["dataset_type"],
            size=None,
            top_k=effective_top_k,
            threshold=threshold,
        )
        filters["size_fallback"] = True

    # Retry 2: jika filter dataset_type masih terlalu ketat, lepas filter_dataset_type
    if not valid and filters["dataset_type"] is not None:
        valid = _search_and_filter(
            query=query,
            query_embedding=query_embedding,
            dataset_type=None,
            size=None,
            top_k=effective_top_k,
            threshold=threshold,
        )
        filters["dataset_fallback"] = True

    return valid, filters
