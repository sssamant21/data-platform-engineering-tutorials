-- PostgreSQL 18 read-only locale, encoding and checksum inventory.
-- Use a verified, approved observer connection. Missing versions are gaps.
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

\echo '=== Authenticated server identity and encoding ==='
SELECT clock_timestamp() AS observed_at,
       current_database() AS database_name, session_user AS session_role,
       current_user AS effective_role, inet_server_addr() AS server_address,
       inet_server_port() AS server_port, pg_is_in_recovery() AS in_recovery,
       current_setting('server_version') AS server_version,
       current_setting('data_checksums') AS data_checksums,
       current_setting('server_encoding') AS server_encoding,
       current_setting('client_encoding') AS client_encoding;

\echo '=== Selected database locale and collation versions ==='
WITH db AS MATERIALIZED (
  SELECT oid, datname, pg_catalog.pg_encoding_to_char(encoding) AS encoding,
         datlocprovider, datcollate, datctype, datlocale, datcollversion,
         pg_catalog.pg_database_collation_actual_version(oid) AS actual_version
  FROM pg_catalog.pg_database
  WHERE datname IN (current_database(),'template0','template1',
                    'chapter007_libc','chapter007_builtin')
)
SELECT oid, datname, encoding,
       CASE datlocprovider WHEN 'b' THEN 'builtin' WHEN 'c' THEN 'libc'
            WHEN 'i' THEN 'icu' ELSE datlocprovider::text END AS provider,
       datlocprovider, datcollate, datctype, datlocale,
       datcollversion AS recorded_collation_version, actual_version,
       CASE WHEN datcollversion IS NULL AND actual_version IS NULL THEN 'unversioned/unavailable'
            WHEN datcollversion IS NULL OR actual_version IS NULL THEN 'incomplete version evidence'
            WHEN datcollversion = actual_version THEN 'match'
            ELSE 'mismatch: investigate' END AS version_status
FROM db ORDER BY datname;

\echo '=== Current database observed checksum statistics (may reset/be null) ==='
SELECT datname, checksum_failures, checksum_last_failure, stats_reset
FROM pg_catalog.pg_stat_database WHERE datname = current_database();
COMMIT;
