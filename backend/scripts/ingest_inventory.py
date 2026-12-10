"""
StationeryIQ — Offline Ingestion Script (ATK + Seragam -> Supabase PostgreSQL)
Embedding provider & kredensial Supabase dibaca langsung dari pusat konfigurasi `app.core.config`
dan memakai modul `app.rag.embeddings` (Dual-Mode: Local Ollama / Cloud API OpenAI-compatible).

Cara pakai (dari folder backend/):
1. pip install -r requirements.txt
2. Pastikan backend/.env berisi:
     SUPABASE_URL=https://<project-ref>.supabase.co
     SUPABASE_SERVICE_ROLE_KEY=<service-role-secret-key>
     EMBEDDING_PROVIDER=local          # atau 'api' (Cloud API OpenAI-compatible)
     LOCAL_EMBEDDING_MODEL=qwen3-embedding:0.6b
3. Pastikan Ollama sedang berjalan (`ollama serve`) jika EMBEDDING_PROVIDER=local.
4. Uji lokal tanpa kirim ke DB:
     python scripts/ingest_inventory.py --atk atk_cleaned.csv --seragam seragam_cleaned.csv --dry-run
5. Jalankan ingest ke Supabase:
     python scripts/ingest_inventory.py --atk atk_cleaned.csv --seragam seragam_cleaned.csv
"""

from __future__ import annotations

import argparse
import ast
import sys
import time
from pathlib import Path
from typing import Any

# Pastikan package `app` selalu dapat di-import dari working directory mana pun
BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import pandas as pd
from supabase import Client, create_client

from app.core.config import EmbeddingEndpointConfig, get_settings
from app.rag.embeddings import embed_query, embed_texts

SERAGAM_SYNONYMS: dict[str, list[str]] = {
    "Baju": ["kemeja", "baju sekolah", "seragam atasan", "atasan sekolah"],
    "Celana": ["celana sekolah", "seragam bawahan", "bawahan sekolah"],
    "Rok": ["rok sekolah", "seragam bawahan", "bawahan sekolah"],
}


def parse_synonyms(raw: Any) -> list[str]:
    if raw is None or (isinstance(raw, float) and pd.isna(raw)):
        return []
    if isinstance(raw, list):
        return [str(x).strip() for x in raw if str(x).strip()]
    text = str(raw).strip()
    if not text:
        return []
    try:
        parsed = ast.literal_eval(text)
        if isinstance(parsed, list):
            return [str(x).strip() for x in parsed if str(x).strip()]
    except (ValueError, SyntaxError):
        pass
    return [s.strip() for s in text.split(",") if s.strip()]


def to_int(val: Any) -> int:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return 0
    return max(0, round(float(val)))


