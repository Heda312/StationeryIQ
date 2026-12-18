# Ketergantungan Antar Peran — StationeryIQ

> Dokumen koordinasi untuk pekerjaan yang **melibatkan lebih dari satu path** (*Data Science*, *GenAI*, dan *Full Stack*).  
> Detail kontrak endpoint & skema aktif tersedia di [`CONTRACT.md`](CONTRACT.md). Status terakhir diperbarui: **18 Desember 2026**.

## 1. Status Titik Sambung Lintas Path

| Path Penerima | Deliverable / Integrasi | Butuh Dari | Status Saat Ini | Catatan / Aksi Tersisa |
| :--- | :--- | :--- | :--- | :--- |
| **FSD** | Kontrak JSON katalog & kartu produk (`matched_products`) | DS & GenAI | **Selesai** | Struktur 15 field + `score` sudah final di `backend/app/schemas.py` dan dirender di `frontend/app.js` |
| **FSD** | Endpoint `/api/v1/chat` terhubung Dual-Intent RAG | GenAI | **Selesai** | `POST /api/v1/chat` memanggil `run_chat_pipeline()` secara async; non-streaming JSON |
| **FSD** | Koneksi produksi VPS (`https://capstone.rilah.site`) ke DB & Ollama | DS & GenAI | **Menunggu `.env`** | VPS live (mode mock sementara); butuh `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, & URL tunnel `OLLAMA_BASE_URL` |
| **FSD** | Lampiran format data di User Manual (`docs/USER_MANUAL.md`) | DS | **Menunggu materi DS** | Slot lampiran sudah disiapkan di §7 `docs/USER_MANUAL.md`; menunggu Data Dictionary & SOP update stok (`TSK-DS-08`) |
| **DS** | Evaluasi kesesuaian tampilan stok di UI vs database | FSD | **Siap diuji** | Kartu produk menampilkan angka stok Toko/Gudang/Rumah/Total persis dari API tanpa pembulatan |
| **GenAI** | Logging percakapan (`rag_chat_logs`) untuk evaluasi & prompt tuning | FSD & DS | **Selesai** | `backend/app/database.py` menyimpan query, filter, `retrieved_variant_ids`, `latency_ms`, dan `is_fallback` |

## 2. Kontrak Aktif (Ringkas)

- **Prefix API Resmi:** `/api/v1/*` (`health`, `chat`, `chat/history`, `categories`, `products`, `products/low-stock`).
- **Database Produksi (Supabase `public`):** `products`, `product_variants`, `inventory_stocks`, `rag_chat_logs`, dan RPC `hybrid_search_inventory`.
- **Deployment Produksi:** Single VPS Ubuntu (`Caddy + systemd`) di **https://capstone.rilah.site** dengan pola *same-origin* (`frontend/config.js` otomatis menggunakan path relatif `""` di produksi dan `http://127.0.0.1:8000` di lokal).

## 3. Checklist Kesiapan Menuju Live Demo & UAT (20 Des 2026)

- [x] Kontrak endpoint `/api/v1/*` dan payload `ChatResponse` final
- [x] Frontend UI responsif (desktop/tablet/HP), kartu produk, panel stok menipis, & validasi input selesai
- [x] Suite test E2E (47 tests), `ruff`, & `node --check` hijau di CI
- [x] Server produksi live di `https://capstone.rilah.site` (HTTPS otomatis)
- [ ] Kredensial Supabase live & URL tunnel Ollama diisi di `/var/www/stationeryiq/backend/.env` VPS
- [ ] DS mengonfirmasi katalog 100+ SKU & embedding 1024-dim live + menyerahkan Data Dictionary untuk lampiran User Manual
- [ ] Pelaksanaan UAT & Live Demo bersama pemilik Toko Anugerah (`docs/UAT_CHECKLIST.md`)

## 4. Aturan Koordinasi

- Perubahan format JSON API atau skema tabel database **wajib** diinformasikan ke PIC terkait sebelum di-commit.
- Wilayah kerja utama: skema & kualitas data = **DS** (Hasya, Intan), pipeline RAG & prompt = **GenAI** (Ghally, Wahyu), antarmuka web, API, pengujian E2E, & deployment = **FSD** (Rafi, Rizki).
