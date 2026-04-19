"""Structured intent extracted from natural language."""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class IntentExtracted(BaseModel):
    """Normalized intent aligned with README example queries."""

    experience_band: Optional[str] = Field(
        default=None,
        description="Coarse seniority, e.g. intern | junior | mid | senior.",
        examples=["junior"],
    )
    experience_years_max: Optional[int] = Field(
        default=None,
        ge=0,
        le=50,
        description="Maximum years of experience the user is comfortable with (inclusive cap).",
        examples=[2],
    )
    tech_stack: list[str] = Field(
        default_factory=list,
        description="Technologies explicitly mentioned or inferred.",
        examples=[["Python", "TypeScript"]],
    )
    location_preferences: list[str] = Field(
        default_factory=list,
        description="Cities/regions such as Melbourne or Sydney.",
        examples=[["Melbourne"]],
    )
    remote_preference: Optional[str] = Field(
        default=None,
        description="remote | hybrid | onsite | flexible",
        examples=["hybrid"],
    )
    remote_days_per_week: Optional[float] = Field(
        default=None,
        ge=0,
        le=5,
        description="If specified, approximate WFH days per week (e.g. 2–3 days remote).",
        examples=[2.5],
    )
    industries: list[str] = Field(
        default_factory=list,
        description="Target industries (healthtech, SaaS, fintech, ...).",
        examples=[["healthtech", "SaaS"]],
    )
    deal_breakers: list[str] = Field(
        default_factory=list,
        description="Negative signals such as 'finance' when user wants to avoid it.",
        examples=[["finance"]],
    )
    summary: str = Field(
        default="",
        description="Short canonical summary used for embedding and debugging.",
        examples=[
            "Graduate software engineer in Melbourne; Python/TypeScript; hybrid remote; "
            "healthtech/SaaS; avoid finance; <=2 years experience.",
        ],
    )
