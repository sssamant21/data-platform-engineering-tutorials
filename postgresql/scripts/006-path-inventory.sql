-- PostgreSQL 18 read-only installation/directory metadata.
-- Use an approved settings reader on a verified connection. Hidden values
-- are explicit gaps, not evidence that default paths apply.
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

\echo '=== Authenticated server identity ==='
SELECT clock_timestamp() AS observed_at, current_database() AS database_name,
       session_user AS session_role, current_user AS effective_role,
       inet_server_addr() AS server_address, inet_server_port() AS server_port,
       current_setting('server_version') AS server_version,
       current_setting('server_version_num') AS server_version_num,
       pg_is_in_recovery() AS in_recovery,
       pg_postmaster_start_time() AS server_started_at;

\echo '=== Effective settings; absent rows/hidden fields are gaps ==='
SELECT requested.name, s.name IS NOT NULL AS setting_visible,
       s.setting, s.unit, s.source, s.context, s.pending_restart
FROM (VALUES ('data_directory'), ('config_file'), ('hba_file'), ('ident_file'),
             ('external_pid_file'), ('port'), ('listen_addresses'), ('unix_socket_directories'),
             ('logging_collector'), ('log_destination'), ('log_directory'), ('log_filename'),
             ('shared_preload_libraries')) AS requested(name)
LEFT JOIN pg_catalog.pg_settings AS s ON s.name = requested.name
ORDER BY requested.name;

\echo '=== Tablespaces (up to 30; built-in locations are empty) ==='
SELECT spcname, pg_catalog.pg_get_userbyid(spcowner) AS owner,
       CASE WHEN spcname = 'pg_default' THEN 'data_directory/base'
            WHEN spcname = 'pg_global' THEN 'data_directory/global'
            ELSE 'user-defined external location' END AS storage_kind,
       pg_catalog.pg_tablespace_location(oid) AS external_location,
       count(*) OVER () AS total_tablespaces
FROM pg_catalog.pg_tablespace
ORDER BY spcname LIMIT 30;

\echo '=== Extensions installed in the connected database (up to 30) ==='
SELECT extname, extversion, count(*) OVER () AS total_installed
FROM pg_catalog.pg_extension ORDER BY extname LIMIT 30;

\echo '=== Extensions available from this server installation (up to 30) ==='
SELECT name, default_version, installed_version, count(*) OVER () AS total_available
FROM pg_catalog.pg_available_extensions ORDER BY name LIMIT 30;
COMMIT;
