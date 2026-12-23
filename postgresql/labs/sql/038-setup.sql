\set ON_ERROR_STOP on
BEGIN;
SET LOCAL search_path = pg_catalog;
SET LOCAL timezone = 'UTC';
SET LOCAL DateStyle = 'ISO, YMD';
SET LOCAL enable_partition_pruning = on;
SET LOCAL constraint_exclusion = off;
SET LOCAL max_parallel_workers_per_gather = 0;
SET LOCAL max_parallel_maintenance_workers = 0;
SET LOCAL maintenance_work_mem = '16MB';
SET LOCAL jit = off;
CREATE SCHEMA ch038;
CREATE TABLE ch038.events (
 event_id bigint NOT NULL,
 event_time timestamptz NOT NULL,
 tenant_id integer NOT NULL,
 payload text NOT NULL,
 PRIMARY KEY (event_id,event_time)
) PARTITION BY RANGE(event_time);
CREATE TABLE ch038.events_2026_01 PARTITION OF ch038.events
 FOR VALUES FROM ('2026-01-01 00:00:00+00') TO ('2026-02-01 00:00:00+00');
CREATE TABLE ch038.events_2026_02 PARTITION OF ch038.events
 FOR VALUES FROM ('2026-02-01 00:00:00+00') TO ('2026-03-01 00:00:00+00');
CREATE TABLE ch038.events_2026_03 PARTITION OF ch038.events
 FOR VALUES FROM ('2026-03-01 00:00:00+00') TO ('2026-04-01 00:00:00+00');
CREATE INDEX events_tenant_time_idx ON ch038.events(tenant_id,event_time);
INSERT INTO ch038.events(event_id,event_time,tenant_id,payload)
SELECT g, timestamptz '2026-01-01 00:00:00+00'+(g-1)*interval '10 minutes',
 g%100,md5(g::text)
FROM generate_series(1,9000) g;
ANALYZE ch038.events;
