# Retail Copilot (StationeryIQ) — RAG Tech Stack & Implementation Docs

Dokumen ini adalah spesifikasi teknis sistem **Dual-Intent RAG & Safe Chatbot CRUD** serta **Inventory Admin API** untuk **Toko Anugerah (ATK & Seragam Sekolah)** — berjalan *same-origin* di **mode lokal (`http://127.0.0.1:8002` / Wi-Fi LAN)** maupun **VPS sewa (`https://<domain-atau-ip-vps>`)**.  
**Prinsip Utama:** Arsitektur *clean modular* tanpa framework berat (skip LangChain/LlamaIndex), hemat RAM, same-origin all-in-one Docker, dan terhubung ke Supabase (`pgvector` + FTS + `pg_trgm`).

---

## 1. Tech Stack

| Layer | Teknologi | Keterangan / Alasan |
| :--- | :--- | :--- |
| **Backend API** | **Python 3.11+ & FastAPI** | Paket modular di `backend/app/`, thin entrypoint `backend/main.py`, Swagger UI di `/docs`, dan menyajikan UI statis *same-origin*. |
| **Database & Vector** | **Supabase (PostgreSQL + `pgvector` + `pg_trgm`)** | Satu DB untuk katalog relasional, stok *live* 3 lokasi, FTS (`tsvector`), trigram typo, dan embedding 1024-dim. |
| **Embedding (Query & Ingest)** | **Dual-Mode OpenAI-Compatible (`/embeddings`)**: Local/Docker **Ollama** (`qwen3-embedding:0.6b`, 1024-dim) & Cloud BYOK (`text-embedding-3-small`, 1024-dim) | Produksi aktif memakai `local` (`qwen3-embedding:0.6b`) melalui container `ollama` privat di Docker Compose. |
| **LLM Provider** | **Dual-Mode OpenAI Python SDK (`AsyncOpenAI`)**: Local/Tunnel **Ollama** (`Qwen3.5-0.8B:latest`) & Cloud BYOK (`cbai/deepseek-v4.1-flash`) | Produksi aktif memakai `api` (`cbai/deepseek-v4.1-flash`), dilengkapi switcher provider/model dari UI (`POST /api/v1/llm/models`). |
| **HTTP, DB, & Impor/Ekspor** | `supabase`, `openai`, `httpx`, `pydantic`, `python-dotenv`, `pandas`, `openpyxl`, `python-multipart` | Dependensi minimal, mendukung CRUD 3 tabel & ekspor/impor CSV/Excel (`.xlsx`). |
| **Deployment** | **Docker & Docker Compose (`Dockerfile` + `docker-compose.yml`)** | All-in-one port `8002` + volume `/app/data` (`admin_pin.json`) + `ollama` embedding privat auto-pull, plus opsi non-Docker (`deploy/vps/`). |

---

## 2. Struktur File Backend (`backend/`)

```text
backend/
├── app/
│   ├── config.py              # Konfigurasi 1 pintu (mode local/api, model, tuning RAG, CORS, auth, session)
│   ├── sessions.py            # Isolasi multi-sesi anonim (X-Client-Id / cookie & namespace session_id)
│   ├── auth.py                # Proteksi PIN Admin opsional (PBKDF2-SHA256, brute-force lockout, timeout, revokasi)
│   ├── domain.py              # Status stok deterministik (HABIS/MENIPIS/TERSEDIA), format Rupiah, & normalisasi
│   ├── schemas.py             # Pydantic request/response models (/api/v1/*)
│   ├── database.py            # Supabase client, fallback mock thread-safe, RPC, & chat log/session counter
│   ├── inventory_service.py   # CRUD 3 tabel, auto-embedding sync, & impor/ekspor 2-tahap CSV/Excel (guard formula)
│   ├── routes.py              # FastAPI router resmi (/api/v1/*)
│   ├── main.py                # App factory FastAPI, CORS, security headers, rate limiter, & static UI (no-store)
│   └── rag/
│       ├── clients.py         # Embedding HTTP client, AsyncOpenAI LLM client, model fetcher, & concurrency guard
│       ├── intent.py          # Ekstraksi filter (ATK/SERAGAM, size) & 3-way Intent classifier (0 ms)
│       ├── retriever.py       # Hybrid search RPC + 2-tahap relaksasi filter (size -> dataset_type)
│       ├── crud_actions.py    # Planner & executor konfirmasi server-side untuk Safe Chatbot CRUD
│       ├── prompts.py         # System prompt Inventory & General, format konteks, & DB fallback deterministik
│       └── pipeline.py        # Orkestrator end-to-end RAG, Safe CRUD, auto-rotasi 15 request, & audit log
├── scripts/
│   └── ingest_inventory.py    # Script offline ingest CSV inventaris -> Supabase pgvector
├── sql/
│   └── hybrid_search.sql      # Patch index, migrasi vector(1024), & fungsi RPC hybrid_search_inventory
├── tests/                     # test_api.py, test_rag.py, test_e2e.py, test_inventory_and_crud.py, test_multi_session_and_docker.py (68 test cases)
├── main.py                    # Thin ASGI entrypoint (`from app.main import app`)
├── requirements.txt           # Daftar package Python (sumber tunggal local & Docker)
└── .env                       # Environment variables (JANGAN di-commit)
```

