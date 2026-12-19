# Panduan Deployment — StationeryIQ (Toko Anugerah)

StationeryIQ terdiri dari 3 komponen ringan:
- **Frontend:** file statis (`frontend/index.html`, `styles.css`, `app.js`, `config.js`) tanpa *build step*.
- **Backend API:** FastAPI + Uvicorn (`backend/`) dengan endpoint resmi `/api/v1/*` yang sekaligus dapat menyajikan `frontend/` secara *same-origin*.
- **Database:** Supabase (PostgreSQL + `pgvector` + `pg_trgm`) — atau mode `mock` otomatis untuk testing/demo tanpa Supabase.

> **Catatan Deployment Live:** Instance produksi aktif dapat diakses di **https://stationeryiq.heda.my.id/** (berjalan di mode `supabase` dengan `qwen3-embedding:0.6b` lokal, LLM `api` `cbai/deepseek-v4.1-flash`, `pin_required: true`, dan `missing_embeddings: 0`). Pastikan aset HTML/JS/CSS tidak di-cache agresif di proxy/CDN (backend sudah mengirim `Cache-Control: no-store, no-cache, must-revalidate` untuk file statis tersebut).

> **Aturan Keamanan:** Semua kredensial (`SUPABASE_SERVICE_ROLE_KEY`, `BYOK_API_KEY`, `ADMIN_PIN`, `AUTH_SECRET_KEY`) wajib hanya berada di `backend/.env` sisi server (`chmod 600`), jangan pernah di-commit ke Git atau masuk ke image Docker (sudah diblokir oleh `.gitignore` dan `.dockerignore`).

---

## Opsi 1 (Direkomendasikan): Docker & Docker Compose di Server Linux

Pola ini paling cepat, portabel, dan siap pakai untuk **testing maupun produksi multi-session (tanpa akun)**: 1 container menyajikan Frontend UI + Backend API pada port yang sama (nol masalah CORS), berjalan sebagai user non-root `appuser`, dilengkapi `HEALTHCHECK`, serta volume persisten untuk menyimpan konfigurasi PIN/timeout admin.

### Prasyarat Server Linux
- Linux (Ubuntu / Debian / Rocky / dll.) dengan **Docker Engine** & **Docker Compose v2**.
- RAM >= 1 GB sudah cukup untuk mode Cloud BYOK API (jika menjalankan Ollama lokal di server yang sama, sesuaikan RAM/VRAM dengan model Ollama).

### Langkah Deploy dengan Docker Compose

1. **Clone repositori dan siapkan `backend/.env`:**
   ```bash
   git clone <url-repo-anda> StationeryIQ
   cd StationeryIQ
   cp backend/.env.example backend/.env
   chmod 600 backend/.env
   nano backend/.env
   ```
   Contoh isi `backend/.env` untuk produksi:
   ```env
   SUPABASE_URL=https://<project-ref>.supabase.co
   SUPABASE_SERVICE_ROLE_KEY=<service-role-secret-key>

   # Jika memakai Docker Compose, OLLAMA_BASE_URL otomatis diarahkan ke container `ollama` internal.
   # Jika memakai `docker run` tunggal dengan Ollama di host Linux:
   # OLLAMA_BASE_URL=http://host.docker.internal:11434/v1

   # Cloud BYOK API untuk LLM (OpenAI-compatible):
   BYOK_BASE_URL=https://<endpoint-anda>/v1
   BYOK_API_KEY=<api-key-anda>

   # Opsional: aktifkan PIN Admin & secret token agar bertahan saat restart container
   ADMIN_PIN=
   AUTH_SECRET_KEY=<isi-string-acak-panjang>
   ```

2. **Build & jalankan container (termasuk Ollama + auto-pull `qwen3-embedding:0.6b`):**
   ```bash
   docker compose up -d --build
   docker compose logs -f ollama-init   # tunggu hingga model embedding selesai diunduh
   ```
   *(Opsional: ubah port host dengan `APP_PORT=8080 docker compose up -d --build`.)*

3. **Verifikasi kesehatan container:**
   ```bash
   docker compose ps
   curl -s http://127.0.0.1:8002/health
   ```
   Buka `http://<IP-SERVER-LINUX>:8002` di browser (atau arahkan Cloudflare Tunnel ke `http://127.0.0.1:8002`).

### Alternatif: Build & Run `Dockerfile` Langsung (Tanpa Compose)

```bash
docker build -t stationeryiq:latest .

docker run -d \
  --name stationeryiq \
  --restart unless-stopped \
  -p 8002:8002 \
  --env-file backend/.env \
  -v stationeryiq_data:/app/data \
  --add-host=host.docker.internal:host-gateway \
  stationeryiq:latest
```

### Memasang Domain & HTTPS di Depan Docker (Cloudflare Tunnel / Caddy / Nginx)

Jika server Linux sudah punya domain, cukup arahkan Cloudflare Tunnel (`http://127.0.0.1:8002`) atau pasang reverse proxy mengarah ke container (`127.0.0.1:8002`):

**Contoh Caddy (`/etc/caddy/Caddyfile`):**
```caddy
stationeryiq.example.com {
    reverse_proxy 127.0.0.1:8002
}
```

**Contoh Nginx:**
```nginx
server {
    listen 80;
    server_name stationeryiq.example.com;

    client_max_body_size 10m;

    location / {
        proxy_pass http://127.0.0.1:8002;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

### Update Cepat di Server Linux (Docker)
```bash
cd StationeryIQ
git pull --ff-only
docker compose up -d --build
```

---

## Opsi 2: Single VPS Ubuntu + Caddy + Systemd (Non-Docker)

Jika ingin menjalankan langsung di host Linux tanpa Docker:

1. **Clone repositori dan buat virtual environment:**
   ```bash
   sudo mkdir -p /opt/stationeryiq
   sudo chown -R "$USER":caddy /opt/stationeryiq
   git clone <url-repo-anda> /opt/stationeryiq

   cd /opt/stationeryiq
   python3 -m venv env
   ./env/bin/pip install --upgrade pip
   ./env/bin/pip install -r backend/requirements.txt
   ```

2. **Siapkan `backend/.env` (`chmod 600 backend/.env`)** lalu pasang unit systemd (sesuaikan path di file service bila berbeda):
   ```bash
   sudo cp /opt/stationeryiq/deploy/vps/stationeryiq.service /etc/systemd/system/stationeryiq.service
   sudo systemctl daemon-reload
   sudo systemctl enable --now stationeryiq
   sudo systemctl status stationeryiq --no-pager
   ```

3. **Tambahkan konfigurasi Caddy** dari [`deploy/vps/Caddyfile.example`](../deploy/vps/Caddyfile.example) ke `/etc/caddy/Caddyfile`, lalu validasi & reload:
   ```bash
   sudo caddy validate --config /etc/caddy/Caddyfile
   sudo systemctl reload caddy
   ```

---

## Rencana Cadangan Demo Lokal (Jika Internet Toko Bermasalah)

1. Pastikan repo lokal sudah terbaru (`git pull --ff-only`) dengan virtualenv `env/` terpasang.
2. Untuk mode **offline penuh** di laptop: pasang Ollama (`ollama serve`) dan pull model `qwen3-embedding:0.6b` + `Qwen3.5-0.8B:latest`, atau gunakan hotspot HP ke Supabase + Cloud BYOK API.
3. Jalankan 1 terminal dari folder `backend/` (UI + API langsung tersedia di port `8000`):
   ```powershell
   cd backend
   ..\env\Scripts\uvicorn.exe main:app --host 127.0.0.1 --port 8000
   ```
4. Buka `http://127.0.0.1:8000` di browser.
