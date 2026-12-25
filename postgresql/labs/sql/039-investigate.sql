\set ON_ERROR_STOP on
\echo routing
SELECT jsonb_object_agg(name,jsonb_build_array(n,tenant_rows)) FROM
 (SELECT c.relname AS name,count(*) AS n,count(*) FILTER(WHERE e.tenant_id=42) AS tenant_rows
  FROM ch039.events e JOIN pg_class c ON c.oid=e.tableoid GROUP BY c.relname) r;
\echo unrefreshed
EXPLAIN (ANALYZE, BUFFERS, SETTINGS, TIMING OFF, SUMMARY, FORMAT JSON)
SELECT event_id FROM ch039.events WHERE tenant_id=42 AND event_time >= timestamptz '2026-02-01 00:00:00+00' AND event_time < timestamptz '2026-03-01 00:00:00+00';
ANALYZE ch039.events;
\echo analyzed
EXPLAIN (ANALYZE, BUFFERS, SETTINGS, TIMING OFF, SUMMARY, FORMAT JSON)
SELECT event_id FROM ch039.events WHERE tenant_id=42 AND event_time >= timestamptz '2026-02-01 00:00:00+00' AND event_time < timestamptz '2026-03-01 00:00:00+00';
CREATE INDEX events_tenant_time_idx ON ch039.events(tenant_id,event_time DESC);
\echo inventory
SELECT jsonb_object_agg(t.relname,jsonb_build_object(
 'bound',pg_get_expr(t.relpartbound,t.oid),'estimate',t.reltuples,
 'index',c.relname,'definition',pg_get_indexdef(c.oid),'bytes',pg_relation_size(c.oid),
 'valid',i.indisvalid,'ready',i.indisready,'live',i.indislive,'keys',i.indkey::text,
 'options',i.indoption::text,'last_analyze',s.last_analyze))
FROM pg_partition_tree('ch039.events_tenant_time_idx'::regclass) p
JOIN pg_class c ON c.oid=p.relid JOIN pg_index i ON i.indexrelid=c.oid
JOIN pg_class t ON t.oid=i.indrelid JOIN pg_stat_user_tables s ON s.relid=t.oid
WHERE p.isleaf AND p.level=1 AND p.parentrelid='ch039.events_tenant_time_idx'::regclass;
\echo indexed
EXPLAIN (ANALYZE, BUFFERS, SETTINGS, TIMING OFF, SUMMARY, FORMAT JSON)
SELECT event_id FROM ch039.events WHERE tenant_id=42 AND event_time >= timestamptz '2026-02-01 00:00:00+00' AND event_time < timestamptz '2026-03-01 00:00:00+00';
\echo february
EXPLAIN (ANALYZE, BUFFERS, SETTINGS, TIMING OFF, SUMMARY, FORMAT JSON)
SELECT event_id FROM ch039.events WHERE event_time >= timestamptz '2026-02-01 00:00:00+00' AND event_time < timestamptz '2026-03-01 00:00:00+00';
\echo tenant
EXPLAIN (ANALYZE, BUFFERS, SETTINGS, TIMING OFF, SUMMARY, FORMAT JSON)
SELECT event_id FROM ch039.events WHERE tenant_id=42;
\echo latest
EXPLAIN (ANALYZE, BUFFERS, SETTINGS, TIMING OFF, SUMMARY, FORMAT JSON)
SELECT event_id FROM ch039.events WHERE tenant_id=42 AND event_time >= timestamptz '2026-02-01 00:00:00+00' AND event_time < timestamptz '2026-03-01 00:00:00+00' ORDER BY event_time DESC LIMIT 20;
PREPARE monthly(timestamptz,timestamptz) AS SELECT event_id FROM ch039.events WHERE event_time >= $1 AND event_time < $2;
SAVEPOINT monthly_plan_modes;
SET LOCAL plan_cache_mode=force_custom_plan;
\echo custom
EXPLAIN (ANALYZE, BUFFERS, SETTINGS, TIMING OFF, SUMMARY, FORMAT JSON)
EXECUTE monthly('2026-02-01 00:00:00+00','2026-03-01 00:00:00+00');
\echo custom_counts
SELECT jsonb_build_array(custom_plans,generic_plans)
FROM pg_prepared_statements WHERE name='monthly';
SET LOCAL plan_cache_mode=force_generic_plan;
\echo generic
EXPLAIN (ANALYZE, BUFFERS, SETTINGS, TIMING OFF, SUMMARY, FORMAT JSON)
EXECUTE monthly('2026-02-01 00:00:00+00','2026-03-01 00:00:00+00');
\echo generic_counts
SELECT jsonb_build_array(custom_plans,generic_plans)
FROM pg_prepared_statements WHERE name='monthly';
\echo generic_january
EXPLAIN (ANALYZE, BUFFERS, SETTINGS, TIMING OFF, SUMMARY, FORMAT JSON)
EXECUTE monthly('2026-01-01 00:00:00+00','2026-02-01 00:00:00+00');
\echo generic_january_counts
SELECT jsonb_build_array(custom_plans,generic_plans)
FROM pg_prepared_statements WHERE name='monthly';
ROLLBACK TO SAVEPOINT monthly_plan_modes;
RELEASE SAVEPOINT monthly_plan_modes;
DEALLOCATE monthly;
