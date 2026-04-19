"""Matching engine unit tests."""

from __future__ import annotations

import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.core.config import Settings
from app.repositories.job_repository import JobRepository
from app.schemas.intent import IntentExtracted
from app.services.cache_service import CacheService
from app.services.embedding_service import EmbeddingService
from app.services.matching_service import MatchingService


def _job(jid: uuid.UUID, title: str, tech: str, desc: str) -> SimpleNamespace:
    vec = [0.0] * EmbeddingService.EMBEDDING_DIM
    vec[0] = 1.0
    return SimpleNamespace(
        id=jid,
        title=title,
        company="Co",
        description=desc,
        location="Melbourne, VIC",
        experience_years_max=2,
        remote_policy="hybrid",
        industry="SaaS",
        tech_stack=tech,
        embedding=vec,
    )


@pytest.mark.asyncio
async def test_matching_returns_empty_when_no_jobs(mock_redis: MagicMock) -> None:
    settings = Settings(
        database_url="postgresql+asyncpg://x",
        redis_url="redis://localhost:6379/0",
    )
    emb = MagicMock(spec=EmbeddingService)
    emb.embed_text = AsyncMock(return_value=[0.0] * EmbeddingService.EMBEDDING_DIM)
    emb.EMBEDDING_DIM = EmbeddingService.EMBEDDING_DIM
    emb.cosine_similarity = EmbeddingService.cosine_similarity

    cache = CacheService(settings, mock_redis)
    svc = MatchingService(settings, emb, cache)

    repo = MagicMock(spec=JobRepository)
    repo.search_by_vector = AsyncMock(return_value=[])
    repo.search_keyword_fallback = AsyncMock(return_value=[])
    repo.get = AsyncMock(return_value=None)

    intent = IntentExtracted(
        summary="test",
        tech_stack=["Python"],
        location_preferences=["Melbourne"],
    )
    out = await svc.analyze(repo, "python engineer melbourne", intent, max_results=5)
    assert out.matches == []
    assert out.cache_hit is False


@pytest.mark.asyncio
async def test_matching_ranks_single_job(mock_redis: MagicMock) -> None:
    settings = Settings(
        database_url="postgresql+asyncpg://x",
        redis_url="redis://localhost:6379/0",
    )
    jid = uuid.uuid4()
    job = _job(jid, "Backend Engineer", "Python, FastAPI", "APIs in Python")

    emb = MagicMock(spec=EmbeddingService)
    emb.embed_text = AsyncMock(return_value=[0.0] * EmbeddingService.EMBEDDING_DIM)
    emb.EMBEDDING_DIM = EmbeddingService.EMBEDDING_DIM
    emb.cosine_similarity = MagicMock(return_value=0.95)

    cache = CacheService(settings, mock_redis)
    svc = MatchingService(settings, emb, cache)

    repo = MagicMock(spec=JobRepository)
    repo.search_by_vector = AsyncMock(return_value=[(job, 0.9)])
    repo.search_keyword_fallback = AsyncMock(return_value=[job])
    repo.get = AsyncMock(return_value=job)

    intent = IntentExtracted(
        summary="python",
        tech_stack=["Python"],
        location_preferences=["Melbourne"],
    )
    out = await svc.analyze(repo, "python engineer melbourne", intent, max_results=5)
    assert len(out.matches) >= 1
    assert out.matches[0].job_id == jid
    assert out.matches[0].rank == 1


def test_heap_prefers_higher_hybrid_score() -> None:
    import heapq

    scored = [(0.5, uuid.uuid4()), (0.9, uuid.uuid4()), (0.2, uuid.uuid4())]
    top = heapq.nlargest(2, scored, key=lambda t: t[0])
    assert top[0][0] >= top[1][0]
