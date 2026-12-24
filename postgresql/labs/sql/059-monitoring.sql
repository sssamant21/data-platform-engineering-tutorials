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
 current_setting('reserved_connections')::int AS reserved_connections,
 current_setting('max_connections')::int - current_setting('superuser_reserved_connections')::int
 - current_setting('reserved_connections')::int AS ordinary_slots_before_headroom;
SELECT backend_type,count(*) AS processes FROM pg_stat_activity
GROUP BY backend_type ORDER BY backend_type;
SELECT datname,usename,application_name,state,count(*) AS client_sessions
FROM pg_stat_activity WHERE backend_type='client backend'
GROUP BY 1,2,3,4 ORDER BY client_sessions DESC,1,2,3,4;
SELECT state,count(*) AS client_sessions FROM pg_stat_activity
WHERE backend_type='client backend' GROUP BY state ORDER BY state;
SELECT pid,backend_start,datname,usename,application_name,state,wait_event_type,wait_event,
 clock_timestamp()-xact_start AS transaction_age,
 CASE WHEN state='active' THEN clock_timestamp()-query_start END AS active_query_age,
 clock_timestamp()-state_change AS state_age
FROM pg_stat_activity
WHERE backend_type='client backend' AND pid<>pg_backend_pid() AND xact_start IS NOT NULL
ORDER BY xact_start,pid LIMIT 20;
SELECT datname,numbackends,xact_commit,xact_rollback,deadlocks,stats_reset
FROM pg_stat_database WHERE datname IS NOT NULL ORDER BY numbackends DESC,datname;
ROLLBACK;
