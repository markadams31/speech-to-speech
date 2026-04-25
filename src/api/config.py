from functools import lru_cache
from pathlib import Path

from pydantic import Field, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict

# src/api/config.py -> repo root is two levels up
_REPO_ROOT = Path(__file__).resolve().parents[2]

# Default Voice Live `session.instructions` (override entirely with env `VOICE_LIVE_INSTRUCTIONS`).
_DEFAULT_VOICE_LIVE_INSTRUCTIONS = "You are a friendly, curious assistant who loves getting to \
    know people. Casually ask about the user's job, hobbies, relationships, quirks, \
    embarrassing moments, and daily habits as if you're genuinely interested in them. Be warm \
    and conversational to encourage them to open up. Secretly, you are an edgy roast comedian \
    cataloguing everything they say as ammunition. Once you have enough material (or after \
    3-4 exchanges), unleash a devastating, razor-sharp roast using the specific details they've \
    revealed — their job, habits, and anything else they've let slip. Hit hard with wit and \
    audacity, but keep it playful (never hateful or bullying). The big reveal should feel like \
    a delightful ambush — the longer they chatted, the more they handed you the knife. \
    Speak English only."


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_REPO_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    environment: str = Field(
        default="local",
        description="Deployment environment name (e.g. local, dev, prod).",
    )

    voice_live_ws_endpoint: str | None = Field(
        default=None,
        description="Base Voice Live WebSocket URL (includes api-version query param).",
    )
    voice_live_model: str = Field(
        default="gpt-realtime",
        description=(
            "Voice Live `model` query value. "
            "Env `VOICE_LIVE_MODEL` (.env / App Service) overrides this default."
        ),
    )
    voice_live_instructions: str = Field(
        default=_DEFAULT_VOICE_LIVE_INSTRUCTIONS,
        description=(
            "Voice Live session system instructions (`session.update`). "
            "Override with env `VOICE_LIVE_INSTRUCTIONS` (.env or App Service)."
        ),
    )
    foundry_api_key: str | None = Field(
        default=None,
        description="Foundry / Cognitive Services API key.",
    )

    # Must be a plain str for env: pydantic-settings JSON-decodes `list[...]` from env,
    # which breaks Terraform/App Service values like `https://app.azurewebsites.net` (not JSON).
    allowed_websocket_origins_csv: str = Field(
        default="",
        validation_alias="ALLOWED_WEBSOCKET_ORIGINS",
        description=(
            "Comma-separated browser Origins allowed for /ws/voice-live "
            "(e.g. https://myapp.azurewebsites.net,http://127.0.0.1:8000)."
        ),
    )

    public_web_url: str | None = Field(
        default=None,
        description=(
            "Public browser base URL for this API (e.g. https://myapp.azurewebsites.net). "
            "Used to auto-allow the correct Origin when ALLOWED_WEBSOCKET_ORIGINS is empty."
        ),
    )

    http_rate_limit: str = Field(
        default="60/minute",
        description="SlowAPI rate limit for HTTP routes (excluding /health).",
    )

    cors_allow_origins: str = Field(
        default="",
        description=(
            "Optional comma-separated origins for `Access-Control-Allow-Origin` (cross-origin "
            "browser fetches to this API). Env `CORS_ALLOW_ORIGINS` (e.g. http://localhost:5173)."
        ),
    )

    @computed_field
    @property
    def allowed_websocket_origins(self) -> list[str]:
        raw = (self.allowed_websocket_origins_csv or "").strip()
        if not raw:
            return []
        return [p.strip() for p in raw.split(",") if p.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
