from pathlib import Path

import asyncpg

from app.core.config import REPO_DIR

MIGRATIONS_DIR = REPO_DIR / "supabase" / "migrations"

_BOOKKEEPING = """
create schema if not exists folio;
create table if not exists folio.schema_migrations (
  name       text primary key,
  applied_at timestamptz not null default now()
);
alter table folio.schema_migrations enable row level security;
"""


async def migrate(connection: asyncpg.Connection, directory: Path = MIGRATIONS_DIR) -> list[str]:
    """Applies the SQL files that haven't run yet, in name order. Each is all or nothing."""
    await connection.execute(_BOOKKEEPING)
    applied = {r["name"] for r in await connection.fetch("select name from folio.schema_migrations")}
    done = []
    for path in sorted(directory.glob("*.sql")):
        if path.name in applied:
            continue
        async with connection.transaction():
            await connection.execute(path.read_text(encoding="utf-8"))
            await connection.execute("insert into folio.schema_migrations (name) values ($1)", path.name)
        done.append(path.name)
    return done
