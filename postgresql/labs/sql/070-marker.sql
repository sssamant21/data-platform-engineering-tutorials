\set ON_ERROR_STOP on
SET statement_timeout = '10s';
SET lock_timeout = '2s';
SET idle_in_transaction_session_timeout = '15s';
BEGIN;
SELECT coalesce(current_database() = 'lab070'
 AND current_setting('server_version_num')::integer / 10000 = 18
 AND NOT pg_is_in_recovery() AND current_setting('fsync') = 'on'
 AND current_setting('transaction_read_only') = 'off'
 AND current_setting('synchronous_commit') IN ('local','remote_write','on','remote_apply')
 AND system_identifier = :'cluster_id'::bigint
 AND inet_server_addr() = :'leader_ip'::inet
 AND inet_server_port() = :'leader_port'::int
 AND :'confirm' = 'isolated070', false) AS ready
FROM pg_control_system() \gset
\if :ready
SELECT :'event_id'::uuid AS attempted_id, current_setting('synchronous_commit') AS mode;
INSERT INTO public.ch070_marker(id) VALUES (:'event_id'::uuid);
COMMIT;
SELECT :'event_id'::uuid AS committed_id, pg_current_wal_flush_lsn() AS barrier,
       clock_timestamp() AS sampled_after_commit, inet_server_addr() AS server_ip;
\else
ROLLBACK;
DO $$ BEGIN RAISE EXCEPTION 'Lab writer identity or durability mismatch'; END $$;
\endif
