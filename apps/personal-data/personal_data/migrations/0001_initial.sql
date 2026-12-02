-- Dates are the local day in TIMEZONE; instants are timestamptz.
-- Keys that include a nullable column use NULLS NOT DISTINCT so re-sent rows
-- do not duplicate.

CREATE TABLE health_metrics (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    date        date NOT NULL,
    metric      text NOT NULL,
    value       double precision NOT NULL,
    source      text,
    recorded_at timestamptz,
    UNIQUE NULLS NOT DISTINCT (date, metric, source, recorded_at)
);

CREATE TABLE sleep_phases (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    date        date NOT NULL,
    phase       text NOT NULL,
    hours       double precision NOT NULL,
    start_time  timestamptz,
    end_time    timestamptz,
    source      text,
    UNIQUE NULLS NOT DISTINCT (date, phase, source)
);

CREATE TABLE workouts (
    id               bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    date             date NOT NULL,
    workout_type     text NOT NULL,
    duration_minutes double precision,
    active_energy_kj double precision,
    avg_heart_rate   double precision,
    max_heart_rate   double precision,
    start_time       timestamptz,
    UNIQUE NULLS NOT DISTINCT (date, start_time)
);

CREATE TABLE state_of_mind (
    id                     bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    date                   date NOT NULL,
    valence                double precision,
    kind                   text,
    valence_classification text,
    labels                 text,
    associations           text,
    recorded_at            timestamptz,
    UNIQUE NULLS NOT DISTINCT (date, recorded_at)
);

CREATE TABLE medications (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    date        date NOT NULL,
    medication  text NOT NULL,
    quantity    double precision,
    unit        text,
    recorded_at timestamptz,
    status      text,
    UNIQUE NULLS NOT DISTINCT (date, medication, recorded_at)
);

CREATE TABLE screen_time (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    date       date NOT NULL,
    device     text NOT NULL,
    entry_type text NOT NULL,
    name       text NOT NULL,
    seconds    integer NOT NULL,
    UNIQUE (date, device, entry_type, name)
);

CREATE TABLE safari_history (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    date       date NOT NULL,
    device     text NOT NULL,
    domain     text,
    title      text,
    url        text NOT NULL,
    visited_at timestamptz NOT NULL,
    UNIQUE (url, visited_at)
);

CREATE TABLE youtube_history (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    date       date NOT NULL,
    title      text,
    url        text NOT NULL,
    visited_at timestamptz NOT NULL,
    UNIQUE (url, visited_at)
);

CREATE TABLE podcasts (
    id               bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    date             date NOT NULL,
    podcast          text NOT NULL,
    episode          text NOT NULL,
    duration_seconds integer,
    playhead_seconds integer DEFAULT 0,
    play_count       integer DEFAULT 0,
    played_at        timestamptz NOT NULL,
    UNIQUE (episode, played_at)
);

CREATE INDEX ON health_metrics (date);
CREATE INDEX ON sleep_phases (date);
CREATE INDEX ON workouts (date);
CREATE INDEX ON state_of_mind (date);
CREATE INDEX ON medications (date);
CREATE INDEX ON screen_time (date);
CREATE INDEX ON safari_history (date);
CREATE INDEX ON youtube_history (date);
CREATE INDEX ON podcasts (date);

-- When each source last sent anything. Seeded with now() so an alert counts
-- from the day of deploy even if a source never arrives.
CREATE TABLE source_arrivals (
    source       text PRIMARY KEY,
    last_arrival timestamptz NOT NULL,
    last_rows    integer NOT NULL DEFAULT 0
);
INSERT INTO source_arrivals (source, last_arrival) VALUES
    ('health', now()), ('screen_time_mac', now()), ('screen_time_iphone', now()),
    ('safari', now()), ('youtube', now()), ('podcasts', now());

CREATE TABLE job_runs (
    job          text PRIMARY KEY,
    last_success timestamptz NOT NULL
);
INSERT INTO job_runs (job, last_success) VALUES ('retention', now());
