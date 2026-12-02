from tests.conftest import bearer

H = bearer("ing")


def upload(client, files, date="2026-12-01", headers=H):
    return client.post("/ingest/usage", json={"date": date, "files": files}, headers=headers)


def st(device, *apps):
    return "device,entry_type,name,seconds\n" + "".join(f"{device},app,{a},{s}\n" for a, s in apps)


def rows(conn, table, where="true"):
    return conn.execute(f"SELECT * FROM {table} WHERE {where}").fetchall()


def arrival(conn, source):
    return conn.execute("SELECT last_arrival FROM source_arrivals WHERE source = %s", (source,)).fetchone()["last_arrival"]


def test_requires_ingest_token(client):
    assert upload(client, {}, headers={}).status_code == 401
    assert upload(client, {}, headers=bearer("rd")).status_code == 401
    assert upload(client, {}, headers=bearer("sum")).status_code == 401


def test_bad_date_is_422(client):
    assert upload(client, {}, date="yesterday").status_code == 422
    assert upload(client, {}, date="").status_code == 422


def test_screen_time_stored_per_device(client, conn):
    r = upload(client, {"screentime.csv": st("mac", ("a", 5)), "iphone-screentime.csv": st("iphone", ("b", 7))})
    assert r.json() == {"status": "ok", "records": 2}
    assert {x["device"] for x in rows(conn, "screen_time")} == {"mac", "iphone"}


def test_resend_replaces_that_devices_day_only(client, conn):
    upload(client, {"screentime.csv": st("mac", ("a", 5), ("b", 6)), "iphone-screentime.csv": st("iphone", ("c", 7))})
    upload(client, {"screentime.csv": st("mac", ("a", 9))})
    assert [(x["name"], x["seconds"]) for x in rows(conn, "screen_time", "device = 'mac'")] == [("a", 9)]
    assert len(rows(conn, "screen_time", "device = 'iphone'")) == 1


def test_empty_device_upload_keeps_existing_day_but_marks_arrival(client, conn):
    upload(client, {"screentime.csv": st("mac", ("a", 5))})
    before = arrival(conn, "screen_time_mac")
    conn.rollback()
    upload(client, {"screentime.csv": "device,entry_type,name,seconds\n"})
    assert len(rows(conn, "screen_time")) == 1
    conn.rollback()
    assert arrival(conn, "screen_time_mac") > before


def test_history_upserts_without_duplicates(client, conn):
    files = {
        "safari.csv": "device,domain,title,url,visited_at\nmac,a.com,A,https://a.com/1,2026-12-01T03:00:00Z\n",
        "youtube.csv": "title,url,visited_at\nV,https://y.com/1,2026-12-01T03:00:00Z\n",
        "podcasts.csv": "podcast,episode,duration_seconds,playhead_seconds,play_count,played_at\nP,E,10,5,1,2026-12-01T03:00:00Z\n",
    }
    for _ in range(2):
        assert upload(client, files).status_code == 200
    for t in ("safari_history", "youtube_history", "podcasts"):
        assert len(rows(conn, t)) == 1


def test_ignored_files_accepted(client, conn):
    r = upload(client, {"claude-sessions.md": "## x", "music.csv": "track,artist\na,b\n"})
    assert r.status_code == 200 and r.json()["records"] == 0


def test_impossible_date_is_422(client):
    assert upload(client, {}, date="2026-13-45").status_code == 422
