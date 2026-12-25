# Lab 005 — psql, Catalogs and Safe Administrative SQL

[Chapter 005](../chapters/005-psql-system-catalogs-and-safe-administrative-sql.md) · [Inspection script](../scripts/005-safe-catalog-inspection.sql)

## Objective and prerequisites

Use the running Chapter 004 primary and ops_lab database to inspect metadata and rehearse safe SQL behavior. Reference PostgreSQL 18; record exact versions.

Use lab_observer for monitoring and lab_app for table access. The lab_admin role is not needed for these exercises. Passwords remain in the protected Chapter 004 password file.

The rollback exercise writes only an uncommitted row to the lab fixture. It belongs in the disposable environment, not production.

## 1. Establish the connection

In the dedicated Chapter 004 lab shell with your actual PG_LAB_ROOT exported, reset inherited PostgreSQL variables. Do not run this block in a production administration shell:

~~~bash
# Dedicated Chapter 004 lab shell only; retain the exact exported lab root.
while IFS= read -r var; do
  case "$var" in PG_LAB_ROOT) ;; PG*) unset "$var" ;; esac
done < <(compgen -e)
export PGPASSFILE="${PG_LAB_ROOT:?Use the exact Chapter 004 lab root}/credentials.pgpass"
export PGCONNECT_TIMEOUT=5 PGSSLMODE=disable PGGSSENCMODE=disable
export PGAPPNAME=chapter005-lab
export PGOPTIONS='-c statement_timeout=5s -c lock_timeout=1s -c idle_in_transaction_session_timeout=60s -c transaction_timeout=120s'
~~~

Run the following read-only guard; the observer can inspect the data directory via its unmodified Chapter 004 pg_monitor grant. Do not proceed if the guard fails. Repeat it after a restart, endpoint change, or new shell. The lab is single-operator; the guard is an observation, not a guarantee against concurrent topology changes.

