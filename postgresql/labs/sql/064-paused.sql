\set ON_ERROR_STOP on
BEGIN READ ONLY;
SET LOCAL search_path = pg_catalog;
SET LOCAL statement_timeout = '5s';
SET LOCAL TIME ZONE 'UTC';
SELECT 1 / CASE WHEN current_database()='ch064_lab' AND pg_is_in_recovery()
 AND system_identifier::text=:'expected_id' AND inet_server_port()=55464
 AND current_setting('server_version_num')::int / 10000=18
 AND current_setting('hot_standby')='on' AND current_setting('archive_mode')='off'
 AND current_setting('recovery_target_action')='pause'
 AND current_setting('recovery_target_inclusive')='off'
 AND current_setting('recovery_target_timeline')::int=:'timeline'::int
 AND current_setting('recovery_target_time')::timestamptz=:'target_utc'::timestamptz
 AND pg_get_wal_replay_pause_state()='paused'
 THEN 1 ELSE 0 END AS reached FROM pg_control_system() \gset
SELECT 1 / CASE WHEN (SELECT count(*) FROM ch064.events)=2
 AND EXISTS (SELECT FROM ch064.events WHERE event_key='run' AND phase=:'run_id')
 AND EXISTS (SELECT FROM ch064.events WHERE event_key='before-target' AND phase='keep')
 AND NOT EXISTS (SELECT FROM ch064.events WHERE event_key='after-target')
 THEN 1 ELSE 0 END AS boundary_ok \gset
SELECT clock_timestamp(),pg_is_in_recovery(),pg_get_wal_replay_pause_state(),
 pg_last_wal_replay_lsn(),pg_last_xact_replay_timestamp();
SELECT event_key,phase,inserted_at FROM ch064.events ORDER BY event_key;
ROLLBACK;
