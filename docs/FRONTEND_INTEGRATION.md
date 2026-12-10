# Panduan Integrasi Frontend — StationeryIQ Backend API

Dokumen ini adalah panduan praktis bagi tim **Frontend / Full Stack** untuk menghubungkan aplikasi web (React/Vite, Next.js, Vue, maupun HTML/JS statis) ke backend **StationeryIQ (Toko Anugrah)**.

---

## 1. Menjalankan Backend & Base URL

Jalankan backend dari folder `backend/`:

```bash
cd backend
uvicorn main:app --reload --port 8000
```

- **Base URL Lokal:** `http://127.0.0.1:8000` (atau `http://localhost:8000`)
- **Swagger UI Interaktif (coba endpoint langsung):** `http://127.0.0.1:8000/docs`
- **OpenAPI JSON Schema:** `http://127.0.0.1:8000/openapi.json`

### Mode AI Backend (Dual-Mode: Local Ollama & Cloud API)
Backend mendukung tepat **2 mode provider** (`"local"` dan `"api"`) untuk **Embedding** maupun **LLM**, diatur lewat `backend/.env`:
- **Mode `"local"` (Default — Ollama):** Pastikan service Ollama aktif di mesin lokal (`ollama serve` di `http://127.0.0.1:11434`) dengan model default `qwen3-embedding:0.6b` (1024-dim) untuk embedding dan `qwen2.5:0.5b` untuk LLM.
- **Mode `"api"` (Cloud OpenAI-Compatible):** Ubah `EMBEDDING_PROVIDER=api` dan/atau `LLM_PROVIDER=api` di `backend/.env` beserta `API_*_BASE_URL`, `API_*_API_KEY`, dan `API_*_MODEL` (mis. Google Gemini, Groq, atau OpenAI). Frontend tidak perlu tahu API key — cukup panggil endpoint backend seperti biasa.

### Konfigurasi Environment di Frontend
Simpan Base URL di satu tempat pada project frontend kamu:

- **Vite (`frontend/.env`):**
  ```env
  VITE_API_BASE_URL=http://127.0.0.1:8000
  ```
- **Next.js (`frontend/.env.local`):**
  ```env
  NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000
  ```
- **Vanilla HTML/JS (`frontend/config.js`):**
  ```js
  window.STATIONERYIQ_API = "http://127.0.0.1:8000";
  ```

### Konfigurasi CORS (Bebas Hambatan di Lokal, Ketat di Produksi)
- **Saat Development Lokal:** Selama `ALLOWED_ORIGINS` di `backend/.env` berisi `localhost` / `127.0.0.1` (default), backend otomatis mengizinkan **semua port lokal** (`localhost:5173`, `localhost:5174`, `localhost:3000`, `127.0.0.1:5500`, dll.) sehingga kamu tidak akan terkena blokir CORS meskipun port dev server berubah.
- **Saat Deploy Produksi:** Set `ALLOWED_ORIGINS` di dashboard Render/PaaS ke domain frontend produksi persis tanpa slash di akhir, misalnya:
  ```env
  ALLOWED_ORIGINS=https://stationeryiq.vercel.app
  ```

---

## 2. Ringkasan Seluruh Endpoint

Gunakan endpoint **`/api/v1/*`** untuk pengembangan fitur frontend baru. Endpoint *Legacy* tetap aktif agar `frontend/app.js` lama tidak rusak.

| Method & Path | Fungsi Utama di UI Frontend |
| :--- | :--- |
| `GET /api/v1/health` | Indikator status koneksi server (`terhubung` / `mode db` / provider & nama model Embedding + LLM yang aktif). |
| `POST /api/v1/chat` | Mengirim pesan chat karyawan & menerima jawaban AI + daftar kartu produk (`matched_products`). |
| `GET /api/v1/chat/history` | Memuat ulang riwayat percakapan berdasarkan `session_id` saat halaman di-refresh. |
| `GET /api/v1/categories` | Mengambil daftar kategori unik (`Alat Tulis`, `Baju`, `Celana`, dll.) untuk chip/sidebar filter. |
| `GET /api/v1/products` | Mencari/menampilkan daftar katalog stok dengan filter `q`, `category`, `dataset_type` (`ATK`/`SERAGAM`), dan `limit`. |
| `GET /api/v1/products/low-stock` | Menampilkan daftar barang yang stoknya **HABIS** atau **MENIPIS** untuk panel notifikasi pemilik toko. |
| *(Legacy)* `GET /health`, `GET /stok`, `GET /kategori`, `POST /chat` | Dipertahankan untuk kompatibilitas mundur dengan skeleton awal `frontend/`. |

---

## 3. Kontrak Data TypeScript (`types/stationeryiq.ts`)

Jika frontend menggunakan **TypeScript (React / Next.js / Vue)**, salin tipe berikut langsung ke project frontend:

