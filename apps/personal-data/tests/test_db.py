import pytest

from personal_data import db

TABLES = {
    "health_metrics", "sleep_phases", "workouts", "state_of_mind", "medications",
    "screen_time", "safari_history", "youtube_history", "podcasts",
    "source_arrivals", "job_runs", "schema_version",
}


def test_migrate_creates_all_tables(fresh_dsn):
    with db.connect(fresh_dsn) as conn:
        assert db.migrate(conn) == [1]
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
