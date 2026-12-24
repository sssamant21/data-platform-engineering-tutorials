\set ON_ERROR_STOP on
-- Fresh psql session against the disposable primary only.
BEGIN;
SET LOCAL lock_timeout = '2s';
SET LOCAL statement_timeout = '5s';
SET LOCAL synchronous_commit = local;
SELECT coalesce(current_database() = 'lab067'
 AND current_setting('server_version_num')::int / 10000 = 18
 AND NOT pg_is_in_recovery()
 AND inet_server_addr() = :'primary_ip'::inet AND inet_server_port() = 5432
 AND system_identifier = :'cluster_id'::bigint
 AND (SELECT count(*) = 1 FROM pg_stat_replication
      WHERE application_name = 'standby067' AND state = 'streaming'
      AND client_addr = :'standby_ip'::inet), false) AS ready
FROM pg_control_system() \gset
\if :ready
CREATE TABLE IF NOT EXISTS public.marker067 (id uuid PRIMARY KEY);
INSERT INTO public.marker067 VALUES (gen_random_uuid()) RETURNING id AS marker \gset
COMMIT;
SELECT :'marker' AS marker, pg_current_wal_flush_lsn() AS target,
       left(pg_walfile_name(pg_current_wal_flush_lsn()),8) AS timeline_hex,
       clock_timestamp() AS observed_after_commit;
\else
ROLLBACK;
\echo Primary preflight failed
DO $$ BEGIN RAISE EXCEPTION 'Chapter 067 gate failed, see preceding message'; END $$;
\endif
