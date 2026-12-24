\set ON_ERROR_STOP on
WITH expected AS (
 SELECT g::bigint AS order_id, g%1000 AS customer_id,
        (g%5000)::numeric/100 AS amount,
        timestamptz '2026-01-01 00:00:00+00'+g*interval '1 minute' AS created_at
 FROM generate_series(1,10000) g
), differences AS (
 (TABLE expected EXCEPT ALL TABLE ch041.ch041_orders)
 UNION ALL
 (TABLE ch041.ch041_orders EXCEPT ALL TABLE expected)
), indexes AS (
 SELECT c.relname, i.indisprimary, i.indisunique, i.indkey::text AS keys
 FROM pg_index i JOIN pg_class c ON c.oid=i.indexrelid
 JOIN pg_am a ON a.oid=c.relam
 WHERE i.indrelid='ch041.ch041_orders'::regclass AND a.amname='btree'
 AND i.indisvalid AND i.indisready AND i.indislive AND i.indpred IS NULL
)
SELECT count(*), sum(amount), (SELECT count(*) FROM differences),
 (SELECT count(*) FROM indexes WHERE relname='ch041_orders_pkey'
  AND indisprimary AND indisunique AND keys='1'),
 (SELECT count(*) FROM indexes WHERE relname='ch041_orders_customer_idx'
  AND NOT indisprimary AND NOT indisunique AND keys='2'),
 (SELECT count(*) FROM pg_index WHERE indrelid='ch041.ch041_orders'::regclass)
FROM ch041.ch041_orders;
