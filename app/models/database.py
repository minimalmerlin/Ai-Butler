"""
Datenbankmodelle und Verbindung zu Neon PostgreSQL.

Tabellen:
- sessions    → Nutzer- und Chat-Kontext (Session-Isolation)
- tasks       → Aktive und abgeschlossene Aufgaben
- audit_events → Vollständiges Audit-Log aller Aktionen
"""
import enum
from datetime import datetime, UTC
from typing import Any

from sqlalchemy import (
    BigInteger,
    Column,
    DateTime,
    Enum,
    Integer,
    JSON,
    String,
    Text,
    create_engine,
)
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.config import get_settings


class Base(DeclarativeBase):
    pass


class TaskStatus(str, enum.Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    BLOCKED = "blocked"  # Durch PolicyEngine blockiert


class ChatSession(Base):
    """
    Speichert den Kontext einer Telegram-Chat-Session.
    Jeder Nutzer + Chat bekommt eine eigene Session — keine Vermischung.
    """
    __tablename__ = "sessions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(BigInteger, nullable=False, index=True)
    chat_id = Column(BigInteger, nullable=False, index=True)
    username = Column(String(255), nullable=True)

    # Nutzer-Präferenzen (Ausgabesprache, Format-Defaults etc.)
    preferences = Column(JSON, default=dict)

    # Letzter aktiver Task (für Folgefragen)
    last_intent = Column(String(100), nullable=True)
    last_task_id = Column(Integer, nullable=True)

    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(UTC))
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(UTC), onupdate=lambda: datetime.now(UTC))


class Task(Base):
    """
    Repräsentiert eine einzelne Nutzer-Anfrage mit ihrem vollständigen Verarbeitungsstatus.
    """
    __tablename__ = "tasks"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(BigInteger, nullable=False, index=True)
    chat_id = Column(BigInteger, nullable=False)

    # Erkannter Intent aus der Whitelist
    intent = Column(String(100), nullable=False)
    # Originale Nutzer-Nachricht (Metadaten, kein vollständiger Text für Datenschutz)
    message_length = Column(Integer, nullable=True)
    has_file = Column(Integer, default=0)

    status = Column(Enum(TaskStatus), default=TaskStatus.PENDING)
    error_message = Column(Text, nullable=True)

    # Welche Tools wurden vorgeschlagen / genehmigt / blockiert
    tools_proposed = Column(JSON, default=list)
    tools_approved = Column(JSON, default=list)
    tools_blocked = Column(JSON, default=list)

    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(UTC))
    completed_at = Column(DateTime(timezone=True), nullable=True)


class AuditEvent(Base):
    """
    Unveränderliches Audit-Log aller sicherheitsrelevanten Ereignisse.
    Wird niemals gelöscht — nur für Forensik und Debugging.
    """
    __tablename__ = "audit_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    task_id = Column(Integer, nullable=True, index=True)
    user_id = Column(BigInteger, nullable=True, index=True)

    event_type = Column(String(100), nullable=False)  # z.B. "policy_block", "intent_classified"
    event_data = Column(JSON, default=dict)  # Strukturierte Details zum Ereignis

    # Security-Entscheidungen
    decision = Column(String(50), nullable=True)  # "allowed", "blocked", "flagged"
    reason = Column(Text, nullable=True)

    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(UTC))


# --- Datenbankverbindung ---

_engine = None
_session_factory = None


def _get_engine():
    global _engine
    if _engine is None:
        settings = get_settings()
        _engine = create_async_engine(
            settings.database_url,
            echo=settings.debug,
            pool_size=5,
            max_overflow=10,
        )
    return _engine


def get_session_factory() -> async_sessionmaker:
    global _session_factory
    if _session_factory is None:
        _session_factory = async_sessionmaker(
            _get_engine(),
            class_=AsyncSession,
            expire_on_commit=False,
        )
    return _session_factory


async def init_db():
    """Erstellt alle Tabellen beim ersten Start (idempotent)."""
    engine = _get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def get_db() -> AsyncSession:
    """FastAPI-Dependency für Datenbankzugriff."""
    factory = get_session_factory()
    async with factory() as session:
        yield session
