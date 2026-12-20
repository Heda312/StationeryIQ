# Panduan Integrasi Frontend — StationeryIQ Backend API

Dokumen ini adalah panduan teknis lengkap bagi tim **Frontend / Full Stack** (React/Vite, Next.js, Vue, maupun Vanilla HTML/JS) untuk mengintegrasikan aplikasi web ke backend **StationeryIQ (Toko Anugrah — ATK & Seragam Sekolah)**.

---

## Daftar Isi

1. [Arsitektur & Alur Integrasi](#1-arsitektur--alur-integrasi)
2. [Menjalankan Backend, Environment, & CORS](#2-menjalankan-backend-environment--cors)
3. [Referensi Lengkap Seluruh Endpoint (`/api/v1/*`)](#3-referensi-lengkap-seluruh-endpoint-apiv1)
4. [Kontrak Data TypeScript (`types/stationeryiq.ts`)](#4-kontrak-data-typescript-typesstationeryiqts)
5. [Modul API Client Siap Pakai (`services/stationeryApi.ts`)](#5-modul-api-client-siap-pakai-servicesstationeryapits)
6. [Manajemen `session_id` & Konteks Percakapan](#6-manajemen-session_id--konteks-percakapan)
7. [Contoh Integrasi UI (React Hook, Render Markdown Aman, & Kartu Produk)](#7-contoh-integrasi-ui-react-hook-render-markdown-aman--kartu-produk)
8. [Penanganan Error, Timeout, & Graceful Degradation](#8-penanganan-error-timeout--graceful-degradation)
9. [Uji Cepat Endpoint (`curl` & Swagger UI) & Checklist Deploy](#9-uji-cepat-endpoint-curl--swagger-ui--checklist-deploy)

---

## 1. Arsitektur & Alur Integrasi

Backend StationeryIQ berjalan dengan pola **Dual-Intent RAG**: frontend cukup memanggil **satu endpoint chat (`POST /api/v1/chat`)**, dan backend otomatis memutuskan apakah pertanyaan pengguna masuk ke jalur:

- **`inventory`**: Cek stok/harga/ukuran ketat berbasis hybrid search Supabase (`pgvector` + FTS + trigram) dengan jawaban format **Markdown bulleted list** anti-halusinasi + daftar `matched_products`.
- **`general`**: Sapaan, pertanyaan operasional kasir, strategi promo/display/margin toko, atau rekomendasi paket produk (mengaktifkan **Soft-RAG** opsional bila menyebut produk katalog).

```mermaid
sequenceDiagram
    participant FE as Frontend Web App
    participant API as FastAPI Backend (/api/v1/*)
    participant DB as Supabase (Postgres + pgvector)
    participant AI as Ollama Lokal / Cloud BYOK API

    Note over FE,API: 1. Boot Aplikasi (paralel saat halaman dibuka)
    FE->>API: GET /api/v1/health
    FE->>API: GET /api/v1/categories
    FE->>API: GET /api/v1/chat/history?session_id=...

    Note over FE,AI: 2. Kirim Pesan Chat (1 pintu)
    FE->>API: POST /api/v1/chat { session_id, message }
    API->>DB: Ambil maks 6 turn riwayat terakhir
    alt Intent = inventory (atau general + Soft-RAG)
        API->>AI: Embed query (1024-dim)
        API->>DB: RPC hybrid_search_inventory (2-tahap relaksasi filter)
    end
    API->>AI: Chat Completion (prompt anti-halusinasi + konteks)
    API->>DB: Simpan audit log ke rag_chat_logs (non-blocking)
    API-->>FE: { status, answer (Markdown), matched_products[], meta }

    Note over FE,API: 3. Panel Katalog & Notifikasi Stok (opsional)
    FE->>API: GET /api/v1/products?q=...&category=...&dataset_type=...
    FE->>API: GET /api/v1/products/low-stock?limit=50
```

---

## 2. Menjalankan Backend, Environment, & CORS

### Menjalankan Backend Lokal
Dari root repository (memakai virtualenv root `env/`):

```bash
# 1. Aktifkan virtualenv root (Windows PowerShell)
.\env\Scripts\Activate.ps1

# 2. Jalankan server FastAPI dari folder backend/
cd backend
uvicorn main:app --reload --port 8000
```

- **Base URL Lokal:** `http://127.0.0.1:8000` (atau `http://localhost:8000`)
- **Swagger UI Interaktif (uji langsung di browser):** `http://127.0.0.1:8000/docs`
- **OpenAPI JSON Schema:** `http://127.0.0.1:8000/openapi.json`

### Konfigurasi Backend (1 Pintu vs `.env`)
- **Mode & Model AI (1 pintu):** diatur terpusat di [`backend/app/config.py`](../backend/app/config.py) (`DEFAULT_EMBEDDING_PROVIDER`, `DEFAULT_LLM_PROVIDER`, `DEFAULT_LOCAL_*_MODEL`, `DEFAULT_API_*_MODEL`, `DEFAULT_MAX_HISTORY_TURNS = 6`).
- **Kredensial & Endpoint:** diatur di `backend/.env` (`SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `OLLAMA_BASE_URL`, `BYOK_BASE_URL`, `BYOK_API_KEY`, `ALLOWED_ORIGINS`). **Jangan pernah menaruh kredensial ini di kode frontend.**
- **Mode Mock Otomatis:** Jika `SUPABASE_URL` / key di `backend/.env` kosong, endpoint katalog (`/categories`, `/products`, `/products/low-stock`) otomatis memakai 3 produk mock sehingga UI frontend tetap bisa dikembangkan walau tanpa DB.

### Konfigurasi Base URL di Frontend
Simpan Base URL di satu tempat agar mudah berpindah antara lokal dan produksi:

- **Vite (`frontend/.env`):**
  ```env
  VITE_API_BASE_URL=http://127.0.0.1:8000
  ```
- **Next.js (`frontend/.env.local`):**
  ```env
  NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000
  ```
- **Vanilla HTML/JS (`frontend/config.js` — otomatis lokal terpisah vs same-origin Docker/produksi):**
  ```js
  const { protocol, hostname, port } = window.location;
  const isFileProtocol = protocol === "file:";
  const isLocalHost = hostname === "localhost" || hostname === "127.0.0.1" || hostname === "";
  const isSeparateFrontendDevPort = ["5500", "5173", "4173", "3000"].includes(port);
  window.STATIONERYIQ_API = isFileProtocol || (isLocalHost && isSeparateFrontendDevPort)
    ? "http://127.0.0.1:8000"
    : "";
  ```

### Konfigurasi CORS (Bebas Port di Lokal, Ketat di Produksi)
- **Development Lokal:** Selama `ALLOWED_ORIGINS` di `backend/.env` hanya berisi `localhost` / `127.0.0.1` (default), backend otomatis mengizinkan **semua port lokal** (`5173`, `5174`, `3000`, `4173`, `5500`, `8080`, dst.) lewat regex `^https?://(localhost|127\.0\.0\.1)(:\d+)?$`.
- **Produksi / VPS:** Untuk setup *same-origin* (`http://127.0.0.1:8002`, `http://<IP-PC-Kasir>:8002`, atau `https://<domain-atau-ip-vps>`), CORS tidak diperlukan; bila frontend & backend dipisah, set `ALLOWED_ORIGINS` di `backend/.env` server persis ke origin frontend **tanpa slash di akhir**:
  ```env
  ALLOWED_ORIGINS=https://<domain-atau-ip-vps>
  ```

---

## 3. Referensi Lengkap Seluruh Endpoint (`/api/v1/*`)

Seluruh kontrak resmi menggunakan prefix **`/api/v1/*`** (plus alias `GET /health` tersembunyi khusus healthcheck PaaS/Render).

| Method & Path | Fungsi Utama di UI | Kode HTTP |
| :--- | :--- | :--- |
| `GET /api/v1/health` | Status server, mode DB (`supabase`/`mock`), serta provider & model Embedding/LLM aktif. | `200` |
| `POST /api/v1/chat` | Kirim pesan chat (stok maupun bisnis) & terima jawaban Markdown + `matched_products` + `meta`. | `200`, `422` |
| `GET /api/v1/chat/history` | Muat ulang riwayat percakapan sesi berdasarkan `session_id` (urut terbaru → terlama). | `200`, `422`, `503` |
| `GET /api/v1/categories` | Daftar kategori unik terurut alfabet untuk sidebar/chip filter cepat. | `200`, `503` |
| `GET /api/v1/products` | Daftar katalog produk dengan filter `q`, `category`, `dataset_type`, dan `limit`. | `200`, `422`, `503` |
| `GET /api/v1/products/low-stock` | Daftar varian `HABIS` lalu `MENIPIS` (`total_stock <= min_stock`) untuk panel peringatan stok. | `200`, `422`, `503` |

---

### 3.1 `GET /api/v1/health`

Digunakan saat aplikasi dibuka (dan opsional polling/retry) untuk menampilkan badge koneksi di header.

**Response `200 OK`:**
```json
{
  "status": "ok",
  "db": "supabase",
  "embedding_provider": "local",
  "embedding_model": "qwen3-embedding:0.6b",
  "llm_provider": "api",
  "llm_model": "cbai/deepseek-v4.1-flash"
}
```

---

### 3.2 `POST /api/v1/chat`

Endpoint utama chatbot. Mendukung pertanyaan stok, harga, ukuran, follow-up percakapan, maupun konsultasi bisnis toko.

**Request Body:**
| Field | Tipe | Wajib | Batasan | Keterangan |
| :--- | :--- | :--- | :--- | :--- |
| `message` | `string` | Ya | max `1000` karakter | Pesan pengguna (stok/harga/operasional/bisnis). |
| `session_id` | `string \| null` | Tidak | max `128` karakter | ID sesi unik browser agar chat punya memori 6 turn terakhir. |
| `llm` | `object \| null` | Tidak | opsional | Override provider/model per-request (lihat catatan keamanan di bawah). |

**Request Standar (mengikuti konfigurasi default server):**
```json
{
  "session_id": "anugrah-8f2c1b4a",
  "message": "Cek stok seragam putih SD ukuran M"
}
```

**Request dengan Switch Provider Cepat (tanpa mengirim API key dari browser):**
```json
{
  "session_id": "anugrah-8f2c1b4a",
  "message": "Cek stok seragam putih SD ukuran M",
  "llm": {
    "provider": "local"
  }
}
```
> **Keamanan `llm` Override:** Jangan pernah menaruh `api_key` rahasia milik toko di kode frontend publik. Cukup kirim `{ "provider": "api" }` atau `{ "provider": "local" }` bila UI menyediakan toggle mode. Field `base_url` dan `api_key` di objek `llm` hanya ditujukan jika UI menyediakan form pengaturan BYOK milik pengguna sendiri.

#### Contoh Response A — Intent `inventory` (Sukses)
```json
{
  "status": "success",
  "answer": "Stok **Seragam Putih Pendek (M)**:\n- **Harga**: Rp45.000\n- **Stok Toko**: 5\n- **Stok Gudang**: 0\n- **Stok Rumah**: 7\n- **Total Stok**: 12 pcs\n- **Status Stok**: **TERSEDIA**",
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
      "stock_inv": 0,
      "stock_home": 7,
      "total_stock": 12,
      "min_stock": 5,
      "stock_status": "TERSEDIA",
      "score": 0.82
    }
  ],
  "meta": {
    "model": "cbai/deepseek-v4.1-flash",
    "provider": "api",
    "intent": "inventory",
    "latency_ms": 840,
    "is_fallback": false
  }
}
```

#### Contoh Response B — Intent `general` (Chat Bisnis / Rekomendasi Soft-RAG)
- Untuk pertanyaan bisnis murni (mis. `"Tips display toko saat tahun ajaran baru"`): `meta.intent = "general"` dan `matched_products = []`.
- Untuk rekomendasi produk (mis. `"Rekomendasi paket promo seragam SD"`): `meta.intent = "general"` dan `matched_products` dapat berisi item katalog pendukung dari Soft-RAG.

```json
{
  "status": "success",
  "answer": "Berikut tips cepat menata display jelang tahun ajaran baru:\n- Letakkan **buku tulis & alat tulis terlaris** sejajar pandangan mata dekat kasir.\n- Kelompokkan **seragam berdasarkan jenjang (SD/SMP/SMA)** dan beri label ukuran yang besar.",
  "matched_products": [],
  "meta": {
    "model": "cbai/deepseek-v4.1-flash",
    "provider": "api",
    "intent": "general",
    "latency_ms": 620,
    "is_fallback": false
  }
}
```

#### Contoh Response C — Fallback Deterministik dari DB (saat LLM sibuk/timeout)
Tetap mengembalikan HTTP `200` dengan `status: "success"`, `meta.is_fallback: true`, `answer` berisi ringkasan stok langsung dari DB, dan `matched_products` tetap utuh.

---

### 3.3 `GET /api/v1/chat/history`

Memuat ulang riwayat percakapan saat halaman di-refresh.

**Query Parameters:**
| Param | Tipe | Wajib | Batasan | Default |
| :--- | :--- | :--- | :--- | :--- |
| `session_id` | `string` | Ya | `1..128` karakter | — |
| `limit` | `integer` | Tidak | `1..100` | `20` |

**Response `200 OK`:**
```json
{
  "session_id": "anugrah-8f2c1b4a",
  "count": 1,
  "items": [
    {
      "id": 42,
      "session_id": "anugrah-8f2c1b4a",
      "user_query": "Cek stok seragam putih SD ukuran M",
      "extracted_filters": {
        "dataset_type": "SERAGAM",
        "size": "M",
        "intent": "inventory",
        "intent_reason": "explicit_inventory"
      },
      "retrieved_variant_ids": ["VAR-001"],
      "bot_reply": "Stok **Seragam Putih Pendek (M)**:\n- **Harga**: Rp45.000\n...",
      "model_name": "cbai/deepseek-v4.1-flash",
      "latency_ms": 840,
      "is_fallback": false,
      "created_at": "2026-12-14T09:00:00+00:00"
    }
  ]
}
```
> **Penting:** `items` dikembalikan dalam urutan **terbaru → terlama** (`created_at DESC`). Balik urutan dengan `[...data.items].reverse()` sebelum dirender dari atas ke bawah di layar chat.

---

### 3.4 `GET /api/v1/categories`

Mengambil seluruh kategori unik produk (terurut alfabet) untuk sidebar atau quick-prompt chips.

**Response `200 OK`:**
```json
{
  "count": 3,
  "items": ["Alat Tulis", "Baju", "Buku & Kertas"]
}
```

---

### 3.5 `GET /api/v1/products`

Mencari dan memfilter katalog produk secara langsung (misalnya untuk halaman/drawer Inventaris).

**Query Parameters:**
| Param | Tipe | Wajib | Batasan | Default | Keterangan |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `q` | `string` | Tidak | max `200` | `null` | Filter substring pada `base_name`, `brand_or_name`, `variant_value`, `category`. |
| `category` | `string` | Tidak | max `100` | `null` | Filter nama kategori persis (case-insensitive). |
| `dataset_type` | `string` | Tidak | `ATK` / `SERAGAM` | `null` | Filter jenis katalog. |
| `limit` | `integer` | Tidak | `1..1000` | `100` | Maksimal jumlah baris dikembalikan. |

**Response `200 OK`:**
```json
{
  "count": 1,
  "items": [
    {
      "variant_id": "MOCK-ATK-001",
      "product_id": "PROD-ATK-001",
      "dataset_type": "ATK",
      "category": "Alat Tulis",
      "base_name": "Pulpen Gel (Standard)",
      "brand_or_name": "Standard AE7",
      "variant_value": "Hitam 0.5mm",
      "variant_type": "variant_name",
      "price": 3500.0,
      "stock_store": 14,
      "stock_inv": 10,
      "stock_home": 0,
      "total_stock": 24,
      "min_stock": 5,
      "stock_status": "TERSEDIA"
    }
  ]
}
```

---

### 3.6 `GET /api/v1/products/low-stock`

Mengambil daftar produk yang `total_stock <= min_stock`, sudah diurutkan dari stok **`HABIS` (0)** lalu **`MENIPIS`** secara alfabetis.

**Query Parameters:**
| Param | Tipe | Wajib | Batasan | Default |
| :--- | :--- | :--- | :--- | :--- |
| `limit` | `integer` | Tidak | `1..200` | `50` |

**Response `200 OK`:** struktur JSON identik dengan `GET /api/v1/products` (`{ "count": number, "items": InventoryProduct[] }`).

---

## 4. Kontrak Data TypeScript (`types/stationeryiq.ts`)

Salin file tipe berikut ke proyek React / Next.js / Vue (100% sinkron dengan `backend/app/schemas.py`):

```ts
export type StockStatus = "TERSEDIA" | "MENIPIS" | "HABIS";
export type AIProvider = "local" | "api"; // "local" = Ollama, "api" = BYOK OpenAI-compatible
export type ChatIntent = "inventory" | "general";
export type DatasetType = "ATK" | "SERAGAM";

export interface HealthResponse {
  status: "ok" | string;
  db: "supabase" | "mock" | string;
  embedding_provider: AIProvider;
  embedding_model: string;
  llm_provider: AIProvider;
  llm_model: string;
}

export interface InventoryProduct {
  variant_id: string;
  product_id: string;
  dataset_type: DatasetType | string;
  category: string;
  base_name: string;
  brand_or_name: string;
  variant_value: string;       // Ukuran ("M", "10", "L6") atau varian ("Hitam 0.5mm")
  variant_type: "size" | "variant_name" | string;
  price: number;               // Angka murni dalam Rupiah, mis. 45000
  stock_store: number;         // Stok di etalase Toko
  stock_inv: number;           // Stok di Gudang (khusus ATK)
  stock_home: number;          // Stok di Rumah (khusus Seragam)
  total_stock: number;         // Total keseluruhan lokasi
  min_stock: number;           // Ambang batas stok minimum
  stock_status: StockStatus;   // Dihitung deterministik oleh backend
}

export interface MatchedProduct extends InventoryProduct {
  score: number;               // Skor relevansi hybrid search (0.0 - 1.0)
}

export interface LLMOverride {
  provider?: AIProvider;
  model?: string;
  base_url?: string;
  api_key?: string;
}

export interface ChatRequest {
  session_id?: string | null;
  message: string;
  llm?: LLMOverride | null;
}

export interface ChatMeta {
  model: string;
  provider: AIProvider;
  intent: ChatIntent;
  latency_ms: number;
  is_fallback: boolean;
}

export interface ChatResponse {
  status: "success" | "error";
  answer: string;              // Markdown (mendukung **bold**, - bullet, \n)
  matched_products: MatchedProduct[];
  meta: ChatMeta;
}

export interface ChatHistoryItem {
  id: number | null;
  session_id: string | null;
  user_query: string;
  extracted_filters: Record<string, unknown>;
  retrieved_variant_ids: string[];
  bot_reply: string;
  model_name: string;
  latency_ms: number | null;
  is_fallback: boolean;
  created_at: string | null;
}

export interface ChatHistoryResponse {
  session_id: string;
  count: number;
  items: ChatHistoryItem[];
}

export interface CategoriesResponse {
  count: number;
  items: string[];
}

export interface ProductsResponse {
  count: number;
  items: InventoryProduct[];
}

export type LowStockResponse = ProductsResponse;
```

---

## 5. Modul API Client Siap Pakai (`services/stationeryApi.ts`)

Helper berikut sudah menangani timeout, parsing error FastAPI (`422` & `503`), serta pembalikan urutan riwayat chat:

```ts
import type {
  AIProvider,
  CategoriesResponse,
  ChatHistoryResponse,
  ChatRequest,
  ChatResponse,
  DatasetType,
  HealthResponse,
  LowStockResponse,
  ProductsResponse,
} from "../types/stationeryiq";

const API_BASE = (
  // Vite: import.meta.env.VITE_API_BASE_URL
  // Next.js: process.env.NEXT_PUBLIC_API_BASE_URL
  (typeof import.meta !== "undefined" && import.meta.env?.VITE_API_BASE_URL) ||
  "http://127.0.0.1:8000"
).replace(/\/$/, "");

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function requestJson<T>(
  path: string,
  init?: RequestInit & { timeoutMs?: number }
): Promise<T> {
  const { timeoutMs = 65_000, signal, ...fetchInit } = init ?? {};
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);

  // Gabungkan abort dari caller (bila ada) dengan timeout internal
  if (signal) {
    signal.addEventListener("abort", () => controller.abort(), { once: true });
  }

  try {
    const res = await fetch(`${API_BASE}${path}`, {
      headers: {
        "Content-Type": "application/json",
        ...(fetchInit.headers || {}),
      },
      signal: controller.signal,
      ...fetchInit,
    });

    if (!res.ok) {
      let detail = `HTTP ${res.status}`;
      try {
        const body = await res.json();
        if (typeof body?.detail === "string") {
          detail = body.detail;
        } else if (Array.isArray(body?.detail)) {
          detail = body.detail.map((e: { msg?: string }) => e.msg).filter(Boolean).join("; ") || detail;
        }
      } catch {
        // Biarkan fallback HTTP status
      }
      throw new ApiError(detail, res.status);
    }

    return (await res.json()) as T;
  } finally {
    clearTimeout(timer);
  }
}

export const stationeryApi = {
  /** 1. Cek status server, DB, & provider/model aktif */
  getHealth(signal?: AbortSignal) {
    return requestJson<HealthResponse>("/api/v1/health", { timeoutMs: 10_000, signal });
  },

  /** 2. Kirim pesan chat (opsional override 'local' vs 'api' per request) */
  sendChat(
    message: string,
    sessionId?: string,
    providerOverride?: AIProvider,
    signal?: AbortSignal
  ) {
    const body: ChatRequest = {
      session_id: sessionId,
      message: message.trim(),
      ...(providerOverride ? { llm: { provider: providerOverride } } : {}),
    };
    return requestJson<ChatResponse>("/api/v1/chat", {
      method: "POST",
      body: JSON.stringify(body),
      timeoutMs: 65_000, // Cukup aman untuk Ollama lokal (timeout server 60s)
      signal,
    });
  },

  /** 3. Ambil riwayat chat sesi beserta versi kronologis (lama -> baru) siap render */
  async getChatHistory(sessionId: string, limit = 20, signal?: AbortSignal) {
    const params = new URLSearchParams({ session_id: sessionId, limit: String(limit) });
    const data = await requestJson<ChatHistoryResponse>(`/api/v1/chat/history?${params}`, {
      timeoutMs: 15_000,
      signal,
    });
    return {
      ...data,
      chronologicalItems: [...data.items].reverse(),
    };
  },

  /** 4. Ambil daftar kategori unik untuk chip/filter */
  getCategories(signal?: AbortSignal) {
    return requestJson<CategoriesResponse>("/api/v1/categories", { timeoutMs: 15_000, signal });
  },

  /** 5. Cari produk / filter katalog */
  getProducts(
    params?: { q?: string; category?: string; dataset_type?: DatasetType; limit?: number },
    signal?: AbortSignal
  ) {
    const search = new URLSearchParams();
    if (params?.q) search.set("q", params.q);
    if (params?.category) search.set("category", params.category);
    if (params?.dataset_type) search.set("dataset_type", params.dataset_type);
    if (params?.limit) search.set("limit", String(params.limit));
    const qs = search.toString();
    return requestJson<ProductsResponse>(`/api/v1/products${qs ? `?${qs}` : ""}`, {
      timeoutMs: 15_000,
      signal,
    });
  },

  /** 6. Ambil daftar produk HABIS / MENIPIS */
  getLowStock(limit = 50, signal?: AbortSignal) {
    return requestJson<LowStockResponse>(`/api/v1/products/low-stock?limit=${limit}`, {
      timeoutMs: 15_000,
      signal,
    });
  },
};
```

---

## 6. Manajemen `session_id` & Konteks Percakapan

Backend otomatis mengingat **6 giliran percakapan terakhir** (`DEFAULT_MAX_HISTORY_TURNS = 6`, atau 12 pesan) untuk setiap `session_id` yang dikirim ke `POST /api/v1/chat`. Ini memungkinkan alur percakapan natural:

1. Staf: *"Cek stok seragam putih SD pendek"*
2. Staf: *"Kalau ukuran M ada berapa?"* → Backend otomatis mengenali follow-up dan menggabungkan konteks pertanyaan sebelumnya.

```ts
const SESSION_STORAGE_KEY = "stationeryiq_session_id";

function generateId(): string {
  const rand =
    typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
      ? crypto.randomUUID()
      : `${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
  return `anugrah-${rand}`;
}

export function getOrCreateSessionId(): string {
  let sid = localStorage.getItem(SESSION_STORAGE_KEY);
  if (!sid) {
    sid = generateId();
    localStorage.setItem(SESSION_STORAGE_KEY, sid);
  }
  return sid;
}

/** Panggil saat user klik tombol "Percakapan Baru / Reset Chat" */
export function resetSessionId(): string {
  const nextId = generateId();
  localStorage.setItem(SESSION_STORAGE_KEY, nextId);
  return nextId;
}
```

---

## 7. Contoh Integrasi UI (React Hook, Render Markdown Aman, & Kartu Produk)

### 7.1 Custom Hook React / Next.js (`hooks/useStationeryChat.ts`)

Hook siap pakai dengan hydration riwayat, anti double-submit, dan dukungan tombol reset sesi:

```tsx
import { useCallback, useEffect, useState } from "react";
import { stationeryApi } from "../services/stationeryApi";
import { getOrCreateSessionId, resetSessionId } from "../utils/session";
import type { ChatMeta, HealthResponse, MatchedProduct } from "../types/stationeryiq";

export interface UiChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  matchedProducts?: MatchedProduct[];
  meta?: ChatMeta;
  isError?: boolean;
}

const WELCOME_MSG: UiChatMessage = {
  id: "welcome",
  role: "assistant",
  content:
    "Halo! Saya StationeryIQ. Mau cek stok/harga produk atau diskusi seputar operasional Toko Anugrah hari ini?",
};

export function useStationeryChat() {
  const [sessionId, setSessionId] = useState<string>(() => getOrCreateSessionId());
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [messages, setMessages] = useState<UiChatMessage[]>([WELCOME_MSG]);
  const [isSending, setIsSending] = useState(false);

  // Boot: cek health + muat riwayat sesi aktif
  useEffect(() => {
    const controller = new AbortController();

    stationeryApi
      .getHealth(controller.signal)
      .then(setHealth)
      .catch(() => setHealth(null));

    stationeryApi
      .getChatHistory(sessionId, 20, controller.signal)
      .then(({ chronologicalItems }) => {
        if (chronologicalItems.length === 0) {
          setMessages([WELCOME_MSG]);
          return;
        }
        const restored: UiChatMessage[] = [];
        for (const turn of chronologicalItems) {
          restored.push({ id: `u-${turn.id}`, role: "user", content: turn.user_query });
          restored.push({ id: `a-${turn.id}`, role: "assistant", content: turn.bot_reply });
        }
        setMessages(restored);
      })
      .catch(() => setMessages([WELCOME_MSG]));

    return () => controller.abort();
  }, [sessionId]);

  const sendMessage = useCallback(
    async (rawText: string) => {
      const text = rawText.trim();
      if (!text || isSending) return;

      const userMsg: UiChatMessage = { id: `u-${Date.now()}`, role: "user", content: text };
      setMessages((prev) => [...prev, userMsg]);
      setIsSending(true);

      try {
        const res = await stationeryApi.sendChat(text, sessionId);
        setMessages((prev) => [
          ...prev,
          {
            id: `a-${Date.now()}`,
            role: "assistant",
            content: res.answer,
            matchedProducts: res.matched_products,
            meta: res.meta,
            isError: res.status === "error",
          },
        ]);
      } catch (err) {
        const reason =
          err instanceof Error && err.name === "AbortError"
            ? "Permintaan melebihi batas waktu. Silakan coba lagi."
            : "Tidak dapat terhubung ke server StationeryIQ. Pastikan backend aktif.";
        setMessages((prev) => [
          ...prev,
          { id: `e-${Date.now()}`, role: "assistant", content: reason, isError: true },
        ]);
      } finally {
        setIsSending(false);
      }
    },
    [isSending, sessionId]
  );

  const startNewChat = useCallback(() => {
    setSessionId(resetSessionId());
    setMessages([WELCOME_MSG]);
  }, []);

  return { sessionId, health, messages, isSending, sendMessage, startNewChat };
}
```

### 7.2 Rendering Jawaban Markdown yang Aman (Anti-XSS)

`response.answer` selalu berformat Markdown ringan (`**tebal**`, `- daftar bullet`, `\n` baris baru).

- **Di React / Next.js:** gunakan [`react-markdown`](https://github.com/remarkjs/react-markdown) (aman secara default karena tidak mengeksekusi HTML mentah):
  ```tsx
  import ReactMarkdown from "react-markdown";
  // ...
  <div className="prose prose-sm">
    <ReactMarkdown>{msg.content}</ReactMarkdown>
  </div>
  ```
- **Di Vanilla HTML/JS:** selalu **escape HTML terlebih dahulu** sebelum mengubah `**bold**` dan `- bullet` (contoh referensi tersedia di [`frontend/app.js`](../frontend/app.js)):
  ```js
  function escapeHtml(raw) {
    return String(raw || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }
  ```

### 7.3 Panduan Rendering Kartu Produk (`matched_products`) & Badge

Render kartu produk pendamping di bawah bubble jawaban bila `matched_products.length > 0`:

1. **Judul Kartu:** `${item.brand_or_name} — ${item.variant_value}`
2. **Format Harga Rupiah:**
   ```ts
   export const formatRupiah = (amount: number) =>
     new Intl.NumberFormat("id-ID", {
       style: "currency",
       currency: "IDR",
       maximumFractionDigits: 0,
     }).format(amount);
   ```
3. **Warna Badge `stock_status`:**
   - `"TERSEDIA"` → Hijau (`#16A34A` teks / `#DCFCE7` latar)
   - `"MENIPIS"` → Oranye/Kuning (`#D97706` teks / `#FEF3C7` latar)
   - `"HABIS"` → Merah (`#DC2626` teks / `#FEE2E2` latar)
4. **Rincian Lokasi Stok (berbeda antara `ATK` dan `SERAGAM`):**
   - Jika `item.dataset_type === "ATK"`: tampilkan `Toko: ${item.stock_store} | Gudang: ${item.stock_inv}`
   - Jika `item.dataset_type === "SERAGAM"`: tampilkan `Toko: ${item.stock_store} | Rumah: ${item.stock_home}`
5. **Badge `meta.intent` (opsional di footer bubble):**
   - `"inventory"` → `Stok & Katalog`
   - `"general"` → `Asisten Bisnis`

---

## 8. Penanganan Error, Timeout, & Graceful Degradation

Backend dirancang **tahan gagal (*graceful degradation*)** agar kasir tetap bisa mengecek stok walau LLM sedang sibuk/offline:

| Skenario | HTTP | Payload `/api/v1/chat` | Tindakan yang Disarankan di Frontend |
| :--- | :--- | :--- | :--- |
| **Normal (AI + DB sukses)** | `200` | `status: "success"`, `meta.is_fallback: false` | Render `answer` (Markdown) + kartu `matched_products` bila ada. |
| **LLM sibuk/timeout, tetapi DB hidup** | `200` | `status: "success"`, `meta.is_fallback: true`, `matched_products: [...]` | Tetap tampilkan `answer` (ringkasan langsung dari DB) + kartu produk. Opsional: label kecil *"Mode data langsung"*. |
| **Produk tidak ditemukan / input < 2 karakter** | `200` | `status: "success"`, `meta.is_fallback: true`, `matched_products: []` | Tampilkan `answer` apa adanya (arahan sopan Bahasa Indonesia). |
| **Gangguan koneksi Supabase / Embedding** | `200` | `status: "error"`, `meta.is_fallback: true`, `matched_products: []` | Tampilkan bubble bernuansa peringatan + tombol *"Coba Lagi"*. |
| **Validasi gagal (mis. `message` > 1000 karakter)** | `422` | `{ "detail": [...] }` | Batasi `<input maxLength={1000}>` & nonaktifkan kirim saat input kosong. |
| **Endpoint katalog / history gagal baca DB** | `503` | `{ "detail": "Gagal membaca ..." }` | Tampilkan empty-state error ringan + tombol *"Muat Ulang"*. |
| **Server mati / jaringan putus / CORS** | Network Error | `fetch` melempar `TypeError` / `AbortError` | Tangkap di `catch`, tampilkan pesan koneksi terputus, dan ubah badge status ke *Offline*. |

### Tips UX Latensi & Loading State
- **Cloud API (`provider: "api"`):** rata-rata 1–4 detik (timeout server 30 detik).
- **Ollama Lokal (`provider: "local"`):** rata-rata 3–15 detik dan diproses antre 1-per-1 agar RAM lokal stabil (timeout server 60 detik).
- **Rekomendasi UI:** Nonaktifkan tombol **Kirim** selama `isSending === true`, tampilkan indikator *"StationeryIQ sedang mengetik…"*, dan gunakan client timeout minimal **65 detik** agar tidak memutus jawaban Ollama lokal sebelum selesai.

---

## 9. Uji Cepat Endpoint (`curl` & Swagger UI) & Checklist Deploy

### Uji Cepat dengan `curl`
```bash
# 1. Cek health & provider aktif
curl http://127.0.0.1:8000/api/v1/health

# 2. Ambil daftar kategori
curl http://127.0.0.1:8000/api/v1/categories

# 3. Filter produk ATK
curl "http://127.0.0.1:8000/api/v1/products?dataset_type=ATK&limit=5"

# 4. Cek barang stok habis/menipis
curl "http://127.0.0.1:8000/api/v1/products/low-stock?limit=10"

# 5. Kirim chat intent inventory
curl -X POST http://127.0.0.1:8000/api/v1/chat \
  -H "Content-Type: application/json" \
  -d '{"session_id":"test-01","message":"Cek stok seragam putih SD ukuran M"}'

# 6. Kirim chat intent general (bisnis)
curl -X POST http://127.0.0.1:8000/api/v1/chat \
  -H "Content-Type: application/json" \
  -d '{"session_id":"test-01","message":"Tips display toko saat tahun ajaran baru"}'

# 7. Ambil riwayat percakapan sesi
curl "http://127.0.0.1:8000/api/v1/chat/history?session_id=test-01&limit=10"
```

> **Catatan Pembaruan v2 (19 Des 2026):** Panduan lengkap kontrak endpoint terbaru (termasuk `X-Client-Id` isolasi multi-sesi, `X-Admin-Token` proteksi PIN, `inventory_crud` + `pending_action`, CRUD 3 tabel, impor/ekspor CSV/Excel, dan `/api/v1/llm/*`) dirangkum di **[`docs/CONTRACT.md`](CONTRACT.md)** dan tersedia interaktif melalui Swagger UI (`/docs`).

### Checklist Sebelum Go-Live (Produksi)
- [x] `frontend/config.js` otomatis memakai path relatif `""` (*same-origin*) di mode lokal (`http://127.0.0.1:8002` / `http://<IP-PC-Kasir>:8002`) maupun VPS (**`https://<domain-atau-ip-vps>`**), dan `http://127.0.0.1:8000` hanya untuk dev frontend terpisah (`5500`/`5173`/`4173`/`3000`).
- [x] `GET /api/v1/health` mengembalikan `status: "ok"`, `db: "supabase"`, `pin_required: true`, dan `missing_embeddings: 0` saat sudah terhubung penuh.
- [x] Tidak ada API key (`SUPABASE_SERVICE_ROLE_KEY`, `BYOK_API_KEY`, `ADMIN_PIN`, `AUTH_SECRET_KEY`) yang tersimpan di repository atau bundle frontend.
- [x] Input chat dibatasi `maxlength="1000"` dan terlindung *loading lock* dari klik ganda saat menunggu respons.
- [x] Header `Cache-Control: no-store, no-cache, must-revalidate` aktif pada aset `.html`, `.js`, dan `.css`.
