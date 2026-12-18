# Kontrak Antar-Path — StationeryIQ

> Dokumen kesepakatan **FSD ↔ DS ↔ GenAI**.  
> **Status:** **Aktif (v1 — `/api/v1/*`)**, disinkronkan dengan kode aktual di `backend/app/`.  
> Detail payload lengkap, tipe TypeScript, dan contoh *fetch* tersedia di [`docs/FRONTEND_INTEGRATION.md`](FRONTEND_INTEGRATION.md).

---

## A. Kontrak Database & Katalog (FSD ↔ DS)

Backend membaca 4 tabel utama di Supabase (schema `public`) melalui `SUPABASE_SERVICE_ROLE_KEY`:

1. **`products`**: `product_id`, `dataset_type` (`ATK` | `SERAGAM`), `category`, `base_name`, `category_synonyms` (`text[]`)
2. **`product_variants`**: `variant_id`, `product_id`, `brand_or_name`, `variant_value`, `variant_type` (`variant_name` | `size`), `price`, `search_document`, `fts` (`tsvector`), `embedding` (`vector(1024)`), `min_stock`
3. **`inventory_stocks`**: `id`, `variant_id`, `stock_source` (`stock_store` | `stock_inv` | `stock_home`), `quantity` *(UNIQUE `variant_id, stock_source`)*
4. **`rag_chat_logs`**: `id`, `session_id`, `user_query`, `extracted_filters` (`jsonb`), `retrieved_variant_ids` (`text[]`), `bot_reply`, `model_name`, `latency_ms`, `is_fallback`, `created_at`

### Atribut Wajib Kartu Produk (UI & API)
Setiap item pada `/api/v1/products`, `/api/v1/products/low-stock`, dan `matched_products` pada `/api/v1/chat` menggunakan struktur terstandar:
```json
{
  "variant_id": "VAR-001",
  "product_id": "PROD-001",
  "dataset_type": "SERAGAM",
  "category": "Baju",
  "base_name": "Seragam Putih SD",
  "brand_or_name": "Seragam Putih Pendek",
  "variant_value": "M",
  "variant_type": "size",
  "price": 45000.0,
  "stock_store": 5,
  "stock_inv": 7,
  "stock_home": 0,
  "total_stock": 12,
  "min_stock": 5,
  "stock_status": "TERSEDIA"
}
```
- **Akurasi stok:** Status (`HABIS`, `MENIPIS`, `TERSEDIA`) dihitung deterministik di `backend/app/domain.py`. Frontend menampilkan angka persis dari API tanpa pembulatan atau manipulasi.
- **Catatan sinkronisasi DS:** `db/schema.sql` dan `docs/ERD.md` masih menyimpan rancangan skema awal (`produk`, `kategori`, `varian_produk`); tim DS disarankan memperbaruinya agar selaras dengan 4 tabel produksi di atas dan `backend/sql/hybrid_search.sql`.

---

## B. Kontrak RAG & Chat API (FSD ↔ GenAI)

- **Cara integrasi:** Modul Python internal asinkron (`backend/app/rag/pipeline.py` -> `run_chat_pipeline`) dipanggil langsung oleh router FastAPI `POST /api/v1/chat`.
- **Mode respons:** Non-streaming JSON (aman untuk reverse proxy Caddy/cPanel).
- **Riwayat percakapan:** Disimpan di server (`rag_chat_logs`) berdasarkan `session_id` yang dibuat & disimpan frontend di `localStorage` (maks 6 turn terakhir).
- **Format isi jawaban:** Markdown (bold, italic, bullet/numbered list) yang di-render aman dengan HTML escaping di `frontend/app.js`.
- **Fallback & Guardrail:**
  - Input kosong / `< 2` karakter alfanumerik → ditolak di klien & backend (`is_fallback: true`).
  - Produk tidak ditemukan → berhenti sebelum LLM (`is_fallback: true`).
  - LLM gagal/timeout → fallback deterministik langsung dari data katalog DB (`build_db_fallback_answer`).

---

## C. Referensi Endpoint Resmi (`/api/v1/*`)

| Method | Endpoint | Kode HTTP | Fungsi |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/health` *(alias: `/health`)* | `200` | Status server, mode DB (`supabase`/`mock`), provider & model AI aktif |
| `POST` | `/api/v1/chat` | `200`, `422` | Dual-Intent RAG chat (`inventory` & `general` + Soft-RAG) |
| `GET` | `/api/v1/chat/history` | `200`, `422`, `503` | Riwayat chat per `session_id` |
| `GET` | `/api/v1/categories` | `200`, `503` | Daftar kategori produk unik |
| `GET` | `/api/v1/products` | `200`, `422`, `503` | Katalog produk (filter `q`, `category`, `dataset_type`, `limit`) |
| `GET` | `/api/v1/products/low-stock` | `200`, `422`, `503` | Daftar varian `HABIS` & `MENIPIS` |

*(Endpoint lama `/stok`, `/kategori`, dan `/chat` stub telah dihapus.)*

---

## D. Checklist Koordinasi Menuju Live Demo (20 Des 2026)

| Poin | PIC | Status |
| :--- | :--- | :--- |
| Kontrak endpoint `/api/v1/*` & kartu produk | FSD & GenAI | Selesai |
| Integrasi UI chat, kartu produk, panel stok menipis, & validasi input | FSD | Selesai |
| Konfirmasi URL tunnel Ollama (`OLLAMA_BASE_URL`) untuk `backend/.env` VPS | GenAI | Menunggu URL tunnel |
| Sinkronisasi `db/schema.sql`, verifikasi 100+ SKU live, & Data Dictionary | DS | Menunggu konfirmasi |
| Cutover deploy final ke VPS (`https://capstone.rilah.site`, `Caddy + systemd`) | FSD | Aktif (menunggu isi `.env`) |
| UAT & Live Demo bersama pemilik Toko Anugerah | Seluruh Tim | Dijadwalkan 20 Des 2026 |
