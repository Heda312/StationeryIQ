# Retail Copilot (StationeryIQ) — RAG Tech Stack & Implementation Docs

Dokumen ini adalah spesifikasi teknis sistem **Dual-Intent Retrieval-Augmented Generation (RAG)** untuk pengecekan stok & asisten operasional **Toko Anugerah (ATK & Seragam Sekolah)**.  
**Prinsip Utama:** Arsitektur *clean flat modular* tanpa framework berat (skip LangChain/LlamaIndex), hemat RAM (~77 MB di server produksi VPS), dan langsung terhubung ke skema Supabase (`pgvector` + FTS + `pg_trgm`).

---

## 1. Tech Stack

| Layer | Teknologi | Keterangan / Alasan |
| :--- | :--- | :--- |
| **Backend API** | **Python 3.11+ & FastAPI** | Paket modular di `backend/app/`, thin entrypoint `backend/main.py`, Swagger UI otomatis di `/docs`. |
| **Database & Vector** | **Supabase (PostgreSQL + `pgvector` + `pg_trgm`)** | Satu DB untuk data relasional, stok *live* 3 lokasi, FTS (`tsvector`), trigram typo, dan vector embedding 1024-dim. |
| **Embedding (Query & Ingest)** | **Dual-Mode OpenAI-Compatible (`/embeddings`)**: Local/Tunnel **Ollama** (`qwen3-embedding:0.6b`, 1024-dim) & Cloud BYOK (`text-embedding-3-small`, 1024-dim) | Menghasilkan vektor 1024-dim via HTTP API tanpa dependensi ML berat di Python agar RAM server tetap ringan. |
| **LLM Provider** | **Dual-Mode OpenAI Python SDK (`AsyncOpenAI`)**: Local/Tunnel **Ollama** (`Qwen3.5-0.8B:latest`) & Cloud BYOK (`cbai/deepseek-v4.1-flash`) | Mode provider & model diatur 1 pintu di `backend/app/config.py`; URL & API key dibaca dari `backend/.env`. |
| **HTTP & DB Client** | `supabase`, `openai`, `httpx`, `pydantic`, `python-dotenv`, `pandas` | Dependensi minimal, cepat dipasang, minim konflik. |
| **Deployment** | **VPS Ubuntu (`Caddy + systemd`)** — https://capstone.rilah.site | Uvicorn `127.0.0.1:8002` di belakang Caddy HTTPS *same-origin* (`deploy/vps/`), Ollama via tunnel dari laptop tim. |

---

## 2. Struktur File Backend (`backend/`)

```text
backend/
├── app/
│   ├── config.py              # Pusat konfigurasi 1 pintu (mode local/api, model, tuning RAG, CORS)
│   ├── domain.py              # Status stok deterministik (HABIS/MENIPIS/TERSEDIA), format Rupiah, & normalisasi
│   ├── schemas.py             # Pydantic request/response models (/api/v1/*)
│   ├── database.py            # Supabase client, fallback mock, query inventaris, RPC, & chat log
│   ├── routes.py              # FastAPI router resmi (/api/v1/*)
│   ├── main.py                # FastAPI app factory, middleware CORS, & alias /health
│   └── rag/
│       ├── clients.py         # Embedding HTTP client & AsyncOpenAI LLM client (+ Semaphore & <think> strip)
│       ├── intent.py          # Ekstraksi filter (ATK/SERAGAM, size) & Dual-Intent classifier (0 ms)
│       ├── retriever.py       # Hybrid search RPC + 2-tahap relaksasi filter (size -> dataset_type)
│       ├── prompts.py         # System prompt Inventory & General, format konteks, & DB fallback deterministik
│       └── pipeline.py        # Orkestrator end-to-end Dual-Intent + guardrail + audit log
├── scripts/
│   └── ingest_inventory.py    # Script offline ingest CSV inventaris -> Supabase pgvector
├── sql/
│   └── hybrid_search.sql      # Patch index, migrasi vector(1024), & fungsi RPC hybrid_search_inventory
├── tests/                     # test_api.py, test_rag.py, test_e2e.py (47 automated tests)
├── main.py                    # Thin ASGI entrypoint (`from app.main import app`)
├── requirements.txt           # Daftar package Python
└── .env                       # Environment variables (JANGAN di-commit)
```

