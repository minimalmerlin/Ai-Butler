"""
File Parser: Extrahiert Text aus PDFs, Word-Dokumenten und Textdateien.

Verwendet PyMuPDF (fitz) für PDFs — 30-45x schneller als PyPDF2 und
deutlich bessere Textextraktion bei komplexen Layouts.

SICHERHEIT:
- Nur Lese-Zugriff auf temporäre In-Memory-Daten
- Keine Daten werden persistent gespeichert
- Extrahierter Text wird immer als EXTERNAL_DATA behandelt
- Maximale Textgröße begrenzt (Schutz vor Speicher-Überlauf)
"""
import io
from dataclasses import dataclass

import fitz  # PyMuPDF
import docx


MAX_TEXT_LENGTH = 50_000  # ~50KB Text — ausreichend für Zusammenfassungen


@dataclass
class ParsedFile:
    text: str
    page_count: int | None
    file_type: str
    was_truncated: bool


def parse_file(file_bytes: bytes, file_name: str) -> ParsedFile:
    """
    Extrahiert Text aus einer Datei.

    Args:
        file_bytes: Rohe Datei-Bytes (In-Memory)
        file_name: Dateiname für Typ-Erkennung

    Returns:
        ParsedFile mit extrahiertem Text
    """
    extension = file_name.rsplit(".", 1)[-1].lower() if "." in file_name else ""

    if extension == "pdf":
        return _parse_pdf(file_bytes)
    elif extension in ("docx",):
        return _parse_docx(file_bytes)
    elif extension in ("txt", "md", "csv"):
        return _parse_text(file_bytes, extension)
    else:
        raise ValueError(f"Nicht unterstützter Dateityp: .{extension}")


def _parse_pdf(file_bytes: bytes) -> ParsedFile:
    """Extrahiert Text aus PDF mit PyMuPDF."""
    text_parts = []
    page_count = 0

    with fitz.open(stream=file_bytes, filetype="pdf") as doc:
        page_count = len(doc)
        for page in doc:
            text_parts.append(page.get_text())

    full_text = "\n\n".join(text_parts)
    was_truncated = len(full_text) > MAX_TEXT_LENGTH

    return ParsedFile(
        text=full_text[:MAX_TEXT_LENGTH],
        page_count=page_count,
        file_type="pdf",
        was_truncated=was_truncated,
    )


def _parse_docx(file_bytes: bytes) -> ParsedFile:
    """Extrahiert Text aus Word-Dokument."""
    doc = docx.Document(io.BytesIO(file_bytes))
    paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
    full_text = "\n\n".join(paragraphs)
    was_truncated = len(full_text) > MAX_TEXT_LENGTH

    return ParsedFile(
        text=full_text[:MAX_TEXT_LENGTH],
        page_count=None,
        file_type="docx",
        was_truncated=was_truncated,
    )


def _parse_text(file_bytes: bytes, extension: str) -> ParsedFile:
    """Liest reine Textdateien."""
    try:
        text = file_bytes.decode("utf-8")
    except UnicodeDecodeError:
        text = file_bytes.decode("latin-1", errors="replace")

    was_truncated = len(text) > MAX_TEXT_LENGTH

    return ParsedFile(
        text=text[:MAX_TEXT_LENGTH],
        page_count=None,
        file_type=extension,
        was_truncated=was_truncated,
    )
