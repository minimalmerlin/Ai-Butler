"""
PolicyEngine: Zentrale Sicherheitsinstanz.

Das Modell darf Tools nur VORSCHLAGEN, nie direkt ausführen.
Jeder Tool-Aufruf wird hier geprüft bevor er zum ToolBroker gelangt.

Prinzip: Whitelist, nicht Blacklist. Was nicht explizit erlaubt ist, ist verboten.
"""
from dataclasses import dataclass


# Welche Tools sind für welchen Intent erlaubt?
# Alles, was hier nicht steht, ist automatisch blockiert.
TOOL_POLICY: dict[str, list[str]] = {
    "research": ["web_search"],
    "analyze_file": ["file_parse"],
    "summarize": [],
    "draft_linkedin": [],
    "draft_email": [],
    "clarify": [],
}

# Erlaubte Parameter-Schemas pro Tool
# Stellt sicher, dass das Modell keine unerwarteten Parameter übergeben kann
TOOL_PARAM_SCHEMA: dict[str, set[str]] = {
    "web_search": {"query", "max_results"},
    "file_parse": {"content_type"},  # Datei-Inhalt kommt aus sicherer Quelle, nicht vom Modell
}

# Maximale Anzahl Tool-Aufrufe pro Task (verhindert unkontrollierte Loops)
MAX_TOOL_CALLS_PER_TASK = 3


@dataclass
class PolicyDecision:
    allowed: bool
    reason: str
    tool_name: str
    intent: str


def check_tool_call(intent: str, tool_name: str, params: dict) -> PolicyDecision:
    """
    Prüft ob ein Tool-Aufruf für den aktuellen Intent erlaubt ist.

    Wird aufgerufen BEVOR der ToolBroker das Tool ausführt.
    """
    # 1. Intent muss bekannt sein
    if intent not in TOOL_POLICY:
        return PolicyDecision(
            allowed=False,
            reason=f"Unbekannter Intent '{intent}' — kein Tool-Zugriff erlaubt",
            tool_name=tool_name,
            intent=intent,
        )

    # 2. Tool muss in der Whitelist für diesen Intent stehen
    allowed_tools = TOOL_POLICY[intent]
    if tool_name not in allowed_tools:
        return PolicyDecision(
            allowed=False,
            reason=f"Tool '{tool_name}' ist für Intent '{intent}' nicht erlaubt. "
                   f"Erlaubt: {allowed_tools or 'keine'}",
            tool_name=tool_name,
            intent=intent,
        )

    # 3. Parameter-Validierung: Nur bekannte Parameter erlauben
    allowed_params = TOOL_PARAM_SCHEMA.get(tool_name, set())
    unknown_params = set(params.keys()) - allowed_params
    if unknown_params:
        return PolicyDecision(
            allowed=False,
            reason=f"Unbekannte Parameter für Tool '{tool_name}': {unknown_params}",
            tool_name=tool_name,
            intent=intent,
        )

    return PolicyDecision(
        allowed=True,
        reason="Tool-Aufruf genehmigt",
        tool_name=tool_name,
        intent=intent,
    )


def check_tool_call_count(call_count: int) -> PolicyDecision:
    """Verhindert unkontrollierte Tool-Call-Loops."""
    if call_count >= MAX_TOOL_CALLS_PER_TASK:
        return PolicyDecision(
            allowed=False,
            reason=f"Maximale Tool-Aufrufe ({MAX_TOOL_CALLS_PER_TASK}) erreicht",
            tool_name="*",
            intent="*",
        )
    return PolicyDecision(allowed=True, reason="Innerhalb des Limits", tool_name="*", intent="*")


def is_user_allowed(user_id: int) -> bool:
    """
    Prüft ob der Nutzer in der Whitelist ist.
    Wird als allererste Prüfung ausgeführt — vor jeder weiteren Verarbeitung.
    """
    from app.config import get_settings
    settings = get_settings()

    if not settings.allowed_user_ids:
        # Wenn keine IDs konfiguriert, alle ablehnen (sicherer Default)
        return False

    return user_id in settings.allowed_user_ids
