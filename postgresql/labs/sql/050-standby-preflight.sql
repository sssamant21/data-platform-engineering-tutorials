\set ON_ERROR_STOP on
-- Reuse Chapter 049's PostgreSQL 18 role, pause, receiver and timeline checks.
\ir 049-standby.sql
BEGIN READ ONLY;
SET LOCAL search_path = pg_catalog;
SET LOCAL statement_timeout = '10s';
SELECT 1 / CASE WHEN pg_is_in_recovery() THEN 1 ELSE 0 END AS still_standby \gset
SELECT c.datname,d.stats_reset,c.confl_tablespace,c.confl_lock,c.confl_snapshot,
       c.confl_bufferpin,c.confl_deadlock,c.confl_active_logicalslot
FROM pg_stat_database_conflicts c JOIN pg_stat_database d USING (datid)
ORDER BY c.datname;
SELECT clock_timestamp() AS finished_at,pg_last_wal_replay_lsn() AS final_sample_lsn,
       pg_get_wal_replay_pause_state() AS final_pause_state;
COMMIT;
