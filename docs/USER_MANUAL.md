# Buku Panduan Pengguna (User Manual)
## StationeryIQ — Asisten Cek Stok & Harga Toko Anugerah

> **Versi:** 1.0 (MVP)  
> **Untuk:** Pemilik Toko, Kasir, dan Staf Toko Anugerah  
> **Perangkat:** HP (Android/iPhone), Tablet, maupun Komputer/Laptop (lewat browser Chrome, Safari, atau Edge)

---

## 1. Apa itu StationeryIQ?

**StationeryIQ** adalah asisten chat untuk membantu Anda mengecek **stok barang, harga jual, lokasi penyimpanan (Toko, Gudang, Rumah), serta ukuran seragam sekolah** di Toko Anugerah menggunakan bahasa sehari-hari.

Anda tidak perlu menghafal kode barang — cukup ketik seperti berbicara biasa, misalnya:
- *"Cek stok pulpen hitam"*
- *"Seragam putih SD ukuran M masih ada?"*
- *"Harga buku tulis Sinar Dunia berapa?"*

---

## 2. Cara Membuka Aplikasi

1. Pastikan HP atau komputer terhubung ke internet (Wi-Fi toko atau paket data).
2. Buka browser (Google Chrome / Safari / Microsoft Edge).
3. Ketik alamat web aplikasi StationeryIQ sesuai yang diberikan pengelola toko (mis. `https://<domain-aplikasi>`).
4. Periksa indikator status di pojok kanan atas:
   - **Hijau (`Terhubung`)**: aplikasi siap digunakan.
   - **Merah (`Server tidak terjangkau`)**: cek koneksi internet, lalu tekan *Refresh* (muat ulang halaman).

| Tampilan Komputer / Laptop | Tampilan HP |
| :---: | :---: |
| ![Tampilan Desktop StationeryIQ](design/ui-desktop.png) | ![Tampilan Mobile StationeryIQ](design/ui-mobile.png) |

---

## 3. Mengenal Bagian Layar

1. **Bagian Atas (Header):**
   - **Status Server:** menunjukkan apakah aplikasi sedang terhubung ke database stok.
   - **Tombol `Chat Baru`:** untuk membersihkan layar percakapan dan memulai topik baru.
2. **Panel Samping (di HP: klik tombol `Kategori & Stok Menipis` di bagian atas):**
   - **Kategori Produk:** tombol pintas untuk langsung mengecek stok per kategori (Alat Tulis, Buku & Kertas, Baju/Seragam, dst.).
   - **Stok Perlu Perhatian:** daftar otomatis barang yang stoknya **HABIS** atau **MENIPIS**. Klik nama barang untuk melihat rinciannya di chat.
3. **Area Chat & Kotak Input:**
   - Tempat riwayat tanya-jawab muncul beserta **Kartu Ringkasan Produk** (harga dan rincian stok 3 lokasi).
   - **Tombol Pertanyaan Cepat:** contoh pertanyaan siap klik saat memulai chat baru.
   - **Kotak Ketik & Tombol `Kirim`:** tulis pertanyaan lalu tekan `Enter` atau klik `Kirim`.

---

## 4. Cara Menggunakan StationeryIQ

### A. Cek Stok & Harga Barang ATK
1. Klik kotak ketik di bagian bawah.
2. Tulis nama barang atau mereknya, misalnya:
   - `Cek stok pulpen Standard AE7`
   - `Buku tulis 38 lembar harga berapa?`
   - `Ada spidol snowman hitam?`
3. Tekan **Kirim** dan tunggu sebentar saat muncul tulisan *StationeryIQ sedang mengetik*.
4. Baca jawaban dan **Kartu Produk** yang tampil di bawah balasan.

### B. Cek Ukuran Seragam Sekolah
Anda bisa menanyakan ukuran huruf (`S`, `M`, `L`, `XL`, `XXL`) maupun nomor (`No. 8`, `No. 10`, `L4`, dll.):
- `Seragam putih SD lengan pendek ukuran M`
- `Baju pramuka nomor 10 masih ada?`
- `Kalau ukuran L ada berapa?` *(Anda bisa langsung bertanya lanjutan tanpa mengulang nama barangnya)*

Jika ukuran yang dicari sedang tidak ada, StationeryIQ akan memberi tahu dan menampilkan **ukuran alternatif** yang tersedia.

### C. Membaca Kartu Produk & Status Stok
Di bawah jawaban chat, akan muncul kartu ringkasan dengan informasi berikut:

