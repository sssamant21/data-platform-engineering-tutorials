\set ON_ERROR_STOP on
SET search_path = pg_catalog;
SET timezone = 'UTC';
SET maintenance_work_mem = '16MB';
SET max_parallel_maintenance_workers = 0;
SET max_parallel_workers_per_gather = 0;
SET jit = off;
BEGIN;
CREATE SCHEMA ch033 AUTHORIZATION lab_admin;
COMMENT ON SCHEMA ch033 IS :'tag';
CREATE TABLE ch033.orders (
 id integer PRIMARY KEY,
 customer_id integer NOT NULL,
 status text NOT NULL,
 created_at timestamptz NOT NULL,
 amount numeric(12,2) NOT NULL
);
COMMENT ON TABLE ch033.orders IS :'tag';
INSERT INTO ch033.orders
SELECT g, (g-1)%1000+1,
 CASE WHEN ((g-1)/1000)%5=0 THEN 'open' ELSE 'closed' END,
 timestamptz '2026-01-01 00:00:00+00' + g * interval '1 minute',
 (g%20000)::numeric/100
FROM generate_series(1,100000) AS s(g) ORDER BY g;
ANALYZE ch033.orders;
SELECT 'ch033'::regnamespace::oid AS ns, 'ch033.orders'::regclass::oid AS tbl,
 'ch033.orders_pkey'::regclass::oid AS pk, pg_backend_pid() AS worker \gset
COMMIT;
\echo source
SELECT json_build_array(current_database(),current_user,pg_backend_pid(),:ns,:tbl,:pk,:'tag');
\echo truth
SELECT json_build_array(count(*),count(*) FILTER (WHERE status='open'),
 count(*) FILTER (WHERE customer_id=42),count(DISTINCT status)) FROM ch033.orders;
SELECT 1 / CASE WHEN count(*)=100000 AND count(DISTINCT status)=2
 AND count(*) FILTER (WHERE customer_id=42)=100 THEN 1 ELSE 0 END AS fixture_ok
FROM ch033.orders \gset
