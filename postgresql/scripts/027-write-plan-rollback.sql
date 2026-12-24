-- Internal lab-only fixed SQL. Invoke only through 027-plan-lab.py.
\set ON_ERROR_STOP on
\set QUIET on
SELECT :'mode'='estimated' AS estimated_mode, :'mode'='executed' AS executed_mode \gset
BEGIN READ WRITE;
SET LOCAL statement_timeout='3s';
SET LOCAL lock_timeout='500ms';
SELECT 1 / CASE WHEN (SELECT count(*)=0 FROM c027_plans.mutation_probe)
 AND (SELECT last_value=1 AND NOT is_called FROM c027_plans.probe_seq)
 THEN 1 ELSE 0 END AS untouched \gset
\if :estimated_mode
EXPLAIN (ANALYZE FALSE, SETTINGS TRUE, SUMMARY TRUE, FORMAT JSON)
INSERT INTO c027_plans.mutation_probe(payload)
VALUES ('synthetic-plan-probe') RETURNING id;
\elif :executed_mode
EXPLAIN (ANALYZE TRUE, BUFFERS TRUE, WAL TRUE, TIMING FALSE, SETTINGS TRUE, SUMMARY TRUE, FORMAT JSON)
INSERT INTO c027_plans.mutation_probe(payload)
VALUES ('synthetic-plan-probe') RETURNING id;
\else
SELECT 1/0;
\endif
ROLLBACK;