| Label | Arti |
| :--- | :--- |
| **Toko** | Jumlah stok yang ada di rak / etalase toko |
| **Gudang** | Jumlah stok cadangan di gudang |
| **Rumah** | Jumlah stok yang disimpan di rumah |
| **Total** | Jumlah gabungan dari Toko + Gudang + Rumah |
| **TERSEDIA** *(Hijau)* | Stok masih aman (di atas batas minimum) |
| **MENIPIS** *(Kuning)* | Stok mendekati habis — segera jadwalkan restock |
| **HABIS** *(Merah)* | Total stok **0** (barang kosong) |

### D. Tanya Seputar Operasional & Saran Toko
Selain cek stok, Anda juga bisa menanyakan ide promo, bundling, atau bantuan operasional toko, misalnya:
- `Buatkan ide paket bundling ATK untuk anak masuk SD`
- `Tips menata display seragam sekolah agar mudah dicari pembeli`

> **Catatan:** StationeryIQ dikhususkan untuk kebutuhan **Toko Anugerah** (ATK, seragam, dan operasional toko). Pertanyaan di luar topik toko akan ditolak dengan sopan.

---

## 5. Tips Agar Jawaban Cepat & Tepat

- Sebutkan **nama barang + merek atau ukuran** bila tahu (contoh: `buku tulis Sinar Dunia 38 lembar`, `seragam putih SD M`).
- Tidak masalah jika ada sedikit salah ketik (typo) atau memakai kata sehari-hari seperti *bolpoin/pena/pulpen*.
- Hindari mengirim pesan kosong atau hanya tanda baca (minimal 2 huruf/angka).
- Tunggu hingga balasan selesai muncul sebelum menekan `Kirim` lagi.
- Gunakan tombol **`Chat Baru`** jika ingin berganti topik agar percakapan tetap rapi.

---

## 6. Pemecahan Masalah (Troubleshooting)

| Masalah yang Muncul | Penyebab Umum | Cara Mengatasi |
| :--- | :--- | :--- |
| Badge merah **`Server tidak terjangkau`** | Internet terputus atau server sedang restart | Periksa Wi-Fi/kuota HP, tunggu 10 detik, lalu muat ulang (*Refresh*) halaman. |
| Pesan **`Permintaan melebihi batas waktu tunggu`** | Koneksi lambat atau layanan AI sedang sibuk | Klik/kirim ulang pertanyaan yang sama. |
| Jawaban muncul **`Layanan AI sedang sibuk, berikut data stok langsung...`** | Server AI sedang padat, sistem otomatis mengambil data langsung dari database | Data stok & harga yang tampil tetap **100% asli dari database** dan bisa langsung digunakan. |
| Barang tidak ditemukan padahal ada di toko | Penulisan nama berbeda atau barang baru belum masuk katalog | Coba kata kunci lebih umum (mis. `seragam putih` saja), lalu catat barang baru untuk pembaruan katalog berkala. |
| Daftar kategori / stok menipis gagal dimuat | Gangguan koneksi sesaat | Tekan tombol **`Muat ulang`** di panel samping. |

---

## 7. Lampiran Teknis: Format Data & Pembaruan Katalog (Kolaborasi Path Data Science)

> *Bagian ini disiapkan untuk dilampirkan bersama dokumen **Data Dictionary & SOP Update Stok** dari tim Data Science (`TSK-DS-08`).*

Ringkasan struktur katalog yang dibaca aplikasi saat ini:
1. **`products`**: `product_id`, `dataset_type` (`ATK` | `SERAGAM`), `category`, `base_name`, `category_synonyms`
2. **`product_variants`**: `variant_id`, `product_id`, `brand_or_name`, `variant_value` (varian/ukuran), `variant_type` (`variant_name` | `size`), `price`, `min_stock`
3. **`inventory_stocks`**: `variant_id`, `stock_source` (`stock_store` | `stock_inv` | `stock_home`), `quantity`

> **Aturan Penting:** Setiap pembaruan jumlah stok pada `inventory_stocks` langsung terbaca *real-time* oleh chatbot tanpa perlu membuat ulang embedding. Pembuatan ulang embedding (`backend/scripts/ingest_inventory.py`) hanya diperlukan bila ada **produk atau varian baru** yang ditambahkan.

---

**Kontak Dukungan Tim Capstone StationeryIQ:**  
Jika menemukan kendala teknis atau ketidaksesuaian stok saat penggunaan di toko, silakan catat nama barang dan tangkapan layar (*screenshot*) lalu hubungi tim pengembang (Full Stack Developer / Data Science / GenAI Engineering).
