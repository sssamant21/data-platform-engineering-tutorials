-- Chapter 113: ELT, incremental loads and CDC patterns
-- Synthetic, read-only simulation. No source connection, DDL, writes or checkpoint updates.
-- psql -X -v ON_ERROR_STOP=1 -d sql_tutorials -f sql-tutorials/labs/113-elt-incremental-loads-cdc-patterns.sql
\set ON_ERROR_STOP on
BEGIN READ ONLY;
SET LOCAL statement_timeout = '10s';
SET LOCAL lock_timeout = '2s';
SET LOCAL idle_in_transaction_session_timeout = '30s';
DO $guard$
BEGIN
 IF current_database() <> 'sql_tutorials' THEN
   RAISE EXCEPTION 'Disposable sql_tutorials database required, got %', current_database();
 END IF;
 IF current_setting('server_version_num')::integer NOT BETWEEN 180000 AND 189999 THEN
   RAISE EXCEPTION 'PostgreSQL 18 required, got %', current_setting('server_version');
 END IF;
END
$guard$;

-- Observe the latest unique event per key, including the delete.
WITH events(cursor_no,event_id,order_id,op,amount) AS (
 VALUES (101,'e101',10,'U',55.00::numeric),
        (102,'e102',30,'I',20.00::numeric),
        (103,'e103',20,'D',NULL::numeric),
        (104,'e104',10,'U',60.00::numeric),
        (104,'e104',10,'U',60.00::numeric)
), dedup AS (
 SELECT DISTINCT * FROM events
), ranked AS (
 SELECT *,row_number() OVER(PARTITION BY order_id ORDER BY cursor_no DESC,event_id DESC) AS rn
 FROM dedup
)
SELECT order_id,op,amount,cursor_no FROM ranked WHERE rn=1 ORDER BY order_id;

-- Fail closed on wrong totals, missing tombstones or mismatched key-level result.
DO $assert$
DECLARE delivered integer; unique_events integer; latest_keys integer;
        active_keys integer; active_total numeric; deletes integer; diffs integer;
BEGIN
 WITH events(cursor_no,event_id,order_id,op,amount) AS (
  VALUES (101,'e101',10,'U',55.00::numeric),
         (102,'e102',30,'I',20.00::numeric),
         (103,'e103',20,'D',NULL::numeric),
         (104,'e104',10,'U',60.00::numeric),
         (104,'e104',10,'U',60.00::numeric)
 ), dedup AS (SELECT DISTINCT * FROM events),
 ranked AS (
   SELECT *,row_number() OVER(PARTITION BY order_id ORDER BY cursor_no DESC,event_id DESC) AS rn
   FROM dedup
 ), latest AS (SELECT order_id,op,amount FROM ranked WHERE rn=1),
 active AS (SELECT order_id,amount FROM latest WHERE op <> 'D'),
 expected(order_id,amount) AS (VALUES (10,60.00::numeric),(30,20.00::numeric)),
 mismatch AS (
  (SELECT * FROM active EXCEPT ALL SELECT * FROM expected)
  UNION ALL
  (SELECT * FROM expected EXCEPT ALL SELECT * FROM active)
 )
 SELECT (SELECT count(*) FROM events),
        (SELECT count(*) FROM dedup),
        (SELECT count(*) FROM latest),
        (SELECT count(*) FROM active),
        (SELECT sum(amount) FROM active),
        (SELECT count(*) FROM latest WHERE op='D'),
        (SELECT count(*) FROM mismatch)
 INTO delivered,unique_events,latest_keys,active_keys,active_total,deletes,diffs;
 IF (delivered,unique_events,latest_keys,active_keys,active_total,deletes,diffs)
   IS DISTINCT FROM (5,4,3,2,80.00::numeric,1,0) THEN
   RAISE EXCEPTION 'Chapter 113 assertion failed: delivered %, unique %, latest %, active %, total %, deletes %, diffs %',
     delivered,unique_events,latest_keys,active_keys,active_total,deletes,diffs;
 END IF;
 RAISE NOTICE 'Chapter 113 synthetic assertions passed: 5 deliveries, 4 unique events, 3 latest keys, 2 active orders, 80.00 total, 1 tombstone, 0 mismatches';
