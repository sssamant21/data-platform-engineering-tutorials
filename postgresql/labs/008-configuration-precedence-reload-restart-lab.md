# Lab 008 — Configuration Precedence, Reload and Restart

[Chapter 008](../chapters/008-configuration-precedence-reloads-and-restarts.md) · [Evidence SQL](../scripts/008-configuration-inspection.sql) · [Guarded SQL session](../scripts/008-config-session.sh) · [Lab controller](../scripts/004-operations-lab.sh)

## Objective and boundaries

On a disposable Chapter 004 PostgreSQL 18 lab, demonstrate login and session defaults, a reloadable persistent setting and a restart-only setting. Restore the known baseline using only the changes owned by this exercise.

Required: Bash/Linux, PostgreSQL 18 tools, non-root lab OS account, the running primary and two streaming standbys, and the exact exported PG_LAB_ROOT from Chapter 004. Use a dedicated shell from the repository root, with one operator and no concurrent changes to configuration, roles, mounts or processes. The only additional session is the old-login demonstration. Do not run this procedure on production, a provider instance or an operator-managed server. Close all exercise sessions before restart.

## 1. Establish identity and preserve evidence

The guarded SQL helper rejects an unmarked/non-private root, invalid credentials, wrong OS identity or tool major. It clears inherited libpq overrides and checks target and role in the same session before any body SQL. An application session cannot inspect data_directory, so it also checks the primary's start identity obtained from a separate verified admin connection. This is a loopback-only isolated lab; never reuse these settings for production.

Create a fresh private evidence directory. If it already exists, preserve previous evidence and use a fresh review checkout. Keep all nonsecret outputs private.

~~~bash
(
  umask 077
  mkdir -p evidence && [[ -d evidence && ! -L evidence && -O evidence ]] &&
    mkdir -m 700 evidence/chapter008
)
~~~

Define a helper in the dedicated shell (also use it in Terminal A below). It writes private, non-overwritable stdout and stderr files. Exit on a nonzero status or unexpected result; review both outputs before continuing.

~~~bash
capture008() (
  umask 077
  set -o noclobber
  [[ -d evidence && ! -L evidence && -O evidence &&
     -d evidence/chapter008 && ! -L evidence/chapter008 &&
     -O evidence/chapter008 && "$(stat -c %a evidence/chapter008)" == 700 ]] || exit 1
  local name="$1"; shift
  [[ "$name" =~ ^[A-Za-z0-9_-]+$ ]] || exit 1
  "$@" > "evidence/chapter008/$name.txt" 2> "evidence/chapter008/$name-errors.txt"
)

capture008 topology-before bash postgresql/scripts/004-operations-lab.sh verify &&
capture008 before bash postgresql/scripts/008-config-session.sh admin <<'SQL'
\i postgresql/scripts/008-configuration-inspection.sql
SQL
~~~

Record exact tool versions and paths, available CPU/memory (including cgroup limits), disk and log capacity, the primary's start and load times, and the controller's successful verification. The controller updates only its designated replication-probe row. The evidence script caps diagnostic timeouts transaction-locally; its statement_timeout value is not the application's login baseline.

## 2. Verify the change is owned by this exercise

The Chapter 004 lab uses 64 MB shared buffers (8192 blocks with an 8 KiB block size), log_min_duration_statement -1 and no exercise-specific role/auto.conf overrides. The preflight below rejects unexpected pending restart flags, file errors, conflicting defaults and configuration sources. It is not a generic production baseline.

