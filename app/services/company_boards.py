"""Fresh ads straight from companies' own public job boards.

Greenhouse, Lever and Ashby each publish a free JSON feed of a company's open
jobs, meant for showing on other sites. Every ad links back to the company.
"""

from __future__ import annotations

import asyncio
import html
import logging
import re
import time
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from typing import Any, Callable, Final, Optional

import httpx
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.models.job import FeedState, Job
from app.domain.text_analysis import find_industries, job_level
from app.services.embedding_service import EmbeddingService
from app.services.job_feed import ad_hash, fetch_adzuna, upsert

logger = logging.getLogger(__name__)

# (board type, the company's id on it, name to show)
BOARDS: Final[list[tuple[str, str, str]]] = [
    ("greenhouse", "cultureamp", "Culture Amp"),
    ("greenhouse", "whogivesacrap", "Who Gives A Crap"),
    ("greenhouse", "starrez", "StarRez"),
    ("greenhouse", "buildkite", "Buildkite"),
    ("greenhouse", "stripe", "Stripe"),
    ("greenhouse", "databricks", "Databricks"),
    ("greenhouse", "mongodb", "MongoDB"),
    ("greenhouse", "canonical", "Canonical"),
    ("greenhouse", "imc", "IMC Trading"),
    ("greenhouse", "optiver", "Optiver"),
    ("greenhouse", "block", "Block"),
    ("greenhouse", "anthropic", "Anthropic"),
    ("greenhouse", "cloudflare", "Cloudflare"),
    ("greenhouse", "datadog", "Datadog"),
    ("greenhouse", "okta", "Okta"),
    ("lever", "recordpoint", "RecordPoint"),
    ("lever", "octoenergy", "Octopus Energy"),
    ("lever", "immutable", "Immutable"),
    ("lever", "deputy", "Deputy"),
    ("lever", "palantir", "Palantir"),
    ("lever", "megaport", "Megaport"),
    ("ashby", "airwallex", "Airwallex"),
    ("ashby", "lorikeet", "Lorikeet"),
    ("ashby", "relevanceai", "Relevance AI"),
    ("ashby", "amber", "Amber"),
    ("ashby", "kaluza", "Kaluza"),
    ("ashby", "openai", "OpenAI"),
    ("ashby", "neara", "Neara"),
    ("ashby", "eucalyptus", "Eucalyptus"),
    ("greenhouse", "nearmap", "Nearmap"),
    ("ashby", "xero", "Xero"),
    ("greenhouse", "prospa", "Prospa"),
    ("greenhouse", "elastic", "Elastic"),
    ("greenhouse", "vercel", "Vercel"),
    ("lever", "mable", "Mable"),
    ("ashby", "snowflake", "Snowflake"),
    ("ashby", "tracksuit", "Tracksuit"),
    ("lever", "q-ctrl", "Q-CTRL"),
    ("greenhouse", "easygo", "Easygo"),
    ("greenhouse", "riotgames", "Riot Games"),
    ("greenhouse", "akunacapital", "Akuna Capital"),
    ("greenhouse", "vivcourt", "VivCourt"),
    ("greenhouse", "eclipsetrading", "Eclipse Trading"),
    ("greenhouse", "quantium", "Quantium"),
    ("ashby", "airtasker", "Airtasker"),
    ("greenhouse", "theiconic", "THE ICONIC"),
    ("lever", "kogan", "Kogan"),
    ("greenhouse", "infomedia", "Infomedia"),
    ("ashby", "netwealth", "Netwealth"),
    ("ashby", "upguard", "UpGuard"),
    ("greenhouse", "zscaler", "Zscaler"),
    ("ashby", "clickhouse", "ClickHouse"),
    ("ashby", "decagon", "Decagon"),
    ("greenhouse", "intercom", "Intercom"),
    ("greenhouse", "mixpanel", "Mixpanel"),
    ("ashby", "sierra", "Sierra"),
    ("ashby", "harvey", "Harvey"),
    ("greenhouse", "neo4j", "Neo4j"),
    ("greenhouse", "verkada", "Verkada"),
]
# What each company does. Ads are a poor guide: "founder-level energy" and medical cover are in everyone's.
SECTORS: Final[dict[str, list[str]]] = {
    "energy": ["Kaluza", "Neara", "Octopus Energy"],
    "finance": ["Airwallex", "Akuna Capital", "Block", "Eclipse Trading", "IMC Trading", "Netwealth", "Optiver", "Prospa", "Stripe", "VivCourt", "Xero"],
    "health": ["Eucalyptus", "Mable"],
    "e-commerce": ["Kogan", "THE ICONIC", "Who Gives A Crap"],
    "defence": ["Palantir"],
}


def sectors(company: str, ad: str) -> list[str]:
    known = [k for k, names in SECTORS.items() if company in names]
    # People ask to avoid defence, so an ad that mentions it still counts.
    return known + (["defence"] if "defence" not in known and "defence" in find_industries(ad) else [])


