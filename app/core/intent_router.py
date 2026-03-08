"""
IntentRouter: Klassifiziert Nutzernachrichten in erlaubte Task-Typen.

Prinzip:
- Nur Whitelist-Intents werden verarbeitet
- Unbekannte oder unklare Anfragen → "clarify"
- Hat eine Datei → "analyze_file" als Standardvorschlag
- Nutzt Gemini für Klassifikation (schnell, günstig)
"""
from dataclasses import dataclass

from app.llm.llm_service import classify_intent

# Erlaubte Intent-Typen (Whitelist)
ALLOWED_INTENTS = {
    "research",
    "summarize",
    "draft_linkedin",
    "draft_email",
    "analyze_file",
    "clarify",
}

# Mindest-Konfidenz für automatische Intent-Auswahl
# Darunter → clarify
MIN_CONFIDENCE = 0.7


@dataclass
class RoutingResult:
    intent: str
    confidence: float
    reason: str
    needs_clarification: bool


async def route(user_message: str, has_file: bool = False) -> RoutingResult:
    """
    Klassifiziert eine Nutzernachricht und gibt den Intent zurück.

    Args:
        user_message: Bereinigte Nutzereingabe
        has_file: True wenn eine Datei mitgesendet wurde

    Returns:
        RoutingResult mit Intent und Konfidenz
    """
    # Wenn eine Datei da ist und keine klare andere Intention erkennbar ist
    # → Standardmäßig auf analyze_file leiten
    if has_file and len(user_message.strip()) < 20:
        return RoutingResult(
            intent="analyze_file",
            confidence=0.9,
            reason="Datei hochgeladen ohne spezifische Anfrage",
            needs_clarification=False,
        )

    # LLM-Klassifikation
    result = await classify_intent(user_message)

    intent = result.get("intent", "clarify")
    confidence = float(result.get("confidence", 0.5))
    reason = result.get("reason", "Keine Begründung")

    # Sicherheitsprüfung: Nur erlaubte Intents passieren
    if intent not in ALLOWED_INTENTS:
        intent = "clarify"
        confidence = 0.5
        reason = f"Unbekannter Intent '{intent}' — falle auf clarify zurück"

    # Dateibezogene Anfragen ohne Datei → clarify
    if intent == "analyze_file" and not has_file:
        intent = "clarify"
        confidence = 0.6
        reason = "Dateianalyse angefragt, aber keine Datei vorhanden"

    needs_clarification = confidence < MIN_CONFIDENCE or intent == "clarify"

    return RoutingResult(
        intent=intent,
        confidence=confidence,
        reason=reason,
        needs_clarification=needs_clarification,
    )
