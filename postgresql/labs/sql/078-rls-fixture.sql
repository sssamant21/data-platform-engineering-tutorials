-- Chapter 078 lab fixture: ADMINISTRATOR ONLY, DISPOSABLE CLUSTER.
\set ON_ERROR_STOP on
BEGIN;
SET LOCAL search_path = pg_catalog, pg_temp;
SET LOCAL lock_timeout = '3s';
SET LOCAL statement_timeout = '15s';
SELECT coalesce(current_database() = 'ch078_lab'
 AND current_setting('server_version_num')::int / 10000 = 18
 AND current_setting('is_superuser') = 'on' AND session_user = current_user
 AND NOT pg_is_in_recovery() AND system_identifier = :'expected_id'::bigint
 AND :'confirm' = 'disposable078'
 AND NOT EXISTS (SELECT FROM pg_roles WHERE starts_with(rolname::text,'ch078_'))
 AND NOT EXISTS (SELECT FROM pg_namespace WHERE nspname='app'),false) AS ready
FROM pg_control_system() \gset
\if :ready
CREATE ROLE ch078_owner NOLOGIN;
CREATE ROLE ch078_tenant_a LOGIN;
CREATE ROLE ch078_tenant_b LOGIN;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
REVOKE ALL ON DATABASE ch078_lab FROM PUBLIC;
GRANT CONNECT ON DATABASE ch078_lab TO ch078_tenant_a,ch078_tenant_b;
CREATE SCHEMA app AUTHORIZATION ch078_owner;
SET LOCAL ROLE ch078_owner;
CREATE TABLE app.tenant_orders (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 tenant_role name NOT NULL,
 order_ref text NOT NULL,
 secret_note text,
 CONSTRAINT tenant_role_allowed CHECK (tenant_role IN ('ch078_tenant_a','ch078_tenant_b'))
);
INSERT INTO app.tenant_orders(tenant_role,order_ref,secret_note)
VALUES ('ch078_tenant_a','a-001','private-a'),('ch078_tenant_b','b-001','private-b');
ALTER TABLE app.tenant_orders ENABLE ROW LEVEL SECURITY;

CREATE POLICY tenant_select ON app.tenant_orders FOR SELECT
 TO ch078_tenant_a,ch078_tenant_b USING (tenant_role=current_user);
CREATE POLICY tenant_insert ON app.tenant_orders FOR INSERT
 TO ch078_tenant_a,ch078_tenant_b WITH CHECK (tenant_role=current_user);
CREATE POLICY tenant_update ON app.tenant_orders FOR UPDATE
 TO ch078_tenant_a,ch078_tenant_b
 USING (tenant_role=current_user) WITH CHECK (tenant_role=current_user);
CREATE POLICY tenant_delete ON app.tenant_orders FOR DELETE
 TO ch078_tenant_a,ch078_tenant_b USING (tenant_role=current_user);
-- Compare the same non-superuser owner before and after FORCE, before committing grants.
SELECT current_user, row_security_active('app.tenant_orders') AS owner_rls, count(id) AS visible
FROM app.tenant_orders;
DO $$ BEGIN
 IF current_user <> 'ch078_owner' OR row_security_active('app.tenant_orders')
    OR (SELECT count(id) FROM app.tenant_orders) <> 2 THEN
   RAISE EXCEPTION 'Unexpected owner baseline';
 END IF;
END $$;
ALTER TABLE app.tenant_orders FORCE ROW LEVEL SECURITY;
SELECT current_user, row_security_active('app.tenant_orders') AS owner_rls, count(id) AS visible
FROM app.tenant_orders;
DO $$ BEGIN
 IF NOT row_security_active('app.tenant_orders') OR EXISTS (SELECT id FROM app.tenant_orders) THEN
   RAISE EXCEPTION 'Forced owner should have no applicable policy';
 END IF;
END $$;
GRANT USAGE ON SCHEMA app TO ch078_tenant_a,ch078_tenant_b;
GRANT SELECT(id,tenant_role,order_ref),INSERT(tenant_role,order_ref),
 UPDATE(order_ref,tenant_role),DELETE ON app.tenant_orders
 TO ch078_tenant_a,ch078_tenant_b;
RESET ROLE;
COMMIT;
\else
ROLLBACK;
DO $$ BEGIN RAISE EXCEPTION 'Check isolated database, administrator, version and role names'; END $$;
\endif
