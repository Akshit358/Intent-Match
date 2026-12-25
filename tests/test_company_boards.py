from __future__ import annotations

import httpx
import pytest

from app.core.config import Settings, async_database_url
from app.services import company_boards as cb

BODY = "&lt;h3&gt;What you&#39;ll bring&lt;/h3&gt;&lt;ul&gt;&lt;li&gt;Python and SQL&lt;/li&gt;&lt;/ul&gt;" + "&lt;p&gt;" + "We build useful software. " * 12 + "&lt;/p&gt;"
GH = {"jobs": [
    {"id": 1, "title": "Software Engineer", "location": {"name": "London / Melbourne, Australia"}, "absolute_url": "https://x/1", "first_published": "2026-12-01T00:00:00Z", "content": BODY},
    {"id": 2, "title": "Software Engineer", "location": {"name": "Berlin"}, "absolute_url": "https://x/2", "content": BODY},
    {"id": 3, "title": "Sales Development Engineer", "location": {"name": "Sydney"}, "absolute_url": "https://x/3", "content": BODY},
]}
LEVER = [{"id": "a", "text": "Data Engineer", "hostedUrl": "https://y/a", "createdAt": 1764547200000, "categories": {"location": "Sydney, NSW"}, "workplaceType": "hybrid", "descriptionPlain": "x " * 150, "lists": [{"text": "Requirements", "content": "<li>AWS</li>"}]}]
ASHBY = {"jobs": [{"id": "z", "title": "Graduate Software Engineer", "location": "Remote, Australia", "isRemote": True, "jobUrl": "https://z/z", "publishedAt": "2026-12-02T01:02:03Z", "descriptionHtml": "<p>" + "Hello there. " * 30 + "</p>"}, {"id": "q", "title": "Software Engineer", "location": "Sydney", "isListed": False, "jobUrl": "https://z/q", "descriptionHtml": "x" * 300}]}


def client() -> httpx.AsyncClient:
    def handle(r: httpx.Request) -> httpx.Response:
        for key, data in (("greenhouse", GH), ("lever", LEVER), ("ashby", ASHBY)):
            if key in r.url.host and "good" in r.url.path:
                return httpx.Response(200, json=data)
        return httpx.Response(200, text="<html>") if "odd" in r.url.path else httpx.Response(404)

    return httpx.AsyncClient(transport=httpx.MockTransport(handle))


@pytest.mark.asyncio
async def test_each_board_type_is_read_and_filtered() -> None:
    async with client() as c:
        g, l, a = [await cb.read_board(c, k, "good", "Co") for k in ("greenhouse", "lever", "ashby")]
        assert await cb.read_board(c, "lever", "missing", "Co") is None
        assert await cb.read_board(c, "lever", "odd", "Co") is None
    assert [(x["source_id"], x["location"]) for x in g] == [("1", "Melbourne, Australia")]
    assert "What you'll bring\n\nPython and SQL" in g[0]["description"]
    assert l[0]["mode"] == "hybrid" and "Requirements:\n\nAWS" in l[0]["description"]
    assert [x["source_id"] for x in a] == ["z"] and a[0]["mode"] == "remote"


def test_host_database_address_is_converted() -> None:
    url = "postgres://postgres.ref:pw@aws-0-x.pooler.supabase.com:6543/postgres?sslmode=require&supa=base-pooler.x"
    assert async_database_url(url) == "postgresql+asyncpg://postgres.ref:pw@aws-0-x.pooler.supabase.com:6543/postgres"


def test_hosted_settings_need_no_secret_typed_by_hand(monkeypatch) -> None:
    monkeypatch.setenv("VERCEL", "1")
    s = Settings(postgres_url="postgres://u:p@h/db", supabase_jwt_secret="root", _env_file=None)
    assert s.app_env == "production" and len(s.jwt_secret) == 64 and "root" not in s.jwt_secret
    assert s.serverless and not s.auto_create_schema and s.redis_url == ""
    assert s.jwt_secret != Settings(postgres_url="postgres://u:p@h/db", supabase_jwt_secret="other", _env_file=None).jwt_secret


def test_sector_comes_from_the_company_not_stray_words() -> None:
    from app.services.company_boards import BOARDS, SECTORS, sectors

    assert sectors("Airwallex", "We hire builders with founder-level energy. Private medical cover.") == ["finance"]
    assert sectors("Q-CTRL", "You will work with the military.") == ["defence"]
    assert sectors("Vercel", "energy") == []
    assert {c for names in SECTORS.values() for c in names} <= {b[2] for b in BOARDS}


async def test_adzuna_only_keeps_early_career_software() -> None:
    from app.services.company_boards import early_career

    def ad(i, title, text="Great team."):
        return {"id": i, "title": title, "company": {"display_name": "Co"}, "location": {"display_name": "Melbourne"}, "description": text, "created": "2026-12-20T01:00:00Z", "redirect_url": "https://a/1"}

    ads = [ad(1, "Graduate Software Engineer"), ad(2, "Senior Software Developer"), ad(3, "Junior Sales Developer"), ad(4, "Junior Web Developer"), ad(5, "Graduate Nurse")]
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={"results": ads}))) as c:
        assert [a["source_id"] for a in await early_career(c, ("i", "k"))] == ["1", "4"]
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(429))) as c:
        assert await early_career(c, ("i", "k")) is None
