# StationeryIQ — Retail Copilot Chatbot (Toko Anugerah)

Asisten chatbot berbasis **Retrieval-Augmented Generation (RAG)** untuk toko alat tulis kantor (ATK) dan seragam sekolah **Toko Anugerah**. Dirancang agar pemilik toko, kasir, dan staf non-teknis dapat mengecek **stok, harga, lokasi penyimpanan, serta ukuran/varian produk** menggunakan bahasa sehari-hari.

| Informasi Proyek | Detail |
| :--- | :--- |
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
- **Dual-Mode AI Provider (Local & BYOK)**: Mendukung penuh model lokal via **Ollama** maupun *Cloud API* kompatibel OpenAI (*Bring Your Own Key*), termasuk *override* konfigurasi LLM per-*request*.
- **Graceful Mock Fallback**: Backend tetap dapat dijalankan untuk kebutuhan pengembangan UI dan pengujian CI/CD menggunakan data *mock* meskipun kredensial Supabase belum diisi.

---

## Arsitektur & Tech Stack

```mermaid
flowchart LR
    FE["Web Client (Chat UI Frontend)"] <-->|"REST JSON /api/v1"| API["FastAPI Backend (Routes & Validation)"]
    API <--> RAG["Dual-Intent RAG (Intent, Retriever, Prompt)"]
    RAG <--> DB[("Supabase PostgreSQL (pgvector + FTS + pg_trgm)")]
    RAG <--> AI["AI Provider (Local Ollama / Cloud BYOK API)"]
```

| Layer | Teknologi | Keterangan |
| :--- | :--- | :--- |
| **Backend API** | Python 3.11+, FastAPI, Pydantic | Arsitektur *flat modular*, router async `/api/v1/*`, Swagger UI otomatis di `/docs` |
| **Database & Vector** | Supabase (PostgreSQL + `pgvector` + `pg_trgm`) | Penyimpanan katalog relasional, stok *live* multi-lokasi, *hybrid search* RPC, & audit log chat |
| **RAG & AI Client** | OpenAI Python SDK, HTTPX | Mendukung **Ollama** lokal (`qwen3-embedding:0.6b`, `Qwen3.5-0.8B`) & endpoint **BYOK** OpenAI-compatible |
| **Frontend** | HTML5, CSS3, Vanilla JS | *Chat UI* ringan tanpa *build step* (siap diintegrasikan ke SPA React/Vite/Next.js) |
| **Desain UI/UX** | FigCraft / Figma | Tipografi **Montserrat** & **Roboto**, aksen biru muda (`#38BDF8`), Bahasa Indonesia ramah pengguna |
| **Kualitas & Deploy** | Pytest, Ruff, GitHub Actions | Linting & *automated test* pada setiap *push*, blueprint deploy ke Render & Vercel/cPanel |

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
│   │   └── hybrid_search.sql         # Skema DDL & fungsi RPC hybrid_search_inventory
│   ├── tests/                        # Unit & integration test suite (pytest)
│   ├── main.py                       # Thin ASGI entrypoint (`uvicorn main:app`)
│   ├── .env.example                  # Template variabel environment
│   ├── Procfile & runtime.txt        # Konfigurasi runtime deployment PaaS
│   ├── pyproject.toml                # Konfigurasi Ruff & Pytest
│   └── requirements.txt              # Daftar dependensi Python
├── frontend/                         # Aplikasi web Chat UI statis
│   ├── index.html                    # Halaman utama antarmuka chat
│   ├── styles.css                    # Styling antarmuka
│   ├── config.js                     # Konfigurasi URL endpoint backend API
│   └── app.js                        # Logika interaksi chat & pemanggilan API
├── docs/                             # Pusat dokumentasi teknis & manajemen proyek
│   ├── FRONTEND_INTEGRATION.md       # Panduan lengkap integrasi Frontend <-> Backend API
│   ├── rag_tech_stack_agent_docs.md  # Spesifikasi arsitektur Dual-Intent RAG & skema DB
│   ├── DEPLOY.md                     # Panduan deployment (Supabase, Render, Vercel/cPanel)
│   ├── BOARD.md                      # Papan tugas Kanban interim
│   ├── README.md                     # Dokumen ketergantungan antar peran (DS, GenAI, FSD)
│   └── design/                       # Aset desain & wireframe UI
├── .github/workflows/ci.yml          # Pipeline CI otomatis (Ruff lint + Pytest)
├── render.yaml                       # Blueprint deployment backend di Render
├── ROLE_FULLSTACK_DEVELOPER.md       # Rincian peran & tanggung jawab jalur Full Stack
└── README.md                         # Dokumentasi utama repositori ini
```

---

## Panduan Memulai Cepat (Local Dev)

### Prasyarat

- **Python 3.11+**
- *(Opsional)* **Ollama** jika menggunakan mode AI lokal (`DEFAULT_*_PROVIDER = "local"`)
- *(Opsional)* Proyek **Supabase** jika ingin terhubung ke database nyata (otomatis jatuh ke mode `mock` bila dikosongkan)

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

Buka `http://127.0.0.1:5500` di browser. Secara bawaan, `frontend/config.js` mengarahkan request API ke `http://127.0.0.1:8000`.

### 3. Menjalankan Pengujian & Linter

Dari dalam direktori `backend/` (dengan *virtualenv* aktif):

```bash
pytest          # Menjalankan seluruh unit & integration test
ruff check .    # Memeriksa kualitas & format kode Python
```

---

## Konfigurasi Environment & Model

Backend menerapkan prinsip **Konfigurasi 1 Pintu** agar pengelolaan *secret* dan pengaturan model tidak tumpang-tindih:

