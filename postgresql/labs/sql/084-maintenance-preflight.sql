\set ON_ERROR_STOP on
BEGIN READ ONLY;
SET LOCAL statement_timeout = '10s';
SET LOCAL lock_timeout = '2s';
SET LOCAL TIME ZONE 'UTC';
SET LOCAL search_path = pg_catalog;
SELECT current_user, inet_server_addr(), inet_server_port(), current_setting('transaction_read_only') AS inspection_read_only;
-- Chapter 084 read-only maintenance preflight; run in the target database.
SELECT current_database() AS database_name,current_setting('server_version') AS version,
 pg_is_in_recovery() AS is_standby,clock_timestamp() AS inspected_at;
SELECT datname,age(datfrozenxid) AS xid_age
FROM pg_database ORDER BY xid_age DESC;
SELECT schemaname,relname,n_live_tup,n_dead_tup,
 last_vacuum,last_autovacuum,last_analyze,last_autoanalyze
FROM pg_stat_user_tables ORDER BY n_dead_tup DESC LIMIT 20;
SELECT pid,datname,usename,state,wait_event_type,wait_event,
 now()-xact_start AS transaction_age
FROM pg_stat_activity WHERE xact_start IS NOT NULL
ORDER BY xact_start LIMIT 20;
SELECT pid,relid::regclass AS relation,phase,
 heap_blks_total,heap_blks_scanned,heap_blks_vacuumed
FROM pg_stat_progress_vacuum WHERE datname = current_database();
SELECT pid,relation::regclass,mode,granted,pg_blocking_pids(pid) AS blockers
FROM pg_locks WHERE database = (SELECT oid FROM pg_database WHERE datname=current_database())
AND relation = to_regclass('public.ch084_events');
SELECT application_name,state,sync_state,replay_lag FROM pg_stat_replication;
SELECT slot_name,slot_type,active,restart_lsn FROM pg_replication_slots;
SELECT archived_count,last_archived_time,failed_count,last_failed_time
FROM pg_stat_archiver;
COMMIT;
