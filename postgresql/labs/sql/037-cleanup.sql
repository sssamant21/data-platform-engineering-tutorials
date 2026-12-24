\set ON_ERROR_STOP on
SET search_path = pg_catalog;
SET timezone = 'UTC';
\ir 037-catalog.sql
BEGIN;
LOCK TABLE ch037.orders IN ACCESS EXCLUSIVE MODE NOWAIT;
SELECT 1 / CASE WHEN identity_data=:'expected'::jsonb THEN 1 ELSE 0 END AS identity_ok
FROM pg_temp.lab_identity \gset
SELECT 1 / CASE WHEN count(*)=90000 AND count(*) FILTER (WHERE
 (id BETWEEN 1 AND 20000 OR id BETWEEN 30001 AND 100000)
 AND customer_id=id%2000 AND status=CASE WHEN id<=20000 THEN 'updated'
 WHEN ((id-1)/2000)%5=0 THEN 'open' ELSE 'closed' END
 AND created_at=timestamptz '2026-01-01 00:00:00+00'+id*interval '1 minute'
 AND payload=repeat(md5(id::text),3))=90000 THEN 1 ELSE 0 END AS data_ok
FROM ch037.orders \gset
DROP TABLE ch037.orders RESTRICT;
DROP SCHEMA ch037 RESTRICT;
COMMIT;
SELECT to_regnamespace('ch037') IS NULL;
