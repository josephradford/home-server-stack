from collections.abc import Iterator

import psycopg
from fastapi import Request

from personal_data import db


def get_conn(request: Request) -> Iterator[psycopg.Connection]:
    conn = db.connect(request.app.state.settings.database_url)
    try:
        yield conn
    finally:
        conn.close()
