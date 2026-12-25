"""Bring job ads in: from the Adzuna API or a JSON file."""

from __future__ import annotations

import hashlib
import re
from datetime import date, datetime
from typing import Any, Iterable, Optional
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain import resume_analysis as ra
from app.domain import text_analysis as ta
from app.infrastructure.models.job import Job, JobRequirement
from app.services.embedding_service import EmbeddingService

RULES_VERSION = 3
ADZUNA_URL = "https://api.adzuna.com/v1/api/jobs/au/search/{page}"


def embedding_text(title: str, tech: list[str], description: str) -> str:
    return f"{title}. {', '.join(tech)}. {' '.join(description.split())[:900]}"


def ad_hash(raw: dict[str, Any]) -> str:
    """Changes when the ad does, or when RULES_VERSION says the reading rules did."""

    seen = [RULES_VERSION, raw["title"], raw["description"], raw.get("location"), raw.get("url"), raw.get("mode"), raw.get("posted")]
    return hashlib.sha256(repr(seen).encode()).hexdigest()


def posted_at(value: Optional[str]) -> Optional[datetime]:
    """The moment an ad went up. A bare date counts from the start of that day in Melbourne."""

    if not value:
        return None
    when = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return when if when.tzinfo else when.replace(tzinfo=ZoneInfo("Australia/Melbourne"))


def enrich(raw: dict[str, Any]) -> dict[str, Any]:
    """Raw ad -> database row (without the embedding)."""

    title, body = raw["title"].strip(), raw["description"].strip()
    everything = f"{title}\n{body}"
    industries = raw["industries"] if "industries" in raw else ta.find_industries(everything)
    return {
        "source": raw["source"],
        "source_id": str(raw["source_id"]),
        "url": raw.get("url"),
        "title": title[:256],
        "company": (raw.get("company") or "Not stated")[:256],
        "description": body,
        "location": (raw.get("location") or "Australia")[:128],
        "city": raw.get("city") or ta.job_city(raw.get("location") or ""),
        "posted_on": date.fromisoformat(raw["posted"][:10]) if raw.get("posted") else None,
        "posted_at": posted_at(raw.get("posted")),
        "salary": raw.get("salary"),
        "experience_years_max": ta.years_required(body),
        "remote_policy": raw.get("mode") or ta.job_work_mode(raw.get("location") or "", body),
        "level": ta.job_level(title, body),
        "industries": ",".join(industries),
        "industry": industries[0] if industries else None,
        "tech_stack": ",".join(ta.find_tech(everything)),
        "citizens_only": ta.citizens_only(body),
        "needs": ra.tech_needs(title, body),
        "active": True,
        "content_hash": ad_hash(raw),
    }


async def upsert(session: AsyncSession, embeddings: EmbeddingService, ads: Iterable[dict]) -> int:
    rows = list({(r["source"], r["source_id"]): r for r in map(enrich, ads)}.values())
    if not rows:
        return 0
    vectors = await embeddings.embed_batch(
        [embedding_text(r["title"], r["tech_stack"].split(","), r["description"]) for r in rows]
    )
    for row, vec in zip(rows, vectors):
        row["embedding"] = vec
        stmt = insert(Job).values(**row)
        updates = {k: stmt.excluded[k] for k in row if k not in ("source", "source_id")}
        job_id = await session.scalar(
            stmt.on_conflict_do_update(constraint="uq_jobs_source", set_=updates).returning(Job.id)
        )
        await session.execute(delete(JobRequirement).where(JobRequirement.job_id == job_id))
        asks = ra.requirements(row["description"])
        for i, (ask, v) in enumerate(zip(asks, await embeddings.embed_batch([a["text"] for a in asks]))):
            session.add(JobRequirement(job_id=job_id, position=i, kind=ask["kind"], text=ask["text"], embedding=v))
    await session.commit()
    return len(rows)


def from_adzuna(item: dict[str, Any]) -> dict[str, Any]:
    low, high = item.get("salary_min"), item.get("salary_max")
    salary: Optional[str] = None
    # Adzuna guesses some salaries; only show the ones the employer stated.
    if low and str(item.get("salary_is_predicted", "0")) == "0":
        salary = f"${low:,.0f}" + (f" – ${high:,.0f}" if high and high != low else "")
    return {
        "source": "adzuna",
        "source_id": item["id"],
        "url": item.get("redirect_url"),
        "title": re.sub(r"</?strong>", "", item["title"]),
        "company": (item.get("company") or {}).get("display_name"),
        "location": (item.get("location") or {}).get("display_name"),
        "city": next(iter(ta.find_cities(" ".join((item.get("location") or {}).get("area", [])))), None),
        "description": re.sub(r"</?strong>", "", item.get("description", "")),
        "posted": item.get("created"),
        "salary": salary,
    }


async def fetch_adzuna(
    client: httpx.AsyncClient, app_id: str, app_key: str, what: str, where: str = "", pages: int = 1, max_days: int = 0
) -> list[dict[str, Any]]:
    ads: list[dict[str, Any]] = []
    for page in range(1, pages + 1):
        params = {"app_id": app_id, "app_key": app_key, "what": what, "results_per_page": 50}
        if where:
            params["where"] = where
        if max_days:
            params |= {"max_days_old": max_days, "sort_by": "date"}
        res = await client.get(ADZUNA_URL.format(page=page), params=params, timeout=30)
        if res.status_code != 200:
            # Never include the request URL: it carries the key.
            raise RuntimeError(f"Adzuna answered {res.status_code}")
        batch = res.json().get("results", [])
        ads.extend(map(from_adzuna, batch))
        if len(batch) < 50:
            break
    return ads