~~~bash
# Read-only guard: use the actual lab root and compare the server's data directory.
(
  [[ "$PG_LAB_ROOT" =~ ^/tmp/postgresql-dbre-lab\.[A-Za-z0-9]+$ &&
     -d "$PG_LAB_ROOT" && ! -L "$PG_LAB_ROOT" && -O "$PG_LAB_ROOT" &&
     "$(realpath -e -- "$PG_LAB_ROOT")" == "$PG_LAB_ROOT" &&
     "$(stat -c %a -- "$PG_LAB_ROOT")" == 700 &&
     -f "$PG_LAB_ROOT/LAB_MARKER" && ! -L "$PG_LAB_ROOT/LAB_MARKER" && -O "$PG_LAB_ROOT/LAB_MARKER" &&
     "$(cat "$PG_LAB_ROOT/LAB_MARKER")" == postgresql18-dbre-sre-disposable &&
     "${PGPASSFILE:-}" == "$PG_LAB_ROOT/credentials.pgpass" &&
     -z "${PGHOSTADDR:-}${PGSERVICE:-}${PGPASSWORD:-}" &&
     -f "$PGPASSFILE" && ! -L "$PGPASSFILE" && -O "$PGPASSFILE" &&
     "$(stat -c %a -- "$PGPASSFILE")" == 600 ]] ||
    { echo "STOP: invalid lab root, credential file or connection override" >&2; exit 1; }
  expected="$PG_LAB_ROOT/primary|ops_lab|lab_observer|lab_observer|127.0.0.1|55432|f"
  actual=$(psql -X -w -v ON_ERROR_STOP=1 -At -F '|' \
    -h 127.0.0.1 -p 55432 -U lab_observer -d ops_lab \
    -c "SELECT current_setting('data_directory'), current_database(),
               session_user, current_user, host(inet_server_addr()),
               inet_server_port(), pg_is_in_recovery();") || exit 1
  [[ "$actual" == "$expected" ]] ||
    { echo "STOP: unexpected database identity" >&2; exit 1; }
  echo "PASS: verified Chapter 004 primary"
)
~~~

Only after PASS, create a fresh private evidence directory and connect. If the directory exists, choose a fresh path and update subsequent paths rather than overwriting earlier evidence.

~~~bash
umask 077
mkdir -p evidence && mkdir -m 700 evidence/chapter005 && \
  psql -X -w -v ON_ERROR_STOP=1 \
  -h 127.0.0.1 -p 55432 -U lab_observer -d ops_lab
~~~

Inside psql:

~~~sql
\conninfo
SELECT current_database(), session_user, current_user, inet_server_port(), pg_is_in_recovery();
\pset pager off
\x auto
\timing on
\dn
\dt public.*
\d public.lab_probe
~~~

Expected: ops_lab, both identities lab_observer, port 55432 and false for recovery. Object descriptions should show the Chapter 004 fixture.

Close with backslash-q before shell commands.

## 2. Run a bounded metadata script

~~~bash
psql -X -w -v ON_ERROR_STOP=1 \
  -h 127.0.0.1 -p 55432 -U lab_observer -d ops_lab \
  -v schema_name=public \
  -f postgresql/scripts/005-safe-catalog-inspection.sql \
  > evidence/chapter005/catalogs.txt \
  2> evidence/chapter005/catalogs-errors.txt
echo $?
~~~

Expected: exit 0, identity plus catalog results, transaction COMMIT and no SQL error in stderr.

The script defaults to public if schema_name is not provided; check `schema_exists` before interpreting an empty inventory. Its read-only transaction caps existing session timeouts without loosening tighter positive limits and explicitly qualifies catalog relations. `pg_settings` rows describe effective settings during the diagnostic transaction; `reset_val` describes the session's RESET value, not an authoritative global setting. The 30-row caps mean these are samples, not exhaustive inventory.

Compare pg_class results with information_schema.tables for comparable object types. The observer can see public.lab_probe's catalog entry, but normally lacks application-table rights and the information schema can therefore omit it. Its tables view also excludes indexes, sequences and materialized views. Check the actual privilege with `SELECT has_table_privilege('public.lab_probe', 'SELECT');` as the observer (expected false in this lab).

To prove the access boundary, run this deliberately failing check:

~~~bash
psql -X -w -v ON_ERROR_STOP=1 -v VERBOSITY=verbose \
  -h 127.0.0.1 -p 55432 -U lab_observer -d ops_lab \
  -c "SELECT * FROM public.lab_probe LIMIT 1;"
echo $?
~~~

Expected with the unmodified Chapter 004 grants: insufficient_privilege SQLSTATE 42501 and nonzero status. Authentication, missing relation, timeout or other errors are not the intended permission-boundary result. Do not grant extra rights to make this observer query pass.

## 3. Test literal and identifier quoting

From the shell, use an application login:

~~~bash
psql -X -w -v ON_ERROR_STOP=1 \
  -h 127.0.0.1 -p 55432 -U lab_app -d ops_lab \
  -v sample="O'Reilly" -v schema_name=public <<'SQL'
SELECT :'sample' AS safely_quoted_value;
SELECT count(*) FROM :"schema_name".lab_probe;
SQL
~~~

Expected: the literal O'Reilly intact and a valid count from public.lab_probe. Single-quote variable interpolation represents a value; double-quote interpolation represents an identifier. The quoted heredoc prevents shell expansion of the SQL.

Correct quoting does not replace authorization or target verification.

## 4. Demonstrate read-only rejection interactively

Connect as lab_app:

~~~bash
psql -X -w -v ON_ERROR_STOP=1 \
  -h 127.0.0.1 -p 55432 -U lab_app -d ops_lab
~~~

Run these commands **one at a time**, checking each response. First confirm the actual application session identity (ops_lab, both roles lab_app, loopback port 55432, recovery false, default transaction read-only off), privilege and that exercise id 5005 is unused. If any identity or privilege differs, stop; if id 5005 is present, choose a verified unused ID throughout instead. Never delete an existing row.

~~~sql
SELECT current_database(), session_user, current_user, host(inet_server_addr()),
       inet_server_port(), pg_is_in_recovery(), current_setting('transaction_read_only');
SELECT has_table_privilege('public.lab_probe', 'INSERT') AS can_insert,
       has_table_privilege('public.lab_probe', 'SELECT') AS can_select;
SELECT count(*) FROM public.lab_probe WHERE id=5005;
~~~

Only when those checks match, begin the exercise and verify read-only mode before attempting the INSERT:

~~~sql
\set VERBOSITY verbose
BEGIN READ ONLY;
SET LOCAL statement_timeout='5s';
SET LOCAL lock_timeout='1s';
SHOW transaction_read_only;
-- Proceed only if on; otherwise ROLLBACK and stop.
INSERT INTO public.lab_probe(id,payload) VALUES (5005,'must-not-write');
ROLLBACK;
~~~

Expected: the INSERT is rejected with read-only SQLSTATE 25006. A permission error or a different SQLSTATE does not prove read-only enforcement. In interactive mode, ON_ERROR_STOP returns control to the prompt; issue ROLLBACK to clear the failed transaction.

Confirm:

~~~sql
SHOW transaction_read_only;
SELECT count(*) FROM public.lab_probe WHERE id=5005;
~~~

Expected on this primary: off and 0 for the unused exercise ID. If id 5005 already existed before the lab, use another verified-unused ID consistently; never delete someone else's row.

## 5. Rehearse a normal write followed by rollback

First ensure the selected exercise ID is absent (count 0), the session still matches the verified primary/application role, and no transaction is open. Execute each statement individually. If any step fails or an unexpected row appears, issue ROLLBACK and stop; never COMMIT the exercise or delete a row to make the test pass. The dedicated lab shell's transaction and idle timeouts provide additional cleanup protection if a session is abandoned. In the same application session:

~~~sql
SELECT count(*) FROM public.lab_probe WHERE id=5005;
BEGIN;
SET LOCAL statement_timeout='5s';
SET LOCAL lock_timeout='1s';
INSERT INTO public.lab_probe(id,payload) VALUES (5005,'rollback-demo');
SELECT id,payload FROM public.lab_probe WHERE id=5005;
ROLLBACK;
SELECT count(*) FROM public.lab_probe WHERE id=5005;
~~~

Expected: before count 0, row visible to your transaction after INSERT, after count 0.

Rollback restores the logical outcome for this row; it does not promise zero WAL generation or immediate reversal of all physical storage effects. External side effects and other SQL operations need their own analysis.

Close the session with backslash-q. Do not leave it idle in transaction.

## 6. Demonstrate script failure handling

Create a small deliberate error script:

~~~bash
cat > evidence/chapter005/expected-error.sql <<'SQL'
SELECT 1 / 0 AS deliberate_failure;
SELECT 'must-not-run' AS unexpected_continuation;
SQL

(
  # -At ensures a successful second SELECT would produce exactly one data line.
  if psql -X -w -At -v ON_ERROR_STOP=1 -v VERBOSITY=verbose \
    -h 127.0.0.1 -p 55432 -U lab_observer -d ops_lab \
    -f evidence/chapter005/expected-error.sql \
    > evidence/chapter005/error-test-out.txt \
    2> evidence/chapter005/error-test-err.txt; then
    echo "FAIL: expected a script error" >&2
    exit 1
  else
    status=$?
  fi
  if [[ "$status" == 3 && -f evidence/chapter005/error-test-out.txt &&
        ! -s evidence/chapter005/error-test-out.txt ]] &&
     grep -Eq '22012:' evidence/chapter005/error-test-err.txt; then
    echo "PASS: expected division by zero; no later result"
  else
    printf 'FAIL: unexpected result, psql exit %s\n' "$status" >&2
    exit 1
  fi
)
~~~

Expected: division-by-zero SQLSTATE 22012, psql script failure status 3 and no standard output (the second SELECT must not run). The outer subshell exits successfully only when all three conditions match, or nonzero on any unexpected outcome. The shell conditional is necessary because this failure is intentional. Do not confuse the expected psql failure status with the test wrapper's success status.

Do not generalize this into rollback of previously committed commands. This particular script contains no writes.

## 7. Export one catalog dataset

~~~bash
(
  set -o noclobber
  psql -X -w --csv -v ON_ERROR_STOP=1 \
  -h 127.0.0.1 -p 55432 -U lab_observer -d ops_lab \
  -c "SELECT extname,extversion FROM pg_catalog.pg_extension ORDER BY extname;" \
  > evidence/chapter005/extensions.csv
)
~~~

Check the subshell status immediately. Expect status 0, one CSV header and extension rows. A second export to the same regular file must fail and preserve the earlier bytes. If an interrupted export leaves a partial file, preserve it and start a new capture under a fresh name. This file is on the client, not the server. Retain stderr separately if your workflow requires it.

## 8. Cleanup and acceptance

All exercise transactions must end. No grants, persistent settings or committed application rows should change. Keep the private evidence files but review endpoint/role metadata before sharing. Close the dedicated lab shell rather than carrying its connection settings into a production session.

| Check | Pass condition |
|---|---|
| Identity | Correct endpoint, database, role and primary state |
| Metadata | Catalog inventory succeeds with bounded timeouts |
| Visibility | Observer metadata access distinguished from application data access |
| Quoting | Apostrophe value and schema identifier handled correctly |
| Read-only | Write rejected and failed transaction cleared |
| Rollback | Temporary exercise row absent after rollback |
| Error handling | Script stops at intentional error; caller sees failure |
| Export | Single valid catalog CSV dataset |
| Cleanup | No open transaction, new grants or persistent setting change |
| Evidence | Actual versions, outputs and limitations recorded |

**Troubleshooting:** hidden metadata → check role/view semantics; syntax error on colon-variable → use psql stdin/file, not a driver or mixed -c; transaction-aborted error → ROLLBACK; empty CSV → check status and privileges; unexpected row/endpoint → stop and reconcile lab state.

The chapter is authored independently of actual lab execution. Mark verified only when these checks run successfully.

[Return to Chapter 005](../chapters/005-psql-system-catalogs-and-safe-administrative-sql.md) · [Course index](../README.md)
