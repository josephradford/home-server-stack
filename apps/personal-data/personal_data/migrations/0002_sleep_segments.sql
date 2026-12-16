-- Sleep: keep every segment, and keep night totals apart from segments.
-- The old key (date, phase, source) kept one row per stage per day, so each new
-- segment overwrote the last. Capitalised rows are those collapsed segments; the
-- lowercase rows are night totals.
DELETE FROM sleep_phases WHERE phase ~ '^[A-Z]';

ALTER TABLE sleep_phases
    ADD COLUMN kind text NOT NULL DEFAULT 'segment' CHECK (kind IN ('segment', 'night'));
UPDATE sleep_phases SET kind = 'night', phase = lower(phase);

ALTER TABLE sleep_phases DROP CONSTRAINT sleep_phases_date_phase_source_key;
ALTER TABLE sleep_phases
    ADD CONSTRAINT sleep_phases_key UNIQUE NULLS NOT DISTINCT (date, phase, source, kind, start_time);
