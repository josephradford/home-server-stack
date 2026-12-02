"""Instant parsing and local-day helpers."""

from datetime import date, datetime
from zoneinfo import ZoneInfo


def parse_instant(value: str, tz: str) -> datetime | None:
    """Parse ISO 8601 text into an aware datetime. Text with no offset is read
    as local time in `tz`. Unparseable text gives None."""
    try:
        parsed = datetime.fromisoformat((value or "").strip())
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=ZoneInfo(tz))
    return parsed


def local_date(instant: datetime, tz: str) -> date:
    return instant.astimezone(ZoneInfo(tz)).date()
