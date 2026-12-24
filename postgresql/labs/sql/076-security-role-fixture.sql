-- Dedicated fresh ch076_lab database on an isolated disposable cluster only.
\set ON_ERROR_STOP on
BEGIN;
SET LOCAL search_path = pg_catalog, pg_temp;
SET LOCAL lock_timeout = '3s';
SET LOCAL statement_timeout = '15s';
SELECT coalesce(current_database() = 'ch076_lab'
 AND current_setting('server_version_num')::int / 10000 = 18
 AND current_setting('is_superuser') = 'on'
 AND session_user = current_user AND NOT pg_is_in_recovery()
 AND system_identifier = :'expected_id'::bigint
 AND :'confirm' = 'disposable076'
 AND NOT EXISTS (SELECT FROM pg_roles WHERE starts_with(rolname::text,'ch076_'))
 AND NOT EXISTS (SELECT FROM pg_namespace WHERE nspname = 'app'), false) AS ready
FROM pg_control_system() \gset
\if :ready
CREATE ROLE ch076_owner NOLOGIN;
CREATE ROLE ch076_app_rw NOLOGIN;
CREATE ROLE ch076_readonly NOLOGIN;
CREATE ROLE ch076_app_login LOGIN INHERIT;
CREATE ROLE ch076_analyst_login LOGIN INHERIT;
CREATE ROLE ch076_monitor_login LOGIN INHERIT;
GRANT ch076_app_rw TO ch076_app_login WITH SET FALSE;
GRANT ch076_readonly TO ch076_analyst_login WITH SET FALSE;
GRANT pg_monitor TO ch076_monitor_login WITH SET FALSE;
REVOKE ALL ON DATABASE ch076_lab FROM PUBLIC;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT CONNECT ON DATABASE ch076_lab TO ch076_app_rw,ch076_readonly,ch076_monitor_login;
CREATE SCHEMA app AUTHORIZATION ch076_owner;
SET LOCAL ROLE ch076_owner;
SELECT session_user,current_user;
CREATE TABLE app.orders (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 customer_ref text NOT NULL
);
INSERT INTO app.orders(customer_ref) VALUES ('seed076');
GRANT USAGE ON SCHEMA app TO ch076_app_rw,ch076_readonly;
GRANT SELECT,INSERT,UPDATE,DELETE ON app.orders TO ch076_app_rw;
GRANT SELECT ON app.orders TO ch076_readonly;
ALTER DEFAULT PRIVILEGES IN SCHEMA app
 GRANT SELECT,INSERT,UPDATE,DELETE ON TABLES TO ch076_app_rw;
ALTER DEFAULT PRIVILEGES IN SCHEMA app GRANT SELECT ON TABLES TO ch076_readonly;
ALTER DEFAULT PRIVILEGES IN SCHEMA app GRANT USAGE ON SEQUENCES TO ch076_app_rw;
CREATE SEQUENCE app.future_id;
CREATE TABLE app.future_orders (
 id bigint PRIMARY KEY DEFAULT nextval('app.future_id'::regclass),
 customer_ref text NOT NULL
);
RESET ROLE;
SELECT session_user,current_user;
-- Control in the same schema, created as the administrator.
CREATE TABLE app.other_creator(id bigint PRIMARY KEY);
COMMIT;
\else
ROLLBACK;
DO $$ BEGIN RAISE EXCEPTION 'Check disposable cluster, version, administrator and names'; END $$;
\endif
