\set ON_ERROR_STOP on
SET search_path = pg_catalog;
SET timezone = 'UTC';
SET maintenance_work_mem = '16MB';
SET max_parallel_maintenance_workers = 0;
SET max_parallel_workers_per_gather = 0;
SET jit = off;
SET stats_fetch_consistency = 'snapshot';
BEGIN;
CREATE SCHEMA ch034 AUTHORIZATION lab_admin;
COMMENT ON SCHEMA ch034 IS :'tag';
CREATE TABLE ch034.events (
 id integer PRIMARY KEY,
 customer_id integer NOT NULL,
 occurred_at timestamptz NOT NULL,
 status text NOT NULL,
 payload text NOT NULL
) WITH (fillfactor=80);
COMMENT ON TABLE ch034.events IS :'tag';
INSERT INTO ch034.events
SELECT g,(g-1)%2000+1,
 timestamptz '2026-01-01 00:00:00+00' + g * interval '1 minute',
 CASE WHEN ((g-1)/2000)%5=0 THEN 'open' ELSE 'closed' END,
 repeat(md5(g::text),3)
FROM generate_series(1,100000) AS s(g) ORDER BY g;
CREATE INDEX events_customer_idx ON ch034.events (customer_id);
CREATE INDEX events_customer_time_idx ON ch034.events (customer_id, occurred_at DESC);
CREATE INDEX events_status_idx ON ch034.events (status);
ANALYZE ch034.events;
SELECT 'ch034'::regnamespace::oid AS ns, 'ch034.events'::regclass::oid AS tbl,
 'ch034.events_pkey'::regclass::oid AS pk, 'ch034.events_customer_idx'::regclass::oid AS cust,
 'ch034.events_customer_time_idx'::regclass::oid AS composite,
 'ch034.events_status_idx'::regclass::oid AS original, pg_backend_pid() AS worker,
 pg_get_indexdef('ch034.events_status_idx'::regclass) AS saved \gset
COMMIT;
