# Mac Collector and Location Staleness Alert Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The Mac sends screen time, Safari/YouTube history and podcasts to `personal-data` again, and an alert fires when any expected source, including location, goes quiet.

**Architecture:** One Python script in the dotfiles repo, run by launchd, reads snapshots of the macOS databases and POSTs CSV to the existing `/ingest/usage` endpoint, spooling failures. `personal-data` reads the newest fix time from the OwnTracks recorder when Prometheus scrapes it, and exports it as one more arrival source.

**Tech Stack:** Python standard library (collector, Homebrew `python3` 3.10+), bundled `ccl_segb`, launchd; FastAPI service and Prometheus rules as they are.

**Spec:** `docs/superpowers/specs/2026-12-01-personal-data-service-design.md`

## Global Constraints

- Two repos, one PR each: `home-server-stack` (Task 1), `dotfiles` (Tasks 2 and 3).
- Certificate checking on. The token never appears in a repo, a command line or a log.
- Failed uploads are spooled under `~/.local/state/`, not `/tmp`, and replayed.
- A day is re-collected for up to 7 days.
- Instants are sent in UTC with a `Z` suffix. "Date" is the Mac's local day.
- Logs, dry runs and tests show counts and timestamps only, never titles, URLs or coordinates.
- Alert thresholds: screen time and Safari 36 h, health 24 h, location 48 h (new). Podcasts and YouTube do not alert.
- Not collected: Claude Code sessions, Bede sessions, music.

## Changes from the spec

- The collector is Python, not zsh: CSV comes from the `csv` module (spec: `sqlite3 -csv`), and only one program needs Full Disk Access.
- Location gains a staleness alert. Location is still not copied into the database.

## Review Focus

1. A source that cannot be read (Full Disk Access lost): its file must be left out, not sent empty, or the server marks it as arrived and no alert fires.
2. Times without a zone: the server reads them as local time, shifting Safari and podcast rows by 10 to 11 hours.
3. iPhone screen time around midnight: the old script cut days at UTC midnight; days must be local.
4. An old spooled upload replayed after newer data: screen time replaces the whole day, so the spool goes first and fresh collection second.
5. The recorder returning several devices, including an old test entry: the newest fix wins; an unreachable recorder must not break `/metrics`.

---

### Task 1: Location staleness alert (home-server-stack)

**Files:**
- Create: `apps/personal-data/personal_data/location.py`
- Modify: `apps/personal-data/personal_data/config.py`, `metrics.py`, `docker-compose.personal-data.yml`, `monitoring/prometheus/alert_rules.yml`, the spec ("Monitoring" and "Mac collector"), `SERVICES.md`
- Test: `apps/personal-data/tests/test_metrics.py`

**Interfaces:**
- Produces: `latest_fix(url: str, timeout: float = 5) -> float | None` (newest `tst` from `GET {url}/api/0/last`); `Settings.owntracks_url: str = ""`, from `PERSONAL_DATA_OWNTRACKS_URL`; series `personal_data_last_arrival_timestamp_seconds{source="location"}`.

- [ ] **Step 1: Write the failing tests** (monkeypatch `personal_data.location.urlopen`)

```python
def test_newest_location_across_devices_wins(settings, conn, monkeypatch):
    fake_recorder(monkeypatch, [{"tst": 1234567890}, {"tst": 1800000000}, {"tst": 1700000000}])
    text = scrape(settings, owntracks_url="http://recorder").text
    assert 'personal_data_last_arrival_timestamp_seconds{source="location"} 1.8e+09' in text

@pytest.mark.parametrize("reply", [OSError("down"), [], [{"lat": 1}], {"error": "x"}])
def test_unusable_recorder_omits_location_only(settings, conn, monkeypatch, reply):
    fake_recorder(monkeypatch, reply)
    r = scrape(settings, owntracks_url="http://recorder")
    assert r.status_code == 200
    assert 'source="location"' not in r.text and 'source="health"' in r.text
```

- [ ] **Step 2:** Run `make personal-data-test` (or push for CI if the Mac has no PostgreSQL). Expected: FAIL, no `owntracks_url`.
- [ ] **Step 3:** Implement with `urllib.request.urlopen`; add the series to the existing `arrivals` family. Compose sets `PERSONAL_DATA_OWNTRACKS_URL: http://owntracks-recorder:8083`.
- [ ] **Step 4:** Add the alert:

```yaml
      - alert: PersonalDataLocationStale
        expr: (time() - personal_data_last_arrival_timestamp_seconds{source="location"} > 48 * 3600) or absent(personal_data_last_arrival_timestamp_seconds{source="location"})
        for: 1h
        labels:
          severity: warning
          category: availability
        annotations:
          summary: "No location from OwnTracks for 48 hours"
          description: "Check OwnTracks on the phone (location Always, monitoring Significant changes, VPN when away) and the owntracks-recorder container."
```

