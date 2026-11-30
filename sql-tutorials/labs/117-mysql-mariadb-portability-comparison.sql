-- Chapter 117: PostgreSQL 18 read-only comparison lab.
-- Synthetic data only. Execute ONLY on a separate disposable PostgreSQL 18
-- instance with database sql_tutorials; never on production.
-- Calculated expectations, NOT observed runtime results.
-- Execute with: psql -X -v ON_ERROR_STOP=1 -d sql_tutorials -f sql-tutorials/labs/117-mysql-mariadb-portability-comparison.sql
-- Fail closed if any SQL statement or database/version guard fails.
\set ON_ERROR_STOP on
BEGIN READ ONLY;
SET LOCAL statement_timeout = '10s';
SET LOCAL lock_timeout = '2s';
SET LOCAL idle_in_transaction_session_timeout = '30s';

DO $guard$
BEGIN
  IF current_database() <> 'sql_tutorials'
     OR current_setting('server_version_num')::integer NOT BETWEEN 180000 AND 189999
  THEN
    RAISE EXCEPTION 'Requires disposable sql_tutorials database on PostgreSQL 18';
  END IF;
END
$guard$;

-- All observations are portable-style PostgreSQL queries, NOT MySQL tests.
WITH orders(order_id, region, amount) AS (
  VALUES (101,'East',40.00::numeric(10,2)),
         (102,'east',20.00::numeric(10,2)),
         (103,'West',NULL::numeric(10,2)),
         (104,'West',60.00::numeric(10,2))
)
SELECT COUNT(*) AS rows_total, COUNT(amount) AS known_amounts,
       COUNT(*)-COUNT(amount) AS null_amounts,
       SUM(amount) AS known_total
FROM orders;
-- Expected: 4, 3, 1, 120.00

WITH orders(order_id, region, amount) AS (
  VALUES (101,'East',40.00::numeric(10,2)),
         (102,'east',20.00::numeric(10,2)),
         (103,'West',NULL::numeric(10,2)),
         (104,'West',60.00::numeric(10,2))
)
SELECT lower(region) AS region_key, COUNT(*) AS orders,
       SUM(COALESCE(amount,0)) AS total
FROM orders GROUP BY lower(region) ORDER BY region_key;
-- Expected: east 2 60.00; west 2 60.00

WITH orders(order_id, region) AS (
  VALUES (101,'East'),(102,'east'),(103,'West'),(104,'West')
)
SELECT order_id,region FROM orders ORDER BY order_id LIMIT 2 OFFSET 1;
-- Expected: 102/east, 103/West

WITH ids(id) AS (VALUES (101),(102),(103),(104)),
     excluded(id) AS (VALUES (101),(102),(103),(NULL::integer))
SELECT id FROM ids WHERE id NOT IN (SELECT id FROM excluded) ORDER BY id;
-- Expected: no rows due to NULL in subquery

WITH ids(id) AS (VALUES (101),(102),(103),(104)),
     excluded(id) AS (VALUES (101),(102),(103),(NULL::integer))
SELECT i.id FROM ids AS i
WHERE NOT EXISTS (SELECT 1 FROM excluded AS e WHERE e.id = i.id)
ORDER BY i.id;
-- Expected: 104

-- Fail-closed exact-result assertion using duplicate-aware multiset comparison.
DO $assert$
DECLARE mismatch_count integer;
BEGIN
  WITH orders(order_id,region,amount) AS (
    VALUES (101,'East',40.00::numeric(10,2)),
           (102,'east',20.00::numeric(10,2)),
           (103,'West',NULL::numeric(10,2)),
           (104,'West',60.00::numeric(10,2))
  ),
  observed AS (
    SELECT 'summary'::text AS metric, COUNT(*)::numeric AS n FROM orders
    UNION ALL SELECT 'known', COUNT(amount)::numeric FROM orders
    UNION ALL SELECT 'nulls', (COUNT(*)-COUNT(amount))::numeric FROM orders
    UNION ALL SELECT 'total', SUM(amount) FROM orders
    UNION ALL SELECT 'east_total', SUM(COALESCE(amount,0)) FROM orders WHERE lower(region)='east'
    UNION ALL SELECT 'west_total', SUM(COALESCE(amount,0)) FROM orders WHERE lower(region)='west'
    UNION ALL SELECT 'page_first', (SELECT order_id::numeric FROM orders ORDER BY order_id LIMIT 1 OFFSET 1)
    UNION ALL SELECT 'page_second', (SELECT order_id::numeric FROM orders ORDER BY order_id LIMIT 1 OFFSET 2)
  ),
  expected(metric,n) AS (
    VALUES ('summary',4::numeric),('known',3::numeric),('nulls',1::numeric),
           ('total',120::numeric),('east_total',60::numeric),('west_total',60::numeric),
           ('page_first',102::numeric),('page_second',103::numeric)
  ),
  differences AS (
    (SELECT * FROM observed EXCEPT ALL SELECT * FROM expected)
    UNION ALL
    (SELECT * FROM expected EXCEPT ALL SELECT * FROM observed)
  )
  SELECT COUNT(*) INTO mismatch_count FROM differences;
  IF mismatch_count <> 0 THEN
    RAISE EXCEPTION 'Chapter 117 calculated assertions failed: % mismatches', mismatch_count;
  END IF;
  RAISE NOTICE 'Chapter 117 calculated assertions matched: 0 mismatches';
