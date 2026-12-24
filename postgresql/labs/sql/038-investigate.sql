\set ON_ERROR_STOP on
\echo initial
\ir 038-sample.sql
\echo february
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY, FORMAT JSON)
SELECT event_id FROM ch038.events
WHERE event_time >= timestamptz '2026-02-01 00:00+00'
AND event_time < timestamptz '2026-03-01 00:00+00';
\echo all_months
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY, FORMAT JSON)
SELECT event_id FROM ch038.events;
ALTER TABLE ch038.events DETACH PARTITION ch038.events_2026_02;
\echo detached
\ir 038-sample.sql
-- Catch only the expected routing failure in a subtransaction.
DO $lab$
BEGIN
 INSERT INTO ch038.events VALUES (9001,timestamptz '2026-02-01 00:00+00',1,'probe');
 RAISE EXCEPTION 'February was unexpectedly routable';
EXCEPTION WHEN check_violation THEN
 NULL; -- This fixture has no user-defined CHECK constraints.
END;
$lab$;
\echo gap_rejected
SELECT count(*) FROM ch038.events WHERE event_time>=timestamptz '2026-02-01 00:00+00'
 AND event_time<timestamptz '2026-03-01 00:00+00';
ALTER TABLE ch038.events ATTACH PARTITION ch038.events_2026_02
 FOR VALUES FROM ('2026-02-01 00:00:00+00') TO ('2026-03-01 00:00:00+00');
ANALYZE ch038.events;
\echo restored
\ir 038-sample.sql