---

## 3. Referensi Skema Database (Supabase)

Sistem menggunakan 4 tabel utama di schema `public` (lihat diagram lengkap di [`docs/ERD.md`](ERD.md)):
1. **`products`**: `product_id`, `dataset_type` (`ATK` | `SERAGAM`), `category`, `base_name`, `category_synonyms` (`text[]`).
2. **`product_variants`**: `variant_id`, `product_id`, `brand_or_name`, `variant_value`, `variant_type` (`variant_name` | `size`), `price`, `search_document`, `fts` (`tsvector`), `embedding` (`vector(1024)`), `min_stock`.
3. **`inventory_stocks`**: `id`, `variant_id`, `stock_source` (`stock_store` | `stock_inv` | `stock_home`), `quantity`.
4. **`rag_chat_logs`**: `id`, `session_id`, `user_query`, `extracted_filters` (`jsonb`), `retrieved_variant_ids` (`text[]`), `bot_reply`, `model_name`, `latency_ms`, `is_fallback`, `created_at`.

### Catatan Penting Database
- **Jangan pernah embed angka stok.** Retrieval hanya mencari produk relevan, sedangkan stok ditarik secara *live* dari `inventory_stocks` saat query dijalankan.
- Fungsi RPC **`public.hybrid_search_inventory(query_text, query_embedding, filter_dataset_type, filter_size, match_count)`** menggabungkan:
  - `55%` Cosine Similarity (`pgvector`)
  - `20%` Full-Text Search (`ts_rank_cd` pada kolom `fts` dengan OR-`tsquery`)
  - `15%` Typo tolerance (`pg_trgm` `similarity` & `word_similarity` pada `search_document`)
  - `10%` Bonus kecocokan `category_synonyms`
  - Agregasi stok *live*: `stock_store`, `stock_inv`, `stock_home`, dan `total_stock`.

---

## 4. Alur Kerja Dual-Intent RAG (End-to-End)

```text
[Frontend] POST /api/v1/chat { session_id, message }
    │
    ▼
[routes.py] Validasi payload via Pydantic (message max 1000 char, session_id max 128 char)
    │
    ▼
[pipeline.py] Guardrail 1: Cek panjang alfanumerik (< 2 karakter -> fallback langsung tanpa LLM)
    │
    ├──► Ambil maks 6 turn riwayat bersih terakhir dari `rag_chat_logs` (melewati fallback/penolakan lama)
    ├──► [intent.py] Klasifikasi 0 ms: `inventory` vs `general` (+ flag `use_soft_rag`)
    │
    ├──► (Jalur General)
    │      ├── Jika `use_soft_rag=True`: panggil `retrieve_inventory()` sebagai referensi opsional
    │      ├── Susun `build_general_messages()` dengan Soft Guardrail fokus Toko Anugerah
    │      └── Panggil LLM (`temperature=0.3`, `max_tokens=512`), fallback `GENERAL_FALLBACK_REPLY` jika gagal
    │
    └──► (Jalur Inventory)
           ├── [retriever.py] Ekstrak filter (`dataset_type`, `size`) -> `embed_query()` (1024-dim)
           ├── Panggil RPC `hybrid_search_inventory` + filter `score >= 0.35` (`DEFAULT_RAG_MIN_SCORE`)
           ├── Relaksasi 2 tahap bila hasil kosong: (1) lepas `filter_size`, (2) lepas `filter_dataset_type`
           ├── Follow-up expansion: bila masih kosong & ada histori, retry dengan `<prev_query> <cleaned_query>`
           ├── Guardrail 2: jika hasil tetap kosong -> hentikan sebelum LLM (`is_fallback = True`)
           ├── [prompts.py] Hitung status stok deterministik (`HABIS`/`MENIPIS`/`TERSEDIA`), format Rupiah, susun `build_rag_messages()`
           ├── [clients.py] Panggil LLM (antrean `Semaphore(1)` untuk mode lokal/tunnel, strip tag `<think>...</think>`)
           │      └── Jika LLM gagal/timeout -> `build_db_fallback_answer()` (data stok asli langsung dari DB)
           └── Simpan audit log non-blocking ke `rag_chat_logs` & kembalikan `ChatResponse`
```