def build_records(
    atk_path: Path, seragam_path: Path
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    atk_df = pd.read_csv(atk_path)
    ser_df = pd.read_csv(seragam_path)

    products_map: dict[str, dict[str, Any]] = {}
    variants: list[dict[str, Any]] = []
    stocks: list[dict[str, Any]] = []

    # 1. Proses ATK
    atk_brands_by_pid = (
        atk_df.groupby("product_id")["product_name"]
        .apply(lambda s: sorted({str(x).strip() for x in s if pd.notna(x)}))
        .to_dict()
    )

    for _, row in atk_df.iterrows():
        pid = str(row["product_id"]).strip()
        vid = str(row["variant_id"]).strip()
        category = str(row["category"]).strip()
        brand = str(row["product_name"]).strip()
        vname = str(row["variant_name"]).strip()
        price = round(float(row["price"]), 2)
        synonyms = parse_synonyms(row.get("category_synonyms"))

        if pid not in products_map:
            brands = atk_brands_by_pid.get(pid, [brand])
            base_name = f"{category} ({', '.join(brands)})"
            products_map[pid] = {
                "product_id": pid,
                "dataset_type": "ATK",
                "category": category,
                "base_name": base_name,
                "category_synonyms": synonyms,
            }

        syn_str = ", ".join(synonyms)
        search_doc = f"{category} {brand} {vname} | kategori: {category}"
        if syn_str:
            search_doc += f" | sinonim: {syn_str}"

        variants.append(
            {
                "variant_id": vid,
                "product_id": pid,
                "brand_or_name": brand,
                "variant_value": vname,
                "variant_type": "variant_name",
                "price": price,
                "search_document": search_doc,
            }
        )

        stocks.append(
            {
                "variant_id": vid,
                "stock_source": "stock_store",
                "quantity": to_int(row["stock_store"]),
            }
        )
        stocks.append(
            {
                "variant_id": vid,
                "stock_source": "stock_inv",
                "quantity": to_int(row["stock_inv"]),
            }
        )

    # 2. Proses SERAGAM
    for _, row in ser_df.iterrows():
        pid = str(row["product_id"]).strip()
        vid = str(row["variant_id"]).strip()
        category = str(row["category"]).strip()
        pname = str(row["product_name"]).strip()
        size = str(row["size"]).strip()
        price = round(float(row["price"]), 2)
        synonyms = SERAGAM_SYNONYMS.get(category, ["seragam sekolah"])

        if pid not in products_map:
            products_map[pid] = {
                "product_id": pid,
                "dataset_type": "SERAGAM",
                "category": category,
                "base_name": pname,
                "category_synonyms": synonyms,
            }

        syn_str = ", ".join(synonyms)
        search_doc = (
            f"{pname} ukuran {size} | kategori: {category} seragam sekolah"
            f" | sinonim: {syn_str}"
        )

        variants.append(
            {
                "variant_id": vid,
                "product_id": pid,
                "brand_or_name": pname,
                "variant_value": size,
                "variant_type": "size",
                "price": price,
                "search_document": search_doc,
            }
        )

        stocks.append(
            {
                "variant_id": vid,
                "stock_source": "stock_store",
                "quantity": to_int(row["stock_store"]),
            }
        )
        stocks.append(
            {
                "variant_id": vid,
                "stock_source": "stock_home",
                "quantity": to_int(row["stock_home"]),
            }
        )

    return list(products_map.values()), variants, stocks


def generate_embeddings(
    variants: list[dict[str, Any]],
    cfg: EmbeddingEndpointConfig,
    batch_size: int = 32,
) -> None:
    """Menghasilkan vektor embedding via endpoint aktif (Local Ollama atau Cloud API)."""
    total = len(variants)
    print(
        f"[Embed] Provider={cfg.provider} | Model={cfg.model} | "
        f"Dim={cfg.dimensions} | BaseURL={cfg.base_url}"
    )

    t0 = time.perf_counter()
    for start in range(0, total, batch_size):
        chunk = variants[start : start + batch_size]
        docs = [v["search_document"] for v in chunk]
        vectors = embed_texts(docs, cfg=cfg)
        for variant, vec in zip(chunk, vectors):
            variant["embedding"] = [round(float(x), 6) for x in vec]
        done = min(start + batch_size, total)
        print(f"  -> embed: {done}/{total} varian")

    elapsed = time.perf_counter() - t0
    print(
        f"[Embed] Selesai embed {total} varian ({cfg.dimensions}-dim) dalam {elapsed:.2f}s."
    )


def upsert_in_batches(
    supabase: Client,
    table: str,
    rows: list[dict[str, Any]],
    on_conflict: str,
    batch_size: int = 100,
) -> None:
    total = len(rows)
    for start in range(0, total, batch_size):
        chunk = rows[start : start + batch_size]
        supabase.table(table).upsert(chunk, on_conflict=on_conflict).execute()
        done = min(start + batch_size, total)
        print(f"  -> {table}: {done}/{total} baris di-upsert")


def run_smoke_test(supabase: Client, cfg: EmbeddingEndpointConfig) -> None:
    """Uji cepat RPC hybrid_search_inventory langsung setelah ingest selesai."""
    print("\n[Verify] Menjalankan uji coba RPC hybrid_search_inventory...")
    test_query = "baju pramuka pendek ukuran 10"
    q_vec = embed_query(test_query, cfg=cfg)

    res = supabase.rpc(
        "hybrid_search_inventory",
        {
            "query_text": test_query,
            "query_embedding": q_vec,
            "filter_dataset_type": "SERAGAM",
            "filter_size": "10",
            "match_count": 3,
        },
    ).execute()

    rows = res.data or []
    print(f"[Verify] Query: '{test_query}' -> {len(rows)} hasil:")
    for r in rows:
        print(
            f"  - {r['variant_id']} | {r['brand_or_name']} (ukuran/varian: {r['variant_value']}) "
            f"| Rp{int(r['price']):,} | toko={r['stock_store']}, gudang={r['stock_inv']}, "
            f"rumah={r['stock_home']}, total={r['total_stock']} "
            f"| score={r['score']:.4f} (sem={r['semantic_score']:.3f})"
        )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Ingest atk_cleaned.csv dan seragam_cleaned.csv ke Supabase (pgvector + FTS)."
    )
    parser.add_argument(
        "--atk",
        type=Path,
        default=Path("atk_cleaned.csv"),
        help="Path ke atk_cleaned.csv",
    )
    parser.add_argument(
        "--seragam",
        type=Path,
        default=Path("seragam_cleaned.csv"),
        help="Path ke seragam_cleaned.csv",
    )
    parser.add_argument(
        "--embed-batch-size",
        type=int,
        default=32,
        help="Jumlah teks per batch request embedding (default: 32)",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=100,
        help="Jumlah baris per batch upsert ke Supabase (default: 100)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Hanya validasi CSV + embed tanpa kirim ke Supabase",
    )
    parser.add_argument(
        "--skip-verify",
        action="store_true",
        help="Lewati smoke test RPC setelah ingest",
    )
    args = parser.parse_args()

    settings = get_settings()
    embed_cfg = settings.embedding.active

    if not args.atk.exists() or not args.seragam.exists():
        print(f"[Error] File CSV tidak ditemukan: {args.atk} atau {args.seragam}", file=sys.stderr)
        sys.exit(1)

    products, variants, stocks = build_records(args.atk, args.seragam)
    print(
        f"[Parse] Siap ingest: {len(products)} products, "
        f"{len(variants)} product_variants, {len(stocks)} inventory_stocks."
    )

    generate_embeddings(variants, cfg=embed_cfg, batch_size=max(1, args.embed_batch_size))

    if args.dry_run:
        print("\n[Dry-Run] Contoh 2 search_document:")
        print("  ATK    :", variants[0]["search_document"])
        print("  SERAGAM:", variants[-1]["search_document"])
        print("[Dry-Run] Selesai tanpa menulis ke Supabase.")
        return

    if not settings.supabase.is_configured:
        print(
            "[Error] Set SUPABASE_URL dan SUPABASE_SERVICE_ROLE_KEY (atau SUPABASE_SECRET_KEY) di backend/.env.",
            file=sys.stderr,
        )
        sys.exit(1)

    supabase = create_client(settings.supabase.url, settings.supabase.key)

    print("\n[Upload] Mengirim data ke Supabase via HTTPS REST API...")
    upsert_in_batches(
        supabase, "products", products, on_conflict="product_id", batch_size=args.batch_size
    )
    upsert_in_batches(
        supabase,
        "product_variants",
        variants,
        on_conflict="variant_id",
        batch_size=args.batch_size,
    )
    upsert_in_batches(
        supabase,
        "inventory_stocks",
        stocks,
        on_conflict="variant_id,stock_source",
        batch_size=args.batch_size,
    )
    print("[Upload] Ingest selesai!")

    if not args.skip_verify:
        run_smoke_test(supabase, cfg=embed_cfg)


if __name__ == "__main__":
    main()
