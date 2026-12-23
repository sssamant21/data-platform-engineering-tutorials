\set ON_ERROR_STOP on
CREATE TEMP VIEW lab_guard AS
SELECT EXISTS (SELECT FROM pg_namespace n JOIN pg_class t ON t.relnamespace=n.oid
 WHERE n.oid=:ns AND n.nspname='ch036' AND t.oid=:tbl AND t.relname='events'
 AND n.nspowner=current_user::regrole AND t.relowner=current_user::regrole
 AND t.relkind='r' AND t.relpersistence='p' AND pg_backend_pid()=:worker
 AND obj_description(n.oid,'pg_namespace')=:'tag' AND obj_description(t.oid,'pg_class')=:'tag')
 AND (SELECT count(*)=2 AND bool_and(i.indisvalid AND i.indisready AND i.indislive
 AND c.relnamespace=:ns AND c.relowner=current_user::regrole AND c.relkind='i'
 AND ((c.oid=:pk AND c.relname='events_pkey' AND i.indisprimary)
 OR (c.oid=:tenant AND c.relname='events_tenant_idx' AND i.indkey::text='2')))
 FROM pg_index i JOIN pg_class c ON c.oid=i.indexrelid WHERE i.indrelid=:tbl) AS ok;
CREATE TEMP VIEW lab_sample AS
SELECT json_build_object(
 'tag',:'tag','pid',pg_backend_pid(),'start',extract(epoch FROM pg_postmaster_start_time()),
 'db',d.datid::bigint,'table_oid',c.oid::bigint,'at',extract(epoch FROM statement_timestamp()),
 'reset',d.stats_reset,'guard',g.ok,'options',c.reloptions,'estimate',c.reltuples,
 'heap',pg_relation_size(c.oid),'indexes',pg_indexes_size(c.oid),
 'db_xid',age(b.datfrozenxid),'db_mxid',mxid_age(b.datminmxid),
 'table_xid',age(c.relfrozenxid),'table_mxid',mxid_age(c.relminmxid),
 'live',s.n_live_tup,'dead',s.n_dead_tup,'updates',s.n_tup_upd,'hot',s.n_tup_hot_upd,
 'deletes',s.n_tup_del,'vacuum',s.last_vacuum,'autovacuum',s.last_autovacuum,
 'manual_count',s.vacuum_count,'auto_count',s.autovacuum_count,'analyze',s.last_analyze,
 'truth',(SELECT json_build_array(count(*),count(*) FILTER(WHERE status='open'),
  count(*) FILTER(WHERE status='updated' AND length(payload)=65),
  count(*) FILTER(WHERE id BETWEEN 15001 AND 20000)) FROM ch036.events),
 'workers',(SELECT count(*) FROM pg_stat_activity WHERE backend_type='autovacuum worker'),
 'prepared',(SELECT count(*) FROM pg_prepared_xacts WHERE database=current_database()),
 'slot_xmin',(SELECT count(*) FROM pg_replication_slots WHERE xmin IS NOT NULL),
 'slot_catalog_xmin',(SELECT count(*) FROM pg_replication_slots WHERE catalog_xmin IS NOT NULL),
 'feedback',(SELECT count(*) FROM pg_stat_replication WHERE backend_xmin IS NOT NULL),
 'oldest',(SELECT json_build_array(a.pid,a.backend_start,a.xact_start,a.backend_xid::text,a.backend_xmin::text)
  FROM pg_stat_activity a WHERE a.datid=d.datid AND a.pid<>pg_backend_pid()
  AND a.xact_start IS NOT NULL ORDER BY a.xact_start LIMIT 1)) AS sample
FROM pg_class c JOIN pg_stat_user_tables s ON s.relid=c.oid
CROSS JOIN pg_temp.lab_guard g CROSS JOIN pg_stat_database d
JOIN pg_database b ON b.oid=d.datid WHERE c.oid=:tbl AND d.datname=current_database();
\echo settings
SELECT json_object_agg(name,setting) FROM pg_settings WHERE name IN
 ('track_counts','autovacuum','autovacuum_worker_slots','autovacuum_max_workers',
 'vacuum_failsafe_age','vacuum_multixact_failsafe_age','vacuum_freeze_table_age',
 'vacuum_multixact_freeze_table_age','autovacuum_vacuum_threshold','autovacuum_vacuum_scale_factor',
 'autovacuum_vacuum_max_threshold','autovacuum_vacuum_insert_threshold',
 'autovacuum_vacuum_insert_scale_factor','autovacuum_analyze_threshold',
 'autovacuum_analyze_scale_factor','autovacuum_freeze_max_age','autovacuum_multixact_freeze_max_age');
\echo baseline
SELECT sample FROM pg_temp.lab_sample;
SELECT 1 / CASE WHEN ok THEN 1 ELSE 0 END AS target_ok FROM pg_temp.lab_guard \gset
ALTER TABLE ch036.events SET (autovacuum_vacuum_scale_factor=0.02, autovacuum_vacuum_threshold=100);
\echo tuned
SELECT sample FROM pg_temp.lab_sample;
BEGIN;
UPDATE ch036.events SET status='updated',payload=payload||'x' WHERE id BETWEEN 1 AND 15000;
DELETE FROM ch036.events WHERE id BETWEEN 15001 AND 20000;
COMMIT;
\echo churn
SELECT sample FROM pg_temp.lab_sample;
SELECT 1 / CASE WHEN ok THEN 1 ELSE 0 END AS vacuum_ok FROM pg_temp.lab_guard \gset
VACUUM (VERBOSE, ANALYZE, INDEX_CLEANUP AUTO, TRUNCATE FALSE) ch036.events;
\echo vacuumed
SELECT sample FROM pg_temp.lab_sample;
ALTER TABLE ch036.events SET (autovacuum_vacuum_scale_factor=0.1),
 RESET (autovacuum_vacuum_threshold);
\echo restored
SELECT sample FROM pg_temp.lab_sample;
