-- Internal fixed read-only plans: use 028-statistics-lab.py only.
\set ON_ERROR_STOP on
\if :{?shape}
\else
  \echo 'Pass -v shape=compatible|incompatible|groups'
  SELECT 1/0;
\endif
SELECT :'shape' = 'compatible' AS compatible,
       :'shape' = 'incompatible' AS incompatible,
       :'shape' = 'groups' AS groups,
       :'shape' IN ('compatible','incompatible','groups') AS valid \gset
\if :valid
\else
  \echo 'Invalid shape'
  SELECT 1/0;
\endif
BEGIN READ ONLY;
SET LOCAL statement_timeout = '3s';
SET LOCAL lock_timeout = '500ms';
SET LOCAL max_parallel_workers_per_gather = 0;
SET LOCAL default_statistics_target = 100;
\if :compatible
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SETTINGS TRUE, SUMMARY TRUE, FORMAT JSON)
SELECT id FROM c028_stats.correlated WHERE a=7 AND b=7;
\elif :incompatible
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SETTINGS TRUE, SUMMARY TRUE, FORMAT JSON)
SELECT id FROM c028_stats.correlated WHERE a=7 AND b=8;
\else
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SETTINGS TRUE, SUMMARY TRUE, FORMAT JSON)
SELECT a,b,count(*) FROM c028_stats.correlated GROUP BY a,b;
\endif
ROLLBACK;
