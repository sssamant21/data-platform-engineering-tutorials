\set ON_ERROR_STOP on
SET statement_timeout = '5s';
SELECT pg_is_in_recovery() AS recovering, pg_last_wal_receive_lsn() AS received,
       pg_last_wal_replay_lsn() AS replayed, clock_timestamp() AS sampled_at;
SELECT coalesce(current_database() = 'lab067'
 AND current_setting('server_version_num')::int / 10000 = 18
 AND pg_is_in_recovery() AND current_setting('transaction_read_only') = 'on'
 AND inet_server_addr() = :'standby_ip'::inet AND inet_server_port() = 5433
 AND system_identifier = :'cluster_id'::bigint
 AND pg_last_wal_receive_lsn() >= :'target'::pg_lsn
 AND pg_last_wal_replay_lsn() >= :'target'::pg_lsn
 AND EXISTS (SELECT FROM pg_stat_wal_receiver
             WHERE status = 'streaming' AND sender_host = :'primary_ip'
             AND sender_port = 5432
             AND upper(lpad(to_hex(received_tli),8,'0')) = :'timeline_hex')
, false) AS ready FROM pg_control_system() \gset
\if :ready
-- Take a new snapshot after checking replay.
SELECT EXISTS (SELECT FROM public.marker067 WHERE id = :'marker'::uuid)
 AND pg_is_in_recovery() AS visible \gset
\if :visible
SELECT :'marker' AS visible_marker, clock_timestamp() AS observed_visible;
\else
\echo Marker missing or recovery ended
DO $$ BEGIN RAISE EXCEPTION 'Chapter 067 gate failed, see preceding message'; END $$;
\endif
\else
\echo Check topology and replay before retry
DO $$ BEGIN RAISE EXCEPTION 'Chapter 067 gate failed, see preceding message'; END $$;
\endif
