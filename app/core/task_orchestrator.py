"""
TaskOrchestrator: Steuert den Ablauf einer Nutzeranfrage.

Für jeden Intent gibt es einen definierten, deterministischen Ablauf.
Das LLM ist ein Werkzeug im Prozess — kein freier Agent.

Ablauf je nach Intent:
- research:      Suche → Daten sammeln → Analyse generieren
- analyze_file:  Datei parsen → Analyse generieren
- summarize:     Text verdichten (kein Tool-Aufruf nötig)
- draft_linkedin: Content erstellen (kein Tool-Aufruf nötig)
- draft_email:   E-Mail-Entwurf erstellen (kein Tool-Aufruf nötig)
- clarify:       Rückfrage formulieren
"""
from dataclasses import dataclass

from app.core.prompt_registry import get_system_prompt
from app.core.session_manager import get_history, add_to_history
from app.llm.llm_service import generate
from app.security.output_guard import check_output
from app.tools.tool_broker import execute_tool
from app.audit.logger import log_event


@dataclass
class OrchestratorResult:
    success: bool
    response: str
    intent: str
    tools_used: list[str]
    was_flagged: bool
    flag_reasons: list[str]


async def process(
    intent: str,
    user_message: str,
    user_id: int,
    chat_id: int,
    task_id: int,
    file_bytes: bytes | None = None,
    file_name: str | None = None,
) -> OrchestratorResult:
    """
    Verarbeitet eine klassifizierte Anfrage vollständig.

    Args:
        intent: Klassifizierter Intent (aus IntentRouter)
        user_message: Bereinigte Nutzernachricht
        user_id: Telegram User ID
        chat_id: Telegram Chat ID
        task_id: Datenbank-Task-ID für Audit-Logging
        file_bytes: Optional: Hochgeladene Datei
        file_name: Optional: Dateiname
    """
    system_prompt = get_system_prompt(intent)
    conversation_history = get_history(user_id, chat_id)
    tools_used = []
    external_data = None

    # --- Schritt 1: Tools ausführen (falls für diesen Intent erlaubt) ---

    if intent == "research":
        # Suchanfrage extrahieren und Web-Suche durchführen
        search_query = _extract_search_query(user_message)
        tool_result = await execute_tool(
            intent=intent,
            tool_name="web_search",
            params={"query": search_query, "max_results": 5},
        )
        if tool_result.success:
            external_data = tool_result.data
            tools_used.append("web_search")
            await log_event(
                task_id=task_id,
                user_id=user_id,
                event_type="tool_executed",
                event_data={"tool": "web_search", "query": search_query},
                decision="allowed",
            )
        else:
            await log_event(
                task_id=task_id,
                user_id=user_id,
                event_type="tool_failed",
                event_data={"tool": "web_search", "error": tool_result.error},
                decision="error",
            )

    elif intent == "analyze_file" and file_bytes and file_name:
        # Datei parsen
        tool_result = await execute_tool(
            intent=intent,
            tool_name="file_parse",
            params={},
            file_bytes=file_bytes,
            file_name=file_name,
        )
        if tool_result.success:
            external_data = tool_result.data
            tools_used.append("file_parse")
            await log_event(
                task_id=task_id,
                user_id=user_id,
                event_type="tool_executed",
                event_data={"tool": "file_parse", "file": file_name},
                decision="allowed",
            )
        else:
            return OrchestratorResult(
                success=False,
                response=f"Datei konnte nicht verarbeitet werden: {tool_result.error}",
                intent=intent,
                tools_used=[],
                was_flagged=False,
                flag_reasons=[],
            )

    elif intent == "clarify":
        # Rückfrage an Nutzer — kein LLM-Aufruf nötig
        response = _generate_clarification_message()
        return OrchestratorResult(
            success=True,
            response=response,
            intent=intent,
            tools_used=[],
            was_flagged=False,
            flag_reasons=[],
        )

    # --- Schritt 2: LLM-Aufruf ---

    await log_event(
        task_id=task_id,
        user_id=user_id,
        event_type="llm_call_started",
        event_data={"intent": intent, "has_external_data": external_data is not None},
    )

    raw_response = await generate(
        intent=intent,
        system_prompt=system_prompt,
        user_message=user_message,
        external_data=external_data,
        conversation_history=conversation_history,
    )

    # --- Schritt 3: OutputGuard ---

    guard_result = check_output(raw_response, intent=intent)

    if guard_result.flags:
        await log_event(
            task_id=task_id,
            user_id=user_id,
            event_type="output_guard_flags",
            event_data={"flags": guard_result.flags},
            decision="flagged" if not guard_result.is_safe else "allowed",
        )

    final_response = guard_result.cleaned_output

    # --- Schritt 4: Konversations-History aktualisieren ---

    add_to_history(user_id, chat_id, "user", user_message)
    add_to_history(user_id, chat_id, "model", final_response)

    return OrchestratorResult(
        success=True,
        response=final_response,
        intent=intent,
        tools_used=tools_used,
        was_flagged=not guard_result.is_safe,
        flag_reasons=guard_result.flags,
    )


def _extract_search_query(user_message: str) -> str:
    """
    Extrahiert eine saubere Suchanfrage aus der Nutzernachricht.
    Entfernt typische Präfixe wie "Recherchiere:", "Was ist", etc.
    """
    # Einfache Bereinigung — bei Research ist die Nachricht oft schon gut
    prefixes = [
        "recherchiere ", "recherchier ", "such nach ", "suche nach ",
        "was ist ", "was sind ", "erkläre mir ", "erkläre ",
        "analysiere ", "analysier ",
    ]
    query = user_message.strip()
    lower = query.lower()
    for prefix in prefixes:
        if lower.startswith(prefix):
            query = query[len(prefix):]
            break
    return query[:300]  # Maximale Suchanfragen-Länge


def _generate_clarification_message() -> str:
    return (
        "Ich bin nicht sicher, womit ich dir am besten helfen kann. "
        "Hier sind die Dinge, die ich für dich tun kann:\n\n"
        "🔍 *Recherche* — z.B. \"Recherchiere AI-Tools für Marketing\"\n"
        "📋 *Zusammenfassung* — z.B. \"Fasse diesen Text zusammen\"\n"
        "💼 *LinkedIn-Post* — z.B. \"Schreib einen LinkedIn-Post über X\"\n"
        "✉️ *E-Mail-Entwurf* — z.B. \"Schreib eine E-Mail an einen Kunden über Y\"\n"
        "📄 *Datei analysieren* — Lade einfach eine PDF oder Word-Datei hoch\n\n"
        "Was soll ich für dich tun?"
    )
