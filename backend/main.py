"""Thin ASGI entrypoint untuk kompatibilitas `uvicorn main:app` (dev lokal, Procfile, Render)."""

from __future__ import annotations

from app.main import app, create_app

__all__ = ["app", "create_app"]
