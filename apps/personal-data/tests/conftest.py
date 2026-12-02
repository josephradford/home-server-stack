import os
import uuid

import psycopg
import pytest
from psycopg.conninfo import make_conninfo

from personal_data import db

DATA_TABLES = [
    "health_metrics", "sleep_phases", "workouts", "state_of_mind", "medications",
    "screen_time", "safari_history", "youtube_history", "podcasts",
]


def _server_dsn() -> str:
    dsn = os.environ.get("PERSONAL_DATA_TEST_DSN", "")
    if not dsn:
        if os.environ.get("CI"):
            pytest.fail("PERSONAL_DATA_TEST_DSN must be set in CI")
        pytest.skip("no PostgreSQL available (set PERSONAL_DATA_TEST_DSN or use make personal-data-test)")
    return dsn


def _create_database(server_dsn: str) -> str:
    name = "pd_test_" + uuid.uuid4().hex[:12]
    with psycopg.connect(server_dsn, autocommit=True) as admin:
        admin.execute(f'CREATE DATABASE "{name}"')
    return make_conninfo(server_dsn, dbname=name)


def _drop_database(server_dsn: str, dsn: str) -> None:
    name = psycopg.conninfo.conninfo_to_dict(dsn)["dbname"]
    with psycopg.connect(server_dsn, autocommit=True) as admin:
        admin.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


@pytest.fixture
def fresh_dsn():
    """A new, empty database (not migrated)."""
    server = _server_dsn()
    dsn = _create_database(server)
    yield dsn
    _drop_database(server, dsn)


@pytest.fixture(scope="session")
def dsn():
    """A migrated database shared by the session."""
    server = _server_dsn()
    dsn = _create_database(server)
    with db.connect(dsn) as conn:
        db.migrate(conn)
    yield dsn
    _drop_database(server, dsn)


@pytest.fixture
def conn(dsn):
    """A connection to the migrated database with the data tables emptied."""
    with db.connect(dsn) as c:
        c.execute("TRUNCATE " + ", ".join(DATA_TABLES))
        c.commit()
        yield c
        c.rollback()


@pytest.fixture
def settings(dsn):
    from personal_data.config import Settings

    return Settings(
        database_url=dsn, timezone="Australia/Sydney",
        ingest_token="ing", summary_token="sum", read_token="rd",
    )


@pytest.fixture
def client(settings, conn):
    from fastapi.testclient import TestClient

    from personal_data.main import create_app

    return TestClient(create_app(settings))


def bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}
