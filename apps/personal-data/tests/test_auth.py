import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from personal_data.auth import require_token
from personal_data.config import Settings


def make_client(**tokens) -> TestClient:
    app = FastAPI()
    app.state.settings = Settings(**tokens)

    @app.post("/ingest")
    def ingest(scope: str = Depends(require_token("ingest"))):
        return {"scope": scope}

    @app.get("/summary")
    def summary(scope: str = Depends(require_token("summary", "read"))):
        return {"scope": scope}

    @app.get("/detail")
    def detail(scope: str = Depends(require_token("read"))):
        return {"scope": scope}

    return TestClient(app)


TOKENS = dict(ingest_token="i-tok", summary_token="s-tok", read_token="r-tok")


def bearer(value):
    return {"Authorization": f"Bearer {value}"}


def test_each_token_opens_its_own_route():
    c = make_client(**TOKENS)
    assert c.post("/ingest", headers=bearer("i-tok")).json() == {"scope": "ingest"}
    assert c.get("/summary", headers=bearer("s-tok")).json() == {"scope": "summary"}
    assert c.get("/detail", headers=bearer("r-tok")).json() == {"scope": "read"}


def test_read_token_also_opens_summary():
    c = make_client(**TOKENS)
    assert c.get("/summary", headers=bearer("r-tok")).status_code == 200


@pytest.mark.parametrize("path,method,wrong", [
    ("/ingest", "post", "s-tok"),
    ("/ingest", "post", "r-tok"),
    ("/detail", "get", "s-tok"),
    ("/detail", "get", "i-tok"),
    ("/summary", "get", "i-tok"),
])
def test_other_scopes_are_refused(path, method, wrong):
    c = make_client(**TOKENS)
    assert getattr(c, method)(path, headers=bearer(wrong)).status_code == 401


@pytest.mark.parametrize("headers", [
    {},
    {"Authorization": "Bearer "},
    {"Authorization": "Bearer nope"},
    {"Authorization": "Basic i-tok"},
    {"Authorization": "i-tok"},
])
def test_bad_credentials_are_refused(headers):
    r = make_client(**TOKENS).post("/ingest", headers=headers)
    assert r.status_code == 401
    assert r.headers["www-authenticate"] == "Bearer"


def test_unset_token_disables_the_route():
    c = make_client()  # all tokens empty
    assert c.post("/ingest", headers=bearer("")).status_code == 401
    assert c.post("/ingest", headers={"Authorization": "Bearer "}).status_code == 401
    assert c.post("/ingest").status_code == 401
