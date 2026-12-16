"""Writes shared by the ingest endpoints. Table and column names come from the
allow-list below, never from a request."""

import psycopg

COLUMNS = {
    "health_metrics": ["date", "metric", "value", "source", "recorded_at"],
    "sleep_phases": ["date", "phase", "kind", "hours", "start_time", "end_time", "source"],
    "workouts": ["date", "workout_type", "duration_minutes", "active_energy_kj",
                 "avg_heart_rate", "max_heart_rate", "start_time"],
    "state_of_mind": ["date", "valence", "kind", "valence_classification", "labels",
                      "associations", "recorded_at"],
    "medications": ["date", "medication", "quantity", "unit", "recorded_at", "status"],
    "screen_time": ["date", "device", "entry_type", "name", "seconds"],
    "safari_history": ["date", "device", "domain", "title", "url", "visited_at"],
    "youtube_history": ["date", "title", "url", "visited_at"],
    "podcasts": ["date", "podcast", "episode", "duration_seconds", "playhead_seconds",
                 "play_count", "played_at"],
}

KEYS = {
    "health_metrics": ["date", "metric", "source", "recorded_at"],
    "sleep_phases": ["date", "phase", "source", "kind", "start_time"],
    "workouts": ["date", "start_time"],
    "state_of_mind": ["date", "recorded_at"],
    "medications": ["date", "medication", "recorded_at"],
    "screen_time": ["date", "device", "entry_type", "name"],
    "safari_history": ["url", "visited_at"],
    "youtube_history": ["url", "visited_at"],
    "podcasts": ["episode", "played_at"],
}


def upsert_rows(conn: psycopg.Connection, table: str, rows: list[dict]) -> int:
    """Insert rows, updating the non-key columns when the key already exists.
    Does not commit."""
    if not rows:
        return 0
    cols, keys = COLUMNS[table], KEYS[table]  # KeyError for an unknown table
    updates = [c for c in cols if c not in keys]
    sql = (
        f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))}) "
        f"ON CONFLICT ({', '.join(keys)}) "
    )
    if updates:
        sql += "DO UPDATE SET " + ", ".join(f"{c} = EXCLUDED.{c}" for c in updates)
    else:
        sql += "DO NOTHING"
    with conn.cursor() as cur:
        cur.executemany(sql, [[row.get(c) for c in cols] for row in rows])
    return len(rows)


def replace_day(conn: psycopg.Connection, table: str, day, device: str, rows: list[dict]) -> int:
    """Replace one device's whole day. Does nothing for an empty list, so a
    device that sent no rows keeps what it had. Does not commit."""
    if not rows:
        return 0
    if table != "screen_time":
        raise ValueError("replace_day is only for screen_time")
    conn.execute("DELETE FROM screen_time WHERE date = %s AND device = %s", (day, device))
    return upsert_rows(conn, table, rows)


def record_arrival(conn: psycopg.Connection, source: str, rows: int) -> None:
    conn.execute(
        "UPDATE source_arrivals SET last_arrival = now(), last_rows = %s WHERE source = %s",
        (rows, source),
    )
