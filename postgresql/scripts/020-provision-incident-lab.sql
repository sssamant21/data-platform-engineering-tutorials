-- Run only from 020-incident-lab.py provision, using generated lab_token.
\set ON_ERROR_STOP on
BEGIN;
SET LOCAL statement_timeout='5s';
SET LOCAL lock_timeout='1s';
CREATE SCHEMA c020_incident AUTHORIZATION lab_admin;
CREATE TABLE c020_incident.balance(id integer PRIMARY KEY,value integer NOT NULL);
COMMENT ON SCHEMA c020_incident IS :'lab_token';
COMMENT ON TABLE c020_incident.balance IS :'lab_token';
INSERT INTO c020_incident.balance VALUES (1,100),(2,200);
GRANT USAGE ON SCHEMA c020_incident TO lab_app,lab_observer;
GRANT SELECT,UPDATE ON c020_incident.balance TO lab_app;
GRANT SELECT ON c020_incident.balance TO lab_observer;
COMMIT;
