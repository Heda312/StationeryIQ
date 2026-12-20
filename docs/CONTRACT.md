# Kontrak Antar-Path — StationeryIQ

> Dokumen kesepakatan **FSD ↔ DS ↔ GenAI**.  
> **Status:** **Aktif (v1 — `/api/v1/*`)**, disinkronkan dengan kode aktual di `backend/app/` untuk mode **Lokal (`http://127.0.0.1:8002` / LAN Wi-Fi)** maupun **VPS sewa (`https://<domain-atau-ip-vps>`)**.  
> Detail payload lengkap, tipe TypeScript, dan contoh *fetch* tersedia di [`docs/FRONTEND_INTEGRATION.md`](FRONTEND_INTEGRATION.md).

---

## A. Kontrak Database & Katalog (FSD ↔ DS)

Backend membaca & menulis 4 tabel utama di Supabase (schema `public`) melalui `SUPABASE_SERVICE_ROLE_KEY` (hanya di sisi server):

1. **`products`**: `product_id`, `dataset_type` (`ATK` | `SERAGAM`), `category`, `base_name`, `category_synonyms` (`text[]`)
2. **`product_variants`**: `variant_id`, `product_id`, `brand_or_name`, `variant_value`, `variant_type` (`variant_name` | `size`), `price`, `search_document`, `fts` (`tsvector`), `embedding` (`vector(1024)`), `min_stock`
3. **`inventory_stocks`**: `id`, `variant_id`, `stock_source` (`stock_store` | `stock_inv` | `stock_home`), `quantity` *(UNIQUE `variant_id, stock_source`)*
4. **`rag_chat_logs`**: `id`, `session_id` *(dinamespace `<client_id>.<chat_id>` untuk isolasi multi-sesi anonim)*, `user_query`, `extracted_filters` (`jsonb`), `retrieved_variant_ids` (`text[]`), `bot_reply`, `model_name`, `latency_ms`, `is_fallback`, `created_at`

### Atribut Wajib Kartu & Baris Produk (UI & API)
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
- **Akurasi stok:** Status (`HABIS`, `MENIPIS`, `TERSEDIA`) dihitung deterministik di `backend/app/domain.py`. Frontend menampilkan angka persis dari API tanpa pembulatan.
- **Sinkronisasi embedding:** Setiap penambahan/perubahan produk lewat dashboard CRUD, impor CSV/Excel, atau konfirmasi chat otomatis menyinkronkan embedding (`POST /api/v1/products/sync-embeddings` tersedia bila ada yang tertunda).

---

## B. Kontrak RAG, Safe CRUD, & Multi-Sesi (FSD ↔ GenAI)

- **Cara integrasi:** Modul Python internal asinkron (`backend/app/rag/pipeline.py` → `run_chat_pipeline`) dipanggil langsung oleh router FastAPI `POST /api/v1/chat`.
- **3 Jalur Intent (`backend/app/rag/intent.py`):**
  - `inventory`: cek stok/harga/ukuran ketat anti-halusinasi + kartu `matched_products`.
  - `inventory_crud`: usulan tambah/ubah/penyesuaian stok/hapus produk via chat yang **tidak langsung menulis DB**, melainkan mengembalikan objek `pending_action` (kartu konfirmasi server-side).
  - `general`: sapaan, bantuan operasional kasir, & *Soft-RAG* rekomendasi.
- **Isolasi Multi-Sesi Anonim (`X-Client-Id` / cookie `stationeryiq_client_id`):**
  - Setiap browser memiliki `client_id` acak unik. Seluruh `session_id`, pending CRUD action, dan batch pratinjau impor CSV/Excel terikat ke `client_id` pembuatnya (`403` untuk akses lintas sesi).
  - **Auto-rotasi chat:** Sesi chat otomatis berotasi setiap **15 request** (`DEFAULT_MAX_SESSION_REQUESTS = 15`) agar konteks & penggunaan token tetap efisien.
- **Keamanan Operasi Tulis (`X-Admin-Token`):**
  - Saat PIN Admin aktif (`ADMIN_PIN` diset atau diatur di store `admin_pin.json` PBKDF2-SHA256), seluruh endpoint tulis (CRUD, impor, sync embedding, konfirmasi CRUD chat, ganti PIN, pengaturan timeout) wajib menyertakan token sesi valid (default timeout 10 menit, dapat diatur 1–120 menit).
