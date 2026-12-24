-- Execute only through 019-timeout-lab.py provision (same-session guard).
\set ON_ERROR_STOP on
BEGIN;
SET LOCAL statement_timeout='5s';
SET LOCAL lock_timeout='1s';
CREATE SCHEMA c019_timeouts AUTHORIZATION lab_admin;
CREATE TABLE c019_timeouts.probe(id integer PRIMARY KEY,value integer NOT NULL);
COMMENT ON SCHEMA c019_timeouts IS :'lab_token';
COMMENT ON TABLE c019_timeouts.probe IS :'lab_token';
INSERT INTO c019_timeouts.probe VALUES (1,100);
GRANT USAGE ON SCHEMA c019_timeouts TO lab_app,lab_observer;
GRANT SELECT,UPDATE ON c019_timeouts.probe TO lab_app;
GRANT SELECT ON c019_timeouts.probe TO lab_observer;
COMMIT;
