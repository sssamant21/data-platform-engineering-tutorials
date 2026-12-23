\set ON_ERROR_STOP on
SELECT current_setting('server_version') AS server_version,
 pg_is_in_recovery() AS is_standby,clock_timestamp() AS inspected_at;
SELECT name,setting,unit,context,pending_restart
FROM pg_settings
WHERE name IN ('wal_level','wal_keep_size','max_slot_wal_keep_size',
 'max_replication_slots','max_wal_senders','max_wal_size','archive_mode','idle_replication_slot_timeout')
ORDER BY name;
SELECT slot_name,slot_type,plugin,database,temporary,synced,xmin,active,active_pid,
 restart_lsn,confirmed_flush_lsn,catalog_xmin,wal_status,safe_wal_size,
 inactive_since,invalidation_reason,
 CASE WHEN NOT pg_is_in_recovery() AND restart_lsn IS NOT NULL
 THEN pg_wal_lsn_diff(pg_current_wal_lsn(),restart_lsn) END AS restart_distance_bytes
FROM pg_replication_slots ORDER BY slot_name;
SELECT pid,client_addr,application_name,state,sync_state,sent_lsn,write_lsn,flush_lsn,replay_lsn,
 pg_wal_lsn_diff(sent_lsn,write_lsn) AS sent_write_bytes,
 pg_wal_lsn_diff(write_lsn,flush_lsn) AS write_flush_bytes,
 pg_wal_lsn_diff(flush_lsn,replay_lsn) AS flush_replay_bytes,
 write_lag,flush_lag,replay_lag
FROM pg_stat_replication;
SELECT clock_timestamp() AS sampled_at,wal_records,wal_fpi,wal_bytes,stats_reset FROM pg_stat_wal;
SELECT archived_count,last_archived_time,failed_count,last_failed_time,stats_reset
FROM pg_stat_archiver;

