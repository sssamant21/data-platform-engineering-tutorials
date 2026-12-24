\set ON_ERROR_STOP on
CREATE TEMP VIEW lab_indexes AS
SELECT c.relname AS name,c.oid::bigint AS oid,pg_get_indexdef(c.oid) AS definition,
 pg_relation_size(c.oid) AS bytes,i.indisprimary AS is_pk,i.indisunique AS is_unique,
 i.indisvalid AS valid,i.indisready AS ready,i.indislive AS live,i.indisreplident AS replica_identity,
 i.indisclustered AS clustered,i.indkey::text AS keys,
 EXISTS (SELECT FROM pg_constraint k WHERE k.conindid=c.oid) AS constrained,
 (c.relnamespace=:ns AND c.relowner=current_user::regrole AND c.relkind='i'
 AND NOT c.relispartition AND NOT i.indisexclusion AND i.indpred IS NULL
 AND i.indexprs IS NULL AND i.indnatts=i.indnkeyatts AND a.amname='btree') AS ordinary,
 s.idx_scan,s.idx_tup_read,s.idx_tup_fetch
FROM pg_index i JOIN pg_class c ON c.oid=i.indexrelid JOIN pg_am a ON a.oid=c.relam
JOIN pg_stat_user_indexes s ON s.indexrelid=i.indexrelid WHERE i.indrelid=:tbl;
CREATE TEMP VIEW lab_guard AS
SELECT EXISTS (SELECT FROM pg_namespace n JOIN pg_class t ON t.relnamespace=n.oid
 WHERE n.oid=:ns AND n.nspname='ch034' AND t.oid=:tbl AND t.relname='events'
 AND n.nspowner=current_user::regrole AND t.relowner=current_user::regrole
 AND t.relkind='r' AND t.relpersistence='p' AND pg_backend_pid()=:worker
 AND obj_description(n.oid,'pg_namespace')=:'tag' AND obj_description(t.oid,'pg_class')=:'tag')
 AND (SELECT count(*)=3 AND bool_and(ordinary AND valid AND ready AND live AND
 ((oid=:pk AND name='events_pkey' AND keys='1' AND is_pk AND is_unique AND constrained)
 OR (oid=:cust AND name='events_customer_idx' AND keys='2' AND NOT is_unique AND NOT constrained)
 OR (oid=:composite AND name='events_customer_time_idx' AND keys='2 3' AND NOT is_unique AND NOT constrained)))
 FROM pg_temp.lab_indexes WHERE name<>'events_status_idx') AS ok;
CREATE TEMP VIEW lab_candidate AS
SELECT oid FROM pg_temp.lab_indexes WHERE name='events_status_idx' AND definition=:'saved'
 AND ordinary AND keys='4' AND valid AND ready AND live AND NOT is_unique AND NOT is_pk
 AND NOT constrained AND NOT replica_identity AND NOT clustered;
CREATE TEMP VIEW lab_sample AS
SELECT json_build_object('at',extract(epoch FROM statement_timestamp()),
 'start',extract(epoch FROM pg_postmaster_start_time()),'db',d.datid::bigint,'reset',d.stats_reset,
 'track',current_setting('track_counts'),'table_oid',s.relid::bigint,'tag',:'tag',
 'heap',pg_relation_size(s.relid),'total',pg_total_relation_size(s.relid),
 'live_est',s.n_live_tup,'dead_est',s.n_dead_tup,'updates',s.n_tup_upd,'hot',s.n_tup_hot_upd,
 'deletes',s.n_tup_del,'vacuum',s.last_vacuum,'autovacuum',s.last_autovacuum,
 'indexes',(SELECT json_agg(v ORDER BY name) FROM pg_temp.lab_indexes v),
 'truth',(SELECT json_build_array(count(*),count(*) FILTER(WHERE status='open'),
  count(*) FILTER(WHERE status='reopened'),count(*) FILTER(WHERE customer_id=42),
  count(*) FILTER(WHERE length(payload)=97)) FROM ch034.events)) AS sample
FROM pg_stat_user_tables s CROSS JOIN pg_stat_database d
WHERE s.relid=:tbl AND d.datname=current_database();
\echo baseline_ordered
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY, FORMAT JSON) SELECT id FROM ch034.events WHERE customer_id=42 ORDER BY occurred_at DESC LIMIT 20;
\echo baseline_status
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY, FORMAT JSON) SELECT id FROM ch034.events WHERE status='open';
\echo baseline
SELECT sample FROM pg_temp.lab_sample;
UPDATE ch034.events SET payload=payload||'x' WHERE id BETWEEN 30001 AND 40000;
\echo payload_ordered
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY, FORMAT JSON) SELECT id FROM ch034.events WHERE customer_id=42 ORDER BY occurred_at DESC LIMIT 20;
\echo payload_status
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY, FORMAT JSON) SELECT id FROM ch034.events WHERE status='open';
\echo payload
SELECT sample FROM pg_temp.lab_sample;
UPDATE ch034.events SET status='reopened' WHERE id BETWEEN 1 AND 20000;
DELETE FROM ch034.events WHERE id BETWEEN 20001 AND 30000;
\echo churn_ordered
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY, FORMAT JSON) SELECT id FROM ch034.events WHERE customer_id=42 ORDER BY occurred_at DESC LIMIT 20;
\echo churn_status
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY, FORMAT JSON) SELECT id FROM ch034.events WHERE status='open';
\echo churn
SELECT sample FROM pg_temp.lab_sample;
VACUUM (ANALYZE) ch034.events;
\echo vacuumed_ordered
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY, FORMAT JSON) SELECT id FROM ch034.events WHERE customer_id=42 ORDER BY occurred_at DESC LIMIT 20;
\echo vacuumed_status
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY, FORMAT JSON) SELECT id FROM ch034.events WHERE status='open';
\echo vacuumed
SELECT sample FROM pg_temp.lab_sample;
SELECT 1 / CASE WHEN ok AND EXISTS (SELECT FROM pg_temp.lab_candidate WHERE oid=:original)
 AND (SELECT count(*) FROM pg_index WHERE indrelid=:tbl)=4 THEN 1 ELSE 0 END AS drop_ok
FROM pg_temp.lab_guard \gset
DROP INDEX CONCURRENTLY ch034.events_status_idx;
SELECT 1 / CASE WHEN ok AND to_regclass('ch034.events_status_idx') IS NULL
 AND (SELECT count(*) FROM pg_index WHERE indrelid=:tbl)=3 THEN 1 ELSE 0 END AS missing_ok
FROM pg_temp.lab_guard \gset
\echo absent_ordered
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY, FORMAT JSON) SELECT id FROM ch034.events WHERE customer_id=42 ORDER BY occurred_at DESC LIMIT 20;
\echo absent_status
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY, FORMAT JSON) SELECT id FROM ch034.events WHERE status='open';
\echo absent
SELECT sample FROM pg_temp.lab_sample;
CREATE INDEX CONCURRENTLY events_status_idx ON ch034.events (status);
SELECT oid AS replacement FROM pg_temp.lab_candidate WHERE oid<>:original \gset
\echo restored_ordered
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY, FORMAT JSON) SELECT id FROM ch034.events WHERE customer_id=42 ORDER BY occurred_at DESC LIMIT 20;
\echo restored_status
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY, FORMAT JSON) SELECT id FROM ch034.events WHERE status='open';
\echo restored
SELECT sample FROM pg_temp.lab_sample;
