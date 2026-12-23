\set ON_ERROR_STOP on
CREATE TEMP VIEW ch033_inventory AS
SELECT c.oid AS idx,c.relname AS name,i.indisvalid AS valid,i.indisready AS ready,
 i.indislive AS live,i.indisunique AS is_unique,i.indisprimary AS is_pk,
 i.indkey::text AS keys,pg_relation_size(c.oid) AS bytes,pg_get_indexdef(c.oid) AS definition,
 (i.indnkeyatts=1 AND i.indnatts=1 AND i.indpred IS NULL AND i.indexprs IS NULL
  AND c.relnamespace=:ns AND c.relowner=current_user::regrole AND c.relkind='i'
  AND am.amname='btree' AND NOT i.indisexclusion) AS simple,
 EXISTS (SELECT FROM pg_constraint k WHERE k.conindid=c.oid) AS constrained
FROM pg_index i JOIN pg_class c ON c.oid=i.indexrelid JOIN pg_am am ON am.oid=c.relam
WHERE i.indrelid=:tbl;
CREATE TEMP VIEW ch033_identity AS
SELECT EXISTS (SELECT FROM pg_namespace n JOIN pg_class c ON c.relnamespace=n.oid
 WHERE n.oid=:ns AND n.nspname='ch033' AND c.oid=:tbl AND c.relname='orders'
 AND c.relkind='r' AND c.relpersistence='p' AND c.relowner=current_user::regrole
 AND n.nspowner=current_user::regrole AND obj_description(n.oid,'pg_namespace')=:'tag'
 AND obj_description(c.oid,'pg_class')=:'tag' AND pg_backend_pid()=:worker) AS same_target;
\echo initial
SELECT json_agg(v ORDER BY name) FROM pg_temp.ch033_inventory v;
\echo baseline
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY, FORMAT JSON)
SELECT id, amount FROM ch033.orders WHERE customer_id=42 ORDER BY created_at DESC LIMIT 20;
\echo ordinary
SELECT clock_timestamp();
CREATE INDEX orders_customer_idx ON ch033.orders (customer_id);
SELECT clock_timestamp();
SELECT 'ch033.orders_customer_idx'::regclass::oid AS customer \gset
SELECT json_agg(v ORDER BY name) FROM pg_temp.ch033_inventory v;
\echo concurrent
SELECT clock_timestamp();
CREATE INDEX CONCURRENTLY orders_created_idx ON ch033.orders (created_at);
SELECT clock_timestamp();
SELECT idx AS old_oid, definition AS old_def FROM pg_temp.ch033_inventory
WHERE name='orders_created_idx' AND simple AND valid AND ready AND live AND keys='4' \gset
SELECT json_agg(v ORDER BY name) FROM pg_temp.ch033_inventory v;
\echo rebuilt
SELECT clock_timestamp();
REINDEX INDEX CONCURRENTLY ch033.orders_created_idx;
SELECT clock_timestamp();
SELECT idx AS new_oid FROM pg_temp.ch033_inventory WHERE name='orders_created_idx'
 AND idx<>:old_oid AND definition=:'old_def' AND simple AND valid AND ready AND live \gset
SELECT json_agg(v ORDER BY name) FROM pg_temp.ch033_inventory v;
CREATE TEMP VIEW ch033_healthy AS
SELECT count(*)=3 AND bool_and(simple AND valid AND ready AND live AND bytes>0 AND
 ((idx=:pk AND name='orders_pkey' AND keys='1' AND is_pk AND is_unique AND constrained)
 OR (idx=:customer AND name='orders_customer_idx' AND keys='2' AND NOT is_unique AND NOT constrained)
 OR (idx=:new_oid AND name='orders_created_idx' AND keys='4' AND definition=:'old_def'
     AND NOT is_unique AND NOT constrained))) AS healthy
FROM pg_temp.ch033_inventory WHERE name<>'orders_status_unique_failure_idx';
SELECT 1 / CASE WHEN same_target AND healthy AND (SELECT count(*) FROM pg_temp.ch033_inventory)=3
 THEN 1 ELSE 0 END AS precheck FROM pg_temp.ch033_identity,pg_temp.ch033_healthy \gset
\echo failure
SELECT clock_timestamp();
\set ON_ERROR_STOP off
CREATE UNIQUE INDEX CONCURRENTLY orders_status_unique_failure_idx ON ch033.orders (status);
\set failure_code :SQLSTATE
\set ON_ERROR_STOP on
\echo :failure_code
SELECT clock_timestamp();
SELECT 1 / CASE WHEN :'failure_code'='23505' THEN 1 ELSE 0 END AS duplicate_ok \gset
SELECT json_agg(v ORDER BY name) FROM pg_temp.ch033_inventory v;
SELECT idx AS bad_oid FROM pg_temp.ch033_inventory WHERE name='orders_status_unique_failure_idx'
 AND simple AND is_unique AND NOT valid AND live AND keys='3' AND NOT constrained \gset
\echo recovered
SELECT clock_timestamp();
SELECT 1 / CASE WHEN same_target AND healthy AND (SELECT count(*) FROM pg_temp.ch033_inventory)=4
 AND EXISTS (SELECT FROM pg_temp.ch033_inventory WHERE idx=:bad_oid
 AND name='orders_status_unique_failure_idx' AND simple AND is_unique AND NOT valid
 AND live AND keys='3' AND NOT constrained)
 THEN 1 ELSE 0 END AS drop_ok FROM pg_temp.ch033_identity,pg_temp.ch033_healthy \gset
DROP INDEX CONCURRENTLY ch033.orders_status_unique_failure_idx;
SELECT clock_timestamp();
SELECT json_agg(v ORDER BY name) FROM pg_temp.ch033_inventory v;
\echo final_plan
EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, SUMMARY, FORMAT JSON)
SELECT id, amount FROM ch033.orders WHERE customer_id=42 ORDER BY created_at DESC LIMIT 20;
\echo result
SELECT json_agg(id ORDER BY created_at DESC) FROM
 (SELECT id, created_at FROM ch033.orders WHERE customer_id=42 ORDER BY created_at DESC LIMIT 20) q;
