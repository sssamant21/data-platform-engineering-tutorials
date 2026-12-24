\set ON_ERROR_STOP on
BEGIN;
\ir 066-source-guard.sql
CREATE SCHEMA ch066;
REVOKE ALL ON SCHEMA ch066 FROM PUBLIC;
CREATE TABLE ch066.reference_data(id integer PRIMARY KEY,payload text NOT NULL);
CREATE TABLE ch066.events(event_key text PRIMARY KEY, description text NOT NULL);
INSERT INTO ch066.reference_data VALUES (1,'recover-' || :'run_id');
INSERT INTO ch066.events VALUES ('run',:'run_id');
GRANT USAGE ON SCHEMA ch066 TO ch066_observer;
GRANT SELECT ON ch066.events,ch066.reference_data TO ch066_observer;
COMMIT;
SELECT * FROM ch066.reference_data;
