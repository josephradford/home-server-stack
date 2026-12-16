from tests.conftest import bearer

PAYLOAD = {
    "data": {
        "metrics": [
            {"name": "step_count", "data": [{"date": "2026-12-01 00:00:00 +1100", "qty": 8500}]},
            {"name": "heart_rate", "data": [
                {"date": "2026-12-01 08:00:00 +1100", "Avg": 62, "source": "Apple Watch"}]},
        ],
        "workouts": [{
            "name": "Running", "start": "2026-12-01 06:00:00 +1100",
            "end": "2026-12-01 06:30:00 +1100", "duration": 1800,
        }],
    }
}


def count(conn, table):
    return conn.execute(f"SELECT count(*) AS n FROM {table}").fetchone()["n"]


def arrival(conn):
    return conn.execute(
        "SELECT last_arrival FROM source_arrivals WHERE source = 'health'"
    ).fetchone()["last_arrival"]


def test_requires_ingest_token(client):
    assert client.post("/ingest/health", json=PAYLOAD).status_code == 401
    assert client.post("/ingest/health", json=PAYLOAD, headers=bearer("rd")).status_code == 401
    assert client.post("/ingest/health", json=PAYLOAD, headers=bearer("sum")).status_code == 401


def test_stores_rows_and_marks_arrival(client, conn):
    before = arrival(conn)
    r = client.post("/ingest/health", json=PAYLOAD, headers=bearer("ing"))
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "records": 3}
    assert count(conn, "health_metrics") == 2
    assert count(conn, "workouts") == 1
    conn.rollback()
    assert arrival(conn) > before


def test_resending_creates_no_duplicates_even_with_null_source(client, conn):
    for _ in range(2):
        assert client.post("/ingest/health", json=PAYLOAD, headers=bearer("ing")).status_code == 200
    assert count(conn, "health_metrics") == 2  # step_count row has source NULL
    assert count(conn, "workouts") == 1


def test_empty_payload_is_ok_and_not_an_arrival(client, conn):
    before = arrival(conn)
    r = client.post("/ingest/health", json={}, headers=bearer("ing"))
    assert r.json() == {"status": "ok", "records": 0}
    conn.rollback()
    assert arrival(conn) == before


def test_non_object_body_is_rejected(client):
    r = client.post("/ingest/health", json=[1, 2], headers=bearer("ing"))
    assert r.status_code == 422


def _sleep(*entries):
    return {"data": {"metrics": [{"name": "sleep_analysis", "data": list(entries)}]}}


def _segment(value, start, end):
    return {"date": "2026-12-16 00:00:00 +1100", "value": value, "startDate": start,
            "endDate": end, "source": "Apple Watch"}


SEGMENTS = _sleep(
    _segment("Core", "2026-12-15 23:00:00 +1100", "2026-12-15 23:30:00 +1100"),
    _segment("Core", "2026-12-16 01:00:00 +1100", "2026-12-16 01:20:00 +1100"),
)


def test_two_segments_of_one_stage_are_both_stored(client, conn):
    client.post("/ingest/health", json=SEGMENTS, headers=bearer("ing"))
    assert count(conn, "sleep_phases") == 2


def test_resending_sleep_does_not_duplicate(client, conn):
    for _ in range(2):
        assert client.post("/ingest/health", json=SEGMENTS, headers=bearer("ing")).status_code == 200
    assert count(conn, "sleep_phases") == 2


def test_night_total_and_segments_coexist(client, conn):
    total = {"data": {"metrics": [{"name": "sleep_analysis", "aggregatedSleepAnalyses": [{
        "sleepStart": "2026-12-15 23:00:00 +1100", "sleepEnd": "2026-12-16 07:00:00 +1100",
        "source": "Apple Watch", "core": 4.0}]}]}}
    client.post("/ingest/health", json=SEGMENTS, headers=bearer("ing"))
    client.post("/ingest/health", json=total, headers=bearer("ing"))
    rows = conn.execute("SELECT kind, count(*) AS n FROM sleep_phases GROUP BY kind ORDER BY kind").fetchall()
    assert [(r["kind"], r["n"]) for r in rows] == [("night", 1), ("segment", 2)]
