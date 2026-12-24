\set ON_ERROR_STOP on
BEGIN READ ONLY;
SET LOCAL search_path = pg_catalog;
SET LOCAL statement_timeout = '5s';
SET LOCAL lock_timeout = '1s';
SELECT clock_timestamp() AS observed_at,pg_backend_pid() AS observer_pid,
 current_database(),current_user,inet_server_addr(),inet_server_port(),pg_is_in_recovery(),
 current_setting('server_version') AS version,
 current_setting('max_connections')::int AS max_connections,
 current_setting('superuser_reserved_connections')::int AS superuser_reserved,
 current_setting('reserved_connections')::int AS reserved_connections;
SELECT datname,usename,application_name,state,count(*) AS client_sessions
FROM pg_stat_activity WHERE backend_type='client backend'
GROUP BY 1,2,3,4 ORDER BY client_sessions DESC,1,2,3,4;
SELECT pid,backend_start,datname,usename,application_name,state,wait_event_type,wait_event,
 clock_timestamp()-xact_start AS transaction_age,
 CASE WHEN state='active' THEN clock_timestamp()-query_start END AS active_query_age,
 clock_timestamp()-state_change AS state_age
FROM pg_stat_activity
WHERE backend_type='client backend' AND pid<>pg_backend_pid()
ORDER BY xact_start NULLS LAST,pid LIMIT 30;
-- Bound lock-manager calls before inspecting blocking relationships.
WITH waiters AS MATERIALIZED (
 SELECT pid,backend_start,datname,usename,wait_event
 FROM pg_stat_activity WHERE wait_event_type='Lock' AND pid<>pg_backend_pid()
 ORDER BY query_start NULLS LAST,pid LIMIT 30
)
SELECT w.pid AS blocked_pid,w.backend_start AS blocked_start,w.datname,w.usename,w.wait_event,
 b.blocker_pid,a.backend_start AS blocker_start,a.usename AS blocker_user,a.state AS blocker_state
FROM waiters w CROSS JOIN LATERAL unnest(pg_blocking_pids(w.pid)) b(blocker_pid)
LEFT JOIN pg_stat_activity a ON a.pid=b.blocker_pid ORDER BY w.pid,b.blocker_pid LIMIT 60;
ROLLBACK;
