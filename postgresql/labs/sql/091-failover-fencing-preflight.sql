-- Run in a fresh psql -X -w -v ON_ERROR_STOP=1 -f process per endpoint.
-- Redact identifiers before sharing. This sample cannot establish writer authority.
BEGIN READ ONLY;
SET LOCAL search_path = pg_catalog;
SET LOCAL TIME ZONE 'UTC';
SET LOCAL lock_timeout = '2s';
SET LOCAL statement_timeout = '10s';
SELECT inet_server_addr(),inet_server_port(),pg_postmaster_start_time(),
       current_setting('default_transaction_read_only') AS session_default_read_only;
-- Chapter 091 read-only PostgreSQL 18 failover preflight; run on each node.
SELECT current_database() AS database_name,current_setting('server_version') AS version,
 pg_is_in_recovery() AS is_standby,clock_timestamp() AS observed_at,
 CASE WHEN NOT pg_is_in_recovery() THEN pg_current_wal_flush_lsn() END AS local_flush,
 CASE WHEN pg_is_in_recovery() THEN pg_last_wal_receive_lsn() END AS streamed_receive,
 CASE WHEN pg_is_in_recovery() THEN pg_last_wal_replay_lsn() END AS replayed;
SELECT pid,application_name,client_addr,reply_time,state,sync_state,
 sent_lsn,write_lsn,flush_lsn,replay_lsn,write_lag,flush_lag,replay_lag,
 CASE WHEN NOT pg_is_in_recovery()
 THEN pg_wal_lsn_diff(pg_current_wal_flush_lsn(),flush_lsn) END AS flush_gap_bytes,
 pg_wal_lsn_diff(flush_lsn,replay_lsn) AS flushed_pending_replay_bytes
FROM pg_stat_replication;
SELECT status,receive_start_tli,received_tli,last_msg_receipt_time,slot_name,receive_start_lsn,
 written_lsn,flushed_lsn,latest_end_lsn,latest_end_time
FROM pg_stat_wal_receiver;
SELECT slot_name,slot_type,active,restart_lsn,confirmed_flush_lsn,
 wal_status,safe_wal_size FROM pg_replication_slots;
SELECT archived_count,last_archived_time,failed_count,last_failed_time,stats_reset
FROM pg_stat_archiver;
SELECT name,setting,context,pending_restart FROM pg_settings WHERE name IN
 ('wal_level','synchronous_standby_names','max_wal_senders',
  'max_replication_slots','max_slot_wal_keep_size','archive_mode','synchronous_commit',
  'wal_log_hints','full_page_writes','data_checksums')
ORDER BY name;
COMMIT;
