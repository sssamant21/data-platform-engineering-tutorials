\set ON_ERROR_STOP on
\set AUTOCOMMIT on
-- The runner supplies a guarded primary session and fresh token.
SELECT 1 / CASE WHEN :'confirmation'='reserved-ch048' AND :'token' ~ '^ch048_[0-9a-f]{32}$'
 AND :'probe_id'::integer < 0 AND NOT pg_is_in_recovery()
 AND current_database()='ops_lab' AND current_user='lab_admin'
 AND to_regnamespace('ch048') IS NULL THEN 1 ELSE 0 END AS ready \gset
SET synchronous_commit = local;
BEGIN;
CREATE SCHEMA ch048;
CREATE TABLE ch048.events(id integer PRIMARY KEY,payload text NOT NULL);
INSERT INTO ch048.events SELECT g,repeat(md5(g::text),8) FROM generate_series(1,5000) g;
SELECT 1 / CASE WHEN count(*)=5000 THEN 1 ELSE 0 END AS loaded FROM ch048.events \gset
ROLLBACK;
INSERT INTO public.lab_probe(id,payload) VALUES (:'probe_id'::integer,:'token');
SELECT pg_current_wal_flush_lsn();
