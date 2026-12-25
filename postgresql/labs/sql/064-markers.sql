\set ON_ERROR_STOP on
\set AUTOCOMMIT on
SET TIME ZONE 'UTC';
SET DateStyle = 'ISO, YMD';
BEGIN;
\ir 064-source-guard.sql
SELECT 1 / CASE WHEN (SELECT count(*) FROM ch064.events)=1
 AND EXISTS (SELECT FROM ch064.events WHERE event_key='run' AND phase=:'run_id')
 THEN 1 ELSE 0 END AS fresh_run \gset
-- Move beyond bundled base-backup WAL. A switch may be a no-op on an idle segment.
SELECT pg_switch_wal();
INSERT INTO ch064.events(event_key,phase) VALUES ('before-target','keep');
COMMIT;
SELECT clock_timestamp() AS first_ack,pg_current_wal_flush_lsn() AS first_flush \gset
SELECT pg_sleep(1);
SELECT clock_timestamp() AS target_utc \gset
SELECT pg_sleep(1);
BEGIN;
\ir 064-source-guard.sql
SELECT clock_timestamp() AS second_start \gset
SELECT 1 / CASE WHEN :'first_ack'::timestamptz < :'target_utc'::timestamptz
 AND :'target_utc'::timestamptz < :'second_start'::timestamptz
 THEN 1 ELSE 0 END AS ordered \gset
INSERT INTO ch064.events(event_key,phase) VALUES ('after-target','exclude');
COMMIT;
SELECT clock_timestamp() AS second_ack,pg_current_wal_flush_lsn() AS second_flush \gset
SELECT :'run_id' AS run_id,:'first_ack' AS first_observed,:'target_utc' AS target_utc,
 :'second_start' AS second_started,:'second_ack' AS second_observed,
 :'first_flush' AS first_flush,:'second_flush' AS second_flush,
 pg_walfile_name(:'first_flush'::pg_lsn - 1::numeric) AS first_segment,
 pg_walfile_name(:'second_flush'::pg_lsn - 1::numeric) AS second_segment;
SELECT event_key,phase,inserted_at FROM ch064.events ORDER BY event_key;
SELECT pg_switch_wal() AS final_switch;
