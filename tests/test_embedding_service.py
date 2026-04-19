"""Embedding math helpers."""

from app.services.embedding_service import EmbeddingService


def test_cosine_similarity_parallel_unit_vectors() -> None:
    a = [1.0, 0.0, 0.0]
    b = [1.0, 0.0, 0.0]
    assert abs(EmbeddingService.cosine_similarity(a, b) - 1.0) < 1e-6


def test_cosine_similarity_orthogonal() -> None:
    a = [1.0, 0.0]
    b = [0.0, 1.0]
    assert abs(EmbeddingService.cosine_similarity(a, b) - 0.0) < 1e-6


def test_cosine_similarity_zero_norm() -> None:
    a = [0.0, 0.0]
    b = [1.0, 0.0]
    assert EmbeddingService.cosine_similarity(a, b) == 0.0
