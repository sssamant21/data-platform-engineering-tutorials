-- Run through the lab wrapper using a fresh direct psql 18 connection.
\set ON_ERROR_STOP on
\set AUTOCOMMIT on
\set VERBOSITY verbose
SET search_path = pg_catalog;
SET lock_timeout = '3s';
SET statement_timeout = '120s';
SET TIME ZONE 'UTC';

SELECT pg_backend_pid() AS job_pid, backend_start AS job_backend_start,
       current_database(), current_user, inet_server_addr(), inet_server_port()
FROM pg_stat_activity WHERE pid = pg_backend_pid();

DO $guard$
BEGIN
  IF current_database() <> 'ch084_lab'
     OR current_user <> 'ch084_maint' OR session_user <> current_user
     OR current_setting('is_superuser') <> 'off'
     OR current_setting('server_version_num')::int / 10000 <> 18
     OR pg_is_in_recovery() OR current_setting('transaction_read_only') <> 'off'
     OR current_setting('track_counts') <> 'on' THEN
    RAISE EXCEPTION 'Unexpected database, identity, version, server state or statistics configuration';
  END IF;
  IF NOT pg_try_advisory_lock(84084, 1) THEN
    RAISE EXCEPTION 'Chapter 084 job already running' USING ERRCODE = '55P03';
  END IF;
  IF NOT EXISTS (
    SELECT FROM pg_class
    WHERE oid = 'public.ch084_events'::regclass AND relkind = 'r'
      AND relpersistence = 'p' AND NOT relispartition AND NOT relhassubclass
      AND has_table_privilege(oid, 'MAINTAIN')
  ) THEN
    RAISE EXCEPTION 'Expected standalone fixture with MAINTAIN privilege';
  END IF;
END
$guard$;

SELECT relid AS target_oid, vacuum_count AS v_before, analyze_count AS a_before
FROM pg_stat_user_tables WHERE relid = 'public.ch084_events'::regclass
\gset
VACUUM (ANALYZE) public.ch084_events;

-- Allow a statistics flush. Absence of fresh evidence requires investigation.
SELECT pg_sleep(1.2);
SELECT vacuum_count, analyze_count, last_vacuum, last_analyze,
       (vacuum_count > :v_before AND analyze_count > :a_before) AS verified
FROM pg_stat_user_tables
WHERE relid = :target_oid AND relid = 'public.ch084_events'::regclass
\gset
\echo vacuum_count=:vacuum_count analyze_count=:analyze_count last_vacuum=:last_vacuum last_analyze=:last_analyze
\if :verified
  \echo CH084_VERIFIED
\else
  \echo CH084_UNVERIFIED
  DO $$ BEGIN RAISE EXCEPTION 'Inspect statistics before any retry'; END $$;
\endif
-- Session termination releases the advisory lock on every exit path.
