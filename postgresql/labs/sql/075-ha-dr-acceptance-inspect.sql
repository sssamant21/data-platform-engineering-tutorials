-- Chapter 075 read-only PostgreSQL 18 HA/DR inspection; run on each node.
\set ON_ERROR_STOP on
SET TIME ZONE 'UTC';
SET statement_timeout = '10s';
SELECT inet_server_addr() AS server_ip, inet_server_port() AS port,
 pg_postmaster_start_time() AS instance_start, system_identifier,
 (pg_control_checkpoint()).timeline_id AS checkpoint_tli,
 CASE WHEN NOT pg_is_in_recovery() THEN pg_current_wal_flush_lsn() END AS primary_flush,
 CASE WHEN pg_is_in_recovery() THEN pg_last_wal_receive_lsn() END AS received,
 CASE WHEN pg_is_in_recovery() THEN pg_last_wal_replay_lsn() END AS replayed
FROM pg_control_system();
SELECT current_setting('server_version') AS version,
 pg_is_in_recovery() AS is_standby,
 current_setting('synchronous_commit') AS observer_commit_mode,
 current_setting('synchronous_standby_names') AS synchronous_standby_names,
 clock_timestamp() AS inspected_at;
SELECT application_name,client_addr,reply_time,state,sync_state,sent_lsn,write_lsn,flush_lsn,replay_lsn
FROM pg_stat_replication;
SELECT status,sender_host,sender_port,received_tli,flushed_lsn,last_msg_receipt_time,receive_start_lsn,latest_end_lsn FROM pg_stat_wal_receiver;
SELECT slot_name,slot_type,active,restart_lsn,invalidation_reason,wal_status,safe_wal_size
FROM pg_replication_slots;
SELECT stats_reset,last_archived_wal,last_failed_wal,archived_count,last_archived_time,failed_count,last_failed_time
FROM pg_stat_archiver;
SELECT pid,application_name,state,wait_event_type,wait_event
FROM pg_stat_activity WHERE wait_event_type='IPC' AND wait_event='SyncRep';

