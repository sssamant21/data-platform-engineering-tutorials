-- Internal fixed plan: exactly the request probe's count query.
\set ON_ERROR_STOP on
BEGIN READ ONLY;
SET LOCAL statement_timeout='3s';
SET LOCAL lock_timeout='700ms';
SET LOCAL max_parallel_workers_per_gather=0;
SET LOCAL jit=off;
SET LOCAL default_statistics_target=100;
EXPLAIN (ANALYZE,BUFFERS,TIMING OFF,VERBOSE TRUE,SETTINGS TRUE,SUMMARY TRUE,FORMAT JSON)
SELECT count(*) FROM c030_incident.requests WHERE a=7 AND b=7;
ROLLBACK;