```ts
export type StockStatus = "TERSEDIA" | "MENIPIS" | "HABIS";
export type AIProvider = "local" | "api"; // "local" = Ollama, "api" = Cloud API OpenAI-compatible
export type EmbeddingProvider = AIProvider;
export type LLMProvider = AIProvider;

export interface HealthResponse {
  status: "ok";
  db: "supabase" | "mock";
  embedding_provider: EmbeddingProvider;
  embedding_model: string;       // mis. "qwen3-embedding:0.6b" atau "gemini-embedding-001"
  llm_provider: LLMProvider;
  llm_model: string;             // mis. "qwen2.5:0.5b" atau "gemini-2.5-flash"
}

export interface InventoryProduct {
  variant_id: string;
  product_id: string;
  dataset_type: "ATK" | "SERAGAM" | string;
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

export interface ChatRequest {
  session_id?: string | null;
  message: string;
  llm?: {
    provider?: LLMProvider;
    model?: string;
    base_url?: string;
    api_key?: string;
  } | null;
}

export interface ChatMeta {
  model: string;
  provider: LLMProvider;
  latency_ms: number;
  is_fallback: boolean;
}

export interface ChatResponse {
  status: "success" | "error";
  answer: string;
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

export interface LowStockResponse {
  count: number;
  items: InventoryProduct[];
}
```

---

## 4. Manajemen `session_id` (Agar Chat Punya Konteks Percakapan)

Backend otomatis mengingat **4 giliran percakapan terakhir** untuk setiap `session_id` yang dikirim ke `POST /api/v1/chat`. Ini memungkinkan kasir/staf bertanya secara natural berurutan:
1. User: *"Cek stok seragam putih SD pendek"*
2. User: *"Kalau ukuran M ada berapa?"* -> Backend otomatis menggabungkan konteks pertanyaan sebelumnya!

### Pola Implementasi `session_id` di Browser (`localStorage`)

```ts
const SESSION_STORAGE_KEY = "stationeryiq_session_id";

export function getOrCreateSessionId(): string {
  let sessionId = localStorage.getItem(SESSION_STORAGE_KEY);
  if (!sessionId) {
    sessionId = `anugrah-${crypto.randomUUID()}`;
    localStorage.setItem(SESSION_STORAGE_KEY, sessionId);
  }
  return sessionId;
}

/** Panggil fungsi ini saat user menekan tombol "Percakapan Baru / Reset Chat" */
export function resetSessionId(): string {
  const nextId = `anugrah-${crypto.randomUUID()}`;
  localStorage.setItem(SESSION_STORAGE_KEY, nextId);
  return nextId;
}
```

---

## 5. Modul API Client Siap Pakai (`services/stationeryApi.ts`)

Salin helper ini ke frontend untuk memanggil seluruh fitur backend dengan bersih:

```ts
const API_BASE = (
  import.meta?.env?.VITE_API_BASE_URL ||
  "http://127.0.0.1:8000"
).replace(/\/$/, "");

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers || {}),
    },
    ...init,
  });

  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const errBody = await res.json();
      if (errBody?.detail) {
        detail = typeof errBody.detail === "string"
          ? errBody.detail
          : JSON.stringify(errBody.detail);
      }
    } catch {
      // Gunakan fallback status HTTP
    }
    throw new Error(detail);
  }

  return res.json() as Promise<T>;
}

export const stationeryApi = {
  /** 1. Cek status server & provider aktif */
  getHealth() {
    return requestJson<HealthResponse>("/api/v1/health");
  },

  /** 2. Kirim pesan ke RAG Copilot (opsional switch 'local' Ollama vs 'api' Cloud per request) */
  sendChat(message: string, sessionId?: string, providerOverride?: LLMProvider) {
    const body: ChatRequest = {
      session_id: sessionId,
      message: message.trim(),
      ...(providerOverride ? { llm: { provider: providerOverride } } : {}),
    };
    return requestJson<ChatResponse>("/api/v1/chat", {
      method: "POST",
      body: JSON.stringify(body),
    });
  },

  /** 3. Ambil riwayat chat sesi (catatan: dikembalikan terbaru -> terlama, balik dengan .reverse() untuk UI chat) */
  async getChatHistory(sessionId: string, limit = 20) {
    const params = new URLSearchParams({
      session_id: sessionId,
      limit: String(limit),
    });
    const data = await requestJson<ChatHistoryResponse>(`/api/v1/chat/history?${params}`);
    return {
      ...data,
      // Balik urutan agar mudah dirender dari atas (lama) ke bawah (terbaru) di layar chat
      chronologicalItems: [...data.items].reverse(),
    };
  },

  /** 4. Ambil daftar kategori untuk chip/filter */
  getCategories() {
    return requestJson<CategoriesResponse>("/api/v1/categories");
  },

  /** 5. Cari produk / filter katalog */
  getProducts(params?: { q?: string; category?: string; dataset_type?: "ATK" | "SERAGAM"; limit?: number }) {
    const search = new URLSearchParams();
    if (params?.q) search.set("q", params.q);
    if (params?.category) search.set("category", params.category);
    if (params?.dataset_type) search.set("dataset_type", params.dataset_type);
    if (params?.limit) search.set("limit", String(params.limit));
    const qs = search.toString();
    return requestJson<ProductsResponse>(`/api/v1/products${qs ? `?${qs}` : ""}`);
  },

  /** 6. Ambil daftar produk yang stoknya HABIS atau MENIPIS */
  getLowStock(limit = 50) {
    return requestJson<LowStockResponse>(`/api/v1/products/low-stock?limit=${limit}`);
  },
};
```

