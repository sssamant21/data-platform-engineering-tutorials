-- Planned direct streaming only. Use a fresh psql process with autocommit.
\set ON_ERROR_STOP on
SET statement_timeout = '10s';
SET default_transaction_read_only = on;
SELECT coalesce(current_setting('server_version_num')::int / 10000 = 18
 AND current_database() = 'lab070'
 AND pg_is_in_recovery()
 AND system_identifier = :'cluster_id'::bigint
 AND inet_server_addr() = :'target_ip'::inet
 AND inet_server_port() = :'target_port'::int
 AND :'barrier'::pg_lsn > '0/0'::pg_lsn
 AND pg_last_wal_receive_lsn() >= :'barrier'::pg_lsn
 AND pg_last_wal_replay_lsn() >= :'barrier'::pg_lsn
 AND EXISTS (SELECT FROM pg_stat_wal_receiver
             WHERE status = 'streaming' AND sender_host = :'upstream'
             AND sender_port = :'upstream_port'::int
             AND received_tli = :'source_tli'::int
             AND flushed_lsn >= :'barrier'::pg_lsn), false) AS ready
FROM pg_control_system() \gset
\if :ready
-- New snapshot after the replay check.
SELECT coalesce(pg_is_in_recovery()
 AND pg_get_wal_replay_pause_state() = 'not paused'
 AND EXISTS (SELECT FROM public.ch070_marker WHERE id = :'event_id'::uuid),
 false) AS visible \gset
\if :visible
SELECT clock_timestamp() AS checked_at, :'event_id'::uuid AS visible_marker,
       :'barrier'::pg_lsn AS source_barrier, pg_last_wal_replay_lsn() AS observed_replay;
\else
DO $$ BEGIN RAISE EXCEPTION 'Marker missing or recovery state changed'; END $$;
\endif
\else
DO $$ BEGIN RAISE EXCEPTION 'Verify target identity, upstream and WAL progress'; END $$;
\endif