URLS: Final[dict[str, str]] = {
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/{}/jobs?content=true",
    "lever": "https://api.lever.co/v0/postings/{}?mode=json",
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/{}",
}
AUSTRALIA: Final = re.compile(
    r"\baustralia\b|\b(?:melbourne|sydney|brisbane|perth|adelaide|canberra|hobart|darwin)\b(?!,? (?:fl|florida)\b)|\b(?:VIC|NSW|QLD)\b", re.I
)
SOFTWARE: Final = re.compile(
    r"\bsoftware\b|\bdeveloper\b|\bprogrammer\b|\bfull[- ]?stack\b|\bback[- ]?end\b|\bfront[- ]?end\b|\bdevops\b|\bsre\b|\bsite reliability\b"
    r"|\b(?:data|platform|cloud|machine learning|ml|ai|security|mobile|ios|android|web|product|systems|infrastructure|qa|test|automation|forward deployed) engineer"
    r"|\bdata (?:scientist|analyst)\b|\bmachine learning\b|\bengineering intern\b|\bintern(?:ship)?\b.*\bengineer|\bgraduate\b.*\b(?:engineer|technology|tech)\b",
    re.I,
)
NOT_SOFTWARE: Final = re.compile(r"\bsales\b|\baccount\b|\bmarketing\b|\brecruit\w*|\btalent\b|\bcounsel\b|\bfield service\b", re.I)


# Company boards are mostly senior roles, so the early-career ones come from Adzuna, which gathers other job sites.
EARLY: Final[list[str]] = ["graduate software", "junior software", "junior developer", "graduate developer", "entry level developer"]
ADZUNA_HOURS: Final = 6  # five calls a time, which stays well inside the free allowance


async def early_career(client: httpx.AsyncClient, keys: tuple[str, str]) -> Optional[list[dict[str, Any]]]:
    """Graduate and junior software ads from the last month, or None if Adzuna couldn't be read."""

    out: dict[str, dict[str, Any]] = {}
    try:
        for what in EARLY:
            for ad in await fetch_adzuna(client, *keys, what, max_days=30):
                title = ad["title"]
                if SOFTWARE.search(title) and not NOT_SOFTWARE.search(title) and job_level(title, ad["description"]) in ("graduate", "junior"):
                    out[str(ad["source_id"])] = {**ad, "source_id": str(ad["source_id"])}
    except (httpx.HTTPError, RuntimeError, ValueError, KeyError, TypeError) as exc:
        logger.warning("adzuna failed: %s", type(exc).__name__)
        return None
    return list(out.values())


