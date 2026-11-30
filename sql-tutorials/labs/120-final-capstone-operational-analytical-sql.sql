-- Chapter 120: PostgreSQL 18 synthetic, read-only capstone.
-- Run ONLY against disposable database sql_tutorials. No production credentials.
-- Calculated expected results; NOT evidence of actual runtime validation.
-- Run: psql -X -v ON_ERROR_STOP=1 -d sql_tutorials -f sql-tutorials/labs/120-final-capstone-operational-analytical-sql.sql
-- psql fail-closed guard: stop on any SQL error, including the database/version check.
\set ON_ERROR_STOP on
BEGIN READ ONLY;
SET LOCAL statement_timeout = '10s';
SET LOCAL lock_timeout = '2s';
SET LOCAL idle_in_transaction_session_timeout = '30s';

DO $guard$
BEGIN
 IF current_database() <> 'sql_tutorials'
    OR current_setting('server_version_num')::integer NOT BETWEEN 180000 AND 189999
 THEN RAISE EXCEPTION 'Chapter 120 requires disposable sql_tutorials on PostgreSQL 18';
 END IF;
END
$guard$;

-- Repeated event_id 2 represents a delivery retry, not a second business change.
WITH deliveries(event_id,order_id,event_ts,operation,region,amount) AS (
 VALUES
 (1,701,'2026-01-01 09:00'::timestamp,'U','East',40.00::numeric(10,2)),
 (2,702,'2026-01-01 09:05'::timestamp,'U','West',20.00::numeric(10,2)),
 (2,702,'2026-01-01 09:05'::timestamp,'U','West',20.00::numeric(10,2)),
 (3,701,'2026-01-02 10:00'::timestamp,'U','East',55.00::numeric(10,2)),
 (4,703,'2026-01-02 11:00'::timestamp,'U','West',30.00::numeric(10,2)),
 (5,702,'2026-01-03 08:00'::timestamp,'D','West',NULL::numeric(10,2)),
 (6,704,'2026-01-03 09:00'::timestamp,'U','East',15.00::numeric(10,2))
), delivery_ranked AS (
 SELECT *,ROW_NUMBER() OVER (
  PARTITION BY event_id ORDER BY event_ts DESC,order_id DESC
 ) AS delivery_rn FROM deliveries
), unique_events AS (
 SELECT * FROM delivery_ranked WHERE delivery_rn=1
), state_ranked AS (
 SELECT *,ROW_NUMBER() OVER (
  PARTITION BY order_id ORDER BY event_ts DESC,event_id DESC
 ) AS state_rn FROM unique_events
), latest AS (
 SELECT * FROM state_ranked WHERE state_rn=1
), active AS (
 SELECT * FROM latest WHERE operation='U'
)
SELECT region,COUNT(*) AS active_orders,SUM(amount) AS revenue
FROM active GROUP BY region ORDER BY region;
-- Calculated: East 2 / 70.00; West 1 / 30.00.

DO $assert$
DECLARE mismatch_count integer;
BEGIN
 WITH deliveries(event_id,order_id,event_ts,operation,region,amount) AS (
  VALUES
  (1,701,'2026-01-01 09:00'::timestamp,'U','East',40.00::numeric(10,2)),
  (2,702,'2026-01-01 09:05'::timestamp,'U','West',20.00::numeric(10,2)),
  (2,702,'2026-01-01 09:05'::timestamp,'U','West',20.00::numeric(10,2)),
  (3,701,'2026-01-02 10:00'::timestamp,'U','East',55.00::numeric(10,2)),
  (4,703,'2026-01-02 11:00'::timestamp,'U','West',30.00::numeric(10,2)),
  (5,702,'2026-01-03 08:00'::timestamp,'D','West',NULL::numeric(10,2)),
  (6,704,'2026-01-03 09:00'::timestamp,'U','East',15.00::numeric(10,2))
 ), delivery_ranked AS (
  SELECT *,ROW_NUMBER() OVER (
   PARTITION BY event_id ORDER BY event_ts DESC,order_id DESC
  ) AS delivery_rn FROM deliveries
 ), unique_events AS (
  SELECT * FROM delivery_ranked WHERE delivery_rn=1
 ), state_ranked AS (
  SELECT *,ROW_NUMBER() OVER (
   PARTITION BY order_id ORDER BY event_ts DESC,event_id DESC
  ) AS state_rn FROM unique_events
 ), latest AS (
  SELECT * FROM state_ranked WHERE state_rn=1
 ), active AS (
  SELECT * FROM latest WHERE operation='U'
 ), regional AS (
  SELECT region,COUNT(*)::numeric AS n,SUM(amount) AS revenue
  FROM active GROUP BY region
 ), observed(metric,n) AS (
  SELECT 'deliveries'::text,COUNT(*)::numeric FROM deliveries
  UNION ALL SELECT 'unique_events',COUNT(*)::numeric FROM unique_events
  UNION ALL SELECT 'latest_orders',COUNT(*)::numeric FROM latest
  UNION ALL SELECT 'active_orders',COUNT(*)::numeric FROM active
  UNION ALL SELECT 'tombstones',COUNT(*)::numeric FROM latest WHERE operation='D'
  UNION ALL SELECT 'deleted_702',COUNT(*)::numeric FROM active WHERE order_id=702
  UNION ALL SELECT 'total_revenue',SUM(amount) FROM active
  UNION ALL SELECT 'east_orders',n FROM regional WHERE region='East'
  UNION ALL SELECT 'east_revenue',revenue FROM regional WHERE region='East'
  UNION ALL SELECT 'west_orders',n FROM regional WHERE region='West'
  UNION ALL SELECT 'west_revenue',revenue FROM regional WHERE region='West'
 ), expected(metric,n) AS (
  VALUES ('deliveries',7::numeric),('unique_events',6::numeric),
  ('latest_orders',4::numeric),('active_orders',3::numeric),
  ('tombstones',1::numeric),('deleted_702',0::numeric),
  ('total_revenue',100::numeric),('east_orders',2::numeric),
  ('east_revenue',70::numeric),('west_orders',1::numeric),
  ('west_revenue',30::numeric)
 ), expected_active(order_id,event_id,region,amount) AS (
  VALUES (701,3,'East',55::numeric),(703,4,'West',30::numeric),
         (704,6,'East',15::numeric)
 ), actual_active AS (
  SELECT order_id,event_id,region,amount FROM active
 ), active_differences AS (
  (SELECT * FROM actual_active EXCEPT ALL SELECT * FROM expected_active)
  UNION ALL
  (SELECT * FROM expected_active EXCEPT ALL SELECT * FROM actual_active)
 ), differences AS (
  (SELECT * FROM observed EXCEPT ALL SELECT * FROM expected)
  UNION ALL
  (SELECT * FROM expected EXCEPT ALL SELECT * FROM observed)
 )
 SELECT (SELECT COUNT(*) FROM differences)
      + (SELECT COUNT(*) FROM active_differences) INTO mismatch_count;
 IF mismatch_count <> 0 THEN
  RAISE EXCEPTION 'Chapter 120 assertions failed: % mismatches',mismatch_count;
 END IF;
 RAISE NOTICE 'Chapter 120 exact-result assertions matched: zero mismatches';
