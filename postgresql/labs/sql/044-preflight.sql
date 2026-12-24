\set ON_ERROR_STOP on
BEGIN READ ONLY;
SELECT current_database(), current_user, current_setting('server_version') AS version,
       pg_is_in_recovery(), system_identifier::text, pg_size_bytes(current_setting('wal_segment_size')) AS segment_bytes
FROM pg_control_system();
SELECT name, CASE WHEN name IN ('archive_command','archive_library')
                  THEN CASE WHEN setting IS NULL THEN 'unknown' WHEN setting='' THEN 'empty'
                            WHEN setting='(disabled)' THEN 'disabled' ELSE 'configured' END
                  ELSE setting END AS value, unit, source, pending_restart
FROM pg_settings
WHERE name IN ('wal_level','archive_mode','archive_command','archive_library',
               'archive_timeout','full_page_writes','max_wal_senders') ORDER BY name;
SELECT archived_count,last_archived_wal,last_archived_time,failed_count,
       last_failed_wal,last_failed_time,stats_reset FROM pg_stat_archiver;
SELECT CASE WHEN pg_is_in_recovery() THEN pg_last_wal_replay_lsn()
            ELSE pg_current_wal_lsn() END AS observed_lsn;
SELECT slot_name,slot_type,active,restart_lsn FROM pg_replication_slots;
COMMIT;
