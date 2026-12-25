-- Run in a fresh psql -X -w -v ON_ERROR_STOP=1 -f process only.
-- All fixture DDL and data disappear on rollback or disconnect.
BEGIN;
SET LOCAL search_path = pg_catalog;
SET LOCAL lock_timeout = '2s';
SET LOCAL statement_timeout = '15s';
SET LOCAL idle_in_transaction_session_timeout = '30s';
DO $guard$
BEGIN
  IF current_database() <> 'ch088_lab' OR pg_is_in_recovery()
     OR current_setting('server_version_num')::integer / 10000 <> 18
     OR current_setting('is_superuser') <> 'off' THEN
    RAISE EXCEPTION 'Expected PostgreSQL 18 disposable writer and restricted lab owner';
  END IF;
END
$guard$;

CREATE SCHEMA ch088_demo;
CREATE TABLE ch088_demo.events (
  event_date date NOT NULL, id integer NOT NULL, PRIMARY KEY (event_date,id)
) PARTITION BY RANGE (event_date);
CREATE TABLE ch088_demo.jan PARTITION OF ch088_demo.events
  FOR VALUES FROM ('2026-01-01') TO ('2026-02-01');
CREATE TABLE ch088_demo.feb PARTITION OF ch088_demo.events
  FOR VALUES FROM ('2026-02-01') TO ('2026-03-01');
INSERT INTO ch088_demo.events VALUES
  ('2026-01-01',1), ('2026-01-31',2), ('2026-02-01',3), ('2026-02-28',4);

SELECT c.oid, c.oid::regclass AS child, pg_get_expr(c.relpartbound,c.oid) AS bounds,
       i.inhdetachpending
FROM pg_inherits i JOIN pg_class c ON c.oid=i.inhrelid
WHERE i.inhparent='ch088_demo.events'::regclass ORDER BY child;
SELECT tableoid::regclass AS child, min(event_date), max(event_date), count(*)
FROM ch088_demo.events GROUP BY tableoid ORDER BY child;

SAVEPOINT before_detach;
ALTER TABLE ch088_demo.events DETACH PARTITION ch088_demo.jan;
DO $check$
BEGIN
  IF (SELECT count(*) FROM ch088_demo.events) <> 2
     OR EXISTS (SELECT FROM ch088_demo.events WHERE event_date < DATE '2026-02-01')
     OR NOT EXISTS (SELECT FROM ch088_demo.events WHERE event_date=DATE '2026-02-01'
                    AND id=3 AND tableoid='ch088_demo.feb'::regclass)
     OR (SELECT count(*) FROM ch088_demo.jan) <> 2 THEN
    RAISE EXCEPTION 'Unexpected visibility after detach';
  END IF;
END
$check$;
ROLLBACK TO SAVEPOINT before_detach;
DO $check$
BEGIN
  IF (SELECT count(*) FROM ch088_demo.events) <> 4
     OR NOT EXISTS (SELECT FROM ch088_demo.events WHERE event_date=DATE '2026-01-31'
                    AND id=2 AND tableoid='ch088_demo.jan'::regclass)
     OR (SELECT count(*) FROM ch088_demo.events WHERE tableoid='ch088_demo.jan'::regclass) <> 2 THEN
    RAISE EXCEPTION 'Original partition routing was not restored';
  END IF;
END
$check$;
ROLLBACK;
