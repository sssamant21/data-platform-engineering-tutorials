-- PostgreSQL 18 architecture inspection; reads metadata only.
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
SELECT clock_timestamp() AS observed_at, current_database(), session_user AS session_role, current_user AS effective_role,
       current_setting('server_version') AS server_version,
       pg_is_in_recovery() AS in_recovery, pg_backend_pid() AS observer_pid;
SELECT backend_type, COALESCE(state, 'unknown') AS activity_state, count(*) AS processes
FROM pg_stat_activity GROUP BY backend_type, COALESCE(state, 'unknown')
ORDER BY backend_type, activity_state;
SELECT name, setting, unit, context, source
FROM pg_settings
WHERE name IN ('shared_buffers','wal_buffers','work_mem','hash_mem_multiplier',
 'maintenance_work_mem','autovacuum_work_mem','max_connections','max_wal_size',
 'checkpoint_timeout','checkpoint_completion_target','fsync',
 'synchronous_commit','synchronous_standby_names','data_directory')
ORDER BY name;
SELECT datname, temp_files, temp_bytes, blks_read, blks_hit, stats_reset
FROM pg_stat_database WHERE datname = current_database();
SELECT wal_records, wal_fpi, wal_bytes, wal_buffers_full, stats_reset
FROM pg_stat_wal;
-- PostgreSQL 18: scheduled/requested checkpoints may be skipped; num_done
-- and restartpoints_done represent completed operations.
SELECT num_timed, num_requested, num_done,
       restartpoints_timed, restartpoints_req, restartpoints_done,
       write_time, sync_time, buffers_written, slru_written, stats_reset
FROM pg_stat_checkpointer;
SELECT pg_relation_filepath('pg_catalog.pg_class'::regclass) AS example_catalog_path,
       pg_size_pretty(pg_total_relation_size('pg_catalog.pg_class'::regclass))
       AS example_catalog_total_size;
COMMIT;
