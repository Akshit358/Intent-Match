"""Sentence-transformer embeddings with CPU inference and LRU caching."""

from __future__ import annotations

import asyncio
from collections import OrderedDict
from typing import Final, Optional

import numpy as np
from sentence_transformers import SentenceTransformer

from app.core.config import Settings


def _cosine_similarity_numpy(a: np.ndarray, b: np.ndarray) -> float:
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    if denom == 0.0:
        return 0.0
    return float(np.dot(a, b) / denom)


class EmbeddingService:
    """Loads `all-MiniLM-L6-v2` (384-d) once and caches frequent texts."""

    EMBEDDING_DIM: Final[int] = 384

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._model: Optional[SentenceTransformer] = None
        self._load_lock = asyncio.Lock()
        self._lru: OrderedDict[str, np.ndarray] = OrderedDict()
        self._max_cache = settings.embedding_cache_max_entries

    async def _get_model(self) -> SentenceTransformer:
        if self._model is not None:
            return self._model
        async with self._load_lock:
            if self._model is None:
                self._model = await asyncio.to_thread(
                    SentenceTransformer,
                    self._settings.embedding_model_name,
                    device=self._settings.embedding_device,
                )
        return self._model

    def _cache_put(self, key: str, vec: np.ndarray) -> None:
        self._lru.pop(key, None)
        self._lru[key] = vec
        while len(self._lru) > self._max_cache:
            self._lru.popitem(last=False)

    async def embed_text(self, text: str) -> list[float]:
        """Return a single L2-normalized embedding as plain floats."""

        normalized = " ".join(text.lower().split())
        if normalized in self._lru:
            self._lru.move_to_end(normalized)
            return self._lru[normalized].tolist()

        model = await self._get_model()
        vec = await asyncio.to_thread(
            model.encode,
            [normalized],
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        arr = np.asarray(vec[0], dtype=np.float32)
        self._cache_put(normalized, arr)
        return arr.tolist()

    async def embed_batch(self, texts: list[str]) -> list[list[float]]:
        """Batch encode with one model forward pass."""

        if not texts:
            return []
        model = await self._get_model()
        norms = [" ".join(t.lower().split()) for t in texts]
        vecs = await asyncio.to_thread(
            model.encode,
            norms,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return [np.asarray(v, dtype=np.float32).tolist() for v in vecs]

    @staticmethod
    def cosine_similarity(a: list[float], b: list[float]) -> float:
        """Cosine similarity between two embedding vectors."""

        return _cosine_similarity_numpy(np.asarray(a, dtype=np.float32), np.asarray(b, dtype=np.float32))
