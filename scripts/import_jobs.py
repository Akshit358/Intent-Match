"""Load job ads.

    python -m scripts.import_jobs --file data/jobs.json
    python -m scripts.import_jobs --adzuna "software engineer" --where Melbourne --pages 2
"""

from __future__ import annotations

import argparse
import asyncio
import json

import httpx

from app.core.config import get_settings
from app.infrastructure.database import create_engine, create_session_factory
from app.main import _init_schema
from app.services.embedding_service import EmbeddingService
from app.services.job_feed import fetch_adzuna, upsert


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file")
    ap.add_argument("--adzuna", metavar="WHAT")
    ap.add_argument("--where", default="")
    ap.add_argument("--pages", type=int, default=1)
    args = ap.parse_args()
    settings = get_settings()

    if args.file:
        with open(args.file, encoding="utf-8") as fh:
            ads = json.load(fh)
    elif args.adzuna:
        if not (settings.adzuna_app_id and settings.adzuna_app_key):
            raise SystemExit("Set ADZUNA_APP_ID and ADZUNA_APP_KEY in .env first")
        async with httpx.AsyncClient() as client:
            ads = await fetch_adzuna(
                client, settings.adzuna_app_id, settings.adzuna_app_key, args.adzuna, args.where, args.pages
            )
    else:
        ap.error("give --file or --adzuna")

    engine = create_engine(settings.database_url)
    factory = create_session_factory(engine)
    await _init_schema(engine, factory)
    async with factory() as session:
        print("imported", await upsert(session, EmbeddingService(settings), ads), "jobs")
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
