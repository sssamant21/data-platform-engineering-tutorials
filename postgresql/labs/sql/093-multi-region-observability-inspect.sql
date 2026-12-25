-- Run with psql -X -w -v ON_ERROR_STOP=1 -f in a fresh connection per endpoint.
BEGIN READ ONLY;
SET LOCAL search_path = pg_catalog;
SET LOCAL TIME ZONE 'UTC';
SET LOCAL lock_timeout = '2s';
SET LOCAL statement_timeout = '10s';
SELECT inet_server_addr(),inet_server_port(),pg_postmaster_start_time();
-- Chapter 093 read-only PostgreSQL 18 multi-region DR inspection.
SELECT current_database() AS database_name,current_setting('server_version') AS version,
 pg_is_in_recovery() AS is_standby,clock_timestamp() AS sampled_at,
 CASE WHEN NOT pg_is_in_recovery() THEN pg_current_wal_flush_lsn() END AS primary_flush,
 CASE WHEN pg_is_in_recovery() THEN pg_last_wal_receive_lsn() END AS streamed_receive,
 CASE WHEN pg_is_in_recovery() THEN pg_last_wal_replay_lsn() END AS replayed;
SELECT pid,application_name,client_addr,reply_time,state,sync_state,
 sent_lsn,write_lsn,flush_lsn,replay_lsn,write_lag,flush_lag,replay_lag,
 CASE WHEN NOT pg_is_in_recovery()
 THEN pg_wal_lsn_diff(pg_current_wal_flush_lsn(),flush_lsn) END AS flush_gap_bytes,
 pg_wal_lsn_diff(flush_lsn,replay_lsn) AS pending_replay_bytes
FROM pg_stat_replication;
SELECT status,receive_start_tli,received_tli,last_msg_receipt_time,slot_name,receive_start_lsn,
 written_lsn,flushed_lsn,latest_end_lsn,latest_end_time
FROM pg_stat_wal_receiver;
SELECT slot_name,slot_type,active,restart_lsn,wal_status,safe_wal_size
FROM pg_replication_slots;
SELECT last_archived_wal,archived_count,last_archived_time,failed_count,last_failed_time,stats_reset
FROM pg_stat_archiver;
SELECT clock_timestamp() AS wal_sample_utc,wal_bytes,stats_reset FROM pg_stat_wal;
SELECT datname,numbackends,xact_commit,xact_rollback,deadlocks,temp_bytes,stats_reset
FROM pg_stat_database WHERE datname=current_database();
SELECT state,wait_event_type,wait_event,count(*) AS sessions
FROM pg_stat_activity WHERE datname=current_database()
 AND backend_type='client backend' AND pid <> pg_backend_pid()
GROUP BY state,wait_event_type,wait_event ORDER BY sessions DESC;
COMMIT;
