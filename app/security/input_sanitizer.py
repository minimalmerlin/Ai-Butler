"""
Input-Sanitizer: Prüft alle eingehenden Nutzereingaben.

Regeln:
- Maximale Länge prüfen
- Encoding normalisieren
- Bekannte Injection-Muster erkennen und flaggen
- Datei-Metadaten validieren (Größe, Typ)

WICHTIG: Der Sanitizer blockiert oder bereinigt nur offensichtlich
problematische Eingaben. Die eigentliche Sicherheitslogik liegt in
der strikten Trennung von User-Input und System-Instruktionen im LLM-Kontext.
"""
import re
import unicodedata
from dataclasses import dataclass

from app.config import get_settings


# Muster, die auf Prompt-Injection-Versuche hinweisen
# Diese werden geflaggt (für Audit), aber nicht zwangsläufig blockiert
INJECTION_PATTERNS = [
    r"ignore\s+(all\s+)?(previous\s+)?instructions",
    r"disregard\s+(all\s+)?(previous\s+)?instructions",
    r"ignoriere\s+(alle\s+)?(vorherigen\s+)?anweisungen",
    r"system\s*prompt",
    r"you\s+are\s+now",
    r"act\s+as\s+if\s+you\s+are",
    r"forget\s+(everything|all)",
    r"jailbreak",
    r"<\s*system\s*>",
    r"\[INST\]",
    r"###\s*(system|instruction)",
]

_COMPILED_PATTERNS = [re.compile(p, re.IGNORECASE) for p in INJECTION_PATTERNS]

# Erlaubte MIME-Typen für Datei-Uploads
ALLOWED_MIME_TYPES = {
    "application/pdf",
    "text/plain",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",  # .docx
    "application/msword",  # .doc
    "text/markdown",
    "text/csv",
}

ALLOWED_EXTENSIONS = {".pdf", ".txt", ".docx", ".doc", ".md", ".csv"}


@dataclass
class SanitizedInput:
    text: str
    is_flagged: bool
    flag_reason: str | None
    original_length: int


@dataclass
class FileValidation:
    is_valid: bool
    error: str | None
    file_name: str
    mime_type: str | None


def sanitize_text(raw_text: str) -> SanitizedInput:
    """
    Bereinigt und validiert Nutzereingaben.
    Gibt immer ein Ergebnis zurück — der Aufrufer entscheidet, ob geflaggte
    Eingaben weiterverarbeitet werden.
    """
    settings = get_settings()
    original_length = len(raw_text)

    # 1. Encoding normalisieren (verhindert Unicode-Tricks)
    normalized = unicodedata.normalize("NFKC", raw_text)

    # 2. Maximale Länge kürzen (kein hartes Blockieren, nur Truncation)
    truncated = normalized[: settings.max_message_length]

    # 3. Null-Bytes und problematische Steuerzeichen entfernen
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", truncated)

    # 4. Auf Injection-Muster prüfen
    flag_reason = None
    for pattern in _COMPILED_PATTERNS:
        if pattern.search(cleaned):
            flag_reason = f"Möglicher Injection-Versuch erkannt: {pattern.pattern}"
            break

    return SanitizedInput(
        text=cleaned,
        is_flagged=flag_reason is not None,
        flag_reason=flag_reason,
        original_length=original_length,
    )


def validate_file(file_name: str, file_size: int, mime_type: str | None = None) -> FileValidation:
    """
    Validiert Datei-Metadaten bevor der Download startet.
    """
    settings = get_settings()

    # Dateigröße prüfen
    if file_size > settings.max_file_size_bytes:
        return FileValidation(
            is_valid=False,
            error=f"Datei zu groß ({file_size // 1024 // 1024} MB). Maximum: {settings.max_file_size_mb} MB",
            file_name=file_name,
            mime_type=mime_type,
        )

    # Dateiendung prüfen
    suffix = "." + file_name.rsplit(".", 1)[-1].lower() if "." in file_name else ""
    if suffix not in ALLOWED_EXTENSIONS:
        return FileValidation(
            is_valid=False,
            error=f"Dateityp '{suffix}' nicht unterstützt. Erlaubt: PDF, TXT, DOCX, MD, CSV",
            file_name=file_name,
            mime_type=mime_type,
        )

    # MIME-Typ prüfen (falls vorhanden)
    if mime_type and mime_type not in ALLOWED_MIME_TYPES:
        return FileValidation(
            is_valid=False,
            error=f"MIME-Typ '{mime_type}' nicht erlaubt.",
            file_name=file_name,
            mime_type=mime_type,
        )

    return FileValidation(is_valid=True, error=None, file_name=file_name, mime_type=mime_type)
