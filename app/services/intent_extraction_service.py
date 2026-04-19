"""Extract structured intent via regex, lexicons, and semantic label scoring."""

from __future__ import annotations

import re
from typing import Final, Optional, Tuple

from app.schemas.intent import IntentExtracted
from app.services.embedding_service import EmbeddingService

_EXPERIENCE_PATTERNS: Final[list[tuple[re.Pattern[str], str]]] = [
    (re.compile(r"\b(intern|internship)\b", re.I), "intern"),
    (re.compile(r"\b(graduate|grad)\s+(software\s+)?engineer\b", re.I), "junior"),
    (re.compile(r"\b(junior|jr)\b", re.I), "junior"),
    (re.compile(r"\b(mid|intermediate)\b", re.I), "mid"),
    (re.compile(r"\b(senior|lead|staff)\b", re.I), "senior"),
]

_YEAR_PATTERN: Final[re.Pattern[str]] = re.compile(
    r"(?:under|less than|max(?:imum)?|at most|<)\s*(\d+)\s*(?:years?|yrs?)\b",
    re.I,
)
_RANGE_YEAR_PATTERN: Final[re.Pattern[str]] = re.compile(
    r"(\d+)\s*[-–]\s*(\d+)\s*(?:days?)\s+(?:remote|wfh|work from home)\b",
    re.I,
)

_LOCATION_KEYWORDS: Final[dict[str, str]] = {
    "melbourne": "Melbourne",
    "sydney": "Sydney",
    "brisbane": "Brisbane",
    "perth": "Perth",
    "adelaide": "Adelaide",
}

_REMOTE_KEYWORDS: Final[list[tuple[re.Pattern[str], str]]] = [
    (re.compile(r"\bfully\s+remote\b", re.I), "remote"),
    (re.compile(r"\bremote\b", re.I), "remote"),
    (re.compile(r"\bhybrid\b", re.I), "hybrid"),
    (re.compile(r"\bonsite|on-site|office\b", re.I), "onsite"),
]

_TECH_DISPLAY: Final[dict[str, str]] = {
    "python": "Python",
    "typescript": "TypeScript",
    "javascript": "JavaScript",
    "java": "Java",
    "go": "Go",
    "golang": "Go",
    "rust": "Rust",
    "c#": "C#",
    "csharp": "C#",
    "ruby": "Ruby",
    "kotlin": "Kotlin",
    "swift": "Swift",
    "react": "React",
    "node": "Node.js",
    "nodejs": "Node.js",
    "django": "Django",
    "fastapi": "FastAPI",
    "flask": "Flask",
    "spring": "Spring",
    "kubernetes": "Kubernetes",
    "docker": "Docker",
    "aws": "AWS",
    "azure": "Azure",
    "gcp": "GCP",
    "postgres": "PostgreSQL",
    "postgresql": "PostgreSQL",
    "redis": "Redis",
    "graphql": "GraphQL",
    "sql": "SQL",
}

_TECH_LEXICON: Final[list[str]] = [
    "python",
    "typescript",
    "javascript",
    "java",
    "go",
    "golang",
    "rust",
    "c#",
    "csharp",
    "ruby",
    "kotlin",
    "swift",
    "react",
    "node",
    "nodejs",
    "django",
    "fastapi",
    "flask",
    "spring",
    "kubernetes",
    "docker",
    "aws",
    "azure",
    "gcp",
    "postgres",
    "postgresql",
    "redis",
    "graphql",
    "sql",
]

_INDUSTRY_KEYWORDS: Final[dict[str, str]] = {
    "healthtech": "healthtech",
    "health tech": "healthtech",
    "saas": "SaaS",
    "fintech": "fintech",
    "finance": "finance",
    "e-commerce": "e-commerce",
    "ecommerce": "e-commerce",
}

_DEALBREAKER_PATTERN: Final[re.Pattern[str]] = re.compile(
    r"(?:avoid|no|not)\s+([a-z][a-z\s]+?)(?:\.|,|$)",
    re.I,
)


