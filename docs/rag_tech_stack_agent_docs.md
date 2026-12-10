# Retail Copilot (StationeryIQ) — RAG Tech Stack & Implementation Docs

Dokumen ini adalah spesifikasi teknis untuk membangun sistem **Retrieval-Augmented Generation (RAG)** pengecekan stok **Toko Anugrah (ATK & Seragam Sekolah)**.  
**Prinsip Utama:** Arsitektur sederhana (*flat modular*), tanpa framework berat (skip LangChain/LlamaIndex), hemat RAM (aman untuk Render Free Tier 512 MB), dan langsung terhubung ke skema Supabase yang sudah ada.

---

## 1. Tech Stack

| Layer | Teknologi | Keterangan / Alasan |
| :--- | :--- | :--- |
| **Backend API** | **Python 3.11+ & FastAPI** | Flat structure di folder `backend/`. Otomatis menyediakan Swagger UI di `/docs`. |
| **Database & Vector** | **Supabase (PostgreSQL + `pgvector` + `pg_trgm`)** | Satu DB untuk data relasional, stok *live* 3 lokasi, FTS (`tsvector`), trigram typo, dan vector embedding. |
| **Embedding (Query & Ingest)** | **Dual-Mode OpenAI-Compatible (`/embeddings`)**: Local **Ollama** (`qwen3-embedding:0.6b`, 1024-dim) & Cloud API (`gemini-embedding-001`, 1024-dim) | Menghasilkan vektor 1024-dim via HTTP API tanpa dependensi ML berat di Python agar image & RAM server tetap ringan. |
| **LLM Provider** | **Dual-Mode OpenAI Python SDK**: Local **Ollama** (`qwen2.5:0.5b`) & Cloud API (`gemini-2.5-flash` / Groq / OpenAI) | Menggunakan `base_url` dan `model` dari `.env` agar mudah switch antara Ollama lokal dan Cloud API. |
| **HTTP & DB Client** | `supabase`, `openai`, `httpx`, `pydantic`, `python-dotenv`, `pandas` | Dependensi minimal, cepat di-install, minim konflik. |
| **Deployment** | **Render** (`render.yaml` / `Procfile`) | Menjalankan `uvicorn main:app --host 0.0.0.0 --port $PORT`. |

---

## 2. Struktur File Backend (`backend/`)

Backend ditata dengan arsitektur *Clean Layered Package* di dalam `backend/app/` sambil mempertahankan `backend/main.py` sebagai *thin entrypoint* agar `Procfile` dan `render.yaml` (`uvicorn main:app`) tetap kompatibel:

```text
backend/
├── app/
│   ├── core/config.py         # Single Source of Truth konfigurasi (.env)
│   ├── domain/inventory.py    # Status stok deterministik & format Rupiah
│   ├── schemas/               # Pydantic models (common, inventory, chat)
│   ├── db/                    # Supabase client, mock_data, inventory_repo, chat_log_repo
│   ├── rag/                   # filters, embeddings, retriever, prompts, llm, pipeline
│   ├── api/                   # Routers v1 (/api/v1/*) & legacy (/health, /stok, /kategori, /chat)
│   └── main.py                # FastAPI app factory & CORS middleware
├── scripts/
│   └── ingest_inventory.py    # Script ingest CSV inventaris -> Supabase pgvector
├── sql/
│   └── hybrid_search.sql      # DDL & fungsi RPC hybrid_search_inventory
├── tests/                     # Unit & integration test suite (pytest)
├── main.py                    # Thin ASGI shim (`from app.main import app`)
├── requirements.txt           # Daftar package Python
└── .env                       # Environment variables (JANGAN di-commit)
```

---

## 3. Referensi Skema Database (Supabase)

Sistem menggunakan 4 tabel utama yang sudah tersedia di schema `public`:
1. **`products`**: `product_id`, `dataset_type` (`ATK` | `SERAGAM`), `category`, `base_name`, `category_synonyms` (`text[]`).
2. **`product_variants`**: `variant_id`, `product_id`, `brand_or_name`, `variant_value`, `variant_type` (`variant_name` | `size`), `price`, `search_document`, `fts` (`tsvector`), `embedding` (`vector`), `min_stock`.
3. **`inventory_stocks`**: `id`, `variant_id`, `stock_source` (`stock_store` | `stock_inv` | `stock_home`), `quantity`.
4. **`rag_chat_logs`**: `id`, `session_id`, `user_query`, `extracted_filters` (`jsonb`), `retrieved_variant_ids` (`text[]`), `bot_reply`, `model_name`, `latency_ms`, `is_fallback`, `created_at`.

