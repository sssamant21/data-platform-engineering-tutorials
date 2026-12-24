\set ON_ERROR_STOP on
CREATE TABLE ch040.events_2026_04 PARTITION OF ch040.events
 FOR VALUES FROM ('2026-04-01 00:00:00+00') TO ('2026-05-01 00:00:00+00');
INSERT INTO ch040.events(event_id,event_time,tenant_id,payload) VALUES
 (12001,'2026-04-02 00:00:00+00',1,'future'),
 (12002,'2026-01-15 00:00:00+00',1,'late-arrival');
ANALYZE ch040.events;
\echo initial
\ir 040-sample.sql
\echo february
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY, FORMAT JSON)
SELECT event_id FROM ch040.events WHERE event_time>=timestamptz '2026-02-01 00:00+00'
 AND event_time<timestamptz '2026-03-01 00:00+00';
\echo all_months
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY, FORMAT JSON)
SELECT event_id FROM ch040.events;
ALTER TABLE ch040.events DETACH PARTITION ch040.events_2026_01;
\echo detached
\ir 040-sample.sql
\copy (SELECT event_id,event_time,tenant_id,payload FROM ch040.events_2026_01 ORDER BY event_id) TO 'january.csv' WITH (FORMAT csv, HEADER true)
ALTER TABLE ch040.events ATTACH PARTITION ch040.events_2026_01
 FOR VALUES FROM ('2026-01-01 00:00:00+00') TO ('2026-02-01 00:00:00+00');
ANALYZE ch040.events;
\echo restored
\ir 040-sample.sql
\echo january_after
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY, FORMAT JSON)
SELECT event_id FROM ch040.events WHERE event_time>=timestamptz '2026-01-01 00:00+00'
 AND event_time<timestamptz '2026-02-01 00:00+00';