~~~bash
capture008 preflight bash postgresql/scripts/008-config-session.sh admin <<'SQL' &&
SELECT 1 / CASE WHEN
  EXISTS (SELECT FROM pg_catalog.pg_settings WHERE name='shared_buffers'
    AND setting='8192' AND unit='8kB' AND context='postmaster'
    AND source='configuration file'
    AND sourcefile=current_setting('data_directory') || '/postgresql.conf')
  AND EXISTS (SELECT FROM pg_catalog.pg_settings WHERE name='log_min_duration_statement'
    AND setting='-1' AND unit='ms')
  AND current_setting('block_size') = '8192'
  AND NOT EXISTS (SELECT FROM pg_catalog.pg_settings WHERE pending_restart)
  AND NOT EXISTS (SELECT FROM pg_catalog.pg_file_settings WHERE error IS NOT NULL)
  AND NOT EXISTS (
    SELECT FROM pg_catalog.pg_file_settings
    WHERE name IN ('shared_buffers','log_min_duration_statement')
      AND sourcefile=current_setting('data_directory') || '/postgresql.auto.conf')
  AND NOT EXISTS (
    SELECT FROM pg_catalog.pg_db_role_setting AS s
    CROSS JOIN LATERAL pg_catalog.unnest(s.setconfig) AS cfg(item)
    WHERE s.setdatabase IN (0,(SELECT oid FROM pg_catalog.pg_database WHERE datname='ops_lab'))
      AND s.setrole IN (0,(SELECT oid FROM pg_catalog.pg_roles WHERE rolname='lab_app'))
      AND cfg.item LIKE 'statement_timeout=%')
  THEN 1 ELSE 0 END AS preflight_pass;
SQL
capture008 app-before bash postgresql/scripts/008-config-session.sh app <<'SQL'
SHOW statement_timeout;
SELECT pg_backend_pid();
SELECT 1 / CASE WHEN current_setting('statement_timeout')='0' THEN 1 ELSE 0 END AS baseline_pass;
SQL
~~~

Expected: both preflight checks return 1, the app's baseline is 0, the pre-change inventory has no unrelated pending changes and the actual topology is healthy. Stop and reconcile differences; cleanup is designed only for the known baseline. A failed check is a blocker, not permission to reset existing settings.

## 3. Demonstrate login and session precedence

In Terminal A, a dedicated shell with the same verified PG_LAB_ROOT, open the application session before creating its login default. This wrapper reads SQL from your terminal without displaying an interactive psql prompt; type each SQL command followed by Enter and wait for its result. Use Ctrl-D after the exercise to close the input. Record the backend PID and timeout.

~~~bash
bash postgresql/scripts/008-config-session.sh app
~~~

~~~sql
SELECT pg_backend_pid();
SHOW statement_timeout;
~~~

Expected: original timeout 0.

In Terminal B (the original dedicated shell), create only the new role-in-database default. The guard repeats the exact relevant no-default precheck in the same session. This is a catalog change and will normally replicate, while file changes below are node-local.

~~~bash
capture008 role-set bash postgresql/scripts/008-config-session.sh admin <<'SQL'
SELECT 1 / CASE WHEN NOT EXISTS (
  SELECT FROM pg_catalog.pg_db_role_setting AS s
  CROSS JOIN LATERAL pg_catalog.unnest(s.setconfig) AS cfg(item)
  WHERE s.setdatabase IN (0,(SELECT oid FROM pg_catalog.pg_database WHERE datname='ops_lab'))
    AND s.setrole IN (0,(SELECT oid FROM pg_catalog.pg_roles WHERE rolname='lab_app'))
    AND cfg.item LIKE 'statement_timeout=%'
) THEN 1 ELSE 0 END AS role_guard \gset
ALTER ROLE lab_app IN DATABASE ops_lab SET statement_timeout='9s';
SELECT s.setconfig FROM pg_catalog.pg_db_role_setting s
WHERE s.setdatabase=(SELECT oid FROM pg_catalog.pg_database WHERE datname='ops_lab')
  AND s.setrole=(SELECT oid FROM pg_catalog.pg_roles WHERE rolname='lab_app');
SQL
~~~

Review role-set.txt. In Terminal A, run the same PID and SHOW queries again. Expected: the same backend PID and timeout 0. Type Ctrl-D to close the session. Then use Terminal B to test a new connection:

