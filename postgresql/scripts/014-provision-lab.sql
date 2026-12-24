-- PG18 only; run through 014-account-lab.py provision on guarded primary.
-- No passwords or \connect. The helper captures one exact six-OID receipt.
\set ON_ERROR_STOP on
SET statement_timeout='10s';
SET lock_timeout='1s';
SELECT 1 / CASE WHEN current_user='lab_admin' AND session_user='lab_admin'
  AND current_database()='ops_lab' AND NOT pg_is_in_recovery()
  AND current_setting('server_version_num')::int/10000=18
  AND NOT EXISTS (SELECT FROM pg_roles WHERE rolname IN
    ('c014_owner','c014_reader','c014_single','c014_blue','c014_green'))
  AND NOT EXISTS (SELECT FROM pg_database WHERE datname='c014_db')
THEN 1 ELSE 0 END AS guard \gset
BEGIN;
CREATE ROLE c014_owner NOLOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
CREATE ROLE c014_reader NOLOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
CREATE ROLE c014_single LOGIN INHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
CREATE ROLE c014_blue LOGIN INHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
CREATE ROLE c014_green LOGIN INHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
GRANT c014_reader TO c014_single,c014_blue,c014_green
  WITH INHERIT TRUE, SET FALSE, ADMIN FALSE;
COMMIT;
CREATE DATABASE c014_db OWNER c014_owner TEMPLATE template0 ALLOW_CONNECTIONS false;
REVOKE ALL ON DATABASE c014_db FROM PUBLIC;
GRANT CONNECT ON DATABASE c014_db TO c014_single,c014_blue,c014_green,lab_observer;
ALTER DATABASE c014_db ALLOW_CONNECTIONS true;
SELECT d.oid,o.oid,rd.oid,s.oid,b.oid,g.oid
FROM pg_database d JOIN pg_roles o ON o.oid=d.datdba AND o.rolname='c014_owner'
CROSS JOIN pg_roles rd CROSS JOIN pg_roles s CROSS JOIN pg_roles b CROSS JOIN pg_roles g
WHERE d.datname='c014_db' AND d.datallowconn AND NOT d.datistemplate
 AND rd.rolname='c014_reader' AND s.rolname='c014_single'
 AND b.rolname='c014_blue' AND g.rolname='c014_green';
