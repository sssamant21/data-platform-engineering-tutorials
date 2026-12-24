\set ON_ERROR_STOP on
BEGIN ISOLATION LEVEL READ COMMITTED;
SET LOCAL search_path = pg_catalog;
SET LOCAL lock_timeout = '2s';
SET LOCAL statement_timeout = '5s';
SET LOCAL idle_in_transaction_session_timeout = '15s';
SELECT 1 / CASE WHEN current_database()='ch060_lab' AND current_user='ch060_app'
 AND session_user=current_user AND current_setting('server_version_num')::int / 10000=18
 AND NOT pg_is_in_recovery() AND EXISTS (SELECT FROM pg_stat_ssl WHERE pid=pg_backend_pid() AND ssl)
 AND EXISTS (SELECT FROM pg_class WHERE oid='ch060.requests'::regclass
             AND relowner='ch060_owner'::regrole AND relkind='r')
 THEN 1 ELSE 0 END AS guarded \gset
INSERT INTO ch060.requests(run_id,request_id,payload)
VALUES (:'run_id',:'request_id',:'payload')
ON CONFLICT (run_id,request_id) DO NOTHING;
\set inserted :ROW_COUNT
-- A second statement gets a new snapshot if a concurrent inserter won.
SELECT EXISTS (SELECT FROM ch060.requests WHERE run_id=:'run_id'
 AND request_id=:'request_id' AND payload=:'payload') AS matches \gset
\if :matches
COMMIT;
\echo acknowledged inserted_rows :inserted
\else
ROLLBACK;
DO $$ BEGIN RAISE EXCEPTION 'Request payload mismatch or missing row'; END $$;
\endif
