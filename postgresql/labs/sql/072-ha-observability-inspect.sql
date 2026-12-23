\set ON_ERROR_STOP on
SET TIME ZONE 'UTC';
SET statement_timeout = '10s';
SELECT inet_server_addr() AS server_ip, inet_server_port() AS port,
 pg_postmaster_start_time() AS instance_start,
 current_setting('server_version') AS server_version,
 pg_is_in_recovery() AS is_standby,clock_timestamp() AS inspected_at;
SELECT CASE WHEN NOT pg_is_in_recovery() THEN pg_current_wal_flush_lsn() END AS primary_flush,
 CASE WHEN pg_is_in_recovery() THEN pg_last_wal_receive_lsn() END AS standby_received,
 CASE WHEN pg_is_in_recovery() THEN pg_last_wal_replay_lsn() END AS standby_replayed,
 CASE WHEN pg_is_in_recovery() THEN pg_get_wal_replay_pause_state() END AS pause_state,
 CASE WHEN pg_is_in_recovery() THEN pg_last_xact_replay_timestamp() END AS last_replayed_xact;
SELECT name,setting,source,context,pending_restart
FROM pg_settings
WHERE name IN ('wal_level','max_wal_senders','max_replication_slots',
 'synchronous_commit','synchronous_standby_names','wal_keep_size','archive_mode','max_slot_wal_keep_size','recovery_min_apply_delay')
ORDER BY name;
SELECT pid,application_name,client_addr,reply_time,state,sync_state,
 CASE WHEN NOT pg_is_in_recovery() THEN pg_current_wal_flush_lsn() END AS primary_flush,
 sent_lsn,write_lsn,flush_lsn,replay_lsn,write_lag,flush_lag,replay_lag
FROM pg_stat_replication ORDER BY application_name;
SELECT status,sender_host,sender_port,received_tli,last_msg_receipt_time,flushed_lsn,receive_start_lsn,latest_end_lsn
FROM pg_stat_wal_receiver;
SELECT slot_name,slot_type,active,restart_lsn,invalidation_reason,wal_status,safe_wal_size
FROM pg_replication_slots ORDER BY slot_name;
SELECT stats_reset,last_archived_wal,last_failed_wal,archived_count,last_archived_time,failed_count,last_failed_time
FROM pg_stat_archiver;
SELECT pid,application_name,state,wait_event_type,wait_event,
 clock_timestamp()-xact_start AS transaction_age
FROM pg_stat_activity
WHERE (wait_event_type='IPC' AND wait_event='SyncRep') OR backend_type='walsender'
ORDER BY pid;

