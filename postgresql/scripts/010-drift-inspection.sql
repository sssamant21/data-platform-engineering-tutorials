\set ON_ERROR_STOP on
\pset pager off
BEGIN READ ONLY;
SET LOCAL search_path = pg_catalog, pg_temp;
SELECT s.name, pg_catalog.set_config(s.name,
 (CASE WHEN s.setting::bigint = 0 THEN caps.cap_ms ELSE LEAST(s.setting::bigint, caps.cap_ms) END)::text || 'ms',true)
FROM pg_catalog.pg_settings s JOIN (VALUES ('statement_timeout',5000),('lock_timeout',1000),('idle_in_transaction_session_timeout',15000),('transaction_timeout',30000)) caps(name,cap_ms) ON s.name=caps.name;
\echo '=== Authenticated session and server identity ==='
SELECT clock_timestamp() AS captured_at, current_database() AS database_name,
       session_user AS login_role, current_user AS effective_role,
       inet_server_addr() AS server_addr, inet_server_port() AS server_port,
       pg_postmaster_start_time() AS server_started_at, pg_conf_load_time() AS config_loaded_at,
       pg_is_in_recovery() AS in_recovery, version() AS server_build;

\echo '=== All-settings pending restart summary and bounded sample ==='
SELECT count(*) FILTER (WHERE pending_restart) AS total_pending_restart
FROM pg_catalog.pg_settings;
SELECT name,setting,unit,source,sourcefile,sourceline,context,pending_restart
FROM pg_catalog.pg_settings WHERE pending_restart ORDER BY name LIMIT 50;

\echo '=== Configuration file errors: full count plus bounded selected/error rows ==='
WITH files AS MATERIALIZED (SELECT * FROM pg_catalog.pg_file_settings)
SELECT count(*) FILTER (WHERE error IS NOT NULL) AS total_file_errors,
       count(*) FILTER (WHERE name IN ('shared_buffers','work_mem','log_min_duration_statement',
           'fsync','full_page_writes','synchronous_commit','wal_level')
           OR error IS NOT NULL) AS total_matching_rows
FROM files;
SELECT sourcefile,sourceline,seqno,name,
       CASE WHEN name IN ('shared_buffers','work_mem','log_min_duration_statement',
                          'fsync','full_page_writes','synchronous_commit','wal_level')
            THEN setting ELSE NULL END AS selected_setting,applied,error
FROM pg_catalog.pg_file_settings
WHERE error IS NOT NULL OR name IN
 ('shared_buffers','work_mem','log_min_duration_statement','fsync','full_page_writes','synchronous_commit','wal_level')
ORDER BY (error IS NULL),seqno LIMIT 100;

\echo '=== Relevant role/database defaults (up to 50, total retained) ==='
SELECT COALESCE(d.datname,'<all databases>') AS database_scope,
       COALESCE(r.rolname,'<all roles>') AS role_scope, x.setting,
       count(*) OVER () AS total_matching_defaults
FROM pg_catalog.pg_db_role_setting AS s
LEFT JOIN pg_catalog.pg_database AS d ON d.oid=s.setdatabase
LEFT JOIN pg_catalog.pg_roles AS r ON r.oid=s.setrole
CROSS JOIN LATERAL pg_catalog.unnest(s.setconfig) AS x(setting)
WHERE s.setdatabase IN (0,(SELECT oid FROM pg_catalog.pg_database WHERE datname='ops_lab'))
  AND s.setrole IN (0,(SELECT oid FROM pg_catalog.pg_roles WHERE rolname='lab_observer'),
                     (SELECT oid FROM pg_catalog.pg_roles WHERE rolname='lab_app'))
  AND split_part(x.setting,'=',1) IN ('work_mem','statement_timeout','lock_timeout',
       'synchronous_commit','log_min_duration_statement','search_path')
ORDER BY database_scope,role_scope,x.setting LIMIT 50;

\echo '=== HBA parse errors: full count plus bounded sample (no authentication test) ==='
SELECT count(*) AS total_hba_errors FROM pg_catalog.pg_hba_file_rules WHERE error IS NOT NULL;
SELECT rule_number,file_name,line_number,error
FROM pg_catalog.pg_hba_file_rules WHERE error IS NOT NULL
ORDER BY file_name,line_number LIMIT 50;
COMMIT;
