"""Score every job against a saved resume."""

from __future__ import annotations

from datetime import date
from typing import Any, Optional

import numpy as np
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.domain import resume_analysis as ra
from app.infrastructure.models.job import Job
from app.services.embedding_service import EmbeddingService
from app.services.search_service import to_out

CANDIDATES = 80


def job_facts(job: Job) -> dict[str, Any]:
    return {
        **to_out(job).model_dump(mode="json"),
        "needs": job.needs,
        "requirements": [{"kind": r.kind, "text": r.text} for r in job.requirements],
    }


class ResumeService:
    def __init__(self, embeddings: EmbeddingService) -> None:
        self._embeddings = embeddings

    async def report(self, session: AsyncSession, filename: str, text: str, level: Optional[str]) -> dict[str, Any]:
        blocks = ra.parse_resume(text)
        who = ra.profile(blocks, date.today(), level)
        lines = ra.evidence_blocks(blocks)
        vectors = np.asarray([await self._embeddings.embed_text(b["text"]) for b in lines]).reshape(-1, 384)

        # The closest ads by overall meaning, then a careful look at each one.
        everything = await self._embeddings.embed_text(" ".join([*who["tech"], *(b["text"] for b in lines[:6])]) or text[:800])
        stmt = select(Job).where(Job.active.is_(True)).options(selectinload(Job.requirements)).order_by(Job.embedding.cosine_distance(everything)).limit(CANDIDATES)
        jobs, matches = [], []
        for job in (await session.scalars(stmt)).all():
            facts = job_facts(job)
            asks = np.asarray([r.embedding for r in job.requirements], dtype=np.float64).reshape(-1, 384)
            jobs.append(facts)
            matches.append(ra.match_job(facts, who, lines, (asks @ vectors.T).tolist()))
        rows = [{"job": j, **m} for j, m in zip(jobs, matches)]
        rows.sort(key=lambda r: (ra.VERDICTS.index(r["verdict"]), -r["could"]))
        return {
            "filename": filename,
            "blocks": blocks,
            "profile": who,
            "check": ra.check_resume(blocks, who),
            "gaps": ra.skill_gaps(jobs, matches),
            "jobs": rows,
        }
