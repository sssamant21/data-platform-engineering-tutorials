-- Separate connection with validated database and role OIDs via guarded helper.
\set ON_ERROR_STOP on
BEGIN;
SET LOCAL statement_timeout='5s';
SET LOCAL lock_timeout='1s';
SELECT 1 / CASE WHEN current_database()='c014_db' AND current_user='lab_admin'
 AND session_user='lab_admin' AND NOT pg_is_in_recovery()
 AND NOT EXISTS (SELECT FROM pg_namespace WHERE nspname='c014_data')
THEN 1 ELSE 0 END AS guard \gset
REVOKE ALL ON SCHEMA public FROM PUBLIC;
SET LOCAL ROLE c014_owner;
CREATE SCHEMA c014_data AUTHORIZATION c014_owner;
REVOKE ALL ON SCHEMA c014_data FROM PUBLIC;
GRANT USAGE ON SCHEMA c014_data TO c014_reader;
ALTER DEFAULT PRIVILEGES FOR ROLE c014_owner IN SCHEMA c014_data
  GRANT SELECT ON TABLES TO c014_reader;
CREATE TABLE c014_data.probe(id integer PRIMARY KEY,payload text NOT NULL);
INSERT INTO c014_data.probe VALUES (1,'service-access-fixture');
COMMIT;
SELECT session_user,current_user;
