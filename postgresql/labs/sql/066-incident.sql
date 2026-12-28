-- Dedicated synthetic source only. Run once after protecting the verified base.
\set ON_ERROR_STOP on
\set AUTOCOMMIT on
SET TIME ZONE 'UTC';
SET DateStyle = 'ISO, YMD';
BEGIN;
\ir 066-source-guard.sql
SELECT 1 / CASE WHEN (SELECT count(*) FROM ch066.events)=1
 AND EXISTS (SELECT FROM ch066.events WHERE event_key='run' AND description=:'run_id')
 AND (SELECT count(*) FROM ch066.reference_data)=1
 AND EXISTS (SELECT FROM ch066.reference_data WHERE id=1 AND payload='recover-' || :'run_id')
 THEN 1 ELSE 0 END AS clean_run \gset
SELECT pg_switch_wal();
INSERT INTO ch066.events VALUES ('before-target','must survive');
COMMIT;
SELECT clock_timestamp() AS first_ack \gset
SELECT pg_sleep(1);
SELECT clock_timestamp() AS target_utc \gset
SELECT pg_sleep(1);
BEGIN;
\ir 066-source-guard.sql
SELECT clock_timestamp() AS second_start \gset
SELECT 1 / CASE WHEN :'first_ack'::timestamptz < :'target_utc'::timestamptz
 AND :'target_utc'::timestamptz < :'second_start'::timestamptz
 THEN 1 ELSE 0 END AS ordered \gset
INSERT INTO ch066.events VALUES ('after-target','must be absent');
COMMIT;
SELECT clock_timestamp() AS second_ack \gset
SELECT pg_sleep(1);
SELECT clock_timestamp() AS safe_target_utc \gset
SELECT pg_sleep(1);
BEGIN;
\ir 066-source-guard.sql
LOCK TABLE ch066.events,ch066.reference_data IN SHARE ROW EXCLUSIVE MODE;
SELECT 1 / CASE WHEN (SELECT count(*) FROM ch066.events)=3
 AND EXISTS (SELECT FROM ch066.events WHERE event_key='run' AND description=:'run_id')
 AND EXISTS (SELECT FROM ch066.events WHERE event_key='before-target' AND description='must survive')
 AND EXISTS (SELECT FROM ch066.events WHERE event_key='after-target' AND description='must be absent')
 AND (SELECT count(*) FROM ch066.reference_data)=1
 AND (SELECT count(*) FROM pg_class WHERE oid IN ('ch066.events'::regclass,'ch066.reference_data'::regclass)
        AND relowner=current_user::text::regrole AND relkind='r' AND NOT relhassubclass
        AND NOT relhasrules AND NOT relhastriggers AND NOT relrowsecurity)=2
 THEN 1 ELSE 0 END AS marker_check \gset
SELECT clock_timestamp() AS incident_utc \gset
SELECT 1 / CASE WHEN :'second_ack'::timestamptz < :'safe_target_utc'::timestamptz
 AND :'safe_target_utc'::timestamptz < :'incident_utc'::timestamptz
 THEN 1 ELSE 0 END AS safe_boundary \gset
DELETE FROM ONLY ch066.reference_data WHERE id=1 AND payload='recover-' || :'run_id'
 RETURNING id AS deleted_id \gset
COMMIT;
SELECT pg_current_wal_flush_lsn() AS final_flush \gset
SELECT :'run_id' AS run_id,:'first_ack' AS first_ack,:'target_utc' AS target_utc,
 :'second_start' AS second_start,:'second_ack' AS second_ack,:'safe_target_utc' AS safe_target_utc,:'incident_utc' AS incident_utc,
 :'deleted_id' AS deleted_id,clock_timestamp() AS delete_ack,
 :'final_flush' AS final_flush, pg_walfile_name(:'final_flush'::pg_lsn - 1::numeric) AS final_segment;
SELECT * FROM ch066.events ORDER BY event_key;
SELECT count(*) AS remaining_rows FROM ch066.reference_data;
SELECT pg_switch_wal() AS final_switch;
