from personal_data.ingest.usage_parser import parse_usage_payload

SYD = "Australia/Sydney"


def parse(files, date="2026-12-01"):
    return parse_usage_payload({"date": date, "files": files}, SYD)


def test_screen_time_rows_and_sources():
    csv = "device,entry_type,name,seconds\nmac,app,com.apple.Safari,3600\nmac,web,example.com,60\n"
    r = parse({"screentime.csv": csv})
    assert r["screen_time"] == [
        {"date": "2026-12-01", "device": "mac", "entry_type": "app", "name": "com.apple.Safari", "seconds": 3600},
        {"date": "2026-12-01", "device": "mac", "entry_type": "web", "name": "example.com", "seconds": 60},
    ]
    assert r["sources"] == {"screen_time_mac"}


def test_iphone_screen_time_source():
    r = parse({"iphone-screentime.csv": "device,entry_type,name,seconds\niphone,app,com.apple.mobilesafari,10\n"})
    assert r["sources"] == {"screen_time_iphone"}
    assert r["screen_time"][0]["device"] == "iphone"


def test_safari_youtube_podcasts():
    r = parse({
        "safari-2026-12-01.csv": "device,domain,title,url,visited_at\nmac,a.com,A,https://a.com/x,2026-12-01T03:04:05Z\n",
        "youtube-2026-12-01.csv": "title,url,visited_at\nV,https://youtube.com/watch?v=1,2026-12-01 14:00:00\n",
        "podcasts-2026-12-01.csv": "podcast,episode,duration_seconds,playhead_seconds,play_count,played_at\nP,E1,100,50,1,2026-12-01T10:00:00+11:00\n",
    })
    assert r["sources"] == {"safari", "youtube", "podcasts"}
    assert r["safari_history"][0]["visited_at"] == "2026-12-01T03:04:05+00:00"
    assert r["youtube_history"][0]["visited_at"] == "2026-12-01T14:00:00+11:00"  # naive = local
    assert r["podcasts"][0]["duration_seconds"] == 100


def test_bom_and_quoted_commas_and_newlines():
    csv = '﻿device,domain,title,url,visited_at\nmac,a.com,"Hello, ""world""\nline2",https://a.com/x,2026-12-01T03:04:05Z\n'
    r = parse({"safari.csv": csv})
    assert r["safari_history"][0]["title"] == 'Hello, "world"\nline2'


def test_bad_timestamp_row_is_skipped_not_fatal():
    csv = "device,domain,title,url,visited_at\nmac,a.com,A,https://a.com/1,garbage\nmac,a.com,B,https://a.com/2,2026-12-01T03:04:05Z\n"
    r = parse({"safari.csv": csv})
    assert [x["url"] for x in r["safari_history"]] == ["https://a.com/2"]


def test_header_only_file_still_marks_source():
    r = parse({"safari.csv": "device,domain,title,url,visited_at\n"})
    assert r["safari_history"] == [] and r["sources"] == {"safari"}


def test_ignored_files_and_empty():
    r = parse({"claude-sessions.md": "## x", "bede-sessions.md": "x", "music.csv": "track,artist\na,b\n"})
    assert r["sources"] == set() and not any(r[k] for k in ("screen_time", "safari_history", "youtube_history", "podcasts"))
    assert parse({})["sources"] == set()
