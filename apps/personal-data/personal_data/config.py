"""Settings, read from the environment."""

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    database_url: str = ""
    timezone: str = "UTC"
    ingest_token: str = ""   # POST /ingest/*
    summary_token: str = ""  # GET /summary
    read_token: str = ""     # every GET
    retention_days: int = 365
    backup_dir: str = "/backups"
    owntracks_url: str = ""  # empty: no location arrival metric


def get_settings() -> Settings:
    env = os.environ
    return Settings(
        database_url=env.get("PERSONAL_DATA_DATABASE_URL", ""),
        timezone=env.get("TIMEZONE") or env.get("TZ") or "UTC",
        ingest_token=env.get("PERSONAL_DATA_INGEST_TOKEN", ""),
        summary_token=env.get("PERSONAL_DATA_SUMMARY_TOKEN", ""),
        read_token=env.get("PERSONAL_DATA_READ_TOKEN", ""),
        retention_days=int(env.get("PERSONAL_DATA_RETENTION_DAYS") or 365),
        backup_dir=env.get("PERSONAL_DATA_BACKUP_DIR", "/backups"),
        owntracks_url=env.get("PERSONAL_DATA_OWNTRACKS_URL", ""),
    )
