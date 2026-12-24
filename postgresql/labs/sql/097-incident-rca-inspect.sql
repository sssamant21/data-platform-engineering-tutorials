-- PostgreSQL 18. Run with psql -X -w -v ON_ERROR_STOP=1 -f in a fresh session.
-- Keep PID and timing evidence restricted. No client identifiers or raw SQL.
BEGIN READ ONLY;
SET LOCAL search_path = pg_catalog;
SET LOCAL TIME ZONE 'UTC';
SET LOCAL statement_timeout = '5s';
SET LOCAL lock_timeout = '1s';
SELECT clock_timestamp() AS sampled_at,current_database() AS database_name,
 current_setting('server_version') AS version,pg_is_in_recovery() AS is_standby;
WITH sample AS MATERIALIZED (
 SELECT pid,backend_start,backend_type,state,wait_event_type,wait_event,
        xact_start,query_start,state_change
 FROM pg_stat_activity
 WHERE datname=current_database() AND pid <> pg_backend_pid()
 ORDER BY (wait_event_type='Lock') DESC NULLS LAST,xact_start NULLS LAST,pid
 LIMIT 60
)
SELECT pid,backend_start,backend_type,state,wait_event_type,wait_event,
 xact_start,clock_timestamp()-xact_start AS transaction_age,
 CASE WHEN state='active' THEN clock_timestamp()-query_start END AS active_query_age,
 clock_timestamp()-state_change AS state_age,
 CASE WHEN wait_event_type='Lock' THEN pg_blocking_pids(pid) END AS blocking_pids
FROM sample;
-- Cluster-wide records. One session may hold many locks.
SELECT locktype,mode,granted,count(*) AS lock_records,count(DISTINCT pid) AS backend_pids
FROM pg_locks GROUP BY locktype,mode,granted ORDER BY lock_records DESC;
SELECT datname,numbackends,xact_commit,xact_rollback,deadlocks,temp_bytes,
 stats_reset FROM pg_stat_database WHERE datname=current_database();
SELECT state,wait_event_type,wait_event,count(*) AS client_sessions
FROM pg_stat_activity WHERE datname=current_database()
 AND backend_type='client backend' AND pid <> pg_backend_pid()
GROUP BY state,wait_event_type,wait_event ORDER BY client_sessions DESC;
COMMIT;
