-- Fresh psql process, direct tenant login. Expected errors are checked after savepoint recovery.
\set ON_ERROR_STOP on
\set VERBOSITY verbose
BEGIN;
SET LOCAL search_path = pg_catalog, pg_temp;
SET LOCAL lock_timeout = '2s';
SET LOCAL statement_timeout = '10s';
SET LOCAL idle_in_transaction_session_timeout = '30s';
SELECT coalesce(current_database()='ch078_lab'
 AND current_setting('server_version_num')::int / 10000 = 18
 AND inet_server_addr()=:'expected_ip'::inet AND inet_server_port()=:'expected_port'::int
 AND NOT pg_is_in_recovery() AND session_user=current_user AND current_user=:'login'
 AND current_user IN ('ch078_tenant_a','ch078_tenant_b')
 AND row_security_active('app.tenant_orders')
 AND NOT pg_has_role(current_user,'ch078_owner','MEMBER')
 AND NOT pg_has_role(current_user,CASE current_user WHEN 'ch078_tenant_a' THEN 'ch078_tenant_b' ELSE 'ch078_tenant_a' END,'MEMBER')
 AND NOT has_table_privilege('app.tenant_orders','TRUNCATE,REFERENCES,TRIGGER,MAINTAIN,DELETE WITH GRANT OPTION')
 AND NOT has_any_column_privilege('app.tenant_orders','REFERENCES')
 AND NOT has_any_column_privilege('app.tenant_orders',
    'SELECT WITH GRANT OPTION,INSERT WITH GRANT OPTION,UPDATE WITH GRANT OPTION')
 AND NOT has_column_privilege('app.tenant_orders','id','INSERT,UPDATE')
 AND NOT has_column_privilege('app.tenant_orders','secret_note','SELECT,INSERT,UPDATE'),
 false) AS ready \gset
\if :ready
SELECT CASE current_user WHEN 'ch078_tenant_a' THEN 'ch078_tenant_b'
 ELSE 'ch078_tenant_a' END AS other, gen_random_uuid() AS probe \gset
SELECT set_config('application_name','rls078-' || :'probe',true),
       pg_backend_pid(),session_user,current_user,clock_timestamp();
SELECT count(id)=1 AND bool_and(tenant_role=current_user AND order_ref =
 CASE current_user WHEN 'ch078_tenant_a' THEN 'a-001' ELSE 'b-001' END) AS isolated
FROM app.tenant_orders \gset
\if :isolated
INSERT INTO app.tenant_orders(tenant_role,order_ref)
 VALUES (current_user,:'probe') RETURNING id AS own_id \gset
UPDATE app.tenant_orders SET order_ref=order_ref || '-ok'
 WHERE id=:own_id AND tenant_role=current_user;
\set own_update :ROW_COUNT
UPDATE app.tenant_orders SET order_ref='denied' WHERE tenant_role=:'other';
\set hidden_update :ROW_COUNT
DELETE FROM app.tenant_orders WHERE tenant_role=:'other';
\set hidden_delete :ROW_COUNT

SAVEPOINT wrong_insert;
\set ON_ERROR_STOP off
INSERT INTO app.tenant_orders(tenant_role,order_ref) VALUES (:'other',:'probe');
\set insert_code :SQLSTATE
\set ON_ERROR_STOP on
ROLLBACK TO wrong_insert;

SAVEPOINT move_row;
\set ON_ERROR_STOP off
UPDATE app.tenant_orders SET tenant_role=:'other' WHERE id=:own_id;
\set move_code :SQLSTATE
\set ON_ERROR_STOP on
ROLLBACK TO move_row;

SAVEPOINT private_column;
\set ON_ERROR_STOP off
SELECT secret_note FROM app.tenant_orders LIMIT 0;
\set secret_code :SQLSTATE
\set ON_ERROR_STOP on
ROLLBACK TO private_column;

DELETE FROM app.tenant_orders WHERE id=:own_id AND order_ref=:'probe' || '-ok';
\set own_delete :ROW_COUNT
SELECT :own_update AS own_update,:own_delete AS own_delete,
 :hidden_update AS hidden_update,:hidden_delete AS hidden_delete,
 :'insert_code' AS wrong_insert,:'move_code' AS reassignment,:'secret_code' AS private_column;
SELECT :own_update=1 AND :own_delete=1 AND :hidden_update=0 AND :hidden_delete=0
 AND :'insert_code'='42501' AND :'move_code'='42501' AND :'secret_code'='42501'
 AS passed \gset
ROLLBACK;
\if :passed
\echo Tenant checks completed
\else
DO $$ BEGIN RAISE EXCEPTION 'Unexpected affected rows or SQLSTATE'; END $$;
\endif
\else
ROLLBACK;
DO $$ BEGIN RAISE EXCEPTION 'Seed visibility mismatch'; END $$;
\endif
\else
ROLLBACK;
DO $$ BEGIN RAISE EXCEPTION 'Unexpected endpoint, tenant identity or privileges'; END $$;
\endif
