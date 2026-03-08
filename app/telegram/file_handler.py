"""
FileHandler: Lädt Dateien von Telegram herunter.

SICHERHEIT:
- Metadaten werden zuerst geprüft (Größe, Typ) BEVOR die Datei geladen wird
- Dateien werden nur In-Memory gehalten (kein persistentes Speichern)
- Maximale Dateigröße wird enforced
"""
import httpx

from app.config import get_settings
from app.security.input_sanitizer import validate_file, FileValidation


async def download_file(
    file_id: str,
    file_name: str,
    file_size: int,
    mime_type: str | None = None,
) -> tuple[bytes | None, FileValidation]:
    """
    Prüft und lädt eine Telegram-Datei herunter.

    Returns:
        (file_bytes, validation) — file_bytes ist None wenn Validierung fehlschlug
    """
    settings = get_settings()

    # 1. Metadaten validieren BEVOR Download startet
    validation = validate_file(file_name, file_size, mime_type)
    if not validation.is_valid:
        return None, validation

    # 2. Telegram File Path holen
    async with httpx.AsyncClient() as client:
        path_response = await client.get(
            f"https://api.telegram.org/bot{settings.telegram_bot_token}/getFile",
            params={"file_id": file_id},
            timeout=10.0,
        )
        path_response.raise_for_status()
        file_path = path_response.json()["result"]["file_path"]

        # 3. Datei herunterladen
        download_url = (
            f"https://api.telegram.org/file/bot"
            f"{settings.telegram_bot_token}/{file_path}"
        )

        file_response = await client.get(
            download_url,
            timeout=30.0,
            follow_redirects=True,
        )
        file_response.raise_for_status()

        return file_response.content, validation