---

## 5. Kontrak Modul & Parameter Aktif (`backend/app/config.py`)

- **Konfigurasi 1 Pintu (`backend/app/config.py`):**
  - `DEFAULT_EMBEDDING_PROVIDER = "local"` | `DEFAULT_LLM_PROVIDER = "local"`
  - `DEFAULT_LOCAL_EMBEDDING_MODEL = "qwen3-embedding:0.6b"` (`EXPECTED_EMBEDDING_DIM = 1024`)
  - `DEFAULT_LOCAL_LLM_MODEL = "Qwen3.5-0.8B:latest"` (`max_tokens = 512`, `timeout = 60.0s`)
  - `DEFAULT_API_EMBEDDING_MODEL = "text-embedding-3-small"`
  - `DEFAULT_API_LLM_MODEL = "cbai/deepseek-v4.1-flash"` (`max_tokens = 512`, `timeout = 30.0s`)
  - `DEFAULT_LLM_TEMPERATURE = 0.3`, `DEFAULT_RAG_MIN_SCORE = 0.35`, `DEFAULT_RAG_TOP_K = 5`, `DEFAULT_MAX_HISTORY_TURNS = 6`.
- **Modul RAG (`backend/app/rag/`):**
  - `clients.py`: `embed_texts()`, `embed_query()`, `call_llm()`, `generate_llm_reply()`, `clean_llm_reply()`.
  - `intent.py`: `extract_query_filters()`, `classify_intent()`.
  - `retriever.py`: `retrieve_inventory()`.
  - `prompts.py`: `format_inventory_context()`, `build_rag_messages()`, `build_general_messages()`, `build_db_fallback_answer()`.
  - `pipeline.py`: `is_invalid_query()`, `run_chat_pipeline()`.

---

## 6. API Contract (`/api/v1/*`)

### 1. `POST /api/v1/chat`
**Request:**
```json
{
  "session_id": "toko-anugrah-01",
  "message": "Cek stok seragam putih SD ukuran M"
}
```
**Response (`200 OK`):**
```json
{
  "status": "success",
  "answer": "Stok **Seragam Putih Pendek (M)**:\n- **Harga**: Rp45.000\n- **Stok Toko**: 5\n- **Stok Gudang**: 7\n- **Stok Rumah**: 0\n- **Total Stok**: 12 pcs\n- **Status Stok**: **TERSEDIA**",
  "matched_products": [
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
      "stock_status": "TERSEDIA",
      "score": 0.82
    }
  ],
  "meta": {
    "model": "Qwen3.5-0.8B:latest",
    "provider": "local",
    "intent": "inventory",
    "latency_ms": 840,
    "is_fallback": false
  }
}
```

### 2. Endpoint Lainnya
- `GET /api/v1/health` *(alias `/health`)* → status server, mode DB (`supabase`/`mock`), serta provider & model aktif.
- `GET /api/v1/chat/history?session_id={session_id}&limit=20` → riwayat percakapan terbaru dari `rag_chat_logs`.
- `GET /api/v1/categories` → daftar kategori unik produk.
- `GET /api/v1/products?q=&category=&dataset_type=&limit=100` → katalog produk terfilter.
- `GET /api/v1/products/low-stock?limit=50` → daftar varian `HABIS` dan `MENIPIS` (`total_stock <= min_stock`).

---

## 7. Environment Variables (`backend/.env`)

```env
SUPABASE_URL=https://<project-ref>.supabase.co
SUPABASE_SERVICE_ROLE_KEY=<service-role-secret-key>

# Endpoint Ollama lokal atau URL tunnel laptop tim (wajib diakhiri /v1)
OLLAMA_BASE_URL=http://127.0.0.1:11434/v1

# Opsional bila mode "api" (BYOK) diaktifkan di backend/app/config.py
BYOK_BASE_URL=
BYOK_API_KEY=

ALLOWED_ORIGINS=https://capstone.rilah.site
```

---

## 8. Verifikasi & Pengujian

Dari folder `backend/` (dengan virtualenv aktif):
```bash
pytest -q        # 47 tests (test_api.py, test_rag.py, test_e2e.py)
ruff check .     # Linting Python
```
