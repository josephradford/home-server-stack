import io
import json

import pytest

from personal_data import location


def fake_recorder(monkeypatch, reply):
    def urlopen(url, timeout):
        assert url == "http://recorder/api/0/last"
        if isinstance(reply, Exception):
            raise reply
        return io.BytesIO(reply if isinstance(reply, bytes) else json.dumps(reply).encode())

    monkeypatch.setattr(location, "urlopen", urlopen)


def test_newest_fix_across_devices_wins(monkeypatch):
    fake_recorder(monkeypatch, [{"tst": 1234567890}, {"tst": 1800000000}, {"tst": 1700000000}])
    assert location.latest_fix("http://recorder") == 1800000000


@pytest.mark.parametrize("reply", [
    OSError("down"), b"not json", [], [{"lat": 1}], [{"tst": "soon"}], {"error": "x"}, ["x"],
])
def test_unusable_reply_gives_none(monkeypatch, reply):
    fake_recorder(monkeypatch, reply)
    assert location.latest_fix("http://recorder") is None


def test_no_url_means_no_request(monkeypatch):
    fake_recorder(monkeypatch, AssertionError("should not be called"))
    assert location.latest_fix("") is None
