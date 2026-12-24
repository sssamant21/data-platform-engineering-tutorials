\set ON_ERROR_STOP on
BEGIN READ ONLY;
SET LOCAL search_path = pg_catalog;
SET LOCAL statement_timeout = '5s';
SELECT 1 / CASE WHEN NOT pg_is_in_recovery() THEN 1 ELSE 0 END AS correct_role \gset
WITH sample AS MATERIALIZED (SELECT pg_current_wal_lsn() AS pos)
SELECT clock_timestamp(),pg_postmaster_start_time(),pid,application_name,state,sync_state,
 pos,sent_lsn,write_lsn,flush_lsn,replay_lsn,
 pg_wal_lsn_diff(pos,sent_lsn) AS unsent_bytes,
 pg_wal_lsn_diff(sent_lsn,write_lsn) AS send_write_bytes,
 pg_wal_lsn_diff(write_lsn,flush_lsn) AS unflushed_bytes,
 pg_wal_lsn_diff(flush_lsn,replay_lsn) AS replay_gap_bytes,
 write_lag,flush_lag,replay_lag,reply_time
FROM pg_stat_replication CROSS JOIN sample ORDER BY application_name;
SELECT slot_name,slot_type,active,restart_lsn,wal_status,safe_wal_size FROM pg_replication_slots;
SELECT archived_count,failed_count,last_archived_time,last_failed_time,stats_reset FROM pg_stat_archiver;
COMMIT;
