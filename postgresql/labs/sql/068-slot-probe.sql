\set ON_ERROR_STOP on
SET statement_timeout = '10s';
SET lock_timeout = '2s';
SET idle_in_transaction_session_timeout = '15s';
SET idle_session_timeout = '30s';
SELECT coalesce(current_database() = 'lab068'
 AND current_setting('server_version_num')::int / 10000 = 18
 AND system_identifier = :'expected_id'::bigint
 AND inet_server_addr() = :'expected_ip'::inet
 AND inet_server_port() = :'expected_port'::integer
 AND NOT pg_is_in_recovery()
 AND current_setting('wal_level') IN ('replica','logical')
 AND current_setting('max_replication_slots')::int > 0
 AND NOT EXISTS (SELECT FROM pg_replication_slots)
 AND NOT EXISTS (SELECT FROM pg_stat_replication)
 AND :'confirm' = 'isolated068', false) AS ready,
 'ch068_' || pg_backend_pid() AS probe
FROM pg_control_system() \gset
\if :ready
SELECT * FROM pg_create_physical_replication_slot(:'probe', true, true);
SELECT pg_current_wal_insert_lsn() AS start_lsn \gset
SELECT slot_name,temporary,active,active_pid,restart_lsn,wal_status,safe_wal_size
FROM pg_replication_slots WHERE slot_name = :'probe';
BEGIN;
CREATE TABLE public.ch068_wal_probe(id integer PRIMARY KEY, payload text NOT NULL);
INSERT INTO public.ch068_wal_probe
SELECT g, repeat('x',100) FROM generate_series(1,1000) AS g;
ROLLBACK;
SELECT slot_name,temporary,active,active_pid,restart_lsn,wal_status,safe_wal_size,
       invalidation_reason,
       pg_wal_lsn_diff(pg_current_wal_insert_lsn(), :'start_lsn') AS generated_span_bytes,
       pg_wal_lsn_diff(pg_current_wal_insert_lsn(), restart_lsn) AS restart_distance_bytes
FROM pg_replication_slots WHERE slot_name = :'probe';
SELECT EXISTS (SELECT FROM pg_replication_slots WHERE slot_name = :'probe'
 AND temporary AND slot_type = 'physical' AND active_pid = pg_backend_pid()
 AND restart_lsn IS NOT NULL AND wal_status IN ('reserved','extended')
 AND invalidation_reason IS NULL AND pg_current_wal_insert_lsn() > :'start_lsn'::pg_lsn)
 AS verified \gset
\if :verified
\echo Probe observed. Reconnect to verify cleanup.
\else
DO $$ BEGIN RAISE EXCEPTION 'Slot evidence incomplete'; END $$;
\endif
\else
DO $$ BEGIN RAISE EXCEPTION 'Isolated primary preflight failed'; END $$;
\endif
