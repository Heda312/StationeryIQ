# Buku Panduan Pengguna (User Guideline)
## StationeryIQ — Dashboard Inventaris & Asisten AI Toko Anugerah

> **Versi Dokumen:** 2.2 (Mode Lokal 1-Klik PC Kasir + Wi-Fi Toko · Siap Migrasi VPS)  
> **Terakhir Diperbarui:** 20 Desember 2026  
> **Akses Sekarang (Lokal):** **`http://127.0.0.1:8002`** *(PC Kasir via ikon Desktop)* · **`http://<IP-PC-Kasir>:8002`** *(HP/Tablet di Wi-Fi toko)*  
> **Akses Nanti (Jika Pindah VPS):** **`https://<domain-atau-ip-vps>`** *(bisa diakses 24/7 dari mana saja)*  
> **Untuk:** Pemilik Toko, Kasir, dan Pegawai Toko Anugerah  
> **Perangkat:** PC Kasir Windows + HP (Android/iPhone) & Tablet (Chrome, Safari, atau Edge)  
> **Versi Cetak (Word):** [`Panduan_Pengguna_StationeryIQ.docx`](Panduan_Pengguna_StationeryIQ.docx)

---

## Daftar Isi

1. [Tentang StationeryIQ & Pilihan Cara Akses](#1-tentang-stationeryiq--pilihan-cara-akses)
2. [Cara Menyalakan 1-Klik di PC Kasir & Akses dari HP Wi-Fi](#2-cara-menyalakan-1-klik-di-pc-kasir--akses-dari-hp-wi-fi)
3. [Mengenal Tampilan & Bagian Layar](#3-mengenal-tampilan--bagian-layar)
4. [Halaman Dashboard (Ringkasan Utama)](#4-halaman-dashboard-ringkasan-utama)
5. [Memahami 3 Lokasi & Status Stok](#5-memahami-3-lokasi--status-stok)
6. [Keamanan PIN Admin (Wajib untuk Ubah Data)](#6-keamanan-pin-admin-wajib-untuk-ubah-data)
7. [Manajemen Inventory (Cari, Tambah, Edit, Restock & Hapus)](#7-manajemen-inventory-cari-tambah-edit-restock--hapus)
8. [Halaman Stok Menipis & Habis](#8-halaman-stok-menipis--habis)
9. [Ekspor & Impor Data Massal (CSV & Excel 5-Sheet)](#9-ekspor--impor-data-massal-csv--excel-5-sheet)
10. [Menggunakan Asisten AI (Cek Stok, Safe CRUD & Riwayat)](#10-menggunakan-asisten-ai-cek-stok-safe-crud--riwayat)
11. [Pengaturan AI & Model (Admin / Teknis)](#11-pengaturan-ai--model-admin--teknis)
12. [SOP Singkat Harian Pegawai Toko](#12-sop-singkat-harian-pegawai-toko)
13. [Pemecahan Masalah (Troubleshooting)](#13-pemecahan-masalah-troubleshooting)
14. [Pertanyaan yang Sering Diajukan (FAQ)](#14-pertanyaan-yang-sering-diajukan-faq)
15. [Lampiran Teknis: Struktur Data Katalog & Setup Awal PC](#15-lampiran-teknis-struktur-data-katalog--setup-awal-pc)

---

## 1. Tentang StationeryIQ & Pilihan Cara Akses

**StationeryIQ** adalah aplikasi web untuk memantau dan mengelola stok **Toko Anugerah** (**ATK** & **Seragam Sekolah**) secara *real-time*.

### Yang Bisa Anda Lakukan
- Memantau **Total SKU/Varian**, **Total Unit Stok di 3 lokasi** (Toko, Gudang, Rumah), **Estimasi Nilai Stok (IDR)**, serta daftar **Perlu Restock**.
- Menambah barang baru, mengedit harga/detail, menyesuaikan stok cepat (`+ Restock`), dan menghapus varian.
- Mengunduh **Laporan Excel 5-Sheet** (lengkap dengan grafik, insight bisnis, prioritas restock, dan analisa ABC Pareto) serta **Ekspor/Impor CSV & Excel** secara massal.
- Bertanya ke **Asisten AI** memakai bahasa sehari-hari untuk cek stok, harga, ukuran seragam, saran operasional toko, hingga mengusulkan perubahan stok lewat **Kartu Konfirmasi** yang aman.

### Dua Pilihan Mode Akses Aplikasi

| Mode | Alamat Akses | Keterangan |
| :--- | :--- | :--- |
| **Lokal PC Toko + Wi-Fi** *(dipakai sekarang)* | PC Kasir: **`http://127.0.0.1:8002`**<br>HP/Tablet Wi-Fi: **`http://<IP-PC-Kasir>:8002`** | Dinyalakan **1-klik dari ikon Desktop `StationeryIQ`** di PC kasir. Tidak butuh sewa server; HP/tablet bisa membuka selama terhubung ke Wi-Fi toko yang sama dan PC kasir menyala. |
| **VPS Sewa** *(opsi pengembangan nanti)* | **`https://<domain-atau-ip-vps>`** | Server menyala 24/7 di cloud. Pegawai dan pemilik toko dapat membuka dashboard dari rumah maupun di luar Wi-Fi toko tanpa harus menyalakan PC kasir (panduan teknis di [`docs/DEPLOY.md`](DEPLOY.md)). |

> **Catatan Koneksi & Penyegaran Data:**
> - Periksa indikator status di bagian atas layar: **Hijau (`Terhubung (Supabase)`)** berarti terhubung ke database stok *real-time*.
> - Data inventaris otomatis disegarkan ulang setiap **15 detik** saat halaman sedang terbuka.
> - Tekan tombol **`Esc`** di keyboard komputer untuk menutup cepat jendela popup, panel riwayat, atau panel Asisten AI.

| Tampilan Desktop (`1280×800`) | Tampilan Mobile (`375×812`) |
| :---: | :---: |
| ![Dashboard Live Desktop](design/ui-desktop.png) | ![Dashboard Live Mobile](design/ui-mobile.png) |

---

## 2. Cara Menyalakan 1-Klik di PC Kasir & Akses dari HP Wi-Fi

### A. Menyalakan Aplikasi Setiap Pagi (1-Klik di Desktop)
1. Nyalakan komputer kasir Windows dan pastikan terhubung ke internet & Wi-Fi toko.
2. **Klik dua kali ikon `StationeryIQ` di Desktop.**
3. Sebuah jendela status berwarna biru-gelap akan terbuka dan otomatis mengerjakan 3 hal:
   - **`[1/3]` Memeriksa Ollama**: jika belum menyala, otomatis dinyalakan di latar belakang.
   - **`[2/3]` Memastikan model embedding `qwen3-embedding:0.6b`**: saat **pertama kali** dipakai, model akan diunduh otomatis sekali saja *(tunggu hingga selesai)*. Pada hari berikutnya langsung siap dalam hitungan detik.
   - **`[3/3]` Menyalakan server StationeryIQ**: browser otomatis terbuka ke **`http://127.0.0.1:8002`**.
4. **Biarkan jendela status tetap terbuka** selama toko beroperasi *(boleh di-minimize ke taskbar)*. Jika jendela tersebut sudah terbuka namun browser tidak sengaja tertutup, cukup klik dua kali ikon `StationeryIQ` lagi untuk membuka kembali browser.

### B. Membuka dari HP / Tablet Pegawai (Wi-Fi Toko)
1. Pastikan HP/tablet terhubung ke **Wi-Fi toko yang sama** dengan PC kasir.
2. Lihat baris **`HP / Tablet (Wi-Fi)`** pada jendela status di PC kasir — contoh: **`http://192.168.1.8:8002`**.
3. Ketik alamat tersebut di browser HP (**Chrome** / **Safari**), lalu *(opsional)* pilih menu browser → **Tambahkan ke Layar Utama (Add to Home Screen)** agar praktis seperti aplikasi.

> **Penting (Keamanan Wi-Fi Toko):** Karena alamat ini bisa dibuka perangkat lain di jaringan Wi-Fi toko, **sangat disarankan mengaktifkan PIN Admin** (lihat [Bab 6](#6-keamanan-pin-admin-wajib-untuk-ubah-data)) agar hanya pemilik/staf berwenang yang bisa mengubah stok dan harga.

### C. Mematikan Aplikasi Saat Tutup Toko
1. Di browser, kunci sesi PIN terlebih dahulu bila sedang terbuka (**`Admin MM:SS`** → **`Kunci Sesi Sekarang`**).
2. Buka jendela status **StationeryIQ** di taskbar → tekan **`Ctrl + C`** (atau langsung klik tombol silang **`X`** di pojok kanan atas jendela).

### D. Jika Nanti Pindah ke VPS Sewa
Saat toko sudah menyewa VPS dan tim teknis memindahkan aplikasi ke server cloud (`docs/DEPLOY.md`), pegawai toko **tidak perlu lagi mengklik ikon launcher lokal** — cukup buka alamat **`https://<domain-atau-ip-vps>`** dari HP, tablet, atau laptop mana pun (24 jam sehari, termasuk dari rumah).

---

## 3. Mengenal Tampilan & Bagian Layar

### A. Menu Samping (Sidebar Kiri)
Di layar HP/tablet, ketuk ikon garis tiga **`☰`** di pojok kiri atas untuk membuka menu samping.

| Kelompok | Menu | Fungsi |
| :--- | :--- | :--- |
| **Menu Utama** | **Dashboard** | Ringkasan KPI, grafik stok, kesehatan stok, dan daftar stok kritis. |
| **Menu Utama** | **Manajemen Inventory** | Tabel seluruh katalog produk dengan pencarian, filter, sorting, CRUD, dan impor/ekspor. Badge angka menunjukkan total varian. |
| **Menu Utama** | **Stok Menipis** | Daftar khusus barang berstatus **HABIS** atau **MENIPIS** untuk prioritas restock. |
| **Asisten Cerdas** | **Asisten AI (Penuh)** | Membuka ruang chat AI dalam tampilan layar penuh (berlabel `CRUD`). |
| **Aksi Cepat** | **Tambah Barang Baru** | Langsung membuka form tambah produk/varian baru. |
| **Aksi Cepat** | **Impor CSV / Excel** | Langsung membuka jendela impor massal 2 tahap. |
| **Aksi Cepat** | **Pengaturan AI & Model** | Mengatur provider AI (`Cloud API` / `Local Ollama`) dan pemilihan model. |
| **Aksi Cepat** | **Pengaturan Keamanan & PIN** | Mengatur durasi timeout sesi admin dan mengaktifkan/mengganti PIN. |
| **Bagian Bawah** | **Status Engine** | Menampilkan database aktif (`SUPABASE` atau `MOCK`), mode & model LLM, serta tombol **`Sync Embedding`** jika ada varian baru belum ter-indeks. |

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

## 4. Halaman Dashboard (Ringkasan Utama)

Halaman pertama saat membuka StationeryIQ berisi ringkasan kondisi toko dalam satu layar:

1. **Banner Aksi Cepat**: tombol **`Tambah Barang`**, **`Impor CSV/Excel`**, dan **`Export Excel`** (langsung mengunduh Laporan Excel 5-Sheet seluruh katalog).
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

## 5. Memahami 3 Lokasi & Status Stok

Setiap barang memiliki **3 lokasi penyimpanan** yang dicatat terpisah dan dijumlahkan otomatis menjadi **Total Stok**:

| Lokasi | Nama di Aplikasi | Kegunaan |
| :--- | :--- | :--- |
| **Toko** | `Stok Toko` | Barang pajangan dan siap jual langsung di etalase/rak toko. |
| **Gudang** | `Gudang` (`Stok Gudang`) | Persediaan cadangan di ruang gudang toko. |
| **Rumah** | `Rumah` (`Stok Rumah`) | Persediaan cadangan yang disimpan di rumah pemilik. |

### Aturan Status Stok Otomatis

| Status | Warna Badge | Aturan | Arti bagi Pegawai Toko |
| :--- | :---: | :--- | :--- |
| **TERSEDIA** | Hijau | `Total Stok > Min. Stok` *(atau `Min. Stok = 0` dan `Total > 0`)* | Stok aman, tidak perlu dipesan segera. |
| **MENIPIS** | Kuning | `0 < Total Stok <= Min. Stok` | Stok mulai menipis — segera jadwalkan restock/order supplier. |
| **HABIS** | Merah | `Total Stok = 0` | Barang kosong di **seluruh** lokasi (Toko, Gudang, dan Rumah). |

> **Contoh:** Pulpen A memiliki stok Toko `2`, Gudang `3`, Rumah `0` (`Total = 5`), dan `Min. Stok = 5`. Karena `5 <= 5`, status otomatis **`MENIPIS`**.

---

## 6. Keamanan PIN Admin (Wajib untuk Ubah Data)

Agar stok tidak berubah tanpa sengaja oleh pengunjung atau staf yang belum berwenang, **seluruh aksi ubah data** dilindungi **PIN Admin**:
- Tambah Barang Baru (`+ Tambah Barang`)
- Edit Barang
- Sesuaikan Stok Cepat (`+ Restock`)
- Hapus Varian Permanen
- Pratinjau & Simpan Impor CSV/Excel
- Sinkronisasi Embedding (`Sync Embedding`)
- Konfirmasi Usulan Perubahan lewat Chatbot AI
- Ganti PIN & Ubah Durasi Timeout

> **Melihat data dan bertanya cek stok/harga ke Asisten AI tidak memerlukan PIN.**

### A. Membuka & Mengunci Sesi PIN
1. Klik **`Terkunci (PIN)`** di header atas → **`Buka Kunci (Masukkan PIN)`** *(atau langsung klik tombol aksi ubah data — jendela PIN muncul otomatis)*.
2. Masukkan PIN Admin → klik **`Buka Kunci`**. Tombol header berubah hijau dengan hitung mundur waktu (default **`10 menit`**, contoh: **`Admin 09:58`**).
3. Setelah selesai bekerja, klik **`Admin MM:SS`** → **`Kunci Sesi Sekarang`**.

### B. Mengatur Durasi Timeout & Mengganti PIN
Buka **`Pengaturan Keamanan & PIN`** (dari sidebar atau menu tombol PIN):
1. **Durasi Timeout Sesi CRUD**: pilih preset cepat **`5`**, **`10`**, **`15`**, **`30`**, **`60` mnt** atau ketik angka **1–120 menit**, lalu klik **`Simpan Durasi`**.
2. **Ganti / Aktifkan PIN Admin**: isi **PIN Saat Ini** *(kosongkan jika baru pertama kali mengaktifkan PIN)*, **PIN Baru** *(4–64 karakter)*, dan **Konfirmasi PIN Baru**, lalu klik **`Simpan PIN Baru`**.

> **Proteksi Keamanan Otomatis:**
> - PIN disimpan dalam bentuk *hash* (`PBKDF2-HMAC-SHA256`), bukan teks biasa.
> - Mengganti PIN langsung **mencabut seluruh sesi admin lama** di semua perangkat.
> - Gagal memasukkan PIN **5× berturut-turut** dalam 5 menit akan mengunci percobaan selama **5 menit** (error `429`).

---

## 7. Manajemen Inventory (Cari, Tambah, Edit, Restock & Hapus)

Buka menu **`Manajemen Inventory`** di sidebar untuk mengelola seluruh katalog produk.

### A. Mencari, Memfilter, & Mengurutkan
- **Kotak Cari**: ketik SKU, nama barang, merk, varian/ukuran, atau kategori.
- **Filter**: **`Semua Tipe`** (`ATK`/`SERAGAM`), **`Semua Kategori`**, dan **`Semua Status`** (`TERSEDIA`/`MENIPIS`/`HABIS`).
- **Urutkan**: `SKU A–Z`, `Nama A–Z`, `Stok Terendah`, `Stok Tertinggi`, `Harga Termurah`, atau `Harga Termahal`.
- **Reset Filter** *(ikon panah melingkar)* dan **Pagination** (`15`, `25`, `50`, atau `100 / hal` + `Sebelumnya`/`Berikutnya`).

### B. Tambah Barang Baru
1. Klik **`Tambah Barang`**.
2. Isi kolom wajib (`*`): **Tipe Katalog**, **Kategori**, **Nama / Merk Barang**, **Varian / Ukuran**, dan **Harga (IDR / Rp)** *(angka saja tanpa titik, mis. `4500`)*.
3. Atur **Stok Toko / Gudang / Rumah** dan **Min. Stok** *(default `5`)*.
4. **Nama Induk**, **SKU / Variant ID**, dan **Product ID** opsional — kosongkan agar dibuat otomatis (mis. `ATK051-01`).
5. Klik **`Simpan Barang`** *(buka PIN jika diminta)*.

### C. Edit Detail Barang
Klik tombol **Edit** pada baris barang → perbarui data yang dibutuhkan → klik **`Simpan Barang`**.

### D. Sesuaikan Stok Cepat (`+ Restock`)
Cara tercepat saat barang masuk, terjual, opname, atau **pindah stok antar Toko–Gudang–Rumah**:
1. Klik **`+ Restock`** pada baris barang.
2. Pilih mode:
   - **`Tambah / Kurang (+/-)`**: contoh `+10` di Toko (barang masuk), `-3` di Toko (keluar), atau **`+5` Toko & `-5` Gudang** sekaligus (pindah lokasi).
   - **`Set Angka Langsung`**: masukkan stok fisik hasil hitung/opname.
3. Periksa **pratinjau stok baru** (stok tidak boleh `< 0`) → klik **`Simpan Stok`**.

### E. Hapus Varian Permanen & Sync Embedding
- **Hapus Varian**: klik **Hapus** → baca peringatan **`Hapus Varian Permanen?`** → klik **`Ya, Hapus Permanen`** *(tidak dapat dibatalkan)*.
- **`Sync Embedding`**: muncul otomatis di **Status Engine** (sidebar) & toolbar **Manajemen Inventory** jika ada barang baru belum ter-indeks untuk pencarian AI. Klik dengan sesi PIN terbuka.

---

## 8. Halaman Stok Menipis & Habis

- Gunakan filter tab **`Semua`**, **`Habis`**, atau **`Menipis`**.
- Lihat rincian **`Toko / Gudang / Rumah`**, **`Total / Min`**, badge **Status**, dan tombol **`Restock Cepat`**.
- Klik **`Export Excel`** di kanan atas untuk mengunduh daftar prioritas restock siap kirim ke supplier.

---

## 9. Ekspor & Impor Data Massal (CSV & Excel 5-Sheet)

### A. Ekspor Laporan (Excel & CSV)
Dari menu **Manajemen Inventory**, klik **`Ekspor`**:

| Pilihan | Isi File | Kapan Digunakan |
| :--- | :--- | :--- |
| **`Laporan Excel (.xlsx) — Filter Aktif`** | Excel 5-sheet sesuai filter yang aktif. | Laporan kategori tertentu, merk, atau barang habis saja. |
| **`Laporan Excel Lengkap (.xlsx)`** | Excel 5-sheet untuk **seluruh katalog**. | Laporan bulanan pemilik atau cadangan (*backup*). |
| **`Ekspor CSV (.csv) — Filter Aktif`** | Data mentah UTF-8 sesuai filter aktif. | Olah cepat di spreadsheet lain atau impor ulang. |

#### Isi 5 Sheet pada Laporan Excel (`.xlsx`)
1. **`Ringkasan & Insight`**: dashboard eksekutif berisi kartu KPI, grafik, ringkasan katalog, dan insight bisnis otomatis.
2. **`Analisa Kategori`**: rekap unit & nilai stok per kategori lengkap dengan formula Excel dinamis, grafik, dan merk teratas.
3. **`Prioritas Restock`**: daftar barang `HABIS` dan `MENIPIS` siap pakai untuk daftar belanja / *Purchase Order* (PO) supplier.
4. **`Analisa Produk & ABC`**: klasifikasi **Pareto ABC** (nilai stok terbesar), pajangan kosong, produk teratas, dan audit kualitas data.
5. **`Data Inventory`**: tabel lengkap per SKU — **aman diedit lalu diimpor ulang langsung** ke StationeryIQ.

*(Karakter formula berbahaya seperti `=`, `+`, `-`, `@` otomatis dinetralkan agar file aman dibuka di Excel / Google Sheets.)*

### B. Impor Data Massal (2 Tahap Aman)
1. Klik **`Impor CSV / Excel`** → *(opsional)* unduh **`Template .xlsx`** atau **`Template .csv`**.
   - Kolom resmi: `variant_id`, `product_id`, `dataset_type`, `category`, `base_name`, `brand_or_name`, `variant_value`, `variant_type`, `price`, `stock_store`, `stock_inv`, `stock_home`, `min_stock`.
2. Pilih file **`.csv`**, **`.xlsx`**, atau **`.xls`** (maksimal **5 MB**).
3. Klik **`Pratinjau & Validasi`** *(perlu sesi PIN terbuka; database belum berubah)*.
4. Periksa 4 angka: **Total Baris**, **Barang Baru**, **Akan Diperbarui** *(mode Upsert berdasarkan `variant_id`)*, dan **Baris Error**.
5. Jika sudah sesuai, klik **`Konfirmasi & Impor Sekarang`** dalam waktu **10 menit**.

---

## 10. Menggunakan Asisten AI (Cek Stok, Safe CRUD & Riwayat)

Buka lewat tombol biru **`Asisten AI`** di pojok kanan atas *(panel samping)* atau menu **`Asisten AI (Penuh)`** di sidebar *(layar penuh)*. Panjang pesan: 2–1.000 karakter.

### A. Cek Stok, Harga, Ukuran & Pertanyaan Lanjutan
- *"Cek stok pulpen hitam yang tersedia"*
- *"Seragam putih SD ukuran M masih ada?"*
- *"Buku tulis Sinar Dunia harga berapa?"*
- *"bolpoin itam"* *(tetap paham sinonim dan sedikit typo)*
- *"Kalau ukuran L ada berapa?"* *(paham pertanyaan lanjutan)*
- *"Barang apa yang cocok buat persiapan masuk sekolah SD?"*

### B. Ubah Data Lewat Chat (Safe Chatbot CRUD)
4 perintah yang didukung *(jika lokasi tidak disebut saat adjust stok, otomatis diarahkan ke **Stok Toko**)*:
1. **Sesuaikan Stok**: *"Tambah stok Snowman V7 di toko 10 pcs"* / *"Kurangi stok ... 2 di toko"* / *"Set stok gudang ... jadi 50"*
2. **Ubah Harga / Detail**: *"Ubah harga buku tulis Sinar Dunia 38 lembar jadi 4500"*
3. **Tambah Produk Baru**: *"Tambah produk baru Penggaris Butterfly 30cm, kategori Penggaris, harga 3500, stok toko 20"*
4. **Hapus Varian**: *"Hapus produk [nama / SKU barang]"*

> **Kartu Konfirmasi Wajib (Anti-Salah Ubah):**
> - Chatbot **tidak pernah langsung menulis ke database**. Sistem memunculkan perbandingan **Sebelum → Sesudah** (berlaku **~5 menit**, sekali pakai).
> - Khusus aksi **Hapus (`delete`)**, wajib mencentang **kotak konfirmasi ekstra**.
> - Klik **`Konfirmasi`** (buka PIN jika terkunci) untuk menyimpan, atau **`Batal`** untuk membatalkan.

### C. Riwayat Chat, Ganti Sesi & Auto-Rotasi 15 Chat
- **Badge `0/15`**: percakapan otomatis membuka sesi baru setiap **15 pertanyaan** agar cepat dan hemat token.
- **Tombol `+`**: mulai chat baru kapan saja.
- **Tombol `Riwayat`**: membuka sesi lama milik browser ini saja (**`Sesi #------`**, mode *hanya baca* → klik **`Kembali ke Sesi Aktif`**).
- **Tombol `Ganti Sesi`**: membuat sesi anonim baru terpisah — berguna bila 1 komputer/tablet dipakai bergantian tanpa akun login.

---

## 11. Pengaturan AI & Model (Admin / Teknis)

Menu **`Pengaturan AI & Model`** biasanya hanya diatur oleh pemilik/tim teknis:
- **`Cloud API (BYOK)`** vs **`Local (Ollama)`**
- **Base URL Endpoint**: kosongkan untuk memakai default server.
- **API Key**: klik **`Lihat`** untuk memeriksa ketikan *(disimpan hanya di browser sesi Anda)*.
- **`Fetch Model`** + **`Filter model...`** untuk memilih model dari endpoint aktif.
- **`Reset Default Server`** & **`Simpan & Terapkan`**.

---

## 12. SOP Singkat Harian Pegawai Toko

| Waktu | Langkah Rutin Pegawai | Menu / Aksi |
| :--- | :--- | :--- |
| **Pagi (Buka Toko)** | 1. Klik dua kali ikon **`StationeryIQ`** di Desktop PC kasir → tunggu browser terbuka otomatis.<br>2. Pastikan status **hijau (`Terhubung`)** dan bagikan alamat **`HP / Tablet (Wi-Fi)`** bila staf memakai HP.<br>3. Cek **`Perlu Restock`** & **`Stok Menipis`**. | Ikon Desktop → `Dashboard` → `Stok Menipis` |
| **Saat Melayani Pembeli** | 1. Cek stok 3 lokasi, ukuran seragam, & harga lewat **Pencarian Header** atau **`Asisten AI`** (PC maupun HP Wi-Fi). | Header Search / `Asisten AI` |
| **Barang Terjual / Pindah Lokasi** | 1. Gunakan **`+ Restock`** mode `Tambah / Kurang (+/-)` atau perintah lewat Asisten AI + **Kartu Konfirmasi**. | `Manajemen Inventory` / `Asisten AI` |
| **Barang Datang (Restock)** | 1. Sedikit barang: **`Stok Menipis`** → **`Restock Cepat`**.<br>2. Banyak barang: **`Impor CSV / Excel`** → **`Pratinjau & Validasi`** → **`Konfirmasi & Impor Sekarang`**. | `Stok Menipis` / `Impor CSV/Excel` |
| **Mingguan / Akhir Bulan** | 1. Klik **`Export Excel`** untuk arsip **Laporan Excel 5-Sheet** (`Prioritas Restock` & `Analisa Produk & ABC`). | `Dashboard` / `Ekspor` |
| **Sore (Tutup Toko)** | 1. Kunci sesi PIN (**`Admin MM:SS`** → **`Kunci Sesi Sekarang`**).<br>2. *(Mode lokal)* Buka jendela status **StationeryIQ** → tekan **`Ctrl + C`** atau tutup jendela. | Header + Jendela Status |

---

## 13. Pemecahan Masalah (Troubleshooting)

| Kendala / Pesan Error | Penyebab Umum | Cara Mengatasi |
| :--- | :--- | :--- |
| Ikon `StationeryIQ` muncul pesan **Ollama belum terpasang** | Ollama belum di-install di PC kasir | Pilih **`Y`** untuk membuka https://ollama.com/download, install Ollama, lalu klik ulang ikon `StationeryIQ`. |
| **Download model `qwen3-embedding:0.6b` gagal** | Koneksi internet terputus saat unduh pertama | Pastikan internet stabil lalu klik dua kali ikon `StationeryIQ` lagi (unduhan dilanjutkan/diulang otomatis). |
| **HP / Tablet tidak bisa membuka alamat Wi-Fi** | Beda Wi-Fi atau diblokir Windows Firewall | Pastikan PC & HP di **Wi-Fi yang sama**, lalu izinkan port **`8002`** pada *Private Network* di Windows Firewall (lihat [Bab 15.B](#b-setup-awal-pc-kasir-sekali-saja--untuk-tim-teknis)). |
| **Server tiba-tiba mati / HP tidak bisa akses** | Jendela status `StationeryIQ` tertutup atau PC kasir *sleep* | Klik dua kali ikon **`StationeryIQ`** di Desktop untuk menyalakan kembali *(aktifkan mode *Never Sleep* di pengaturan daya Windows saat toko buka)*. |
| Tampilan masih versi lama setelah ada update | Cache browser lama | Tekan **`Ctrl + Shift + R`** (*hard refresh*) di PC, atau muat ulang halaman di HP. |
| Status server **merah** / gagal memuat data | Internet terputus (Supabase) atau server restart | Cek internet toko, tunggu 10–15 detik, lalu muat ulang halaman. |
| Error **`429`** / Terlalu banyak percobaan PIN | Salah PIN **5× berturut-turut** | Sistem mengunci sementara **5 menit**. Tunggu hingga selesai lalu coba PIN yang benar. |
| Lupa PIN Admin | PIN disimpan sebagai *hash* aman | Hubungi pemilik toko atau tim teknis untuk mereset file `.admin_pin.json` di server/PC. |
| Jawaban AI bertuliskan *"data stok langsung dari katalog"* | Layanan AI sibuk / timeout | Angka stok & harga yang tampil tetap **asli langsung dari database** dan akurat. |
| Kartu konfirmasi CRUD gagal / kedaluwarsa | Lewat **~5 menit** atau sudah dipakai | Kirim ulang perintah ubah data di chat untuk membuat kartu konfirmasi baru. |
| Barang baru belum ketemu di Asisten AI | Vektor pencarian belum tersinkron | Buka sesi PIN → klik **`Sync Embedding`** di sidebar / toolbar *Manajemen Inventory*. |
| File impor ditolak / gagal konfirmasi | > **5 MB**, format salah, atau pratinjau lewat **10 menit** | Gunakan **`Template .xlsx` / `.csv`**, pastikan ≤ **5 MB**, lalu ulangi **Pratinjau & Validasi** di tab yang sama. |

---

## 14. Pertanyaan yang Sering Diajukan (FAQ)

**Q: Apakah saat ini aplikasi wajib online untuk dibuka di PC kasir?**  
A: Jika terhubung ke **Supabase** dan **Cloud API LLM**, PC kasir membutuhkan internet. Model embedding (`qwen3-embedding:0.6b`) sudah berjalan lokal lewat Ollama sehingga pencarian tetap cepat. *(Untuk VPS sewa nanti, aplikasi akan berjalan 24/7 di cloud.)*

**Q: Kenapa jendela hitam/biru status harus tetap dibiarkan terbuka?**  
A: Jendela tersebut adalah "mesin" aplikasi StationeryIQ di PC kasir. Anda boleh me-minimize-nya ke taskbar, tetapi jangan ditutup selama kasir/HP toko masih memakai aplikasi.

**Q: Apakah pegawai perlu membuat akun atau login email?**  
A: **Tidak.** Melihat stok dan bertanya ke AI tidak butuh login. Hanya saat **mengubah data** diperlukan **PIN Admin**.

**Q: Apakah bertanya ke Asisten AI bisa tidak sengaja mengubah stok?**  
A: **Tidak mungkin.** Perintah ubah/hapus wajib melewati **Kartu Konfirmasi** dan **PIN Admin** terlebih dahulu.

**Q: Kalau nanti pindah ke VPS sewa, apakah cara pakai menunya berubah?**  
A: **Sama persis.** Bedanya hanya alamat yang dibuka berubah dari `http://127.0.0.1:8002` menjadi `https://<domain-atau-ip-vps>` dan PC kasir tidak perlu lagi menyalakan server lokal.

**Q: Mengapa chat saya otomatis pindah ke sesi baru setelah 15 pertanyaan?**  
A: Fitur **auto-rotasi tiap 15 pertanyaan** menjaga performa cepat dan hemat token AI. Chat sebelumnya tetap tersimpan aman di tombol **`Riwayat`**.

---

## 15. Lampiran Teknis: Struktur Data Katalog & Setup Awal PC

*(Bagian ini untuk tim teknis / Data Science — pegawai toko sehari-hari tidak perlu menghafalnya.)*

### A. Struktur 3 Tabel Inventaris Aktif
1. **`products`**: `product_id`, `dataset_type` (`ATK` | `SERAGAM`), `category`, `base_name`, `category_synonyms`
2. **`product_variants`**: `variant_id`, `product_id`, `brand_or_name`, `variant_value`, `variant_type` (`variant_name` | `size`), `price`, `min_stock`, `search_document`, `fts`, `embedding` (`vector(1024)`)
3. **`inventory_stocks`**: `variant_id`, `stock_source` (`stock_store` | `stock_inv` | `stock_home`), `quantity`

> Perubahan angka stok di `inventory_stocks` langsung terbaca *real-time* tanpa membuat ulang embedding. Penambahan/perubahan nama produk melalui UI atau impor CSV/Excel otomatis menyinkronkan embedding.

### B. Setup Awal PC Kasir (Sekali Saja — Untuk Tim Teknis)
1. Install **Python 3.11+** dan **Ollama** (https://ollama.com/download).
2. Di folder repo, siapkan environment & file `.env`:
   ```powershell
   python -m venv env
   env\Scripts\pip install -r backend\requirements.txt
   copy backend\.env.example backend\.env
   ```
   Isi `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `BYOK_BASE_URL`, `BYOK_API_KEY`, dan **sangat disarankan mengisi `ADMIN_PIN`** sebelum dipakai di jaringan Wi-Fi toko.
3. Izinkan port **`8002`** di Windows Firewall *(profil Private Network)* agar HP/tablet Wi-Fi toko dapat terhubung (jalankan PowerShell *as Administrator*):
   ```powershell
   New-NetFirewallRule -DisplayName "StationeryIQ LAN (8002)" -Direction Inbound -Protocol TCP -LocalPort 8002 -Action Allow -Profile Private
   ```
4. Klik dua kali **`launcher\Pasang_Shortcut_Desktop.bat`** untuk memasang ikon **`StationeryIQ`** di Desktop.
5. Untuk panduan migrasi ke **VPS sewa** (Docker Compose atau systemd + Caddy), lihat [`docs/DEPLOY.md`](DEPLOY.md).

---

**Kontak Dukungan Tim Capstone StationeryIQ:**  
Jika menemukan kendala teknis atau ketidaksesuaian stok saat penggunaan di toko, catat **nama barang / SKU** dan lampirkan **tangkapan layar (*screenshot*)**, lalu hubungi tim pengembang (Full Stack Developer / Data Science / GenAI Engineering).
