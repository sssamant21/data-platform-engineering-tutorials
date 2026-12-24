\set ON_ERROR_STOP on
SET search_path = pg_catalog;
SET timezone = 'UTC';
SET maintenance_work_mem = '16MB';
SET max_parallel_maintenance_workers = 0;
SET max_parallel_workers_per_gather = 0;
SET stats_fetch_consistency = 'snapshot';
BEGIN;
CREATE SCHEMA ch036 AUTHORIZATION lab_admin;
COMMENT ON SCHEMA ch036 IS :'tag';
CREATE TABLE ch036.events (
 id integer PRIMARY KEY,
 tenant_id integer NOT NULL,
 status text NOT NULL,
 payload text NOT NULL
) WITH (fillfactor=80, autovacuum_vacuum_scale_factor=0.1);
COMMENT ON TABLE ch036.events IS :'tag';
INSERT INTO ch036.events
SELECT g, g%1000, CASE WHEN g%4=0 THEN 'open' ELSE 'closed' END, repeat(md5(g::text),2)
FROM generate_series(1,100000) AS s(g) ORDER BY g;
CREATE INDEX events_tenant_idx ON ch036.events(tenant_id);
ANALYZE ch036.events;
SELECT 'ch036'::regnamespace::oid AS ns, 'ch036.events'::regclass::oid AS tbl,
 'ch036.events_pkey'::regclass::oid AS pk, 'ch036.events_tenant_idx'::regclass::oid AS tenant, pg_backend_pid() AS worker \gset
COMMIT;
