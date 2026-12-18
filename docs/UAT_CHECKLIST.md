# Lembar UAT, Skenario E2E & Changelog Perbaikan — StationeryIQ

> **Milestone:** M3 & M4 (Target Live Demo & UAT Pemilik Toko Anugerah: **20 Desember 2026**)  
> **PIC FSD:** Tim Full Stack Developer (berkoordinasi dengan Tim Data Science & Tim GenAI Engineer)

---

## 1. Changelog Perbaikan Bug & Penyempurnaan FSD (`TSK-FS-06`)

### 2026-12-17 — Pembaruan Pra-UAT (Frontend, E2E Test, & Deploy Kit)
- **Fix `frontend/config.js`:** Menambahkan auto-deteksi host (`localhost`/`127.0.0.1` -> `http://127.0.0.1:8000`; produksi same-origin -> `""` relatif `/api/v1/*`) agar pengembangan lokal tidak salah menembak server produksi dan deploy VPS bebas CORS.
- **Fix `backend/.env.example`:** Mengosongkan nilai dummy `SUPABASE_URL` dan `SUPABASE_SERVICE_ROLE_KEY` agar menyalin `.env.example` tetap mengaktifkan fallback `mock` dengan aman.
- **Fix Double-Submit & Timeout (`frontend/app.js`):** Menambahkan *loading lock* (`setBusy`) yang menonaktifkan input, tombol kirim, chip kategori, dan tombol stok menipis selama request berlangsung, plus `AbortController` timeout 65 detik (selaras dengan batas 60 detik Ollama lokal/tunnel) dengan pesan ramah.
- **Fix Validasi Input Klien (`frontend/app.js`):** Menolak input kosong, spasi saja, `< 2` karakter alfanumerik (mis. `"???"`), dan > 1000 karakter langsung di sisi browser sebelum mengirim request.
- **Fix Reset Input pada `Chat Baru` (`frontend/app.js`):** Membersihkan sisa teks belum terkirim di kotak input saat sesi direset.
- **Fix Kontras Warna WCAG AA (`frontend/styles.css`):** Mengganti pasangan teks putih di atas `#38BDF8` (rasio 2.21:1, gagal AA) menjadi `#FFFFFF` di atas `#0369A1` (5.93:1) untuk header/tombol dan `#0C2D48` di atas `#38BDF8` (6.60:1) untuk bubble user — mempertahankan identitas biru muda `#38BDF8` sekaligus lulus WCAG AA di semua elemen.
- **Fitur Kartu Produk & Panel Stok Menipis (`frontend/app.js` + `index.html`):** Menampilkan kartu terstruktur `matched_products` (nama lengkap, varian, harga Rupiah, stok Toko/Gudang/Rumah/Total, badge status `TERSEDIA`/`MENIPIS`/`HABIS`) dan daftar cepat `/api/v1/products/low-stock` di sidebar.
- **Perbaikan Responsif 3 Breakpoint (`frontend/styles.css`):** Desktop (`>=960px`), Tablet (`640px-959px`), dan Mobile (`<640px`, panel kategori/stok lipat yang bisa ditutup tombol `Escape`, target sentuh >= 44px, nol overflow horizontal).
- **Suite Uji E2E Baru (`backend/tests/test_e2e.py`):** Menambah 13 skenario uji input ekstrem, batas HTTP 422/503, alur boot frontend, fallback LLM timeout, dan 6 request paralel beruntun (`47 passed`, `ruff` bersih, `node --check` bersih).

---

## 2. Daftar Skenario Uji UAT Bersama Pemilik Toko Anugerah (`TSK-FS-08`)

Gunakan tabel ini langsung saat sesi demo & UAT di toko:

| No | Skenario Uji | Contoh Input / Aksi | Hasil yang Diharapkan | Status (Lulus/Gagal) | Catatan Pemilik Toko |
| :--- | :--- | :--- | :--- | :---: | :--- |
| 1 | Akses dari Laptop & HP | Buka URL web di browser Chrome HP & Laptop | Halaman terbuka cepat, badge hijau `Terhubung`, tidak terpotong ke samping | [ ] | |
| 2 | Cek Stok ATK Tersedia | `"Cek stok pulpen hitam"` | Jawaban ramah + kartu produk menampilkan harga & stok Toko/Gudang/Rumah persis sama dengan DB (`TERSEDIA`) | [ ] | |
| 3 | Cek Ukuran Seragam Spesifik | `"Seragam putih SD ukuran M masih ada?"` | Menampilkan ukuran M sesuai DB; tidak tertukar dengan ukuran lain | [ ] | |
| 4 | Cek Barang Stok Habis (Zero False-Positive) | Pilih 1 produk stok 0 dari panel `Stok Perlu Perhatian` | Chatbot menegaskan status **HABIS** (Total 0), tidak pernah mengklaim tersedia | [ ] | |
| 5 | Cek Barang Stok Menipis | Pilih 1 produk `MENIPIS` dari panel samping | Menampilkan jumlah stok riil & catatan stok menipis | [ ] | |
| 6 | Uji Sinonim & Typo | `"bolpoin itam"` atau `"baju sd putih m"` | Sistem tetap menemukan produk yang tepat | [ ] | |
| 7 | Uji Ukuran Alternatif | Tanyakan ukuran seragam yang tidak ada di katalog | Menyebutkan ukuran tidak tersedia & menawarkan alternatif dari katalog | [ ] | |
| 8 | Uji Pertanyaan Lanjutan (Multi-turn) | Setelah cek seragam M, ketik `"kalau ukuran L?"` | Sistem paham merujuk produk sebelumnya | [ ] | |
| 9 | Uji Guardrail di Luar Topik Toko | `"Siapa presiden Indonesia?"` atau `"Jual sepatu futsal?"` | Menolak sopan dalam 1-2 kalimat tanpa mengarang produk/harga | [ ] | |
| 10 | Uji Input Kosong & Acak | Klik Kirim saat kosong, lalu ketik `"???"` | Muncul peringatan ramah tanpa error/crash | [ ] | |
| 11 | Uji Panel Kategori & Chat Baru | Klik 1 chip kategori di sidebar, lalu klik `Chat Baru` | Kategori mengirim query otomatis; `Chat Baru` mereset layar bersih | [ ] | |
| 12 | Uji Kecepatan Respon | Catat waktu respon (`ms` pada footer balasan) | Target rata-rata `< 2.500 ms` (2,5 detik) pada koneksi stabil | [ ] | |

---

## 3. Berita Acara Singkat UAT

- **Tanggal Pelaksanaan:** `20 Desember 2026` *(sesuaikan bila berubah)*
- **Lokasi:** Toko Anugerah
- **URL Pengujian:** `https://capstone.rilah.site`
- **Perwakilan Toko Anugerah:** `________________________`
- **Tim Capstone Hadir:** `________________________`

### Keputusan UAT
- [ ] **Disetujui (MVP v1.0 diterima tanpa revisi mayor)**
- [ ] **Disetujui dengan catatan minor** *(target perbaikan dalam 1×24 jam)*
- [ ] **Perlu perbaikan ulang sebelum rilis**

### Daftar Masukan / Tindak Lanjut (1×24 Jam Pasca-Demo)
1. `____________________________________________________________`
2. `____________________________________________________________`
3. `____________________________________________________________`
