"""
SessionManager: Verwaltet Nutzer-Sessions und Chat-Kontext.

SICHERHEIT:
- Jeder Nutzer hat seine eigene, isolierte Session
- Keine Datenvermischung zwischen verschiedenen Nutzern
- Konversations-History wird session-lokal gehalten
"""
from datetime import datetime, UTC

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.database import ChatSession, get_session_factory


# Maximale Anzahl gespeicherter Nachrichten pro Session (für Folgefragen)
MAX_HISTORY_LENGTH = 10


async def get_or_create_session(
    user_id: int,
    chat_id: int,
    username: str | None = None,
) -> ChatSession:
    """
    Gibt die Session für diesen Nutzer zurück oder erstellt eine neue.
    Jede user_id + chat_id-Kombination bekommt genau eine Session.
    """
    factory = get_session_factory()
    async with factory() as db:
        result = await db.execute(
            select(ChatSession).where(
                ChatSession.user_id == user_id,
                ChatSession.chat_id == chat_id,
            )
        )
        session = result.scalar_one_or_none()

        if session is None:
            session = ChatSession(
                user_id=user_id,
                chat_id=chat_id,
                username=username,
                preferences={},
            )
            db.add(session)
            await db.commit()
            await db.refresh(session)

        return session


async def update_last_intent(
    user_id: int,
    chat_id: int,
    intent: str,
    task_id: int | None = None,
) -> None:
    """Aktualisiert den zuletzt verwendeten Intent für Folgefragen."""
    factory = get_session_factory()
    async with factory() as db:
        await db.execute(
            update(ChatSession)
            .where(
                ChatSession.user_id == user_id,
                ChatSession.chat_id == chat_id,
            )
            .values(
                last_intent=intent,
                last_task_id=task_id,
                updated_at=datetime.now(UTC),
            )
        )
        await db.commit()


async def get_user_preference(
    user_id: int,
    chat_id: int,
    key: str,
    default=None,
):
    """Liest eine Nutzer-Präferenz aus der Session."""
    factory = get_session_factory()
    async with factory() as db:
        result = await db.execute(
            select(ChatSession.preferences).where(
                ChatSession.user_id == user_id,
                ChatSession.chat_id == chat_id,
            )
        )
        prefs = result.scalar_one_or_none() or {}
        return prefs.get(key, default)


# In-Memory Konversations-History (pro Prozess, nicht persistent)
# Für MVP ausreichend — bei Scale: Redis oder DB-basiert
_conversation_history: dict[str, list[dict]] = {}


def get_conversation_key(user_id: int, chat_id: int) -> str:
    return f"{user_id}:{chat_id}"


def add_to_history(user_id: int, chat_id: int, role: str, content: str) -> None:
    """Fügt eine Nachricht zur Session-History hinzu."""
    key = get_conversation_key(user_id, chat_id)
    if key not in _conversation_history:
        _conversation_history[key] = []

    _conversation_history[key].append({"role": role, "content": content})

    # History begrenzen
    if len(_conversation_history[key]) > MAX_HISTORY_LENGTH:
        _conversation_history[key] = _conversation_history[key][-MAX_HISTORY_LENGTH:]


def get_history(user_id: int, chat_id: int) -> list[dict]:
    """Gibt die Konversations-History für diese Session zurück."""
    key = get_conversation_key(user_id, chat_id)
    return _conversation_history.get(key, [])


def clear_history(user_id: int, chat_id: int) -> None:
    """Löscht die Konversations-History (z.B. bei /reset)."""
    key = get_conversation_key(user_id, chat_id)
    _conversation_history.pop(key, None)
