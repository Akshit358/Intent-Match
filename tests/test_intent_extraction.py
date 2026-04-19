"""Intent extraction behaviour (embedding model mocked)."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from app.services.embedding_service import EmbeddingService
from app.services.intent_extraction_service import IntentExtractionService


@pytest.fixture
def intent_service() -> IntentExtractionService:
    mock_emb = MagicMock(spec=EmbeddingService)
    mock_emb.embed_text = AsyncMock(return_value=[0.0] * EmbeddingService.EMBEDDING_DIM)
    mock_emb.embed_batch = AsyncMock(
        return_value=[[0.1] * EmbeddingService.EMBEDDING_DIM for _ in range(10)],
    )
    mock_emb.cosine_similarity = EmbeddingService.cosine_similarity
    return IntentExtractionService(mock_emb)


@pytest.mark.asyncio
async def test_extracts_melbourne_and_python(intent_service: IntentExtractionService) -> None:
    text = "Graduate engineer in Melbourne using Python and TypeScript, hybrid remote."
    out = await intent_service.extract(text)
    assert "Melbourne" in out.location_preferences
    assert any(x.lower().startswith("python") for x in out.tech_stack)
    assert any(x.lower().startswith("typescript") for x in out.tech_stack)


@pytest.mark.asyncio
async def test_detects_avoid_finance(intent_service: IntentExtractionService) -> None:
    out = await intent_service.extract("Looking for SaaS roles in Sydney, avoid finance please.")
    assert "finance" in [d.lower() for d in out.deal_breakers]


@pytest.mark.asyncio
async def test_remote_days_range(intent_service: IntentExtractionService) -> None:
    out = await intent_service.extract("Need 2-3 days remote in Melbourne for a junior role.")
    assert out.remote_days_per_week is not None
    assert 2.0 <= out.remote_days_per_week <= 3.0


@pytest.mark.asyncio
async def test_summary_non_empty(intent_service: IntentExtractionService) -> None:
    out = await intent_service.extract("Software engineer Melbourne Python")
    assert len(out.summary) > 0
