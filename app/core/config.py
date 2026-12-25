"""Application configuration via pydantic-settings."""

from functools import lru_cache
from pathlib import Path
from typing import Literal, Optional
import hashlib
import hmac
import os
from urllib.parse import urlsplit, urlunsplit

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


BUNDLED_MODEL = Path(__file__).resolve().parents[2] / "model"


def async_database_url(url: str) -> str:
    """'postgres://…?sslmode=require' as hosts hand it out -> what SQLAlchemy + asyncpg want."""

    parts = urlsplit(url)
    if parts.scheme in ("postgres", "postgresql"):
        return urlunsplit(("postgresql+asyncpg", parts.netloc, parts.path, "", ""))
    return url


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

    # The names Supabase's Vercel integration uses. They win over database_url and jwt_secret.
    postgres_url: Optional[str] = None
    supabase_jwt_secret: Optional[str] = None
    auto_create_schema: bool = Field(default=True, description="Create tables at startup.")
    feed_min_hours: float = Field(default=3, description="Least time between two job refreshes.")

    redis_url: str = Field(default="redis://localhost:6379/0", description="Empty turns caching off.")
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
    google_client_id: Optional[str] = Field(default=None, description="Turns on Sign in with Google. Not a secret.")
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
    def fit_the_host(self) -> "Settings":
        if os.getenv("VERCEL"):
            self.app_env = "production"
            self.auto_create_schema = False
            if "REDIS_URL" not in os.environ:
                self.redis_url = ""
        if self.postgres_url:
            self.database_url = self.postgres_url
            # A login key of our own, made from a secret the host already keeps for us.
            if self.jwt_secret.startswith("dev-only"):
                root = self.supabase_jwt_secret or self.postgres_url
                self.jwt_secret = hmac.new(root.encode(), b"intentmatch login tokens", hashlib.sha256).hexdigest()
        self.database_url = async_database_url(self.database_url)
        if not self.embedding_onnx_dir and (BUNDLED_MODEL / "model.onnx").exists():
            self.embedding_onnx_dir = str(BUNDLED_MODEL)
        return self

    @property
    def serverless(self) -> bool:
        return self.postgres_url is not None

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
