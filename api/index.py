"""
Vercel Entry Point.
Vercel sucht nach einer Variable namens 'app' in dieser Datei.
"""
from app.main import app  # noqa: F401 — Vercel nutzt dieses 'app' direkt
