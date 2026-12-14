import os
import time
from dataclasses import replace

from fastapi.testclient import TestClient

from personal_data import metrics
from personal_data.main import create_app


def scrape(settings, **overrides):
    return TestClient(create_app(replace(settings, **overrides))).get("/metrics")


def test_is_open_and_lists_arrivals(settings, conn):
    r = scrape(settings)
    assert r.status_code == 200
    for source in ("health", "screen_time_mac", "screen_time_iphone", "safari", "youtube", "podcasts"):
        assert f'personal_data_last_arrival_timestamp_seconds{{source="{source}"}}' in r.text
    assert "personal_data_last_retention_success_timestamp_seconds" in r.text


def test_no_backup_metric_when_dir_missing_or_empty(settings, conn, tmp_path):
    assert "personal_data_last_backup_timestamp_seconds" not in scrape(settings, backup_dir=str(tmp_path / "nope")).text
    assert "personal_data_last_backup_timestamp_seconds" not in scrape(settings, backup_dir=str(tmp_path)).text


def test_newest_backup_wins(settings, conn, tmp_path):
    old, new = tmp_path / "personal-data-a.dump", tmp_path / "personal-data-b.dump"
    old.write_bytes(b"x")
    new.write_bytes(b"x")
    os.utime(old, (1_700_000_000, 1_700_000_000))
    os.utime(new, (1_800_000_000, 1_800_000_000))
    text = scrape(settings, backup_dir=str(tmp_path)).text
    assert "personal_data_last_backup_timestamp_seconds 1.8e+09" in text


def test_unfinished_dump_is_not_a_backup(settings, conn, tmp_path):
    (tmp_path / "personal-data-a.dump.tmp").write_bytes(b"x")
    assert "personal_data_last_backup_timestamp_seconds" not in scrape(settings, backup_dir=str(tmp_path)).text


def test_no_row_content_in_output(settings, conn, tmp_path):
    conn.execute(
        "INSERT INTO safari_history (date, device, domain, url, visited_at) "
        "VALUES ('2026-12-01', 'mac', 'secret-domain.example', 'https://secret-domain.example/x', now())"
    )
    conn.commit()
    assert "secret-domain" not in scrape(settings, backup_dir=str(tmp_path)).text


def test_location_is_listed_as_an_arrival(settings, conn, monkeypatch):
    monkeypatch.setattr(metrics, "latest_fix", lambda url: 1_800_000_000)
    text = scrape(settings, owntracks_url="http://recorder").text
    assert 'personal_data_last_arrival_timestamp_seconds{source="location"} 1.8e+09' in text


def test_unknown_location_omits_location_only(settings, conn, monkeypatch):
    monkeypatch.setattr(metrics, "latest_fix", lambda url: None)
    text = scrape(settings, owntracks_url="http://recorder").text
    assert 'source="location"' not in text and 'source="health"' in text
