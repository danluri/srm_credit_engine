"""Application settings loaded from environment variables.

Prefix ``SRM_`` avoids collisions in shared hosts. Secrets must be provided
via env; ``.env.example`` documents the contract.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="SRM_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    environment: Literal["development", "staging", "production", "test"] = "development"
    database_url: str = Field(
        default="postgresql+psycopg://srm:srm_dev_pwd@localhost:5432/srm_credit"
    )
    log_level: str = "INFO"
    api_key: str = Field(default="dev-local-key", min_length=8)
    ai_service_url: str = "http://localhost:5001"
    ai_mode: Literal["mock", "openai", "anthropic", "ollama"] = "mock"
    ai_model: str = "mistral"
    ollama_base_url: str = "http://localhost:11434"
    ollama_timeout_secs: float = 30.0
    cors_origins: str = "http://localhost:5173"
    exchange_rate_max_age_minutes: int = 60 * 24

    @field_validator("cors_origins")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
