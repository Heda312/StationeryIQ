# StationeryIQ — Retail Copilot Chatbot & Inventory Admin (Toko Anugerah)

Asisten chatbot berbasis **Retrieval-Augmented Generation (RAG)** dan dashboard manajemen inventaris untuk toko alat tulis kantor (ATK) serta seragam sekolah **Toko Anugerah**. Dirancang agar pemilik toko, kasir, dan staf non-teknis dapat mengecek **stok, harga, lokasi penyimpanan, serta mengelola inventaris** menggunakan bahasa sehari-hari maupun antarmuka admin modern.

| Informasi Proyek | Detail |
| :--- | :--- |
| **Live Production URL** | https://stationeryiq.heda.my.id/ |
| **Periode MVP** | 20 November – 20 Desember 2026 (4 minggu) |
| **Target Akhir** | Live Demo & UAT bersama pemilik toko (20 Desember 2026) |
| **Komposisi Tim** | 6 anggota dalam 3 jalur (*Data Scientist*, *GenAI Engineer*, *Full Stack Developer*) |

---

## Daftar Isi

1. [Fitur Utama](#fitur-utama)
2. [Multi-Session Anonim (Tanpa Akun)](#multi-session-anonim-tanpa-akun)
3. [Arsitektur & Tech Stack](#arsitektur--tech-stack)
4. [Struktur Repositori](#struktur-repositori)
5. [Menjalankan di Local Dev](#menjalankan-di-local-dev)
6. [Deploy dengan Docker di Linux](#deploy-dengan-docker-di-linux)
7. [Konfigurasi Environment & Model](#konfigurasi-environment--model)
8. [Referensi Endpoint API](#referensi-endpoint-api)
9. [Desain Antarmuka (UI)](#desain-antarmuka-ui)
10. [Dokumentasi Lanjutan](#dokumentasi-lanjutan)
11. [Alur Kerja Git & Kontribusi](#alur-kerja-git--kontribusi)

---

## Fitur Utama

- **Dual-Intent RAG & Safe Chatbot CRUD**: Memilah otomatis pertanyaan pengguna ke jalur **`inventory`** (pengecekan stok/harga/ukuran ketat & anti-halusinasi), **`inventory_crud`** (usulan tambah/ubah/hapus stok via chat dengan kartu konfirmasi wajib server-side), atau **`general`** (sapaan, bantuan operasional kasir, & *Soft-RAG*).
- **Manajemen Inventaris 3 Lokasi**: Dashboard KPI, grafik Chart.js, CRUD lengkap, penyesuaian cepat stok Toko/Gudang/Rumah, daftar *Stok Menipis & Habis*, serta impor/ekspor massal CSV & Excel (`.xlsx`).
- **Multi-Session Anonim (Tanpa Akun)**: Bisa digunakan oleh banyak pengguna/perangkat/tester secara bersamaan tanpa login/registrasi; riwayat chat, rotasi sesi 15 request, pratinjau impor, dan konfirmasi CRUD chatbot terisolasi ketat per browser.
- **Proteksi PIN Admin Opsional**: Kunci sesi tulis/CRUD dengan PIN (PBKDF2-HMAC-SHA256, brute-force lockout, timeout dapat diatur dari UI, token independen per sesi).
- **Hybrid Search Inventaris**: Menggabungkan pencarian semantik (`pgvector`), *Full-Text Search* (`tsvector`), toleransi salah ketik (`pg_trgm`), dan sinonim kategori dengan penarikan stok *live* dari 3 lokasi (Toko, Gudang, Rumah).
- **Dual-Mode AI Provider (Local/Tunnel Ollama & Cloud BYOK)**: Mendukung **Ollama** lokal/host/tunnel maupun *Cloud API* OpenAI-compatible, dengan fallback deterministik dari DB jika LLM gagal/timeout.
- **All-in-One Docker & Graceful Mock Fallback**: Satu image Docker menyajikan Frontend + Backend dalam 1 origin (nol masalah CORS), dan otomatis jatuh ke mode `mock` bila kredensial Supabase belum diisi.

---

## Multi-Session Anonim (Tanpa Akun)

Aplikasi tetap **bebas akun / tanpa registrasi**, namun aman dipakai bersamaan oleh banyak sesi di tahap testing maupun produksi:

| Komponen | Perilaku Saat Banyak Sesi Aktif Bersamaan |
| :--- | :--- |
| **Identitas Sesi Browser** | Setiap browser/perangkat/incognito otomatis mendapat `client_id` acak (`X-Client-Id` & cookie `stationeryiq_client_id`). Tersedia tombol **Ganti Sesi** di panel *Riwayat* untuk memulai sesi terisolasi baru dalam 1 klik. |
| **Riwayat & Sesi Chat** | Seluruh `session_id` chat dinamespace sebagai `<client_id>.<chat_id>`. Daftar *Riwayat* (`/api/v1/chat/sessions`) hanya menampilkan milik sesi tersebut; akses lintas sesi ke `/api/v1/chat/history` ditolak (`403`). Auto-rotasi 15 chat tetap mempertahankan kepemilikan `client_id`. |
| **Pending CRUD & Impor CSV/Excel** | Usulan CRUD chatbot (`/chat/actions/{id}/confirm|cancel`) dan batch pratinjau impor (`/products/import/commit`) terikat ke `client_id` pembuatnya sehingga sesi lain tidak dapat mengeksekusi atau membatalkannya (`403`). |
| **Data Inventaris Toko** | Data stok barang di Supabase (atau store mock thread-safe) tetap terpusat sebagai *single source of truth* toko, dengan *auto-sync* otomatis saat pengguna kembali ke tab browser. |
| **PIN Admin & Rate Limiter** | Setiap sesi yang membuka PIN mendapat token independen (mengunci sesi A tidak memengaruhi sesi B). Rate limiter memisahkan kuota per `(IP, client_id)` sehingga banyak perangkat di 1 Wi-Fi/NAT yang sama tidak saling memblokir. |

---

## Arsitektur & Tech Stack

```mermaid
flowchart LR
    B1["Browser / Perangkat A (X-Client-Id A)"] <-->|"HTTP/HTTPS Same-Origin"| APP["Docker Container: StationeryIQ (FastAPI + Static UI :8002)"]
    B2["Browser / Perangkat B (X-Client-Id B)"] <-->|"HTTP/HTTPS Same-Origin"| APP
    APP <--> RAG["Dual-Intent RAG & Safe CRUD"]
    RAG <--> DB[("Supabase PostgreSQL (pgvector + FTS + pg_trgm)")]
    RAG <--> AI["AI Provider (Ollama Lokal/Host/Tunnel atau Cloud BYOK)"]
    APP <--> VOL[("Docker Volume /app/data (admin_pin.json)")]
```

| Layer | Teknologi | Keterangan |
| :--- | :--- | :--- |
| **Backend API** | Python 3.11+, FastAPI, Pydantic | Arsitektur *flat modular*, router async `/api/v1/*`, Swagger UI di `/docs`, dan penyajian UI statis same-origin |
| **Database & Vector** | Supabase (PostgreSQL + `pgvector` + `pg_trgm`) | Katalog relasional, stok *live* 3 lokasi, *hybrid search* RPC, & audit log chat terisolasi per `client_id` |
| **RAG & AI Client** | OpenAI Python SDK, HTTPX | Mendukung **Ollama** lokal/host/tunnel (`qwen3-embedding:0.6b`, `Qwen3.5-0.8B:latest`) & **Cloud BYOK** OpenAI-compatible |
| **Frontend** | HTML5, Tailwind CSS, Chart.js, Vanilla JS | Tanpa *build step*, auto-detect API lokal vs Docker/produksi (`config.js`), Light/Dark mode, & isolasi sesi otomatis |
| **Kualitas & Deploy** | Pytest (68 tests), Ruff, Docker & Docker Compose | Container non-root siap Linux (`Dockerfile` + `docker-compose.yml`), healthcheck bawaan, live di https://stationeryiq.heda.my.id/ |

---

## Struktur Repositori

```text
StationeryIQ/
├── backend/                          # FastAPI Backend (Clean Layered Package)
│   ├── app/
│   │   ├── config.py                 # Pusat konfigurasi 1 pintu (mode local/api, model, tuning RAG)
│   │   ├── sessions.py               # Isolasi sesi anonim tanpa akun (X-Client-Id & session namespace)
│   │   ├── auth.py                   # Proteksi PIN Admin opsional (PBKDF2, timeout sesi, revokasi)
│   │   ├── domain.py                 # Aturan status stok, format Rupiah, & normalisasi teks
│   │   ├── schemas.py                # Kontrak data Pydantic (request/response OpenAPI)
│   │   ├── database.py               # Koneksi Supabase, fallback mock thread-safe, & chat log
│   │   ├── inventory_service.py      # CRUD 3 tabel, auto-embedding, ekspor/impor CSV & Excel
│   │   ├── routes.py                 # Definisi endpoint resmi (/api/v1/*)
│   │   ├── main.py                   # App factory FastAPI, CORS, rate limiter, & static UI serving
│   │   └── rag/                      # Modul Dual-Intent RAG & Safe Chatbot CRUD
│   ├── scripts/
│   │   └── ingest_inventory.py       # Script offline ingest CSV inventaris -> Supabase pgvector
│   ├── sql/
│   │   └── hybrid_search.sql         # Patch index, migrasi vector(1024), & RPC hybrid_search_inventory
│   ├── tests/                        # Unit, integration, multi-session, & E2E test suite (68 tests)
│   ├── main.py                       # Thin ASGI entrypoint (`uvicorn main:app`)
│   ├── .env.example                  # Template variabel environment (default aman mode mock)
│   ├── pyproject.toml                # Konfigurasi Ruff & Pytest
│   └── requirements.txt              # Daftar dependensi Python (sumber tunggal local & Docker)
├── frontend/                         # Aplikasi web Dashboard & Chat UI statis (tanpa build step)
│   ├── index.html                    # Dashboard KPI, Manajemen Inventory, & AI Sidekick
│   ├── styles.css                    # Styling responsif & Light/Dark mode
│   ├── config.js                     # Auto-detect URL backend (dev terpisah :8000 vs same-origin Docker/VPS)
│   └── app.js                        # Logika dashboard, CRUD, PIN, chat, & isolasi sesi X-Client-Id
├── deploy/vps/                       # Template alternatif VPS non-Docker (Caddy + systemd)
├── db/                               # Referensi skema & seed awal
├── docs/                             # Dokumentasi teknis, deployment, UAT, & buku panduan pengguna
├── Dockerfile                        # Image Linux all-in-one (Backend API + Frontend UI + Healthcheck)
├── docker-compose.yml                # Orkestrasi 1-perintah untuk Linux server (volume + host Ollama)
├── .dockerignore                     # Filter build Docker agar aman & ringan (mengecualikan .env & venv)
└── README.md                         # Dokumentasi utama repositori ini
```

---

## Menjalankan di Local Dev

### Prasyarat

- **Python 3.11+** (diuji pada Python 3.11 & 3.13)
- *(Opsional)* **Ollama** lokal atau URL tunnel Ollama jika menggunakan mode AI `local`
- *(Opsional)* Proyek **Supabase** jika ingin terhubung ke database nyata (otomatis jatuh ke mode `mock` bila kosong)

### 1. Setup & Jalankan Server (All-in-One di Port `8000`)

FastAPI otomatis menyajikan antarmuka web (`frontend/`) pada origin yang sama, sehingga cukup menjalankan **1 terminal**:

**Windows (PowerShell):**
```powershell
python -m venv env
env\Scripts\activate
pip install -r backend/requirements.txt

copy backend\.env.example backend\.env
cd backend
uvicorn main:app --reload
```

**Linux / macOS:**
```bash
python3 -m venv env
source env/bin/activate
pip install -r backend/requirements.txt

cp backend/.env.example backend/.env
cd backend
uvicorn main:app --reload
```

- Aplikasi Web (UI + API): `http://127.0.0.1:8000`
- Dokumentasi interaktif (Swagger UI): `http://127.0.0.1:8000/docs`
- Healthcheck: `http://127.0.0.1:8000/health`

> **Opsi Dev Frontend Terpisah:** Jika Anda ingin menjalankan server statis terpisah (mis. Live Server / `python -m http.server 5500` di folder `frontend/`), `frontend/config.js` tetap otomatis mendeteksi port `5500`/`5173`/`4173`/`3000` dan mengarahkan request API ke `http://127.0.0.1:8000`.

### 2. Menjalankan Pengujian & Linter

Dari dalam direktori `backend/` (dengan *virtualenv* aktif):

```bash
pytest -q          # Menjalankan 68 unit, integration, multi-session, & E2E test
ruff check .       # Memeriksa kualitas & format kode Python
```

Dan dari root proyek untuk pemeriksaan sintaks JavaScript:

```bash
node --check frontend/app.js
node --check frontend/config.js
```

---

## Deploy dengan Docker di Linux

Image Docker StationeryIQ dikemas **all-in-one** (Backend FastAPI + Frontend statis same-origin, berjalan sebagai user non-root `appuser` dengan `HEALTHCHECK` bawaan dan volume persisten `/app/data`).

### Prasyarat Server Linux

- **Docker Engine** (`docker`) & plugin **Docker Compose v2** (`docker compose`)
- Port `8002` (atau port kustom via `APP_PORT`) tersedia di server Linux

### 1. Siapkan Repositori & File Environment

```bash
git clone <url-repo-anda> StationeryIQ
cd StationeryIQ

cp backend/.env.example backend/.env
chmod 600 backend/.env
nano backend/.env
```

Minimal konfigurasi yang perlu diperhatikan di `backend/.env`:
- **Mode Testing / Demo Cepat:** Biarkan `SUPABASE_URL` & `SUPABASE_SERVICE_ROLE_KEY` kosong (otomatis jalan di mode `mock` dengan data contoh).
- **Mode Produksi:** Isi `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, serta `BYOK_BASE_URL` + `BYOK_API_KEY` untuk LLM.
- **Embedding Ollama Otomatis:** `docker-compose.yml` sudah menyertakan container `ollama` privat + `ollama-init` yang **otomatis mengunduh `qwen3-embedding:0.6b` (~640 MB, jalan di CPU biasa)** ke volume `ollama_data` tanpa perlu install Ollama manual di server Linux! *(Jika ingin memakai Ollama host/tunnel lain, jalankan dengan `DOCKER_OLLAMA_BASE_URL=http://host.docker.internal:11434/v1`.)*
- **Disarankan di Produksi:** Isi `AUTH_SECRET_KEY` dengan string acak panjang (mis. `openssl rand -hex 32`) agar token sesi PIN tetap valid meskipun container di-restart.

### 2A. Cara 1 (Direkomendasikan): Docker Compose (Sudah Termasuk Ollama Embedding)

Build image dan jalankan seluruh stack (`stationeryiq` + `ollama` + auto-pull `qwen3-embedding:0.6b`):

```bash
docker compose up -d --build
```

Pantau proses unduh model embedding pertama kali (sekitar 15–60 detik, selanjutnya tersimpan di volume `ollama_data`):

```bash
docker compose logs -f ollama-init
```

Untuk mengganti port host (misal ke port `8080`):

```bash
APP_PORT=8080 docker compose up -d --build
```

Perintah operasional harian:

```bash
docker compose ps                  # Cek status container & healthcheck (healthy)
docker compose logs -f             # Pantau log secara real-time
docker compose restart             # Restart container
docker compose down                # Hentikan container (data volume /app/data tetap aman)
```

Update aplikasi setelah `git pull`:

```bash
git pull --ff-only
docker compose up -d --build
```

### 2B. Cara 2: Build & Run `Dockerfile` Secara Langsung

Jika ingin membangun dan menjalankan langsung memakai `docker build` tanpa Compose:

```bash
docker build -t stationeryiq:latest .

docker run -d \
  --name stationeryiq \
  --restart unless-stopped \
  -p 8002:8002 \
  --env-file backend/.env \
  -v stationeryiq_data:/app/data \
  --add-host=host.docker.internal:host-gateway \
  stationeryiq:latest
```

### 3. Verifikasi Pasca-Deploy

```bash
curl -s http://127.0.0.1:8002/health
```

Pastikan mengembalikan `{"status":"ok","db":"supabase",...}` (atau `"db":"mock"`), lalu buka `http://<IP-SERVER-LINUX>:8002` di browser (atau arahkan Cloudflare Tunnel ke `http://127.0.0.1:8002`).

> **Tips Multi-Session Testing:** Buka URL yang sama dari 2 browser berbeda (atau 1 jendela normal + 1 jendela Incognito), atau klik **Riwayat -> Ganti Sesi** untuk menguji isolasi percakapan antar sesi tanpa membuat akun.

> **Tips Domain & HTTPS di Linux:** Jika ingin memakai domain HTTPS via Cloudflare Tunnel, Caddy, atau Nginx, cukup arahkan target ke `http://127.0.0.1:8002`. Lihat panduan lengkap di [`docs/DEPLOY.md`](docs/DEPLOY.md).

---

## Konfigurasi Environment & Model

Backend menerapkan prinsip **Konfigurasi 1 Pintu** agar pengelolaan *secret* dan pengaturan model tidak tumpang-tindih:

1. **Kredensial, Endpoint, & Runtime (`backend/.env` / Docker env)** — Hanya menyimpan kunci rahasia, URL endpoint, CORS, dan keamanan:
   - `SUPABASE_URL` & `SUPABASE_SERVICE_ROLE_KEY`: Kredensial database Supabase (hanya di sisi server, **jangan pernah** diekspos ke frontend).
   - `OLLAMA_BASE_URL`: Endpoint Ollama lokal (`http://127.0.0.1:11434/v1`), host Docker (`http://host.docker.internal:11434/v1`), atau URL tunnel (`https://<tunnel>/v1`).
   - `BYOK_BASE_URL` & `BYOK_API_KEY`: Endpoint & API key provider OpenAI-compatible (bila mode `"api"` aktif).
   - `ALLOWED_ORIGINS`: Daftar origin frontend yang diizinkan CORS (dipisahkan koma, tanpa slash akhir).
   - `ADMIN_PIN` & `AUTH_SECRET_KEY`: Proteksi PIN opsional & secret signing token sesi admin.
   - `LOCAL_LLM_MAX_CONCURRENCY`: Batas antrean paralel ke Ollama lokal (default `1`; Cloud API selalu paralel penuh).
2. **Mode Provider, Nama Model, & Parameter RAG (`backend/app/config.py`)** — Diatur langsung di konstanta awal `config.py`:
   - Pilihan mode `local` vs `api` (`DEFAULT_EMBEDDING_PROVIDER = "local"`, `DEFAULT_LLM_PROVIDER = "api"`).
   - Nama model embedding & LLM, dimensi vektor (`1024`), `top_k` (`5`), `min_score` (`0.35`), batas histori percakapan (`6` turn), auto-rotasi sesi (`15` request), dan default timeout sesi PIN admin (`600` detik / 10 menit).

> **Catatan Mode Mock:** `backend/.env.example` membiarkan kredensial Supabase kosong sehingga menyalin file ini langsung menjalankan mode `mock` dengan aman untuk pengembangan, demo, dan pengujian CI/CD. Cek mode aktif kapan saja melalui `GET /api/v1/health`.

---

## Referensi Endpoint API

Seluruh endpoint utama berada di bawah prefix `/api/v1` (ditambah alias `/health`). Frontend otomatis menyertakan header `X-Client-Id` untuk isolasi sesi anonim dan `X-Admin-Token` saat PIN aktif.

| Method | Endpoint | Deskripsi |
| :--- | :--- | :--- |
| `GET` | `/api/v1/health` *(alias: `/health`)* | Mengecek status server, mode database (`supabase`/`mock`), provider/model AI, status PIN, & missing embeddings |
| `POST` | `/api/v1/chat` | Mengirim pesan ke pipeline Dual-Intent RAG & Safe CRUD (otomatis terikat ke `X-Client-Id`) |
| `GET` | `/api/v1/chat/sessions` | Daftar riwayat sesi percakapan milik `X-Client-Id` aktif |
| `GET` | `/api/v1/chat/history` | Riwayat percakapan untuk `session_id` tertentu (terproteksi kepemilikan `X-Client-Id`) |
| `POST` | `/api/v1/chat/actions/{action_id}/confirm` | Konfirmasi & eksekusi usulan CRUD dari chatbot (wajib PIN bila aktif + cek kepemilikan sesi) |
| `POST` | `/api/v1/chat/actions/{action_id}/cancel` | Batalkan usulan CRUD dari chatbot (cek kepemilikan sesi) |
| `GET` | `/api/v1/categories` | Daftar seluruh kategori produk |
| `GET` | `/api/v1/products` | Cari & filter katalog produk (`q`, `category`, `dataset_type`, `stock_status`, `limit`) |
| `GET` | `/api/v1/products/low-stock` | Daftar varian produk berstatus `HABIS` atau `MENIPIS` |
| `POST/PUT/PATCH/DELETE` | `/api/v1/products*` | Tambah, ubah, sesuaikan stok 3 lokasi, & hapus varian inventaris |
| `GET/POST` | `/api/v1/products/export`, `/import/*`, `/sync-embeddings` | Ekspor/impor 2-tahap CSV/Excel (terisolasi per `X-Client-Id`) & sinkronisasi vektor embedding |
| `GET/POST/PUT` | `/api/v1/auth/*` | Status PIN, unlock/lock token independen per sesi, ganti PIN, & pengaturan timeout sesi |
| `GET/POST` | `/api/v1/llm/config`, `/api/v1/llm/models` | Ringkasan profil LLM default server (tanpa API key) & daftar model tersedia dari Ollama/BYOK |

Contoh payload lengkap dan panduan integrasi tersedia di **[`docs/FRONTEND_INTEGRATION.md`](docs/FRONTEND_INTEGRATION.md)**.

---

## Desain Antarmuka (UI)

Desain antarmuka mengusung tampilan bersih dan ramah pengguna non-teknis (responsif desktop, tablet, dan HP dengan dukungan Light & Dark mode):

| Tampilan Desktop | Tampilan Mobile |
| :---: | :---: |
| ![Antarmuka Live Desktop](docs/design/ui-desktop.png) | ![Antarmuka Live Mobile](docs/design/ui-mobile.png) |

---

## Dokumentasi Lanjutan

| Dokumen | Isi & Tujuan |
| :--- | :--- |
| [`docs/DEPLOY.md`](docs/DEPLOY.md) | Panduan deployment Docker di Linux, VPS (`Caddy + systemd`), & rencana cadangan lokal |
| [`docs/USER_MANUAL.md`](docs/USER_MANUAL.md) | Buku panduan penggunaan untuk pemilik toko & kasir (siap ekspor PDF) |
| [`docs/UAT_CHECKLIST.md`](docs/UAT_CHECKLIST.md) | Lembar skenario uji, berita acara UAT 20 Des, & changelog perbaikan bug |
| [`docs/FRONTEND_INTEGRATION.md`](docs/FRONTEND_INTEGRATION.md) | Panduan lengkap integrasi Frontend ke Backend API |
| [`docs/CONTRACT.md`](docs/CONTRACT.md) | Kontrak data & endpoint `/api/v1/*` antar jalur (FSD, DS, GenAI) |
| [`docs/ERD.md`](docs/ERD.md) | Skema relasi database produksi (`products`, `product_variants`, `inventory_stocks`, `rag_chat_logs`) |
| [`docs/rag_tech_stack_agent_docs.md`](docs/rag_tech_stack_agent_docs.md) | Spesifikasi teknis Dual-Intent RAG, hybrid search, dan modul backend |
| [`docs/README.md`](docs/README.md) | Ringkasan ketergantungan lintas peran (Data Science, GenAI, Full Stack) |

---

## Alur Kerja Git & Kontribusi

1. **Sinkronisasi Cabang Utama**: Selalu jalankan `git pull --ff-only` sebelum membuat commit baru dan melakukan `git push origin main`.
2. **Gunakan Branch/PR Bila Perlu**: Untuk perubahan arsitektur besar atau berisiko, buat branch terpisah dan ajukan Pull Request untuk di-*review*.
3. **Jaga Kualitas Kode**: Pastikan `ruff check .`, `pytest -q`, dan `node --check frontend/app.js frontend/config.js` lulus lokal sebelum *push*.
4. **Format Pesan Commit**: Gunakan pola *Conventional Commits* yang ringkas, misalnya `feat(docker): siapkan deployment linux all-in-one`.
5. **Kontrak Antar-Jalur**: Perubahan pada format JSON API atau skema tabel inventaris wajib disepakati bersama PIC *Data Science*, *GenAI*, dan *Full Stack* (lihat [`docs/CONTRACT.md`](docs/CONTRACT.md)).
