# Buku Panduan Pengguna (User Manual)
## StationeryIQ — Dashboard Inventaris & Asisten AI Toko Anugerah

> **Versi:** 2.0 (Live Production)  
> **Alamat Web:** **https://stationeryiq.heda.my.id/**  
> **Untuk:** Pemilik Toko, Kasir, dan Staf Toko Anugerah  
> **Perangkat:** HP (Android/iPhone), Tablet, maupun Komputer/Laptop (Chrome, Safari, atau Edge)

---

## 1. Apa itu StationeryIQ?

**StationeryIQ** adalah aplikasi web untuk memantau dan mengelola inventaris **Toko Anugerah** (Alat Tulis Kantor / ATK & Seragam Sekolah) secara *real-time*. Anda bisa:
- Memantau ringkasan **Total SKU/Varian, Total Unit Stok 3 Lokasi (Toko, Gudang, Rumah), Estimasi Nilai Stok (IDR)**, dan daftar **Stok Menipis / Habis**.
- Menambah, mengubah, menyesuaikan stok cepat (`+ Restock`), menghapus produk, serta **Impor / Ekspor CSV & Excel (`.xlsx`)**.
- Bertanya ke **Asisten AI** dengan bahasa sehari-hari untuk cek stok, harga, ukuran seragam, saran operasional toko, maupun mengusulkan perubahan stok dengan **kartu konfirmasi yang aman**.

| Tampilan Desktop (`1280×800`) | Tampilan Mobile (`375×812`) |
| :---: | :---: |
| ![Dashboard Live Desktop](design/ui-desktop.png) | ![Dashboard Live Mobile](design/ui-mobile.png) |

---

## 2. Membuka & Mengenal Bagian Layar

1. Buka **https://stationeryiq.heda.my.id/** di browser Anda.
2. Periksa badge status di bagian atas:
   - **Hijau (`Terhubung (Supabase)`)**: aplikasi tersambung ke database stok *real-time*.
3. **Menu Samping (di HP: klik tombol menu garis tiga `☰` di kiri atas):**
   - **Dashboard:** ringkasan KPI, grafik *Distribusi Stok per Kategori Teratas* (filter: Semua Katalog / ATK Saja / Seragam Saja), donut *Kesehatan Stok*, tabel *Stok Kritis & Perlu Perhatian*, dan pintasan *Total Kategori Aktif*.
   - **Manajemen Inventory:** tabel katalog lengkap dengan pencarian, filter kategori/jenis/status stok, tombol `+ Restock`, Edit, Hapus, dan Ekspor CSV/Excel.
   - **Stok Menipis:** fokus daftar barang berstatus **MENIPIS** atau **HABIS** untuk mempermudah restock.
   - **Asisten AI (Penuh):** membuka chat AI dalam mode layar penuh.
   - **Aksi Cepat:** `Tambah Barang Baru`, `Impor CSV / Excel`, `Pengaturan AI & Model`, dan `Pengaturan Keamanan & PIN`.
4. **Header Atas:** pencarian cepat barang/SKU, status koneksi, tombol **PIN Admin** (`Terkunci (PIN)` / hitung mundur sesi aktif), tombol **Mode Terang / Gelap**, dan tombol **`Asisten AI`** untuk membuka panel chat samping (*Sidekick*).

---

## 3. Keamanan PIN Admin (Untuk Aksi Ubah Data)

Demi mencegah perubahan stok yang tidak disengaja, aksi **Tambah, Edit, Penyesuaian Stok (`+ Restock`), Hapus, Impor, Sinkronisasi Embedding, dan Konfirmasi Perubahan lewat Chatbot** dilindungi oleh **PIN Admin**:
1. Klik tombol **`Terkunci (PIN)`** di bagian atas (atau langsung klik aksi ubah data — jendela PIN akan muncul).
2. Masukkan PIN Admin untuk membuka sesi sementara (default **10 menit** dengan hitung mundur di layar).
3. Saat selesai bekerja, klik tombol kunci kembali agar sesi langsung aman.
4. Melalui menu **Pengaturan Keamanan & PIN**, admin dapat **mengganti PIN** (tersimpan aman dalam bentuk hash) dan **mengatur durasi timeout sesi** (1–120 menit).

---

## 4. Menggunakan Asisten AI & Safe Chatbot CRUD

### A. Cek Stok, Harga, & Ukuran Seragam
Klik tombol **`Asisten AI`** (panel samping) atau menu **`Asisten AI (Penuh)`**, lalu ketik pertanyaan alami:
- *"Cek stok pulpen hitam"*
- *"Seragam putih SD ukuran M masih ada?"*
- *"Buku tulis Sinar Dunia harga berapa?"*
- *"Kalau ukuran L ada berapa?"* *(pertanyaan lanjutan otomatis dipahami)*