END
$assert$;
-- Explicit case-sensitive grouping for the ASCII fixture (PostgreSQL C collation).
WITH orders(order_id,region,amount) AS (
  VALUES (101,'East',40.00::numeric(10,2)),
         (102,'east',20.00::numeric(10,2)),
         (103,'West',NULL::numeric(10,2)),
         (104,'West',60.00::numeric(10,2))
)
SELECT region COLLATE "C" AS region_key, COUNT(*) AS orders,
       COUNT(amount) AS known_amounts, SUM(amount) AS total
FROM orders GROUP BY region COLLATE "C" ORDER BY region_key;
-- Expected: East 1/1/40.00; West 2/1/60.00; east 1/1/20.00.

DO $coverage$
DECLARE mismatch_count bigint;
        page_ids integer[];
        page_regions text[];
        excluded_ids integer[];
        safe_ids integer[];
BEGIN
  WITH orders(order_id,region,amount) AS (
    VALUES (101,'East',40.00::numeric(10,2)),
           (102,'east',20.00::numeric(10,2)),
           (103,'West',NULL::numeric(10,2)),
           (104,'West',60.00::numeric(10,2))
  ), observed AS (
    SELECT 'exact'::text AS mode, region COLLATE "C" AS region_key,
           COUNT(*) AS n, COUNT(amount) AS known, SUM(amount) AS total
    FROM orders GROUP BY region COLLATE "C"
    UNION ALL
    SELECT 'normalized', lower(region COLLATE "C"), COUNT(*),
           COUNT(amount), SUM(COALESCE(amount,0))
    FROM orders GROUP BY lower(region COLLATE "C")
  ), expected(mode,region_key,n,known,total) AS (
    VALUES ('exact','East' COLLATE "C",1::bigint,1::bigint,40::numeric),
           ('exact','West',2,1,60),('exact','east',1,1,20),
           ('normalized','east',2,2,60),('normalized','west',2,1,60)
  ), differences AS (
    (SELECT * FROM observed EXCEPT ALL SELECT * FROM expected)
    UNION ALL
    (SELECT * FROM expected EXCEPT ALL SELECT * FROM observed)
  )
  SELECT COUNT(*) INTO mismatch_count FROM differences;
  IF mismatch_count <> 0 THEN
    RAISE EXCEPTION 'Chapter 117 grouping mismatch: %', mismatch_count;
  END IF;

  WITH orders(order_id,region) AS (
    VALUES (101,'East'),(102,'east'),(103,'West'),(104,'West')
  ), ranked AS (
    SELECT *, ROW_NUMBER() OVER (ORDER BY order_id) AS pos FROM orders
  ), page AS (
    SELECT * FROM ranked ORDER BY order_id LIMIT 2 OFFSET 1
  )
  SELECT array_agg(order_id ORDER BY pos), array_agg(region ORDER BY pos)
    INTO page_ids,page_regions FROM page;
  IF page_ids IS DISTINCT FROM ARRAY[102,103]
     OR page_regions IS DISTINCT FROM ARRAY['east','West']::text[] THEN
    RAISE EXCEPTION 'Chapter 117 ordered page mismatch';
  END IF;

  WITH ids(id) AS (VALUES (101),(102),(103),(104)),
       excluded(id) AS (VALUES (101),(102),(103),(NULL::integer))
  SELECT ARRAY(SELECT id FROM ids WHERE id NOT IN (SELECT id FROM excluded) ORDER BY id),
         ARRAY(SELECT i.id FROM ids i WHERE NOT EXISTS
               (SELECT 1 FROM excluded e WHERE e.id=i.id) ORDER BY i.id)
    INTO excluded_ids,safe_ids;
  IF excluded_ids IS DISTINCT FROM ARRAY[]::integer[]
     OR safe_ids IS DISTINCT FROM ARRAY[104] THEN
    RAISE EXCEPTION 'Chapter 117 NULL anti-join mismatch';
  END IF;
  RAISE NOTICE 'Chapter 117 additional grouping, pagination and anti-join assertions matched';
END
$coverage$;
ROLLBACK;
