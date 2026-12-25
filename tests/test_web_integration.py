"""Accounts, search and saved jobs against a real PostgreSQL + pgvector + Redis.

Skipped unless TEST_DATABASE_URL is set (CI sets it).
"""

from __future__ import annotations

import asyncio
import hashlib
import os

import numpy as np
import pytest
from starlette.testclient import TestClient

DB = os.getenv("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DB, reason="TEST_DATABASE_URL not set")

ADS = [
    {"source": "t", "source_id": "1", "title": "Graduate Python Developer", "company": "Solar Co", "location": "Melbourne VIC", "description": "Renewable energy. Hybrid role."},
    {"source": "t", "source_id": "2", "title": "Software Engineer", "company": "Def Co", "location": "Melbourne VIC", "description": "Must be Australian citizens. Python."},
]


class FakeEmbeddings:
    """Bag of hashed words: deterministic and needs no model download."""

    async def embed_text(self, text: str) -> list[float]:
        v = np.full(384, 1e-3)
        for w in text.lower().replace(".", " ").replace(",", " ").split():
            v[int(hashlib.md5(w.encode()).hexdigest(), 16) % 384] += 1
        return (v / np.linalg.norm(v)).tolist()

    async def embed_batch(self, texts: list[str]) -> list[list[float]]:
        return [await self.embed_text(t) for t in texts]


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", DB)
    from app.core.config import get_settings
    from app.core.limiter import limiter
    from app.infrastructure.database import Base, create_engine, create_session_factory
    from app.main import _init_schema, create_app
    from app.services.job_feed import upsert
    from app.services.search_service import SearchService

    get_settings.cache_clear()
    limiter.enabled = False

    async def reset() -> None:
        engine = create_engine(DB)
        await _init_schema(engine, create_session_factory(engine))
        async with engine.begin() as c:
            for t in reversed(Base.metadata.sorted_tables):
                await c.execute(t.delete())
        async with create_session_factory(engine)() as s:
            assert await upsert(s, FakeEmbeddings(), ADS) == 2
            assert await upsert(s, FakeEmbeddings(), ADS) == 2  # again: updates, no duplicates
        await engine.dispose()

    asyncio.run(reset())
    with TestClient(create_app()) as c:
        c.app.state.search_service = SearchService(FakeEmbeddings())
        yield c
    limiter.enabled = True
    get_settings.cache_clear()


def sign_up(c: TestClient, email: str) -> dict[str, str]:
    r = c.post("/api/v1/auth/register", json={"email": email, "password": "correct horse"})
    assert r.status_code == 201
    return {"Authorization": "Bearer " + r.json()["access_token"]}


def test_search_and_import_twice(client) -> None:
    assert client.get("/api/v1/stats").json()["jobs"] == 2
    r = client.post("/api/v1/search", json={"query": "graduate Python, renewable energy, Melbourne"}).json()
    assert r["results"][0]["job"]["company"] == "Solar Co"
    r = client.post("/api/v1/search", json={"query": "Python", "hide_citizens_only": True}).json()
    assert [h["job"]["company"] for h in r["results"]] == ["Solar Co"]


def test_accounts(client) -> None:
    sign_up(client, "a@example.com")
    creds = {"email": "a@example.com", "password": "correct horse"}
    assert client.post("/api/v1/auth/register", json=creds).status_code == 409
    assert client.post("/api/v1/auth/login", json=creds).status_code == 200
    assert client.post("/api/v1/auth/login", json={**creds, "password": "wrong password"}).status_code == 401
    assert client.get("/api/v1/saved").status_code == 401
    assert client.get("/api/v1/saved", headers={"Authorization": "Bearer nope"}).status_code == 401


def test_forgot_password(client) -> None:
    creds = {"email": "a@example.com", "password": "correct horse"}
    made = client.post("/api/v1/auth/register", json=creds).json()
    old, code = {"Authorization": "Bearer " + made["access_token"]}, made["reset_code"]
    new = {"email": "A@example.com", "password": "battery staple", "code": code.lower().replace("-", " ")}

    assert client.post("/api/v1/auth/reset", json={**new, "code": "WRONG"}).status_code == 400
    assert client.post("/api/v1/auth/reset", json={**new, "email": "b@example.com"}).status_code == 400
    assert client.get("/api/v1/me", headers=old).status_code == 200
    done = client.post("/api/v1/auth/reset", json=new)
    assert done.status_code == 200 and done.json()["reset_code"] != code

    assert client.get("/api/v1/me", headers=old).status_code == 401  # other devices are signed out
    assert client.get("/api/v1/me", headers={"Authorization": "Bearer " + done.json()["access_token"]}).status_code == 200
    assert client.post("/api/v1/auth/login", json=creds).status_code == 401
    assert client.post("/api/v1/auth/login", json={**creds, "password": "battery staple"}).status_code == 200
    assert client.post("/api/v1/auth/reset", json=new).status_code == 400  # a code works once


def test_posted_filter(client) -> None:
    from datetime import datetime, timedelta, timezone

    from sqlalchemy import text

    from app.infrastructure.database import create_engine

    async def age(source_id: str, hours: float) -> None:
        engine = create_engine(DB)
        async with engine.begin() as c:
            when = datetime.now(timezone.utc) - timedelta(hours=hours)
            await c.execute(text("update jobs set posted_at = :w where source_id = :i"), {"w": when, "i": source_id})
        await engine.dispose()

    def ask(days=None) -> dict:
        return client.post("/api/v1/search", json={"query": "Python", "posted_within_days": days}).json()

    asyncio.run(age("1", 23))
    assert ask()["total"] == 2 and ask(1)["total"] == 1 and ask(30)["total"] == 1  # undated ads never count as new
    asyncio.run(age("2", 25))
    assert [ask(1)["total"], ask(2)["total"]] == [1, 2]
    assert ask()["ages"]["1"] == 1 and ask(1)["ages"]["30"] == 2
    assert ask(0).get("detail")


def test_level_is_a_filter(client) -> None:
    from app.infrastructure.database import create_engine, create_session_factory
    from app.services.job_feed import upsert

    more = [
        {"source": "t", "source_id": "3", "title": "Senior Software Engineer", "company": "Big Co", "location": "Sydney", "description": "8 years of experience."},
        {"source": "t", "source_id": "4", "title": "Software Engineer", "company": "Mid Co", "location": "Sydney", "description": "4+ years of experience."},
        {"source": "t", "source_id": "5", "title": "Software Engineer", "company": "New Co", "location": "Sydney", "description": "1 year of experience."},
    ]

    async def add() -> None:
        engine = create_engine(DB)
        async with create_session_factory(engine)() as s:
            await upsert(s, FakeEmbeddings(), more)
        await engine.dispose()

    asyncio.run(add())

    def ask(query: str, **extra) -> tuple:
        r = client.post("/api/v1/search", json={"query": query, **extra}).json()
        return {h["job"]["company"] for h in r["results"]}, r["unstated"], r

    found, unstated, r = ask("Entry level software engineer job")
    assert found == {"Solar Co", "New Co"} and unstated == 1
    assert any("asks for 1 year of experience" in h["check"] for h in r["results"])
    assert ask("Entry level software engineer job", include_unstated=True)[0] == {"Solar Co", "New Co", "Def Co"}
    assert ask("senior software engineer")[0] == {"Big Co"}
    assert len(ask("software engineer")[0]) == 5


def test_google_sign_in(client, monkeypatch) -> None:
    import time

    import jwt
    from cryptography.hazmat.primitives.asymmetric import rsa

    from app.core.config import get_settings
    from app.services import auth_service

    ours, theirs = (rsa.generate_private_key(public_exponent=65537, key_size=2048) for _ in range(2))
    monkeypatch.setattr(auth_service, "_google_key", lambda _: ours.public_key())

    def note(key=ours, **changes) -> dict:
        now = int(time.time())
        claims = {"iss": "https://accounts.google.com", "aud": "our-app", "sub": "g1", "email": "Sam@gmail.com", "email_verified": True, "iat": now, "exp": now + 600}
        return {"credential": jwt.encode({**claims, **changes}, key, algorithm="RS256")}

    def go(body: dict):
        return client.post("/api/v1/auth/google", json=body)

    assert go(note()).status_code == 404  # off until a client id is set
    monkeypatch.setattr(get_settings(), "google_client_id", "our-app")
    for bad in (note(theirs), note(aud="other-app"), note(iss="https://evil.example"), note(exp=int(time.time()) - 600), note(email_verified=False), {"credential": "x" * 40}):
        assert go(bad).status_code == 400

    # Someone registered this address without owning it: Google's owner takes it over.
    squatter = client.post("/api/v1/auth/register", json={"email": "sam@gmail.com", "password": "correct horse"}).json()
    first = go(note())
    assert first.status_code == 200 and first.json()["linked"] is True and first.json()["email"] == "sam@gmail.com"
    assert client.get("/api/v1/me", headers={"Authorization": "Bearer " + squatter["access_token"]}).status_code == 401
    assert client.post("/api/v1/auth/login", json={"email": "sam@gmail.com", "password": "correct horse"}).status_code == 401
    assert client.post("/api/v1/auth/reset", json={"email": "sam@gmail.com", "password": "correct horse", "code": squatter["reset_code"]}).status_code == 400
    assert client.get("/api/v1/me", headers={"Authorization": "Bearer " + first.json()["access_token"]}).status_code == 200
    assert go(note()).json()["linked"] is False
    assert go(note(sub="g2")).status_code == 400  # a different Google person with that address

    # An address Google doesn't run can't take over a password account, but can make a new one.
    sign_up(client, "kim@example.com")
    assert go(note(sub="g3", email="kim@example.com")).status_code == 400
    assert go(note(sub="g4", email="lee@example.com")).json()["linked"] is False


def test_people_only_see_their_own_things(client) -> None:
    a, b = sign_up(client, "a@example.com"), sign_up(client, "b@example.com")
    job = client.post("/api/v1/search", json={"query": "Python"}).json()["results"][0]["job"]["id"]
    assert client.put(f"/api/v1/saved/{job}", json={"status": "applied"}, headers=a).status_code == 204
    assert client.get("/api/v1/saved", headers=a).json()[0]["status"] == "applied"
    assert client.get("/api/v1/saved", headers=b).json() == []
    s = client.post("/api/v1/searches", json={"query": "Python"}, headers=a).json()["id"]
    assert client.delete(f"/api/v1/searches/{s}", headers=b).status_code == 404
    assert client.get("/api/v1/searches", headers=a).json()[0]["new_count"] == 0


def test_resume_report_and_kit_are_private_and_deletable(client) -> None:
    from app.services.resume_service import ResumeService
    from tests.test_resume_analysis import RESUME

    client.app.state.resume_service = ResumeService(FakeEmbeddings())
    a, b = sign_up(client, "a@example.com"), sign_up(client, "b@example.com")
    assert client.get("/api/v1/resume/report", headers=a).json() is None
    assert client.put("/api/v1/resume", json={"filename": "r.pdf", "text": RESUME}, headers=a).status_code == 204
    report = client.get("/api/v1/resume/report", headers=a).json()
    assert len(report["jobs"]) == 2 and report["blocks"][0]["text"] == "Sam Lee"
    job = report["jobs"][0]["job"]["id"]
    kit = {"blocks": report["blocks"], "letter": "Hello", "note": "", "ideas": []}
    assert client.put(f"/api/v1/kits/{job}", json=kit, headers=a).status_code == 204
    assert client.get(f"/api/v1/kits/{job}", headers=a).json()["letter"] == "Hello"
    assert client.get(f"/api/v1/kits/{job}", headers=b).json() is None
    assert client.get("/api/v1/resume/report", headers=b).json() is None
    assert client.post(f"/api/v1/write/letter/{job}", json={"blocks": report["blocks"]}).status_code == 401
    assert client.delete("/api/v1/resume", headers=a).status_code == 204
    assert client.get("/api/v1/resume/report", headers=a).json() is None
    assert client.get(f"/api/v1/kits/{job}", headers=a).json() is None


def test_daily_refresh_adds_updates_closes_and_cannot_be_repeated(client) -> None:
    from app.core.config import get_settings
    from app.infrastructure.database import create_engine, create_session_factory
    from app.services.company_boards import refresh
    from tests import test_company_boards as t

    async def run(min_hours: float, boards: list) -> dict:
        engine = create_engine(get_settings().database_url)
        async with t.client() as c, create_session_factory(engine)() as s:
            out = await refresh(s, FakeEmbeddings(), min_hours, client=c, boards=boards)
        await engine.dispose()
        return out

    good, gone = [("greenhouse", "good", "G"), ("lever", "good", "L")], [("greenhouse", "missing", "G"), ("lever", "good", "L")]
    first = asyncio.run(run(20, good))
    assert first["added_or_changed"] == 2 and first["open_jobs"] == 4
    assert asyncio.run(run(20, good)) == {"skipped": "ran recently"}
    assert client.get("/api/v1/cron/refresh").json() == {"skipped": "ran recently"}
    again = asyncio.run(run(-1, gone))
    assert again["added_or_changed"] == 0 and again["open_jobs"] == 4  # an unreadable board closes nothing
    saved, t.LEVER[:] = list(t.LEVER), []
    try:
        assert asyncio.run(run(-1, good))["closed"] == 1
    finally:
        t.LEVER[:] = saved
    assert client.get("/api/v1/stats").json()["jobs"] == 3


def test_deleting_an_account_removes_everything(client) -> None:
    a = sign_up(client, "a@example.com")
    job = client.post("/api/v1/search", json={"query": "Python"}).json()["results"][0]["job"]["id"]
    client.put(f"/api/v1/saved/{job}", json={"status": "saved"}, headers=a)
    assert client.delete("/api/v1/me", headers=a).status_code == 204
    assert client.get("/api/v1/me", headers=a).status_code == 401
    assert client.post("/api/v1/auth/login", json={"email": "a@example.com", "password": "correct horse"}).status_code == 401
