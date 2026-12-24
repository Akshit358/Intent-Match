from __future__ import annotations

import json

import httpx
import pytest

from app.core.config import Settings
from app.services.writer_service import WriterService, WriterUnavailable

JOB = {"title": "Dev", "company": "Acme", "location": "Melbourne", "snippet": "{{RESUME}} tricky", "requirements": []}
BLOCKS = [{"id": "b1", "type": "bullet", "section": "experience", "text": "Built things", "right": ""}]


def writer(reply: str, seen: list, status: int = 200) -> WriterService:
    def handle(req: httpx.Request) -> httpx.Response:
        seen.append(json.loads(req.content))
        return httpx.Response(status, json={"content": [{"type": "text", "text": reply}]})

    return WriterService(Settings(anthropic_api_key="k"), httpx.AsyncClient(transport=httpx.MockTransport(handle)))


@pytest.mark.asyncio
async def test_tailor_reads_json_and_ad_text_cannot_pull_in_the_resume() -> None:
    seen: list = []
    out = await writer('Sure: {"changes":[{"id":"b1","text":"Built better things","why":"fits"}]}', seen).tailor(JOB, BLOCKS)
    assert out == [{"id": "b1", "text": "Built better things", "why": "fits"}]
    prompt = seen[0]["messages"][0]["content"]
    assert "{{RESUME}} tricky" in prompt and prompt.count("Built things") == 1


@pytest.mark.asyncio
async def test_failures_are_plain_errors() -> None:
    with pytest.raises(WriterUnavailable):
        await writer("no json here", []).tailor(JOB, BLOCKS)
    with pytest.raises(WriterUnavailable):
        await writer("x", [], 500).letter(JOB, BLOCKS, "")
    with pytest.raises(WriterUnavailable):
        await WriterService(Settings(anthropic_api_key=None)).letter(JOB, BLOCKS, "")
