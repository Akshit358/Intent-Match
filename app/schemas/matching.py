"""Request/response models for job matching."""

from __future__ import annotations

import uuid
from typing import Any, Optional

from pydantic import BaseModel, Field

from app.schemas.intent import IntentExtracted


class AnalyzeIntentRequest(BaseModel):
    """User intent and optional hints (see README example)."""

    query: str = Field(
        ...,
        min_length=8,
        max_length=8000,
        description="Natural language career intent.",
        examples=[
            "I’m a final-year CS student in Melbourne. I want a graduate software engineer role, "
            "Python and TypeScript, 2–3 days remote, junior/mid, avoid finance, interested in "
            "healthtech or SaaS, under 2 years experience.",
        ],
    )
    max_results: int = Field(
        default=10,
        ge=1,
        le=25,
        description="Maximum jobs to return (top-N heap size).",
    )
    prefer_remote: Optional[bool] = Field(
        default=None,
        description="Optional override when the text is ambiguous.",
    )


class MatchExplanation(BaseModel):
    """Human-readable rationale for a match."""

    semantic_reason: str = Field(
        ...,
        description="Why vector similarity ranked this role highly.",
    )
    keyword_hits: list[str] = Field(
        default_factory=list,
        description="Technologies or phrases overlapping between intent and job.",
    )
    filters_applied: list[str] = Field(
        default_factory=list,
        description="Metadata filters that were respected.",
    )


class JobMatch(BaseModel):
    """Single ranked job with scores and explanation."""

    job_id: uuid.UUID
    title: str
    company: str
    location: str
    remote_policy: str
    industry: Optional[str]
    tech_stack: list[str]
    similarity: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Cosine similarity in [0,1] after conversion from distance.",
    )
    hybrid_score: float = Field(
        ...,
        description="Combined semantic + keyword score used for final ordering.",
    )
    rank: int = Field(..., ge=1)
    explanation: MatchExplanation


class AnalyzeIntentResponse(BaseModel):
    """Full API payload: structured intent + ranked jobs."""

    intent: IntentExtracted
    matches: list[JobMatch]
    cache_hit: bool = Field(
        default=False,
        description="True if results were served from Redis.",
    )
    model_info: dict[str, Any] = Field(
        default_factory=dict,
        description="Embedding model metadata for transparency.",
    )
