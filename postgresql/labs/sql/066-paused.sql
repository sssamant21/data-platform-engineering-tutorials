\set ON_ERROR_STOP on
\ir 066-paused-guard.sql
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
