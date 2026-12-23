\set ON_ERROR_STOP on
BEGIN;
SET LOCAL search_path = pg_catalog;
SET LOCAL lock_timeout = '2s';
SET LOCAL statement_timeout = '15s';
SET LOCAL idle_in_transaction_session_timeout = '30s';
SELECT 1 / CASE WHEN current_database()='ops_lab' AND session_user='lab_admin'
 AND current_user=session_user AND NOT pg_is_in_recovery()
 AND current_setting('server_version_num')::int / 10000=18
 AND host(inet_server_addr())='127.0.0.1' AND inet_server_port()=55432
 AND :'root' ~ '^/tmp/postgresql-dbre-lab[.][A-Za-z0-9]+$'
 AND current_setting('data_directory')=:'root'||'/primary'
 AND extract(epoch FROM pg_postmaster_start_time())::text=:'started'
 AND to_regnamespace('ch053') IS NULL
 AND NOT EXISTS (SELECT FROM pg_roles WHERE left(rolname,6)='ch053_')
 THEN 1 ELSE 0 END AS source_guard \gset

CREATE ROLE ch053_owner NOLOGIN;
CREATE ROLE ch053_lookup NOLOGIN;
CREATE ROLE ch053_tenant_a LOGIN;
CREATE ROLE ch053_tenant_b LOGIN;
CREATE ROLE ch053_unmapped LOGIN;
CREATE SCHEMA ch053 AUTHORIZATION ch053_owner;
SET LOCAL ROLE ch053_owner;
REVOKE ALL ON SCHEMA ch053 FROM PUBLIC;
GRANT USAGE ON SCHEMA ch053 TO ch053_lookup,ch053_tenant_a,ch053_tenant_b,ch053_unmapped;
CREATE TABLE ch053.tenant_mapping(db_role name PRIMARY KEY, tenant_id integer NOT NULL UNIQUE);
INSERT INTO ch053.tenant_mapping VALUES ('ch053_tenant_a',101),('ch053_tenant_b',202);
REVOKE ALL ON ch053.tenant_mapping FROM PUBLIC;
GRANT SELECT ON ch053.tenant_mapping TO ch053_lookup;
GRANT CREATE ON SCHEMA ch053 TO ch053_lookup;
RESET ROLE;

SET LOCAL ROLE ch053_lookup;
CREATE FUNCTION ch053.current_tenant_id() RETURNS integer
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp
AS $lookup$
 SELECT m.tenant_id FROM ch053.tenant_mapping AS m WHERE m.db_role=session_user
$lookup$;
REVOKE ALL ON FUNCTION ch053.current_tenant_id() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION ch053.current_tenant_id()
 TO ch053_owner,ch053_tenant_a,ch053_tenant_b,ch053_unmapped;
RESET ROLE;

SET LOCAL ROLE ch053_owner;
REVOKE CREATE ON SCHEMA ch053 FROM ch053_lookup;
CREATE TABLE ch053.orders (
 tenant_id integer NOT NULL, id integer NOT NULL, note text NOT NULL,
 PRIMARY KEY (tenant_id,id)
);
INSERT INTO ch053.orders VALUES (101,1,'tenant A'),(202,1,'tenant B');
REVOKE ALL ON ch053.orders FROM PUBLIC;
ALTER TABLE ch053.orders ENABLE ROW LEVEL SECURITY;
ALTER TABLE ch053.orders FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON ch053.orders
 FOR ALL TO ch053_tenant_a,ch053_tenant_b,ch053_unmapped
 USING (tenant_id=ch053.current_tenant_id())
 WITH CHECK (tenant_id=ch053.current_tenant_id());
GRANT SELECT,INSERT,UPDATE,DELETE ON ch053.orders TO ch053_tenant_a,ch053_tenant_b,ch053_unmapped;
RESET ROLE;
\ir 053-verify.sql
ROLLBACK;
SELECT 'rollback-ok' WHERE to_regnamespace('ch053') IS NULL
 AND NOT EXISTS (SELECT FROM pg_roles WHERE left(rolname,6)='ch053_');
