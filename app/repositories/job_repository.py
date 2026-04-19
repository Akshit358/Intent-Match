"""Job CRUD and hybrid vector/keyword queries."""

from __future__ import annotations

import uuid
from typing import Optional

from sqlalchemy import Select, and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.models.job import Job
from app.schemas.intent import IntentExtracted


class JobRepository:
    """Encapsulates SQLAlchemy access for jobs."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(self, job: Job) -> Job:
        self._session.add(job)
        await self._session.flush()
        await self._session.refresh(job)
        return job

    async def get(self, job_id: uuid.UUID) -> Optional[Job]:
        return await self._session.get(Job, job_id)

    async def delete(self, job_id: uuid.UUID) -> bool:
        job = await self.get(job_id)
        if job is None:
            return False
        await self._session.delete(job)
        return True

    async def count(self) -> int:
        stmt = select(func.count()).select_from(Job)
        result = await self._session.execute(stmt)
        return int(result.scalar_one())

    def _apply_intent_filters(self, stmt: Select[tuple[Job]], intent: IntentExtracted) -> Select[tuple[Job]]:
        clauses: list = []
        if intent.experience_years_max is not None:
            clauses.append(
                or_(
                    Job.experience_years_max.is_(None),
                    Job.experience_years_max <= intent.experience_years_max,
                ),
            )
        if intent.location_preferences:
            loc_clauses = [Job.location.ilike(f"%{loc}%") for loc in intent.location_preferences]
            clauses.append(or_(*loc_clauses))
        if intent.remote_preference:
            rp = intent.remote_preference.lower()
            if rp == "remote":
                clauses.append(Job.remote_policy.in_(["remote", "hybrid"]))
            elif rp == "hybrid":
                clauses.append(Job.remote_policy.in_(["hybrid", "remote", "flexible"]))
            elif rp == "onsite":
                clauses.append(Job.remote_policy.in_(["onsite", "hybrid"]))
        for term in intent.deal_breakers:
            clauses.append(
                and_(
                    ~Job.title.ilike(f"%{term}%"),
                    ~Job.company.ilike(f"%{term}%"),
                    ~Job.description.ilike(f"%{term}%"),
                    or_(Job.industry.is_(None), ~Job.industry.ilike(f"%{term}%")),
                ),
            )
        if clauses:
            return stmt.where(and_(*clauses))
        return stmt

    async def search_by_vector(
        self,
        embedding: list[float],
        intent: IntentExtracted,
        limit: int = 50,
    ) -> list[tuple[Job, float]]:
        """Return jobs ordered by cosine similarity (higher is better)."""

        distance_expr = Job.embedding.cosine_distance(embedding)
        stmt = select(Job, distance_expr.label("distance")).order_by(distance_expr)
        stmt = self._apply_intent_filters(stmt, intent).limit(limit)
        result = await self._session.execute(stmt)
        rows = result.all()
        out: list[tuple[Job, float]] = []
        for job, distance in rows:
            sim = 1.0 - float(distance)
            out.append((job, max(0.0, min(1.0, sim))))
        return out

    async def search_keyword_fallback(
        self,
        intent: IntentExtracted,
        query_text: str,
        limit: int = 30,
    ) -> list[Job]:
        """Simple OR ILIKE fallback when vector results are sparse."""

        tokens: list[str] = []
        tokens.extend([t.lower() for t in intent.tech_stack])
        tokens.extend(intent.location_preferences)
        for word in query_text.lower().split():
            if len(word) >= 4:
                tokens.append(word)
        tokens = list(dict.fromkeys(tokens))[:12]
        if not tokens:
            stmt = select(Job).limit(limit)
            stmt = self._apply_intent_filters(stmt, intent).limit(limit)
            res = await self._session.execute(stmt)
            return list(res.scalars().all())

        ors = []
        for tok in tokens:
            pattern = f"%{tok}%"
            ors.append(Job.tech_stack.ilike(pattern))
            ors.append(Job.description.ilike(pattern))
            ors.append(Job.title.ilike(pattern))
        stmt = select(Job).where(or_(*ors))
        stmt = self._apply_intent_filters(stmt, intent).limit(limit)
        res = await self._session.execute(stmt)
        return list(res.scalars().all())
