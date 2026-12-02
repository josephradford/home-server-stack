# Personal Data Service: Core Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deliver delivery step 2 of the spec: the `personal-data` service with PostgreSQL, ingest endpoints, nightly backups, retention, Traefik route and alerts, running on the server with no readers yet.

**Architecture:** A FastAPI app (`apps/personal-data/personal_data/`) over psycopg 3 and plain SQL, with numbered migrations applied at startup. The wire formats are the ones the old Bede ingest used (`POST /ingest/health` with the Health Auto Export JSON; `POST /ingest/usage` with `{date, files: {name: csv}}`), so the restored Mac collector in step 3 needs no format change. Three bearer tokens exist from the start; only the ingest token has endpoints until step 4.

**Tech Stack:** Python 3.12, FastAPI, uvicorn, psycopg[binary] 3, prometheus_client, pytest, PostgreSQL 17, Docker Compose.

**Spec:** `docs/superpowers/specs/2026-12-01-personal-data-service-design.md`

**Port from:** `/Users/joeradford/dev/bede/bede-data/src/bede_data/ingest/{health_parser,usage_parser}.py` and `bede-data/tests/test_ingest_{health,usage}.py`. Copy, then adapt to the interfaces below. Do not change the parsing rules.

## Global Constraints

- Retention: rows older than one year by local day, nightly; setting `PERSONAL_DATA_RETENTION_DAYS`, default 365.
- Dates are `date` columns holding the local day in `TIMEZONE`; instants are `timestamptz`.
- Unique keys containing a nullable column use `NULLS NOT DISTINCT`.
- Uploads are idempotent. Screen time replaces the whole day per device; every other source upserts.
- Tokens: `PERSONAL_DATA_INGEST_TOKEN` (POST `/ingest/*`), `PERSONAL_DATA_SUMMARY_TOKEN` (GET `/summary`), `PERSONAL_DATA_READ_TOKEN` (every GET). An unset or empty token disables what it protects.
- Only `/health` and `/metrics` are open. `/metrics` is not routed through Traefik and carries no data values.
- Route `data.${DOMAIN}` with `admin-secure`.
- Not collected: Claude Code sessions, Bede sessions, music. Files with those names in an upload are ignored.
- Database on its own Docker network (service, backup, Grafana). Postgres data in `./data/personal-data/postgres`, backups in `./data/personal-data/backups`, keep 14.
- Alert thresholds: screen time (Mac and iPhone) and Safari 36 h, health 24 h, newest backup 36 h, retention run 48 h. Podcasts and YouTube do not alert.
- No secrets in the repo. Tokens and passwords are set with `scripts/set-server-secret.sh`, which requires each variable to be listed in `.env.example`.

## Review Focus

1. Re-sending the same upload creates no duplicates, including rows where a key column is NULL (tested in Tasks 3 and 4).
2. A request with no token, a wrong token, an empty `Bearer ` token, or a token whose variable is unset is refused with 401; the summary and read tokens cannot ingest (Task 2).
3. A screen-time upload for one device with fewer rows than before replaces that device's day only; an upload with zero rows for a device leaves its existing day alone (Task 4).
4. Retention keeps a row exactly `days` old and deletes the day before it, in every table, including a table whose date is a `timestamptz` (Task 5).
5. An empty or missing backup directory exports no backup timestamp, and the alert expression still fires (Tasks 6 and 7).

---

## File Structure

```
apps/personal-data/
  Dockerfile                 python:3.12-slim, uvicorn factory, single process
  requirements.txt           fastapi, uvicorn, psycopg[binary], prometheus-client
  requirements-dev.txt       -r requirements.txt, pytest, httpx
  pytest.ini
  scripts/with-postgres.sh   starts a throwaway local PostgreSQL, runs a command, stops it
  backup/backup.sh           nightly pg_dump loop for the backup container
  personal_data/
    config.py                Settings (env), read once
    db.py                    connect(), migrate(), pool helpers
    migrations/0001_initial.sql
    auth.py                  require_token(scope) dependency
    timeutil.py              parse_instant(), local_date()
    ingest/health_parser.py  ported
    ingest/usage_parser.py   ported (screen time, safari, youtube, podcasts only)
    ingest/store.py          upsert_rows(), replace_day(), record_arrival()
    ingest/router.py         POST /ingest/health, POST /ingest/usage
    retention.py             purge(conn, days, today) and the nightly loop
    metrics.py               /metrics collectors
    main.py                  create_app() factory, /health, lifespan
  tests/                     one test file per module above, conftest.py
docker-compose.personal-data.yml
```

