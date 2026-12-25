"""Job ORM model with pgvector embedding column."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Optional

from pgvector.sqlalchemy import Vector
from sqlalchemy import JSON, Boolean, Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.infrastructure.database import Base


class Job(Base):
    """Job listing with semantic embedding and filterable metadata."""

    __tablename__ = "jobs"
    __table_args__ = (UniqueConstraint("source", "source_id", name="uq_jobs_source"),)

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    title: Mapped[str] = mapped_column(String(256), nullable=False, index=True)
    company: Mapped[str] = mapped_column(String(256), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    location: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    experience_years_max: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    remote_policy: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        default="onsite",
        doc="e.g. onsite | hybrid | remote",
    )
    industry: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    tech_stack: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        doc="Comma-separated technologies for hybrid keyword matching.",
    )
    # Where the ad came from, so repeat imports update instead of duplicating.
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="manual")
    source_id: Mapped[str] = mapped_column(
        String(128), nullable=False, default=lambda: uuid.uuid4().hex
    )
    url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    posted_on: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    posted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    salary: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    # Facts read from the ad text at import time (app/domain/text_analysis.py).
    city: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    level: Mapped[str] = mapped_column(String(16), nullable=False, default="mid")
    industries: Mapped[str] = mapped_column(Text, nullable=False, default="")
    citizens_only: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true", doc="False once the ad is taken down."
    )
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, default="", server_default="")
    needs: Mapped[list] = mapped_column(
        JSON, nullable=False, default=list, doc="Skills asked for: [{any: [...], kind: must|do|nice|other}]"
    )
    requirements: Mapped[list["JobRequirement"]] = relationship(
        order_by="JobRequirement.position", cascade="all, delete-orphan", lazy="raise"
    )
    embedding: Mapped[list[float]] = mapped_column(Vector(384), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    # HNSW index for cosine similarity is created in `init_db()` (see app/main.py)
    # to avoid dialect edge cases across SQLAlchemy/pgvector versions.


class JobRequirement(Base):
    """One thing an ad asks for, embedded so resume lines can be compared with it."""

    __tablename__ = "job_requirements"

    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), primary_key=True)
    position: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(8), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[list[float]] = mapped_column(Vector(384), nullable=False)


class FeedState(Base):
    """One row that says when the job refresh last ran, so it can't be run over and over."""

    __tablename__ = "feed_state"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    summary: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