---

## 6. Contoh Payload & Rekomendasi Tampilan UI

### A. Cek Status Server & Model Aktif (`GET /api/v1/health`)

**Response (`200 OK`):**
```json
{
  "status": "ok",
  "db": "supabase",
  "embedding_provider": "local",
  "embedding_model": "qwen3-embedding:0.6b",
  "llm_provider": "local",
  "llm_model": "qwen2.5:0.5b"
}
```
> **Tips UI:** Tampilkan badge status koneksi (mis. `Terhubung · Ollama (qwen2.5:0.5b)` atau `Terhubung · Cloud API (gemini-2.5-flash)`) dari field `llm_provider` dan `llm_model`.

### B. Mengirim Chat (`POST /api/v1/chat`)

**Request (Default mengikuti `backend/.env`):**
```json
{
  "session_id": "toko-anugrah-01",
  "message": "Cek stok seragam putih SD ukuran M"
}
```

**Request Opsional (Switch cepat ke Cloud API / Ollama lokal per request tanpa kirim API key dari browser):**
```json
{
  "session_id": "toko-anugrah-01",
  "message": "Cek stok seragam putih SD ukuran M",
  "llm": {
    "provider": "api"
  }
}
```

**Response (`200 OK`):**
```json
{
  "status": "success",
  "answer": "Stok Seragam Putih Pendek ukuran M saat ini TERSEDIA sebanyak 12 pcs (Toko: 5, Gudang: 7, Rumah: 0) dengan harga Rp45.000.",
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
    "model": "qwen2.5:0.5b",
    "provider": "local",
    "latency_ms": 840,
    "is_fallback": false
  }
}
```

### Tips UX Rendering di Bubble Chat:
1. **Tampilkan teks utama** dari `response.answer` (mendukung baris baru `\n`, gunakan CSS `white-space: pre-line` atau Markdown renderer).
2. **Render Kartu Produk Pendamping (`matched_products`)** di bawah bubble jawaban jika `matched_products.length > 0`:
   - Judul Kartu: `${item.brand_or_name} — ${item.variant_value}`
   - Format Harga di Frontend:
     ```ts
     const formatRupiah = (n: number) =>
       new Intl.NumberFormat("id-ID", { style: "currency", currency: "IDR", maximumFractionDigits: 0 }).format(n);
     ```
   - Warna Badge `stock_status`:
     - `"TERSEDIA"` -> Hijau (`#16A34A`)
     - `"MENIPIS"` -> Kuning/Oranye (`#D97706`)
     - `"HABIS"` -> Merah (`#DC2626`)
   - Rincian Lokasi Stok:
     - Jika `dataset_type === "ATK"`, tampilkan `Toko: ${stock_store} | Gudang: ${stock_inv}`
     - Jika `dataset_type === "SERAGAM"`, tampilkan `Toko: ${stock_store} | Rumah: ${stock_home}`

---

## 7. Penanganan Kondisi Khusus & Error Handling

Backend dirancang **tahan gagal (*graceful degradation*)** agar kasir tetap bisa bekerja walau LLM sedang sibuk/offline:

| Kondisi | Nilai Respons dari `/api/v1/chat` | Apa yang Harus Dilakukan Frontend? |
| :--- | :--- | :--- |
| **Normal (AI + DB sukses)** | `status: "success"`, `meta.is_fallback: false` | Tampilkan `answer` + kartu `matched_products`. |
| **LLM (Ollama / Cloud API) sibuk/offline, tapi DB hidup** | `status: "success"`, `meta.is_fallback: true`, `matched_products: [...]` | Tetap tampilkan `answer` (berisi ringkasan stok langsung dari DB) + kartu `matched_products`. Opsional: tampilkan label kecil *"Mode data langsung"*. |
| **Produk tidak ditemukan / input terlalu pendek** | `status: "success"`, `meta.is_fallback: true`, `matched_products: []` | Tampilkan `answer` apa adanya (berisi arahan sopan dalam Bahasa Indonesia). |
| **Gangguan koneksi ke Supabase / Embedding (Ollama mati atau Cloud API error)** | `status: "error"`, `meta.is_fallback: true` (HTTP `200`) | Tampilkan `answer` dengan gaya pesan peringatan (kuning/merah lembut) + tombol *"Coba Lagi"*. |
| **Input melebihi 1000 karakter** | HTTP `422 Unprocessable Entity` | Batasi `<input maxLength={1000}>` di sisi frontend. |
| **Server backend mati / jaringan terputus** | `fetch` melempar `TypeError` / HTTP `503` | Tangkap di `catch`, tampilkan *"Tidak dapat terhubung ke server StationeryIQ"* dan perbarui badge status menjadi offline. |
