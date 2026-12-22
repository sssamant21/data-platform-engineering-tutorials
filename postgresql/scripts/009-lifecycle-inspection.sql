\set ON_ERROR_STOP on
\pset pager off
BEGIN READ ONLY;
SET LOCAL search_path = pg_catalog, pg_temp;
SELECT s.name, pg_catalog.set_config(s.name,
 (CASE WHEN s.setting::bigint = 0 THEN caps.cap_ms ELSE LEAST(s.setting::bigint, caps.cap_ms) END)::text || 'ms',true)
FROM pg_catalog.pg_settings s JOIN (VALUES ('statement_timeout',5000),('lock_timeout',1000),('idle_in_transaction_session_timeout',15000),('transaction_timeout',30000)) caps(name,cap_ms) ON s.name=caps.name;
\echo '=== Authenticated endpoint and process identity ==='
SELECT clock_timestamp() AS observed_at, version() AS server_build,
       inet_server_addr() AS server_address, inet_server_port() AS server_port,
       current_database() AS database_name, session_user AS session_role,
       current_user AS effective_role, pg_postmaster_start_time() AS postmaster_started_at,
       pg_is_in_recovery() AS is_standby;

\echo '=== Visible durability and lifecycle settings ==='
SELECT requested.name, s.name IS NOT NULL AS setting_visible,
       s.setting, s.unit, s.source, s.pending_restart
FROM (VALUES ('data_directory'),('port'),('fsync'),('full_page_writes'),
             ('synchronous_commit'),('synchronous_standby_names'),('wal_level'),
             ('logging_collector'),('log_destination')) AS requested(name)
LEFT JOIN pg_catalog.pg_settings AS s ON s.name=requested.name
ORDER BY requested.name;

\echo '=== WAL senders (up to 20; not proof of replay) ==='
SELECT application_name, state, sync_state,
       sent_lsn, write_lsn, flush_lsn, replay_lsn, count(*) OVER () AS total_senders
FROM pg_catalog.pg_stat_replication ORDER BY application_name, pid LIMIT 20;

\echo '=== Local WAL receiver and replay evidence (interpret with current role) ==='
SELECT status, sender_host, sender_port, slot_name,
       written_lsn, flushed_lsn, latest_end_lsn
FROM pg_catalog.pg_stat_wal_receiver;
SELECT pg_is_in_recovery() AS in_recovery,
       pg_last_wal_receive_lsn() AS last_receive_lsn,
       pg_last_wal_replay_lsn() AS last_replay_lsn,
       pg_last_xact_replay_timestamp() AS last_replay_timestamp;

\echo '=== Chapter 009 sessions only (up to 20; no SQL text) ==='
SELECT pid, application_name, usename, datname, state, xact_start, backend_xid,
       count(*) OVER () AS total_exercise_sessions
FROM pg_catalog.pg_stat_activity
WHERE datname=current_database() AND application_name LIKE 'chapter009-%'
ORDER BY pid LIMIT 20;

SELECT datname, numbackends, stats_reset
FROM pg_catalog.pg_stat_database WHERE datname=current_database();
COMMIT;
