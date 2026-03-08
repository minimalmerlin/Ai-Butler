"""
FastAPI Hauptanwendung.
Registriert alle Routes und initialisiert beim Start die Datenbank.
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.models.database import init_db
from app.telegram.gateway import router as telegram_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Wird beim Start und Stop der Anwendung ausgeführt."""
    await init_db()
    yield


app = FastAPI(
    title="AI-Butler",
    description="Persönlicher AI-Assistent über Telegram",
    version="1.0.0",
    lifespan=lifespan,
    # Swagger-Docs in Produktion deaktivieren (Security)
    docs_url="/docs" if get_settings().debug else None,
    redoc_url=None,
)

app.include_router(telegram_router)


@app.get("/health")
async def health_check():
    """Einfacher Health-Check für Monitoring."""
    return JSONResponse({"status": "ok", "service": "ai-butler"})
