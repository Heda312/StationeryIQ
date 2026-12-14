# Deploy — StationeryIQ

Tiga bagian: **backend** (PaaS), **frontend** (statis: Vercel atau cPanel), **database** (Supabase, sudah hosted).

> Aturan: kredensial hanya di sisi server. Jangan pernah commit `.env` atau menaruh
> `SUPABASE_SECRET_KEY` di frontend/browser.

## 1. Backend (PaaS — contoh Render)

Opsi A — pakai blueprint:
1. Render → **New** → **Blueprint** → pilih repo ini. `render.yaml` akan terbaca.
2. Isi env vars saat diminta (lihat daftar di bawah).

Opsi B — manual:
1. Render → **New** → **Web Service** → connect repo.
2. **Root Directory:** `backend`
3. **Build Command:** `pip install -r requirements.txt`
4. **Start Command:** `uvicorn main:app --host 0.0.0.0 --port $PORT`
5. Tambah env vars.

Env vars wajib:

| Key | Nilai | Rahasia? |
|---|---|---|
| `SUPABASE_URL` | Project URL Supabase | tidak |
| `SUPABASE_SERVICE_ROLE_KEY` | Service role / secret key Supabase (alias `SUPABASE_SECRET_KEY` juga didukung) | **ya** |
| `BYOK_BASE_URL` | Base URL OpenAI-compatible (wajib bila mode `api` aktif di `backend/app/config.py`) | tidak |
| `BYOK_API_KEY` | API key provider LLM/Embedding cloud (wajib bila mode `api` aktif) | **ya** |
| `ALLOWED_ORIGINS` | origin frontend, mis. `https://stationeryiq.vercel.app` | tidak |

Catatan:
- `backend/Procfile` + `backend/runtime.txt` sudah disediakan (dipakai Railway/Heroku-style dan Render).
- Host lain: Railway/Fly.io ikut pola sama (root `backend`, start `uvicorn main:app --host 0.0.0.0 --port $PORT`).
- Verifikasi: `GET https://<host>/api/v1/health` (atau `/health`) → `{"status":"ok","db":"supabase",...}`.

## 2. Frontend (statis)

Frontend murni statis (tanpa build). Dua pilihan:

### Vercel
1. Vercel → **Add New** → **Project** → import repo.
2. **Root Directory:** `frontend`
3. **Framework Preset:** `Other` · **Build Command:** kosong · **Output Directory:** `.`
4. Deploy.
5. Edit `frontend/config.js` → `window.STATIONERYIQ_API = "https://<host-backend>"`, commit.

### cPanel
1. Upload isi `frontend/` ke `public_html`.
2. Edit `config.js` → set `window.STATIONERYIQ_API` ke URL backend.
3. (Opsional) `.htaccess` untuk cache statis.

## 3. Setelah frontend live

- Set `ALLOWED_ORIGINS` di backend ke origin frontend persis (mis. `https://stationeryiq.vercel.app`), lalu redeploy/restart backend.
- Buka situs → cek badge status "terhubung" dan uji chat.

## Tips

- Ubah `SUPABASE_URL`/key → restart backend.
- Pemilihan mode AI (`local`/`api`) dan nama model diatur terpusat di `backend/app/config.py`.
- Jangan aktifkan streaming bila backend di host yang buffer respons (mis. Passenger/cPanel).
