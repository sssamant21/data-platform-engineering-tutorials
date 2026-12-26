-- Chapter 098. Run using psql 18 and a dedicated monitoring login.
\set ON_ERROR_STOP on
BEGIN READ ONLY;
SET LOCAL search_path = pg_catalog;
SET LOCAL TIME ZONE 'UTC';
SET LOCAL statement_timeout = '15s';
SET LOCAL lock_timeout = '3s';
-- Manual diagnostics may report limited visibility. Scheduled collection requires full activity statistics.
\if :{?require_activity_stats}
\else
\set require_activity_stats off
\endif
SELECT current_setting('server_version_num')::int / 10000 = 18
 AND current_setting('is_superuser') = 'off'
 AND current_setting('transaction_read_only') = 'on'
 AND session_user = current_user
 AND (NOT :'require_activity_stats'::boolean
      OR pg_has_role(current_user, 'pg_read_all_stats', 'USAGE')) AS approved_session
\gset
\if :approved_session
\echo PG098_BEGIN
SELECT clock_timestamp() AS sampled_at,current_database() AS database_name,
 inet_server_addr() AS server_ip,inet_server_port() AS server_port,
 pg_has_role(current_user, 'pg_read_all_stats', 'USAGE') AS has_read_all_stats,
 current_setting('server_version') AS version,current_user AS collector,
 pg_postmaster_start_time() AS server_start,pg_is_in_recovery() AS is_standby;
SELECT name,setting,unit,pending_restart
FROM pg_settings WHERE name IN ('max_connections','autovacuum','archive_mode',
 'wal_level','max_replication_slots','max_slot_wal_keep_size','ssl')
ORDER BY name;
SELECT datname,numbackends,xact_commit,xact_rollback,deadlocks,temp_bytes,
 stats_reset FROM pg_stat_database WHERE datname=current_database();
SELECT state,wait_event_type,wait_event,count(*) AS sessions
FROM pg_stat_activity WHERE datname=current_database()
 AND backend_type='client backend' AND pid <> pg_backend_pid()
GROUP BY state,wait_event_type,wait_event ORDER BY sessions DESC;
SELECT schemaname,relname,n_live_tup,n_dead_tup,last_autovacuum
FROM pg_stat_user_tables ORDER BY n_dead_tup DESC LIMIT 20;
SELECT pid,state,sync_state,sent_lsn,flush_lsn,replay_lsn
FROM pg_stat_replication;
SELECT status,flushed_lsn,last_msg_receipt_time,latest_end_lsn,latest_end_time FROM pg_stat_wal_receiver;
SELECT slot_name,slot_type,active,restart_lsn,wal_status,safe_wal_size
FROM pg_replication_slots;
SELECT archived_count,last_archived_time,failed_count,last_failed_time,stats_reset
FROM pg_stat_archiver;
SELECT clock_timestamp() AS wal_sample_utc,wal_bytes,stats_reset FROM pg_stat_wal;
COMMIT;
\echo PG098_COMPLETE
\else
ROLLBACK;
DO $$ BEGIN RAISE EXCEPTION 'Expected PostgreSQL 18, a direct non-superuser login and the requested statistics visibility'; END $$;
\endif
