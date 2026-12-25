"""Async SQLAlchemy engine, session factory, and declarative base.

Alembic migration workflow (run from project root with venv activated):

    alembic revision --autogenerate -m "init jobs and pgvector"
    alembic upgrade head

Ensure PostgreSQL has the pgvector extension enabled before upgrading:

    CREATE EXTENSION IF NOT EXISTS vector;

For local development without Alembic, `app.main` may call `create_all` when `APP_ENV=local`.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import uuid4

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.pool import NullPool


class Base(DeclarativeBase):
    """Declarative base for ORM models."""


def create_engine(database_url: str, *, pooled_by_host: bool = False) -> AsyncEngine:
    """Create async engine with sane pool defaults for API workloads.

    `pooled_by_host` is for a transaction pooler such as Supabase's: it already
    shares connections, and it can't keep prepared statements between queries.
    """

    if pooled_by_host:
        return create_async_engine(
            database_url,
            poolclass=NullPool,
            connect_args={
                "ssl": "require",
                "statement_cache_size": 0,
                "prepared_statement_cache_size": 0,
                "prepared_statement_name_func": lambda: f"__im_{uuid4()}__",
            },
        )

    return create_async_engine(
        database_url,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=10,
    )


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)


@asynccontextmanager
async def session_scope(
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[AsyncSession]:
    """Provide a transactional scope around a series of operations."""

    session = session_factory()
    try:
        yield session
        await session.commit()
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()
