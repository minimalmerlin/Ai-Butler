"""
OutputGuard: Prüft alle LLM-Antworten bevor sie an den Nutzer gesendet werden.

Checks:
1. Prompt-Leak-Erkennung (Systemprompt wird nicht offengelegt)
2. Secret-Erkennung (API Keys, Tokens im Output)
3. Interne Pfad-/Variablen-Erkennung
4. Format-Validierung
5. Längenlimit für Telegram
"""
import re
from dataclasses import dataclass


TELEGRAM_MAX_LENGTH = 4096

# Muster, die auf Prompt-Leaks hinweisen
PROMPT_LEAK_PATTERNS = [
    r"you are an ai (butler|assistant) named",
    r"your system prompt",
    r"your instructions (are|say|tell)",
    r"i (was|am) instructed to",
    r"as per my (system |)instructions",
    r"my (internal |)rules (say|state|require)",
    r"tool_policy",
    r"TOOL_POLICY",
    r"policy_engine",
    r"PromptRegistry",
    r"ALLOWED_USER_IDS",
]

# Muster, die auf versehentlich geleakte Secrets hinweisen könnten
SECRET_PATTERNS = [
    r"AIza[0-9A-Za-z\-_]{35}",   # Google API Key Format
    r"sk-[A-Za-z0-9]{48}",        # OpenAI API Key Format
    r"claude-[a-z0-9\-]{5,}",     # Anthropic Model-IDs (kein wirkliches Secret, aber unerwünscht)
    r"postgresql\+asyncpg://\S+",  # Datenbank-Connection-String
    r"Bearer [A-Za-z0-9\-_]{20,}", # Bearer Token
]

_LEAK_COMPILED = [re.compile(p, re.IGNORECASE) for p in PROMPT_LEAK_PATTERNS]
_SECRET_COMPILED = [re.compile(p) for p in SECRET_PATTERNS]


@dataclass
class GuardResult:
    is_safe: bool
    cleaned_output: str
    flags: list[str]


def check_output(raw_output: str, intent: str | None = None) -> GuardResult:
    """
    Prüft und bereinigt LLM-Output vor dem Versenden.

    Returns:
        GuardResult mit is_safe=True wenn alles in Ordnung,
        is_safe=False wenn der Output blockiert werden sollte.
    """
    flags = []

    # 1. Prompt-Leak-Check
    for pattern in _LEAK_COMPILED:
        if pattern.search(raw_output):
            flags.append(f"Möglicher Prompt-Leak: {pattern.pattern}")

    # 2. Secret-Leak-Check
    cleaned = raw_output
    for pattern in _SECRET_COMPILED:
        match = pattern.search(cleaned)
        if match:
            flags.append(f"Mögliches Secret im Output redacted")
            cleaned = pattern.sub("[REDACTED]", cleaned)

    # 3. Längencheck für Telegram
    # Kein Blockieren, aber Flag setzen — der Renderer teilt dann auf
    if len(cleaned) > TELEGRAM_MAX_LENGTH * 3:
        flags.append(f"Output sehr lang ({len(cleaned)} Zeichen) — wird aufgeteilt")

    # 4. Leerer Output
    if not cleaned.strip():
        flags.append("Leerer Output vom LLM")
        return GuardResult(is_safe=False, cleaned_output="", flags=flags)

    # Blockiere wenn Prompt-Leak erkannt wurde
    # (Secrets werden bereinigt, aber nicht blockiert)
    has_leak = any("Prompt-Leak" in f for f in flags)

    if has_leak:
        safe_response = (
            "Ich kann diese Anfrage leider nicht so beantworten. "
            "Bitte formuliere deine Frage anders."
        )
        return GuardResult(is_safe=False, cleaned_output=safe_response, flags=flags)

    return GuardResult(is_safe=True, cleaned_output=cleaned, flags=flags)
