\set ON_ERROR_STOP on
\echo initial
SELECT json_object_agg(c.relname,json_build_array(pg_relation_size(c.oid),
 i.indisvalid,i.indisready,i.indislive,i.indnkeyatts,i.indnatts,pg_get_indexdef(c.oid)))
FROM pg_index i JOIN pg_class c ON c.oid=i.indexrelid
WHERE i.indrelid='pg_temp.ch032_orders'::regclass;
\echo baseline
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY, FORMAT JSON) SELECT id, amount FROM pg_temp.ch032_orders WHERE tenant_id=7 AND created_at>=timestamptz '2026-02-01 00:00+00' ORDER BY created_at DESC LIMIT 20;
CREATE INDEX tenant_time ON pg_temp.ch032_orders (tenant_id, created_at DESC);
\echo composite
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY, FORMAT JSON) SELECT id, amount FROM pg_temp.ch032_orders WHERE tenant_id=7 AND created_at>=timestamptz '2026-02-01 00:00+00' ORDER BY created_at DESC LIMIT 20;
\echo time_only
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY, FORMAT JSON) SELECT id FROM pg_temp.ch032_orders WHERE created_at>=timestamptz '2026-03-11 10:21+00';
\echo open_before
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY, FORMAT JSON) SELECT id FROM pg_temp.ch032_orders WHERE tenant_id=1 AND status='open' ORDER BY created_at DESC LIMIT 20;
CREATE INDEX open_time ON pg_temp.ch032_orders (tenant_id, created_at DESC) WHERE status='open';
\echo literal_open
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY, FORMAT JSON) SELECT id FROM pg_temp.ch032_orders WHERE tenant_id=1 AND status='open' ORDER BY created_at DESC LIMIT 20;
\echo literal_closed
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY, FORMAT JSON) SELECT id FROM pg_temp.ch032_orders WHERE tenant_id=1 AND status='closed' ORDER BY created_at DESC LIMIT 20;
PREPARE status_query(integer,text) AS SELECT id FROM pg_temp.ch032_orders WHERE tenant_id=$1 AND status=$2 ORDER BY created_at DESC LIMIT 20;
SET plan_cache_mode = force_custom_plan;
\echo custom
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY, FORMAT JSON) EXECUTE status_query(1,'open');
SET plan_cache_mode = force_generic_plan;
\echo generic
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY, FORMAT JSON) EXECUTE status_query(1,'open');
RESET plan_cache_mode;
DEALLOCATE status_query;
\echo raw_email
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY, FORMAT JSON) SELECT id FROM pg_temp.ch032_orders WHERE email='user1@example.test';
\echo lower_before
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY, FORMAT JSON) SELECT id FROM pg_temp.ch032_orders WHERE lower(email)='user1@example.test';
CREATE INDEX folded_email ON pg_temp.ch032_orders (lower(email));
ANALYZE pg_temp.ch032_orders;
\echo lower_after
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY, FORMAT JSON) SELECT id FROM pg_temp.ch032_orders WHERE lower(email)='user1@example.test';
\echo narrow
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY, FORMAT JSON) SELECT tenant_id, created_at, amount FROM pg_temp.ch032_orders WHERE tenant_id=7 ORDER BY created_at DESC LIMIT 20;
\echo narrow_inventory
SELECT json_object_agg(c.relname,json_build_array(pg_relation_size(c.oid),
 i.indisvalid,i.indisready,i.indislive,i.indnkeyatts,i.indnatts,pg_get_indexdef(c.oid)))
FROM pg_index i JOIN pg_class c ON c.oid=i.indexrelid
WHERE i.indrelid='pg_temp.ch032_orders'::regclass;
DROP INDEX pg_temp.tenant_time;
CREATE INDEX cover_time ON pg_temp.ch032_orders (tenant_id, created_at DESC) INCLUDE (amount);
\echo cover
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY, FORMAT JSON) SELECT tenant_id, created_at, amount FROM pg_temp.ch032_orders WHERE tenant_id=7 ORDER BY created_at DESC LIMIT 20;
VACUUM pg_temp.ch032_orders;
\echo vacuumed
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY, FORMAT JSON) SELECT tenant_id, created_at, amount FROM pg_temp.ch032_orders WHERE tenant_id=7 ORDER BY created_at DESC LIMIT 20;
\echo extra_id
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY, FORMAT JSON) SELECT id, tenant_id, created_at, amount FROM pg_temp.ch032_orders WHERE tenant_id=7 ORDER BY created_at DESC LIMIT 20;
\echo final_inventory
SELECT json_object_agg(c.relname,json_build_array(pg_relation_size(c.oid),
 i.indisvalid,i.indisready,i.indislive,i.indnkeyatts,i.indnatts,pg_get_indexdef(c.oid)))
FROM pg_index i JOIN pg_class c ON c.oid=i.indexrelid
WHERE i.indrelid='pg_temp.ch032_orders'::regclass;