END
$assert$;

-- Independent regression: source sequence is authoritative within each order.
-- Event IDs deliberately do not follow source sequence; arrival order is shuffled.
DO $regression$
DECLARE mismatches integer;
BEGIN
 WITH fixture(event_id,order_id,source_seq,event_ts,operation,region,amount) AS (
  VALUES
  (10,801,2,'2026-01-02 00:00'::timestamp,'D','East',NULL::numeric),
  (90,801,1,'2026-01-02 00:00'::timestamp,'U','East',15::numeric),
  (20,802,2,'2026-01-02 00:00'::timestamp,'U','West',25::numeric),
  (80,802,1,'2026-01-02 00:00'::timestamp,'U','West',10::numeric),
  (30,803,1,'2026-01-01 23:59:59.999999'::timestamp,'U','East',5::numeric)
 ), deliveries AS (
  SELECT 1 AS scenario, f.* FROM fixture f
  UNION ALL SELECT 2, f.* FROM fixture f
  UNION ALL SELECT 2, f.* FROM fixture f
  UNION ALL SELECT 3, f.* FROM fixture f
  UNION ALL SELECT 3, event_id,order_id,source_seq,event_ts,operation,region,999::numeric
    FROM fixture WHERE event_id=20
 ), unique_events AS (
  SELECT DISTINCT * FROM deliveries
 ), conflicts AS (
  SELECT scenario,event_id FROM unique_events GROUP BY scenario,event_id HAVING COUNT(*)>1
 ), sequence_conflicts AS (
  SELECT scenario,order_id,source_seq FROM unique_events
  GROUP BY scenario,order_id,source_seq HAVING COUNT(*)>1
 ), accepted AS (
  SELECT u.* FROM unique_events u
  WHERE NOT EXISTS (SELECT 1 FROM conflicts c WHERE c.scenario=u.scenario)
    AND NOT EXISTS (SELECT 1 FROM sequence_conflicts c WHERE c.scenario=u.scenario)
 ), ranked AS (
  SELECT *,ROW_NUMBER() OVER (PARTITION BY scenario,order_id ORDER BY source_seq DESC) AS rn
  FROM accepted
 ), observed AS (
  SELECT scenario,order_id,event_id,operation,region,amount FROM ranked WHERE rn=1
 ), expected(scenario,order_id,event_id,operation,region,amount) AS (
  VALUES (1,801,10,'D','East',NULL::numeric),(1,802,20,'U','West',25::numeric),
         (1,803,30,'U','East',5::numeric),(2,801,10,'D','East',NULL::numeric),
         (2,802,20,'U','West',25::numeric),(2,803,30,'U','East',5::numeric)
 ), differences AS (
  (SELECT * FROM observed EXCEPT ALL SELECT * FROM expected)
  UNION ALL (SELECT * FROM expected EXCEPT ALL SELECT * FROM observed)
 )
 SELECT (SELECT COUNT(*) FROM differences)
      + CASE WHEN (SELECT COUNT(*) FROM conflicts)=1
              AND EXISTS (SELECT 1 FROM conflicts WHERE scenario=3 AND event_id=20)
             THEN 0 ELSE 1 END
 INTO mismatches;
 IF mismatches <> 0 THEN
  RAISE EXCEPTION 'Chapter 120 replay/order/conflict regression failed: %',mismatches;
 END IF;
 RAISE NOTICE 'Chapter 120 replay/order/conflict regression matched';
END
$regression$;
ROLLBACK;
