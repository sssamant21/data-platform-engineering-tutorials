-- PostgreSQL 18. Fresh authenticated lab_observer or lab_app session.
-- Run via the guarded Chapter 008/009 session helper. Quiet psql output only;
-- capture stderr and exit status separately. Collection time/build/start time
-- belong in the evidence report. Source paths and settings are private.
\set ON_ERROR_STOP on
\pset pager off
BEGIN READ ONLY;
SET LOCAL search_path = pg_catalog, pg_temp;
-- Cap timeouts while retaining any tighter positive effective limit. \gset
-- suppresses the one-row result to keep stdout exclusively CSV.
SELECT pg_catalog.set_config('statement_timeout',
  (CASE WHEN s.setting::bigint=0 THEN 5000 ELSE LEAST(s.setting::bigint,5000) END)::text || 'ms',true)
  AS capture_statement_timeout
FROM pg_catalog.pg_settings s WHERE s.name='statement_timeout' \gset
SELECT pg_catalog.set_config('lock_timeout',
  (CASE WHEN s.setting::bigint=0 THEN 1000 ELSE LEAST(s.setting::bigint,1000) END)::text || 'ms',true)
  AS capture_lock_timeout
FROM pg_catalog.pg_settings s WHERE s.name='lock_timeout' \gset
COPY (
  SELECT requested.name, (s.name IS NOT NULL) AS setting_visible,
         COALESCE(s.setting,'') AS setting, COALESCE(s.unit,'') AS unit,
         COALESCE(s.source,'') AS source, COALESCE(s.context,'') AS context,
         COALESCE(s.sourcefile,'') AS sourcefile,
         CASE WHEN s.name IS NULL THEN 'hidden_setting'
              WHEN s.sourcefile IS NOT NULL THEN 'visible'
              WHEN s.source='configuration file' THEN 'unavailable'
              ELSE 'not_applicable' END AS sourcefile_status,
         CASE WHEN s.pending_restart THEN 't' WHEN s.pending_restart=false THEN 'f'
              ELSE '' END AS pending_restart,
         (current_setting('server_version_num')::integer / 10000)::text AS server_major,
         pg_is_in_recovery() AS is_in_recovery,
         session_user::text AS login_role, current_user::text AS effective_role,
         current_database()::text AS database_name,
         host(inet_server_addr()) AS server_address, inet_server_port() AS server_port
  FROM (VALUES ('data_directory'),('port'),('listen_addresses'),('shared_buffers'),
               ('max_connections'),('work_mem'),('fsync'),('full_page_writes'),
               ('synchronous_commit'),('wal_level'),('synchronous_standby_names'),
               ('log_min_duration_statement')) AS requested(name)
  LEFT JOIN pg_catalog.pg_settings s ON s.name=requested.name
  ORDER BY requested.name
) TO STDOUT WITH (FORMAT csv, HEADER true);
COMMIT;
