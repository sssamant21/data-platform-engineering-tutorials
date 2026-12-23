\set ON_ERROR_STOP on
WITH expected AS (
 SELECT g::bigint AS order_id, g%500 AS customer_id,
        (g%10000)::numeric/100 AS amount,
        CASE WHEN g%3=0 THEN 'open' ELSE 'closed' END AS status,
        timestamptz '2026-01-01 00:00:00+00'+g*interval '1 minute' AS created_at
 FROM generate_series(1,10000) g
), differences AS (
 (TABLE expected EXCEPT ALL TABLE public.ch042_orders)
 UNION ALL
 (TABLE public.ch042_orders EXCEPT ALL TABLE expected)
), indexes AS (
 SELECT c.relname, i.indisprimary, i.indisunique, i.indkey::text AS keys
 FROM pg_index i JOIN pg_class c ON c.oid=i.indexrelid
 JOIN pg_am a ON a.oid=c.relam
 WHERE i.indrelid='public.ch042_orders'::regclass AND a.amname='btree'
 AND i.indisvalid AND i.indisready AND i.indislive AND i.indpred IS NULL
), identity_state AS (
 SELECT s.last_value + q.seqincrement AS next_id
 FROM public.ch042_orders_order_id_seq s
 CROSS JOIN pg_sequence q
 JOIN pg_attribute a ON a.attrelid='public.ch042_orders'::regclass
                    AND a.attname='order_id' AND a.attidentity='a'
 WHERE q.seqrelid='public.ch042_orders_order_id_seq'::regclass
 AND q.seqrelid=pg_get_serial_sequence('public.ch042_orders','order_id')::regclass
 AND q.seqincrement=1 AND q.seqcache=1 AND NOT q.seqcycle
 AND s.is_called AND s.last_value < q.seqmax
)
SELECT count(*), sum(amount), count(*) FILTER (WHERE status='open'),
 (SELECT count(*) FROM differences),
 (SELECT count(*) FROM indexes WHERE relname='ch042_orders_pkey'
  AND indisprimary AND indisunique AND keys='1'),
 (SELECT count(*) FROM indexes WHERE relname='ch042_orders_customer_idx'
  AND NOT indisprimary AND NOT indisunique AND keys='2'),
 (SELECT count(*) FROM pg_index WHERE indrelid='public.ch042_orders'::regclass),
 (SELECT next_id FROM identity_state)
FROM public.ch042_orders;
