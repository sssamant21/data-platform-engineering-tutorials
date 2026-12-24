-- Internal fixed SQL: invoke through 027-plan-lab.py, never directly.
\set ON_ERROR_STOP on
\set QUIET on
SELECT :'mode'='estimated' AS estimated_mode,
       :'mode'='executed' AS executed_mode,
       :'mode'='generic' AS generic_mode,
       :'mode'='prepared-custom' AS custom_mode,
       :'mode'='prepared-generic' AS prepared_generic_mode \gset
BEGIN READ ONLY;
SET LOCAL statement_timeout='3s';
SET LOCAL lock_timeout='500ms';
\if :estimated_mode
EXPLAIN (ANALYZE FALSE, COSTS TRUE, SETTINGS TRUE, SUMMARY TRUE, FORMAT JSON)
SELECT i.id,
       (SELECT count(*) FROM c027_plans.items j
        WHERE j.id BETWEEN i.id AND i.id+2) AS nearby
FROM c027_plans.items i WHERE i.id<=3;
\elif :executed_mode
EXPLAIN (ANALYZE TRUE, BUFFERS TRUE, TIMING FALSE, SETTINGS TRUE, SUMMARY TRUE, FORMAT JSON)
SELECT i.id,
       (SELECT count(*) FROM c027_plans.items j
        WHERE j.id BETWEEN i.id AND i.id+2) AS nearby
FROM c027_plans.items i WHERE i.id<=3;
\elif :generic_mode
EXPLAIN (GENERIC_PLAN TRUE, SETTINGS TRUE, SUMMARY TRUE, FORMAT JSON)
SELECT id FROM c027_plans.items WHERE grp=$1;
\elif :custom_mode
SET LOCAL plan_cache_mode='force_custom_plan';
PREPARE c027_lookup(integer) AS SELECT id FROM c027_plans.items WHERE grp=$1;
EXPLAIN (SETTINGS TRUE, SUMMARY TRUE, FORMAT JSON) EXECUTE c027_lookup(7);
DEALLOCATE c027_lookup;
\elif :prepared_generic_mode
SET LOCAL plan_cache_mode='force_generic_plan';
PREPARE c027_lookup(integer) AS SELECT id FROM c027_plans.items WHERE grp=$1;
EXPLAIN (SETTINGS TRUE, SUMMARY TRUE, FORMAT JSON) EXECUTE c027_lookup(7);
DEALLOCATE c027_lookup;
\else
SELECT 1/0;
\endif
ROLLBACK;
