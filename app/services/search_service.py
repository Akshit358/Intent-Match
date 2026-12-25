"""Search: understand the request, fetch by meaning, re-rank, explain."""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain import text_analysis as ta
from app.infrastructure.models.job import Job
from app.schemas.web import JobOut, SearchHit, SearchOut
from app.services.embedding_service import EmbeddingService

CANDIDATES = 300
POSTED_WITHIN = (1, 2, 3, 4, 5, 6, 7, 14, 30)  # the choices on the page, in days


def split(value: str) -> list[str]:
    return [v for v in value.split(",") if v]


def snippet(description: str, limit: int = 260) -> str:
    """First paragraph that talks about the work, not the heading or the office dog."""

    paragraphs = [" ".join(p.split()) for p in re.split(r"\n\s*\n", description)]
    useful = [p for p in paragraphs if len(p) > 90]
    pick = next((p for p in useful if re.search(r"\b(you|role|build|develop)", p, re.I)), None)
    text = pick or (useful[0] if useful else " ".join(description.split()))
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + "…"


def to_out(job: Job) -> JobOut:
    return JobOut(
        id=job.id,
        title=job.title,
        company=job.company,
        location=job.location,
        city=job.city,
        mode=job.remote_policy,
        level=job.level,
        years=job.experience_years_max,
        tech=split(job.tech_stack),
        industries=split(job.industries),
        citizens_only=job.citizens_only,
        posted=job.posted_on,
        posted_at=job.posted_at,
        salary=job.salary,
        url=job.url,
        source=job.source,
        snippet=snippet(job.description),
        open=job.active is not False,
    )


class SearchService:
    def __init__(self, embeddings: EmbeddingService) -> None:
        self._embeddings = embeddings

    async def search(
        self,
        session: AsyncSession,
        query: str,
        *,
        hide_citizens_only: bool = False,
        limit: int = 20,
        added_after: Optional[datetime] = None,
        posted_within_days: Optional[int] = None,
        include_unstated: bool = False,
    ) -> SearchOut:
        want = ta.parse_query(query)
        want["hide_citizens_only"] = want["hide_citizens_only"] or hide_citizens_only

        vector = await self._embeddings.embed_text(query)
        distance = Job.embedding.cosine_distance(vector)
        clauses = [Job.active.is_(True)]
        if want["cities"]:
            clauses.append(or_(Job.city.in_(want["cities"]), Job.remote_policy == "remote"))
        if want["hide_citizens_only"]:
            clauses.append(Job.citizens_only.is_(False))
        if want["avoid_levels"]:
            clauses.append(Job.level.not_in(want["avoid_levels"]))
        if added_after is not None:
            clauses.append(Job.created_at > added_after)
        stmt = select(Job, distance).order_by(distance).limit(CANDIDATES)
        if clauses:
            stmt = stmt.where(and_(*clauses))

        hits: list[SearchHit] = []
        unstated: list[SearchHit] = []
        for job, dist in (await session.execute(stmt)).all():
            out = to_out(job)
            facts = out.model_dump()
            if ta.is_excluded(facts, want):
                continue
            other = ta.wrong_level(facts, want)
            if other and not ta.level_unstated(facts):
                continue
            scored = ta.score_job(facts, want, 1.0 - float(dist))
            (unstated if other else hits).append(SearchHit(job=out, **scored, **ta.explain(facts, want, scored["parts"])))
        if include_unstated:
            hits += unstated
        hits.sort(key=lambda h: h.score, reverse=True)

        def newer_than(hits: list[SearchHit], days: int) -> list[SearchHit]:
            since = datetime.now(timezone.utc) - timedelta(days=days)
            return [h for h in hits if h.job.posted_at and h.job.posted_at >= since]

        ages = {days: len(newer_than(hits, days)) for days in POSTED_WITHIN}
        if posted_within_days:
            hits, held = newer_than(hits, posted_within_days), newer_than(unstated, posted_within_days)
        else:
            held = unstated
        return SearchOut(understood=want, total=len(hits), ages=ages, unstated=len(held), results=hits[:limit])
