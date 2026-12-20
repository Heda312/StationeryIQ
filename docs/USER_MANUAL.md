# Buku Panduan Pengguna (User Guideline)
## StationeryIQ — Dashboard Inventaris & Asisten AI Toko Anugerah

> **Versi Dokumen:** 2.1 (Live Production)  
> **Terakhir Diperbarui:** 20 Desember 2026  
> **Alamat Aplikasi:** **https://stationeryiq.heda.my.id/**  
> **Untuk:** Pemilik Toko, Kasir, dan Pegawai Toko Anugerah  
> **Perangkat:** HP (Android/iPhone), Tablet, maupun Komputer/Laptop (Chrome, Safari, atau Edge)  
> **Versi Cetak (Word):** [`Panduan_Pengguna_StationeryIQ.docx`](Panduan_Pengguna_StationeryIQ.docx)

---

## Daftar Isi

1. [Tentang StationeryIQ & Cara Membuka Aplikasi](#1-tentang-stationeryiq--cara-membuka-aplikasi)
2. [Mengenal Tampilan & Bagian Layar](#2-mengenal-tampilan--bagian-layar)
3. [Halaman Dashboard (Ringkasan Utama)](#3-halaman-dashboard-ringkasan-utama)
4. [Memahami 3 Lokasi & Status Stok](#4-memahami-3-lokasi--status-stok)
5. [Keamanan PIN Admin (Wajib untuk Ubah Data)](#5-keamanan-pin-admin-wajib-untuk-ubah-data)
6. [Manajemen Inventory (Cari, Tambah, Edit, Restock & Hapus)](#6-manajemen-inventory-cari-tambah-edit-restock--hapus)
7. [Halaman Stok Menipis & Habis](#7-halaman-stok-menipis--habis)
8. [Ekspor & Impor Data Massal (CSV & Excel 5-Sheet)](#8-ekspor--impor-data-massal-csv--excel-5-sheet)
9. [Menggunakan Asisten AI (Cek Stok, Safe CRUD & Riwayat)](#9-menggunakan-asisten-ai-cek-stok-safe-crud--riwayat)
10. [Pengaturan AI & Model (Admin / Teknis)](#10-pengaturan-ai--model-admin--teknis)
11. [SOP Singkat Harian Pegawai Toko](#11-sop-singkat-harian-pegawai-toko)
12. [Pemecahan Masalah (Troubleshooting)](#12-pemecahan-masalah-troubleshooting)
13. [Pertanyaan yang Sering Diajukan (FAQ)](#13-pertanyaan-yang-sering-diajukan-faq)
14. [Lampiran Teknis: Struktur Data Katalog (Untuk Kolaborasi Data Science)](#14-lampiran-teknis-struktur-data-katalog-untuk-kolaborasi-data-science)

---

## 1. Tentang StationeryIQ & Cara Membuka Aplikasi

**StationeryIQ** adalah aplikasi web untuk memantau dan mengelola stok **Toko Anugerah** (**ATK** & **Seragam Sekolah**) secara *real-time* dari HP, tablet, maupun komputer kasir—tanpa perlu instalasi aplikasi tambahan.

### Yang Bisa Anda Lakukan
- Memantau **Total SKU/Varian**, **Total Unit Stok di 3 lokasi** (Toko, Gudang, Rumah), **Estimasi Nilai Stok (IDR)**, serta daftar **Perlu Restock**.
- Menambah barang baru, mengedit harga/detail, menyesuaikan stok cepat (`+ Restock`), dan menghapus varian.
- Mengunduh **Laporan Excel 5-Sheet** (lengkap dengan grafik, insight, daftar prioritas restock, dan analisa ABC Pareto) serta **Ekspor/Impor CSV & Excel** secara massal.
- Bertanya ke **Asisten AI** memakai bahasa sehari-hari untuk cek stok, harga, ukuran seragam, saran operasional toko, hingga mengusulkan perubahan stok lewat **Kartu Konfirmasi** yang aman.

### Cara Membuka Aplikasi
1. Pastikan perangkat terhubung ke internet, lalu buka browser (**Chrome**, **Safari**, atau **Edge**).
2. Kunjungi alamat: **https://stationeryiq.heda.my.id/**
3. Periksa indikator status di bagian atas layar:
   - **Hijau (`Terhubung (Supabase)`)**: aplikasi tersambung ke database stok *real-time*.
   - **Merah**: koneksi sedang terganggu (lihat [Bagian 12](#12-pemecahan-masalah-troubleshooting)).
4. Data inventaris otomatis disegarkan ulang setiap **15 detik** saat halaman sedang terbuka di layar.

> **Tips Penggunaan Nyaman:**
> - Di **HP/tablet**, Anda bisa menambahkan halaman ke layar utama (*Add to Home Screen*) agar terasa seperti aplikasi kasir.
> - Tekan tombol **`Esc`** di keyboard komputer untuk menutup cepat jendela popup, panel riwayat, atau panel Asisten AI.

| Tampilan Desktop (`1280×800`) | Tampilan Mobile (`375×812`) |
| :---: | :---: |
| ![Dashboard Live Desktop](design/ui-desktop.png) | ![Dashboard Live Mobile](design/ui-mobile.png) |

---

## 2. Mengenal Tampilan & Bagian Layar

### A. Menu Samping (Sidebar Kiri)
Di layar HP/tablet, ketuk ikon garis tiga **`☰`** di pojok kiri atas untuk membuka menu samping.

| Kelompok | Menu | Fungsi |
| :--- | :--- | :--- |
| **Menu Utama** | **Dashboard** | Ringkasan KPI, grafik stok, kesehatan stok, dan daftar stok kritis. |
| **Menu Utama** | **Manajemen Inventory** | Tabel seluruh katalog produk dengan pencarian, filter, sorting, CRUD, dan impor/ekspor. Badge angka menunjukkan total varian. |
| **Menu Utama** | **Stok Menipis** | Daftar fokus barang berstatus **HABIS** atau **MENIPIS** untuk prioritas restock. |
| **Asisten Cerdas** | **Asisten AI (Penuh)** | Membuka ruang chat AI dalam tampilan layar penuh (berlabel `CRUD`). |
| **Aksi Cepat** | **Tambah Barang Baru** | Langsung membuka form tambah produk/varian baru. |
| **Aksi Cepat** | **Impor CSV / Excel** | Langsung membuka jendela impor massal 2 tahap. |
| **Aksi Cepat** | **Pengaturan AI & Model** | Mengatur provider AI (`Cloud API` / `Local Ollama`) dan pemilihan model. |
| **Aksi Cepat** | **Pengaturan Keamanan & PIN** | Mengatur durasi timeout sesi admin dan mengaktifkan/mengganti PIN. |
| **Bagian Bawah** | **Status Engine** | Menampilkan database aktif (`SUPABASE` atau `MOCK`), mode & model LLM, serta tombol **`Sync Embedding`** jika ada varian baru yang belum ter-indeks. |

### B. Bilah Atas (Header)
- **Kotak Pencarian Cepat** *(desktop/tablet)*: ketik nama barang atau SKU (`Cari barang / SKU lalu Enter...`) lalu tekan **`Enter`** untuk langsung melompat ke hasil pencarian di *Manajemen Inventory*.
- **Badge Status Koneksi**: indikator hijau `Terhubung (Supabase)` atau status gangguan.
- **Tombol Keamanan PIN**:
  - `Terkunci (PIN)` *(kuning)*: sesi ubah data sedang terkunci.
  - `Admin MM:SS` *(hijau)*: sesi ubah data sedang terbuka lengkap dengan hitung mundur sisa waktu.
  - `Pengaturan PIN`: ditampilkan jika PIN belum diaktifkan di server.
- **Ikon Bulan / Matahari**: beralih antara **Mode Terang** dan **Mode Gelap**.
- **Tombol `Asisten AI`**: membuka panel chat samping (*Sidekick*) dari halaman mana pun tanpa meninggalkan pekerjaan Anda.

---

## 3. Halaman Dashboard (Ringkasan Utama)

Halaman pertama saat membuka StationeryIQ berisi ringkasan kondisi toko dalam satu layar:

1. **Banner Aksi Cepat**: tombol **`Tambah Barang`**, **`Impor CSV/Excel`**, dan **`Export Excel`** (langsung mengunduh laporan Excel 5-sheet seluruh katalog).
2. **4 Kartu KPI Utama**:
   - **Total SKU / Varian**: jumlah seluruh varian barang aktif beserta rincian jumlah `ATK` dan `Seragam`.
   - **Total Unit Stok**: jumlah total seluruh unit barang dari gabungan **Toko + Gudang + Rumah**.
   - **Estimasi Nilai Stok (IDR)**: total nilai persediaan dalam Rupiah beserta jumlah varian berstatus `TERSEDIA`.
   - **Perlu Restock**: jumlah gabungan barang `HABIS` dan `MENIPIS` *(bisa diklik untuk langsung membuka halaman **Stok Menipis**)*.
3. **Grafik `Distribusi Stok per Kategori Teratas`**: grafik batang perbandingan stok **Toko**, **Gudang**, dan **Rumah**. Gunakan filter dropdown di kanan atas grafik untuk memilih **`Semua Katalog`**, **`ATK Saja`**, atau **`Seragam Saja`**.
4. **Grafik `Kesehatan Stok`**: diagram donat proporsi jumlah varian **Tersedia** (hijau), **Menipis** (kuning), dan **Habis** (merah).
5. **Tabel `Stok Kritis & Perlu Perhatian`**: prioritas barang dari yang **HABIS** hingga **MENIPIS**, lengkap dengan harga, `Total / Min`, status, dan tombol aksi cepat. Klik **`Lihat semua →`** untuk membuka daftar lengkap.
6. **Kartu `Perintah Cepat Asisten AI` & `Total Kategori Aktif`**: contoh perintah satu klik untuk mencoba Asisten AI serta daftar chip kategori katalog yang aktif.

---

## 4. Memahami 3 Lokasi & Status Stok

Setiap barang di StationeryIQ memiliki **3 lokasi penyimpanan** yang dicatat terpisah namun dijumlahkan otomatis menjadi **Total Stok**:

| Lokasi | Nama di Aplikasi | Kegunaan |
| :--- | :--- | :--- |
| **Toko** | `Stok Toko` | Barang pajangan dan siap jual langsung di etalase/rak toko. |
| **Gudang** | `Gudang` (`Stok Gudang`) | Persediaan cadangan di ruang gudang toko. |
| **Rumah** | `Rumah` (`Stok Rumah`) | Persediaan cadangan yang disimpan di rumah pemilik. |

### Aturan Status Stok Otomatis
Status dihitung otomatis dari perbandingan **Total Stok** (jumlah 3 lokasi) terhadap **Batas Minimum (`Min. Stok`)**:

| Status | Warna Badge | Aturan | Arti bagi Pegawai Toko |
| :--- | :---: | :--- | :--- |
| **TERSEDIA** | Hijau | `Total Stok > Min. Stok` *(atau `Min. Stok = 0` dan `Total > 0`)* | Stok aman, tidak perlu dipesan segera. |
| **MENIPIS** | Kuning | `0 < Total Stok <= Min. Stok` | Stok mulai menipis — segera jadwalkan restock/order ke supplier. |
| **HABIS** | Merah | `Total Stok = 0` | Barang kosong di **seluruh** lokasi (Toko, Gudang, dan Rumah). |

> **Contoh:** Pulpen A memiliki stok Toko `2`, Gudang `3`, Rumah `0` (`Total = 5`), dan `Min. Stok = 5`. Karena `5 <= 5`, statusnya otomatis **`MENIPIS`**.

---

## 5. Keamanan PIN Admin (Wajib untuk Ubah Data)

Agar stok tidak berubah secara tidak sengaja oleh pengunjung atau staf yang belum berwenang, **seluruh aksi ubah data** dilindungi oleh **PIN Admin**:
- Tambah Barang Baru (`+ Tambah Barang`)
- Edit Barang
- Sesuaikan Stok Cepat (`+ Restock`)
- Hapus Varian Permanen
- Pratinjau & Simpan Impor CSV/Excel
- Sinkronisasi Embedding (`Sync Embedding`)
- Konfirmasi Usulan Perubahan lewat Chatbot AI
- Ganti PIN & Ubah Durasi Timeout

> **Melihat data dan bertanya cek stok/harga ke Asisten AI tidak memerlukan PIN.**

### A. Membuka Sesi PIN
1. Klik tombol **`Terkunci (PIN)`** di header atas → pilih **`Buka Kunci (Masukkan PIN)`** *(atau langsung klik tombol aksi ubah data — jendela **Masukkan PIN Admin** akan otomatis muncul)*.
2. Ketik PIN Admin lalu klik **`Buka Kunci`**.
3. Setelah berhasil, tombol di header berubah hijau dengan hitung mundur waktu (default **`10 menit`**, misalnya `Admin 09:58`).
4. Selama waktu masih berjalan, Anda bebas melakukan beberapa perubahan sekaligus tanpa mengetik ulang PIN.

### B. Mengunci Sesi Setelah Selesai
Klik tombol **`Admin MM:SS`** di header atas → pilih **`Kunci Sesi Sekarang`**. Sesi langsung tertutup dan tidak bisa dipakai lagi sampai PIN dimasukkan kembali.

### C. Mengatur Durasi Timeout & Mengganti PIN
Buka **`Pengaturan Keamanan & PIN`** (dari sidebar atau klik tombol PIN di header → **`Pengaturan Timeout & Ganti PIN`**):
1. **Durasi Timeout Sesi CRUD**: pilih preset cepat **`5 mnt`**, **`10 mnt`**, **`15 mnt`**, **`30 mnt`**, atau **`60 mnt`**, atau ketik angka antara **1 hingga 120 menit**, lalu klik **`Simpan Durasi`**.
2. **Ganti / Aktifkan PIN Admin**:
   - Jika PIN sudah aktif: isi **PIN Saat Ini**, **PIN Baru** *(minimal 4 karakter, maksimal 64)*, dan **Konfirmasi PIN Baru**.
   - Jika PIN belum aktif: isi **PIN Baru** dan **Konfirmasi PIN Baru** langsung.
   - Klik **`Simpan PIN Baru`**.

> **Penting tentang Keamanan:**
> - PIN disimpan aman dalam bentuk *hash* (`PBKDF2-HMAC-SHA256`), bukan teks biasa.
> - Mengganti PIN otomatis **mencabut seluruh sesi admin lama** di semua perangkat.
> - **Proteksi salah PIN:** gagal **5× berturut-turut** dalam 5 menit akan mengunci percobaan PIN sementara selama **5 menit**.

---

## 6. Manajemen Inventory (Cari, Tambah, Edit, Restock & Hapus)

Buka menu **`Manajemen Inventory`** di sidebar untuk mengelola seluruh katalog produk.

### A. Mencari, Memfilter, & Mengurutkan
Gunakan panel filter di atas tabel:
- **Kotak Cari**: ketik SKU, nama barang, merk, varian/ukuran, atau kategori.
- **Filter Tipe**: `Semua Tipe` | `ATK` | `SERAGAM`.
- **Filter Kategori**: pilih salah satu kategori produk aktif.
- **Filter Status**: `Semua Status` | `TERSEDIA` | `MENIPIS` | `HABIS`.
- **Urutkan**: `SKU A–Z`, `Nama A–Z`, `Stok Terendah`, `Stok Tertinggi`, `Harga Termurah`, atau `Harga Termahal`.
- **Tombol Reset** *(ikon panah melingkar)*: menghapus semua filter kembali ke awal.
- **Halaman (Pagination)** di bawah tabel: atur **`15 / hal`**, **`25 / hal`**, **`50 / hal`**, atau **`100 / hal`**, lalu gunakan **`Sebelumnya`** / **`Berikutnya`**.

### B. Tambah Barang Baru
1. Klik **`Tambah Barang`** (atau menu **`Tambah Barang Baru`** di sidebar).
2. Lengkapi kolom form:
   - **Tipe Katalog \***: pilih `ATK` atau `SERAGAM`.
   - **Kategori \***: ketik atau pilih saran (mis. `Pulpen`, `Buku & Kertas`, `Baju`, `Celana`).
   - **Nama / Merk Barang \***: mis. `Snowman` atau `Baju Putih SD Pendek`.
   - **Varian / Ukuran \***: mis. `Hitam 0.5mm`, `M`, atau `14`.
   - **Nama Induk *(Opsional)***: biarkan kosong agar dibuat otomatis oleh sistem.
   - **Harga (IDR / Rp) \***: masukkan angka saja tanpa titik/koma (mis. `4500`).
   - **Stok Toko / Stok Gudang / Stok Rumah**: isi angka stok awal masing-masing lokasi (minimal `0`).
   - **Min. Stok**: batas peringatan status `MENIPIS` (default `5`).
   - **SKU / Variant ID & Product ID *(Opsional)***: biarkan kosong agar dibuat otomatis oleh sistem (mis. `ATK051-01` dan `ATK051`).
3. Klik **`Simpan Barang`**. Buka PIN jika diminta.

### C. Edit Detail Barang
1. Cari barang di tabel, lalu klik tombol **Edit** pada baris barang tersebut.
2. Ubah informasi yang diperlukan (kategori, nama/merk, varian/ukuran, harga, stok 3 lokasi, atau `Min. Stok`).
3. Klik **`Simpan Barang`**.

### D. Sesuaikan Stok Cepat (`+ Restock`)
Cara tercepat saat barang baru datang, barang terjual, atau pindah lokasi antar Toko–Gudang–Rumah:
1. Klik tombol **`+ Restock` / Sesuaikan Stok** pada baris barang.
2. Pilih salah satu mode:
   - **`Tambah / Kurang (+/-)`**: masukkan perubahan angka saja. Contoh: isi `+10` di Toko saat barang masuk, atau `-3` di Toko saat terjual. Untuk memindahkan `5` pcs dari Gudang ke Toko, isi **`+5`** di Toko dan **`-5`** di Gudang sekaligus!
   - **`Set Angka Langsung`**: masukkan jumlah stok fisik hasil hitung/opname (mis. langsung set Toko menjadi `24`).
3. Periksa baris **pratinjau stok baru** di bawah input untuk memastikan angka akhir sudah benar.
4. Klik **`Simpan Stok`**.

> **Catatan:** Stok akhir tidak boleh kurang dari `0` (sistem akan menolak nilai negatif).

### E. Hapus Varian Permanen
1. Klik tombol **Hapus** pada baris barang.
2. Jendela peringatan **`Hapus Varian Permanen?`** akan muncul menampilkan nama & SKU barang.
3. Klik **`Ya, Hapus Permanen`** hanya jika benar-benar yakin (tindakan ini tidak dapat dibatalkan).

### F. Sinkronisasi Embedding (`Sync Embedding`)
Jika ada barang baru atau perubahan nama yang belum sempat ter-indeks untuk pencarian AI (biasanya karena layanan AI sedang sibuk saat penyimpanan), tombol **`Sync Embedding`** akan muncul otomatis di bagian **Status Engine** (sidebar) maupun di toolbar **Manajemen Inventory**. Klik tombol tersebut (dengan sesi PIN terbuka) agar barang langsung bisa dicari dengan akurat di Asisten AI.

---

## 7. Halaman Stok Menipis & Habis

Gunakan menu **`Stok Menipis`** saat membuat daftar belanja atau memeriksa barang prioritas restock:
- Gunakan tombol tab di kanan atas: **`Semua`**, **`Habis`**, atau **`Menipis`**.
- Tabel menampilkan **SKU & Produk**, **Kategori**, rincian **`Toko / Gudang / Rumah`**, **`Total / Min`**, badge **Status**, dan tombol **`Restock Cepat`**.
- Klik **`Export Excel`** (tombol hijau di kanan atas) untuk langsung mengunduh file Excel berisi daftar prioritas restock siap kirim ke supplier.

---

## 8. Ekspor & Impor Data Massal (CSV & Excel 5-Sheet)

### A. Ekspor Laporan (Excel & CSV)
Dari menu **Manajemen Inventory**, klik tombol **`Ekspor`** untuk memilih 1 dari 3 opsi:

| Pilihan | Isi File | Kapan Digunakan |
| :--- | :--- | :--- |
| **`Laporan Excel (.xlsx) — Filter Aktif`** | File Excel 5-sheet sesuai pencarian/filter yang sedang aktif di tabel. | Saat ingin laporan kategori tertentu, merk tertentu, atau hanya barang habis. |
| **`Laporan Excel Lengkap (.xlsx)`** | File Excel 5-sheet untuk **seluruh katalog** toko. | Laporan bulanan pemilik, evaluasi bisnis, atau cadangan (*backup*). |
| **`Ekspor CSV (.csv) — Filter Aktif`** | Data mentah UTF-8 sesuai filter aktif. | Olah cepat di spreadsheet lain atau impor ulang. |

*(Tombol hijau **`Export Excel`** juga tersedia langsung di halaman **Dashboard** untuk seluruh katalog dan di **Stok Menipis** khusus barang prioritas restock.)*

#### Isi 5 Sheet dalam Laporan Excel (`.xlsx`)
1. **`Ringkasan & Insight`**: dashboard eksekutif berisi kartu KPI, grafik, ringkasan katalog, dan insight bisnis otomatis.
2. **`Analisa Kategori`**: rekap unit & nilai stok per kategori lengkap dengan formula Excel dinamis, grafik, dan merk teratas.
3. **`Prioritas Restock`**: daftar barang `HABIS` dan `MENIPIS` siap pakai untuk daftar belanja / *Purchase Order* (PO) supplier.
4. **`Analisa Produk & ABC`**: klasifikasi **Pareto ABC** (nilai stok terbesar), analisa stok pajangan kosong, produk teratas, dan audit kualitas data.
5. **`Data Inventory`**: tabel data lengkap per SKU (aman diimpor ulang langsung ke StationeryIQ setelah diedit!).

> **Perlindungan Keamanan File:** Sel teks yang diawali karakter formula berbahaya (`=`, `+`, `-`, `@`) otomatis dinetralkan agar file aman dibuka di Microsoft Excel maupun Google Sheets.

### B. Impor Data Massal (2 Tahap Aman)
Cocok saat melakukan stok opname massal atau memasukkan banyak barang baru sekaligus.

1. Klik **`Impor CSV / Excel`** (dari Dashboard, sidebar, atau Manajemen Inventory).
2. *(Opsional)* Jika belum memiliki format kolom, klik **`Template .xlsx`** atau **`Template .csv`** untuk mengunduh contoh resmi.
   - Kolom utama yang didukung: `variant_id`, `product_id`, `dataset_type`, `category`, `base_name`, `brand_or_name`, `variant_value`, `variant_type`, `price`, `stock_store`, `stock_inv`, `stock_home`, `min_stock`.
   - Anda juga dapat mengedit langsung sheet **`Data Inventory`** dari file hasil Ekspor Excel StationeryIQ lalu mengunggahnya kembali.
3. Pilih file berformat **`.csv`**, **`.xlsx`**, atau **`.xls`** (ukuran maksimal **5 MB**).
4. Klik **`Pratinjau & Validasi`** *(memerlukan sesi PIN terbuka)*. Sistem **belum mengubah database** pada tahap ini.
5. Periksa ringkasan pratinjau:
   - **Total Baris**
   - **Barang Baru** *(SKU belum ada → akan ditambahkan)*
   - **Akan Diperbarui** *(SKU/`variant_id` sudah ada → akan di-update / upsert)*
   - **Baris Error** *(jika ada, daftar alasan error ditampilkan dan baris tersebut dilewati)*
6. Jika hasil sudah sesuai, klik **`Konfirmasi & Impor Sekarang`** dalam **10 menit** sejak pratinjau dibuat. *(Lewat 10 menit, silakan ulangi langkah Pratinjau.)*

---

## 9. Menggunakan Asisten AI (Cek Stok, Safe CRUD & Riwayat)

Buka Asisten AI kapan saja dengan dua cara:
- **Panel Samping (*Sidekick*)**: klik tombol biru **`Asisten AI`** di pojok kanan atas.
- **Layar Penuh**: pilih menu **`Asisten AI (Penuh)`** di sidebar (atau klik ikon **Perluas** di pojok kanan atas panel samping).

> **Catatan Input:** Kirim pertanyaan yang jelas (minimal 2 karakter huruf/angka, maksimal 1.000 karakter).

### A. Cek Stok, Harga, Ukuran Seragam & Pertanyaan Lanjutan
Ketik pertanyaan seperti berbicara dengan rekan toko:
- *"Cek stok pulpen hitam yang tersedia"*
- *"Seragam putih SD ukuran M masih ada?"*
- *"Buku tulis Sinar Dunia harga berapa?"*
- *"bolpoin itam"* *(tetap paham sinonim dan sedikit salah ketik)*
- *"Kalau ukuran L ada berapa?"* *(langsung memahami konteks barang dari pertanyaan sebelumnya)*
- *"Barang apa yang cocok buat persiapan masuk sekolah SD?"* *(bantuan saran operasional & rekomendasi)*

Untuk pertanyaan produk, AI menampilkan jawaban ringkas sekaligus **kartu produk** berisi harga Rupiah, rincian stok Toko/Gudang/Rumah, total stok, dan badge status langsung dari database.

### B. Mengubah Stok & Data Lewat Chat (Safe Chatbot CRUD)
Anda dapat memerintahkan AI untuk **4 jenis aksi** berikut:
1. **Menyesuaikan Stok** *(tambah / kurang / set angka)*:
   - *"Tambah stok Snowman V7 di toko 10 pcs"*
   - *"Kurangi stok pulpen Standard AE7 hitam 2 di toko"*
   - *"Set stok gudang buku tulis Sinar Dunia 38 lembar jadi 50"*
   *(Jika lokasi tidak disebutkan, perubahan otomatis diarahkan ke **Stok Toko**.)*
2. **Mengubah Harga / Detail Barang**:
   - *"Ubah harga buku tulis Sinar Dunia 38 lembar jadi 4500"*
3. **Menambah Produk Baru**:
   - *"Tambah produk baru Penggaris Butterfly 30cm, kategori Penggaris, harga 3500, stok toko 20"*
4. **Menghapus Varian**:
   - *"Hapus produk [nama / SKU barang]"*

#### Cara Kerja Kartu Konfirmasi (Anti-Salah Ubah!)
Chatbot **TIDAK PERNAH langsung mengubah database**. Setelah memahami perintah Anda, sistem menampilkan **Kartu Konfirmasi** berisi:
- Ringkasan aksi dan perbandingan nilai **Sebelum → Sesudah**.
- Masa berlaku sekitar **5 menit** (sekali pakai).
- Khusus aksi **Hapus (`delete`)**: Anda **wajib mencentang kotak konfirmasi ekstra** sebelum tombol konfirmasi aktif.

Langkah Anda:
1. Periksa baik-baik nama produk, lokasi stok, dan angka perubahan di kartu.
2. Klik **`Konfirmasi`** untuk menyimpan ke database *(jika sesi PIN masih terkunci, jendela PIN akan muncul)*.
3. Atau klik **`Batal`** jika perintah kurang tepat — database tidak akan disentuh.

### C. Riwayat Chat, Ganti Sesi & Auto-Rotasi 15 Chat
- **Badge `0/15`** di header panel chat menunjukkan jumlah pesan pada sesi aktif. Agar performa cepat dan hemat penggunaan AI, setiap percakapan **otomatis berpindah ke sesi baru setelah 15 pertanyaan**.
- **Tombol `+` (Chat Baru)**: mulai topik percakapan bersih kapan saja.
- **Tombol `Riwayat`**: melihat daftar percakapan lama milik perangkat/browser Anda saja (label **`Sesi #------`**). Saat membuka sesi lama, banner kuning muncul dalam mode **hanya baca** — klik **`Kembali ke Sesi Aktif`** untuk lanjut chat.
- **Tombol `Ganti Sesi`** *(di dalam panel Riwayat)*: membuat identitas sesi browser anonim baru yang sepenuhnya terpisah — **sangat berguna jika satu komputer/tablet dipakai bergantian** tanpa perlu membuat akun atau login.

---

## 10. Pengaturan AI & Model (Admin / Teknis)

Menu **`Pengaturan AI & Model`** (di sidebar atau ikon slider di header panel AI) umumnya hanya perlu diubah oleh pemilik/tim teknis bila ingin mengganti sumber model AI:

- **Mode `Cloud API (BYOK)`**: memakai layanan API OpenAI-compatible (mis. OpenAI, OpenRouter, DeepSeek, Groq).
- **Mode `Local (Ollama)`**: memakai server Ollama lokal/Docker atau URL tunnel Ollama.
- **Base URL Endpoint**: kosongkan untuk tetap memakai default server.
- **API Key**: klik **`Lihat`** untuk memeriksa ketikan. Kredensial ini **hanya disimpan di browser sesi Anda** dan tidak dibagikan ke perangkat lain.
- **Model LLM & tombol `Fetch Model`**: klik **`Fetch Model`** untuk menarik daftar model yang tersedia dari endpoint, gunakan kotak **`Filter model...`** untuk mencari cepat, lalu klik model yang diinginkan.
- **Tombol `Reset Default Server`**: mengembalikan pengaturan ke konfigurasi bawaan server.
- Klik **`Simpan & Terapkan`** untuk mengaktifkan pilihan.

---

## 11. SOP Singkat Harian Pegawai Toko

Tabel praktis ini dapat dicetak dan ditempel di dekat meja kasir:

| Waktu | Langkah Rutin Pegawai | Menu yang Dipakai |
| :--- | :--- | :--- |
| **Pagi (Buka Toko)** | 1. Buka `https://stationeryiq.heda.my.id/` & pastikan indikator **hijau** (`Terhubung`).<br>2. Cek kartu **`Perlu Restock`** dan daftar **`Stok Menipis`** untuk tahu barang apa yang habis/hampir habis hari ini. | `Dashboard` → `Stok Menipis` |
| **Saat Melayani Pembeli** | 1. Gunakan **Pencarian Cepat** di header atau panel **`Asisten AI`** untuk mengecek ketersediaan stok, lokasi (Toko/Gudang/Rumah), ukuran seragam, dan harga Rupiah. | Header Search / `Asisten AI` |
| **Saat Barang Terjual / Pindah Lokasi** | 1. Jika ada transaksi manual yang perlu diperbarui, buka **`+ Restock`** mode `Tambah / Kurang (+/-)` atau ketik perintah di Asisten AI lalu periksa **Kartu Konfirmasi**.<br>2. Pastikan PIN dikunci kembali jika selesai. | `Manajemen Inventory` / `Asisten AI` |
| **Saat Barang Datang (Restock)** | 1. Untuk sedikit barang: pakai **`+ Restock`** (atau chat AI + Konfirmasi).<br>2. Untuk banyak barang sekaligus: pakai **`Impor CSV / Excel`** → **`Pratinjau & Validasi`** → **`Konfirmasi & Impor Sekarang`**. | `Stok Menipis` / `Impor CSV/Excel` |
| **Mingguan / Akhir Bulan** | 1. Klik **`Export Excel`** untuk menyimpan arsip **Laporan Excel 5-Sheet** dan meninjau sheet **`Prioritas Restock`** serta **`Analisa Produk & ABC`**. | `Dashboard` / `Ekspor` |
| **Sore (Tutup Toko)** | 1. Klik tombol `Admin MM:SS` → **`Kunci Sesi Sekarang`** agar akses ubah data terkunci aman. | Header Kanan Atas |

---

## 12. Pemecahan Masalah (Troubleshooting)

| Kendala / Pesan Error | Penyebab Umum | Cara Mengatasi |
| :--- | :--- | :--- |
| Tampilan masih versi lama setelah ada pembaruan aplikasi | Cache browser lama | Tekan **`Ctrl + Shift + R`** (*hard refresh*) di komputer, atau muat ulang halaman di HP. |
| Indikator status berwarna **merah** / gagal memuat data | Internet toko terputus atau server sedang restart | Cek Wi-Fi/kuota internet, tunggu 10–15 detik, lalu muat ulang halaman. |
| Muncul error **`429` / Terlalu banyak percobaan PIN gagal** | Salah memasukkan PIN **5× berturut-turut** | Sistem mengunci percobaan selama **5 menit** demi keamanan. Tunggu hitungan detik selesai, lalu masukkan PIN yang benar. |
| Lupa PIN Admin | PIN tersimpan aman sebagai *hash* dan tidak bisa dilihat kembali | Hubungi pemilik toko atau tim teknis/pengembang untuk mereset PIN di server. |
| Sesi tiba-tiba terkunci saat sedang bekerja | Batas waktu timeout sesi habis (default 10 menit) | Klik **`Terkunci (PIN)`** lalu masukkan PIN kembali. Bila sering bekerja lama, naikkan timeout di **Pengaturan Keamanan & PIN**. |
| Jawaban AI bertuliskan *"data stok langsung dari katalog"* | Layanan AI sedang sibuk/lambat/timeout | Tidak perlu panik — angka stok & harga yang tampil tetap **asli langsung dari database** dan akurat. |
| Kartu Konfirmasi CRUD di chat gagal dieksekusi / kedaluwarsa | Kartu sudah lewat **~5 menit** atau sudah pernah dipakai | Kirim ulang perintah ubah data di chat untuk membuat kartu konfirmasi baru. |
| Barang baru belum muncul saat dicari lewat Asisten AI | Vektor pencarian (*embedding*) barang belum selesai disinkronkan | Buka sesi PIN lalu klik tombol **`Sync Embedding`** di sidebar kiri (*Status Engine*) atau toolbar *Manajemen Inventory*. |
| File impor ditolak | Ukuran > **5 MB**, format bukan `.csv`/`.xlsx`/`.xls`, atau header kolom tidak sesuai | Gunakan **`Template .xlsx` / `.csv`**, pecah file bila terlalu besar, pastikan ukuran di bawah **5 MB**, lalu ulangi **Pratinjau & Validasi**. |
| Impor gagal saat klik **`Konfirmasi & Impor Sekarang`** | Pratinjau sudah lewat **10 menit** atau dibuka di tab/sesi browser berbeda | Ulangi unggah file pada tahap **Pratinjau & Validasi** di tab yang sama, lalu langsung klik Konfirmasi. |
| Riwayat chat di HP berbeda dengan di komputer kasir | Memang disengaja (isolasi privasi per browser) | Ini perilaku normal — setiap perangkat otomatis memiliki sesi riwayat masing-masing tanpa akun login. |

---

## 13. Pertanyaan yang Sering Diajukan (FAQ)

**Q: Apakah pegawai perlu membuat akun atau login email untuk memakai StationeryIQ?**  
A: **Tidak.** Cukup buka alamat webnya. Untuk melihat stok dan bertanya ke AI tidak perlu login apa pun. Hanya saat **mengubah data** diperlukan **PIN Admin**.

**Q: Apakah aman kalau saya sekadar bertanya ke Asisten AI? Bisa tidak sengaja mengubah stok?**  
A: **Sangat aman.** Pertanyaan cek stok tidak mengubah data apa pun. Bahkan jika Anda mengetik perintah ubah/hapus stok, AI hanya menampilkan **Kartu Konfirmasi** terlebih dahulu — database tidak berubah sebelum Anda menekan **`Konfirmasi`** (dan membuka PIN).

**Q: Kenapa stok di Toko, Gudang, dan Rumah dipisah?**  
A: Agar kasir bisa langsung tahu apakah barang yang diminta pembeli tersedia di etalase **Toko** saat itu juga, atau perlu diambil dari **Gudang** / **Rumah**.

**Q: Berapa banyak perangkat yang bisa membuka aplikasi ini bersamaan?**  
A: Banyak perangkat (HP pemilik, laptop admin, komputer kasir) bisa membukanya bersamaan. Masing-masing perangkat memiliki riwayat chat dan status kunci PIN sendiri-sendiri.

**Q: Bagaimana jika saya salah mengetik perintah jumlah stok di Excel dan sudah terlanjur impor?**  
A: Unduh atau buka kembali file Excel terakhir Anda, perbaiki angkanya dengan **`variant_id` yang sama**, lalu impor ulang lewat **Impor CSV / Excel** (mode Upsert akan menimpa nilai lama dengan angka yang benar). Untuk 1–2 barang saja, lebih cepat pakai tombol **`+ Restock`**.

**Q: Mengapa chat saya tiba-tiba pindah ke sesi baru sendiri?**  
A: Karena fitur **auto-rotasi tiap 15 pertanyaan** agar chat tetap cepat dan hemat pemakaian token AI. Percakapan sebelumnya tetap tersimpan aman dan bisa dibaca lagi lewat tombol **`Riwayat`**.

---

## 14. Lampiran Teknis: Struktur Data Katalog (Untuk Kolaborasi Data Science)

1. **`products`**: `product_id`, `dataset_type` (`ATK` | `SERAGAM`), `category`, `base_name`, `category_synonyms`
2. **`product_variants`**: `variant_id`, `product_id`, `brand_or_name`, `variant_value`, `variant_type` (`variant_name` | `size`), `price`, `min_stock`, `search_document`, `fts`, `embedding` (`vector(1024)`)
3. **`inventory_stocks`**: `variant_id`, `stock_source` (`stock_store` | `stock_inv` | `stock_home`), `quantity`

> Pembaruan angka stok di `inventory_stocks` langsung terbaca *real-time* tanpa perlu membuat ulang embedding. Penambahan/perubahan nama atau kategori produk melalui UI maupun impor CSV/Excel otomatis menyinkronkan embedding.

---

**Kontak Dukungan Tim Capstone StationeryIQ:**  
Jika menemukan kendala teknis atau ketidaksesuaian stok saat penggunaan di toko, catat **nama barang / SKU** dan lampirkan **tangkapan layar (*screenshot*)**, lalu hubungi tim pengembang (Full Stack Developer / Data Science / GenAI Engineering).
