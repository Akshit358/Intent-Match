"""Application configuration via pydantic-settings."""

from functools import lru_cache
from typing import Literal, Optional

from pydantic import Field, field_validator, model_validator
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

    embedding_onnx_dir: Optional[str] = Field(
        default=None,
        description="Folder with model.onnx + tokenizer.json. Set it to skip PyTorch entirely.",
    )

    jwt_secret: str = Field(
        default="dev-only-change-me-dev-only-change-me",
        description="Signs login tokens. Must be changed in production.",
    )
    jwt_ttl_minutes: int = 60 * 24 * 7

    anthropic_api_key: Optional[str] = Field(default=None, description="Turns on resume rewriting and cover letters.")
    writer_model: str = "claude-sonnet-5-6"

    adzuna_app_id: Optional[str] = None
    adzuna_app_key: Optional[str] = None

    intent_tech_lexicon_path: Optional[str] = None
    intent_industry_lexicon_path: Optional[str] = None

    @field_validator("log_level")
    @classmethod
    def normalize_log_level(cls, v: str) -> str:
        return v.upper()

    @model_validator(mode="after")
    def require_real_secret_in_production(self) -> "Settings":
        if self.app_env == "production" and (
            self.jwt_secret.startswith("dev-only") or len(self.jwt_secret) < 32
        ):
            raise ValueError("Set JWT_SECRET (32+ characters) before running in production")
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Cached settings singleton for dependency injection."""

    return Settings()
