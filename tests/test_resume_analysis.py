from __future__ import annotations

from datetime import date

import pytest

from app.domain import resume_analysis as ra

RESUME = """Sam Lee
Melbourne • 0400 000 000 • sam@example.com
github.com/samlee • linkedin.com/in/samlee
Profile
Developer who builds Python web services and small, careful front ends for real customers every
day.
Technical skills
Languages: Python, TypeScript, Rust
Data: PostgreSQL
Experience
Software Developer\tJan 2025 – Present
Acme Pty Ltd, Melbourne
• Built a FastAPI service used by 300 staff to book rooms and
equipment
• Helped with testing
Junior Developer\tMar 2024 – Jan 2025
Other Co
• Fixed TypeScript bugs
Education
Bachelor of IT, Example University\t2023
"""
TODAY = date(2026, 1, 15)
AD = """About us
We love dogs and offer free lunch.
What you'll do
Build and run web services for thousands of customers
What you'll bring
Strong SQL and Python
Experience with Java, Kotlin or Go
Great communication skills
Nice to have
Kubernetes in production
Benefits
Gym membership and a yearly bonus
"""


@pytest.fixture()
def blocks():
    return ra.parse_resume(RESUME)


def test_reads_structure_and_joins_wrapped_lines(blocks) -> None:
    kinds = [b["type"] for b in blocks]
    assert kinds[:3] == ["name", "contact", "contact"] and kinds.count("head") == 2 and kinds.count("bullet") == 3
    assert any(b["text"].endswith("rooms and equipment") for b in blocks)
    assert next(b for b in blocks if b["type"] == "head")["right"] == "Jan 2025 – Present"


def test_profile_counts_overlap_once_and_spots_unproven_skills(blocks) -> None:
    who = ra.profile(blocks, TODAY)
    assert who["years"] == 1.9 and who["level"] == "junior"
    assert "Rust" in who["listed_only"] and "FastAPI" in who["proven"]
    assert ra.profile(blocks, TODAY, "mid")["level"] == "mid"


def test_ad_requirements_skip_perks_and_soft_skills() -> None:
    asks = {r["text"]: r["kind"] for r in ra.requirements(AD)}
    assert asks["Strong SQL and Python"] == "must" and asks["Kubernetes in production"] == "nice"
    assert not any("lunch" in t or "Gym" in t or "communication" in t for t in asks)
    needs = ra.tech_needs("Developer", AD)
    assert {"any": ["Java", "Go", "Kotlin"], "kind": "must"} in needs


def job(**over) -> dict:
    return {"level": "junior", "citizens_only": False, "needs": ra.tech_needs("Developer", AD), "requirements": ra.requirements(AD), **over}


def match(blocks, sim: float = 0.3, **over) -> dict:
    lines, j = ra.evidence_blocks(blocks), job(**over)
    return ra.match_job(j, ra.profile(blocks, TODAY), lines, [[sim] * len(lines) for _ in j["requirements"]])


def test_match_says_what_is_missing_and_what_to_add(blocks) -> None:
    m = match(blocks)
    assert {"want": "SQL", "have": "PostgreSQL"} in m["words"]
    assert [n["any"][0] for n in m["missing"]] == ["Kubernetes", "Java"]
    assert m["could"] >= m["fit"]


def test_level_and_evidence_move_the_score(blocks) -> None:
    assert match(blocks)["fit"] > match(blocks, level="senior")["fit"]
    assert match(blocks, sim=0.6)["fit"] > match(blocks, sim=0.1)["fit"]


def test_thin_ad_is_not_a_perfect_match(blocks) -> None:
    m = match(blocks, needs=[{"any": ["Python"], "kind": "must"}], requirements=[])
    assert m["rough"] and m["fit"] < 0.75


def test_visa_holders_are_warned_off_citizen_only_jobs() -> None:
    b = ra.parse_resume(RESUME.replace("Melbourne •", "Graduate visa •", 1))
    assert match(b, citizens_only=True)["verdict"] == "blocked"


def test_check_points_at_the_weak_lines(blocks) -> None:
    c = ra.check_resume(blocks, ra.profile(blocks, TODAY))
    items = {i["name"]: i for i in c["items"]}
    assert items["Strong wording"]["lines"] == ["Helped with testing"]
    assert c["score"] == sum(i["got"] for i in c["items"]) <= 100


def test_contact_details_are_not_sent_to_the_model(blocks) -> None:
    text = ra.resume_brief(blocks)
    assert "0400" not in text and "sam@" not in text and "Sam Lee" in text
