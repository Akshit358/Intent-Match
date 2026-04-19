"""Job ORM model with pgvector embedding column."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Optional

from pgvector.sqlalchemy import Vector
from sqlalchemy import DateTime, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.database import Base


class Job(Base):
    """Job listing with semantic embedding and filterable metadata."""

    __tablename__ = "jobs"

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
    embedding: Mapped[list[float]] = mapped_column(Vector(384), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    # HNSW index for cosine similarity is created in `init_db()` (see app/main.py)
    # to avoid dialect edge cases across SQLAlchemy/pgvector versions.
