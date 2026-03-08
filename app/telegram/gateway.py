"""
TelegramGateway: Webhook-Endpunkt und Telegram API-Kommunikation.

Ablauf einer eingehenden Nachricht:
1. Webhook-Secret prüfen (sofort 403 wenn falsch)
2. User-Autorisierung prüfen (Whitelist)
3. Rate-Limit prüfen
4. Nachricht verarbeiten (Intent → Task → Antwort)
5. Antwort an Telegram senden

SICHERHEIT:
- Webhook-Secret in jedem Request geprüft
- Nur autorisierte User-IDs werden verarbeitet
- Alle Eingaben gehen durch InputSanitizer
"""
import time
from collections import defaultdict

import httpx
from fastapi import APIRouter, Header, HTTPException, Request, status

from app.config import get_settings
from app.security.input_sanitizer import sanitize_text, validate_file
from app.security.policy_engine import is_user_allowed
from app.core.intent_router import route
from app.core.task_orchestrator import process
from app.core.session_manager import get_or_create_session, update_last_intent
from app.models.database import Task, TaskStatus, get_session_factory
from app.telegram.renderer import (
    split_message,
    format_processing_message,
    format_error_message,
)
from app.telegram.file_handler import download_file
from app.audit.logger import log_event

router = APIRouter()

# --- Rate Limiting (In-Memory, per User ID) ---
# user_id → liste von Timestamps der letzten Requests
_rate_limit_store: dict[int, list[float]] = defaultdict(list)


def _check_rate_limit(user_id: int) -> bool:
    """
    Prüft ob der Nutzer das Rate-Limit überschritten hat.
    Returns True wenn Request erlaubt ist.
    """
    settings = get_settings()
    now = time.time()
    window = 60.0  # 1 Minute

    # Alte Einträge bereinigen
    _rate_limit_store[user_id] = [
        t for t in _rate_limit_store[user_id] if now - t < window
    ]

    if len(_rate_limit_store[user_id]) >= settings.rate_limit_per_minute:
        return False

    _rate_limit_store[user_id].append(now)
    return True


async def _send_message(chat_id: int, text: str, parse_mode: str = "Markdown") -> None:
    """Sendet eine Nachricht an Telegram."""
    settings = get_settings()
    chunks = split_message(text)

    async with httpx.AsyncClient() as client:
        for chunk in chunks:
            await client.post(
                f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage",
                json={
                    "chat_id": chat_id,
                    "text": chunk,
                    "parse_mode": parse_mode,
                },
                timeout=10.0,
            )


async def _send_typing(chat_id: int) -> None:
    """Zeigt 'tippt...' Animation in Telegram an."""
    settings = get_settings()
    async with httpx.AsyncClient() as client:
        await client.post(
            f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendChatAction",
            json={"chat_id": chat_id, "action": "typing"},
            timeout=5.0,
        )