1. **Kredensial & URL (`backend/.env`)** — Hanya menyimpan kunci rahasia, URL endpoint, dan daftar domain CORS:
   - `SUPABASE_URL` & `SUPABASE_SERVICE_ROLE_KEY`: Kredensial database Supabase (hanya di sisi server, **jangan pernah** diekspos ke frontend).
   - `OLLAMA_BASE_URL`: Endpoint Ollama lokal (default `http://127.0.0.1:11434/v1`).
   - `BYOK_BASE_URL` & `BYOK_API_KEY`: Endpoint & API key provider OpenAI-compatible.
   - `ALLOWED_ORIGINS`: Daftar origin frontend yang diizinkan oleh CORS (dipisahkan koma).
2. **Mode Provider, Nama Model, & Parameter RAG (`backend/app/config.py`)** — Diatur langsung di konstanta awal `config.py`:
   - Pilihan mode `local` vs `api` (`DEFAULT_EMBEDDING_PROVIDER`, `DEFAULT_LLM_PROVIDER`).
   - Nama model embedding & LLM, dimensi vektor (`1024`), `top_k`, `min_score`, dan batas histori percakapan.

> **Catatan Mode Mock:** Jika `SUPABASE_URL` / `SUPABASE_SERVICE_ROLE_KEY` belum diisi, aplikasi tetap berjalan normal menggunakan katalog *mock*. Cek mode aktif kapan saja melalui `GET /api/v1/health` (`"db": "supabase"` atau `"db": "mock"`).

---

## Referensi Endpoint API

Seluruh endpoint utama berada di bawah prefix `/api/v1` (ditambah alias `/health` untuk pemantauan PaaS):

| Method | Endpoint | Deskripsi |
| :--- | :--- | :--- |
| `GET` | `/api/v1/health` *(alias: `/health`)* | Mengecek status server, mode database (`supabase`/`mock`), serta provider & model AI aktif |
| `POST` | `/api/v1/chat` | Mengirim pesan ke pipeline Dual-Intent RAG; mengembalikan balasan Markdown, `matched_products`, & metadata |
| `GET` | `/api/v1/chat/history` | Mengambil riwayat percakapan berdasarkan parameter query `session_id` dan `limit` |
| `GET` | `/api/v1/categories` | Mengambil daftar seluruh kategori produk yang tersedia |
| `GET` | `/api/v1/products` | Mencari & memfilter katalog produk (`q`, `category`, `dataset_type`=`ATK`\|`SERAGAM`, `limit`) |
| `GET` | `/api/v1/products/low-stock` | Mengambil daftar varian produk dengan status stok `HABIS` atau `MENIPIS` |

Contoh payload lengkap, kontrak TypeScript, manajemen `session_id`, dan komponen *client* siap pakai tersedia di **[`docs/FRONTEND_INTEGRATION.md`](docs/FRONTEND_INTEGRATION.md)**.

---

## Desain Antarmuka (UI)

Desain antarmuka mengusung tampilan bersih dan ramah pengguna non-teknis (telah disetujui tim):

![Wireframe Chat — Desktop](docs/design/wireframe-chat-desktop.png)

- **Warna Utama:** `#38BDF8` (Biru Muda)
- **Tipografi:** `Montserrat` (Heading) & `Roboto` (Body)
- **Gaya Bahasa:** Bahasa Indonesia sehari-hari yang sopan, ringkas, dan jelas

---

## Dokumentasi Lanjutan

| Dokumen | Isi & Tujuan |
| :--- | :--- |
| [`docs/FRONTEND_INTEGRATION.md`](docs/FRONTEND_INTEGRATION.md) | Panduan lengkap integrasi Frontend ke Backend API (TypeScript types, fetch wrapper, UI hook) |
| [`docs/rag_tech_stack_agent_docs.md`](docs/rag_tech_stack_agent_docs.md) | Spesifikasi teknis Dual-Intent RAG, skema tabel Supabase, dan bobot *hybrid search* |
| [`docs/DEPLOY.md`](docs/DEPLOY.md) | Langkah-langkah deployment produksi (Supabase, Render, Vercel / cPanel) |
| [`docs/README.md`](docs/README.md) | Kontrak data dan ketergantungan kerja lintas jalur (Data Science, GenAI, Full Stack) |
| [`docs/BOARD.md`](docs/BOARD.md) | Papan pelacakan tugas (Kanban interim) per milestone mingguan |
| [`ROLE_FULLSTACK_DEVELOPER.md`](ROLE_FULLSTACK_DEVELOPER.md) | Konteks peran, rincian tugas, dan deliverable jalur Full Stack Developer |

---

## Alur Kerja Git & Kontribusi

1. **Sinkronisasi Cabang Utama**: Commit langsung ke `main` diperbolehkan untuk iterasi cepat MVP. Selalu jalankan `git pull --ff-only` sebelum membuat commit baru dan melakukan `git push origin main`.
2. **Gunakan Branch/PR Bila Perlu**: Untuk perubahan arsitektur besar atau berisiko, buat branch terpisah dan ajukan Pull Request untuk di-*review*.
3. **Jaga Kualitas CI**: GitHub Actions otomatis menjalankan *linting* (`ruff`) dan pengujian (`pytest`) setiap ada *push* ke `main`. Pastikan keduanya lulus lokal sebelum *push*.
4. **Format Pesan Commit**: Gunakan pola *Conventional Commits* yang ringkas, misalnya:
   - `feat(rag): tambah relaksasi filter ukuran seragam`
   - `fix(api): tangani timeout koneksi supabase`
   - `docs(readme): rapikan struktur dokumentasi proyek`
5. **Kontrak Antar-Jalur**: Perubahan pada format JSON API atau skema tabel inventaris wajib disepakati bersama PIC *Data Science*, *GenAI*, dan *Full Stack* (lihat [`docs/README.md`](docs/README.md)).
