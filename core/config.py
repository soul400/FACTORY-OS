"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    app_name: str = "FACTORY OS"
    log_level: str = "INFO"

    database_url: str = (
        "postgresql+psycopg://postgres:postgres@localhost:5432/factory_os"
    )

    ollama_base_url: str = "http://localhost:11434"
    openai_compat_enabled: bool = False
    openai_compat_base_url: str = ""
    openai_compat_api_key: str = ""

    worker_poll_interval_seconds: float = 1.0
    default_task_timeout_seconds: int = 120
    workspace_root: Path = Path("./workspaces")

    bootstrap_secret: str = ""
    session_cookie_secure: bool = False

    api_host: str = "127.0.0.1"
    api_port: int = 8010
    trusted_web_origins: list[str] = ["http://127.0.0.1:3000", "http://localhost:3000"]

    @field_validator("trusted_web_origins")
    @classmethod
    def local_web_origins(cls, values):
        if not values:
            raise ValueError("An explicit local web origin is required")
        for value in values:
            parsed = urlsplit(value)
            if (
                parsed.scheme not in {"http", "https"}
                or parsed.hostname not in {"127.0.0.1", "localhost", "::1"}
                or parsed.username
                or parsed.password
                or parsed.path
                or parsed.query
                or parsed.fragment
            ):
                raise ValueError("Only explicit loopback web origins are supported")
            _ = parsed.port  # Reject malformed ports at configuration time.
        return values


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
