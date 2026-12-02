import psycopg
from fastapi import APIRouter, Depends

from personal_data.auth import require_token
from personal_data.deps import get_conn
from personal_data.ingest import store
from personal_data.ingest.health_parser import parse_health_payload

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
