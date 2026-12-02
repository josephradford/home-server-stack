from datetime import date, datetime, timezone

from personal_data.timeutil import local_date, parse_instant

SYD = "Australia/Sydney"


def test_z_suffix():
    assert parse_instant("2026-12-01T03:04:05Z", SYD) == datetime(2026, 12, 1, 3, 4, 5, tzinfo=timezone.utc)


def test_offset():
    assert parse_instant("2026-12-01T14:04:05+11:00", SYD) == datetime(2026, 12, 1, 3, 4, 5, tzinfo=timezone.utc)


def test_naive_is_local_time():
    assert parse_instant("2026-12-01 14:04:05", SYD) == datetime(2026, 12, 1, 3, 4, 5, tzinfo=timezone.utc)


def test_garbage_is_none():
    assert parse_instant("not a time", SYD) is None
    assert parse_instant("", SYD) is None


def test_local_date_crosses_midnight():
    instant = datetime(2026, 12, 1, 14, 0, 0, tzinfo=timezone.utc)
    assert local_date(instant, SYD) == date(2026, 12, 2)
