-- Real c011_runtime login through the guarded wrapper; disposable lab only.
-- Expected errors are intentionally captured and classified, not ignored.
\set ON_ERROR_STOP on
\set ON_ERROR_ROLLBACK off
BEGIN;
SET LOCAL statement_timeout='5s';
SET LOCAL lock_timeout='1s';
SELECT 1 / CASE WHEN session_user='c011_runtime' AND current_user='c011_runtime'
  AND current_database()='c011_db' AND NOT pg_is_in_recovery()
  THEN 1 ELSE 0 END AS runtime_guard \gset
SELECT 'READ', 1 / CASE WHEN count(*)=1 THEN 1 ELSE 0 END
FROM c011_data.jobs WHERE payload='owner-fixture';
INSERT INTO c011_data.jobs(payload) VALUES ('runtime-rolled-back') RETURNING id AS probe_id \gset
UPDATE c011_data.jobs SET payload='runtime-updated' WHERE id=:'probe_id'::bigint
  AND payload='runtime-rolled-back' RETURNING id AS update_id \gset
SELECT 'INSERT_UPDATE', 1 / CASE WHEN :'probe_id'=:'update_id' THEN 1 ELSE 0 END;
SAVEPOINT forbidden;
\set ON_ERROR_STOP off
DELETE FROM c011_data.jobs WHERE false;
\set observed_state :SQLSTATE
\set ON_ERROR_STOP on
ROLLBACK TO SAVEPOINT forbidden;
RELEASE SAVEPOINT forbidden;
SELECT 'DELETE', :'observed_state', 1 / CASE WHEN :'observed_state'='42501' THEN 1 ELSE 0 END;

SAVEPOINT forbidden;
\set ON_ERROR_STOP off
TRUNCATE c011_data.jobs;
\set observed_state :SQLSTATE
\set ON_ERROR_STOP on
ROLLBACK TO SAVEPOINT forbidden;
RELEASE SAVEPOINT forbidden;
SELECT 'TRUNCATE', :'observed_state', 1 / CASE WHEN :'observed_state'='42501' THEN 1 ELSE 0 END;

SAVEPOINT forbidden;
\set ON_ERROR_STOP off
CREATE TABLE c011_data.runtime_forbidden(id int);
\set observed_state :SQLSTATE
\set ON_ERROR_STOP on
ROLLBACK TO SAVEPOINT forbidden;
RELEASE SAVEPOINT forbidden;
SELECT 'CREATE_TABLE', :'observed_state', 1 / CASE WHEN :'observed_state'='42501' THEN 1 ELSE 0 END;

SAVEPOINT forbidden;
\set ON_ERROR_STOP off
ALTER TABLE c011_data.jobs ADD COLUMN runtime_forbidden int;
\set observed_state :SQLSTATE
\set ON_ERROR_STOP on
ROLLBACK TO SAVEPOINT forbidden;
RELEASE SAVEPOINT forbidden;
SELECT 'ALTER_TABLE', :'observed_state', 1 / CASE WHEN :'observed_state'='42501' THEN 1 ELSE 0 END;

SAVEPOINT forbidden;
\set ON_ERROR_STOP off
SET ROLE c011_owner;
\set observed_state :SQLSTATE
\set ON_ERROR_STOP on
ROLLBACK TO SAVEPOINT forbidden;
RELEASE SAVEPOINT forbidden;
SELECT 'SET_OWNER', :'observed_state', 1 / CASE WHEN :'observed_state'='42501' THEN 1 ELSE 0 END;

SAVEPOINT forbidden;
\set ON_ERROR_STOP off
SET ROLE c011_writer;
\set observed_state :SQLSTATE
\set ON_ERROR_STOP on
ROLLBACK TO SAVEPOINT forbidden;
RELEASE SAVEPOINT forbidden;
SELECT 'SET_WRITER', :'observed_state', 1 / CASE WHEN :'observed_state'='42501' THEN 1 ELSE 0 END;

SAVEPOINT forbidden;
\set ON_ERROR_STOP off
SET ROLE c011_reader;
\set observed_state :SQLSTATE
\set ON_ERROR_STOP on
ROLLBACK TO SAVEPOINT forbidden;
RELEASE SAVEPOINT forbidden;
SELECT 'SET_READER', :'observed_state', 1 / CASE WHEN :'observed_state'='42501' THEN 1 ELSE 0 END;

SAVEPOINT forbidden;
\set ON_ERROR_STOP off
GRANT c011_writer TO c011_deploy;
\set observed_state :SQLSTATE
\set ON_ERROR_STOP on
ROLLBACK TO SAVEPOINT forbidden;
RELEASE SAVEPOINT forbidden;
SELECT 'GRANT_MEMBERSHIP', :'observed_state', 1 / CASE WHEN :'observed_state'='42501' THEN 1 ELSE 0 END;

SAVEPOINT forbidden;
\set ON_ERROR_STOP off
CREATE SCHEMA c011_runtime_forbidden;
\set observed_state :SQLSTATE
\set ON_ERROR_STOP on
ROLLBACK TO SAVEPOINT forbidden;
RELEASE SAVEPOINT forbidden;
SELECT 'CREATE_SCHEMA', :'observed_state', 1 / CASE WHEN :'observed_state'='42501' THEN 1 ELSE 0 END;

SAVEPOINT forbidden;
\set ON_ERROR_STOP off
CREATE TEMP TABLE runtime_forbidden_temporary(id int);
\set observed_state :SQLSTATE
\set ON_ERROR_STOP on
ROLLBACK TO SAVEPOINT forbidden;
RELEASE SAVEPOINT forbidden;
SELECT 'CREATE_TEMP', :'observed_state', 1 / CASE WHEN :'observed_state'='42501' THEN 1 ELSE 0 END;

SELECT 'IDENTITY', 1 / CASE WHEN current_user=session_user AND session_user='c011_runtime'
  THEN 1 ELSE 0 END;
ROLLBACK;
-- Sequence nextval can advance even though the inserted row was rolled back.
