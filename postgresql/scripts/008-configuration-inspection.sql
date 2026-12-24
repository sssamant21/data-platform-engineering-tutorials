-- PostgreSQL 18 configuration evidence. Requires approved pg_file_settings access.
-- Query file intent separately from running settings; collection timeouts are local.
\set ON_ERROR_STOP on
\pset pager off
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

\echo '=== Authenticated server identity and timestamps ==='
SELECT clock_timestamp() AS observed_at, current_database() AS database_name,
       session_user AS session_role, current_user AS effective_role,
       inet_server_addr() AS server_addr, inet_server_port() AS server_port,
       current_setting('server_version') AS server_version,
       pg_postmaster_start_time() AS server_started_at,
       pg_conf_load_time() AS configuration_loaded_at, pg_is_in_recovery() AS in_recovery;

\echo '=== Running settings (statement_timeout/diagnostic limits modified locally above) ==='
SELECT requested.name, s.name IS NOT NULL AS setting_visible, s.setting, s.unit,
       s.context, s.source, s.boot_val, s.reset_val, s.sourcefile, s.sourceline, s.pending_restart
FROM (VALUES ('log_min_duration_statement'), ('shared_buffers'), ('work_mem'),
             ('statement_timeout'), ('lock_timeout'), ('block_size')) AS requested(name)
LEFT JOIN pg_catalog.pg_settings AS s ON s.name = requested.name
ORDER BY requested.name;

\echo '=== File intent (up to 50; total and error count retained) ==='
WITH files AS MATERIALIZED (SELECT * FROM pg_catalog.pg_file_settings)
SELECT seqno, sourcefile, sourceline, name, setting, applied, error,
       count(*) OVER () AS matching_rows,
       count(*) FILTER (WHERE error IS NOT NULL) OVER () AS matching_errors
FROM files
WHERE name IN ('log_min_duration_statement','shared_buffers','statement_timeout') OR error IS NOT NULL
ORDER BY (error IS NULL), seqno LIMIT 50;

\echo '=== All pending restart parameters (up to 50) ==='
SELECT name, context, setting, unit, source, count(*) OVER () AS total_pending
FROM pg_catalog.pg_settings WHERE pending_restart ORDER BY name LIMIT 50;

\echo '=== Login default settings relevant to lab_app, ops_lab (up to 20) ==='
SELECT COALESCE(d.datname,'all databases') AS database_scope,
       COALESCE(r.rolname,'all roles') AS role_scope, cfg.item,
       count(*) OVER () AS total_matching_defaults
FROM pg_catalog.pg_db_role_setting AS s
CROSS JOIN LATERAL pg_catalog.unnest(s.setconfig) AS cfg(item)
LEFT JOIN pg_catalog.pg_database AS d ON d.oid=s.setdatabase
LEFT JOIN pg_catalog.pg_roles AS r ON r.oid=s.setrole
WHERE s.setdatabase IN (0,(SELECT oid FROM pg_catalog.pg_database WHERE datname='ops_lab'))
  AND s.setrole IN (0,(SELECT oid FROM pg_catalog.pg_roles WHERE rolname='lab_app'))
  AND cfg.item LIKE 'statement_timeout=%'
ORDER BY database_scope, role_scope, cfg.item LIMIT 20;
COMMIT;