### Catatan Penting Database
* **Jangan pernah embed angka stok.** Retrieval hanya mencari produk yang relevan, sedangkan stok ditarik secara *live* dari `inventory_stocks` saat query dijalankan.
* Gunakan fungsi RPC **`public.hybrid_search_inventory(query_text, query_embedding, filter_dataset_type, filter_size, match_count)`** yang menggabungkan:
  * `55%` Cosine Similarity (`pgvector`)
  * `20%` Full-Text Search (`ts_rank_cd` pada kolom `fts`)
  * `15%` Typo tolerance (`pg_trgm` `similarity` pada `search_document`)
  * `10%` Bonus kecocokan `category_synonyms`
  * Agregasi stok *live*: `stock_store`, `stock_inv`, `stock_home`, dan `total_stock`.

---

## 4. Alur Kerja RAG (End-to-End)

```text
[Frontend] POST /api/v1/chat { session_id, message }
    │
    ▼
[main.py] Validasi payload via Pydantic
    │
    ▼
[rag.py] Guardrail 1: Cek panjang input (< 2 karakter -> fallback langsung)
    │
    ├──► Ambil 4 riwayat terakhir dari tabel `rag_chat_logs` (by session_id)
    │
    ▼
[retrieval.py]
    1. Ekstrak filter regex: `dataset_type` (ATK/SERAGAM) & `size` (XS-XXXL / nomor ukuran)
    2. Embed `message` -> vektor 1024-dim via OpenAI-compatible `/embeddings` (Local Ollama / Cloud API)
    3. Panggil RPC `hybrid_search_inventory` di Supabase
    4. Jika hasil 0 dan ada `filter_size`, retry sekali tanpa `filter_size`
    5. Filter hasil dengan `score >= 0.35` (DEFAULT_MIN_SCORE)
    │
    ▼
[rag.py] Guardrail 2: Jika hasil retrieval kosong -> balikin fallback sopan (`is_fallback = True`)
    │
    ▼
[prompts.py]
    1. Hitung status stok deterministik di Python: HABIS (0), MENIPIS (<= min_stock), TERSEDIA
    2. Format harga ke Rupiah (`Rp12.500`)
    3. Susun array `messages` (SYSTEM_PROMPT + maks 4 history + DATA INVENTARIS + PERTANYAAN)
    │
    ▼
[rag.py]
    1. Panggil LLM via `OpenAI` SDK (`temperature=0.1`, `max_tokens=350`)
    2. Hitung `latency_ms`
    3. Simpan log ke tabel `rag_chat_logs`
    4. Return JSON response ke Frontend
```

---

## 5. Spesifikasi Modul & Kontrak Fungsi

### A. `backend/app/rag/embeddings.py` & `backend/app/rag/retriever.py`
* **`embed_texts(texts: list[str]) -> list[list[float]]`** & **`embed_query(text: str) -> list[float]`**
  * Mengirim HTTP POST ke `{base_url}/embeddings` sesuai `EMBEDDING_PROVIDER`:
    * `local` (default): Ollama (`http://127.0.0.1:11434/v1/embeddings`, model `qwen3-embedding:0.6b`, 1024-dim).
    * `api`: Cloud API OpenAI-compatible (mis. Gemini `gemini-embedding-001` dengan `dimensions=1024`).
* **`extract_query_filters(query: str) -> dict`**
  * Return `{"dataset_type": "ATK" | "SERAGAM" | None, "size": str | None}`.
* **`retrieve_inventory(query: str, top_k: int = 5, min_score: float = 0.35) -> tuple[list[dict], dict]`**
  * Memanggil RPC `hybrid_search_inventory`, melakukan *retry* tanpa `filter_size` jika hasil kosong, memfilter berdasarkan `min_score`, lalu mengembalikan `(valid_items, extracted_filters)`.

### B. `backend/prompts.py`
* **`SYSTEM_PROMPT`**: Menginstruksikan LLM menjawab hanya berdasarkan data inventaris, melarang mengarang angka stok/harga, menyebutkan rincian stok (Toko, Gudang, Rumah, Total), dan menggunakan bahasa Indonesia yang ramah dan ringkas.
* **`build_rag_messages(query: str, items: list[dict], history: list[dict] | None = None) -> list[dict]`**
  * Mengembalikan list `messages` berformat OpenAI (`role`: `system`, `user`, `assistant`).

