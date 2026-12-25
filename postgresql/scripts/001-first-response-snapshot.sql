-- Chapter 001: read-only first-response snapshot.
-- Reference major: PostgreSQL 18. Run in psql, outside a long explicit transaction.
-- Uses current connection credentials. No query text or application data is exported.
\set ON_ERROR_STOP on
\pset pager off
-- Run in a fresh psql process, never inside a caller's transaction.
BEGIN READ ONLY;
SET LOCAL search_path = pg_catalog, pg_temp;
-- Cap existing timeout settings in milliseconds; retain any tighter positive limits.
\echo '=== Effective transaction-local diagnostic limits ==='
SELECT s.name AS timeout_name,
       pg_catalog.set_config(s.name,
         (CASE WHEN s.setting::bigint = 0 THEN caps.cap_ms
               ELSE LEAST(s.setting::bigint, caps.cap_ms) END)::text || 'ms',
         true) AS transaction_local_value
FROM pg_catalog.pg_settings AS s
JOIN (VALUES ('statement_timeout', 5000), ('lock_timeout', 1000),
             ('idle_in_transaction_session_timeout', 15000),
             ('transaction_timeout', 30000)) AS caps(name, cap_ms)
  ON s.name = caps.name
ORDER BY s.name;

\echo '=== Identity and instance ==='
SELECT clock_timestamp() AT TIME ZONE 'UTC' AS captured_at_utc,
       current_database() AS database_name,
       session_user AS session_role,
       current_user AS effective_role,
       inet_server_addr() AS server_address,
       inet_server_port() AS server_port,
       current_setting('server_version') AS server_version,
       pg_is_in_recovery() AS in_recovery,
       current_setting('transaction_read_only') AS probe_transaction_read_only,
       pg_postmaster_start_time() AS server_started_at;

\echo '=== Selected settings: values must be read with their units ==='
SELECT name, setting, unit, context, source, pending_restart
FROM pg_settings
WHERE name IN ('max_connections', 'superuser_reserved_connections',
               'reserved_connections', 'shared_buffers', 'work_mem',
               'maintenance_work_mem', 'wal_level', 'archive_mode',
               'autovacuum', 'track_activities', 'track_counts')
ORDER BY name;

\echo '=== Client sessions: ordinary roles can have limited detail visibility ==='
SELECT datname, usename, application_name, COALESCE(state, 'unknown') AS activity_state,
       wait_event_type, wait_event, count(*) AS sessions
FROM pg_stat_activity
WHERE backend_type = 'client backend'
GROUP BY datname, usename, application_name, COALESCE(state, 'unknown'), wait_event_type, wait_event
ORDER BY sessions DESC, datname, usename
LIMIT 30;

\echo '=== Known non-idle client activity, without query text ==='
SELECT pid, datname, usename, application_name, state,
       clock_timestamp() - xact_start AS transaction_age,
       clock_timestamp() - query_start AS query_age,
       wait_event_type, wait_event
FROM pg_stat_activity
WHERE backend_type = 'client backend'
  AND pid <> pg_backend_pid()
  AND state IS NOT NULL
  AND state NOT IN ('idle', 'disabled')
ORDER BY xact_start NULLS LAST, query_start NULLS LAST
LIMIT 20;

\echo '=== Current database footprint: not filesystem free space ==='
-- This targeted call may still be expensive on a large database. Omit it if
-- collection cost is unacceptable; use a pre-collected capacity metric instead.
WITH footprint AS MATERIALIZED (
  SELECT current_database() AS database_name,
         pg_database_size(current_database()) AS database_size_bytes
)
SELECT database_name, database_size_bytes,
       pg_size_pretty(database_size_bytes) AS database_size
FROM footprint;

\echo '=== Database counters: rate calculations require another sample ==='
SELECT datname, numbackends, xact_commit, xact_rollback,
       deadlocks, stats_reset
FROM pg_stat_database
WHERE datname IS NOT NULL
ORDER BY datname
LIMIT 20;
COMMIT;
