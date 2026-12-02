from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from personal_data import retention
from tests.conftest import DATA_TABLES

TODAY = date(2026, 12, 2)
DAYS = 365
KEEP = TODAY - timedelta(days=DAYS)        # exactly the window: kept
DROP = TODAY - timedelta(days=DAYS + 1)    # one day older: deleted

INSERTS = {
    "health_metrics": "INSERT INTO health_metrics (date, metric, value) VALUES (%(d)s, 'm', 1)",
    "sleep_phases": "INSERT INTO sleep_phases (date, phase, hours) VALUES (%(d)s, 'core', 1)",
    "workouts": "INSERT INTO workouts (date, workout_type) VALUES (%(d)s, 'Run')",
    "state_of_mind": "INSERT INTO state_of_mind (date) VALUES (%(d)s)",
    "medications": "INSERT INTO medications (date, medication) VALUES (%(d)s, 'x')",
    "screen_time": "INSERT INTO screen_time (date, device, entry_type, name, seconds) VALUES (%(d)s, 'mac', 'app', 'a', 1)",
    "safari_history": "INSERT INTO safari_history (date, device, url, visited_at) VALUES (%(d)s, 'mac', 'u-' || %(d)s::text, now())",
    "youtube_history": "INSERT INTO youtube_history (date, url, visited_at) VALUES (%(d)s, 'u-' || %(d)s::text, now())",
    "podcasts": "INSERT INTO podcasts (date, podcast, episode, played_at) VALUES (%(d)s, 'p', 'e-' || %(d)s::text, now())",
}


def test_every_table_is_covered():
    assert set(INSERTS) == set(DATA_TABLES) == set(retention.TABLES)


def test_boundary_in_every_table(conn):
    for sql in INSERTS.values():
        conn.execute(sql, {"d": KEEP})
        conn.execute(sql, {"d": DROP})
    deleted = retention.purge(conn, DAYS, TODAY)
    assert deleted == {t: 1 for t in DATA_TABLES}
    for t in DATA_TABLES:
        rows = conn.execute(f"SELECT date FROM {t}").fetchall()
        assert [r["date"] for r in rows] == [KEEP], t


def test_records_success(conn):
    conn.execute("UPDATE job_runs SET last_success = '2000-01-01' WHERE job = 'retention'")
    retention.purge(conn, DAYS, TODAY)
    row = conn.execute("SELECT last_success FROM job_runs WHERE job = 'retention'").fetchone()
    assert row["last_success"].year >= 2026


@pytest.mark.parametrize("days", [0, -5])
def test_non_positive_window_refused(conn, days):
    conn.execute(INSERTS["podcasts"], {"d": DROP})
    with pytest.raises(ValueError):
        retention.purge(conn, days, TODAY)
    assert conn.execute("SELECT count(*) AS n FROM podcasts").fetchone()["n"] == 1


def test_seconds_until_next_run():
    tz = ZoneInfo("Australia/Sydney")
    before = datetime(2026, 12, 2, 1, 0, tzinfo=tz)
    after = datetime(2026, 12, 2, 4, 0, tzinfo=tz)
    assert retention.seconds_until(3, before) == 2 * 3600
    assert retention.seconds_until(3, after) == 23 * 3600
