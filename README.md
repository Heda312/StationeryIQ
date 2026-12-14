# StationeryIQ — Retail Copilot Chatbot (Toko Anugerah)

Chatbot untuk toko ATK dan seragam sekolah **Toko Anugerah**. Menjawab pertanyaan **stok, harga, dan ukuran/varian seragam** dalam bahasa sehari-hari, dirancang untuk pengguna non-teknis (pemilik toko, kasir, staf).

- **Durasi MVP:** 20 Nov – 20 Des 2026 (4 minggu)
- **Milestone akhir:** Live demo & UAT dengan pemilik toko, 20 Des 2026
- **Tim:** 6 orang, 3 path (Data Scientist, GenAI Engineer, Full Stack Developer)

## Arsitektur

```
Web Client (frontend)
      ⇅
API Backend (FastAPI)
      ⇅
RAG Engine (modul GenAI)
      ⇅
Database inventaris (PostgreSQL / SQLite)
```

## Tech Stack

| Bagian | Teknologi |
|---|---|
| Backend | FastAPI (Python), router async |
| Database | PostgreSQL / SQLite (skema dirancang path DS) |
| Frontend | Web app dengan chat UI (framework TBD) |
| Desain | FigCraft/Figma, font **Montserrat** & **Roboto** |
| Kolaborasi | GitHub (branch protection `main`), Kanban board, CI/CD dasar |

## Status — Minggu 1 (20–27 Nov)

Target **M1**: skeleton backend/frontend berjalan, repo + CI/CD dasar, wireframe disepakati.

| ID | PIC | Status | Tugas |
|---|---|---|---|
| TSK-FS-01 | Rafi | Berjalan | Setup repo GitHub, branching, environment, board tugas |
| TSK-FS-02 | Rizki | Berjalan | Wireframe UI chat + skeleton FastAPI & frontend |

### Desain — disetujui tim ✅

Wireframe chat UI (non-teknis, warna utama **biru muda**):

![Wireframe Chat — Desktop](docs/design/wireframe-chat-desktop.png)

- Warna utama: `#38BDF8` (biru muda)
- Font: Montserrat (heading), Roboto (body)
- Teks antarmuka: Bahasa Indonesia yang ramah

## Struktur Repo

```
.
├── backend/                        # FastAPI Backend (Flat Modular Architecture)
│   ├── app/
│   │   ├── config.py               # Pusat konfigurasi 1 pintu (.env + model/tuning)
│   │   ├── domain.py               # Aturan status stok, format Rupiah, & normalisasi
│   │   ├── schemas.py              # Pydantic request/response models (OpenAPI)
│   │   ├── database.py             # Supabase client, mock fallback, inventaris & chat log
│   │   ├── routes.py               # FastAPI router resmi (/api/v1/*)
│   │   ├── main.py                 # FastAPI app factory, CORS, & alias /health
│   │   └── rag/                    # Dual-Intent RAG (clients, intent, retriever, prompts, pipeline)
│   ├── scripts/ingest_inventory.py # Script offline ingest CSV -> Supabase pgvector
│   ├── sql/hybrid_search.sql       # Skema SQL & RPC hybrid_search_inventory
│   ├── tests/                      # Unit & integration tests (pytest)
│   ├── main.py                     # Thin ASGI entrypoint (`uvicorn main:app`)
│   ├── .env.example                # Template env (salin -> .env)
│   ├── Procfile / runtime.txt      # Start command & versi Python (PaaS)
│   ├── pyproject.toml              # Config ruff & pytest
│   └── requirements.txt
├── frontend/                       # chat UI (skeleton, tanpa build step)
│   ├── index.html
│   ├── styles.css
│   ├── config.js                   # URL backend API (atur saat produksi)
│   └── app.js
├── .github/workflows/ci.yml        # CI: lint + test
├── render.yaml                     # blueprint deploy backend (contoh)
├── docs/
│   ├── FRONTEND_INTEGRATION.md     # Panduan lengkap integrasi Frontend ke Backend API
│   ├── rag_tech_stack_agent_docs.md # Dokumentasi arsitektur RAG & spesifikasi modul
│   ├── README.md                   # Ketergantungan antar peran
│   ├── BOARD.md                    # Kanban interim
│   ├── DEPLOY.md                   # Langkah deploy (PaaS + Vercel/cPanel)
│   └── design/                     # Aset desain (wireframe, mock)
├── README.md
├── ROLE_FULLSTACK_DEVELOPER.md     # Konteks role & task FSD
└── Roadmap & Task Breakdown ...xlsx  # Roadmap & task tracker
```

## Menjalankan (dev)

Backend (gunakan satu virtualenv di root proyek `env/`):
```bash
python -m venv env && env\Scripts\activate       # Windows; pakai source env/bin/activate di Linux/macOS
pip install -r backend/requirements.txt
cd backend
cp .env.example .env                             # lalu isi SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY, BYOK_*
uvicorn main:app --reload                        # http://127.0.0.1:8000
pytest                                           # cek cepat
```

> Env Supabase **opsional**: bila kosong, endpoint katalog jatuh ke data mock (dipakai CI & dev
> tanpa kredensial). `GET /api/v1/health` (dan alias `GET /health`) melaporkan mode aktif (`supabase` / `mock`).
> Kredensial hanya hidup di server; jangan pernah dikirim ke frontend/browser.

Frontend (skeleton statis): buka `frontend/index.html` di browser, atau jalankan server statis:
```bash
cd frontend
python -m http.server 5500
```
`app.js` memanggil API sesuai `frontend/config.js` (`window.STATIONERYIQ_API`, default `http://127.0.0.1:8000`).

## Deploy

Lihat [`docs/DEPLOY.md`](docs/DEPLOY.md): backend ke PaaS (contoh Render), frontend statis ke Vercel atau cPanel, database di Supabase.

## Endpoint API & Integrasi Frontend

Lihat panduan lengkap integrasi frontend (TypeScript types, fetch client, `session_id`, & contoh payload) di [`docs/FRONTEND_INTEGRATION.md`](docs/FRONTEND_INTEGRATION.md).

**API v1 (`/api/v1/*` + alias healthcheck `GET /health`):**
- `GET /api/v1/health` — status server, DB, embedding, & LLM provider
- `POST /api/v1/chat` — kirim pertanyaan Dual-Intent RAG & terima jawaban Markdown + `matched_products`
- `GET /api/v1/chat/history` — riwayat percakapan per `session_id`
- `GET /api/v1/categories` — daftar kategori produk
- `GET /api/v1/products` — katalog stok produk (`q`, `category`, `dataset_type`, `limit`)
- `GET /api/v1/products/low-stock` — daftar varian stok `HABIS` / `MENIPIS`

## Alur Kerja Git

- **Commit langsung ke `main`** diperbolehkan (branch protection tidak aktif).
- Sebelum commit: `git pull --ff-only` lalu `git push origin main`.
- CI (lint + test) berjalan otomatis pada push ke `main`; jangan push bila CI merah.
- Commit message ringkas: `tipe(lingkup): ringkasan` (mis. `feat(fs-04): ...`).
- Branch + PR opsional untuk perubahan besar/berisiko atau saat butuh review.

## Aturan Kontribusi

- Prioritaskan task berstatus **Tinggi** dan yang dekat checkpoint milestone.
- Kontrak antar-path (format JSON katalog, payload RAG) disepakati dengan PIC Data Science & GenAI sebelum diubah — lihat [`docs/README.md`](docs/README.md).
