"""FastAPI dependency providers."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings, get_settings
from app.repositories.job_repository import JobRepository
from app.services.cache_service import CacheService
from app.services.embedding_service import EmbeddingService
from app.services.intent_extraction_service import IntentExtractionService
from app.services.matching_service import MatchingService


def get_session_factory(request: Request) -> async_sessionmaker[AsyncSession]:
    return request.app.state.session_factory


async def get_db(
    session_factory: Annotated[
        async_sessionmaker[AsyncSession],
        Depends(get_session_factory),
    ],
) -> AsyncIterator[AsyncSession]:
    async with session_factory() as session:
        try:
            yield session
        finally:
            await session.close()


def get_redis(request: Request) -> Redis:
    return request.app.state.redis


def get_embedding_service(request: Request) -> EmbeddingService:
    return request.app.state.embedding_service


def get_cache_service(request: Request) -> CacheService:
    return request.app.state.cache_service


def get_intent_service(request: Request) -> IntentExtractionService:
    return request.app.state.intent_service


def get_matching_service(request: Request) -> MatchingService:
    return request.app.state.matching_service


def get_job_repository(
    session: Annotated[AsyncSession, Depends(get_db)],
) -> JobRepository:
    return JobRepository(session)


def get_app_settings() -> Settings:
    return get_settings()
