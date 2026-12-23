\set ON_ERROR_STOP on
BEGIN READ ONLY;
SET LOCAL search_path = pg_catalog;
SET LOCAL statement_timeout = '5s';
SELECT system_identifier,current_database(),session_user,inet_server_addr(),inet_server_port(),
 pg_postmaster_start_time(),clock_timestamp() AS observed_at,
 current_setting('server_version') AS server_version,pg_is_in_recovery() AS is_standby,
 current_setting('data_checksums') AS data_checksums FROM pg_control_system();
SELECT name,CASE WHEN name IN ('archive_command','archive_library') THEN
 CASE WHEN setting IS NULL THEN 'unknown' WHEN setting='' THEN 'empty'
 ELSE 'redacted (may be a placeholder)' END ELSE setting END AS value,
 unit,context,pending_restart FROM pg_settings
WHERE name IN ('wal_level','archive_mode','archive_command','archive_library',
 'archive_timeout','full_page_writes','max_wal_senders','max_replication_slots',
 'max_slot_wal_keep_size','wal_keep_size') ORDER BY name;
SELECT archived_count,last_archived_wal,last_archived_time,
 failed_count,last_failed_wal,last_failed_time,stats_reset FROM pg_stat_archiver;
SELECT spcname,pg_tablespace_location(oid) FROM pg_tablespace ORDER BY spcname;
SELECT datname FROM pg_database WHERE datallowconn ORDER BY datname;
SELECT current_database(),pg_database_size(current_database()) AS database_bytes;
SELECT extname,extversion FROM pg_extension ORDER BY extname;
ROLLBACK;