~~~bash
capture008 session-scope bash postgresql/scripts/008-config-session.sh app <<'SQL'
SELECT pg_backend_pid();
SHOW statement_timeout;
SELECT 1 / CASE WHEN current_setting('statement_timeout')='9s' THEN 1 ELSE 0 END AS login_pass;
SET statement_timeout='7s';
BEGIN;
SET LOCAL statement_timeout='2s';
SHOW statement_timeout;
SELECT 1 / CASE WHEN current_setting('statement_timeout')='2s' THEN 1 ELSE 0 END AS local_pass;
ROLLBACK;
SHOW statement_timeout;
SELECT 1 / CASE WHEN current_setting('statement_timeout')='7s' THEN 1 ELSE 0 END AS session_pass;
RESET statement_timeout;
SHOW statement_timeout;
SELECT 1 / CASE WHEN current_setting('statement_timeout')='9s' THEN 1 ELSE 0 END AS reset_pass;
SQL
~~~

Expected sequence: new-login 9s; local 2s; session 7s after rollback; RESET 9s. All four checks return 1. Explain why SET ROLE or a pool checkout on an old backend is not a new login. Close any remaining exercise session before further steps.

## 4. Apply a reloadable persistent value

These are independent statements in one verified session, not a transaction block. Check no prior override or pending configuration change before writing. The pg_reload_conf call is checked for signal delivery only.

~~~bash
capture008 reload-set bash postgresql/scripts/008-config-session.sh admin <<'SQL'
SELECT 1 / CASE WHEN
  EXISTS (SELECT FROM pg_catalog.pg_settings WHERE name='log_min_duration_statement' AND setting='-1')
  AND NOT EXISTS (SELECT FROM pg_catalog.pg_settings WHERE pending_restart)
  AND NOT EXISTS (SELECT FROM pg_catalog.pg_file_settings
    WHERE error IS NOT NULL OR
      (name='log_min_duration_statement' AND sourcefile=current_setting('data_directory') || '/postgresql.auto.conf'))
  THEN 1 ELSE 0 END AS reload_guard \gset
ALTER SYSTEM SET log_min_duration_statement='1000ms';
SELECT 1 / CASE WHEN pg_reload_conf() THEN 1 ELSE 0 END AS signal_sent;
SQL
~~~

Allow the signal to be processed, then verify in a fresh guarded connection. If needed, use a new evidence name when repeating a read. Do not overwrite an earlier capture.

~~~bash
capture008 reload-verify bash postgresql/scripts/008-config-session.sh admin <<'SQL'
SELECT pg_postmaster_start_time(),pg_conf_load_time();
SELECT name,setting,unit,source,sourcefile,pending_restart
FROM pg_catalog.pg_settings WHERE name='log_min_duration_statement';
SELECT 1 / CASE WHEN EXISTS (
  SELECT FROM pg_catalog.pg_settings WHERE name='log_min_duration_statement'
    AND setting='1000' AND unit='ms' AND source='configuration file'
    AND sourcefile=current_setting('data_directory') || '/postgresql.auto.conf'
    AND NOT pending_restart)
  AND NOT EXISTS (SELECT FROM pg_catalog.pg_file_settings WHERE error IS NOT NULL)
  THEN 1 ELSE 0 END AS reload_pass;
SQL
~~~

Expected: setting 1000 ms, auto.conf file source, no pending restart, check 1 and unchanged server start time. Verify logs and load timestamp against the baseline. Signal success alone is insufficient. Use synthetic, nonsecret queries; logging may expose SQL text.

## 5. Apply a restart-only value

Verify resource feasibility of a 16 MB increase in shared buffers in this small lab, including host/cgroup memory headroom, other processes, shared memory and huge-page policy. This is not a production sizing recommendation.

~~~bash
capture008 restart-set bash postgresql/scripts/008-config-session.sh admin <<'SQL'
SELECT 1 / CASE WHEN
  EXISTS (SELECT FROM pg_catalog.pg_settings WHERE name='shared_buffers'
    AND setting='8192' AND context='postmaster' AND NOT pending_restart)
  AND NOT EXISTS (SELECT FROM pg_catalog.pg_settings WHERE pending_restart)
  AND NOT EXISTS (SELECT FROM pg_catalog.pg_file_settings
    WHERE error IS NOT NULL OR
      (name='shared_buffers' AND sourcefile=current_setting('data_directory') || '/postgresql.auto.conf'))
  THEN 1 ELSE 0 END AS restart_guard \gset
