import pytest

from personal_data import db

TABLES = {
    "health_metrics", "sleep_phases", "workouts", "state_of_mind", "medications",
    "screen_time", "safari_history", "youtube_history", "podcasts",
    "source_arrivals", "job_runs", "schema_version",
}


def test_migrate_creates_all_tables(fresh_dsn):
    with db.connect(fresh_dsn) as conn:
        assert db.migrate(conn) == [1, 2]
        rows = conn.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'"
        ).fetchall()
    assert TABLES <= {r["table_name"] for r in rows}


def test_migrate_is_idempotent(fresh_dsn):
    with db.connect(fresh_dsn) as conn:
        db.migrate(conn)
        assert db.migrate(conn) == []


def test_nulls_not_distinct(conn):
    sql = (
        "INSERT INTO health_metrics (date, metric, value, source, recorded_at) "
        "VALUES ('2026-12-01', 'steps', 10, NULL, NULL) ON CONFLICT DO NOTHING"
    )
    conn.execute(sql)
    conn.execute(sql)
    count = conn.execute("SELECT count(*) AS n FROM health_metrics").fetchone()["n"]
    assert count == 1


def _at_version_1(conn):
    """A database as it was after migration 1 only."""
    conn.execute((db.MIGRATIONS_DIR / "0001_initial.sql").read_text())
    conn.execute("CREATE TABLE schema_version (version integer PRIMARY KEY, "
                 "applied_at timestamptz NOT NULL DEFAULT now())")
    conn.execute("INSERT INTO schema_version (version) VALUES (1)")
    conn.commit()


def test_migration_2_repairs_existing_sleep_rows(fresh_dsn):
    with db.connect(fresh_dsn) as conn:
        _at_version_1(conn)
        for phase in ("core", "inBed", "Core", "Awake"):
            conn.execute("INSERT INTO sleep_phases (date, phase, hours, source) "
                         "VALUES ('2026-12-16', %s, 1, 'Apple Watch')", (phase,))
        conn.commit()
        assert db.migrate(conn) == [2]
        rows = conn.execute("SELECT phase, kind FROM sleep_phases ORDER BY phase").fetchall()
    assert [(r["phase"], r["kind"]) for r in rows] == [("core", "night"), ("inbed", "night")]


def test_migration_2_on_empty_table(fresh_dsn):
    with db.connect(fresh_dsn) as conn:
        _at_version_1(conn)
        assert db.migrate(conn) == [2]
