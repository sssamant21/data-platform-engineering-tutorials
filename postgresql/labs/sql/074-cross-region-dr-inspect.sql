-- PostgreSQL 18. Run on direct endpoints with a monitoring role.
\set ON_ERROR_STOP on
SET TIME ZONE 'UTC';
SET statement_timeout = '10s';
SELECT clock_timestamp() AS inspected_at, current_setting('server_version') AS version,
       inet_server_addr() AS server_ip, inet_server_port() AS port,
       pg_postmaster_start_time() AS instance_start, pg_is_in_recovery() AS standby,
       system_identifier, (pg_control_checkpoint()).timeline_id AS checkpoint_tli
FROM pg_control_system();
SELECT CASE WHEN NOT pg_is_in_recovery() THEN pg_current_wal_flush_lsn() END AS primary_flush,
       CASE WHEN pg_is_in_recovery() THEN pg_last_wal_receive_lsn() END AS received,
       CASE WHEN pg_is_in_recovery() THEN pg_last_wal_replay_lsn() END AS replayed,
       CASE WHEN pg_is_in_recovery() THEN pg_get_wal_replay_pause_state() END AS pause_state;
SELECT application_name,client_addr,state,sync_state,sent_lsn,write_lsn,flush_lsn,replay_lsn,
       reply_time, CASE WHEN NOT pg_is_in_recovery()
       THEN pg_wal_lsn_diff(pg_current_wal_flush_lsn(),flush_lsn) END AS remote_flush_gap_bytes
FROM pg_stat_replication;
SELECT status,sender_host,sender_port,received_tli,flushed_lsn,last_msg_receipt_time,slot_name
FROM pg_stat_wal_receiver;
SELECT slot_name,slot_type,active,restart_lsn,wal_status,safe_wal_size,invalidation_reason
FROM pg_replication_slots;
SELECT archived_count,last_archived_wal,last_archived_time,failed_count,last_failed_time,stats_reset
FROM pg_stat_archiver;
SELECT name,setting,unit,source FROM pg_settings
WHERE name IN ('synchronous_commit','synchronous_standby_names','wal_log_hints',
 'full_page_writes','data_checksums','wal_keep_size','max_slot_wal_keep_size','archive_mode')
ORDER BY name;
SELECT database,owner,prepared FROM pg_prepared_xacts ORDER BY prepared;