---

### Task 1: Scaffold, database layer, schema, test harness

**Files:**
- Create: everything under `apps/personal-data/` named above except the modules of later tasks; `personal_data/{config,db}.py`, `migrations/0001_initial.sql`, `scripts/with-postgres.sh`, `tests/{conftest,test_db}.py`, `.github/workflows/test-personal-data.yml`
- Modify: `Makefile` (add `personal-data-test`, help line, `.PHONY`)

**Interfaces:**
- Produces: `Settings` dataclass in `config.py` with `database_url: str`, `timezone: str`, `ingest_token`, `summary_token`, `read_token` (all `str`, `""` when unset), `retention_days: int`, `backup_dir: str`; `get_settings() -> Settings`.
- Produces: `db.connect(dsn: str) -> psycopg.Connection` (dict rows, autocommit off); `db.migrate(conn) -> list[int]` returning the versions applied this call.
- Produces: fixture `conn` (a connection to a fresh empty database, migrated) and fixture `dsn` in `tests/conftest.py`, reading `PERSONAL_DATA_TEST_DSN` (a server DSN; each test session creates and drops its own database).

- [ ] **Step 1: Write the failing test** in `tests/test_db.py`: `test_migrate_creates_all_tables` asserts that after `migrate`, tables `health_metrics, sleep_phases, workouts, state_of_mind, medications, screen_time, safari_history, youtube_history, podcasts, source_arrivals, job_runs, schema_version` exist; `test_migrate_is_idempotent` asserts a second call returns `[]`; `test_nulls_not_distinct` inserts the same `health_metrics` row twice with `source=NULL` and `recorded_at=NULL` via `INSERT ... ON CONFLICT DO NOTHING` and asserts one row.
- [ ] **Step 2: Run to verify it fails.** `make personal-data-test` (after Step 3's script exists) fails with import error for `personal_data.db`.
- [ ] **Step 3: Write `scripts/with-postgres.sh`**: if `PERSONAL_DATA_TEST_DSN` is already set, just `exec "$@"` (CI path). Otherwise `initdb` into `mktemp -d`, start with `pg_ctl` on a unix socket in that directory, export `PERSONAL_DATA_TEST_DSN="host=<dir> dbname=postgres"`, run `"$@"`, stop and delete on exit via `trap`. Needs PostgreSQL 17 binaries on `PATH`; the script prints `brew install postgresql@17` if `initdb` is missing. Add `make personal-data-test` running `cd apps/personal-data && python3 -m venv .venv && .venv/bin/pip install -q -r requirements-dev.txt && scripts/with-postgres.sh .venv/bin/python -m pytest -q`.
- [ ] **Step 4: Implement `config.py`, `db.py`, `conftest.py` and `0001_initial.sql`.** Tables are the bede tables for health_metrics, sleep_phases, workouts, state_of_mind, medications, screen_time, safari_history, youtube_history, podcasts with these changes: `id bigint generated always as identity primary key`; `date date not null`; every `*_at` / `start_time` / `end_time` column `timestamptz`; unique keys as in bede but `NULLS NOT DISTINCT`. `source_arrivals(source text primary key, last_arrival timestamptz not null, last_rows integer not null default 0)` seeded with `health, screen_time_mac, screen_time_iphone, safari, youtube, podcasts` at `now()` so alerts count from deploy. `job_runs(job text primary key, last_success timestamptz not null)` seeded with `retention` at `now()`. Index `(date)` on every data table and `(visited_at)`/`(played_at)` where present. `migrate` applies `migrations/NNNN_*.sql` in order inside one transaction each, recording `schema_version(version int primary key, applied_at timestamptz default now())`, and takes `pg_advisory_lock` so two starts cannot race.
- [ ] **Step 5: Run `make personal-data-test`.** Expected: 3 passed.
- [ ] **Step 6: Create `.github/workflows/test-personal-data.yml`**: on push to main and PRs touching `apps/personal-data/**`; a `postgres:17` service container; set `PERSONAL_DATA_TEST_DSN=postgresql://postgres:postgres@localhost:5432/postgres`; install `requirements-dev.txt`; `pytest -q`.
- [ ] **Step 7: Commit** `feat(personal-data): scaffold service, schema and test harness`.

---

### Task 2: Token authentication

**Files:**
- Create: `personal_data/auth.py`, `tests/test_auth.py`

**Interfaces:**
- Consumes: `Settings` from Task 1.
- Produces: `require_token(*scopes: str) -> Callable`, a FastAPI dependency factory; each scope is `"ingest"`, `"summary"` or `"read"`, and the request passes if its token matches any listed scope. `/summary` will use `require_token("summary", "read")`. Raises `HTTPException(401)` with `WWW-Authenticate: Bearer`.

- [ ] **Step 1: Write failing tests** against a tiny app built in the test with one route per scope. Cases: correct token returns 200 for its own scope; each other scope's token returns 401 on it; missing header, `Authorization: Bearer ` (empty), wrong value, and a different scheme all return 401; with the scope's setting empty, even `Bearer ` with empty value returns 401; the read token passes a route declared `("summary","read")`; the summary token cannot pass `("read",)`.
- [ ] **Step 2: Run; expect failure** (module missing).
- [ ] **Step 3: Implement `require_token`.** Use `hmac.compare_digest` on encoded bytes, never compare against an empty configured value, and read settings at request time through `get_settings()` so tests can override via `app.dependency_overrides` or monkeypatched env.
- [ ] **Step 4: Run; expect all pass.**
- [ ] **Step 5: Commit** `feat(personal-data): bearer-token scopes`.

---

### Task 3: Health ingest

**Files:**
- Create: `personal_data/timeutil.py`, `personal_data/ingest/{__init__,health_parser,store,router}.py`, `personal_data/main.py`, `tests/{test_timeutil,test_health_parser,test_ingest_health}.py`

**Interfaces:**
- Consumes: `require_token`, `connect`, fixture `conn`.
- Produces: `timeutil.parse_instant(value: str, tz: str) -> datetime | None` (aware; ISO 8601 with offset or `Z`; a naive string is read as local time in `tz`; unparseable returns `None`); `timeutil.local_date(instant: datetime, tz: str) -> date`.
- Produces: `store.upsert_rows(conn, table: str, rows: list[dict], conflict_cols: list[str]) -> int` (`INSERT ... ON CONFLICT (...) DO UPDATE SET` the non-key columns; the table and column names must be checked against an allow-list of the known tables and the row's keys, never interpolated from the request); `store.replace_day(conn, table: str, day: date, device: str, rows: list[dict]) -> int` (does nothing and returns 0 for empty `rows`); `store.record_arrival(conn, source: str, rows: int) -> None` (sets `last_arrival = now()`, `last_rows`).
- Produces: `main.create_app(settings: Settings | None = None) -> FastAPI` with `GET /health` returning `{"status": "ok"}` after a `SELECT 1`; router mounted at `/ingest`. Each request opens its own connection from `settings.database_url`.
- Produces: `parse_health_payload(payload: dict, tz: str) -> dict[str, list[dict]]` with the same keys as the bede version, values converted to `date`/aware `datetime`.

- [ ] **Step 1: Port `health_parser.py` and its tests**, adapting dates and instants to `date` and aware `datetime`, and write `test_timeutil.py` for: `Z` suffix, `+11:00` offset, naive string in `Australia/Sydney`, and garbage returning `None`; `local_date` of `2026-12-01T14:00:00Z` in Sydney is `2026-12-02`.
- [ ] **Step 2: Write failing endpoint tests** in `test_ingest_health.py` using the bede sample payloads: 401 without the ingest token; a valid payload returns `{"status":"ok","records":N}` and fills `health_metrics`, `sleep_phases`, `workouts`, `medications`, `state_of_mind`; posting the identical payload twice leaves row counts unchanged (include a metric whose `source` is absent, so the key has NULL); `source_arrivals.last_arrival` for `health` moves forward; an empty `{}` payload returns 200 with `records: 0` and does not move `last_arrival`; a body that is not a JSON object returns 422.
- [ ] **Step 3: Run; expect failure.**
- [ ] **Step 4: Implement `store.py`, `router.py` (`POST /ingest/health`, dependency `require_token("ingest")`, single transaction, commit at end), `main.py`.**
- [ ] **Step 5: Run; expect all pass.**
- [ ] **Step 6: Commit** `feat(personal-data): health ingest`.

---

### Task 4: Usage ingest

**Files:**
- Create: `personal_data/ingest/usage_parser.py`, `tests/{test_usage_parser,test_ingest_usage}.py`
- Modify: `personal_data/ingest/router.py`

**Interfaces:**
- Consumes: Task 3 `store.*`, `timeutil.*`.
- Produces: `parse_usage_payload(payload: dict, tz: str) -> dict[str, list[dict]]` with keys `screen_time, safari_history, youtube_history, podcasts`; files named for sessions or music are ignored. Input shape: `{"date": "YYYY-MM-DD", "files": {"screentime.csv": "...", "iphone-screentime.csv": "...", "safari*.csv": "...", "youtube*.csv": "...", "podcasts*.csv": "..."}}` exactly as the bede parser accepts.
- Produces: `POST /ingest/usage` (ingest token) returning `{"status":"ok","records":N}`. Freshness sources: `screentime.csv` marks `screen_time_mac`, `iphone-screentime.csv` marks `screen_time_iphone`, a `safari*` file marks `safari`, `youtube*` marks `youtube`, `podcasts*` marks `podcasts`. A file present with zero data rows still marks its source (the collector ran and found nothing).

- [ ] **Step 1: Port `usage_parser.py` and tests** (drop the sessions and music parsers and their tests). Add parser tests for: a leading UTF-8 BOM; a quoted title containing commas and a newline; a row with an unparseable `visited_at` is skipped, not fatal.
- [ ] **Step 2: Write failing endpoint tests:** 401 without the ingest token and with the read token; screen time for Mac and iPhone on one day stored under their devices; re-sending a day with fewer app rows leaves only the new rows for that device and the other device untouched; sending a file with only a header row for a device leaves that device's existing day in place but still marks its arrival; Safari, YouTube and podcast rows upsert (second identical post changes no counts); a `claude-sessions.csv` file in the upload is accepted and ignored; `date` missing or not `YYYY-MM-DD` returns 422.
- [ ] **Step 3: Run; expect failure.**
- [ ] **Step 4: Implement the endpoint.** Screen time uses `replace_day` per device present with rows; everything else uses `upsert_rows` with the table's unique key columns.
- [ ] **Step 5: Run; expect all pass.**
- [ ] **Step 6: Commit** `feat(personal-data): usage ingest`.

---

### Task 5: Retention

**Files:**
- Create: `personal_data/retention.py`, `tests/test_retention.py`
- Modify: `personal_data/main.py` (start the nightly loop in the lifespan)

**Interfaces:**
- Produces: `retention.purge(conn, days: int, today: date) -> dict[str, int]` (rows deleted per table); deletes where `date < today - days` from every data table, and records `job_runs.last_success = now()` for `retention`. `retention.run_forever(settings)` async loop that sleeps until 03:00 local time, runs `purge` with today's local date, logs the counts (numbers only, never row content) and survives exceptions by logging and trying again the next night.

- [ ] **Step 1: Write failing tests:** rows at exactly `days` old are kept and rows one day older are deleted, in each of the nine data tables; `purge` returns per-table counts; `job_runs.last_success` advances; `days=0` or negative raises `ValueError` rather than deleting everything.
- [ ] **Step 2: Run; expect failure.**
- [ ] **Step 3: Implement `purge`** with a fixed list of table names (no interpolation from input) and `run_forever` using `zoneinfo`; start it as a background task in the app lifespan and cancel on shutdown.
- [ ] **Step 4: Run; expect all pass.**
- [ ] **Step 5: Commit** `feat(personal-data): one-year retention`.

---

### Task 6: Metrics

**Files:**
- Create: `personal_data/metrics.py`, `tests/test_metrics.py`
- Modify: `personal_data/main.py` (mount `/metrics`)

**Interfaces:**
- Produces: `GET /metrics` (no token) in Prometheus text format with: `personal_data_last_arrival_timestamp_seconds{source}` for each row of `source_arrivals`; `personal_data_last_retention_success_timestamp_seconds`; `personal_data_last_backup_timestamp_seconds` from the newest file's mtime in `settings.backup_dir`, **omitted** when the directory is missing or empty. Computed at scrape time with a custom collector; no data values, only times.

- [ ] **Step 1: Write failing tests:** a seeded arrival appears with its source label and epoch seconds; no backup directory and an empty directory both omit the backup metric; with two files the newer mtime is reported; the output contains no row content from any data table (insert a recognizable domain into `safari_history` and assert it is absent).
- [ ] **Step 2: Run; expect failure.**
- [ ] **Step 3: Implement the collector and mount it.**
- [ ] **Step 4: Run; expect all pass.**
- [ ] **Step 5: Commit** `feat(personal-data): metrics for arrivals, retention and backups`.

---

### Task 7: Container, compose, backups, route, alerts, docs

**Files:**
- Create: `apps/personal-data/Dockerfile`, `apps/personal-data/backup/backup.sh`, `docker-compose.personal-data.yml`
- Modify: `Makefile` (add the compose file to `COMPOSE`, add `logs-personal-data` as the odd-jobs targets do), `.env.example`, `monitoring/prometheus/prometheus.yml`, `monitoring/prometheus/alert_rules.yml`, `config/homepage/services-template.yaml`, `SERVICES.md`, `CLAUDE.md` (compose list); also any other place that enumerates compose files (find with `grep -rn "docker-compose.jobs.yml" --include='*' . | grep -v '^./docs'`)

**Interfaces:**
- Compose services: `personal-data` (built from `./apps/personal-data`, on `homeserver` and `personal-data-db`), `personal-data-postgres` (`postgres:17`, `user: "${PUID}:${PGID}"`, on `personal-data-db` only, healthcheck `pg_isready`), `personal-data-backup` (`postgres:17`, runs `backup.sh`, on `personal-data-db`, backups mounted rw, nothing else). Network `personal-data-db`: internal, named `home-server-stack_personal-data-db`. Grafana is added to this network in `docker-compose.monitoring.yml`.
- `.env.example` additions with comments: `PERSONAL_DATA_INGEST_TOKEN`, `PERSONAL_DATA_SUMMARY_TOKEN`, `PERSONAL_DATA_READ_TOKEN`, `PERSONAL_DATA_POSTGRES_PASSWORD`, `PERSONAL_DATA_RETENTION_DAYS=365`.
- `backup.sh`: loop; at 02:30 `TZ` each night `pg_dump -Fc` to `personal-data-YYYY-MM-DD.dump.tmp`, rename on success, then delete all but the newest 14 `*.dump`; log success or failure; a failed dump never deletes anything.
- Traefik rule: `Host(\`data.${DOMAIN}\`) && !PathPrefix(\`/metrics\`)`, `admin-secure`. Prometheus scrapes `personal-data:8080/metrics` directly.
- Alert rules (group next to `OddJobsStale`), each `for: 1h` unless noted: `PersonalDataHealthStale` (`time() - personal_data_last_arrival_timestamp_seconds{source="health"} > 24*3600`), `PersonalDataUsageStale` (same with `source=~"screen_time_mac|screen_time_iphone|safari"` and 36 h), `PersonalDataBackupStale` (`time() - personal_data_last_backup_timestamp_seconds > 36*3600 or absent(personal_data_last_backup_timestamp_seconds)`), `PersonalDataRetentionStale` (48 h), `PersonalDataDown` (`up{job="personal-data"} == 0`, `for: 10m`).

- [ ] **Step 1: Write the Dockerfile** (as odd-jobs: slim image, single uvicorn process, `--factory`, port 8080, healthcheck on `/health`) and `backup.sh`.
- [ ] **Step 2: Write `docker-compose.personal-data.yml`**, add it to `COMPOSE` in the Makefile and to every other enumeration found by the grep, and add the Grafana network entry.
- [ ] **Step 3: Add env vars, Prometheus scrape job and the five alert rules** (include a comment explaining that a missing backup file must still alert).
- [ ] **Step 4: Add the Homepage entry and `SERVICES.md` section**, following the odd-jobs entries; add the compose file to the list in `CLAUDE.md`.
- [ ] **Step 5: Validate.** Run `make validate` on the server (no Docker on the Mac) and `promtool check rules monitoring/prometheus/alert_rules.yml` if available (otherwise `docker run --rm --entrypoint promtool -v ... prom/prometheus check rules ...` on the server). Expected: both pass.
- [ ] **Step 6: Commit and open the PR** for Tasks 1 to 7 (`feat(personal-data): service, schema, ingest, backups and alerts`). Do not deploy until CI is green and the PR is merged.

---

### Task 8: Deploy, restore test and end-to-end check (on the server, after merge)

**Files:** none (a short "Restore" section added to `SERVICES.md` in a small follow-up commit).

- [ ] **Step 1: One-time prep on the server:** `mkdir -p data/personal-data/postgres data/personal-data/backups && chown -R ${PUID}:${PGID} data/personal-data`. Then set the five secrets with `scripts/set-server-secret.sh` (tokens and password: random 32+ characters; the script only prompts, so generate them with `openssl rand -hex 24` on the Mac and paste at the hidden prompt, never into chat).
- [ ] **Step 2: Pull main, `make build`, start `personal-data-postgres`, `personal-data`, `personal-data-backup`.** Expected: all healthy; logs show migration `1` applied; `GET /health` over `https://data.<domain>/health` returns ok from the LAN; `https://data.<domain>/metrics` is refused by Traefik (404).
- [ ] **Step 3: Token check from the Mac:** `POST /ingest/usage` with `{"date":"2026-12-02","files":{}}` and the ingest token returns `records: 0`; the same with no token returns 401. Row counts only; never print payload contents.
- [ ] **Step 4: Backup check:** trigger one dump by running `backup.sh` once manually in the backup container, confirm a `.dump` file exists and `personal_data_last_backup_timestamp_seconds` appears in Prometheus.
- [ ] **Step 5: Restore test (success criterion 4):** restore that dump into a throwaway database with `pg_restore --create --dbname postgres` against a temporary second database name, compare table row counts to the live database, drop the throwaway. Record the commands in `SERVICES.md` under "Restore".
- [ ] **Step 6: Confirm Prometheus shows the `personal-data` target up** and that no alert is firing.
- [ ] **Step 7:** Update the memory note and tell the user step 2 is done and step 3 (collector) is next.

---

## Self-Review

**Spec coverage:** layout and containers (Tasks 1, 7); sources health and usage ingest (3, 4); three tokens and open endpoints (2, 6, 7); read-only Grafana network (7; the read-only database role and datasource come with step 4 and the dashboards, since no endpoint or dashboard uses them yet); storage rules and migrations (1, 3, 4); retention (5); monitoring and alerts (6, 7); testing against real PostgreSQL (1); restore tried once (8). Location, Mac collector, read API, `/summary` and Bede cleanup belong to steps 3 to 5 and are not in this plan.

**Gap to confirm with the user:** the spec says Grafana connects as a read-only role, but nothing in step 2 can be graphed yet. This plan joins Grafana to the network only; creating the role and datasource is left to step 4.

**Type consistency:** `require_token(*scopes)` is used with a single scope in Tasks 3 and 4 and with several in Task 2's tests; `store.upsert_rows` and `replace_day` are defined in Task 3 and consumed in Task 4; `source_arrivals` and `job_runs` are created in Task 1 and read in Tasks 3, 4, 5 and 6.
