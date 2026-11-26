"""Application configuration using Pydantic Settings."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Typed environment settings with local-first defaults and Docker overrides."""

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Uber Bengaluru — Real-Time Dispatch & Dynamic Pricing Engine"
    app_env: str = "development"
    secret_key: str = "uber-clone-bengaluru-dev-secret-change-in-prod"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 720

    database_url: str = f"sqlite:///{(PROJECT_ROOT / 'uber_clone_local.db').as_posix()}"

    kafka_bootstrap_servers: str = "localhost:9092"
    kafka_enabled: bool = True

    mlflow_tracking_uri: str = f"file:{(PROJECT_ROOT / 'mlruns').as_posix()}"

    llm_provider: str = "local"
    gemini_api_key: str = ""
    openai_api_key: str = ""
    anthropic_api_key: str = ""
    llm_model: str = ""

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000,http://localhost"

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
