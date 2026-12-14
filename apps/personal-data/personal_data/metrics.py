"""Prometheus metrics: times and counts only, never row content."""

from pathlib import Path

from prometheus_client import CollectorRegistry, generate_latest
from prometheus_client.core import GaugeMetricFamily

from personal_data import db
from personal_data.config import Settings
from personal_data.location import latest_fix


class _Collector:
    def __init__(self, settings: Settings):
        self.settings = settings

    def collect(self):
        arrivals = GaugeMetricFamily(
            "personal_data_last_arrival_timestamp_seconds",
            "When each source last sent data", labels=["source"])
        retention = GaugeMetricFamily(
            "personal_data_last_retention_success_timestamp_seconds",
            "When the retention job last succeeded")
        with db.connect(self.settings.database_url) as conn:
            for r in conn.execute("SELECT source, last_arrival FROM source_arrivals ORDER BY source"):
                arrivals.add_metric([r["source"]], r["last_arrival"].timestamp())
            row = conn.execute("SELECT last_success FROM job_runs WHERE job = 'retention'").fetchone()
            if row:
                retention.add_metric([], row["last_success"].timestamp())
        # Location stays in the OwnTracks recorder; ask it at scrape time.
        fix = latest_fix(self.settings.owntracks_url)
        if fix is not None:
            arrivals.add_metric(["location"], fix)
        yield arrivals
        yield retention

        # Only finished dumps count; the backup script writes *.tmp then renames.
        files = list(Path(self.settings.backup_dir).glob("*.dump")) if self.settings.backup_dir else []
        if files:
            backup = GaugeMetricFamily(
                "personal_data_last_backup_timestamp_seconds", "Modified time of the newest backup")
            backup.add_metric([], max(f.stat().st_mtime for f in files))
            yield backup


def render(settings: Settings) -> bytes:
    registry = CollectorRegistry()
    registry.register(_Collector(settings))
    return generate_latest(registry)
