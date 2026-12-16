# Personal data service

Status: draft for review.

## Goal

Collect the owner's health, screen time, browsing, podcast and location history
on the home server, in a service that does not depend on any one consumer.
Grafana, Homepage, the kitchen kiosk and the Bede assistant are all readers.

This replaces item 3 (Mac collectors) of Bede's runtime design, and moves the
data half of `bede-data` out of the Bede repo. `bede-data` keeps only the
assistant's own state (schedules, memory, goals, task logs, sessions).

## Success criteria

1. Every source arrives for two weeks without manual intervention.
2. A source that stops arriving raises an alert.
3. Stopping or removing Bede has no effect on collection.
4. A database restore from the nightly dump has been tried once and works.

## Layout

| Part | Lives in |
|---|---|
| Service (`apps/personal-data/`) and `docker-compose.personal-data.yml` | this repo |
| Mac collector and its launchd job | dotfiles repo |
| iPhone health export (Health Auto Export app) | configured on the phone |
| Assistant tools that read the data | Bede repo |

Containers:

- `personal-data`: Python (FastAPI, psycopg, plain SQL), built locally by
  `make build` like `odd-jobs`.
- `personal-data-postgres`: PostgreSQL 17, data in
  `./data/personal-data/postgres`. Not shared with Immich.
- `personal-data-backup`: nightly `pg_dump` into
  `./data/personal-data/backups`, keeping 14.

The database sits on its own Docker network, joined only by the service, the
backup container and Grafana.

## Sources

| Source | Sent by | Notes |
|---|---|---|
| Health metrics, sleep, workouts, medications, mood | iPhone app | `POST /ingest/health` |
| Screen time (Mac, and iPhone usage synced to the Mac) | Mac collector | needs verifying on current macOS |
| Safari history, including the YouTube subset | Mac collector | |
| Podcasts | Mac collector | |
| Location | OwnTracks, already running | read live from the recorder, not copied |

Not collected: Claude Code session summaries, Bede session summaries, music.

Because location is not copied into the database, Grafana cannot graph it in
this design.

## Access

Routed at `data.${DOMAIN}` with the `admin-secure` middleware (home network and
VPN only). Three bearer tokens, set with `scripts/set-server-secret.sh`:

| Token | Allows | Held by |
|---|---|---|
| `PERSONAL_DATA_INGEST_TOKEN` | `POST /ingest/*` | collector, iPhone app |
| `PERSONAL_DATA_SUMMARY_TOKEN` | `GET /summary` | Homepage, kiosk backend |
| `PERSONAL_DATA_READ_TOKEN` | every `GET` | Bede |

Every data endpoint needs a token. An unset token disables what it protects.
Only `/health` (liveness) and `/metrics` are open, and `/metrics` is not routed
through Traefik and carries no data values, only arrival times and counts.

Grafana connects to the database as a read-only role. It can see all detail, so
its login is the protection; anonymous access stays off.

### Shared screens

`GET /summary?date=` returns daily totals only: steps, active energy, exercise
minutes, sleep hours and screen time per device. It never returns browsing,
titles, medications, mood or location. Homepage and the kiosk get this token
and no other, so a mistake in a widget cannot expose detail.

Summaries on Homepage are still visible to anyone on the home network, and on
the kiosk to anyone in the kitchen. Each panel chooses which figures to show.

## Read API

Moved from `bede-data`, same response shapes where practical:

- `/health-data/{sleep,activity,workouts,heart-rate,wellbeing,medications}`
- `/usage/{screen-time,safari,youtube,podcasts}`
- `/location/{summary,raw}` (reverse geocoding sends coordinates to Nominatim,
  as the current code does; results are cached)
- `/freshness`

## Storage

Same tables as today, with these changes:

- Dates become `date`, instants become `timestamptz`. "Date" means the local day
  in `TIMEZONE`. The Mac collector sends UTC instants.
- Unique keys that include a nullable column use `NULLS NOT DISTINCT`, so
  re-sent data does not duplicate.
- Uploads are idempotent. Screen time replaces the whole day per device; other
  sources upsert.
- Schema changes are numbered SQL files applied at startup.
- Sleep rows carry a `kind`: `segment` (one per stage interval, keyed by start
  time) or `night` (the per-stage total for a night). Stage names are lowercase:
  `core`, `deep`, `rem`, `awake`, `asleep`, `inbed`. Readers use segments for
  stage detail and night rows for totals, and never add the two together.

### Retention

Rows older than one year (by local day) are deleted from every table, by a job
inside the service that runs nightly. It also keeps the disk small on the mini
server. `/metrics` exposes the last successful run, and the same alert rule
fires if it has not run for 48 hours.

- Deleted data is gone from the live database at once, but stays in the nightly
  dumps until they rotate out (14 days).
- The one-year window is a single setting (`PERSONAL_DATA_RETENTION_DAYS`,
  default 365).
- Location is not covered, since it is not stored here. OwnTracks keeps its own
  history on its own terms.

## Mac collector

Restored from dotfiles history, with these changes:

- Certificate checking on (the old `curl -k` goes).
- Failed uploads are spooled under `~/.local/state/`, not `/tmp`, and replayed.
- The collector is a Python script; CSV comes from the `csv` module, replacing
  hand-escaped commas, and only Python needs Full Disk Access.
- Databases are read through SQLite's backup API, so recent rows held in the
  write-ahead log are included.
- Away from home and the VPN, uploads wait in the spool. A day is re-collected
  for up to 7 days.

Full Disk Access is granted per program; here that is Python.

## Monitoring

`/metrics` exposes the last arrival time per source and the last retention run.
Prometheus alerts when an
expected source is older than its threshold (screen time and Safari: 36 hours,
allowing for a sleeping Mac; health: 24 hours), and when the newest backup is
older than 36 hours. Podcasts and YouTube are not expected daily and do not
alert. Location alerts after 48 hours: the service reads the newest fix time
(never coordinates) from the OwnTracks recorder when Prometheus scrapes it.

## Testing

- Parsers and endpoints against a real PostgreSQL in CI. Running them locally
  needs a PostgreSQL; the dev machine has no Docker.
- Tests for each token: what it allows and what it refuses.
- A test that `/summary` returns only the listed fields.
- A test that retention deletes rows older than the window in every table and
  keeps newer ones.
- Collector: a dry-run mode that prints row counts and uploads nothing.

## Delivery

Each step is its own PR and leaves things working.

1. **Verify sources.** Check on the Mac that each can still be read, by row
   count only. If one cannot, change this spec before building.
2. **Service and ingest.** Containers, schema, ingest, backups, route, alerts.
3. **Collection.** Mac collector and launchd job; iPhone app pointed at the
   server.
4. **Read API.** Detail endpoints and `/summary`.
5. **Bede.** Remove ingest, health, usage, location and freshness from
   `bede-data`; point the `personal-data` tools at the new service; keep only
   the goal analytics. The data-based analytics flags are dropped for now.

The server's `bede-data` database holds no personal data (checked 2026-12-01),
so nothing needs migrating.

## Not included

- Grafana dashboards, Homepage tiles and kiosk panels: separate work once real
  data exists.
- Giving the model access. Deploying the `personal-data` tools to Bede is a
  separate decision, taken with the evening journal.
- Moving weather and air quality to `homepage-api`: a separate small change.
- Off-server backups.
