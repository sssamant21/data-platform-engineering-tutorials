\set ON_ERROR_STOP on
BEGIN READ ONLY;
SET LOCAL search_path = pg_catalog;
SET LOCAL statement_timeout = '10s';
SET LOCAL lock_timeout = '2s';
SELECT current_setting('server_version_num')::int / 10000 = 18 AS supported \gset
\if :supported
\else
  \echo Expected PostgreSQL 18
  SELECT 1/0;
\endif
SELECT clock_timestamp() AS sampled_at, current_database(), current_user,
       current_setting('server_version') AS server_version, pg_is_in_recovery() AS in_recovery,
       inet_server_addr(), inet_server_port(), pg_postmaster_start_time();
SELECT name, CASE WHEN name IN ('archive_command','archive_library')
                  THEN CASE WHEN setting IS NULL THEN 'unknown' WHEN setting='' THEN 'empty'
                            WHEN setting='(disabled)' THEN 'disabled' ELSE 'configured' END
                  ELSE setting END AS value, unit, source, pending_restart
FROM pg_settings
WHERE name IN ('archive_mode','archive_command','archive_library','archive_timeout',
               'wal_level','max_wal_senders','max_slot_wal_keep_size') ORDER BY name;
SELECT archived_count,last_archived_wal,last_archived_time,
       failed_count,last_failed_wal,last_failed_time,stats_reset
FROM pg_stat_archiver;
WITH sample AS MATERIALIZED (
  SELECT CASE WHEN pg_is_in_recovery() THEN pg_last_wal_replay_lsn()
              ELSE pg_current_wal_lsn() END AS reference_lsn
)
SELECT slot_name,slot_type,active,restart_lsn,wal_status,safe_wal_size,
       invalidation_reason,reference_lsn,
       pg_wal_lsn_diff(reference_lsn,restart_lsn) AS distance_bytes
FROM pg_replication_slots CROSS JOIN sample ORDER BY slot_name;
SELECT pid,phase,backup_total,backup_streamed FROM pg_stat_progress_basebackup;
COMMIT;
