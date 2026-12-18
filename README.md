# StationeryIQ — Retail Copilot Chatbot (Toko Anugerah)

Asisten chatbot berbasis **Retrieval-Augmented Generation (RAG)** untuk toko alat tulis kantor (ATK) dan seragam sekolah **Toko Anugerah**. Dirancang agar pemilik toko, kasir, dan staf non-teknis dapat mengecek **stok, harga, lokasi penyimpanan, serta ukuran/varian produk** menggunakan bahasa sehari-hari.

| Informasi Proyek | Detail |
| :--- | :--- |
| **Live Production URL** | https://capstone.rilah.site |
| **Periode MVP** | 20 November – 20 Desember 2026 (4 minggu) |
| **Target Akhir** | Live Demo & UAT bersama pemilik toko (20 Desember 2026) |
| **Komposisi Tim** | 6 anggota dalam 3 jalur (*Data Scientist*, *GenAI Engineer*, *Full Stack Developer*) |

---

## Daftar Isi

1. [Fitur Utama](#fitur-utama)
2. [Arsitektur & Tech Stack](#arsitektur--tech-stack)
3. [Struktur Repositori](#struktur-repositori)
4. [Panduan Memulai Cepat (Local Dev)](#panduan-memulai-cepat-local-dev)
5. [Konfigurasi Environment & Model](#konfigurasi-environment--model)
6. [Referensi Endpoint API](#referensi-endpoint-api)
7. [Desain Antarmuka (UI)](#desain-antarmuka-ui)
8. [Dokumentasi Lanjutan](#dokumentasi-lanjutan)
9. [Alur Kerja Git & Kontribusi](#alur-kerja-git--kontribusi)

---

## Fitur Utama

- **Dual-Intent RAG Pipeline**: Memilah otomatis pertanyaan pengguna ke jalur **`inventory`** (pengecekan stok/harga/ukuran ketat & anti-halusinasi) atau **`general`** (sapaan, bantuan operasional kasir, & *Soft-RAG* rekomendasi produk).
- **Hybrid Search Inventaris**: Menggabungkan pencarian semantik (`pgvector`), *Full-Text Search* (`tsvector`), toleransi salah ketik (`pg_trgm`), dan sinonim kategori dengan penarikan stok *live* dari 3 lokasi (Toko, Gudang, Rumah).
- **Antarmuka Chat Responsif & Kartu Produk**: Menyajikan balasan Markdown aman, kartu produk terstruktur (`matched_products` dengan rincian stok Toko/Gudang/Rumah & badge `TERSEDIA`/`MENIPIS`/`HABIS`), panel cepat *Stok Perlu Perhatian*, tombol `Chat Baru`, validasi input klien, *loading lock*, serta tata letak responsif desktop, tablet, dan HP yang memenuhi kontras WCAG AA.
- **Dual-Mode AI Provider (Local/Tunnel Ollama & BYOK)**: Mendukung model lokal via **Ollama** (termasuk Ollama lewat tunnel) maupun *Cloud API* kompatibel OpenAI (*Bring Your Own Key*), lengkap dengan antrean 1-per-1 (`Semaphore`) dan fallback deterministik dari DB jika LLM gagal/timeout.
- **Graceful Mock Fallback**: Backend tetap dapat dijalankan untuk kebutuhan pengembangan UI dan pengujian CI/CD menggunakan data *mock* meskipun kredensial Supabase belum diisi.

---

## Arsitektur & Tech Stack

```mermaid
flowchart LR
    FE["Web Client (Chat UI Frontend)"] <-->|"Same-Origin HTTPS /api/v1"| PROXY["Caddy Reverse Proxy (VPS)"]
    PROXY <-->|"127.0.0.1:8002"| API["FastAPI Backend (systemd Uvicorn)"]
    API <--> RAG["Dual-Intent RAG (Intent, Retriever, Prompt)"]
    RAG <--> DB[("Supabase PostgreSQL (pgvector + FTS + pg_trgm)")]
    RAG <--> AI["AI Provider (Ollama Lokal/Tunnel atau Cloud BYOK)"]
```

| Layer | Teknologi | Keterangan |
| :--- | :--- | :--- |
| **Backend API** | Python 3.11+, FastAPI, Pydantic | Arsitektur *flat modular*, router async `/api/v1/*`, Swagger UI otomatis di `/docs` |
| **Database & Vector** | Supabase (PostgreSQL + `pgvector` + `pg_trgm`) | Penyimpanan katalog relasional, stok *live* multi-lokasi, *hybrid search* RPC, & audit log chat |
| **RAG & AI Client** | OpenAI Python SDK, HTTPX | Mendukung **Ollama** lokal/tunnel (`qwen3-embedding:0.6b`, `Qwen3.5-0.8B:latest`) & endpoint **BYOK** OpenAI-compatible |
| **Frontend** | HTML5, CSS3, Vanilla JS | *Chat UI* ringan tanpa *build step*, auto-detect API lokal vs produksi (`config.js`), kartu produk, & responsif 3 breakpoint |
| **Desain UI/UX** | Montserrat & Roboto | Warna identitas biru muda (`#38BDF8`) & biru tua (`#0369A1`, WCAG AA), Bahasa Indonesia ramah pengguna non-teknis |
| **Kualitas & Deploy** | Pytest (47 tests), Ruff, GitHub Actions, VPS Ubuntu (`Caddy + systemd`) | CI lint + test + syntax check di setiap push, live di https://capstone.rilah.site |

---

## Struktur Repositori

```text
StationeryIQ/
├── backend/                          # FastAPI Backend (Clean Layered Package)
│   ├── app/
│   │   ├── config.py                 # Pusat konfigurasi 1 pintu (mode local/api, model, tuning RAG)
│   │   ├── domain.py                 # Aturan status stok, format Rupiah, & normalisasi teks
│   │   ├── schemas.py                # Kontrak data Pydantic (request/response OpenAPI)
│   │   ├── database.py               # Koneksi Supabase, fallback mock, query katalog & chat log
│   │   ├── routes.py                 # Definisi endpoint resmi (/api/v1/*)
│   │   ├── main.py                   # App factory FastAPI, middleware CORS, & alias /health
│   │   └── rag/                      # Modul Dual-Intent RAG (clients, intent, retriever, prompts, pipeline)
│   ├── scripts/
│   │   └── ingest_inventory.py       # Script offline ingest CSV inventaris -> Supabase pgvector
│   ├── sql/
│   │   └── hybrid_search.sql         # Patch index, migrasi vector(1024), & fungsi RPC hybrid_search_inventory
│   ├── tests/                        # Unit, integration, & E2E edge-case test suite (pytest: 47 tests)
│   ├── main.py                       # Thin ASGI entrypoint (`uvicorn main:app`)
│   ├── .env.example                  # Template variabel environment (default aman mode mock)
│   ├── pyproject.toml                # Konfigurasi Ruff & Pytest
│   └── requirements.txt              # Daftar dependensi Python
├── frontend/                         # Aplikasi web Chat UI statis (tanpa build step)
│   ├── index.html                    # Halaman utama antarmuka chat, kategori, & stok menipis
│   ├── styles.css                    # Styling responsif 3 breakpoint & WCAG AA
│   ├── config.js                     # Auto-detect URL backend (lokal :8000 vs produksi same-origin)
│   └── app.js                        # Logika chat, kartu produk, validasi input, loading lock, & Markdown aman
├── deploy/vps/                       # Template produksi VPS Ubuntu (Caddy + systemd)
│   ├── Caddyfile.example             # Konfigurasi HTTPS otomatis, static frontend, & reverse proxy /api/*
│   └── stationeryiq.service          # Unit systemd Uvicorn (127.0.0.1:8002, batas RAM 384M)
├── db/                               # Referensi skema & seed awal (M1 / rencana pasca-MVP)
├── docs/                             # Pusat dokumentasi teknis, deployment, UAT, & panduan pengguna
│   ├── USER_MANUAL.md                # Buku panduan pengguna untuk pemilik & kasir Toko Anugerah
│   ├── UAT_CHECKLIST.md              # Skenario UAT 20 Des, berita acara, & changelog perbaikan bug
│   ├── DEPLOY.md                     # Panduan deploy VPS Ubuntu (Caddy + systemd) & rencana cadangan lokal
│   ├── FRONTEND_INTEGRATION.md       # Panduan lengkap integrasi Frontend <-> Backend API
│   ├── CONTRACT.md                   # Kontrak data & endpoint aktif lintas path (FSD, DS, GenAI)
│   ├── ERD.md                        # Diagram relasi entitas database produksi & catatan skema awal
│   ├── rag_tech_stack_agent_docs.md  # Spesifikasi teknis Dual-Intent RAG & arsitektur backend
│   ├── BOARD.md                      # Snapshot papan tugas Kanban proyek
│   ├── README.md                     # Ketergantungan lintas peran (DS, GenAI, FSD)
│   └── design/                       # Tangkapan layar UI live (desktop & mobile)
├── .github/workflows/ci.yml          # Pipeline CI otomatis (Ruff + Pytest + Node syntax check)
├── Dockerfile & .dockerignore        # Opsi build container opsional
└── README.md                         # Dokumentasi utama repositori ini
```

---

## Panduan Memulai Cepat (Local Dev)

### Prasyarat

- **Python 3.11+** (diuji pada Python 3.13 & 3.14)
- *(Opsional)* **Ollama** lokal atau URL tunnel Ollama jika menggunakan mode AI `local`
- *(Opsional)* Proyek **Supabase** jika ingin terhubung ke database nyata (otomatis jatuh ke mode `mock` bila kosong)

### 1. Menjalankan Backend API

Buat satu *virtual environment* di root proyek, pasang dependensi, lalu jalankan server FastAPI:

**Windows (PowerShell / CMD):**
```powershell
python -m venv env
env\Scripts\activate
pip install -r backend/requirements.txt

cd backend
copy .env.example .env
uvicorn main:app --reload
```

**Linux / macOS:**
```bash
python3 -m venv env
source env/bin/activate
pip install -r backend/requirements.txt

cd backend
cp .env.example .env
uvicorn main:app --reload
```

- Server berjalan di: `http://127.0.0.1:8000`
- Dokumentasi interaktif (Swagger UI): `http://127.0.0.1:8000/docs`

### 2. Menjalankan Frontend

Buka terminal baru dan jalankan server statis pada folder `frontend/`:

```bash
cd frontend
python -m http.server 5500
```

Buka `http://127.0.0.1:5500` di browser. `frontend/config.js` otomatis mendeteksi `localhost`/`127.0.0.1` dan mengarahkan request API ke `http://127.0.0.1:8000` (sementara di domain produksi menggunakan path relatif *same-origin* `""`).

### 3. Menjalankan Pengujian & Linter

Dari dalam direktori `backend/` (dengan *virtualenv* aktif):

```bash
pytest -q          # Menjalankan 47 unit, integration, & E2E test
ruff check .       # Memeriksa kualitas & format kode Python
```

Dan dari root proyek untuk pemeriksaan sintaks JavaScript:

```bash
node --check frontend/app.js
node --check frontend/config.js
```

---

## Konfigurasi Environment & Model

Backend menerapkan prinsip **Konfigurasi 1 Pintu** agar pengelolaan *secret* dan pengaturan model tidak tumpang-tindih:

1. **Kredensial & URL (`backend/.env`)** — Hanya menyimpan kunci rahasia, URL endpoint, dan daftar domain CORS:
   - `SUPABASE_URL` & `SUPABASE_SERVICE_ROLE_KEY`: Kredensial database Supabase (hanya di sisi server, **jangan pernah** diekspos ke frontend).
   - `OLLAMA_BASE_URL`: Endpoint Ollama lokal (`http://127.0.0.1:11434/v1`) atau URL tunnel Ollama tim (`https://<tunnel>/v1`).
   - `BYOK_BASE_URL` & `BYOK_API_KEY`: Endpoint & API key provider OpenAI-compatible (bila mode `"api"` aktif).
   - `ALLOWED_ORIGINS`: Daftar origin frontend yang diizinkan oleh CORS (dipisahkan koma, tanpa slash akhir).
2. **Mode Provider, Nama Model, & Parameter RAG (`backend/app/config.py`)** — Diatur langsung di konstanta awal `config.py`:
   - Pilihan mode `local` vs `api` (`DEFAULT_EMBEDDING_PROVIDER`, `DEFAULT_LLM_PROVIDER`).
   - Nama model embedding & LLM, dimensi vektor (`1024`), `top_k` (`5`), `min_score` (`0.35`), dan batas histori percakapan (`6` turn).

> **Catatan Mode Mock:** `backend/.env.example` membiarkan kredensial Supabase kosong sehingga menyalin file ini langsung menjalankan mode `mock` dengan aman untuk endpoint katalog (`/categories`, `/products`, `/products/low-stock`). Cek mode aktif kapan saja melalui `GET /api/v1/health` (`"db": "supabase"` atau `"db": "mock"`).

---

## Referensi Endpoint API

Seluruh endpoint utama berada di bawah prefix `/api/v1` (ditambah alias `/health` untuk healthcheck server):

| Method | Endpoint | Deskripsi |
| :--- | :--- | :--- |
| `GET` | `/api/v1/health` *(alias: `/health`)* | Mengecek status server, mode database (`supabase`/`mock`), serta provider & model AI aktif |
| `POST` | `/api/v1/chat` | Mengirim pesan ke pipeline Dual-Intent RAG; mengembalikan balasan Markdown, `matched_products`, & metadata |
| `GET` | `/api/v1/chat/history` | Mengambil riwayat percakapan berdasarkan parameter query `session_id` dan `limit` |
| `GET` | `/api/v1/categories` | Mengambil daftar seluruh kategori produk yang tersedia |
| `GET` | `/api/v1/products` | Mencari & memfilter katalog produk (`q`, `category`, `dataset_type`=`ATK`\|`SERAGAM`, `limit`) |
| `GET` | `/api/v1/products/low-stock` | Mengambil daftar varian produk dengan status stok `HABIS` atau `MENIPIS` |

Contoh payload lengkap, kontrak TypeScript, manajemen `session_id`, dan panduan penanganan error tersedia di **[`docs/FRONTEND_INTEGRATION.md`](docs/FRONTEND_INTEGRATION.md)**.

---

## Desain Antarmuka (UI)

Desain antarmuka mengusung tampilan bersih dan ramah pengguna non-teknis, telah disesuaikan dengan versi *live* di **https://capstone.rilah.site** (lulus kontras WCAG AA serta responsif desktop, tablet, dan HP):

| Tampilan Desktop | Tampilan Mobile |
| :---: | :---: |
| ![Antarmuka Live Desktop](docs/design/ui-desktop.png) | ![Antarmuka Live Mobile](docs/design/ui-mobile.png) |

- **Warna Utama:** `#38BDF8` (Biru Muda) & `#0369A1` (Biru Tua untuk kontras teks putih WCAG AA)
- **Tipografi:** `Montserrat` (Heading) & `Roboto` (Body)
- **Gaya Bahasa:** Bahasa Indonesia sehari-hari yang sopan, ringkas, dan jelas

---

## Dokumentasi Lanjutan

| Dokumen | Isi & Tujuan |
| :--- | :--- |
| [`docs/USER_MANUAL.md`](docs/USER_MANUAL.md) | Buku panduan penggunaan untuk pemilik toko & kasir (siap ekspor PDF) |
| [`docs/UAT_CHECKLIST.md`](docs/UAT_CHECKLIST.md) | Lembar skenario uji, berita acara UAT 20 Des, & changelog perbaikan bug |
| [`docs/DEPLOY.md`](docs/DEPLOY.md) | Panduan deployment VPS Ubuntu (`Caddy + systemd`, https://capstone.rilah.site) & rencana cadangan lokal |
| [`docs/FRONTEND_INTEGRATION.md`](docs/FRONTEND_INTEGRATION.md) | Panduan lengkap integrasi Frontend ke Backend API (TypeScript types, fetch wrapper, UI hook) |
| [`docs/CONTRACT.md`](docs/CONTRACT.md) | Kontrak data & endpoint `/api/v1/*` antar jalur (FSD, DS, GenAI) |
| [`docs/ERD.md`](docs/ERD.md) | Skema relasi database produksi (`products`, `product_variants`, `inventory_stocks`, `rag_chat_logs`) |
| [`docs/rag_tech_stack_agent_docs.md`](docs/rag_tech_stack_agent_docs.md) | Spesifikasi teknis Dual-Intent RAG, hybrid search, dan modul backend |
| [`docs/BOARD.md`](docs/BOARD.md) | Snapshot papan pelacakan tugas (Kanban) proyek |
| [`docs/README.md`](docs/README.md) | Ringkasan ketergantungan lintas peran (Data Science, GenAI, Full Stack) |

---

## Alur Kerja Git & Kontribusi

1. **Sinkronisasi Cabang Utama**: Commit langsung ke `main` diperbolehkan untuk iterasi cepat MVP. Selalu jalankan `git pull --ff-only` sebelum membuat commit baru dan melakukan `git push origin main`.
2. **Gunakan Branch/PR Bila Perlu**: Untuk perubahan arsitektur besar atau berisiko, buat branch terpisah dan ajukan Pull Request untuk di-*review*.
3. **Jaga Kualitas CI**: GitHub Actions otomatis menjalankan *linting* (`ruff`), pengujian (`pytest`), dan cek sintaks JS (`node --check`) setiap ada *push* ke `main`. Pastikan ketiganya lulus lokal sebelum *push*.
4. **Format Pesan Commit**: Gunakan pola *Conventional Commits* yang ringkas, misalnya:
   - `feat(rag): tambah relaksasi filter ukuran seragam`
   - `fix(api): tangani timeout koneksi supabase`
   - `docs(readme): rapikan struktur dokumentasi proyek`
5. **Kontrak Antar-Jalur**: Perubahan pada format JSON API atau skema tabel inventaris wajib disepakati bersama PIC *Data Science*, *GenAI*, dan *Full Stack* (lihat [`docs/CONTRACT.md`](docs/CONTRACT.md)).
