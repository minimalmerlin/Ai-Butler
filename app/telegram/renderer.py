"""
Renderer: Bereitet Antworten für Telegram auf.

Telegram hat besondere Anforderungen:
- Maximal 4096 Zeichen pro Nachricht
- Markdown-Formatierung (MarkdownV2 oder HTML)
- Lange Antworten müssen aufgeteilt werden
"""
import re

TELEGRAM_MAX_LENGTH = 4096
SPLIT_OVERLAP = 100  # Zeichen Überlappung bei gesplitteten Nachrichten


def split_message(text: str) -> list[str]:
    """
    Teilt lange Texte in Telegram-konforme Chunks auf.
    Versucht an Zeilenumbrüchen oder Sätzen zu trennen.
    """
    if len(text) <= TELEGRAM_MAX_LENGTH:
        return [text]

    chunks = []
    remaining = text

    while len(remaining) > TELEGRAM_MAX_LENGTH:
        # Versuche an doppeltem Zeilenumbruch zu trennen (Absatz)
        split_pos = remaining.rfind("\n\n", 0, TELEGRAM_MAX_LENGTH)

        if split_pos == -1:
            # Versuche an einzelnem Zeilenumbruch zu trennen
            split_pos = remaining.rfind("\n", 0, TELEGRAM_MAX_LENGTH)

        if split_pos == -1:
            # Notfall: Harter Cut an Wortgrenze
            split_pos = remaining.rfind(" ", 0, TELEGRAM_MAX_LENGTH)

        if split_pos == -1:
            # Absoluter Notfall: Harter Cut
            split_pos = TELEGRAM_MAX_LENGTH

        chunks.append(remaining[:split_pos].strip())
        remaining = remaining[split_pos:].strip()

    if remaining:
        chunks.append(remaining)

    return chunks


def escape_markdown(text: str) -> str:
    """
    Escaped Sonderzeichen für Telegram MarkdownV2.
    Wird für Texte genutzt, die direkt als MarkdownV2 gesendet werden.
    """
    # Sonderzeichen die in MarkdownV2 escaped werden müssen
    special_chars = r"\_*[]()~`>#+-=|{}.!"
    for char in special_chars:
        text = text.replace(char, f"\\{char}")
    return text


def format_processing_message(intent: str) -> str:
    """Gibt eine passende 'Ich verarbeite das...' Nachricht aus."""
    messages = {
        "research": "🔍 Recherchiere... das kann einen Moment dauern.",
        "summarize": "📋 Fasse zusammen...",
        "draft_linkedin": "✍️ Erstelle deinen LinkedIn-Post...",
        "draft_email": "✉️ Schreibe den E-Mail-Entwurf...",
        "analyze_file": "📄 Analysiere die Datei...",
        "clarify": "",
    }
    return messages.get(intent, "⏳ Verarbeite deine Anfrage...")


def format_error_message(error_type: str) -> str:
    """Nutzfreundliche Fehlermeldungen."""
    messages = {
        "not_authorized": (
            "🔒 Du bist nicht für diesen Bot autorisiert.\n"
            "Bitte wende dich an den Administrator."
        ),
        "rate_limit": (
            "⏱️ Du sendest zu viele Anfragen. "
            "Bitte warte kurz und versuche es dann erneut."
        ),
        "file_too_large": (
            "📁 Die Datei ist zu groß. "
            "Bitte sende eine Datei unter 10 MB."
        ),
        "file_type_not_supported": (
            "📁 Dieser Dateityp wird nicht unterstützt. "
            "Erlaubt sind: PDF, TXT, DOCX, MD"
        ),
        "processing_error": (
            "⚠️ Bei der Verarbeitung ist ein Fehler aufgetreten. "
            "Bitte versuche es erneut."
        ),
        "blocked_by_guard": (
            "⚠️ Ich kann auf diese Anfrage leider nicht antworten. "
            "Bitte formuliere sie anders."
        ),
    }
    return messages.get(error_type, "⚠️ Ein unerwarteter Fehler ist aufgetreten.")
