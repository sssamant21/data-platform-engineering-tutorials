\set ON_ERROR_STOP on
SHOW search_path;
SELECT datname,datdba::regrole AS owner,datacl FROM pg_database WHERE datname=current_database();
-- Chapter 076 read-only role and privilege inspection.
SELECT rolname,rolcanlogin,rolsuper,rolcreatedb,rolcreaterole,rolreplication,rolbypassrls
FROM pg_roles WHERE starts_with(rolname::text,'ch076_') ORDER BY rolname;
SELECT parent.rolname AS granted_role,member.rolname AS member,
 m.admin_option,m.inherit_option,m.set_option
FROM pg_auth_members m
JOIN pg_roles parent ON parent.oid=m.roleid
JOIN pg_roles member ON member.oid=m.member
WHERE starts_with(parent.rolname::text,'ch076_') OR starts_with(member.rolname::text,'ch076_')
ORDER BY 1,2;
SELECT nspname,nspowner::regrole AS owner,nspacl
FROM pg_namespace WHERE nspname IN ('app','public');
SELECT defaclrole::regrole AS creator,defaclnamespace::regnamespace AS schema,
 defaclobjtype,defaclacl FROM pg_default_acl
WHERE defaclrole IN (SELECT oid FROM pg_roles WHERE starts_with(rolname::text,'ch076_'));
SELECT has_schema_privilege('ch076_app_login','app','USAGE') AS app_schema_usage,
 has_schema_privilege('ch076_app_login','app','CREATE') AS app_schema_create,
 has_table_privilege('ch076_app_login','app.orders','SELECT') AS app_select,
 has_table_privilege('ch076_analyst_login','app.orders','INSERT') AS analyst_insert,
 has_any_column_privilege('ch076_analyst_login','app.orders','INSERT,UPDATE') AS analyst_column_write;

SELECT rolname,has_database_privilege(oid,current_database(),'CONNECT') AS can_connect,
 has_database_privilege(oid,current_database(),'TEMP') AS can_temp,
 has_database_privilege(oid,current_database(),'CREATE') AS database_create,
 has_database_privilege(oid,current_database(),'CONNECT WITH GRANT OPTION') AS delegate_connect,
 has_schema_privilege(oid,'app','USAGE') AS app_usage,
 has_schema_privilege(oid,'public','CREATE') AS public_create,
 has_schema_privilege(oid,'app','CREATE') AS app_create,
 pg_has_role(oid,'ch076_owner','SET') AS can_become_owner,
 has_table_privilege(oid,'app.future_orders','SELECT') AS future_read,
 has_table_privilege(oid,'app.other_creator','SELECT') AS control_read,
 has_any_column_privilege(oid,'app.other_creator','SELECT') AS control_column_read,
 has_sequence_privilege(oid,'app.orders_id_seq','USAGE') AS identity_usage,
 has_sequence_privilege(oid,'app.future_id','USAGE') AS explicit_usage
FROM pg_roles WHERE starts_with(rolname::text,'ch076_') AND rolcanlogin ORDER BY rolname;
SELECT relname,relowner::regrole AS owner,relacl FROM pg_class
WHERE relnamespace='app'::regnamespace AND relkind IN ('r','S') ORDER BY relname;
