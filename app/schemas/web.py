"""Request and response models used by the website."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Literal, Optional

from pydantic import BaseModel, EmailStr, Field

Status = Literal["saved", "applied", "interview", "offer", "rejected"]


class Credentials(BaseModel):
    email: EmailStr
    # bcrypt only reads 72 bytes, so longer passwords are refused, not cut short.
    password: str = Field(min_length=10, max_length=72)


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    email: str


class JobOut(BaseModel):
    id: uuid.UUID
    title: str
    company: str
    location: str
    city: Optional[str]
    mode: str
    level: str
    tech: list[str]
    industries: list[str]
    citizens_only: bool
    posted: Optional[date]
    salary: Optional[str]
    url: Optional[str]
    source: str
    snippet: str


class SearchIn(BaseModel):
    query: str = Field(min_length=3, max_length=2000)
    hide_citizens_only: bool = False
    limit: int = Field(default=20, ge=1, le=50)


class SearchHit(BaseModel):
    job: JobOut
    score: float
    parts: dict[str, float]
    good: list[str]
    check: list[str]


class SearchOut(BaseModel):
    understood: dict
    total: int
    results: list[SearchHit]


class SavedOut(BaseModel):
    job: JobOut
    status: Status


class StatusIn(BaseModel):
    status: Status = "saved"


class SavedSearchIn(BaseModel):
    query: str = Field(min_length=3, max_length=2000)


class SavedSearchOut(BaseModel):
    id: uuid.UUID
    query: str
    new_count: int
