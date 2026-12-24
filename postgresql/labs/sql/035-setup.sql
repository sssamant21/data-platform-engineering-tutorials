\set ON_ERROR_STOP on
SET search_path = pg_catalog;
SET timezone = 'UTC';
SET maintenance_work_mem = '16MB';
SET max_parallel_maintenance_workers = 0;
SET max_parallel_workers_per_gather = 0;
SET stats_fetch_consistency = 'snapshot';
BEGIN;
CREATE SCHEMA ch035 AUTHORIZATION lab_admin;
COMMENT ON SCHEMA ch035 IS :'tag';
CREATE TABLE ch035.events (
 id integer PRIMARY KEY,
 customer_id integer NOT NULL,
 status text NOT NULL,
 payload text NOT NULL
) WITH (fillfactor=80);
COMMENT ON TABLE ch035.events IS :'tag';
INSERT INTO ch035.events
SELECT g, g%1000, CASE WHEN g%3=0 THEN 'open' ELSE 'closed' END, repeat(md5(g::text),3)
FROM generate_series(1,100000) AS s(g) ORDER BY g;
CREATE INDEX events_customer_idx ON ch035.events(customer_id);
CREATE INDEX events_status_idx ON ch035.events(status);
ANALYZE ch035.events;
SELECT 'ch035'::regnamespace::oid AS ns, 'ch035.events'::regclass::oid AS tbl,
 'ch035.events_pkey'::regclass::oid AS pk, 'ch035.events_customer_idx'::regclass::oid AS cust,
 'ch035.events_status_idx'::regclass::oid AS status_oid, pg_backend_pid() AS worker \gset
COMMIT;