END
$assert$;
-- Extended target-state regression: full-image events, globally unique cursor.
-- Model two applications with immutable CTEs; no actual checkpoint is written.
DO $extended$
DECLARE diffs integer; replay_diffs integer; conflicts integer; blocked integer;
BEGIN
 WITH target(order_id,cursor_no,op,amount) AS (
   VALUES (10,100,'U',50::numeric),(20,100,'U',30::numeric),
          (40,100,'U',15::numeric),(50,110,'D',NULL::numeric)
 ), events(cursor_no,event_id,order_id,op,amount) AS (
   VALUES (101,'e101',10,'U',55::numeric),(104,'e104',10,'U',60::numeric),
          (104,'e104',10,'U',60::numeric),(102,'e102',30,'I',20::numeric),
          (103,'e103',20,'D',NULL::numeric),(99,'e99',40,'U',999::numeric),
          (109,'e109',50,'U',999::numeric)
 ), dedup AS (SELECT DISTINCT * FROM events),
 bad_batch AS (
   SELECT * FROM dedup UNION ALL SELECT 104,'e104',10,'U',999::numeric
 ), conflict_ids AS (
   SELECT event_id FROM bad_batch GROUP BY event_id HAVING count(*) > 1
 ), candidates AS (
   SELECT order_id,cursor_no,op,amount,0 AS priority FROM target
   UNION ALL SELECT order_id,cursor_no,op,amount,1 FROM dedup
 ), ranked AS (
   SELECT *,row_number() OVER(PARTITION BY order_id ORDER BY cursor_no DESC,priority) AS rn
   FROM candidates
 ), applied AS (SELECT order_id,cursor_no,op,amount FROM ranked WHERE rn=1),
 replay_candidates AS (
   SELECT *,0 AS priority FROM applied
   UNION ALL SELECT order_id,cursor_no,op,amount,1 FROM dedup
 ), replay_ranked AS (
   SELECT *,row_number() OVER(PARTITION BY order_id ORDER BY cursor_no DESC,priority) AS rn
   FROM replay_candidates
 ), replayed AS (SELECT order_id,cursor_no,op,amount FROM replay_ranked WHERE rn=1),
 expected(order_id,cursor_no,op,amount) AS (
   VALUES (10,104,'U',60::numeric),(20,103,'D',NULL::numeric),
          (30,102,'I',20::numeric),(40,100,'U',15::numeric),(50,110,'D',NULL::numeric)
 ), mismatch AS (
   (SELECT * FROM applied EXCEPT ALL SELECT * FROM expected)
   UNION ALL (SELECT * FROM expected EXCEPT ALL SELECT * FROM applied)
 ), replay_mismatch AS (
   (SELECT * FROM applied EXCEPT ALL SELECT * FROM replayed)
   UNION ALL (SELECT * FROM replayed EXCEPT ALL SELECT * FROM applied)
 ), gates(conflict_count,mismatch_count,durable_commit) AS (
   VALUES (0,0,true),(1,0,true),(0,1,true),(0,0,false)
 )
 SELECT (SELECT count(*) FROM mismatch),(SELECT count(*) FROM replay_mismatch),
        (SELECT count(*) FROM conflict_ids),
        (SELECT count(*) FROM gates WHERE NOT (conflict_count=0 AND mismatch_count=0 AND durable_commit))
 INTO diffs,replay_diffs,conflicts,blocked;
 IF (diffs,replay_diffs,conflicts,blocked) IS DISTINCT FROM (0,0,1,3) THEN
   RAISE EXCEPTION 'Extended CDC regression failed: state %, replay %, conflicts %, blocked %',
     diffs,replay_diffs,conflicts,blocked;
 END IF;
 RAISE NOTICE 'Extended CDC regression: 0 state differences, 0 replay differences, 1 conflicting identity, 3 blocked gate scenarios';
END
$extended$;
ROLLBACK;
