\set ON_ERROR_STOP on
BEGIN READ ONLY;
SET LOCAL search_path = pg_catalog;
SET LOCAL statement_timeout = '5s';
SET LOCAL TIME ZONE 'UTC';
SELECT 1 / CASE WHEN current_database()='ch066_lab' AND current_user='ch066_observer'
 AND session_user=current_user AND system_identifier::text=:'expected_id'
 AND inet_server_port()=55466 AND current_setting('server_version_num')::int/10000=18
 AND pg_is_in_recovery() AND pg_get_wal_replay_pause_state()='paused'
 AND current_setting('archive_mode')='off' AND current_setting('hot_standby')='on'
 AND current_setting('recovery_target_time')::timestamptz=:'target_utc'::timestamptz
 AND current_setting('recovery_target_action')='pause'
 AND current_setting('recovery_target_inclusive')='off'
 AND current_setting('recovery_target_timeline')::int=:'timeline'::int
 THEN 1 ELSE 0 END AS paused_target FROM pg_control_system() \gset
SELECT 1 / CASE WHEN (SELECT count(*) FROM ch066.events)=2
 AND EXISTS (SELECT FROM ch066.events WHERE event_key='run' AND description=:'run_id')
 AND EXISTS (SELECT FROM ch066.events WHERE event_key='before-target' AND description='must survive')
 AND NOT EXISTS (SELECT FROM ch066.events WHERE event_key='after-target')
 AND (SELECT count(*) FROM ch066.reference_data)=1
 AND EXISTS (SELECT FROM ch066.reference_data WHERE id=1 AND payload='recover-' || :'run_id')
 AND (SELECT count(*) FROM pg_constraint WHERE contype='p' AND conkey=ARRAY[1]::smallint[]
     AND conrelid IN ('ch066.events'::regclass,'ch066.reference_data'::regclass))=2
 THEN 1 ELSE 0 END AS correct_boundary \gset
SELECT pg_get_wal_replay_pause_state(),pg_last_wal_replay_lsn(),pg_last_xact_replay_timestamp();
SELECT * FROM ch066.events ORDER BY event_key;
SELECT * FROM ch066.reference_data;
ROLLBACK;