ALTER SYSTEM SET shared_buffers='80MB';
SELECT 1 / CASE WHEN pg_reload_conf() THEN 1 ELSE 0 END AS signal_sent;
SQL
~~~

After reload processing:

~~~bash
capture008 pending bash postgresql/scripts/008-config-session.sh admin <<'SQL'
SELECT name,setting,unit,context,pending_restart
FROM pg_catalog.pg_settings WHERE name='shared_buffers';
SELECT seqno,name,setting,sourcefile,applied,error
FROM pg_catalog.pg_file_settings
WHERE name='shared_buffers' OR error IS NOT NULL ORDER BY seqno;
SELECT 1 / CASE WHEN
  EXISTS (SELECT FROM pg_catalog.pg_settings WHERE name='shared_buffers'
    AND setting='8192' AND unit='8kB' AND context='postmaster' AND pending_restart)
  AND (SELECT count(*) FROM pg_catalog.pg_file_settings WHERE name='shared_buffers'
    AND setting='80MB' AND sourcefile=current_setting('data_directory') || '/postgresql.auto.conf')=1
  AND NOT EXISTS (SELECT FROM pg_catalog.pg_settings WHERE pending_restart AND name<>'shared_buffers')
  AND NOT EXISTS (SELECT FROM pg_catalog.pg_file_settings WHERE error IS NOT NULL
    AND (name IS DISTINCT FROM 'shared_buffers' OR setting IS DISTINCT FROM '80MB'
      OR sourcefile IS DISTINCT FROM current_setting('data_directory') || '/postgresql.auto.conf'))
  THEN 1 ELSE 0 END AS pending_pass;
SQL
~~~

Expected: running 8192 blocks, requested 80MB, pending_restart true and check 1. A restart-only change may be marked unapplied with an error; this check isolates the intended candidate, it does **not** establish that its error is harmless. Review the actual error, server logs and exact requested value; proceed only if the explanation is the intended restart requirement. Stop for any unexpected or unexplained error. Do not ignore errors globally.

Close every exercise session. Use the controller rather than direct pg_ctl restart. It holds the same root lock as the other controller actions, verifies the live process and SQL target, checks prospective startup files/paths (including postgres -C shared_buffers), verifies healthy topology, performs a bounded clean fast stop and explicit start of the same primary, and checks changed start time and replicated probe. It does not stop the standbys. Review the candidate value in the output; startup feasibility still requires the memory precheck above.

~~~bash
capture008 restart-primary bash postgresql/scripts/004-operations-lab.sh restart-primary &&
capture008 after-restart bash postgresql/scripts/008-config-session.sh admin <<'SQL'
\i postgresql/scripts/008-configuration-inspection.sql
SELECT 1 / CASE WHEN EXISTS (
  SELECT FROM pg_catalog.pg_settings WHERE name='shared_buffers'
    AND setting='10240' AND unit='8kB' AND NOT pending_restart
    AND source='configuration file'
    AND sourcefile=current_setting('data_directory') || '/postgresql.auto.conf')
  AND NOT EXISTS (SELECT FROM pg_catalog.pg_settings WHERE pending_restart)
  AND NOT EXISTS (SELECT FROM pg_catalog.pg_file_settings WHERE error IS NOT NULL)
  THEN 1 ELSE 0 END AS restart_pass;
SQL
~~~

Expected: 80 MB/10240 blocks active, new postmaster start time and no pending/file errors, successful controller replication verification. Confirm the log threshold remains active as well. If shutdown, start or verification fails, stop and preserve the evidence; do not remove PID files or data files or repeatedly retry.

## 6. Restore only the persistent and login layers created here

Proceed only after a successful step 5. Recheck exact ownership of each named override, current setting, and stored role default in the same admin session. The lab assumes a single operator; if a matching setting was modified by another operator, stop and reconcile. Never use ALTER SYSTEM RESET ALL or overwrite the entire auto.conf file.

