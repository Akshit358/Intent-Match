"""Query understanding, ad reading and ranking rules."""

from __future__ import annotations

import pytest

from app.domain import text_analysis as ta


def job(**over) -> dict:
    base = dict(title="Software Engineer", city="Melbourne", mode="hybrid", level="mid", tech=["Python"], industries=["energy"], citizens_only=False)
    return {**base, **over}


def test_parse_separates_wants_from_avoids() -> None:
    w = ta.parse_query("Graduate Python job in Melbourne, some days remote, renewable energy, no defence")
    assert (w["levels"], w["tech"], w["cities"], w["mode"]) == (["graduate", "junior"], ["Python"], ["Melbourne"], "hybrid")
    assert w["industries"] == ["energy"] and w["avoid_industries"] == ["defence"]


def test_visa_hides_citizen_only_jobs() -> None:
    assert ta.parse_query("junior dev, I'm on a visa")["hide_citizens_only"]
    assert not ta.parse_query("junior dev")["hide_citizens_only"]


@pytest.mark.parametrize("text,expected", [("JavaScript only", ["JavaScript"]), ("a good place to go", []), ("Java, Go and Rust", ["Java", "Go", "Rust"])])
def test_tech_uses_whole_words(text: str, expected: list[str]) -> None:
    assert ta.find_tech(text) == expected


@pytest.mark.parametrize("text,expected", [
    ("Applicants must be Australian citizens", True),
    ("Eligible for a Baseline Security Clearance", True),
    ("Australian citizen or permanent resident", False),
    ("Valid work rights for Australia", False),
])
def test_citizens_only(text: str, expected: bool) -> None:
    assert ta.citizens_only(text) is expected


def test_level_prefers_title_then_years() -> None:
    assert ta.job_level("Senior Engineer", "1 year of experience") == "senior"
    assert ta.job_level("Engineer", "At least 2 years of experience") == "junior"
    assert ta.job_level("Engineer", "Founded 12 years ago") == "mid"


def test_hard_rules() -> None:
    w = ta.parse_query("Python in Melbourne, no defence")
    assert not ta.is_excluded(job(), w)
    assert ta.is_excluded(job(city="Sydney"), w)
    assert not ta.is_excluded(job(city="Sydney", mode="remote"), w)
    assert ta.is_excluded(job(industries=["defence"]), w)


def test_better_fit_scores_higher_and_unasked_things_do_not_count() -> None:
    w = ta.parse_query("graduate Python")
    assert ta.score_job(job(level="graduate"), w, 0.4)["score"] > ta.score_job(job(level="senior"), w, 0.4)["score"]
    assert set(ta.score_job(job(), w, 0.4)["parts"]) == {"meaning", "skills", "level"}


def test_early_career_words_cover_graduate_and_junior() -> None:
    for q in ("Entry level software engineer job", "junior developer", "graduate role"):
        assert ta.parse_query(q)["levels"] == ["graduate", "junior"]
    assert ta.parse_query("junior developer, no graduate programs")["levels"] == ["junior"]
    assert ta.parse_query("senior engineer")["levels"] == ["senior"]
