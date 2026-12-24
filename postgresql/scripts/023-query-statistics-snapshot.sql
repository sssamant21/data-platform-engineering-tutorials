-- PG18 / public pg_stat_statements installed. psql -X -qAt -v source_id=...
-- Schema v2: bounded connected database + lab_app cohort; no query text or reset.
\set ON_ERROR_STOP on
\set QUIET on
\if :{?source_id}
\else
  SELECT 1/0;
\endif
BEGIN READ ONLY;
SET LOCAL statement_timeout='5s';
SET LOCAL lock_timeout='1s';
SET LOCAL TIME ZONE 'UTC';
SELECT 1 / CASE WHEN current_setting('server_version_num')::integer / 10000=18
 AND length(:'source_id') BETWEEN 1 AND 128 AND :'source_id' ~ '^[A-Za-z0-9_.:-]+$'
 AND current_setting('compute_query_id') IN ('auto','on')
 AND current_setting('pg_stat_statements.track') IN ('top','all')
 AND EXISTS (SELECT 1 FROM pg_extension e JOIN pg_namespace n ON n.oid=e.extnamespace
    WHERE e.extname='pg_stat_statements' AND n.nspname='public')
 AND EXISTS (SELECT 1 FROM pg_roles WHERE rolname='lab_app')
 THEN 1 ELSE 0 END AS verified_source \gset
SELECT clock_timestamp() AS capture_start \gset
SELECT jsonb_build_object('global_reset', stats_reset, 'dealloc', dealloc) AS info_before
FROM public.pg_stat_statements_info \gset
WITH entries AS MATERIALIZED (
 SELECT s.userid::bigint, s.dbid::bigint, s.queryid::text, s.toplevel,
        s.stats_since, s.calls, s.total_exec_time, s.rows,
        s.shared_blks_hit, s.shared_blks_read, s.temp_blks_written
 FROM public.pg_stat_statements(false) s
 WHERE s.dbid=(SELECT oid FROM pg_database WHERE datname=current_database())
   AND s.userid=(SELECT oid FROM pg_roles WHERE rolname='lab_app')
 ORDER BY s.queryid, s.toplevel LIMIT 201
)
SELECT jsonb_build_object('truncated', count(*)>200,
 'entries', COALESCE(jsonb_agg(to_jsonb(e) ORDER BY e.queryid,e.toplevel),'[]'::jsonb)) AS cohort
FROM entries e \gset
-- Separate commands ensure info is read before and after enumeration.
SELECT jsonb_build_object(
 'schema_version',2, 'source_id',:'source_id',
 'server_addr',host(inet_server_addr()), 'server_port',inet_server_port(),
 'server_version_num',current_setting('server_version_num')::integer,
 'postmaster_start',pg_postmaster_start_time(), 'in_recovery',pg_is_in_recovery(),
 'database_oid',(SELECT oid::bigint FROM pg_database WHERE datname=current_database()),
 'database_name',current_database(), 'role_oid',(SELECT oid::bigint FROM pg_roles WHERE rolname='lab_app'),
 'role_name','lab_app', 'extension_oid',e.oid::bigint, 'extension_version',e.extversion,
 'policy',jsonb_build_object('compute_query_id',current_setting('compute_query_id'),
   'track',current_setting('pg_stat_statements.track'),
   'track_utility',current_setting('pg_stat_statements.track_utility'),
   'track_planning',current_setting('pg_stat_statements.track_planning'),
   'save',current_setting('pg_stat_statements.save'),
   'max',current_setting('pg_stat_statements.max')::integer),
 'capture_start',:'capture_start'::timestamptz, 'sampled_at',clock_timestamp(),
 'global_reset',info.stats_reset, 'dealloc',info.dealloc,
 'info_before',:'info_before'::jsonb
) || :'cohort'::jsonb
FROM public.pg_stat_statements_info info CROSS JOIN pg_extension e
WHERE e.extname='pg_stat_statements';
COMMIT;
