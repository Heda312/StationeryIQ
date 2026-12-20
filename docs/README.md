# Ketergantungan Antar Peran — StationeryIQ

> Dokumen koordinasi untuk pekerjaan yang **melibatkan lebih dari satu path** (*Data Science*, *GenAI*, dan *Full Stack*).  
> Detail kontrak endpoint & skema aktif tersedia di [`CONTRACT.md`](CONTRACT.md). Status terakhir diperbarui: **19 Desember 2026**.

## 1. Status Titik Sambung Lintas Path

| Path Penerima | Deliverable / Integrasi | Butuh Dari | Status Saat Ini | Catatan / Aksi Tersisa |
| :--- | :--- | :--- | :--- | :--- |
| **FSD** | Kontrak JSON katalog, kartu produk, & CRUD 3 tabel | DS & GenAI | **Selesai** | Aktif di `backend/app/schemas.py`, `inventory_service.py`, dan UI dashboard |
| **FSD** | Endpoint `/api/v1/chat` (Dual-Intent RAG & `inventory_crud`) | GenAI | **Selesai** | Terhubung ke `run_chat_pipeline()` dengan kartu konfirmasi `pending_action` |
| **FSD** | Deployment lokal 1-klik + kesiapan VPS & koneksi Supabase + AI provider | DS & GenAI | **Siap** | Mode lokal PC kasir (`http://127.0.0.1:8002` + LAN Wi-Fi) & paket VPS (`Dockerfile`/`docker-compose.yml` di `https://<domain-atau-ip-vps>`), `embedding`: local `qwen3-embedding:0.6b`, `llm`: api `cbai/deepseek-v4.1-flash` |
| **FSD** | Lampiran format data di User Manual (`docs/USER_MANUAL.md`) | DS | **Menunggu materi DS** | Slot lampiran sudah disiapkan di §7 `docs/USER_MANUAL.md` untuk Data Dictionary & SOP update stok (`TSK-DS-08`) |
| **DS** | Evaluasi kesesuaian tampilan stok di UI vs database | FSD | **Siap diuji** | Dashboard, KPI, tabel inventaris, & kartu chat menampilkan angka stok 3 lokasi persis dari Supabase |
| **GenAI** | Logging percakapan (`rag_chat_logs`) & multi-sesi anonim | FSD & DS | **Selesai** | `session_id` dinamespace `<client_id>.<chat_id>`, auto-rotasi 15 request, menyimpan filter, `retrieved_variant_ids`, `latency_ms`, dan `is_fallback` |

## 2. Kontrak Aktif (Ringkas)

- **Prefix API Resmi:** `/api/v1/*` (health, auth PIN, LLM switcher, RAG chat + safe CRUD action, sessions/history, categories, products CRUD, low-stock, export/import CSV & Excel, sync embeddings).
- **Database Produksi (Supabase `public`):** `products`, `product_variants`, `inventory_stocks`, `rag_chat_logs`, dan RPC `hybrid_search_inventory` (**801 varian / 24 kategori aktif**, 0 missing embeddings).
- **Deployment Produksi:** Docker Compose all-in-one (Backend + Frontend same-origin + container Ollama embedding privat) dengan opsi non-Docker (`deploy/vps/`).

## 3. Checklist Kesiapan Menuju Live Demo & UAT (20 Des 2026)

- [x] Kontrak endpoint `/api/v1/*`, CRUD inventaris, Auth PIN, & isolasi multi-sesi selesai
- [x] Dashboard KPI, grafik Chart.js, CRUD 3 tabel, impor/ekspor CSV/Excel, Light/Dark mode, & AI Sidekick selesai
- [x] Suite test (68 tests), `ruff`, & `node --check` disiapkan
- [x] Paket lokal 1-klik (`launcher/`) & Docker VPS (`https://<domain-atau-ip-vps>`) siap digunakan (`db: supabase`, `pin_required: true`, `missing_embeddings: 0`)
- [ ] Penyerahan Data Dictionary & SOP update stok dari tim DS untuk lampiran User Manual
- [ ] Pelaksanaan UAT & Live Demo bersama pemilik Toko Anugerah (`docs/UAT_CHECKLIST.md`)

## 4. Aturan Koordinasi

- Perubahan format JSON API atau skema tabel database **wajib** diinformasikan ke PIC terkait sebelum di-commit.
- Wilayah kerja utama: skema & kualitas data = **Data Science**, pipeline RAG & prompt = **GenAI Engineering**, antarmuka web, API, pengujian E2E, & deployment = **Full Stack Development**.
