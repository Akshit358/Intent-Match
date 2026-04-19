"""Application configuration via pydantic-settings."""

from functools import lru_cache
from typing import Literal, Optional

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed settings loaded from environment and optional `.env` file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = Field(default="IntentMatch", description="Service name for logs and docs.")
    app_env: Literal["local", "docker", "test", "production"] = "local"
    debug: bool = False
    log_level: str = "INFO"

    api_v1_prefix: str = "/api/v1"
    cors_origins: str = "http://localhost:3000"

    rate_limit_default: str = Field(default="60/minute", description="Default slowapi limit.")

    database_url: str = Field(
        default="postgresql+asyncpg://intentmatch:intentmatch@localhost:5432/intentmatch",
        description="Async SQLAlchemy database URL.",
    )

    redis_url: str = "redis://localhost:6379/0"
    redis_search_ttl_seconds: int = 300
    redis_embedding_ttl_seconds: int = 86_400

    embedding_model_name: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_device: Literal["cpu", "cuda"] = "cpu"
    embedding_cache_max_entries: int = 2048

    intent_tech_lexicon_path: Optional[str] = None
    intent_industry_lexicon_path: Optional[str] = None

    @field_validator("log_level")
    @classmethod
    def normalize_log_level(cls, v: str) -> str:
        return v.upper()

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Cached settings singleton for dependency injection."""

    return Settings()
