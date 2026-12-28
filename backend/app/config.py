"""Application settings, loaded from environment / .env (never exposed to the frontend)."""
from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_NEBIUS_MODEL = "nvidia/Llama-3_1-Nemotron-Ultra-253B-v1"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"), env_file_encoding="utf-8", extra="ignore"
    )

    NEBIUS_API_KEY: str = ""
    NEBIUS_BASE_URL: str = "https://api.tokenfactory.nebius.com/v1"
    NEBIUS_MODEL: str = DEFAULT_NEBIUS_MODEL

    TAVILY_API_KEY: str = ""
    TAVILY_BASE_URL: str = "https://api.tavily.com"

    COMPOSIO_API_KEY: str = ""
    COMPOSIO_BASE_URL: str = "https://backend.composio.dev"
    COMPOSIO_ENTITY_ID: str = "default"
    COMPOSIO_CONNECTED_ACCOUNT_ID: str = ""

    GITHUB_TOKEN: str = ""
    GITHUB_API_URL: str = "https://api.github.com"

    MAX_CONCURRENT_SCANS: int = Field(default=2, ge=1, le=16)
    SCAN_TIMEOUT_SEC: int = Field(default=240, ge=10, le=3600)
    ALLOWED_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8080"
    ALLOW_LOCAL_TARGETS: bool = False
    DB_PATH: str = "phantomqa.db"

    @property
    def origins(self) -> list[str]:
        return [o.strip() for o in self.ALLOWED_ORIGINS.split(",") if o.strip()]

    @property
    def has_nebius(self) -> bool:
        return bool(self.NEBIUS_API_KEY.strip())

    @property
    def has_tavily(self) -> bool:
        return bool(self.TAVILY_API_KEY.strip())

    @property
    def has_composio(self) -> bool:
        return bool(self.COMPOSIO_API_KEY.strip())

    @property
    def has_github(self) -> bool:
        return bool(self.GITHUB_TOKEN.strip())

    @property
    def live_ready(self) -> bool:
        """Live (non-demo) scans need both Nebius and Tavily."""
        return self.has_nebius and self.has_tavily

    def secrets(self) -> list[str]:
        return [
            s.strip()
            for s in (
                self.NEBIUS_API_KEY,
                self.TAVILY_API_KEY,
                self.COMPOSIO_API_KEY,
                self.GITHUB_TOKEN,
            )
            if s and len(s.strip()) >= 6
        ]


@lru_cache
def get_settings() -> Settings:
    return Settings()


def redact(text: str, settings: Settings | None = None) -> str:
    """Remove any configured secret from a string before it is logged or returned."""
    s = settings or get_settings()
    for secret in s.secrets():
        text = text.replace(secret, "***")
    return text