class _Text(HTMLParser):
    """HTML to plain lines, which is what the ad-reading rules expect."""

    BREAKS = {"p", "div", "li", "ul", "ol", "br", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "section"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []

    def handle_starttag(self, tag: str, attrs: Any) -> None:
        if tag in self.BREAKS:
            self.out.append("\n")

    handle_endtag = lambda self, tag: self.handle_starttag(tag, None)  # noqa: E731

    def handle_data(self, data: str) -> None:
        self.out.append(re.sub(r"\s+", " ", data))


def plain(markup: str) -> str:
    parser = _Text()
    parser.feed(markup)
    return "\n\n".join(line.strip() for line in "".join(parser.out).split("\n") if line.strip())


def _mode(value: Optional[str], remote: bool = False) -> Optional[str]:
    v = (value or "").lower().replace("-", "")
    return "remote" if remote or v == "remote" else "hybrid" if v == "hybrid" else None


def _greenhouse(data: Any) -> list[dict[str, Any]]:
    return [
        {
            "source_id": j["id"],
            "title": j["title"],
            "location": (j.get("location") or {}).get("name") or "",
            "url": j["absolute_url"],
            "posted": j.get("first_published"),
            "description": plain(html.unescape(j.get("content") or "")),
        }
        for j in data["jobs"]
    ]


def _lever(data: Any) -> list[dict[str, Any]]:
    out = []
    for j in data:
        cat = j.get("categories") or {}
        lists = "\n\n".join(f"{x['text']}:\n\n{plain(x['content'])}" for x in j.get("lists") or [])
        out.append(
            {
                "source_id": j["id"],
                "title": j["text"],
                "location": " / ".join(cat.get("allLocations") or [cat.get("location") or ""]),
                "url": j["hostedUrl"],
                "posted": datetime.fromtimestamp(j["createdAt"] / 1000, timezone.utc).isoformat() if j.get("createdAt") else None,
                "description": f"{j.get('descriptionPlain') or ''}\n\n{lists}\n\n{j.get('additionalPlain') or ''}".strip(),
                "mode": _mode(j.get("workplaceType")),
            }
        )
    return out


def _ashby(data: Any) -> list[dict[str, Any]]:
    out = []
    for j in data["jobs"]:
        if not j.get("isListed", True):
            continue
        places = [j.get("location") or "", *(s.get("location") or "" for s in j.get("secondaryLocations") or [])]
        out.append(
            {
                "source_id": j["id"],
                "title": j["title"],
                "location": " / ".join(p for p in places if p),
                "url": j["jobUrl"],
                "posted": j.get("publishedAt"),
                "description": plain(j["descriptionHtml"]) if j.get("descriptionHtml") else j.get("descriptionPlain") or "",
                "mode": _mode(j.get("workplaceType"), bool(j.get("isRemote")) and not j.get("workplaceType")),
            }
        )
    return out


READERS: Final[dict[str, Callable[[Any], list[dict[str, Any]]]]] = {"greenhouse": _greenhouse, "lever": _lever, "ashby": _ashby}


def wanted(ad: dict[str, Any]) -> bool:
    return bool(
        AUSTRALIA.search(ad["location"]) and SOFTWARE.search(ad["title"]) and not NOT_SOFTWARE.search(ad["title"]) and len(ad["description"]) > 200
    )


def australian_part(location: str) -> str:
    """'London / Sydney, Australia' -> 'Sydney, Australia'."""

    return next((p.strip() for p in re.split(r"\s*[/;|]\s*", location) if AUSTRALIA.search(p)), location)[:128]


async def read_board(client: httpx.AsyncClient, kind: str, slug: str, company: str) -> Optional[list[dict[str, Any]]]:
    """Every fitting ad on one board, or None if it couldn't be read."""

    try:
        res = await client.get(URLS[kind].format(slug))
        if res.status_code != 200:
            return None
        ads = [a for a in READERS[kind](res.json()) if wanted(a)]
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        logger.warning("board %s:%s failed: %s", kind, slug, type(exc).__name__)
        return None
    for a in ads:
        a.update(source=f"{kind}:{slug}", source_id=str(a["source_id"]), company=company, location=australian_part(a["location"]))
        a["industries"] = sectors(company, a["description"])
    return ads


async def _claim(session: AsyncSession, min_hours: float) -> bool:
    """True for one caller at most, and only if the last run was long enough ago."""

    now = datetime.now(timezone.utc)
    stmt = insert(FeedState).values(id=1, started_at=now)
    stmt = stmt.on_conflict_do_update(
        index_elements=["id"], set_={"started_at": now}, where=FeedState.started_at < now - timedelta(hours=min_hours)
    ).returning(FeedState.id)
    got = await session.scalar(stmt)
    await session.commit()
    return got is not None


async def refresh(
    session: AsyncSession,
    embeddings: EmbeddingService,
    min_hours: float,
    *,
    client: Optional[httpx.AsyncClient] = None,
    seconds: float = 200,
    boards: list[tuple[str, str, str]] = BOARDS,
    adzuna: Optional[tuple[str, str]] = None,
) -> dict[str, Any]:
    before = await session.scalar(select(FeedState.summary).where(FeedState.id == 1)) or {}
    adzuna_at = before.get("adzuna_at", 0)
    if not await _claim(session, min_hours):
        return {"skipped": "ran recently"}
    deadline = time.monotonic() + seconds
    gate = asyncio.Semaphore(8)

    async def read(b: tuple[str, str, str]) -> Optional[list[dict[str, Any]]]:
        async with gate:
            return await read_board(web, *b)

    web = client or httpx.AsyncClient(timeout=25, follow_redirects=True, headers={"User-Agent": "IntentMatch job search"})
    try:
        found = await asyncio.gather(*(read(b) for b in boards))
        if adzuna and time.time() - adzuna_at > ADZUNA_HOURS * 3600:
            early = await early_career(web, adzuna)
            if early is not None:
                adzuna_at = time.time()
                have = {(a["company"].lower(), a["title"].strip().lower()) for ads in found for a in ads or []}
                early = [a for a in early if ((a["company"] or "").lower(), a["title"].strip().lower()) not in have]
                boards, found = [*boards, ("adzuna", "", "")], [*found, early]
    finally:
        if client is None:
            await web.aclose()

    known = {(s, i): (h, a) for s, i, h, a in await session.execute(select(Job.source, Job.source_id, Job.content_hash, Job.active))}
    todo, closed = [], 0
    for (kind, slug, _), ads in zip(boards, found):
        if ads is None:
            continue  # couldn't be read today: keep what we have
        source, live = f"{kind}:{slug}".rstrip(":"), {a["source_id"] for a in ads}
        todo += [a for a in ads if known.get((source, a["source_id"])) != (ad_hash(a), True)]
        res = await session.execute(
            update(Job).where(Job.source == source, Job.active.is_(True), Job.source_id.not_in(live)).values(active=False)
        )
        closed += res.rowcount
    await session.commit()

    done = 0
    while todo and time.monotonic() < deadline:
        batch, todo = todo[:5], todo[5:]
        done += await upsert(session, embeddings, batch)

    summary = {
        "boards": {f"{k}:{s}": None if ads is None else len(ads) for (k, s, _), ads in zip(boards, found)},
        "adzuna_at": adzuna_at,
        "added_or_changed": done,
        "closed": closed,
        "left_for_next_run": len(todo),
        "open_jobs": await session.scalar(select(func.count(Job.id)).where(Job.active.is_(True))),
    }
    values: dict[str, Any] = {"summary": summary}
    if todo or all(ads is None for ads in found):  # unfinished, so let the next call try again soon
        values["started_at"] = datetime.now(timezone.utc) - timedelta(hours=min_hours)
    await session.execute(update(FeedState).where(FeedState.id == 1).values(**values))
    await session.commit()
    return summary
