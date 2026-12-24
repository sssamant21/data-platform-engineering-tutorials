-- PG18 disposable Chapter 004 primary; run through 011-role-session.sh ops-admin.
-- Capture stdout as the private identities.txt receipt; no passwords here.
\set ON_ERROR_STOP on
SET statement_timeout='10s';
SET lock_timeout='1s';
SELECT 1 / CASE WHEN session_user='lab_admin' AND current_user='lab_admin'
  AND current_database()='ops_lab' AND NOT pg_is_in_recovery()
  AND host(inet_server_addr())='127.0.0.1' AND inet_server_port()=55432
  AND current_setting('server_version_num')::int / 10000=18
  AND NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname IN
     ('c011_owner','c011_reader','c011_writer','c011_runtime','c011_deploy'))
  AND NOT EXISTS (SELECT FROM pg_catalog.pg_database WHERE datname='c011_db')
  THEN 1 ELSE 0 END AS names_guard \gset

BEGIN;
CREATE ROLE c011_owner NOLOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
CREATE ROLE c011_reader NOLOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
CREATE ROLE c011_writer NOLOGIN INHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
CREATE ROLE c011_runtime LOGIN INHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
CREATE ROLE c011_deploy LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
GRANT c011_reader TO c011_writer WITH INHERIT TRUE, SET FALSE, ADMIN FALSE;
GRANT c011_writer TO c011_runtime WITH INHERIT TRUE, SET FALSE, ADMIN FALSE;
GRANT c011_owner TO c011_deploy WITH INHERIT FALSE, SET TRUE, ADMIN FALSE;
COMMIT;

-- CREATE DATABASE cannot run in a transaction. Do not admit connections
-- until the new database's default PUBLIC grants have been removed.
CREATE DATABASE c011_db OWNER c011_owner TEMPLATE template0 ALLOW_CONNECTIONS false;
REVOKE ALL ON DATABASE c011_db FROM PUBLIC;
GRANT CONNECT ON DATABASE c011_db TO c011_runtime,c011_deploy,lab_observer;
ALTER DATABASE c011_db ALLOW_CONNECTIONS true;

-- Six OIDs in this order; the guarded second connection checks the receipt.
SELECT d.oid, o.oid, rd.oid, w.oid, r.oid, m.oid
FROM pg_catalog.pg_database d
JOIN pg_catalog.pg_roles o ON o.oid=d.datdba AND o.rolname='c011_owner'
CROSS JOIN pg_catalog.pg_roles rd
CROSS JOIN pg_catalog.pg_roles w
CROSS JOIN pg_catalog.pg_roles r
CROSS JOIN pg_catalog.pg_roles m
WHERE d.datname='c011_db' AND NOT d.datistemplate AND d.datallowconn
  AND rd.rolname='c011_reader' AND w.rolname='c011_writer'
  AND r.rolname='c011_runtime' AND m.rolname='c011_deploy';
