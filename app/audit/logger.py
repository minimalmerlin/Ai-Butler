"""
AuditLogger: Protokolliert alle sicherheitsrelevanten Ereignisse.

Was geloggt wird:
- Intent-Klassifikation
- Policy-Entscheidungen (erlaubt/blockiert)
- Tool-Ausführungen
- OutputGuard-Flags
- Fehler und Ausnahmen
- Geblockte Nutzer (nicht auf Whitelist)

Warum: Forensik, Debugging, Security-Audits.
"""
import logging
from datetime import datetime, UTC

from app.models.database import AuditEvent, get_session_factory

# Strukturiertes Python-Logging als Fallback (z.B. für Vercel-Logs)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("ai-butler.audit")


async def log_event(
    event_type: str,
    event_data: dict | None = None,
    task_id: int | None = None,
    user_id: int | None = None,
    decision: str | None = None,
    reason: str | None = None,
) -> None:
    """
    Speichert ein Audit-Event in der Datenbank und loggt es.

    Args:
        event_type: Ereignis-Typ (z.B. "policy_block", "intent_classified")
        event_data: Strukturierte Details zum Ereignis
        task_id: Zugehörige Task-ID (falls vorhanden)
        user_id: Telegram User-ID
        decision: "allowed", "blocked", "flagged", "error"
        reason: Menschenlesbare Begründung
    """
    # Immer strukturiert loggen (erscheint in Vercel-Logs)
    logger.info(
        "AUDIT | type=%s | decision=%s | user=%s | task=%s | reason=%s",
        event_type,
        decision,
        user_id,
        task_id,
        reason or (str(event_data) if event_data else ""),
    )

    # In Datenbank speichern (best-effort, kein Crash bei DB-Fehler)
    try:
        factory = get_session_factory()
        async with factory() as db:
            event = AuditEvent(
                task_id=task_id,
                user_id=user_id,
                event_type=event_type,
                event_data=event_data or {},
                decision=decision,
                reason=reason,
                created_at=datetime.now(UTC),
            )
            db.add(event)
            await db.commit()
    except Exception as e:
        # Audit-Logging darf die Hauptanwendung nie zum Absturz bringen
        logger.error("Audit-DB-Fehler (non-critical): %s", str(e))
