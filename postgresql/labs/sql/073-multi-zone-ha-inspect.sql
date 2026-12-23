-- PostgreSQL 18. Run directly on each member using a monitoring role.
\set ON_ERROR_STOP on
SET TIME ZONE 'UTC';
SET statement_timeout = '10s';
SELECT clock_timestamp() AS inspected_at, current_setting('server_version') AS version,
       inet_server_addr() AS server_ip, inet_server_port() AS port,
       pg_postmaster_start_time() AS instance_start, pg_is_in_recovery() AS standby,
       system_identifier, (pg_control_checkpoint()).timeline_id AS checkpoint_tli
FROM pg_control_system();
SELECT current_setting('synchronous_commit') AS observer_commit_mode,
       current_setting('synchronous_standby_names') AS standby_policy,
       current_setting('max_slot_wal_keep_size') AS slot_limit,
       current_setting('archive_mode') AS archive_mode;
SELECT CASE WHEN NOT pg_is_in_recovery() THEN pg_current_wal_flush_lsn() END AS primary_flush,
       CASE WHEN pg_is_in_recovery() THEN pg_last_wal_receive_lsn() END AS received,
       CASE WHEN pg_is_in_recovery() THEN pg_last_wal_replay_lsn() END AS replayed,
       CASE WHEN pg_is_in_recovery() THEN pg_get_wal_replay_pause_state() END AS pause_state;
SELECT application_name,client_addr,state,sync_state,sent_lsn,write_lsn,
       flush_lsn,replay_lsn,reply_time FROM pg_stat_replication;
SELECT status,sender_host,sender_port,received_tli,flushed_lsn,last_msg_receipt_time
FROM pg_stat_wal_receiver;
SELECT slot_name,slot_type,active,restart_lsn,wal_status,safe_wal_size,invalidation_reason
FROM pg_replication_slots;
SELECT archived_count,last_archived_wal,last_archived_time,failed_count,
       last_failed_time,stats_reset FROM pg_stat_archiver;
SELECT pid,application_name,wait_event_type,wait_event FROM pg_stat_activity
WHERE wait_event_type='IPC' AND wait_event='SyncRep';
