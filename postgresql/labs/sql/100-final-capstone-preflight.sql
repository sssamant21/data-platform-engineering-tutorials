-- PostgreSQL 18. Use a dedicated psql process with an approved monitoring role.
\set ON_ERROR_STOP on
BEGIN READ ONLY;
SET LOCAL search_path = pg_catalog;
SET LOCAL TIME ZONE 'UTC';
SET LOCAL statement_timeout = '5s';
SET LOCAL lock_timeout = '500ms';
SET LOCAL transaction_timeout = '30s';
DO $check$
BEGIN
  IF current_setting('server_version_num')::int / 10000 <> 18
     OR session_user <> current_user
     OR NOT EXISTS (SELECT FROM pg_roles WHERE rolname=current_user AND NOT rolsuper)
     OR NOT pg_has_role(current_user, 'pg_monitor', 'USAGE') THEN
    RAISE EXCEPTION 'Preflight requires PostgreSQL 18 and a direct non-superuser login with effective pg_monitor privileges';
  END IF;
END
$check$;
SELECT clock_timestamp() AS sampled_at,current_database() AS database_name,
 inet_server_addr() AS server_ip,inet_server_port() AS server_port,
 pg_postmaster_start_time() AS server_start,
 current_setting('server_version') AS version,pg_is_in_recovery() AS in_recovery;
SELECT name,setting,unit,pending_restart
FROM pg_settings WHERE name IN ('max_connections','shared_buffers','autovacuum',
 'archive_mode','wal_level','max_replication_slots','max_slot_wal_keep_size','ssl')
ORDER BY name;
SELECT datname,numbackends,xact_commit,xact_rollback,deadlocks,temp_bytes,
 blks_read,blks_hit,stats_reset FROM pg_stat_database
WHERE datname=current_database();
SELECT state,wait_event_type,wait_event,count(*) AS sessions
FROM pg_stat_activity WHERE datname=current_database() AND backend_type = 'client backend' AND pid <> pg_backend_pid()
GROUP BY state,wait_event_type,wait_event ORDER BY sessions DESC;
-- Estimates only. Avoid opening every relation to rank by physical size.
SELECT n_live_tup,n_dead_tup,last_autovacuum
FROM pg_stat_user_tables ORDER BY n_dead_tup DESC LIMIT 25;
SELECT clock_timestamp() AS wal_sample_utc,wal_bytes,wal_records,stats_reset FROM pg_stat_wal;
-- Inspect up to 30 client lock waits. Recheck before drawing conclusions.
WITH waiting AS MATERIALIZED (
 SELECT pid,wait_event,xact_start FROM pg_stat_activity
 WHERE datname=current_database() AND backend_type='client backend'
   AND wait_event_type='Lock' AND pid<>pg_backend_pid()
 ORDER BY xact_start NULLS LAST,pid LIMIT 30
)
SELECT pid,wait_event,clock_timestamp()-xact_start AS xact_age,
       pg_blocking_pids(pid) AS blocking_pids FROM waiting;
SELECT state,sync_state,sent_lsn,flush_lsn,replay_lsn,write_lag,flush_lag,replay_lag
FROM pg_stat_replication;
SELECT status,latest_end_lsn,latest_end_time FROM pg_stat_wal_receiver;
SELECT slot_type,active,wal_status,safe_wal_size FROM pg_replication_slots;
SELECT archived_count,last_archived_time,failed_count,last_failed_time,stats_reset
FROM pg_stat_archiver;
SELECT max(age(datfrozenxid)) AS max_database_xid_age FROM pg_database;
ROLLBACK;
\echo PREFLIGHT_COMPLETE
-- Supplement SQL with cloud, application, backup/restore, security and DR evidence.