---

## 3. Referensi Skema Database (Supabase)

Sistem menggunakan 4 tabel utama di schema `public` (lihat diagram lengkap di [`docs/ERD.md`](ERD.md)):
1. **`products`**: `product_id`, `dataset_type` (`ATK` | `SERAGAM`), `category`, `base_name`, `category_synonyms` (`text[]`).
2. **`product_variants`**: `variant_id`, `product_id`, `brand_or_name`, `variant_value`, `variant_type` (`variant_name` | `size`), `price`, `search_document`, `fts` (`tsvector`), `embedding` (`vector(1024)`), `min_stock`.
3. **`inventory_stocks`**: `id`, `variant_id`, `stock_source` (`stock_store` | `stock_inv` | `stock_home`), `quantity`.
4. **`rag_chat_logs`**: `id`, `session_id` (`<client_id>.<chat_id>`), `user_query`, `extracted_filters` (`jsonb`), `retrieved_variant_ids` (`text[]`), `bot_reply`, `model_name`, `latency_ms`, `is_fallback`, `created_at`.

### Catatan Penting Database & Hybrid Search
- **Jangan pernah embed angka stok.** Retrieval mencari produk relevan, sedangkan stok selalu ditarik *live* dari `inventory_stocks`.
- Fungsi RPC **`public.hybrid_search_inventory(query_text, query_embedding, filter_dataset_type, filter_size, match_count)`** menggabungkan:
  - `55%` Cosine Similarity (`pgvector`)
  - `20%` Full-Text Search (`ts_rank_cd` pada kolom `fts` dengan OR-`tsquery`)
  - `15%` Typo tolerance (`pg_trgm` `similarity` & `word_similarity` pada `search_document`)
  - `10%` Bonus kecocokan `category_synonyms`
  - Agregasi stok *live*: `stock_store`, `stock_inv`, `stock_home`, dan `total_stock`.

---

## 4. Alur Kerja Dual-Intent RAG & Safe CRUD (End-to-End)

```text
[Frontend] POST /api/v1/chat { session_id, message, llm? } + Header X-Client-Id
    │
    ▼
[main.py] Security headers + rate limiter sliding-window per (IP, client_id)
    │
    ▼
[routes.py] Validasi Pydantic (message max 1000 char, session_id regex ketat max 128 char)
    │
    ▼
[pipeline.py]
    ├── Namespace session_id -> `<client_id>.<chat_id>` (auto-rotasi tiap 15 request)
    ├── Guardrail 1: Tolak input < 2 karakter alfanumerik tanpa memanggil LLM
    ├── Ambil maks 6 turn riwayat bersih terakhir dari `rag_chat_logs`
    ├── [intent.py] Klasifikasi 0 ms:
    │      ├── `inventory_crud` -> [crud_actions.py] buat usulan `pending_action` (TIDAK langsung ubah DB)
    │      │                      -> user menekan Konfirmasi (wajib PIN bila aktif) -> /chat/actions/{id}/confirm
    │      ├── `general`        -> Chat bisnis/kasir (+ Soft-RAG opsional bila menyebut produk)
    │      └── `inventory`      -> Hybrid search RPC + 2-tahap relaksasi filter + follow-up expansion
    │                             -> Guardrail 2 bila kosong -> build_rag_messages() -> LLM / DB fallback
    └── Simpan audit log non-blocking ke `rag_chat_logs` & kembalikan ChatResponse
```

---

## 5. Parameter Konfigurasi Aktif (`backend/app/config.py`)

- `DEFAULT_EMBEDDING_PROVIDER = "local"` (`qwen3-embedding:0.6b`, `EXPECTED_EMBEDDING_DIM = 1024`)
- `DEFAULT_LLM_PROVIDER = "api"` (`cbai/deepseek-v4.1-flash`, `max_tokens = 512`, `timeout = 30.0s`)
- `DEFAULT_LOCAL_LLM_MODEL = "Qwen3.5-0.8B:latest"` (`max_tokens = 512`, `timeout = 60.0s`)
- `DEFAULT_LLM_TEMPERATURE = 0.3`, `DEFAULT_RAG_MIN_SCORE = 0.35`, `DEFAULT_RAG_TOP_K = 5`
- `DEFAULT_MAX_HISTORY_TURNS = 6`, `DEFAULT_MAX_SESSION_REQUESTS = 15`
- `DEFAULT_ADMIN_SESSION_TTL_SECONDS = 600` (10 menit, dapat diubah 1–120 menit dari UI)
- `LOCAL_LLM_MAX_CONCURRENCY = 1` (antrean 1-per-1 untuk Ollama lokal; Cloud API selalu paralel penuh)

---

## 6. Verifikasi & Pengujian

Dari folder `backend/` (dengan virtualenv aktif setelah `pip install -r backend/requirements.txt`):
```bash
pytest -q        # 68 test cases (5 file test)
ruff check .     # Linting Python
```
Dari root proyek:
```bash
node --check frontend/app.js
node --check frontend/config.js
```