### C. `backend/rag.py`
* **`run_chat_pipeline(session_id: str, user_query: str) -> dict`**
  * Mengorkestrasi guardrail, ambil histori dari `rag_chat_logs`, panggil `retrieve_inventory()`, panggil `build_rag_messages()`, panggil LLM (`temperature=0.1`), insert ke `rag_chat_logs`, dan mengembalikan dict response sesuai API Contract.

---

## 6. API Contract (`/api/v1/...`)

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
  "answer": "Stok Seragam Putih SD ukuran M tersedia sebanyak 12 pcs (Toko: 5, Gudang: 7, Rumah: 0) dengan harga Rp45.000.",
  "matched_products": [
    {
      "variant_id": "VAR-001",
      "base_name": "Seragam Putih SD",
      "brand_or_name": "Seragam Putih Pendek",
      "variant_value": "M",
      "variant_type": "size",
      "price": 45000,
      "stock_store": 5,
      "stock_inv": 7,
      "stock_home": 0,
      "total_stock": 12,
      "min_stock": 5,
      "score": 0.82
    }
  ],
  "meta": {
    "model": "gemini-2.5-flash",
    "latency_ms": 840,
    "is_fallback": false
  }
}
```

### 2. `GET /api/v1/chat/history?session_id={session_id}&limit=20`
Mengambil daftar riwayat percakapan dari `rag_chat_logs` diurutkan dari terbaru.

### 3. `GET /api/v1/products/low-stock`
Mengambil daftar varian produk dari `product_variants` + agregasi `inventory_stocks` di mana `total_stock <= min_stock`.

### 4. `GET /api/v1/health`
Return status server, mode DB, serta provider & model aktif:
`{"status": "ok", "db": "supabase", "embedding_provider": "local", "embedding_model": "qwen3-embedding:0.6b", "llm_provider": "local", "llm_model": "qwen2.5:0.5b"}`.

---

## 7. Environment Variables (`.env`) & Dependencies

### `.env`
```env
SUPABASE_URL=https://xxxx.supabase.co
SUPABASE_SERVICE_ROLE_KEY=your_supabase_service_role_key

EMBEDDING_PROVIDER=local
EMBEDDING_DIM=1024
LOCAL_EMBEDDING_BASE_URL=http://127.0.0.1:11434/v1
LOCAL_EMBEDDING_MODEL=qwen3-embedding:0.6b
API_EMBEDDING_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai
API_EMBEDDING_API_KEY=your_cloud_embedding_api_key
API_EMBEDDING_MODEL=gemini-embedding-001

LLM_PROVIDER=local
LOCAL_LLM_BASE_URL=http://127.0.0.1:11434/v1
LOCAL_LLM_MODEL=qwen2.5:0.5b
API_LLM_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai
API_LLM_API_KEY=your_cloud_llm_api_key
API_LLM_MODEL=gemini-2.5-flash

ALLOWED_ORIGINS=http://localhost:5173,http://127.0.0.1:5500
```

### `requirements.txt` (Minimal)
```text
fastapi
uvicorn[standard]
pydantic
python-dotenv
supabase
httpx
openai
pandas
pytest
ruff
```

---

## 8. Instruksi Eksekusi untuk Coding Agent

Saat mengerjakan implementasi berdasarkan dokumen ini, ikuti aturan berikut:
1. **Jangan membuat nested folder baru** di dalam `backend/`; simpan `retrieval.py`, `prompts.py`, dan `rag.py` sejajar dengan `main.py`.
2. **Jangan menginstall `torch`, `sentence-transformers`, atau `langchain`** agar ukuran image dan penggunaan RAM tetap ringan untuk Render Free Tier.
3. **Pastikan CORS di `main.py`** membaca `ALLOWED_ORIGINS` dari `.env` agar `frontend/` dapat mengakses API tanpa error browser.
4. **Tangani error eksternal dengan rapi** (Ollama offline/timeout, rate limit Cloud API, atau DB error) agar endpoint `/api/v1/chat` tidak pernah *crash* dengan 500 tanpa pesan yang jelas.
5. **Verifikasi akhir:** Pastikan server berjalan dengan `uvicorn main:app --reload`, Swagger `/docs` dapat dibuka, dan seluruh endpoint `/api/v1/...` merespons sesuai API Contract di atas.