\set ON_ERROR_STOP on
-- Included within the guarded transaction. Never run independently.
SELECT 1 / CASE WHEN :'source_guard'='1' AND current_user='lab_admin'
 AND current_database()='ops_lab' THEN 1 ELSE 0 END AS guarded \gset
DO $review$
DECLARE
 tenant_role name;
BEGIN
 IF (SELECT count(*) FROM pg_roles WHERE left(rolname,6)='ch053_') <> 5
 OR EXISTS (SELECT FROM pg_roles WHERE left(rolname,6)='ch053_' AND
   (rolsuper OR rolbypassrls OR rolcreatedb OR rolcreaterole OR rolreplication
    OR rolcanlogin <> (rolname IN ('ch053_tenant_a','ch053_tenant_b','ch053_unmapped'))))
 OR NOT EXISTS (SELECT FROM pg_class WHERE oid='ch053.orders'::regclass AND relrowsecurity
    AND relforcerowsecurity AND relowner='ch053_owner'::regrole)
 OR NOT EXISTS (SELECT FROM pg_proc WHERE oid='ch053.current_tenant_id()'::regprocedure
    AND prosecdef AND proowner='ch053_lookup'::regrole
    AND proconfig @> ARRAY['search_path=pg_catalog, pg_temp'])
 OR has_schema_privilege('ch053_lookup','ch053','CREATE')
 OR has_table_privilege('ch053_lookup','ch053.tenant_mapping','INSERT,UPDATE,DELETE,TRUNCATE')
 OR EXISTS (SELECT FROM pg_proc p CROSS JOIN LATERAL
      aclexplode(COALESCE(p.proacl,acldefault('f',p.proowner))) a
      WHERE p.oid='ch053.current_tenant_id()'::regprocedure
        AND a.grantee=0 AND a.privilege_type='EXECUTE') THEN
   RAISE EXCEPTION 'Unexpected owner, role, function or RLS configuration';
 END IF;
 FOREACH tenant_role IN ARRAY ARRAY['ch053_tenant_a','ch053_tenant_b','ch053_unmapped'] LOOP
   IF has_schema_privilege(tenant_role,'ch053','CREATE')
    OR has_table_privilege(tenant_role,'ch053.tenant_mapping','SELECT,INSERT,UPDATE,DELETE,TRUNCATE')
    OR has_table_privilege(tenant_role,'ch053.orders','TRUNCATE,REFERENCES,TRIGGER,MAINTAIN')
    OR EXISTS (SELECT FROM pg_auth_members WHERE member=tenant_role::text::regrole)
    OR NOT has_table_privilege(tenant_role,'ch053.orders','SELECT')
    OR NOT has_table_privilege(tenant_role,'ch053.orders','INSERT')
    OR NOT has_table_privilege(tenant_role,'ch053.orders','UPDATE')
    OR NOT has_table_privilege(tenant_role,'ch053.orders','DELETE') THEN
     RAISE EXCEPTION 'Unexpected privileges for %',tenant_role;
   END IF;
 END LOOP;
END
$review$;
SELECT policyname FROM pg_policies WHERE schemaname='ch053' AND tablename='orders';
SET LOCAL SESSION AUTHORIZATION ch053_tenant_a;
\ir 053-tenant.sql
SET LOCAL SESSION AUTHORIZATION DEFAULT;
SET LOCAL SESSION AUTHORIZATION ch053_tenant_b;
\ir 053-tenant.sql
SET LOCAL SESSION AUTHORIZATION DEFAULT;
SET LOCAL SESSION AUTHORIZATION ch053_unmapped;
DO $unmapped$
BEGIN
 IF session_user <> 'ch053_unmapped' OR current_user <> session_user
 OR NOT row_security_active('ch053.orders') OR ch053.current_tenant_id() IS NOT NULL
 OR EXISTS (SELECT FROM ch053.orders) THEN
   RAISE EXCEPTION 'Unmapped session did not fail closed';
 END IF;
 BEGIN
   INSERT INTO ch053.orders VALUES (101,99,'forbidden');
   RAISE EXCEPTION 'Unmapped insert succeeded';
 EXCEPTION WHEN insufficient_privilege THEN NULL;
 END;
END
$unmapped$;
SELECT 'unmapped-ok';
SET LOCAL SESSION AUTHORIZATION DEFAULT;
SET LOCAL ROLE ch053_owner;
SELECT 'owner-forced' WHERE row_security_active('ch053.orders') AND NOT EXISTS (SELECT FROM ch053.orders);
RESET ROLE;
SELECT 'seeds-intact' WHERE (SELECT count(*) FROM ch053.orders)=2
 AND EXISTS (SELECT FROM ch053.orders WHERE (tenant_id,id,note)=(101,1,'tenant A'))
 AND EXISTS (SELECT FROM ch053.orders WHERE (tenant_id,id,note)=(202,1,'tenant B'));
