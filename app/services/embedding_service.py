"""Sentence-transformer embeddings with CPU inference and LRU caching."""

from __future__ import annotations

import asyncio
from collections import OrderedDict
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final, Optional

import numpy as np

from app.core.config import Settings

if TYPE_CHECKING:
    from sentence_transformers import SentenceTransformer


class OnnxEncoder:
    """all-MiniLM-L6-v2 on onnxruntime: same vectors, no 2 GB PyTorch install."""

    MAX_TOKENS: Final[int] = 256

    def __init__(self, folder: str) -> None:
        import onnxruntime as ort
        from tokenizers import Tokenizer

        root = Path(folder)
        self._tokenizer = Tokenizer.from_file(str(root / "tokenizer.json"))
        self._tokenizer.no_padding()
        self._tokenizer.no_truncation()
        self._session = ort.InferenceSession(
            str(root / "model.onnx"), providers=["CPUExecutionProvider"]
        )
        self._inputs = {i.name for i in self._session.get_inputs()}

    def encode(self, texts: list[str], **_: Any) -> np.ndarray:
        out: list[np.ndarray] = []
        # One text at a time keeps int8 results independent of batch padding.
        for text in texts:
            enc = self._tokenizer.encode(text)
            tokens = enc.ids
            if len(tokens) > self.MAX_TOKENS:
                tokens = tokens[: self.MAX_TOKENS - 1] + tokens[-1:]  # keep the closing [SEP]
            ids = np.asarray([tokens], dtype=np.int64)
            mask = np.ones_like(ids)
            feed = {
                "input_ids": ids,
                "attention_mask": mask,
                "token_type_ids": np.zeros_like(ids),
            }
            hidden = self._session.run(None, {k: v for k, v in feed.items() if k in self._inputs})[0]
            if hidden.ndim == 3:
                m = mask[..., None].astype(np.float32)
                hidden = (hidden * m).sum(1) / m.sum(1)
            out.append(hidden[0] / np.linalg.norm(hidden[0]))
        return np.stack(out)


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
        self._model: Optional[Any] = None
        self._load_lock = asyncio.Lock()
        self._lru: OrderedDict[str, np.ndarray] = OrderedDict()
        self._max_cache = settings.embedding_cache_max_entries

    def _load(self) -> Any:
        if self._settings.embedding_onnx_dir:
            return OnnxEncoder(self._settings.embedding_onnx_dir)
        from sentence_transformers import SentenceTransformer

        return SentenceTransformer(
            self._settings.embedding_model_name,
            device=self._settings.embedding_device,
        )

    async def _get_model(self) -> Any:
        if self._model is not None:
            return self._model
        async with self._load_lock:
            if self._model is None:
                self._model = await asyncio.to_thread(self._load)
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
