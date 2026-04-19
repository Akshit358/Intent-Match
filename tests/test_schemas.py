"""Pydantic schema validation."""

import pytest
from pydantic import ValidationError

from app.schemas.matching import AnalyzeIntentRequest


def test_query_too_short_rejected() -> None:
    with pytest.raises(ValidationError) as exc:
        AnalyzeIntentRequest(query="short")
    assert "query" in str(exc.value)


def test_query_accepts_readme_example() -> None:
    body = AnalyzeIntentRequest(
        query=(
            "I’m a final-year CS student in Melbourne. I want a graduate software engineer role, "
            "Python and TypeScript, 2–3 days remote, junior/mid, avoid finance, interested in "
            "healthtech or SaaS, under 2 years experience."
        ),
        max_results=10,
    )
    assert body.max_results == 10


def test_max_results_bounds() -> None:
    with pytest.raises(ValidationError):
        AnalyzeIntentRequest(query="x" * 20, max_results=0)
