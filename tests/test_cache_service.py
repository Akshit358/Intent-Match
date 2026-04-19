"""Redis cache service."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from app.core.config import Settings
from app.services.cache_service import CacheService


@pytest.mark.asyncio
async def test_cache_set_get_roundtrip(mock_redis: MagicMock) -> None:
    stored: dict[str, str] = {}

    async def fake_get(key: str):
        return stored.get(key)

    async def fake_set(key: str, value: str, ex=None):
        stored[key] = value

    mock_redis.get = AsyncMock(side_effect=fake_get)
    mock_redis.set = AsyncMock(side_effect=fake_set)

    settings = Settings(redis_url="redis://localhost:6379/0")
    cache = CacheService(settings, mock_redis)
    await cache.set_json("k", {"a": 1}, ttl_seconds=10)
    out = await cache.get_json("k")
    assert out == {"a": 1}
