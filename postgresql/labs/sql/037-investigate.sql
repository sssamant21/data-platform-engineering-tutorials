\set ON_ERROR_STOP on
\ir 037-catalog.sql
CREATE TEMP VIEW lab_sample AS
SELECT jsonb_build_object('identity',g.identity_data,'at',extract(epoch FROM statement_timestamp()),
 'reset',s.stats_reset,'heap',pg_relation_size(c.oid),'indexes',pg_indexes_size(c.oid),
 'total',pg_total_relation_size(c.oid),'live',t.n_live_tup,'dead',t.n_dead_tup,
 'updates',t.n_tup_upd,'hot',t.n_tup_hot_upd,'mods',t.n_mod_since_analyze,
 'analyze',t.last_analyze,'autoanalyze',t.last_autoanalyze,
 'vacuum',t.last_vacuum,'autovacuum',t.last_autovacuum,
 'db_xid',age(d.datfrozenxid),'db_mxid',mxid_age(d.datminmxid),
 'table_xid',age(c.relfrozenxid),'table_mxid',mxid_age(c.relminmxid),
 'oldest_other',(SELECT jsonb_build_array(a.pid,a.backend_start,a.xact_start,a.backend_xmin::text)
  FROM pg_stat_activity a WHERE a.datid=d.oid AND a.pid<>pg_backend_pid()
  AND a.xact_start IS NOT NULL ORDER BY a.xact_start LIMIT 1),
 'slots',(SELECT count(*) FROM pg_replication_slots),
 'slots_with_xmin',(SELECT count(*) FROM pg_replication_slots WHERE xmin IS NOT NULL),
 'truth',(SELECT jsonb_build_array(count(*),count(*) FILTER(WHERE customer_id=42),
  count(*) FILTER(WHERE status='updated'),count(*) FILTER(WHERE status='open'))
  FROM ch037.orders)) AS sample
FROM pg_class c JOIN pg_stat_user_tables t ON t.relid=c.oid
CROSS JOIN pg_temp.lab_identity g CROSS JOIN pg_database d JOIN pg_stat_database s ON s.datid=d.oid
WHERE c.oid='ch037.orders'::regclass AND d.datname=current_database();


\echo baseline
SELECT sample FROM pg_temp.lab_sample;
\echo baseline_recent
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY, FORMAT JSON)
SELECT id FROM ch037.orders WHERE customer_id=42 ORDER BY created_at DESC LIMIT 10;
\echo baseline_status
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY, FORMAT JSON)
SELECT id FROM ch037.orders WHERE status='updated';

BEGIN;
UPDATE ch037.orders SET status='updated' WHERE id BETWEEN 1 AND 20000;
DELETE FROM ch037.orders WHERE id BETWEEN 20001 AND 30000;
COMMIT;
\echo churn
SELECT sample FROM pg_temp.lab_sample;
\echo churn_recent
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY, FORMAT JSON)
SELECT id FROM ch037.orders WHERE customer_id=42 ORDER BY created_at DESC LIMIT 10;
\echo churn_status
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY, FORMAT JSON)
SELECT id FROM ch037.orders WHERE status='updated';

ANALYZE ch037.orders;
\echo analyzed
SELECT sample FROM pg_temp.lab_sample;
\echo analyzed_recent
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY, FORMAT JSON)
SELECT id FROM ch037.orders WHERE customer_id=42 ORDER BY created_at DESC LIMIT 10;
\echo analyzed_status
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY, FORMAT JSON)
SELECT id FROM ch037.orders WHERE status='updated';

VACUUM (VERBOSE, ANALYZE, TRUNCATE FALSE) ch037.orders;
\echo vacuumed
SELECT sample FROM pg_temp.lab_sample;
\echo vacuumed_recent
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY, FORMAT JSON)
SELECT id FROM ch037.orders WHERE customer_id=42 ORDER BY created_at DESC LIMIT 10;
\echo vacuumed_status
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY, FORMAT JSON)
SELECT id FROM ch037.orders WHERE status='updated';
