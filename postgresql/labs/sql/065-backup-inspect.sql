\set ON_ERROR_STOP on
BEGIN READ ONLY;
SET LOCAL search_path = pg_catalog;
SET LOCAL statement_timeout = '5s';
SET LOCAL lock_timeout = '1s';
SELECT clock_timestamp() AS sampled_at,current_database(),current_user,
 inet_server_addr(),inet_server_port(),current_setting('server_version') AS server_version,
 current_setting('TimeZone') AS timezone,pg_is_in_recovery() AS is_standby;
SELECT name,CASE WHEN name IN ('archive_command','archive_library') THEN
 CASE WHEN setting IS NULL THEN 'unknown' WHEN setting='' THEN 'empty'
 ELSE 'redacted (may be a placeholder)' END ELSE setting END AS value,
 unit,context,source,pending_restart FROM pg_settings
WHERE name IN ('wal_level','archive_mode','archive_command','archive_library',
 'archive_timeout','full_page_writes','max_wal_senders','max_slot_wal_keep_size',
 'wal_keep_size','summarize_wal','wal_summary_keep_time') ORDER BY name;
SELECT archived_count,last_archived_wal,last_archived_time,
 failed_count,last_failed_wal,last_failed_time,stats_reset FROM pg_stat_archiver;
SELECT current_database() AS database_name,pg_database_size(current_database()) AS size_bytes;
ROLLBACK;
