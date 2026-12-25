"""FastAPI application entrypoint."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncIterator

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from redis.asyncio import Redis
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.api.endpoints import health, matching, web
from app.core.config import get_settings
from app.core.limiter import limiter
from app.core.logging_config import configure_logging
from app.infrastructure.database import Base, create_engine, create_session_factory
from app.infrastructure.models import user as _user_models  # noqa: F401  (registers tables)
from app.services.cache_service import CacheService, NoCache
from app.services.embedding_service import EmbeddingService
from app.services.intent_extraction_service import IntentExtractionService
from app.services.matching_service import MatchingService
from app.services.resume_service import ResumeService
from app.services.search_service import SearchService
from app.services.writer_service import WriterService

logger = logging.getLogger(__name__)
FRONTEND = Path(__file__).resolve().parent.parent / "frontend"


async def _init_schema(engine: AsyncEngine, session_factory: async_sessionmaker[AsyncSession]) -> None:
    """Create pgvector extension, tables, and HNSW index."""

    async with engine.begin() as conn:
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        await conn.run_sync(Base.metadata.create_all)

    async with session_factory() as session:
        await session.execute(
            text(
                """
                CREATE INDEX IF NOT EXISTS ix_jobs_embedding_hnsw
                ON jobs USING hnsw (embedding vector_cosine_ops)
                WITH (m = 16, ef_construction = 64);
                """,
            ),
        )
        await session.commit()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    configure_logging()
    settings = get_settings()

    engine = create_engine(settings.database_url, pooled_by_host=settings.serverless)
    session_factory = create_session_factory(engine)

    redis_client = Redis.from_url(settings.redis_url, decode_responses=True) if settings.redis_url else NoCache()

    embedding_service = EmbeddingService(settings)
    cache_service = CacheService(settings, redis_client)
    intent_service = IntentExtractionService(embedding_service)
    matching_service = MatchingService(settings, embedding_service, cache_service)

    if settings.auto_create_schema:
        await _init_schema(engine, session_factory)

    app.state.engine = engine
    app.state.session_factory = session_factory
    app.state.redis = redis_client
    app.state.embedding_service = embedding_service
    app.state.cache_service = cache_service
    app.state.intent_service = intent_service
    app.state.matching_service = matching_service
    app.state.search_service = SearchService(embedding_service)
    app.state.resume_service = ResumeService(embedding_service)
    app.state.writer_service = WriterService(settings)

    logger.info("IntentMatch startup complete", extra={"env": settings.app_env})

    yield

    await redis_client.aclose()
    await engine.dispose()


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        lifespan=lifespan,
    )
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health.router)
    app.include_router(matching.router, prefix=settings.api_v1_prefix)
    app.include_router(web.router, prefix=settings.api_v1_prefix)

    @app.get("/service")
    async def service() -> dict[str, Any]:
        return {"service": settings.app_name, "docs": "/docs", "health": "/health"}

    if FRONTEND.is_dir():
        app.mount("/", StaticFiles(directory=FRONTEND, html=True), name="website")

    return app


app = create_app()
