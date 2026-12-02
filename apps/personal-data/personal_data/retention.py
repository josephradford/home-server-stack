"""Nightly deletion of rows older than the retention window."""

import asyncio
import logging
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import psycopg

from personal_data import db
from personal_data.config import Settings

log = logging.getLogger("personal_data.retention")

TABLES = [
    "health_metrics", "sleep_phases", "workouts", "state_of_mind", "medications",
    "screen_time", "safari_history", "youtube_history", "podcasts",
]
RUN_HOUR = 3  # local time


def purge(conn: psycopg.Connection, days: int, today: date) -> dict[str, int]:
    """Delete rows whose local day is before today - days. Commits."""
    if days < 1:
        raise ValueError("retention window must be at least 1 day")
    cutoff = today - timedelta(days=days)
    deleted = {}
    for table in TABLES:
        deleted[table] = conn.execute(f"DELETE FROM {table} WHERE date < %s", (cutoff,)).rowcount
    conn.execute("UPDATE job_runs SET last_success = now() WHERE job = 'retention'")
    conn.commit()
    return deleted


def seconds_until(hour: int, now: datetime) -> float:
    """Seconds from `now` (aware) to the next occurrence of `hour`:00 local."""
    target = now.replace(hour=hour, minute=0, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    return (target - now).total_seconds()


def _run_once(settings: Settings) -> dict[str, int]:
    today = datetime.now(ZoneInfo(settings.timezone)).date()
    with db.connect(settings.database_url) as conn:
        return purge(conn, settings.retention_days, today)


async def run_forever(settings: Settings) -> None:
    tz = ZoneInfo(settings.timezone)
    while True:
        await asyncio.sleep(seconds_until(RUN_HOUR, datetime.now(tz)))
        try:
            counts = await asyncio.to_thread(_run_once, settings)
            log.info("retention deleted rows: %s", counts)
        except Exception:
            log.exception("retention run failed; will try again tomorrow")
