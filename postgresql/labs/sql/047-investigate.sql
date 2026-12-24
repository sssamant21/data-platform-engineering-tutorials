\set ON_ERROR_STOP on
BEGIN READ ONLY;
SET LOCAL search_path = pg_catalog;
SET LOCAL statement_timeout = '10s';
SELECT clock_timestamp(), current_database(), current_user, current_setting('server_version'),
       pg_is_in_recovery() AS in_recovery, pg_postmaster_start_time();
SELECT name,setting,unit,pending_restart FROM pg_settings
WHERE name IN ('max_replication_slots','max_slot_wal_keep_size','wal_keep_size',
 'max_wal_size','idle_replication_slot_timeout','archive_mode','wal_level') ORDER BY name;
WITH sample AS MATERIALIZED (
 SELECT CASE WHEN pg_is_in_recovery() THEN pg_last_wal_replay_lsn()
             ELSE pg_current_wal_lsn() END AS reference_lsn
)
SELECT slot_name,slot_type,database,plugin,temporary,active,active_pid,restart_lsn,
 confirmed_flush_lsn,wal_status,safe_wal_size,inactive_since,invalidation_reason,
 xmin,catalog_xmin,failover,synced,reference_lsn,
 pg_wal_lsn_diff(reference_lsn,restart_lsn) AS distance_bytes
FROM pg_replication_slots CROSS JOIN sample ORDER BY slot_name;
SELECT pid,application_name,state,sync_state,sent_lsn,write_lsn,flush_lsn,replay_lsn
FROM pg_stat_replication;
SELECT archived_count,failed_count,last_archived_time,last_failed_time,stats_reset FROM pg_stat_archiver;
COMMIT;