~~~bash
capture008 restore-settings bash postgresql/scripts/008-config-session.sh admin <<'SQL'
SELECT 1 / CASE WHEN
  (SELECT count(*) FROM pg_catalog.pg_file_settings WHERE name='log_min_duration_statement'
    AND setting='1000ms' AND sourcefile=current_setting('data_directory') || '/postgresql.auto.conf')=1
  AND (SELECT count(*) FROM pg_catalog.pg_file_settings WHERE name='shared_buffers'
    AND setting='80MB' AND sourcefile=current_setting('data_directory') || '/postgresql.auto.conf')=1
  AND EXISTS (SELECT FROM pg_catalog.pg_settings WHERE name='shared_buffers' AND setting='10240')
  AND EXISTS (SELECT FROM pg_catalog.pg_settings WHERE name='log_min_duration_statement' AND setting='1000')
  AND NOT EXISTS (SELECT FROM pg_catalog.pg_settings WHERE pending_restart)
  AND NOT EXISTS (SELECT FROM pg_catalog.pg_file_settings WHERE error IS NOT NULL)
  AND (SELECT count(*) FROM pg_catalog.pg_db_role_setting s
    CROSS JOIN LATERAL pg_catalog.unnest(s.setconfig) AS cfg(item)
    WHERE s.setdatabase=(SELECT oid FROM pg_catalog.pg_database WHERE datname='ops_lab')
      AND s.setrole=(SELECT oid FROM pg_catalog.pg_roles WHERE rolname='lab_app')
      AND cfg.item='statement_timeout=9s')=1
  THEN 1 ELSE 0 END AS restore_guard \gset
ALTER SYSTEM RESET log_min_duration_statement;
ALTER SYSTEM RESET shared_buffers;
ALTER ROLE lab_app IN DATABASE ops_lab RESET statement_timeout;
SELECT 1 / CASE WHEN pg_reload_conf() THEN 1 ELSE 0 END AS signal_sent;
SQL
~~~

This is sequential, not atomic: if an intermediate statement fails, stop and inspect the exact completed statements. Do not rerun blindly. After reload, verify the log threshold has returned to -1, the intended main-file value is 64MB and only the old 80MB shared_buffers remains active pending restart.

~~~bash
capture008 rollback-pending bash postgresql/scripts/008-config-session.sh admin <<'SQL'
SELECT name,setting,unit,context,pending_restart
FROM pg_catalog.pg_settings WHERE name IN ('shared_buffers','log_min_duration_statement');
SELECT seqno,name,setting,sourcefile,applied,error
FROM pg_catalog.pg_file_settings
WHERE name IN ('shared_buffers','log_min_duration_statement') OR error IS NOT NULL ORDER BY seqno;
SELECT 1 / CASE WHEN
  EXISTS (SELECT FROM pg_catalog.pg_settings WHERE name='log_min_duration_statement'
    AND setting='-1' AND NOT pending_restart)
  AND EXISTS (SELECT FROM pg_catalog.pg_settings WHERE name='shared_buffers'
    AND setting='10240' AND pending_restart)
  AND (SELECT count(*) FROM pg_catalog.pg_file_settings WHERE name='shared_buffers'
    AND setting='64MB' AND sourcefile=current_setting('data_directory') || '/postgresql.conf')=1
  AND NOT EXISTS (SELECT FROM pg_catalog.pg_file_settings
    WHERE name IN ('shared_buffers','log_min_duration_statement')
      AND sourcefile=current_setting('data_directory') || '/postgresql.auto.conf')
  AND NOT EXISTS (SELECT FROM pg_catalog.pg_settings WHERE pending_restart AND name<>'shared_buffers')
  AND NOT EXISTS (SELECT FROM pg_catalog.pg_file_settings WHERE error IS NOT NULL
    AND (name IS DISTINCT FROM 'shared_buffers' OR setting IS DISTINCT FROM '64MB'
      OR sourcefile IS DISTINCT FROM current_setting('data_directory') || '/postgresql.conf'))
  THEN 1 ELSE 0 END AS rollback_pending_pass;
SQL
~~~

