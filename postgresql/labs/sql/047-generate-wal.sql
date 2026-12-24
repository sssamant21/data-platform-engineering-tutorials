\set ON_ERROR_STOP on
-- Included by the guarded slot session. Only logged relations demonstrate WAL growth.
BEGIN;
SELECT 1 / count(*) AS checked FROM pg_replication_slots
WHERE slot_name=:'lab_slot' AND temporary AND slot_type='physical'
 AND restart_lsn=:'initial_restart'::pg_lsn AND invalidation_reason IS NULL \gset
CREATE SCHEMA ch047;
CREATE TABLE ch047.wal_fixture (id integer PRIMARY KEY, payload text NOT NULL);
INSERT INTO ch047.wal_fixture
SELECT g,repeat(md5(g::text),8) FROM generate_series(1,2000) g;
SELECT json_build_object(
 'slot',slot_name,'temporary',temporary,'kind',slot_type,
 'initial_restart',:'initial_restart','restart',restart_lsn,
 'initial_insert',:'initial_insert','final_insert',pg_current_wal_insert_lsn(),
 'status',wal_status,'reason',invalidation_reason,'confirmed',confirmed_flush_lsn,
 'rows',(SELECT count(*) FROM ch047.wal_fixture))
FROM pg_replication_slots WHERE slot_name=:'lab_slot';
ROLLBACK;