- **Fallback & Guardrail:**
  - Input kosong / `< 2` karakter alfanumerik → ditolak di klien & backend (`is_fallback: true`).
  - Produk tidak ditemukan → berhenti sebelum LLM (`is_fallback: true`).
  - LLM gagal/timeout → fallback deterministik langsung dari data katalog DB (`build_db_fallback_answer`).

---

## C. Referensi Endpoint Resmi (`/api/v1/*`)

| Method | Endpoint | Auth PIN | Fungsi |
| :--- | :--- | :---: | :--- |
| `GET` | `/api/v1/health` *(alias: `/health`)* | Tidak | Status server, DB (`supabase`/`mock`), provider/model AI, `pin_required`, & `missing_embeddings` |
| `GET` | `/api/v1/auth/status` | Tidak | Status kunci PIN, sisa waktu token, & durasi timeout sesi |
| `POST` | `/api/v1/auth/unlock`, `/auth/lock` | Tidak | Buka/tutup token sesi PIN independen per browser |
| `POST` | `/api/v1/auth/change-pin` | Ya | Ganti PIN admin (disimpan sebagai hash PBKDF2-SHA256) |
| `PUT` | `/api/v1/auth/settings` | Ya | Ubah timeout sesi admin (1–120 menit) |
| `GET` | `/api/v1/llm/config` | Tidak | Ringkasan konfigurasi LLM default server (tanpa mengekspos API key) |
| `POST` | `/api/v1/llm/models` | Tidak | Ambil daftar model tersedia dari endpoint Ollama atau BYOK |
| `POST` | `/api/v1/chat` | Tidak | Dual-Intent RAG & proposal `inventory_crud` (`pending_action`) |
| `GET` | `/api/v1/chat/sessions` | Tidak | Daftar sesi chat milik `X-Client-Id` aktif |
| `GET` | `/api/v1/chat/history` | Tidak | Riwayat chat per `session_id` (cek kepemilikan `X-Client-Id`) |
| `POST` | `/api/v1/chat/actions/{action_id}/confirm` | Ya | Eksekusi usulan CRUD chatbot (wajib cek kepemilikan sesi) |
| `POST` | `/api/v1/chat/actions/{action_id}/cancel` | Tidak | Batalkan usulan CRUD chatbot (cek kepemilikan sesi) |
| `GET` | `/api/v1/categories` | Tidak | Daftar kategori produk unik |
| `GET` | `/api/v1/products` | Tidak | Katalog produk (`q`, `category`, `dataset_type`, `stock_status`, `limit`) |
| `GET` | `/api/v1/products/low-stock` | Tidak | Daftar varian `HABIS` & `MENIPIS` |
| `GET` | `/api/v1/products/export` | Tidak | Ekspor katalog ke CSV/Excel (`.xlsx`) dengan proteksi *formula injection* |
| `GET` | `/api/v1/products/import/template` | Tidak | Unduh template impor CSV/Excel |
| `POST` | `/api/v1/products/import/preview` | Ya | Validasi & pratinjau file impor (maks 5 MB, terikat `X-Client-Id`) |
| `POST` | `/api/v1/products/import/commit` | Ya | Simpan batch hasil pratinjau impor ke DB |
| `POST` | `/api/v1/products/sync-embeddings` | Ya | Sinkronisasi vektor embedding untuk varian yang belum ter-embed |
| `POST` | `/api/v1/products` | Ya | Tambah barang/varian baru |
| `PUT` | `/api/v1/products/{variant_id}` | Ya | Perbarui detail barang/harga/stok/min_stock |
| `PATCH` | `/api/v1/products/{variant_id}/stock` | Ya | Penyesuaian cepat stok (`delta` atau `set`) di 3 lokasi |
| `DELETE` | `/api/v1/products/{variant_id}` | Ya | Hapus varian inventaris |

---

## D. Status Kesiapan Produksi (19 Des 2026)

| Poin | Jalur | Status |
| :--- | :--- | :--- |
| Kontrak endpoint `/api/v1/*`, CRUD, Auth PIN, & Multi-Sesi | FSD & GenAI | Selesai |
| Mode lokal PC kasir (1-klik Windows + LAN Wi-Fi) & kesiapan VPS (`Dockerfile` / `deploy/vps/`) | FSD | Siap (`supabase`, `missing_embeddings: 0`, `pin_required: true`) |
| Data Dictionary pelengkap UAT (skema aktif: `backend/sql/hybrid_search.sql`) | DS | Disarankan / pelengkap UAT |
| UAT & Live Demo bersama pemilik Toko Anugerah | Seluruh Tim | Dijadwalkan 20 Des 2026 |
