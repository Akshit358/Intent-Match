#!/usr/bin/env python3
"""Load deterministic sample jobs with embeddings (run after Postgres + pgvector is up)."""

from __future__ import annotations

import asyncio
import sys
import uuid
from pathlib import Path

# Allow `python scripts/seed_sample_jobs.py` from project root without installing as package.
_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.domain import text_analysis as ta
from app.infrastructure.database import Base, create_engine, create_session_factory
from app.infrastructure.models.job import Job
from app.services.embedding_service import EmbeddingService


SAMPLE_JOBS: list[dict[str, object]] = [
    {
        "title": "Graduate Software Engineer",
        "company": "HealthTech Labs",
        "description": "Build patient-facing APIs in Python and TypeScript. Melbourne office with hybrid remote (2-3 days WFH).",
        "location": "Melbourne, VIC",
        "experience_years_max": 2,
        "remote_policy": "hybrid",
        "industry": "healthtech",
        "tech_stack": "Python, TypeScript, FastAPI, PostgreSQL, AWS",
    },
    {
        "title": "Junior Backend Engineer",
        "company": "SaaS Metrics Co",
        "description": "API development, event pipelines, and observability. Remote-friendly team across Australia.",
        "location": "Sydney, NSW",
        "experience_years_max": 3,
        "remote_policy": "remote",
        "industry": "SaaS",
        "tech_stack": "Python, Django, PostgreSQL, Redis, Kubernetes",
    },
    {
        "title": "Software Engineer (Product)",
        "company": "Urban Mobility",
        "description": "Feature delivery in TypeScript/React with Node services. Onsite Melbourne with occasional WFH.",
        "location": "Melbourne, VIC",
        "experience_years_max": 4,
        "remote_policy": "hybrid",
        "industry": "mobility",
        "tech_stack": "TypeScript, React, Node.js, PostgreSQL",
    },
    {
        "title": "Graduate Engineer - Trading Systems",
        "company": "Apex Capital",
        "description": "Low-latency Java services for internal trading tools. Finance domain experience preferred.",
        "location": "Melbourne, VIC",
        "experience_years_max": 1,
        "remote_policy": "onsite",
        "industry": "finance",
        "tech_stack": "Java, Spring, SQL, Kafka",
    },
]


async def _ensure_schema(session_factory: async_sessionmaker[AsyncSession], engine) -> None:
    async with engine.begin() as conn:
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        await conn.run_sync(Base.metadata.create_all)
    async with session_factory() as session:
        await session.execute(
            text(
                """
                CREATE INDEX IF NOT EXISTS ix_jobs_embedding_hnsw
                ON jobs USING hnsw (embedding vector_cosine_ops)
                WITH (m = 16, ef_construction = 64);
                """,
            ),
        )
        await session.commit()


async def main() -> None:
    settings = get_settings()
    engine = create_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    embedder = EmbeddingService(settings)

    await _ensure_schema(session_factory, engine)

    async with session_factory() as session:
        existing = await session.execute(text("SELECT COUNT(*) FROM jobs"))
        count = int(existing.scalar_one())
        if count > 0:
            print(f"Skipping seed: jobs table already has {count} rows.")
            await engine.dispose()
            return

        for row in SAMPLE_JOBS:
            blob = " ".join(
                [
                    str(row["title"]),
                    str(row["description"]),
                    str(row["tech_stack"]),
                    str(row["location"]),
                ],
            )
            vector = await embedder.embed_text(blob)
            job = Job(
                id=uuid.uuid4(),
                title=str(row["title"]),
                company=str(row["company"]),
                description=str(row["description"]),
                location=str(row["location"]),
                experience_years_max=int(row["experience_years_max"]) if row["experience_years_max"] else None,
                remote_policy=str(row["remote_policy"]),
                industry=str(row["industry"]) if row["industry"] else None,
                tech_stack=",".join(t.strip() for t in str(row["tech_stack"]).split(",")),
                source="sample",
                city=ta.job_city(str(row["location"])),
                level=ta.job_level(str(row["title"]), str(row["description"])),
                industries=",".join(ta.find_industries(f"{row['industry']} {row['description']}")),
                embedding=vector,
            )
            session.add(job)
        await session.commit()
        print(f"Inserted {len(SAMPLE_JOBS)} sample jobs.")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
