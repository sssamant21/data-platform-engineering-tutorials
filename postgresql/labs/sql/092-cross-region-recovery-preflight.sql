-- Use a fresh psql -X -w -v ON_ERROR_STOP=1 -f invocation per endpoint.
BEGIN READ ONLY;
SET LOCAL search_path = pg_catalog;
SET LOCAL TIME ZONE 'UTC';
SET LOCAL statement_timeout = '15s';
SET LOCAL lock_timeout = '2s';
SELECT inet_server_addr(),inet_server_port(),pg_postmaster_start_time();
-- Chapter 092 read-only PostgreSQL 18 backup and DR preflight.
SELECT current_database() AS database_name,current_setting('server_version') AS version,
 pg_is_in_recovery() AS is_standby,clock_timestamp() AS inspected_at;
SELECT name,setting,unit,context,pending_restart
FROM pg_settings WHERE name IN
 ('wal_level','archive_mode','hot_standby',
  'archive_timeout','max_wal_senders','max_replication_slots',
  'max_slot_wal_keep_size','wal_keep_size','full_page_writes','data_checksums','recovery_target_action','recovery_target_timeline')
ORDER BY name;
-- Report presence only. A configured command may still be ineffective.
SELECT current_setting('archive_command') NOT IN ('','(disabled)') AS command_configured,
       current_setting('archive_library') <> '' AS library_configured;
SELECT archived_count,last_archived_wal,last_archived_time,
 failed_count,last_failed_wal,last_failed_time,stats_reset
FROM pg_stat_archiver;
SELECT clock_timestamp() AS wal_sample_utc,wal_records,wal_bytes,stats_reset FROM pg_stat_wal;
SELECT slot_name,slot_type,active,restart_lsn,confirmed_flush_lsn,
 wal_status,safe_wal_size FROM pg_replication_slots;
SELECT application_name,state,sync_state,sent_lsn,flush_lsn,replay_lsn
FROM pg_stat_replication;
SELECT datname,pg_database_size(oid) AS database_bytes
FROM pg_database WHERE datallowconn AND (has_database_privilege(oid, 'CONNECT') OR pg_has_role(current_user, 'pg_read_all_stats', 'USAGE')) ORDER BY database_bytes DESC;
COMMIT;
