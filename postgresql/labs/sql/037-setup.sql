\set ON_ERROR_STOP on
SET search_path = pg_catalog;
SET timezone = 'UTC';
SET stats_fetch_consistency = 'snapshot';
SET max_parallel_workers_per_gather = 0;
SET max_parallel_maintenance_workers = 0;
SET maintenance_work_mem = '16MB';
SET jit = off;
BEGIN;
CREATE SCHEMA ch037 AUTHORIZATION lab_admin;
COMMENT ON SCHEMA ch037 IS :'tag';
CREATE TABLE ch037.orders (
 id integer PRIMARY KEY,
 customer_id integer NOT NULL,
 status text COLLATE "C" NOT NULL,
 created_at timestamptz NOT NULL,
 payload text NOT NULL
);
COMMENT ON TABLE ch037.orders IS :'tag';
INSERT INTO ch037.orders
SELECT g,g%2000,CASE WHEN ((g-1)/2000)%5=0 THEN 'open' ELSE 'closed' END,
 timestamptz '2026-01-01 00:00:00+00'+g*interval '1 minute',repeat(md5(g::text),3)
FROM generate_series(1,100000) AS s(g) ORDER BY g;
CREATE INDEX orders_customer_time_idx ON ch037.orders(customer_id,created_at DESC);
ANALYZE ch037.orders;
COMMIT;
