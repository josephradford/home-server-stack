from datetime import date

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Request

from personal_data.auth import require_token
from personal_data.deps import get_conn
from personal_data.ingest import store
from personal_data.ingest.health_parser import parse_health_payload
from personal_data.ingest.usage_parser import parse_usage_payload

router = APIRouter(prefix="/ingest")

_HEALTH_TABLES = ["health_metrics", "sleep_phases", "workouts", "medications", "state_of_mind"]


@router.post("/health")
def ingest_health(
    payload: dict,
    _scope: str = Depends(require_token("ingest")),
    conn: psycopg.Connection = Depends(get_conn),
):
    parsed = parse_health_payload(payload)
    total = sum(store.upsert_rows(conn, t, parsed[t]) for t in _HEALTH_TABLES)
    if total:
        store.record_arrival(conn, "health", total)
    conn.commit()
    return {"status": "ok", "records": total}


def _valid_day(value) -> bool:
    try:
        return isinstance(value, str) and len(value) == 10 and bool(date.fromisoformat(value))
    except ValueError:
        return False


@router.post("/usage")
def ingest_usage(
    payload: dict,
    request: Request,
    _scope: str = Depends(require_token("ingest")),
    conn: psycopg.Connection = Depends(get_conn),
):
    day = payload.get("date", "")
    if not _valid_day(day):
        raise HTTPException(status_code=422, detail="date must be YYYY-MM-DD")
    parsed = parse_usage_payload(payload, request.app.state.settings.timezone)

    total = 0
    for device in {r["device"] for r in parsed["screen_time"]}:
        device_rows = [r for r in parsed["screen_time"] if r["device"] == device]
        total += store.replace_day(conn, "screen_time", day, device, device_rows)
    for table in ("safari_history", "youtube_history", "podcasts"):
        total += store.upsert_rows(conn, table, parsed[table])
    for source in parsed["sources"]:
        store.record_arrival(conn, source, total)
    conn.commit()
    return {"status": "ok", "records": total}
