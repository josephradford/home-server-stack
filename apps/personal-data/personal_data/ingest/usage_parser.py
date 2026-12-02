"""Parse the Mac collector's upload: {date, files: {name: csv text}}.
Sessions and music files are accepted by the endpoint but ignored."""

import csv
import io

from personal_data.timeutil import parse_instant

SCREEN_TIME_SOURCES = {"screentime.csv": "screen_time_mac", "iphone-screentime.csv": "screen_time_iphone"}


def _rows(content: str) -> list[dict]:
    return list(csv.DictReader(io.StringIO(content.lstrip("﻿"))))


def _int(value, default=0) -> int:
    try:
        return int(value)
    except (ValueError, TypeError):
        return default


def _instant(value: str, tz: str) -> str | None:
    parsed = parse_instant(value, tz)
    return parsed.isoformat() if parsed else None


def _screen_time(date, content):
    return [
        {"date": date, "device": r.get("device", ""), "entry_type": r.get("entry_type", ""),
         "name": r["name"], "seconds": _int(r.get("seconds"))}
        for r in _rows(content) if r.get("name")
    ]


def _safari(date, content, tz):
    out = []
    for r in _rows(content):
        at = _instant(r.get("visited_at", ""), tz)
        if r.get("url") and at:
            out.append({"date": date, "device": r.get("device", ""), "domain": r.get("domain", ""),
                        "title": r.get("title", ""), "url": r["url"], "visited_at": at})
    return out


def _youtube(date, content, tz):
    out = []
    for r in _rows(content):
        at = _instant(r.get("visited_at", ""), tz)
        if r.get("url") and at:
            out.append({"date": date, "title": r.get("title", ""), "url": r["url"], "visited_at": at})
    return out


def _podcasts(date, content, tz):
    out = []
    for r in _rows(content):
        at = _instant(r.get("played_at", ""), tz)
        if r.get("episode") and at:
            out.append({"date": date, "podcast": r.get("podcast", ""), "episode": r["episode"],
                        "duration_seconds": _int(r.get("duration_seconds")),
                        "playhead_seconds": _int(r.get("playhead_seconds")),
                        "play_count": _int(r.get("play_count")), "played_at": at})
    return out


def parse_usage_payload(payload: dict, tz: str) -> dict:
    date = payload.get("date", "")
    result = {"screen_time": [], "safari_history": [], "youtube_history": [], "podcasts": [],
              "sources": set()}
    for name, content in (payload.get("files") or {}).items():
        if name in SCREEN_TIME_SOURCES:
            result["screen_time"].extend(_screen_time(date, content))
            result["sources"].add(SCREEN_TIME_SOURCES[name])
        elif name.startswith("safari"):
            result["safari_history"].extend(_safari(date, content, tz))
            result["sources"].add("safari")
        elif name.startswith("youtube"):
            result["youtube_history"].extend(_youtube(date, content, tz))
            result["sources"].add("youtube")
        elif name.startswith("podcasts"):
            result["podcasts"].extend(_podcasts(date, content, tz))
            result["sources"].add("podcasts")
    return result
