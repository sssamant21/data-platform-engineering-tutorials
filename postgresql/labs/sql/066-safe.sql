-- DR11 requires a second fresh working copy with the later target.
\set ON_ERROR_STOP on
\ir 066-paused-guard.sql
SELECT 1 / CASE WHEN :'second_ack'::timestamptz < :'target_utc'::timestamptz
 AND :'target_utc'::timestamptz < :'incident_utc'::timestamptz
 AND (SELECT count(*) FROM ch066.events)=3
 AND EXISTS (SELECT FROM ch066.events WHERE event_key='run' AND description=:'run_id')
 AND EXISTS (SELECT FROM ch066.events WHERE event_key='before-target' AND description='must survive')
 AND EXISTS (SELECT FROM ch066.events WHERE event_key='after-target' AND description='must be absent')
 AND (SELECT count(*) FROM ch066.reference_data)=1
 AND EXISTS (SELECT FROM ch066.reference_data WHERE id=1 AND payload='recover-' || :'run_id')
 AND (SELECT count(*) FROM pg_constraint WHERE contype='p' AND conkey=ARRAY[1]::smallint[]
     AND conrelid IN ('ch066.events'::regclass,'ch066.reference_data'::regclass))=2
 THEN 1 ELSE 0 END AS correct_boundary \gset
SELECT pg_get_wal_replay_pause_state(),pg_last_wal_replay_lsn(),pg_last_xact_replay_timestamp();
SELECT * FROM ch066.events ORDER BY event_key;
SELECT * FROM ch066.reference_data;
ROLLBACK;