- [ ] **Step 5:** Tests pass, `python3 -c "import yaml;yaml.safe_load(open('monitoring/prometheus/alert_rules.yml'))"` is silent. Update the spec and `SERVICES.md`. Commit: `feat(personal-data): alert when location goes quiet`.

### Task 2: The collector (dotfiles)

**Files:**
- Create: `scripts/personal-data-collect.py`, `tests/test_personal_data_collect.py`
- Modify: `scripts/biome-iphone-screentime.py`
- Reference: `git show 46391de^:scripts/usage-collect.sh` (queries, paths, database locations, Safari sync nudge)

**Interfaces:**
- `day_bounds(day: date) -> tuple[float, float]`: local midnight to next local midnight, in CoreData seconds (Unix minus 978307200).
- `snapshot(src: Path, dest: Path) -> bool`: `sqlite3.Connection.backup` from a `mode=ro` URI; `False` if unreadable.
- `collect(day: date, snapshots: dict[str, Path]) -> dict[str, str]`: keys `screentime.csv`, `iphone-screentime.csv`, `safari-pages.csv`, `youtube.csv`, `podcasts.csv`; a source that fails or has no rows is absent. Columns are those of the old queries.
- `days_to_collect(last: date | None, today: date) -> list[date]`: oldest first.
- `post(url: str, token: str, payload: bytes) -> bool`: `urllib`, default TLS verification, `Authorization: Bearer`, 60 s timeout.
- `run(config: dict, dry_run: bool) -> int`: exit status.
- Config file `~/.config/personal-data/collector.env` (mode 600): `INGEST_URL`, `INGEST_TOKEN`. State in `~/.local/state/personal-data-collect/`: `last-date`, `spool/<date>.json`.
- In the biome script: `iphone_usage(day_start_cd: float, day_end_cd: float) -> list[tuple[str, int]]`.

- [ ] **Step 1: Write the failing tests** (`unittest`, temporary fixture databases, `TZ=Australia/Sydney`)

```python
def test_day_bounds_are_local(self):        # 2026-12-14 starts at 2026-12-13T13:00:00Z
def test_days_to_collect(self):             # None -> 3 days; last == today -> yesterday+today; 30 days ago -> 8 days (7 back + today)
def test_times_are_utc_with_z(self):        # safari visited_at and podcasts played_at match r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$"
def test_commas_and_newlines_round_trip(self):  # csv.DictReader gets the URL and title back unchanged
def test_unreadable_or_empty_source_is_left_out(self):  # filename not in collect(...)
def test_spool_is_sent_before_fresh_days(self):
def test_failed_post_is_spooled_and_last_date_not_advanced(self):
def test_dry_run_posts_nothing_and_prints_only_counts(self):
```

- [ ] **Step 2:** `python3 -m unittest discover tests` fails on the missing module.
- [ ] **Step 3:** Implement. Always include yesterday, so iPhone rows that sync late are not lost. Replayed spool files are deleted on success.
- [ ] **Step 4:** Tests pass. Commit: `feat: collect usage data for personal-data`.

Known limit: because yesterday is always re-sent, a source that stops can take up to a day longer than its threshold to alert.

### Task 3: Schedule and install (dotfiles)

**Files:**
- Create: `launchd/com.joeradford.personal-data-collect.plist`
- Modify: `install.sh`, `README.md`, `CLAUDE.md`

- [ ] **Step 1:** Plist runs `/opt/homebrew/bin/python3 <home>/scripts/personal-data-collect.py`, `StartInterval` 7200 and `RunAtLoad`. Logs to `/tmp/com.joeradford.personal-data-collect.{log,err}`.
- [ ] **Step 2:** `install.sh` links the script, `biome-iphone-screentime.py`, `scripts/lib` and the plist. The README records Full Disk Access for the Python binary (again after a Python upgrade).
- [ ] **Step 3:** `plutil -lint` on the plist passes; `zsh -n install.sh` is silent. Commit: `feat: schedule the personal-data collector`.

### Task 4: Deploy and verify

Each outward step needs the owner's go-ahead.

- [ ] **Step 1:** Merge both PRs. Pull on the server, `make build`, recreate `personal-data`, restart `prometheus`. Expected: the location series is present and `PersonalDataLocationStale` is not firing.
- [ ] **Step 2:** On the Mac run `install.sh`, then write `collector.env` by piping the token from the server into the file (never to the screen).
- [ ] **Step 3:** Owner grants Full Disk Access to the Python binary.
- [ ] **Step 4:** `--dry-run`: a row count for each of the five files. A zero for screen time or Safari means a permission or path problem.
- [ ] **Step 5:** Load the launchd job. Check row counts in `screen_time`, `safari_history`, `podcasts` and the four `last_arrival` times; check `launchctl list` shows exit status 0.
- [ ] **Step 6:** Next day, confirm a second scheduled run landed and no `PersonalData*` alert is firing.
