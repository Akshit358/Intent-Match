"""API tests with startup patched to avoid real Postgres/Redis."""

from __future__ import annotations

from contextlib import contextmanager
from unittest.mock import AsyncMock, MagicMock, patch

from starlette.testclient import TestClient

from app.main import create_app


@contextmanager
def app_client() -> TestClient:
    async def fake_init_schema(engine, session_factory) -> None:
        return None

    fake_redis = MagicMock()
    fake_redis.aclose = AsyncMock()

    with (
        patch("app.main._init_schema", new=fake_init_schema),
        patch("app.main.Redis.from_url", return_value=fake_redis),
    ):
        app = create_app()
        with TestClient(app) as client:
            yield client


def test_health_ok() -> None:
    with app_client() as client:
        res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"


def test_root_payload() -> None:
    with app_client() as client:
        res = client.get("/service")
    assert res.status_code == 200
    assert "IntentMatch" in res.json().get("service", "")


def test_analyze_intent_validation_error() -> None:
    with app_client() as client:
        res = client.post(
            "/api/v1/matching/analyze-intent",
            json={"query": "short"},
        )
    assert res.status_code == 422
