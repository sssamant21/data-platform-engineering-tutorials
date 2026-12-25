-- Use a fresh psql -X -w -v ON_ERROR_STOP=1 -f invocation on each approved endpoint.
-- Restrict identifiers to the evidence store. This report cannot prove fencing.
BEGIN READ ONLY;
SET LOCAL search_path = pg_catalog;
SET LOCAL TIME ZONE 'UTC';
SET LOCAL lock_timeout = '2s';
SET LOCAL statement_timeout = '15s';
SELECT inet_server_addr(),inet_server_port(),pg_postmaster_start_time();
-- Chapter 094 read-only PostgreSQL 18 DR capstone preflight.
SELECT current_database() AS database_name,current_setting('server_version') AS version,
 pg_is_in_recovery() AS is_standby,clock_timestamp() AS observed_at,
 CASE WHEN NOT pg_is_in_recovery() THEN pg_current_wal_flush_lsn() END AS local_flush,
 CASE WHEN pg_is_in_recovery() THEN pg_last_wal_receive_lsn() END AS streamed_receive,
 CASE WHEN pg_is_in_recovery() THEN pg_last_wal_replay_lsn() END AS replay_lsn,
 CASE WHEN pg_is_in_recovery() THEN pg_get_wal_replay_pause_state() END AS pause_state;
SELECT pid,application_name,client_addr,reply_time,state,sync_state,sent_lsn,write_lsn,
 flush_lsn,replay_lsn,write_lag,flush_lag,replay_lag
FROM pg_stat_replication;
SELECT status,receive_start_tli,received_tli,last_msg_receipt_time,slot_name,receive_start_lsn,
 written_lsn,flushed_lsn,latest_end_lsn,latest_end_time
FROM pg_stat_wal_receiver;
SELECT slot_name,slot_type,active,restart_lsn,confirmed_flush_lsn,
 wal_status,safe_wal_size FROM pg_replication_slots;
SELECT archived_count,last_archived_time,failed_count,last_failed_time,stats_reset
FROM pg_stat_archiver;
SELECT clock_timestamp() AS wal_sample_utc,wal_bytes,stats_reset FROM pg_stat_wal;
SELECT datname,numbackends,xact_commit,xact_rollback,deadlocks,stats_reset
FROM pg_stat_database WHERE datname=current_database();
SELECT datname,pg_database_size(oid) AS database_bytes
FROM pg_database WHERE datallowconn AND (has_database_privilege(oid, 'CONNECT') OR pg_has_role(current_user, 'pg_read_all_stats', 'USAGE')) ORDER BY database_bytes DESC;
COMMIT;
