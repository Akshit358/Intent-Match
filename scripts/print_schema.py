"""Print the SQL that creates every table, for migrations/."""

from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateIndex, CreateTable

import app.infrastructure.models.job  # noqa: F401
import app.infrastructure.models.user  # noqa: F401
from app.infrastructure.database import Base

d = postgresql.dialect()
print("create schema if not exists extensions;\ncreate extension if not exists vector with schema extensions;\nset search_path = public, extensions;\n")
for t in Base.metadata.sorted_tables:
    print(str(CreateTable(t).compile(dialect=d)).strip() + ";\n")
    for i in t.indexes:
        print(str(CreateIndex(i).compile(dialect=d)).strip() + ";\n")
print("create index ix_jobs_embedding_hnsw on jobs using hnsw (embedding vector_cosine_ops) with (m = 16, ef_construction = 64);\n")
print("-- Supabase puts tables in 'public' on a web API. Close these: only the app's own connection may use them.")
for t in Base.metadata.sorted_tables:
    print(f"alter table {t.name} enable row level security;")
print("do $$ begin\n  if exists (select from pg_roles where rolname = 'anon') then")
print("    revoke all on " + ", ".join(t.name for t in Base.metadata.sorted_tables) + " from anon, authenticated;\n  end if;\nend $$;")
