"""Resume rewrites and cover letters, written by Claude through the Anthropic API."""

from __future__ import annotations

import json
import re
from typing import Any

import httpx

from app.core.config import Settings
from app.domain import resume_analysis as ra

URL = "https://api.anthropic.com/v1/messages"


class WriterUnavailable(RuntimeError):
    pass


class WriterService:
    def __init__(self, settings: Settings, client: httpx.AsyncClient | None = None) -> None:
        self._settings = settings
        self._client = client or httpx.AsyncClient(timeout=90)

    async def _ask(self, prompt: str) -> str:
        if not self._settings.anthropic_api_key:
            raise WriterUnavailable("Writing help isn't switched on for this server")
        try:
            res = await self._client.post(
                URL,
                headers={"x-api-key": self._settings.anthropic_api_key, "anthropic-version": "2023-06-01"},
                json={"model": self._settings.writer_model, "max_tokens": 2500, "messages": [{"role": "user", "content": prompt}]},
            )
        except httpx.HTTPError:
            raise WriterUnavailable("Writing help can't be reached right now") from None
        if res.status_code != 200:
            raise WriterUnavailable(f"Writing help answered {res.status_code}")
        return "".join(c.get("text", "") for c in res.json()["content"])

    @staticmethod
    def _fill(kind: str, job: dict[str, Any], blocks: list[dict], note: str = "") -> str:
        values = {"JOB": ra.job_brief(job), "RESUME": ra.resume_brief(blocks), "NOTE": note}
        return re.sub(r"\{\{(JOB|RESUME|NOTE)\}\}", lambda m: values[m[1]], ra.PROMPTS[kind])

    async def tailor(self, job: dict[str, Any], blocks: list[dict]) -> list[dict[str, str]]:
        raw = await self._ask(self._fill("tailor", job, blocks))
        try:
            data = json.loads(raw[raw.index("{") : raw.rindex("}") + 1])
            return [{"id": str(c["id"]), "text": str(c["text"]), "why": str(c.get("why", ""))} for c in data["changes"]]
        except (ValueError, KeyError, TypeError):
            raise WriterUnavailable("The suggestions came back unreadable. Please try again.") from None

    async def letter(self, job: dict[str, Any], blocks: list[dict], note: str) -> str:
        return (await self._ask(self._fill("letter", job, blocks, note))).strip()
