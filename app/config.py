"""
Zentrale Konfiguration — alle Settings kommen aus Umgebungsvariablen.
Niemals Secrets direkt in den Code schreiben.
"""
from pydantic_settings import BaseSettings
from pydantic import Field


class Settings(BaseSettings):
    # --- Telegram ---
    telegram_bot_token: str = Field(..., description="Telegram Bot Token von @BotFather")
    telegram_webhook_secret: str = Field(..., description="Zufälliger String zur Webhook-Absicherung")
    allowed_user_ids: list[int] = Field(
        default=[],
        description="Whitelist erlaubter Telegram-User-IDs (leer = alle abgelehnt)",
    )

    # --- LLM Provider ---
    gemini_api_key: str = Field(..., description="Google AI Studio API Key")
    anthropic_api_key: str = Field(
        default="",
        description="Optional: Anthropic API Key für Claude Sonnet (LinkedIn-Posts)",
    )

    # Welches Modell wird für welchen Task genutzt?
    # Wenn anthropic_api_key leer, fällt alles auf Gemini zurück.
    llm_task_mapping: dict[str, str] = Field(
        default={
            "research": "gemini",
            "summarize": "gemini",
            "draft_linkedin": "claude",   # Fällt auf Gemini zurück wenn kein Anthropic Key
            "draft_email": "gemini",
            "analyze_file": "gemini",
            "intent_detection": "gemini",
        }
    )

    # --- Datenbank ---
    database_url: str = Field(..., description="Neon.tech PostgreSQL Connection String")

    # --- Limits ---
    max_message_length: int = Field(default=4000)
    max_file_size_mb: int = Field(default=10)
    rate_limit_per_minute: int = Field(default=10)

    # --- Modelle ---
    gemini_model: str = Field(default="gemini-2.0-flash-exp")
    claude_model: str = Field(default="claude-sonnet-4-6")

    # --- Deployment ---
    vercel_url: str = Field(default="", description="Automatisch gesetzt von Vercel")
    debug: bool = Field(default=False)

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8", "case_sensitive": False}

    @property
    def webhook_url(self) -> str:
        base = self.vercel_url or "http://localhost:8000"
        if not base.startswith("http"):
            base = f"https://{base}"
        return f"{base}/webhook/telegram"

    @property
    def max_file_size_bytes(self) -> int:
        return self.max_file_size_mb * 1024 * 1024


_settings: Settings | None = None


def get_settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings
