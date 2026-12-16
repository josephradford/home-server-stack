# Sleep Segments Fix Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every sleep segment the iPhone sends is stored, night totals are kept apart from segments, and stage names are consistent, so nothing double counts.

**Architecture:** `sleep_phases` gets a `kind` column (`segment` or `night`) and a unique key that includes `kind` and `start_time`. The parser lowercases stage names to one set and sets `kind`. A numbered migration repairs existing rows.

**Tech Stack:** Python, PostgreSQL 17, plain SQL migrations (existing).

**Spec:** `docs/superpowers/specs/2026-12-01-personal-data-service-design.md` (Storage section; the spec said "same tables", which carried over a key that keeps one row per stage per day).

## The defect (found 2026-12-16 on the live server)

`sleep_phases` is unique on `(date, phase, source)`. A night has many segments per stage, so each new segment overwrites the last: one "Core", "Deep", "REM", "Awake" row per day survives, with a duration of seconds to minutes. The same night is also stored as lowercase night totals (`core`, `deep`, `rem`, `awake`, a 7h14m span), so any sum counts it twice.

## Global Constraints

- Stage names stored lowercase from one set: `core`, `deep`, `rem`, `awake`, `asleep`, `inbed`. An unrecognised name is kept, lowercased, never dropped.
- `kind = 'night'` for rows from aggregated sleep analyses (one per stage per night, `sleepStart` to `sleepEnd`); `kind = 'segment'` for individual phase entries.
- Uploads stay idempotent: re-sending a segment or a total changes nothing.
- Row counts and hours may be shown in checks; never print raw payloads.

## Review Focus

1. Two segments of the same stage on one night are both stored (the defect itself).
2. Re-sending the same export leaves the row count unchanged.
3. A night total and its segments never collide, and can be told apart by `kind`.
4. Stage name variants (`Core`, `asleepCore`, `HKCategoryValueSleepAnalysis.asleepREM`, `inBed`, `asleepUnspecified`) map to the set above; an unknown name is kept.
5. The migration on live data: capitalised (collapsed) rows are removed, lowercase rows become `night`, and it runs on an empty table.

---

### Task 1: Parser: one stage vocabulary and a `kind` (no database needed)

**Files:**
- Modify: `apps/personal-data/personal_data/ingest/health_parser.py` (`_extract_named_stages`, `_process_sleep`)
- Test: `apps/personal-data/tests/test_health_parser.py`

**Interfaces:**
- Produces: `normalise_phase(value: str) -> str`; every `sleep_phases` row dict gains `"kind": "night" | "segment"`. Rows from `aggregatedSleepAnalyses`, `sleepAnalyses` and data entries with named stage fields are `night`; rows from `sleepAnalysis` sub-arrays and entries with `value` and `startDate` are `segment`.

- [ ] **Step 1: Write the failing tests**, replacing the old expectations of `asleepCore` and similar names

```python
@pytest.mark.parametrize("raw,expected", [
    ("Core", "core"), ("HKCategoryValueSleepAnalysis.asleepCore", "core"), ("asleepDeep", "deep"),
    ("HKCategoryValueSleepAnalysis.asleepREM", "rem"), ("REM", "rem"), ("Awake", "awake"),
    ("inBed", "inbed"), ("HKCategoryValueSleepAnalysis.inBed", "inbed"),
    ("asleepUnspecified", "asleep"), ("asleep", "asleep"), ("Mystery", "mystery"),
])
def test_normalise_phase(raw, expected): ...

def test_aggregated_analyses_are_night_rows(): ...        # existing fixture, kind == "night", lowercase names
def test_unsummarised_phase_records_are_segments(): ...   # two "Core" entries same date, both returned, kind == "segment"
def test_inline_sleep_analysis_entries_are_segments(): ...
def test_unknown_phase_is_kept_not_dropped(): ...
```

- [ ] **Step 2:** Run `cd apps/personal-data && python -m pytest tests/test_health_parser.py -q`. Expected: the new tests FAIL (no `normalise_phase`, no `kind`) and the old `asleepCore` assertions fail.
- [ ] **Step 3:** Implement `normalise_phase` (strip the `HKCategoryValueSleepAnalysis.` prefix, lowercase, map `asleepcore/asleepdeep/asleeprem` to `core/deep/rem`, `asleepunspecified` to `asleep`, keep other names lowercased) and set `kind` where rows are built. Update the old tests' expected names.
- [ ] **Step 4:** The whole parser file passes. Commit: `fix(personal-data): one sleep stage vocabulary and a kind per row`.

### Task 2: Key, column and migration

**Files:**
- Create: `apps/personal-data/personal_data/migrations/0002_sleep_segments.sql`
- Modify: `apps/personal-data/personal_data/ingest/store.py` (`COLUMNS`, `KEYS` for `sleep_phases`)
- Test: `apps/personal-data/tests/test_ingest_health.py`, `apps/personal-data/tests/test_db.py` (need PostgreSQL; run in CI)

**Interfaces:**
- Consumes: Task 1's `kind` on each row dict.
- Produces: `sleep_phases.kind text NOT NULL DEFAULT 'segment' CHECK (kind IN ('segment','night'))`; `KEYS["sleep_phases"] = ["date", "phase", "source", "kind", "start_time"]`.

- [ ] **Step 1: Write the failing tests**

```python
def test_two_segments_of_one_stage_are_both_stored(client, conn): ...   # POST two unsummarised "Core" entries, count == 2
def test_resending_an_export_does_not_duplicate(client, conn): ...      # same POST twice, count unchanged
def test_night_total_and_segments_coexist(client, conn): ...            # one aggregated + one segment, same date and stage: 2 rows, kinds differ
def test_migration_0002_repairs_existing_rows(fresh_dsn): ...           # migrate to 0001 only, insert 'core' (night-sized) and 'Core' rows, apply 0002: 'Core' gone, 'core' has kind 'night'
def test_migration_0002_on_empty_table(fresh_dsn): ...
```

For the migration test, apply `0001_initial.sql` by hand, insert rows, then call `db.migrate`.

- [ ] **Step 2:** Run `make personal-data-test` (CI if the Mac has no PostgreSQL). Expected: FAIL (no `kind` column; second segment overwrites the first).
- [ ] **Step 3:** Write `0002_sleep_segments.sql`, in this order: delete rows whose `phase` starts with an uppercase letter (the collapsed segments); add `kind` (default `'segment'`) and set it to `'night'` for the remaining rows, lowercasing their `phase` (so `inBed` becomes `inbed`); drop the old unique constraint `sleep_phases_date_phase_source_key`; add `UNIQUE NULLS NOT DISTINCT (date, phase, source, kind, start_time)`. Update `COLUMNS` and `KEYS` in `store.py`.
- [ ] **Step 4:** Whole suite green. Commit: `fix(personal-data): keep every sleep segment and separate night totals`.

### Task 3: Spec and notes

**Files:** Modify the spec (Storage), `SERVICES.md` (one line).

- [ ] **Step 1:** In the spec's Storage section add: sleep rows carry `kind`; readers use `segment` rows for stage detail and `night` rows for totals, and never add the two together. In the Delivery section, record that step 4's sleep endpoint follows this rule.
- [ ] **Step 2:** Commit: `docs: sleep rows are segments or night totals`.

### Task 4: Deploy and verify (each outward step needs the owner's go-ahead)

- [ ] **Step 1:** Merge the PR. On the server, take a manual dump first (`docker exec personal-data-backup` with `pg_dump -Fc` to a dated file in `/backups`), then pull, `make build`, recreate `personal-data` (the migration runs at start). Expected: log shows migration `2` applied; `select kind, count(*) from sleep_phases group by 1` shows only `night` rows.
- [ ] **Step 2:** The owner reruns the iPhone sleep automation once with a wider date range, then back to Default. Expected: many `segment` rows per night; for last night, core plus deep plus rem segment hours are within 0.2 h of the `night` totals (about 7.0 h).
- [ ] **Step 3:** Rerun the same export. Expected: row count unchanged.
- [ ] **Step 4:** Update the memory note.
