"""PostgreSQL connection and numbered-migration runner."""

from pathlib import Path

import psycopg
from psycopg.rows import dict_row

MIGRATIONS_DIR = Path(__file__).parent / "migrations"
_LOCK_ID = 727001  # arbitrary; stops two starts migrating at once


def connect(dsn: str) -> psycopg.Connection:
    return psycopg.connect(dsn, row_factory=dict_row)


def migrate(conn: psycopg.Connection) -> list[int]:
    """Apply any migrations not yet recorded; return the versions applied now."""
    applied: list[int] = []
    conn.execute("SELECT pg_advisory_lock(%s)", (_LOCK_ID,))
    try:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS schema_version ("
            " version integer PRIMARY KEY,"
            " applied_at timestamptz NOT NULL DEFAULT now())"
        )
        conn.commit()
        done = {r["version"] for r in conn.execute("SELECT version FROM schema_version")}
        for path in sorted(MIGRATIONS_DIR.glob("[0-9][0-9][0-9][0-9]_*.sql")):
            version = int(path.name[:4])
            if version in done:
                continue
            conn.execute(path.read_text())
            conn.execute("INSERT INTO schema_version (version) VALUES (%s)", (version,))
            conn.commit()
            applied.append(version)
    finally:
        conn.rollback()
        conn.execute("SELECT pg_advisory_unlock(%s)", (_LOCK_ID,))
        conn.commit()
    return applied
