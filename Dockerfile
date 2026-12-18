# syntax=docker/dockerfile:1
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=8080 \
    SERVE_FRONTEND=true \
    FRONTEND_DIR=/app/frontend \
    ADMIN_PIN_STORE_PATH=/app/data/admin_pin.json

WORKDIR /app

# 1. Pasang dependensi Python (sumber tunggal: backend/requirements.txt)
COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --upgrade pip \
    && pip install -r /app/backend/requirements.txt

# 2. Salin kode backend & antarmuka frontend (disajikan same-origin oleh FastAPI)
COPY backend /app/backend
COPY frontend /app/frontend

# 3. Buat direktori data persisten & jalankan proses sebagai user non-root
RUN groupadd --system appgroup \
    && useradd --system --gid appgroup --create-home appuser \
    && mkdir -p /app/data \
    && chown -R appuser:appgroup /app

USER appuser
WORKDIR /app/backend

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.getenv(\"PORT\", \"8080\")}/health', timeout=4)" || exit 1

CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT:-8080} --proxy-headers --forwarded-allow-ips='*'"]
