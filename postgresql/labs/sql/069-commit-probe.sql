\set ON_ERROR_STOP on
SET application_name = 'ch069_probe';
SET statement_timeout = '10s';
SET lock_timeout = '2s';
SET idle_in_transaction_session_timeout = '15s';
SELECT coalesce(current_database() = 'ch069_lab'
 AND current_setting('server_version_num')::integer / 10000 = 18
 AND NOT pg_is_in_recovery() AND current_setting('fsync') = 'on'
 AND system_identifier = :'expected_id'::bigint
 AND inet_server_addr() = :'expected_ip'::inet
 AND inet_server_port() = :'expected_port'::int
 AND :'confirm' = 'isolated069'
 AND :'mode' IN ('local','remote_write','on','remote_apply')
 AND :'policy' IN ('','FIRST 1 (standby_a, standby_b)','ANY 2 (standby_a, standby_b)')
 AND current_setting('synchronous_standby_names') = :'policy'
 AND (:'policy' <> '' OR :'mode' = 'local'), false) AS ready
FROM pg_control_system() \gset
\if :ready
BEGIN;
SET LOCAL synchronous_commit = :'mode';
SELECT gen_random_uuid() AS event_id \gset
SELECT pg_backend_pid() AS writer_pid, :'event_id' AS event_id,
       current_setting('synchronous_commit') AS mode,
       current_setting('synchronous_standby_names') AS policy;
INSERT INTO public.commit_probe(event_id) VALUES (:'event_id'::uuid);
\timing on
COMMIT;
\timing off
\else
DO $$ BEGIN RAISE EXCEPTION 'Check lab identity, mode and effective policy'; END $$;
\endif
