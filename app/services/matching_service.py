"""Semantic + hybrid matching with heap-based top-N selection."""

from __future__ import annotations

import heapq
import uuid
from typing import Any

from app.core.config import Settings
from app.infrastructure.models.job import Job
from app.repositories.job_repository import JobRepository
from app.schemas.intent import IntentExtracted
from app.schemas.matching import AnalyzeIntentResponse, JobMatch, MatchExplanation
from app.services.cache_service import CacheService
from app.services.embedding_service import EmbeddingService
from app.utils.hashing import sha256_hex, stable_json


class MatchingService:
    """Combines pgvector retrieval, keyword overlap, filters, and explanations."""

    def __init__(
        self,
        settings: Settings,
        embedding_service: EmbeddingService,
        cache_service: CacheService,
    ) -> None:
        self._settings = settings
        self._embeddings = embedding_service
        self._cache = cache_service

    def _cache_key(self, intent: IntentExtracted, query: str, max_results: int) -> str:
        payload = stable_json(
            {
                "q": query.strip().lower(),
                "intent": intent.model_dump(),
                "max": max_results,
            },
        )
        return f"im:search:v1:{sha256_hex(payload)}"

    @staticmethod
    def _embedding_to_list(embedding: Any) -> list[float]:
        if hasattr(embedding, "tolist"):
            return [float(x) for x in embedding.tolist()]
        return [float(x) for x in list(embedding)]

    @staticmethod
    def _keyword_score(job: Job, intent: IntentExtracted, query: str) -> float:
        hay = f"{job.title} {job.tech_stack} {job.description}".lower()
        hits = 0
        total = 0
        for t in intent.tech_stack:
            total += 1
            if t.lower() in hay:
                hits += 1
        for loc in intent.location_preferences:
            total += 1
            if loc.lower() in hay:
                hits += 1
        for tok in query.lower().split():
            if len(tok) >= 5:
                total += 1
                if tok in hay:
                    hits += 1
        if total == 0:
            return 0.25
        return max(0.0, min(1.0, hits / total))

    @staticmethod
    def _explain(job: Job, similarity: float, keyword: float, intent: IntentExtracted) -> MatchExplanation:
        overlaps: list[str] = []
        hay = f"{job.title} {job.tech_stack}".lower()
        for t in intent.tech_stack:
            if t.lower() in hay:
                overlaps.append(t)
        filters: list[str] = []
        if intent.location_preferences:
            filters.append("location preference")
        if intent.experience_years_max is not None:
            filters.append("experience cap")
        if intent.remote_preference:
            filters.append("remote policy")
        if intent.deal_breakers:
            filters.append("deal-breaker exclusions")
        semantic_reason = (
            f"Semantic similarity {similarity:.2f} vs your intent embedding; "
            f"keyword overlap score {keyword:.2f}."
        )
        return MatchExplanation(
            semantic_reason=semantic_reason,
            keyword_hits=overlaps[:8],
            filters_applied=filters,
        )

    async def analyze(
        self,
        repo: JobRepository,
        query: str,
        intent: IntentExtracted,
        max_results: int,
    ) -> AnalyzeIntentResponse:
        """Run cached end-to-end matching."""

        key = self._cache_key(intent, query, max_results)
        cached = await self._cache.get_json(key)
        if isinstance(cached, dict):
            return AnalyzeIntentResponse.model_validate({**cached, "cache_hit": True})

        embed_text = f"{query}\n\n{intent.summary}"
        vector = await self._embeddings.embed_text(embed_text)

        vector_hits = await repo.search_by_vector(vector, intent, limit=max(50, max_results * 5))
        jobs: dict[uuid.UUID, Job] = {}
        sims: dict[uuid.UUID, float] = {}
        for job, sim in vector_hits:
            jobs[job.id] = job
            sims[job.id] = sim

        if len(jobs) < max_results:
            for job in await repo.search_keyword_fallback(intent, query, limit=40):
                jobs.setdefault(job.id, job)
                if job.id not in sims:
                    sims[job.id] = self._embeddings.cosine_similarity(
                        vector,
                        MatchingService._embedding_to_list(job.embedding),
                    )

        scored: list[tuple[float, uuid.UUID, float, float]] = []
        for jid, job in jobs.items():
            sim = sims.get(jid, 0.0)
            kw = MatchingService._keyword_score(job, intent, query)
            hybrid = 0.72 * sim + 0.28 * kw
            scored.append((hybrid, jid, sim, kw))

        top = heapq.nlargest(max_results, scored, key=lambda t: t[0])

        matches: list[JobMatch] = []
        for rank, (_hybrid, jid, sim, kw) in enumerate(top, start=1):
            job = jobs.get(jid) or await repo.get(jid)
            if job is None:
                continue
            tech_list = [t.strip() for t in job.tech_stack.split(",") if t.strip()]
            explanation = MatchingService._explain(job, sim, kw, intent)
            matches.append(
                JobMatch(
                    job_id=job.id,
                    title=job.title,
                    company=job.company,
                    location=job.location,
                    remote_policy=job.remote_policy,
                    industry=job.industry,
                    tech_stack=tech_list,
                    similarity=round(sim, 4),
                    hybrid_score=round(_hybrid, 4),
                    rank=rank,
                    explanation=explanation,
                ),
            )

        response = AnalyzeIntentResponse(
            intent=intent,
            matches=matches,
            cache_hit=False,
            model_info={
                "embedding_model": self._settings.embedding_model_name,
                "embedding_dim": self._embeddings.EMBEDDING_DIM,
            },
        )
        await self._cache.set_json(
            key,
            response.model_dump(mode="json"),
            ttl_seconds=self._settings.redis_search_ttl_seconds,
        )
        return response
