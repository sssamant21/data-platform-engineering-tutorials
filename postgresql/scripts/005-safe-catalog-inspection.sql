-- PostgreSQL 18 bounded metadata inspection. Run with an approved observer
-- on an explicitly verified connection, using a fresh psql process.
\set ON_ERROR_STOP on
\pset pager off
\if :{?schema_name}
\else
  \set schema_name public
\endif
BEGIN READ ONLY;
SET LOCAL search_path = pg_catalog, pg_temp;
-- pg_settings reports these integer limits in ms. Zero means disabled.
-- Cap each limit locally; never loosen an already tighter positive limit.
\echo '=== Effective transaction-local diagnostic limits ==='
SELECT s.name AS timeout_name,
       pg_catalog.set_config(s.name,
         (CASE WHEN s.setting::bigint = 0 THEN caps.cap_ms
               ELSE LEAST(s.setting::bigint, caps.cap_ms) END)::text || 'ms',
         true) AS transaction_local_value
FROM pg_catalog.pg_settings AS s
JOIN (VALUES ('statement_timeout', 5000),
             ('lock_timeout', 1000),
             ('idle_in_transaction_session_timeout', 15000),
             ('transaction_timeout', 30000)) AS caps(name, cap_ms)
  ON s.name = caps.name
ORDER BY s.name;

\echo '=== Connection and requested schema ==='
SELECT clock_timestamp() AS observed_at, current_database() AS database_name,
       session_user AS session_role, current_user AS effective_role,
       pg_backend_pid() AS observer_pid, inet_server_addr() AS server_address,
       inet_server_port() AS server_port,
       current_setting('server_version') AS server_version,
       pg_is_in_recovery() AS in_recovery,
       current_setting('transaction_read_only') AS transaction_read_only;
SELECT :'schema_name' AS requested_schema, EXISTS (
  SELECT 1 FROM pg_catalog.pg_namespace WHERE nspname = :'schema_name'
) AS schema_exists;

\echo '=== Selected relation kinds (sample, up to 30) ==='
SELECT n.nspname AS schema_name, c.relname, c.relkind,
       pg_get_userbyid(c.relowner) AS owner, c.relpersistence
FROM pg_catalog.pg_class AS c
JOIN pg_catalog.pg_namespace AS n ON n.oid = c.relnamespace
WHERE n.nspname = :'schema_name'
  AND c.relkind IN ('r','p','v','m','f','S','i','I')
ORDER BY c.relname, c.oid LIMIT 30;

\echo '=== Installed extensions (sample, up to 30) ==='
SELECT extname, extversion
FROM pg_catalog.pg_extension ORDER BY extname LIMIT 30;

\echo '=== Session and effective role attributes (not all grants) ==='
SELECT rolname, rolsuper, rolcreaterole, rolcreatedb, rolcanlogin, rolreplication
FROM pg_catalog.pg_roles WHERE rolname IN (session_user, current_user)
ORDER BY rolname;

\echo '=== Effective session settings after local caps; RESET is session-specific ==='
SELECT name, setting AS session_effective_setting, unit, reset_val AS session_reset_value,
       source, context, pending_restart
FROM pg_catalog.pg_settings
WHERE name IN ('statement_timeout','lock_timeout','idle_in_transaction_session_timeout',
              'transaction_timeout','default_transaction_read_only','search_path','max_connections')
ORDER BY name;

\echo '=== Information schema visible tables/views (sample, up to 30) ==='
SELECT table_schema, table_name, table_type
FROM information_schema.tables
WHERE table_schema = :'schema_name'
ORDER BY table_name LIMIT 30;
COMMIT;
