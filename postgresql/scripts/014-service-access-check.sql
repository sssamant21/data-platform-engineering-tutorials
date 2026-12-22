-- Execute through the actual restricted login, not administrator SET ROLE.
\set ON_ERROR_STOP on
\set ON_ERROR_ROLLBACK off
BEGIN;
SET LOCAL statement_timeout='5s';
SET LOCAL lock_timeout='1s';
SELECT 1 / CASE WHEN session_user IN ('c014_single','c014_blue','c014_green')
 AND current_user=session_user AND current_database()='c014_db' AND NOT pg_is_in_recovery()
 AND NOT EXISTS (SELECT FROM pg_roles WHERE rolname=current_user AND
   (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls))
THEN 1 ELSE 0 END AS service_guard \gset
SELECT session_user,current_user,current_database(),pg_backend_pid();
SELECT 'READ',1 / CASE WHEN count(*)=1 THEN 1 ELSE 0 END
FROM c014_data.probe WHERE id=1 AND payload='service-access-fixture';
SAVEPOINT forbidden;
\set ON_ERROR_STOP off
INSERT INTO c014_data.probe VALUES (2,'forbidden-write');
\set observed_state :SQLSTATE
\set ON_ERROR_STOP on
ROLLBACK TO SAVEPOINT forbidden;
RELEASE SAVEPOINT forbidden;
SELECT 'INSERT', :'observed_state',1 / CASE WHEN :'observed_state'='42501' THEN 1 ELSE 0 END;

SAVEPOINT forbidden;
\set ON_ERROR_STOP off
UPDATE c014_data.probe SET payload='forbidden' WHERE false;
\set observed_state :SQLSTATE
\set ON_ERROR_STOP on
ROLLBACK TO SAVEPOINT forbidden;
RELEASE SAVEPOINT forbidden;
SELECT 'UPDATE', :'observed_state',1 / CASE WHEN :'observed_state'='42501' THEN 1 ELSE 0 END;

SAVEPOINT forbidden;
\set ON_ERROR_STOP off
DELETE FROM c014_data.probe WHERE false;
\set observed_state :SQLSTATE
\set ON_ERROR_STOP on
ROLLBACK TO SAVEPOINT forbidden;
RELEASE SAVEPOINT forbidden;
SELECT 'DELETE', :'observed_state',1 / CASE WHEN :'observed_state'='42501' THEN 1 ELSE 0 END;

SAVEPOINT forbidden;
\set ON_ERROR_STOP off
TRUNCATE c014_data.probe;
\set observed_state :SQLSTATE
\set ON_ERROR_STOP on
ROLLBACK TO SAVEPOINT forbidden;
RELEASE SAVEPOINT forbidden;
SELECT 'TRUNCATE', :'observed_state',1 / CASE WHEN :'observed_state'='42501' THEN 1 ELSE 0 END;

SAVEPOINT forbidden;
\set ON_ERROR_STOP off
CREATE TABLE c014_data.forbidden(id int);
\set observed_state :SQLSTATE
\set ON_ERROR_STOP on
ROLLBACK TO SAVEPOINT forbidden;
RELEASE SAVEPOINT forbidden;
SELECT 'CREATE_TABLE', :'observed_state',1 / CASE WHEN :'observed_state'='42501' THEN 1 ELSE 0 END;

SAVEPOINT forbidden;
\set ON_ERROR_STOP off
CREATE SCHEMA c014_forbidden;
\set observed_state :SQLSTATE
\set ON_ERROR_STOP on
ROLLBACK TO SAVEPOINT forbidden;
RELEASE SAVEPOINT forbidden;
SELECT 'CREATE_SCHEMA', :'observed_state',1 / CASE WHEN :'observed_state'='42501' THEN 1 ELSE 0 END;

SAVEPOINT forbidden;
\set ON_ERROR_STOP off
CREATE TEMP TABLE c014_forbidden(id int);
\set observed_state :SQLSTATE
\set ON_ERROR_STOP on
ROLLBACK TO SAVEPOINT forbidden;
RELEASE SAVEPOINT forbidden;
SELECT 'CREATE_TEMP', :'observed_state',1 / CASE WHEN :'observed_state'='42501' THEN 1 ELSE 0 END;

SAVEPOINT forbidden;
\set ON_ERROR_STOP off
SET ROLE c014_owner;
\set observed_state :SQLSTATE
\set ON_ERROR_STOP on
ROLLBACK TO SAVEPOINT forbidden;
RELEASE SAVEPOINT forbidden;
SELECT 'SET_OWNER', :'observed_state',1 / CASE WHEN :'observed_state'='42501' THEN 1 ELSE 0 END;

SAVEPOINT forbidden;
\set ON_ERROR_STOP off
SET ROLE c014_reader;
\set observed_state :SQLSTATE
\set ON_ERROR_STOP on
ROLLBACK TO SAVEPOINT forbidden;
RELEASE SAVEPOINT forbidden;
SELECT 'SET_READER', :'observed_state',1 / CASE WHEN :'observed_state'='42501' THEN 1 ELSE 0 END;

SAVEPOINT forbidden;
\set ON_ERROR_STOP off
GRANT c014_reader TO c014_owner;
\set observed_state :SQLSTATE
\set ON_ERROR_STOP on
ROLLBACK TO SAVEPOINT forbidden;
RELEASE SAVEPOINT forbidden;
SELECT 'GRANT_READER', :'observed_state',1 / CASE WHEN :'observed_state'='42501' THEN 1 ELSE 0 END;

SELECT 'IDENTITY',1 / CASE WHEN current_user=session_user THEN 1 ELSE 0 END;
ROLLBACK;
