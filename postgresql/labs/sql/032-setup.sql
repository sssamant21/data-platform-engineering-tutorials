\set ON_ERROR_STOP on
SET search_path = pg_catalog;
SET timezone = 'UTC';
SET jit = off;
SET max_parallel_workers_per_gather = 0;
SET work_mem = '4MB';
SET maintenance_work_mem = '16MB';
SET enable_seqscan = on;
SET enable_bitmapscan = on;
SET enable_indexscan = on;
SET enable_indexonlyscan = on;
BEGIN;
CREATE TEMP TABLE ch032_orders (
 id integer PRIMARY KEY,
 tenant_id integer NOT NULL,
 created_at timestamptz NOT NULL,
 status text COLLATE "C" NOT NULL,
 amount numeric(12,2) NOT NULL,
 email text COLLATE "C" NOT NULL
) ON COMMIT PRESERVE ROWS;
INSERT INTO pg_temp.ch032_orders
SELECT g, (g-1)%100+1,
 timestamptz '2026-01-01 00:00:00+00' + g * interval '1 minute',
 CASE WHEN ((g-1)/100)%20=0 THEN 'open' ELSE 'closed' END,
 (g%10000)::numeric/100, 'User'||(g%2000)||'@example.test'
FROM generate_series(1,100000) AS s(g) ORDER BY g;
ANALYZE pg_temp.ch032_orders;
COMMIT;
\echo truth
SELECT json_build_array(count(*),
 (SELECT count(*) FROM (SELECT tenant_id FROM pg_temp.ch032_orders
  GROUP BY tenant_id HAVING count(*)=1000 AND count(*) FILTER (WHERE status='open')=50) t),
 count(*) FILTER (WHERE tenant_id=7 AND created_at>=timestamptz '2026-02-01 00:00+00'),
 count(*) FILTER (WHERE email='user1@example.test'),
 count(*) FILTER (WHERE lower(email)='user1@example.test'),
 pg_relation_size('pg_temp.ch032_orders'::regclass))
FROM pg_temp.ch032_orders;
