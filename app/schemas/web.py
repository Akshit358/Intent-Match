"""Request and response models used by the website."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Literal, Optional

from pydantic import BaseModel, EmailStr, Field

Status = Literal["saved", "applied", "interview", "offer", "rejected"]


class Credentials(BaseModel):
    email: EmailStr
    # bcrypt only reads 72 bytes, so longer passwords are refused, not cut short.
    password: str = Field(min_length=10, max_length=72)


class ResetIn(Credentials):
    """`password` is the new one."""

    code: str = Field(min_length=1, max_length=60)


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    email: str


class GoogleIn(BaseModel):
    """The signed note Google's button hands the page."""

    credential: str = Field(min_length=20, max_length=4096)


class GoogleToken(Token):
    linked: bool = Field(default=False, description="True when this replaced an older password.")


class NewAccount(Token):
    """The reset code is shown once. Only its hash is kept."""

    reset_code: str


class JobOut(BaseModel):
    id: uuid.UUID
    title: str
    company: str
    location: str
    city: Optional[str]
    mode: str
    level: str
    years: Optional[int] = None
    tech: list[str]
    industries: list[str]
    citizens_only: bool
    posted: Optional[date]
    posted_at: Optional[datetime] = None
    salary: Optional[str]
    url: Optional[str]
    source: str
    snippet: str
    open: bool = True


class SearchIn(BaseModel):
    query: str = Field(min_length=3, max_length=2000)
    hide_citizens_only: bool = False
    include_unstated: bool = Field(default=False, description="Also show ads that give no level.")
    posted_within_days: Optional[int] = Field(default=None, ge=1, le=365)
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
    unstated: int = Field(default=0, description="Matches that fit except that the ad gives no level.")
    ages: dict[int, int] = Field(default_factory=dict, description="Matches posted in the last N days.")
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


class ResumeIn(BaseModel):
    filename: str = Field(max_length=200)
    text: str = Field(min_length=80, max_length=40_000)


class Block(BaseModel):
    id: str = Field(max_length=12)
    type: Literal["name", "contact", "section", "head", "sub", "bullet", "text"]
    section: str = Field(max_length=20)
    text: str = Field(max_length=2000)
    right: str = Field(default="", max_length=200)


class WriteIn(BaseModel):
    blocks: list[Block] = Field(min_length=1, max_length=250)


class LetterIn(WriteIn):
    note: str = Field(default="", max_length=1000)


class KitIn(BaseModel):
    blocks: list[Block] = Field(max_length=250)
    letter: str = Field(default="", max_length=8000)
    note: str = Field(default="", max_length=1000)
    ideas: list[dict] = Field(default_factory=list, max_length=60)
