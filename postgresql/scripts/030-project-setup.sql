-- Internal fixed setup: use 030-project-lab.py.
\set ON_ERROR_STOP on
BEGIN;
SET LOCAL statement_timeout='15s';
SET LOCAL lock_timeout='1s';
SET LOCAL default_statistics_target=100;
CREATE SCHEMA c030_incident AUTHORIZATION lab_admin;
CREATE TABLE c030_incident.requests(id integer PRIMARY KEY,a integer NOT NULL,b integer NOT NULL) USING heap;
INSERT INTO c030_incident.requests
SELECT i,(i-1)%100,(i-1)%100 FROM generate_series(1,20000) AS s(i);
GRANT USAGE ON SCHEMA c030_incident TO lab_app;
GRANT SELECT ON c030_incident.requests TO lab_app;
COMMENT ON SCHEMA c030_incident IS :'tag';
COMMENT ON TABLE c030_incident.requests IS :'tag';
COMMENT ON INDEX c030_incident.requests_pkey IS :'tag';
ANALYZE c030_incident.requests;
COMMIT;
