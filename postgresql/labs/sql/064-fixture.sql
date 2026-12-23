\set ON_ERROR_STOP on
BEGIN;
\ir 064-source-guard.sql
CREATE SCHEMA ch064;
REVOKE ALL ON SCHEMA ch064 FROM PUBLIC;
CREATE TABLE ch064.events (
 event_key text PRIMARY KEY,
 phase text NOT NULL,
 inserted_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
REVOKE ALL ON ch064.events FROM PUBLIC;
INSERT INTO ch064.events VALUES ('run',:'run_id',clock_timestamp());
COMMIT;
