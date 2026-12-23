\set ON_ERROR_STOP on
BEGIN READ ONLY;
SET LOCAL search_path = pg_catalog;
SET LOCAL statement_timeout = '10s';
SELECT 1 / CASE WHEN pg_is_in_recovery()
 AND current_setting('server_version_num')::int / 10000=18 THEN 1 ELSE 0 END AS intended_role \gset
SELECT clock_timestamp() AS sampled_at,pg_postmaster_start_time(),inet_server_addr(),
 inet_server_port(),current_database(),current_user,system_identifier::text,
 pg_is_in_recovery() AS in_recovery,current_setting('server_version') AS version,
 pg_get_wal_replay_pause_state() AS pause_state,
 pg_last_xact_replay_timestamp() AS last_replayed_xact_time
FROM pg_control_system();
SELECT name,setting,unit,pending_restart FROM pg_settings WHERE name IN
 ('data_checksums','wal_log_hints','full_page_writes','recovery_min_apply_delay',
  'recovery_target_timeline','hot_standby','archive_mode') ORDER BY name;
WITH sample AS MATERIALIZED (
 SELECT pg_last_wal_receive_lsn() AS receive_lsn,pg_last_wal_replay_lsn() AS replay_lsn
)
SELECT receive_lsn,replay_lsn,pg_wal_lsn_diff(receive_lsn,replay_lsn) AS stream_flush_replay_bytes
FROM sample;
SELECT status,receive_start_tli,received_tli,written_lsn,flushed_lsn,latest_end_lsn,
 last_msg_receipt_time,sender_host,sender_port,slot_name FROM pg_stat_wal_receiver;
SELECT slot_name,slot_type,active,restart_lsn,confirmed_flush_lsn,wal_status,
 invalidation_reason,failover,synced FROM pg_replication_slots ORDER BY slot_name;
COMMIT;
