\set ON_ERROR_STOP on
BEGIN;
LOCK TABLE ch033.orders IN ACCESS EXCLUSIVE MODE NOWAIT;
SELECT 1 / CASE WHEN same_target AND healthy AND (SELECT count(*) FROM pg_temp.ch033_inventory)=3
 AND (SELECT count(*) FROM pg_class WHERE relnamespace=:ns)=4
 AND (SELECT array_agg(id ORDER BY created_at DESC) FROM
 (SELECT id,created_at FROM ch033.orders WHERE customer_id=42 ORDER BY created_at DESC LIMIT 20) q)
 = ARRAY(SELECT generate_series(99042,80042,-1000))
 THEN 1 ELSE 0 END AS cleanup_ok FROM pg_temp.ch033_identity,pg_temp.ch033_healthy \gset
DROP TABLE ch033.orders RESTRICT;
DROP SCHEMA ch033 RESTRICT;
COMMIT;
\echo cleanup
SELECT to_regnamespace('ch033') IS NULL;