Review any pending shared_buffers error as in step 5, check logs and memory, and stop for unexpected results. Close exercise sessions. Restart the primary with the same guarded controller and verify final state:

~~~bash
capture008 rollback-restart bash postgresql/scripts/004-operations-lab.sh restart-primary &&
capture008 after-rollback bash postgresql/scripts/008-config-session.sh admin <<'SQL' &&
\i postgresql/scripts/008-configuration-inspection.sql
SELECT 1 / CASE WHEN
  EXISTS (SELECT FROM pg_catalog.pg_settings WHERE name='shared_buffers'
    AND setting='8192' AND unit='8kB' AND source='configuration file'
    AND sourcefile=current_setting('data_directory') || '/postgresql.conf')
  AND EXISTS (SELECT FROM pg_catalog.pg_settings WHERE name='log_min_duration_statement' AND setting='-1')
  AND NOT EXISTS (SELECT FROM pg_catalog.pg_settings WHERE pending_restart)
  AND NOT EXISTS (SELECT FROM pg_catalog.pg_file_settings WHERE error IS NOT NULL)
  AND NOT EXISTS (SELECT FROM pg_catalog.pg_file_settings
    WHERE name IN ('shared_buffers','log_min_duration_statement')
      AND sourcefile=current_setting('data_directory') || '/postgresql.auto.conf')
  AND NOT EXISTS (SELECT FROM pg_catalog.pg_db_role_setting s
    CROSS JOIN LATERAL pg_catalog.unnest(s.setconfig) AS cfg(item)
    WHERE s.setdatabase IN (0,(SELECT oid FROM pg_catalog.pg_database WHERE datname='ops_lab'))
      AND s.setrole IN (0,(SELECT oid FROM pg_catalog.pg_roles WHERE rolname='lab_app'))
      AND cfg.item LIKE 'statement_timeout=%')
  THEN 1 ELSE 0 END AS restored_pass;
SQL
capture008 app-after bash postgresql/scripts/008-config-session.sh app <<'SQL'
SHOW statement_timeout;
SELECT 1 / CASE WHEN current_setting('statement_timeout')='0' THEN 1 ELSE 0 END AS app_restored;
SQL
~~~

Expected: restored check 1, shared buffers 64MB, threshold -1, no pending/file errors or named overrides, new postmaster start time, successful controller replication verification and fresh lab_app timeout 0. Old application connections can retain startup defaults until reconnected. Compare the before/change/rollback evidence, close all exercise sessions and the dedicated shell.

## 7. Evidence, interruptions and acceptance

Save actual before/change/rollback values, file intent, winning sources, pending_restart, exact modified layers, server start/load times and replication verification in acceptance.md. Logs and paths may contain sensitive metadata; review before sharing.

If interrupted mid-lab: stop, record the successful commands from each evidence pair and inspect the actual current state through the verified helper. Reconcile only overrides owned by this run, with a reviewed per-layer restoration plan and restart if necessary. If the primary cannot start, retain the startup error, original baseline and intended values; use the documented recovery process for its exact configuration files and supervisor. Never guess, erase postmaster.pid or overwrite unrelated settings. A failed or incomplete rollback remains a failed lab.

| Check | Pass condition |
|---|---|
| Preflight | Verified target, known baseline, healthy topology and no conflicts |
| Login defaults | Old/new connection PID/default behavior recorded |
| Local scope | 9s → 2s → 7s → 9s verified, session closed |
| Reload | Actual log threshold active without restart |
| Pending state | Requested 80MB distinguished from running 64MB and any unrelated errors |
| Restart | New primary start time and actual 80MB setting |
| Topology | Both standbys and replicated probe verified before and after restart |
| Rollback | Named overrides removed; 64MB, -1 and fresh timeout 0 restored |
| Cleanup | No open transaction or exercise login default remains |
| Evidence | Actual values, versions, timings and limitations retained |

Static review does not establish actual configuration activation. Mark lab verified only after executing these checks successfully.

[Return to Chapter 008](../chapters/008-configuration-precedence-reloads-and-restarts.md) · [Course index](../README.md)
