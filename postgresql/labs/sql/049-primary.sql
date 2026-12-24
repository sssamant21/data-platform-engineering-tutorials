\set ON_ERROR_STOP on
BEGIN READ ONLY;
SET LOCAL search_path = pg_catalog;
SET LOCAL statement_timeout = '10s';
SELECT 1 / CASE WHEN NOT pg_is_in_recovery()
 AND current_setting('server_version_num')::int / 10000=18 THEN 1 ELSE 0 END AS intended_role \gset
SELECT clock_timestamp() AS sampled_at,pg_postmaster_start_time(),inet_server_addr(),
 inet_server_port(),current_database(),current_user,system_identifier::text,
 pg_is_in_recovery() AS in_recovery, current_setting('server_version') AS version,
 current_setting('default_transaction_read_only') AS default_read_only,
 pg_current_wal_flush_lsn() AS durable_lsn,
 (pg_split_walfile_name(pg_walfile_name(pg_current_wal_insert_lsn()))).timeline_id AS writer_timeline
FROM pg_control_system();
SELECT name,setting,pending_restart FROM pg_settings WHERE name IN
 ('data_checksums','wal_log_hints','full_page_writes','wal_level','synchronous_commit',
  'synchronous_standby_names','archive_mode') ORDER BY name;
WITH sample AS MATERIALIZED (SELECT pg_current_wal_lsn() AS pos)
SELECT pid,application_name,state,sync_state,sent_lsn,write_lsn,flush_lsn,replay_lsn,reply_time,
 pg_wal_lsn_diff(pos,replay_lsn) AS reported_replay_gap_bytes
FROM pg_stat_replication CROSS JOIN sample ORDER BY application_name;
SELECT slot_name,slot_type,active,restart_lsn,confirmed_flush_lsn,wal_status,
 invalidation_reason,failover,synced FROM pg_replication_slots ORDER BY slot_name;
SELECT archived_count,failed_count,last_archived_time,last_failed_time,stats_reset
FROM pg_stat_archiver;
COMMIT;
