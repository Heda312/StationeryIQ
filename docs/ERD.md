# ERD — StationeryIQ (Toko Anugerah)

Dokumen ini menggambarkan struktur database aktif yang digunakan oleh backend FastAPI (`backend/app/database.py`, `backend/app/inventory_service.py`), skrip ingest (`backend/scripts/ingest_inventory.py`), dan fungsi RPC *hybrid search* (`backend/sql/hybrid_search.sql`) pada **Supabase (PostgreSQL + `pgvector` + `pg_trgm`)**.

---

## 1. Skema Produksi Aktif (Schema `public`)

- `products` menyimpan master produk (`ATK` atau `SERAGAM`), kategori, dan array sinonim pencarian (`category_synonyms`).
- `product_variants` menyimpan varian/ukuran, harga, dokumen pencarian (`search_document`), vektor FTS (`fts`), embedding 1024-dimensi (`embedding`), dan batas stok minimum (`min_stock`).
- `inventory_stocks` menyimpan stok *live* terpisah per lokasi (`stock_store`, `stock_inv`, `stock_home`) dengan constraint unik `(variant_id, stock_source)` — angka stok tidak pernah di-embed agar selalu akurat *real-time*.
- `rag_chat_logs` berdiri independen (tanpa FK) sebagai audit log interaksi chatbot & sumber memori 6 turn terakhir. Kolom `session_id` otomatis dinamespace `<client_id>.<chat_id>` untuk isolasi multi-sesi anonim tanpa perubahan skema tabel.

```mermaid
erDiagram
    products ||--o{ product_variants : "product_id"
    product_variants ||--o{ inventory_stocks : "variant_id"

    products {
        text product_id PK
        text dataset_type "ATK | SERAGAM"
        text category
        text base_name
        text_array category_synonyms
    }

    product_variants {
        text variant_id PK
        text product_id FK
        text brand_or_name
        text variant_value "ukuran atau nama varian"
        text variant_type "size | variant_name"
        numeric price
        text search_document
        tsvector fts
        vector_1024 embedding
        integer min_stock
    }

    inventory_stocks {
        bigint id PK
        text variant_id FK
        text stock_source "stock_store | stock_inv | stock_home"
        integer quantity
        timestamptz updated_at
    }

    rag_chat_logs {
        bigint id PK
        text session_id "format <client_id>.<chat_id>"
        text user_query
        jsonb extracted_filters
        text_array retrieved_variant_ids
        text bot_reply
        text model_name
        integer latency_ms
        boolean is_fallback
        timestamptz created_at
    }
```

### Penyimpanan Keamanan Lokal (Non-DB)
- `admin_pin.json` *(gitignored; di Docker disimpan pada volume `/app/data/admin_pin.json`)*: menyimpan hash PIN hasil ganti-PIN (`PBKDF2-HMAC-SHA256`, 310.000 iterasi, salted) dan konfigurasi timeout sesi CRUD (`session_ttl_minutes`). Tidak pernah menyimpan PIN plaintext maupun masuk ke Git.

### Fungsi RPC Pendukung
- `public.hybrid_search_inventory(query_text, query_embedding, filter_dataset_type, filter_size, match_count)` (lihat [`backend/sql/hybrid_search.sql`](../backend/sql/hybrid_search.sql)): menggabungkan skor semantik (`55%`), FTS Indonesia (`20%`), trigram typo (`15%`), dan sinonim kategori (`10%`), sekaligus mengagregasi stok *live* (`stock_store`, `stock_inv`, `stock_home`, `total_stock`).

---

## 2. Catatan Skema Awal (`db/schema.sql`)

Folder [`db/schema.sql`](../db/schema.sql) dan [`db/seed.sql`](../db/seed.sql) berisi rancangan relasional awal M1 (termasuk rancangan tabel transaksi `pengguna`, `pesanan`, dan `item_pesanan`). Aplikasi aktif saat ini (termasuk modul Dashboard Admin & CRUD inventaris) berjalan sepenuhnya di atas 4 tabel produksi pada Bagian 1 di atas.
