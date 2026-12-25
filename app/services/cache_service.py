"""Redis cache for search payloads and optional embedding fingerprints."""

from __future__ import annotations

import json
from typing import Any, Optional

import redis.asyncio as redis

from app.core.config import Settings


class CacheService:
    """Async Redis JSON helpers with TTL."""

    def __init__(self, settings: Settings, client: redis.Redis) -> None:
        self._settings = settings
        self._client = client

    @property
    def client(self) -> redis.Redis:
        return self._client

    async def get_json(self, key: str) -> Optional[Any]:
        raw = await self._client.get(key)
        if raw is None:
            return None
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8")
        return json.loads(raw)

    async def set_json(self, key: str, value: Any, ttl_seconds: Optional[int] = None) -> None:
        ttl = ttl_seconds if ttl_seconds is not None else self._settings.redis_search_ttl_seconds
        payload = json.dumps(value, default=str)
        await self._client.set(key, payload, ex=ttl)

    async def delete(self, key: str) -> None:
        await self._client.delete(key)


class NoCache:
    """Stands in for Redis when none is set up: nothing is remembered."""

    async def get(self, key: str) -> None:
        return None

    async def set(self, key: str, value: str, ex: Optional[int] = None) -> None:
        return None

    async def delete(self, key: str) -> None:
        return None

    async def aclose(self) -> None:
        return None
