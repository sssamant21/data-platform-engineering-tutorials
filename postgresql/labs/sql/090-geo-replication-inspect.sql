-- Use a fresh psql -X -w -v ON_ERROR_STOP=1 -f invocation per endpoint.
-- Restrict evidence access. Redact identifiers before sharing.
BEGIN READ ONLY;
SET LOCAL search_path = pg_catalog;
SET LOCAL TIME ZONE 'UTC';
SET LOCAL statement_timeout = '10s';
SET LOCAL lock_timeout = '2s';
SELECT inet_server_addr(),inet_server_port(),pg_postmaster_start_time();
SELECT current_database() AS database_name,current_setting('server_version') AS version,
 pg_is_in_recovery() AS is_standby,clock_timestamp() AS inspected_at,
 CASE WHEN NOT pg_is_in_recovery() THEN pg_current_wal_flush_lsn() END AS local_primary_flush,
 CASE WHEN pg_is_in_recovery() THEN pg_last_wal_receive_lsn() END AS streamed_receive,
 CASE WHEN pg_is_in_recovery() THEN pg_last_wal_replay_lsn() END AS replayed,
 CASE WHEN pg_is_in_recovery() THEN pg_last_xact_replay_timestamp() END AS replayed_xact_time;
-- Direct downstream senders only. Cascading standbys may also have rows.
SELECT pid,application_name,client_addr,reply_time,state,sync_state,sent_lsn,write_lsn,
 flush_lsn,replay_lsn,write_lag,flush_lag,replay_lag,
 CASE WHEN NOT pg_is_in_recovery()
 THEN pg_wal_lsn_diff(pg_current_wal_flush_lsn(),flush_lsn) END AS primary_minus_remote_flush_bytes,
 pg_wal_lsn_diff(flush_lsn,replay_lsn) AS remote_flush_minus_replay_bytes
FROM pg_stat_replication;
SELECT status,receive_start_lsn,receive_start_tli,written_lsn,flushed_lsn,
 received_tli,latest_end_lsn,latest_end_time,last_msg_receipt_time,slot_name
FROM pg_stat_wal_receiver;
SELECT slot_name,slot_type,active,restart_lsn,confirmed_flush_lsn,
 wal_status,safe_wal_size FROM pg_replication_slots;
SELECT archived_count,last_archived_time,failed_count,last_failed_time,stats_reset
FROM pg_stat_archiver;
SELECT clock_timestamp() AS wal_sample_utc,wal_bytes,stats_reset FROM pg_stat_wal;
SELECT datname,age(datfrozenxid) AS xid_age FROM pg_database ORDER BY xid_age DESC;
SELECT name,setting,unit,context,pending_restart
FROM pg_settings WHERE name IN
 ('wal_level','max_wal_senders','max_replication_slots','max_slot_wal_keep_size',
 'wal_keep_size','archive_mode','synchronous_commit','synchronous_standby_names',
 'full_page_writes','wal_log_hints','data_checksums')
ORDER BY name;
COMMIT;