class IntentExtractionService:
    """Hybrid extractor: fast rules plus embedding-based label alignment."""

    _EXPERIENCE_LABELS: Final[list[str]] = ["intern", "junior", "mid", "senior"]
    _REMOTE_LABELS: Final[list[str]] = ["remote", "hybrid", "onsite", "flexible"]

    def __init__(self, embedding_service: EmbeddingService) -> None:
        self._embeddings = embedding_service

    async def extract(self, text: str) -> IntentExtracted:
        lowered = text.lower()
        experience_band = self._match_experience_band(lowered)
        experience_years_max = self._match_years_max(lowered)
        locations = self._locations(lowered)
        remote_pref, remote_days = self._remote(lowered)
        tech = self._tech_hits(lowered)
        industries = self._industries(lowered)
        deal_breakers = self._dealbreakers(lowered)

        if experience_band is None:
            experience_band = await self._semantic_best_label(text, self._EXPERIENCE_LABELS)

        if remote_pref is None:
            remote_pref = await self._semantic_best_label(text, self._REMOTE_LABELS)

        summary = self._build_summary(
            experience_band,
            experience_years_max,
            tech,
            locations,
            remote_pref,
            remote_days,
            industries,
            deal_breakers,
        )

        return IntentExtracted(
            experience_band=experience_band,
            experience_years_max=experience_years_max,
            tech_stack=sorted(set(tech)),
            location_preferences=sorted(set(locations)),
            remote_preference=remote_pref,
            remote_days_per_week=remote_days,
            industries=sorted(set(industries)),
            deal_breakers=sorted(set(deal_breakers)),
            summary=summary,
        )

    def _match_experience_band(self, lowered: str) -> Optional[str]:
        for pattern, label in _EXPERIENCE_PATTERNS:
            if pattern.search(lowered):
                return label
        return None

    def _match_years_max(self, lowered: str) -> Optional[int]:
        m = _YEAR_PATTERN.search(lowered)
        if m:
            return int(m.group(1))
        return None

    def _locations(self, lowered: str) -> list[str]:
        found: list[str] = []
        for key, canon in _LOCATION_KEYWORDS.items():
            if key in lowered:
                found.append(canon)
        return found

    def _remote(self, lowered: str) -> Tuple[Optional[str], Optional[float]]:
        for pattern, label in _REMOTE_KEYWORDS:
            if pattern.search(lowered):
                m2 = _RANGE_YEAR_PATTERN.search(lowered)
                days: Optional[float] = None
                if m2:
                    a, b = int(m2.group(1)), int(m2.group(2))
                    days = (a + b) / 2.0
                return label, days
        m2 = _RANGE_YEAR_PATTERN.search(lowered)
        if m2:
            a, b = int(m2.group(1)), int(m2.group(2))
            return "hybrid", (a + b) / 2.0
        return None, None

    def _tech_hits(self, lowered: str) -> list[str]:
        hits: list[str] = []
        for tech in _TECH_LEXICON:
            if tech in lowered:
                hits.append(_TECH_DISPLAY.get(tech, tech.title()))
        return hits

    def _industries(self, lowered: str) -> list[str]:
        found: list[str] = []
        for key, canon in _INDUSTRY_KEYWORDS.items():
            if key in lowered:
                found.append(canon)
        return found

    def _dealbreakers(self, lowered: str) -> list[str]:
        out: list[str] = []
        for m in _DEALBREAKER_PATTERN.finditer(lowered):
            token = m.group(1).strip()
            if len(token) >= 3:
                out.append(token)
        if "avoid finance" in lowered or "no finance" in lowered:
            out.append("finance")
        return out

    async def _semantic_best_label(self, text: str, labels: list[str]) -> Optional[str]:
        """Pick the closest label by cosine similarity in embedding space."""

        if not text.strip():
            return None
        text_emb = await self._embeddings.embed_text(text)
        label_embs = await self._embeddings.embed_batch(labels)
        best_idx = 0
        best_score = -1.0
        for i, le in enumerate(label_embs):
            score = self._embeddings.cosine_similarity(text_emb, le)
            if score > best_score:
                best_score = score
                best_idx = i
        if best_score < 0.25:
            return None
        return labels[best_idx]

    def _build_summary(
        self,
        band: Optional[str],
        years_max: Optional[int],
        tech: list[str],
        locs: list[str],
        remote: Optional[str],
        remote_days: Optional[float],
        industries: list[str],
        deal_breakers: list[str],
    ) -> str:
        parts: list[str] = []
        if band:
            parts.append(f"Seniority: {band}")
        if years_max is not None:
            parts.append(f"<= {years_max} years experience")
        if tech:
            parts.append("Stack: " + ", ".join(tech))
        if locs:
            parts.append("Locations: " + ", ".join(locs))
        if remote:
            rd = f"; ~{remote_days:.1f} WFH days/week" if remote_days is not None else ""
            parts.append(f"Work mode: {remote}{rd}")
        if industries:
            parts.append("Industries: " + ", ".join(industries))
        if deal_breakers:
            parts.append("Avoid: " + ", ".join(deal_breakers))
        return "; ".join(parts) if parts else "General software engineering intent."
