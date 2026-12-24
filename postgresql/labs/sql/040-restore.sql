\set ON_ERROR_STOP on
BEGIN;
SET LOCAL search_path=pg_catalog;
SET LOCAL timezone='UTC';
SET LOCAL DateStyle='ISO, YMD';
CREATE TEMP TABLE january_restore (
 event_id bigint PRIMARY KEY,
 event_time timestamptz NOT NULL CHECK (event_time>=timestamptz '2026-01-01 00:00+00'
                                    AND event_time<timestamptz '2026-02-01 00:00+00'),
 tenant_id integer NOT NULL,
 payload text NOT NULL
);
\copy pg_temp.january_restore(event_id,event_time,tenant_id,payload) FROM 'january.csv' WITH (FORMAT csv, HEADER MATCH)
WITH expected AS (
 SELECT g::bigint AS event_id,timestamptz '2026-01-01 00:00+00'+(g-1)*interval '10 minutes' AS event_time,
        g%100 AS tenant_id,md5(g::text) AS payload FROM generate_series(1,4464) AS s(g)
 UNION ALL SELECT 12002,timestamptz '2026-01-15 00:00+00',1,'late-arrival'
), differences AS (
 (SELECT * FROM expected EXCEPT ALL SELECT * FROM pg_temp.january_restore)
 UNION ALL
 (SELECT * FROM pg_temp.january_restore EXCEPT ALL SELECT * FROM expected)
)
SELECT json_build_array(current_database(),(SELECT count(*) FROM pg_temp.january_restore),
                        (SELECT count(*) FROM differences));
\copy (SELECT event_id,event_time,tenant_id,payload FROM pg_temp.january_restore ORDER BY event_id) TO 'roundtrip.csv' WITH (FORMAT csv, HEADER true)
ROLLBACK;
SELECT to_regclass('pg_temp.january_restore') IS NULL;
