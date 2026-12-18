# Kanban — StationeryIQ

> **Board resmi:** GitHub Projects **"StationeryIQ MVP Board"** (owner `uuuujangkedu`),  
> ter-link ke repo ini — https://github.com/users/uuuujangkedu/projects/1  
> Snapshot diperbarui: **17 Desember 2026** (H-3 Live Demo & UAT 20 Des 2026).

## Backlog (Pasca-MVP)

| ID | PIC | Periode | Prioritas | Tugas |
|---|---|---|---|---|
| TSK-FS-10 | Rizki | Pasca-MVP | Sedang | Dashboard admin CRUD stok + transaksi + login |

## To Do / Menunggu Jadwal & Eksekusi Live

| ID | PIC | Periode | Prioritas | Tugas | Catatan |
|---|---|---|---|---|---|
| TSK-FS-08 | Rafi & Rizki | Minggu 4 | Tinggi | UAT interaktif dengan pemilik toko + final bug fixes | Lembar UAT (`docs/UAT_CHECKLIST.md`) sudah siap; eksekusi 20 Des 2026 |

## In Progress

| ID | PIC | Periode | Prioritas | Tugas | Catatan |
|---|---|---|---|---|---|
| TSK-FS-07 | Rizki | Minggu 4 | Tinggi | Deployment prototipe ke VPS (`https://capstone.rilah.site`, `Caddy + systemd`) | Live di `https://capstone.rilah.site` (mode mock sementara; tinggal isi `SUPABASE_*` & `OLLAMA_BASE_URL` tunnel di `backend/.env` VPS) |

## Done

| ID | PIC | Periode | Deliverable |
|---|---|---|---|
| TSK-FS-01 | Rafi | Minggu 1 | Setup repo GitHub, aturan branching, environment, CI (`ruff` + `pytest` + `node --check`), & Kanban Board |
| TSK-FS-02 | Rizki | Minggu 1 | Wireframe UI chat (disetujui tim) + skeleton FastAPI & frontend |
| TSK-FS-03 | Rafi | Minggu 2 | UI chat interaktif lengkap: riwayat chat, kartu `matched_products`, panel stok menipis, tombol `Chat Baru`, loading lock, WCAG AA, & responsif HP/tablet/desktop |
| TSK-FS-04 | Rizki | Minggu 2 | REST API resmi `/api/v1/*` (`health`, `chat`, `chat/history`, `categories`, `products`, `products/low-stock`) + konektor Supabase & fallback mock |
| TSK-FS-05 | Rafi & Rizki | Minggu 3 | Integrasi penuh Frontend ↔ Backend API ↔ Database ↔ Dual-Intent RAG (`frontend/config.js` auto-detect lokal/VPS) |
| TSK-FS-06 | Rafi | Minggu 3 | Suite uji E2E & validasi input ekstrem (`backend/tests/test_e2e.py`, 47 test hijau), verifikasi live browser desktop/tablet/HP, & changelog bug fix (`docs/UAT_CHECKLIST.md`) |
| TSK-FS-09 | Rafi | Minggu 4 | Buku Panduan Pengguna (`docs/USER_MANUAL.md`, siap ekspor PDF + slot screenshot & lampiran Data Dictionary DS) |

## Pengelolaan GitHub Project via CLI

```powershell
gh project list --owner uuuujangkedu
gh project item-list 1 --owner uuuujangkedu
gh project item-create 1 --owner uuuujangkedu --title "TSK-FS-xx ..." --body "PIC: ... · Minggu N · Prioritas"
```
