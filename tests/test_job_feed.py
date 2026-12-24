from __future__ import annotations

import httpx
import pytest

from app.services.job_feed import enrich, fetch_adzuna

ITEM = {"id": "9", "title": "Junior <strong>Python</strong> Developer", "description": "Hybrid role, two days in the office.", "company": {"display_name": "Acme"}, "location": {"display_name": "Richmond, Melbourne", "area": ["Australia", "Victoria", "Melbourne"]}, "redirect_url": "https://example.com/9", "created": "2026-12-01T00:00:00Z", "salary_min": 80000, "salary_max": 95000, "salary_is_predicted": "0"}


@pytest.mark.asyncio
async def test_adzuna_ad_becomes_a_row() -> None:
    transport = httpx.MockTransport(lambda r: httpx.Response(200, json={"results": [ITEM]}))
    async with httpx.AsyncClient(transport=transport) as client:
        row = enrich((await fetch_adzuna(client, "id", "key", "python"))[0])
    assert (row["title"], row["city"], row["level"], row["remote_policy"]) == ("Junior Python Developer", "Melbourne", "junior", "hybrid")
    assert row["salary"] == "$80,000 – $95,000" and row["tech_stack"] == "Python"


@pytest.mark.asyncio
async def test_adzuna_error_never_leaks_the_key() -> None:
    transport = httpx.MockTransport(lambda r: httpx.Response(401))
    async with httpx.AsyncClient(transport=transport) as client:
        with pytest.raises(RuntimeError) as e:
            await fetch_adzuna(client, "id", "secret-key", "python")
    assert "secret-key" not in str(e.value)
