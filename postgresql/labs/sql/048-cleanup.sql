\set ON_ERROR_STOP on
\set AUTOCOMMIT on
SET synchronous_commit = local;
BEGIN;
SELECT 1 / CASE WHEN :'confirmation'='reserved-ch048' AND :'token' ~ '^ch048_[0-9a-f]{32}$'
 AND :'probe_id'::integer < 0 AND NOT pg_is_in_recovery()
 AND current_database()='ops_lab' AND current_user='lab_admin' THEN 1 ELSE 0 END AS ready \gset
WITH removed AS (
 DELETE FROM public.lab_probe WHERE id=:'probe_id'::integer AND payload=:'token' RETURNING id
)
SELECT 1 / CASE WHEN count(*)=1 THEN 1 ELSE 0 END AS removed_one FROM removed \gset
COMMIT;
SELECT pg_current_wal_flush_lsn();
