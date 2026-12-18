# Panduan Deployment — StationeryIQ (Toko Anugerah)

StationeryIQ terdiri dari 3 komponen ringan:
- **Frontend:** file statis (`frontend/index.html`, `styles.css`, `app.js`, `config.js`) tanpa *build step*.
- **Backend API:** FastAPI + Uvicorn (`backend/`) dengan endpoint resmi `/api/v1/*`.
- **Database:** Supabase (PostgreSQL + `pgvector` + `pg_trgm`).

> **Aturan Keamanan:** Semua kredensial (`SUPABASE_SERVICE_ROLE_KEY`, `BYOK_API_KEY`) wajib hanya berada di `backend/.env` sisi server (`chmod 600`), jangan pernah di-commit ke Git atau diletakkan di kode frontend.

---

## Opsi 1 (Direkomendasikan): Single VPS Ubuntu + Caddy + Systemd

Pola ini paling stabil untuk Live Demo & operasional toko (tanpa *cold start*, SSL otomatis dari Caddy, dan **1 domain same-origin** sehingga nol masalah CORS).

### Prasyarat VPS
- Ubuntu Linux (RAM >= 1 GB sudah cukup untuk mode Cloud BYOK API; jangan jalankan Ollama lokal di VPS RAM <= 2 GB).
- `python3`, `python3-venv`, `git`, dan `caddy` terpasang.
- DNS A-record subdomain target (`capstone.rilah.site`) sudah diarahkan ke IP publik VPS.

### Langkah Deploy di VPS

1. **Clone repositori dan buat virtual environment:**
   ```bash
   sudo mkdir -p /var/www/stationeryiq
   sudo chown -R ubuntu:caddy /var/www/stationeryiq
   git clone git@github.com:Heda312/StationeryIQ.git /var/www/stationeryiq

   cd /var/www/stationeryiq
   python3 -m venv env
   ./env/bin/pip install --upgrade pip
   ./env/bin/pip install -r backend/requirements.txt
   ```

2. **Siapkan `backend/.env` di VPS:**
   ```bash
   cp backend/.env.example backend/.env
   chmod 600 backend/.env
   nano backend/.env
   ```
   Isi variabel wajib:
   ```env
   SUPABASE_URL=https://<project-ref>.supabase.co
   SUPABASE_SERVICE_ROLE_KEY=<service-role-secret-key>
   # Arahkan ke URL tunnel Ollama laptop (Cloudflare Tunnel / ngrok / SSH reverse tunnel):
   OLLAMA_BASE_URL=https://<ollama-tunnel-anda>/v1
   # Opsional jika beralih ke Cloud BYOK API:
   BYOK_BASE_URL=
   BYOK_API_KEY=
   ALLOWED_ORIGINS=https://capstone.rilah.site
   ```
   > **Catatan Mode AI (`backend/app/config.py`):** Jika memakai **Ollama via tunnel** dari laptop tim, biarkan `DEFAULT_EMBEDDING_PROVIDER` dan `DEFAULT_LLM_PROVIDER` pada `"local"` — cukup set `OLLAMA_BASE_URL` di `backend/.env` ke URL tunnel. Jika suatu saat beralih ke Cloud BYOK, ubah keduanya ke `"api"` dan isi `BYOK_BASE_URL` + `BYOK_API_KEY`.

3. **Pasang service systemd backend (`127.0.0.1:8002`):**
   ```bash
   sudo cp /var/www/stationeryiq/deploy/vps/stationeryiq.service /etc/systemd/system/stationeryiq.service
   sudo systemctl daemon-reload
   sudo systemctl enable --now stationeryiq
   sudo systemctl status stationeryiq --no-pager
   ```

4. **Tambahkan konfigurasi Caddy:**
   Salin blok dari [`deploy/vps/Caddyfile.example`](../deploy/vps/Caddyfile.example) ke `/etc/caddy/Caddyfile` (ganti nama domain sesuai target), lalu validasi dan reload:
   ```bash
   sudo caddy validate --config /etc/caddy/Caddyfile
   sudo systemctl reload caddy
   ```
   Karena `frontend/config.js` otomatis memakai path relatif (`""`) di domain non-localhost, permintaan `/api/v1/*` langsung diteruskan Caddy ke `127.0.0.1:8002` tanpa konfigurasi URL manual.

5. **Verifikasi pasca-deploy:**
   ```bash
   curl -s https://capstone.rilah.site/api/v1/health
   ```
   Pastikan mengembalikan `{"status":"ok","db":"supabase",...}` (atau `"db":"mock"` sebelum kredensial Supabase diisi), lalu buka `https://capstone.rilah.site` di browser desktop dan HP.

### Update Cepat (Pasca-UAT / Bug Fix)
```bash
cd /var/www/stationeryiq
git pull --ff-only
sudo systemctl restart stationeryiq
```

---

## Opsi 2: PaaS Terpisah (Railway / Render + Vercel / cPanel)

### Backend (Railway / Render)
- **Railway:** menggunakan `Dockerfile` + `railway.json` otomatis.
- **Render:** gunakan Blueprint `render.yaml` (`rootDir: backend`, start: `uvicorn main:app --host 0.0.0.0 --port $PORT`).
- Isi env vars wajib di dashboard PaaS: `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `BYOK_BASE_URL`, `BYOK_API_KEY`, `ALLOWED_ORIGINS`.

### Frontend Statis (Vercel / cPanel)
- **Vercel:** Root Directory `frontend`, Framework Preset `Other`, Build Command kosong, Output Directory `.`.
- **cPanel:** Upload isi `frontend/` ke `public_html`.
- Jika backend di domain berbeda, ubah nilai cabang produksi di `frontend/config.js` ke URL backend PaaS (mis. `https://api.domain-anda.id`) dan pastikan `ALLOWED_ORIGINS` di backend sesuai persis (tanpa slash di akhir).

---

## Rencana Cadangan Demo Lokal (Jika Internet Toko Bermasalah)

Sesuai kriteria `TSK-FS-07`, siapkan laptop cadangan sebelum sesi Live Demo & UAT:
1. Pastikan repo lokal sudah terbaru (`git pull --ff-only`) dengan virtualenv `env/` terpasang.
2. Untuk mode **offline penuh** di laptop: pasang Ollama (`ollama serve`) dan pull model `qwen3-embedding:0.6b` + `Qwen3.5-0.8B:latest`, atau gunakan hotspot HP ke Supabase + Cloud BYOK API.
3. Jalankan 2 terminal di laptop:
   ```powershell
   # Terminal 1 (Backend :8000)
   cd backend
   ..\env\Scripts\uvicorn.exe main:app --host 127.0.0.1 --port 8000

   # Terminal 2 (Frontend :5500)
   cd frontend
   ..\env\Scripts\python.exe -m http.server 5500 --bind 127.0.0.1
   ```
4. Buka `http://127.0.0.1:5500` — `frontend/config.js` otomatis mengarah ke `http://127.0.0.1:8000`.
