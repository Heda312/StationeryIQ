# Lembar UAT, Skenario E2E & Changelog Perbaikan — StationeryIQ

> **Milestone:** M3 & M4 (Target Live Demo & UAT Pemilik Toko Anugerah: **20 Desember 2026**)  
> **URL Pengujian:** **`http://127.0.0.1:8002`** *(PC kasir)* / **`http://<IP-PC-Kasir>:8002`** *(HP Wi-Fi)* atau **`https://<domain-atau-ip-vps>`** *(bila sudah di VPS)*  
> **PIC FSD:** Tim Full Stack Developer (berkoordinasi dengan Tim Data Science & Tim GenAI Engineer)

---

## 1. Changelog Pembaruan Utama

### 2026-12-19 — Rilis Produksi v2 (Dashboard Admin, Safe CRUD, Auth PIN, Multi-Sesi, & Docker)
- **Dashboard & Manajemen Inventaris (`frontend/`):** Redesign UI dengan dashboard KPI real-time (801 varian / 24 kategori aktif), grafik Chart.js (stok per kategori 3 lokasi & kesehatan stok), tabel *Stok Kritis*, CRUD 3 tabel, penyesuaian stok cepat (`+ Restock`), Light/Dark mode, dan cache-busting + header `no-store`.
- **Impor / Ekspor CSV & Excel (`backend/app/inventory_service.py`):** Pratinjau 2 tahap dengan batas upload 5 MB, sinkronisasi embedding otomatis, serta proteksi *CSV/Excel formula injection* saat ekspor.
- **Safe Chatbot CRUD (`backend/app/rag/crud_actions.py`):** Intent baru `inventory_crud` yang menghasilkan kartu konfirmasi server-side (`pending_action`) sebelum mengubah database.
- **Proteksi PIN Admin & Keamanan (`backend/app/auth.py`, `backend/app/main.py`):** Hashing `PBKDF2-HMAC-SHA256` (310.000 iterasi), brute-force lockout 5× gagal / 5 menit, ganti PIN, timeout sesi dapat diatur (1–120 menit, default 10 menit), revokasi token, HTTP security headers, dan rate limiter per `(IP, client_id)`.
- **Multi-Sesi Anonim & Auto-Rotasi (`backend/app/sessions.py`):** Isolasi riwayat chat, pending action CRUD, dan pratinjau impor per browser (`X-Client-Id` / cookie), panel *Riwayat* & tombol *Ganti Sesi*, serta auto-rotasi sesi setiap 15 request.
- **AI Provider/Model Switcher & Docker All-in-One:** Endpoint `/api/v1/llm/config` & `/api/v1/llm/models`, serta `Dockerfile` + `docker-compose.yml` (port `8002`) yang membundel container `ollama` privat dengan auto-pull `qwen3-embedding:0.6b`.
- **Suite Uji Lengkap (`backend/tests/`):** Ditambahkan `test_inventory_and_crud.py` & `test_multi_session_and_docker.py` (total **68 test cases**).

### 2026-12-17 — Pembaruan Pra-UAT (Frontend, E2E Test, & Dokumentasi)
- Auto-deteksi host di `frontend/config.js`, perbaikan fallback mode mock di `backend/.env.example`, validasi input ekstrem (`backend/tests/test_e2e.py`), *loading lock*, timeout 65 detik, serta penyusunan `USER_MANUAL.md` dan `UAT_CHECKLIST.md`.

---

## 2. Daftar Skenario Uji UAT Bersama Pemilik Toko Anugerah

| No | Skenario Uji | Contoh Input / Aksi | Hasil yang Diharapkan | Status (Lulus/Gagal) | Catatan Pemilik Toko |
| :--- | :--- | :--- | :--- | :---: | :--- |
| 1 | Akses Dashboard (Desktop & HP) | Jalankan shortcut Desktop **`StationeryIQ`** → buka `http://127.0.0.1:8002` di PC & `http://<IP-PC-Kasir>:8002` di HP *(atau URL VPS)* | Badge hijau `Terhubung (Supabase)`, KPI & grafik tampil, tanpa overflow horizontal | [ ] | |
| 2 | Pencarian & Filter Katalog | Cari produk di header atau menu *Manajemen Inventory* & filter status/kategori | Tabel menampilkan stok Toko/Gudang/Rumah/Total sesuai Supabase | [ ] | |
| 3 | Cek Stok & Ukuran via Asisten AI | Buka *Asisten AI* → `"Cek stok seragam putih SD ukuran M"` | Jawaban ramah + kartu produk akurat; tidak tertukar ukuran lain | [ ] | |
| 4 | Zero False-Positive Stok Habis | Pilih 1 produk berstatus `HABIS` lalu tanya di Asisten AI | Menegaskan stok **HABIS** (Total 0), tidak mengklaim tersedia | [ ] | |
| 5 | Uji Sinonim, Typo, & Follow-up | `"bolpoin itam"`, lalu setelah cek seragam M ketik `"kalau ukuran L?"` | Tetap menemukan produk tepat & memahami konteks pertanyaan lanjutan | [ ] | |
| 6 | Uji Guardrail di Luar Topik Toko | `"Siapa presiden Indonesia?"` atau `"Jual sepatu futsal?"` | Menolak sopan tanpa mengarang produk/harga | [ ] | |
| 7 | Proteksi PIN & Operasi CRUD | Klik `+ Restock` saat terkunci → masukkan PIN → ubah stok lalu kunci kembali | Ditolak sebelum unlock; berhasil setelah unlock; hitung mundur sesi tampil | [ ] | |
| 8 | Safe Chatbot CRUD | Ketik `"Tambah stok pulpen ... 5 di toko"` di chat | Muncul kartu konfirmasi *Sebelum → Sesudah*; DB hanya berubah setelah klik Konfirmasi | [ ] | |
| 9 | Ekspor & Pratinjau Impor CSV/Excel | Klik Ekspor `.xlsx`, lalu uji unggah template di modal Impor | File terunduh rapi; pratinjau menampilkan jumlah baris baru/update/error | [ ] | |
| 10 | Multi-Sesi & Riwayat Chat | Buka di 2 browser/incognito → cek panel *Riwayat* | Riwayat masing-masing perangkat terpisah dan tidak saling terlihat | [ ] | |
| 11 | Mode Terang/Gelap & Responsif | Klik ikon tema & buka menu samping di HP | Kedua tema terbaca jelas; navigasi HP membuka & menutup mulus | [ ] | |
| 12 | Input Kosong & Kecepatan Respon | Kirim pesan kosong / `"???"` & catat waktu respon (`ms`) | Muncul peringatan ramah tanpa crash; respon cepat & stabil | [ ] | |

---

## 3. Berita Acara Singkat UAT

- **Tanggal Pelaksanaan:** `20 Desember 2026` *(sesuaikan bila berubah)*
- **Lokasi:** Toko Anugerah
- **URL Pengujian:** `http://127.0.0.1:8002` / `http://<IP-PC-Kasir>:8002` *(atau `https://<domain-atau-ip-vps>`)*
- **Perwakilan Toko Anugerah:** `________________________`
- **Tim Capstone Hadir:** `________________________`

### Keputusan UAT
- [ ] **Disetujui (MVP diterima tanpa revisi mayor)**
- [ ] **Disetujui dengan catatan minor** *(target perbaikan dalam 1×24 jam)*
- [ ] **Perlu perbaikan ulang sebelum rilis**

### Daftar Masukan / Tindak Lanjut (1×24 Jam Pasca-Demo)
1. `____________________________________________________________`
2. `____________________________________________________________`
3. `____________________________________________________________`