@router.post("/webhook/telegram")
async def telegram_webhook(
    request: Request,
    x_telegram_bot_api_secret_token: str | None = Header(default=None),
):
    """
    Hauptendpunkt für Telegram-Webhook-Updates.
    Wird von Telegram aufgerufen wenn eine Nachricht eingeht.
    """
    settings = get_settings()

    # --- 1. Webhook-Secret prüfen ---
    # Verhindert gefälschte Requests an unseren Endpunkt
    if x_telegram_bot_api_secret_token != settings.telegram_webhook_secret:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Ungültiger Token")

    update = await request.json()

    # --- Nur Nachrichten verarbeiten (keine anderen Update-Typen) ---
    message = update.get("message") or update.get("edited_message")
    if not message:
        return {"ok": True}  # Andere Update-Typen (callback_query etc.) ignorieren

    chat_id = message["chat"]["id"]
    user_info = message.get("from", {})
    user_id = user_info.get("id")
    username = user_info.get("username") or user_info.get("first_name", "Unbekannt")

    if not user_id:
        return {"ok": True}

    # --- 2. User-Autorisierung (Whitelist) ---
    if not is_user_allowed(user_id):
        await log_event(
            event_type="unauthorized_access",
            event_data={"user_id": user_id, "username": username},
            user_id=user_id,
            decision="blocked",
            reason="User nicht in ALLOWED_USER_IDS",
        )
        await _send_message(chat_id, format_error_message("not_authorized"), parse_mode="")
        return {"ok": True}

    # --- 3. Rate-Limit ---
    if not _check_rate_limit(user_id):
        await _send_message(chat_id, format_error_message("rate_limit"), parse_mode="")
        return {"ok": True}

    # --- 4. Bot-Commands abfangen ---
    text = message.get("text", "")
    if text.startswith("/"):
        await _handle_command(text, chat_id, user_id)
        return {"ok": True}

    # --- 5. Datei verarbeiten (falls vorhanden) ---
    file_bytes = None
    file_name = None
    has_file = False

    document = message.get("document")
    if document:
        raw_name = document.get("file_name", "datei.bin")
        file_size = document.get("file_size", 0)
        mime_type = document.get("mime_type")

        validation = validate_file(raw_name, file_size, mime_type)
        if not validation.is_valid:
            await _send_message(
                chat_id,
                f"❌ {validation.error}",
                parse_mode="",
            )
            return {"ok": True}

        file_bytes, _ = await download_file(
            file_id=document["file_id"],
            file_name=raw_name,
            file_size=file_size,
            mime_type=mime_type,
        )
        if file_bytes:
            file_name = raw_name
            has_file = True

    # --- 6. Text-Input bereinigen ---
    sanitized = sanitize_text(text or "")

    if sanitized.is_flagged:
        await log_event(
            event_type="input_flagged",
            event_data={"reason": sanitized.flag_reason, "length": sanitized.original_length},
            user_id=user_id,
            decision="flagged",
            reason=sanitized.flag_reason,
        )

    user_message = sanitized.text

    # Wenn kein Text und keine Datei → ignorieren
    if not user_message.strip() and not has_file:
        return {"ok": True}

    # --- 7. Session sicherstellen ---
    await get_or_create_session(user_id, chat_id, username)

    # --- 8. Task in DB anlegen ---
    factory = get_session_factory()
    task_id = None
    async with factory() as db:
        task = Task(
            user_id=user_id,
            chat_id=chat_id,
            intent="pending",
            message_length=len(user_message),
            has_file=1 if has_file else 0,
            status=TaskStatus.PENDING,
        )
        db.add(task)
        await db.commit()
        await db.refresh(task)
        task_id = task.id

    # --- 9. Intent klassifizieren ---
    routing = await route(user_message, has_file=has_file)

    await log_event(
        task_id=task_id,
        user_id=user_id,
        event_type="intent_classified",
        event_data={
            "intent": routing.intent,
            "confidence": routing.confidence,
            "reason": routing.reason,
        },
        decision="allowed",
    )

    # --- 10. "Tippt..." anzeigen + Verarbeitungshinweis senden ---
    await _send_typing(chat_id)
    processing_msg = format_processing_message(routing.intent)
    if processing_msg:
        await _send_message(chat_id, processing_msg, parse_mode="")

    # --- 11. Task verarbeiten ---
    async with factory() as db:
        task = await db.get(Task, task_id)
        if task:
            task.intent = routing.intent
            task.status = TaskStatus.PROCESSING
            await db.commit()

    result = await process(
        intent=routing.intent,
        user_message=user_message,
        user_id=user_id,
        chat_id=chat_id,
        task_id=task_id,
        file_bytes=file_bytes,
        file_name=file_name,
    )

    # --- 12. Task-Status aktualisieren ---
    async with factory() as db:
        task = await db.get(Task, task_id)
        if task:
            task.status = TaskStatus.COMPLETED if result.success else TaskStatus.FAILED
            task.tools_approved = result.tools_used
            await db.commit()

    await update_last_intent(user_id, chat_id, routing.intent, task_id)

    # --- 13. Antwort senden ---
    if not result.success or not result.response:
        await _send_message(chat_id, format_error_message("processing_error"), parse_mode="")
    else:
        await _send_message(chat_id, result.response)

    return {"ok": True}


async def _handle_command(command: str, chat_id: int, user_id: int) -> None:
    """Verarbeitet Bot-Commands wie /start, /help, /reset."""
    cmd = command.split()[0].lower()

    if cmd == "/start":
        msg = (
            "👋 Hallo! Ich bin dein persönlicher AI-Butler.\n\n"
            "Was kann ich für dich tun?\n\n"
            "🔍 *Recherche* — \"Recherchiere AI-Trends 2025\"\n"
            "📋 *Zusammenfassung* — \"Fasse diesen Text zusammen: ...\"\n"
            "💼 *LinkedIn-Post* — \"Schreib einen LinkedIn-Post über X\"\n"
            "✉️ *E-Mail* — \"Schreib eine E-Mail an Kunden über Y\"\n"
            "📄 *Datei analysieren* — Einfach eine PDF hochladen\n\n"
            "Schreib einfach los!"
        )
        await _send_message(chat_id, msg)

    elif cmd == "/help":
        msg = (
            "📖 *Hilfe*\n\n"
            "Ich verstehe natürliche Sprache auf Deutsch und Englisch.\n\n"
            "*Beispiel-Anfragen:*\n"
            "• \"Recherchiere Wettbewerber von Salesforce im SMB-Markt\"\n"
            "• \"Schreib einen LinkedIn-Post über Remote Work\"\n"
            "• \"Fasse diese Meeting-Notes zusammen: ...\"\n"
            "• \"Analysiere diese Datei\" + PDF hochladen\n\n"
            "*Commands:*\n"
            "/start — Willkommensnachricht\n"
            "/reset — Gesprächsverlauf löschen\n"
            "/help — Diese Hilfe"
        )
        await _send_message(chat_id, msg)

    elif cmd == "/reset":
        from app.core.session_manager import clear_history
        clear_history(user_id, chat_id)
        await _send_message(
            chat_id,
            "🔄 Gesprächsverlauf wurde gelöscht. Wir fangen neu an!",
            parse_mode="",
        )

    else:
        await _send_message(
            chat_id,
            "Unbekannter Command. Tippe /help für Hilfe.",
            parse_mode="",
        )
