-- PostgreSQL 18. Use a fresh psql -X -w -v ON_ERROR_STOP=1 -f process.
-- Restricted evidence only. No raw queries, client addresses or login names.
BEGIN READ ONLY;
SET LOCAL search_path = pg_catalog;
SET LOCAL TIME ZONE 'UTC';
SET LOCAL statement_timeout = '5s';
SET LOCAL lock_timeout = '1s';
SELECT current_database() AS database_name,current_setting('server_version') AS version,
 pg_postmaster_start_time() AS server_start,pg_is_in_recovery() AS is_standby,
 clock_timestamp() AS sampled_at;
-- Prioritize lock waiters and limit lock-manager lookups.
WITH sample AS MATERIALIZED (
 SELECT pid,backend_start,state,wait_event_type,wait_event,backend_type,
        xact_start,query_start,state_change
 FROM pg_stat_activity
 WHERE datname=current_database() AND pid <> pg_backend_pid()
 ORDER BY (wait_event_type='Lock') DESC NULLS LAST,xact_start NULLS LAST,pid
 LIMIT 50
)
SELECT pid,backend_start,backend_type,state,wait_event_type,wait_event,
 xact_start,clock_timestamp()-xact_start AS transaction_age,
 CASE WHEN state='active' THEN query_start END AS active_query_start,
 CASE WHEN state='active' THEN clock_timestamp()-query_start END AS active_query_age,
 clock_timestamp()-state_change AS state_age,
 CASE WHEN wait_event_type='Lock' THEN pg_blocking_pids(pid) END AS blocking_pids
FROM sample;
-- Current database only. A new wait can briefly lack a start timestamp.
SELECT pid,locktype,mode,waitstart,clock_timestamp()-waitstart AS observed_wait_age
FROM pg_locks
WHERE NOT granted AND pid IN (
 SELECT pid FROM pg_stat_activity WHERE datname=current_database()
 AND pid <> pg_backend_pid())
ORDER BY waitstart NULLS LAST,pid LIMIT 50;
-- Cluster-wide lock records. A single backend may hold many locks.
SELECT locktype,mode,granted,count(*) AS lock_records,
 count(DISTINCT pid) AS distinct_backend_pids
FROM pg_locks GROUP BY locktype,mode,granted ORDER BY lock_records DESC;
SELECT datname,numbackends,xact_commit,xact_rollback,deadlocks,temp_bytes,
 blks_read,blks_hit,stats_reset FROM pg_stat_database
WHERE datname=current_database();
SELECT pid,state,sync_state,sent_lsn,flush_lsn,replay_lsn,
 write_lag,flush_lag,replay_lag FROM pg_stat_replication;
SELECT status,flushed_lsn,last_msg_receipt_time,latest_end_lsn,latest_end_time FROM pg_stat_wal_receiver;
SELECT slot_name,slot_type,active,restart_lsn,wal_status,safe_wal_size FROM pg_replication_slots;
SELECT archived_count,last_archived_time,failed_count,last_failed_time,stats_reset
FROM pg_stat_archiver;
SELECT clock_timestamp() AS wal_sample_utc,wal_bytes,stats_reset FROM pg_stat_wal;
COMMIT;
