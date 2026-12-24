\set ON_ERROR_STOP on
BEGIN READ ONLY;
SET LOCAL search_path = pg_catalog;
SET LOCAL statement_timeout = '5s';
SELECT 1 / CASE WHEN pg_is_in_recovery() THEN 1 ELSE 0 END AS correct_role \gset
WITH sample AS MATERIALIZED (
 SELECT pg_last_wal_receive_lsn() AS received, pg_last_wal_replay_lsn() AS replayed
)
SELECT clock_timestamp(),pg_postmaster_start_time(),received,replayed,
 pg_wal_lsn_diff(received,replayed) AS stream_flush_replay_bytes,
 pg_get_wal_replay_pause_state(),pg_last_xact_replay_timestamp() AS last_replayed_xact_time
FROM sample;
SELECT status,receive_start_lsn,written_lsn,flushed_lsn,received_tli,
 latest_end_lsn,latest_end_time,last_msg_receipt_time,slot_name,sender_port FROM pg_stat_wal_receiver;
SELECT c.datname,d.stats_reset,c.confl_tablespace,c.confl_lock,c.confl_snapshot,
 c.confl_bufferpin,c.confl_deadlock,c.confl_active_logicalslot
FROM pg_stat_database_conflicts c JOIN pg_stat_database d USING (datid)
WHERE c.datname=current_database();
SELECT pid,backend_type,state,wait_event_type,wait_event,
 clock_timestamp()-query_start AS query_age,clock_timestamp()-xact_start AS transaction_age
FROM pg_stat_activity WHERE pid<>pg_backend_pid() AND
 (backend_type IN ('startup','walreceiver') OR
  (datname=current_database() AND state IN ('active','idle in transaction','idle in transaction (aborted)')))
ORDER BY xact_start NULLS LAST LIMIT 20;
SELECT name,setting,unit FROM pg_settings WHERE name IN
 ('hot_standby_feedback','max_standby_streaming_delay','max_standby_archive_delay',
  'recovery_min_apply_delay','log_recovery_conflict_waits') ORDER BY name;
COMMIT;
