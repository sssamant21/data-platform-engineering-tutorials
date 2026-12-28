\set ON_ERROR_STOP on
BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;
SET LOCAL search_path = pg_catalog;
SET LOCAL statement_timeout = '10s';
SET LOCAL lock_timeout = '2s';
SELECT (system_identifier::text=:'expected_system_id' AND current_database()='ch055_lab'
 AND current_setting('server_version_num')::int / 10000=18 AND NOT pg_is_in_recovery()
 AND EXISTS (SELECT FROM pg_stat_ssl WHERE pid=pg_backend_pid() AND ssl)) AS target_ok
FROM pg_control_system() \gset
\if :target_ok
\else
DO $$ BEGIN RAISE EXCEPTION 'Unexpected cluster, database, version, primary state or transport'; END $$;
\endif
DO $review$
DECLARE
 runtime_name text;
 runtime_id oid;
 orders_id oid;
BEGIN
 IF EXISTS (SELECT FROM pg_hba_file_rules WHERE error IS NOT NULL)
 OR NOT EXISTS (SELECT FROM pg_hba_file_rules WHERE type='hostssl' AND auth_method='scram-sha-256') THEN
   RAISE EXCEPTION 'HBA files have errors or lack a hostssl SCRAM candidate';
 END IF;
 SELECT c.oid INTO STRICT orders_id FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
 WHERE n.nspname='ch055' AND c.relname='orders' AND c.relkind='r'
 AND c.relrowsecurity AND c.relforcerowsecurity AND EXISTS
   (SELECT FROM pg_policy p WHERE p.polrelid=c.oid AND p.polpermissive);
 IF EXISTS (
   SELECT FROM pg_class c JOIN pg_roles owner_role ON owner_role.oid=c.relowner
   WHERE c.oid=orders_id AND owner_role.rolcanlogin
 ) THEN RAISE EXCEPTION 'Expected a NOLOGIN owner for ch055.orders'; END IF;
 FOREACH runtime_name IN ARRAY ARRAY['ch055_a_reader','ch055_a_writer','ch055_b_reader','ch055_b_writer'] LOOP
   SELECT oid INTO STRICT runtime_id FROM pg_roles WHERE rolname=runtime_name AND rolcanlogin;
   IF EXISTS (
     SELECT FROM pg_roles r
     WHERE (r.oid=runtime_id OR pg_has_role(runtime_id,r.oid,'MEMBER'))
     AND (r.rolsuper OR r.rolbypassrls OR r.rolcreatedb OR r.rolcreaterole OR r.rolreplication
       OR (r.oid<>runtime_id AND r.rolcanlogin) OR left(r.rolname,3)='pg_'
       OR EXISTS (SELECT FROM pg_shdepend d WHERE d.refclassid='pg_authid'::regclass
                  AND d.refobjid=r.oid AND d.deptype='o')
       OR EXISTS (SELECT FROM pg_auth_members m WHERE m.member=r.oid AND m.admin_option)
       OR has_schema_privilege(r.oid,'ch055','CREATE,USAGE WITH GRANT OPTION')
       OR has_any_column_privilege(r.oid,orders_id,
          'SELECT WITH GRANT OPTION,INSERT WITH GRANT OPTION,UPDATE WITH GRANT OPTION')
       OR has_table_privilege(r.oid,orders_id,'DELETE WITH GRANT OPTION')
       OR has_schema_privilege(r.oid,'public','CREATE')
       OR has_database_privilege(r.oid,current_database(),'CREATE')
       OR has_table_privilege(r.oid,orders_id,'TRUNCATE,TRIGGER,MAINTAIN')
       OR has_any_column_privilege(r.oid,orders_id,'REFERENCES')
       OR (right(runtime_name,6)='reader' AND
           (has_any_column_privilege(r.oid,orders_id,'INSERT,UPDATE')
            OR has_table_privilege(r.oid,orders_id,'DELETE'))))
   ) THEN RAISE EXCEPTION 'Unexpected privilege or membership for %',runtime_name; END IF;
   IF NOT has_database_privilege(runtime_id,current_database(),'CONNECT')
      OR NOT has_schema_privilege(runtime_id,'ch055','USAGE')
      OR NOT has_table_privilege(runtime_id,orders_id,'SELECT')
      OR (right(runtime_name,6)='writer' AND
          (NOT has_table_privilege(runtime_id,orders_id,'INSERT')
           OR NOT has_table_privilege(runtime_id,orders_id,'UPDATE')
           OR NOT has_table_privilege(runtime_id,orders_id,'DELETE'))) THEN
     RAISE EXCEPTION 'Missing required privilege for %',runtime_name;
   END IF;
 END LOOP;
END
$review$;
SELECT system_identifier,current_database(),pg_postmaster_start_time(),clock_timestamp(),
 'metadata-only' AS scope FROM pg_control_system();
ROLLBACK;