### B. Mengubah Stok Lewat Chat (Aman dengan Konfirmasi)
Anda dapat mengetik perintah seperti:
- *"Tambah stok pulpen Standard AE7 hitam 10 di toko"*
- *"Ubah harga buku tulis Sinar Dunia 38 lembar jadi 4500"*

Chatbot **tidak langsung mengubah database**, melainkan menampilkan **Kartu Konfirmasi** berisi perbandingan data *Sebelum → Sesudah*:
- Klik **Konfirmasi** (masukkan PIN jika sesi masih terkunci) untuk menyimpan ke database.
- Klik **Batal** jika ingin membatalkan usulan.

### C. Riwayat Chat, Ganti Sesi, & Rotasi Otomatis
- Klik ikon **Riwayat** di panel AI untuk melihat percakapan sebelumnya milik browser Anda saja (setiap perangkat otomatis terisolasi tanpa perlu buat akun/login).
- Demi menjaga performa dan efisiensi token, setiap percakapan otomatis membuka sesi baru setelah **15 pertanyaan**.
- Klik **Ganti Sesi** atau **Chat Baru** kapan saja untuk memulai percakapan bersih.

---

## 5. Impor & Ekspor Massal (CSV / Excel)

1. **Ekspor Data:** Dari menu *Manajemen Inventory*, klik **Ekspor** untuk mengunduh katalog dalam format **Excel (`.xlsx`)** atau **CSV**.
2. **Impor Data (2 Tahap Aman):**
   - Klik **`Impor CSV / Excel`** → unduh template bila perlu.
   - Unggah file `.csv` atau `.xlsx` (maksimal **5 MB**).
   - Periksa hasil **Pratinjau** (jumlah data baru, update, dan baris error jika ada).
   - Bila sudah sesuai, klik **Simpan / Commit** (memerlukan sesi PIN terbuka).

---

## 6. Membaca Status Stok

| Status | Warna | Arti |
| :--- | :--- | :--- |
| **TERSEDIA** | Hijau | Total stok aman (di atas batas minimum `min_stock`) |
| **MENIPIS** | Kuning | Total stok mendekati habis (`0 < total <= min_stock`) — perlu dijadwalkan restock |
| **HABIS** | Merah | Total stok **0** di seluruh lokasi (Toko, Gudang, Rumah) |

---

## 7. Pemecahan Masalah (Troubleshooting)

| Masalah yang Muncul | Cara Mengatasi |
| :--- | :--- |
| Tampilan masih versi lama setelah ada pembaruan | Tekan `Ctrl + Shift + R` (*hard refresh*) di komputer, atau muat ulang halaman di HP. |
| Status server berwarna merah / gagal memuat data | Periksa koneksi internet toko, tunggu 10 detik, lalu muat ulang halaman. |
| Salah PIN berkali-kali (terkunci sementara) | Sistem keamanan mengunci percobaan selama 5 menit (`429`) setelah 5× gagal berturut-turut. Tunggu hingga masa kunci selesai lalu coba kembali. |
| Jawaban AI bertuliskan *data stok langsung dari katalog* | Layanan AI sedang sibuk/timeout; angka stok & harga yang tampil tetap **asli dari database** dan akurat. |
| Barang baru belum muncul di hasil pencarian chat | Buka menu PIN lalu jalankan sinkronisasi embedding dari dashboard agar vektor pencarian langsung diperbarui. |

---

## 8. Lampiran Teknis: Struktur Katalog Data (Untuk Kolaborasi Data Science)

1. **`products`**: `product_id`, `dataset_type` (`ATK` | `SERAGAM`), `category`, `base_name`, `category_synonyms`
2. **`product_variants`**: `variant_id`, `product_id`, `brand_or_name`, `variant_value`, `variant_type` (`variant_name` | `size`), `price`, `min_stock`, `search_document`, `fts`, `embedding` (`vector(1024)`)
3. **`inventory_stocks`**: `variant_id`, `stock_source` (`stock_store` | `stock_inv` | `stock_home`), `quantity`

> Pembaruan stok di `inventory_stocks` langsung terbaca *real-time* tanpa membuat ulang embedding. Penambahan/perubahan nama produk melalui UI atau impor CSV/Excel otomatis menyinkronkan embedding.

---

**Kontak Dukungan Tim Capstone StationeryIQ:**  
Jika menemukan kendala teknis atau ketidaksesuaian stok saat penggunaan di toko, silakan catat nama barang dan tangkapan layar (*screenshot*) lalu hubungi tim pengembang (Full Stack Developer / Data Science / GenAI Engineering).
