-- Use a fresh direct connection for each of the three logins.
\set ON_ERROR_STOP on
BEGIN;
SET LOCAL search_path = pg_catalog, pg_temp;
SET LOCAL lock_timeout = '2s';
SET LOCAL statement_timeout = '10s';
SELECT session_user,current_user,current_database(),inet_server_addr(),inet_server_port();
SELECT coalesce(current_database()='ch076_lab'
 AND current_setting('server_version_num')::int / 10000 = 18
 AND session_user=current_user AND current_user=:'expected_login'
 AND current_user IN ('ch076_app_login','ch076_analyst_login','ch076_monitor_login')
 AND inet_server_addr()=:'expected_ip'::inet AND inet_server_port()=:'expected_port'::int
 AND NOT pg_is_in_recovery() AND current_setting('is_superuser')='off', false) AS ready \gset
\if :ready
DO $verify$
DECLARE
 bundle text := CASE current_user
   WHEN 'ch076_app_login' THEN 'ch076_app_rw'
   WHEN 'ch076_analyst_login' THEN 'ch076_readonly'
   ELSE 'pg_monitor' END;
 denied text[] := ARRAY[
   'CREATE TABLE app.denied076 (id int)',
   'ALTER TABLE app.orders ADD COLUMN denied076 int',
   'DROP TABLE app.orders',
   'SELECT * FROM app.other_creator',
   'GRANT ch076_owner TO ' || quote_ident(current_user),
   'SET ROLE ' || quote_ident(bundle)];
 cmd text;
 probe bigint;
BEGIN
 -- Resolve by OID so the monitor can check ACLs without schema USAGE.
 IF EXISTS (
   SELECT FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
   WHERE n.nspname='app' AND c.relname IN ('orders','future_orders','other_creator')
     AND (has_table_privilege(c.oid,'TRIGGER,TRUNCATE,MAINTAIN')
       OR has_any_column_privilege(c.oid,'REFERENCES,SELECT WITH GRANT OPTION,INSERT WITH GRANT OPTION,UPDATE WITH GRANT OPTION')
       OR has_table_privilege(c.oid,'DELETE WITH GRANT OPTION')
       OR ((current_user <> 'ch076_app_login' OR c.relname='other_creator')
           AND (has_any_column_privilege(c.oid,'INSERT,UPDATE') OR has_table_privilege(c.oid,'DELETE')))
       OR ((current_user='ch076_monitor_login' OR c.relname='other_creator')
           AND has_any_column_privilege(c.oid,'SELECT')))
 ) THEN
   RAISE EXCEPTION 'Unexpected table or column grants';
 END IF;
 IF NOT pg_has_role(current_user,bundle,'USAGE')
    OR pg_has_role(current_user,bundle,'SET')
    OR pg_has_role(current_user,'ch076_owner','MEMBER')
    OR has_schema_privilege(current_user,'public','CREATE')
    OR has_database_privilege(current_user,current_database(),'CREATE,TEMP,CONNECT WITH GRANT OPTION')
    OR has_schema_privilege(current_user,'app','CREATE,USAGE WITH GRANT OPTION')
    OR (current_user='ch076_monitor_login' AND has_schema_privilege(current_user,'app','USAGE'))
    OR EXISTS (SELECT FROM pg_auth_members WHERE member=current_user::regrole
               AND (roleid<>bundle::regrole OR admin_option OR set_option OR NOT inherit_option))
    OR EXISTS (SELECT FROM pg_roles WHERE rolname=current_user AND
               (rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls)) THEN
   RAISE EXCEPTION 'Unexpected membership or effective privilege';
 END IF;
 IF current_user='ch076_monitor_login' THEN
   IF NOT pg_has_role(current_user,'pg_read_all_stats','USAGE') THEN
     RAISE EXCEPTION 'Missing monitoring inheritance';
   END IF;
   PERFORM count(*) FROM pg_stat_activity;
   denied := denied || ARRAY['SELECT * FROM app.orders','SELECT * FROM app.future_orders'];
 ELSE
   IF NOT EXISTS (SELECT FROM app.orders WHERE customer_ref='seed076') THEN
     RAISE EXCEPTION 'Fixture missing';
   END IF;
   PERFORM count(*) FROM app.future_orders;
   denied := denied || ARRAY['SELECT nextval(''app.orders_id_seq'')'];
 END IF;
 IF current_user='ch076_app_login' THEN
   INSERT INTO app.orders(customer_ref) VALUES ('probe') RETURNING id INTO STRICT probe;
   UPDATE app.orders SET customer_ref='updated' WHERE id=probe;
   IF NOT FOUND THEN RAISE EXCEPTION 'Update failed'; END IF;
   DELETE FROM app.orders WHERE id=probe AND customer_ref='updated';
   IF NOT FOUND THEN RAISE EXCEPTION 'Delete failed'; END IF;
   INSERT INTO app.future_orders(customer_ref) VALUES ('future') RETURNING id INTO STRICT probe;
 ELSE
   denied := denied || ARRAY[
     'INSERT INTO app.orders(customer_ref) VALUES (''denied'')',
     'UPDATE app.orders SET customer_ref=''denied''',
     'DELETE FROM app.orders',
     'INSERT INTO app.future_orders(customer_ref) VALUES (''denied'')',
     'SELECT nextval(''app.future_id'')'];
 END IF;
 FOREACH cmd IN ARRAY denied LOOP
   BEGIN
     EXECUTE cmd;
     RAISE EXCEPTION 'Unexpected success for %', cmd;
   EXCEPTION WHEN insufficient_privilege THEN
     RAISE NOTICE 'Expected denial % for %', SQLSTATE, cmd;
   END;
 END LOOP;
END
$verify$;
ROLLBACK;
\echo Login checks completed
\else
ROLLBACK;
DO $$ BEGIN RAISE EXCEPTION 'Unexpected database, endpoint or login'; END $$;
\endif
