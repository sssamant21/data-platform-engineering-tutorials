# Lab 009 — Service Lifecycle and Crash Recovery

**Audience:** DBRE/SRE. **Environment:** disposable Chapter 004 PostgreSQL 18 primary and two standbys. **Runtime verification:** partial. See the [review evidence](../REVIEW-001-010.md).

[Chapter](../chapters/009-systemd-startup-shutdown-and-crash-recovery.md) · [Lab setup](004-reproducible-postgresql-operations-lab.md) · [Inspection SQL](../scripts/009-lifecycle-inspection.sql) · [Guarded lifecycle controller](../scripts/004-operations-lab.sh) · [Guarded SQL session](../scripts/008-config-session.sh)

All interruption commands use the Chapter 004 controller and target only its marked manual primary. Never use them against a packaged service, an HA-managed cluster or production. Keep both standbys running; never promote them during this experiment. Use two dedicated terminals (A holds an application session; B performs checks/lifecycle actions) under the same non-root lab OS user. Work from the repository root with the exact exported PG_LAB_ROOT from setup, not a fabricated path. Do not run concurrent operators, service actions or configuration changes.

## 1. Baseline and private evidence

In Terminal B, verify versions and paths, and record available CPU, memory, disk and retained WAL capacity. The controller and SQL helper enforce the marked-root/credentials/major/identity checks; do not bypass them.

~~~bash
(
  [[ "$(id -u)" != 0 ]] || exit 1
  for tool in postgres pg_ctl pg_controldata pg_isready psql; do
    command -v "$tool" || exit 1
    version=$("$tool" --version) || exit 1
    printf '%s\n' "$version"
    [[ "$version" =~ \(PostgreSQL\)[[:space:]]18(\.|[[:space:]]|$) ]] || exit 1
  done
)
~~~

Create a fresh private evidence directory; stop if it already exists. Use a fresh checkout for another run rather than overwriting evidence.

~~~bash
(
  umask 077
  mkdir -p evidence && [[ -d evidence && ! -L evidence && -O evidence ]] &&
    mkdir -m 700 evidence/chapter009 &&
    (
      set -o noclobber
      python3 -c 'import secrets; print(secrets.token_hex(8))' > evidence/chapter009/run-token.txt
    )
)
~~~

Paste these function definitions in **both** dedicated terminals from the repository root. A capture stores private stdout/stderr without overwriting previous files. The run token uniquely labels owned test rows and sessions; it is not a password. Never continue after an invalid token, failed capture, or unexpected output.

~~~bash
evidence009_ok() {
  [[ -d evidence && ! -L evidence && -O evidence &&
     -d evidence/chapter009 && ! -L evidence/chapter009 && -O evidence/chapter009 &&
     "$(stat -c %a -- evidence/chapter009)" == 700 ]]
}
token009() {
  evidence009_ok || return 1
  local file=evidence/chapter009/run-token.txt token
  [[ -f "$file" && ! -L "$file" && -O "$file" &&
     "$(stat -c %a -- "$file")" == 600 ]] || return 1
  token=$(cat "$file") || return 1
  [[ "$token" =~ ^[0-9a-f]{16}$ ]] || return 1
  printf '%s\n' "$token"
}
capture009() (
  umask 077
  set -o noclobber
  evidence009_ok || exit 1
  local name="$1"; shift
  [[ "$name" =~ ^[A-Za-z0-9_-]+$ ]] || exit 1
  date -u +'%Y-%m-%dT%H:%M:%SZ' > "evidence/chapter009/$name-start.txt" || exit 1
  local rc
  if "$@" > "evidence/chapter009/$name.txt" 2> "evidence/chapter009/$name-errors.txt"; then
    rc=0
  else
    rc=$?
  fi
  printf '%s\n' "$rc" > "evidence/chapter009/$name-status.txt" || exit 1
  date -u +'%Y-%m-%dT%H:%M:%SZ' > "evidence/chapter009/$name-end.txt" || exit 1
  exit "$rc"
)

# A guarded application connection reads the initial SQL and then remains
# open while cat waits for terminal input. It displays query results but no
# psql prompt. Ctrl-D ends the input; never send COMMIT in a held transaction.
hold009() (
  set -o pipefail
  local mode="$1" token id
  token=$(token009) || exit 1
  case "$mode" in
    smart) id=0 ;;
    fast) id=9003 ;;
    crash) id=9002 ;;
    *) exit 1 ;;
  esac
  {
    printf "SET application_name='chapter009-%s-%s';\n" "$mode" "$token"
    printf "SET statement_timeout='5s'; SET lock_timeout='1s';\n"
    printf "SELECT 1 / CASE WHEN current_setting('idle_session_timeout')='0' AND current_setting('idle_in_transaction_session_timeout')='0' AND current_setting('transaction_timeout')='0' THEN 1 ELSE 0 END AS held_timeout_guard;\n"
    if [[ "$id" != 0 ]]; then
      # Use this only when the exact fixture ID was confirmed unoccupied.
      printf "BEGIN;\nINSERT INTO public.lab_probe(id,payload) VALUES (%s,'chapter009-%s-%s') RETURNING id,payload;\n" "$id" "$mode" "$token"
      printf "SELECT pg_backend_pid(),pg_current_xact_id_if_assigned();\n"
    else
      printf "SELECT pg_backend_pid(),current_user;\n"
    fi
    cat
  } | bash postgresql/scripts/008-config-session.sh app
)
~~~

In Terminal B, verify the original topology and all three fixture IDs are unused. The admin SQL helper validates the path and role in the same authenticated session. The observer helper uses the Chapter 004 monitoring privileges for read-only inventory.

~~~bash
capture009 before-topology bash postgresql/scripts/004-operations-lab.sh verify &&
capture009 before bash postgresql/scripts/008-config-session.sh observer <<'SQL'
SET application_name='chapter009-observer';
\i postgresql/scripts/009-lifecycle-inspection.sql
SQL
~~~

~~~bash
capture009 preflight bash postgresql/scripts/008-config-session.sh admin <<'SQL'
SELECT 1 / CASE WHEN
  current_setting('fsync')='on' AND current_setting('full_page_writes')='on'
  AND current_setting('synchronous_standby_names')=''
  AND current_setting('wal_level')='replica'
  AND NOT EXISTS (SELECT FROM pg_catalog.pg_settings WHERE pending_restart)
  AND NOT EXISTS (SELECT FROM public.lab_probe WHERE id IN (9001,9002,9003))
  AND (SELECT count(*) FROM pg_catalog.pg_stat_replication)=2
  AND (SELECT count(*) FROM pg_catalog.pg_stat_replication
       WHERE state='streaming' AND sync_state='async'
         AND application_name IN ('standby1','standby2'))=2
  THEN 1 ELSE 0 END AS preflight_pass;
SQL
~~~

Expected: controller success; preflight 1; one writable primary and two recovering async streaming standbys; the three IDs absent. If the baseline differs, preserve evidence and stop. Do not overwrite an existing row or alter durability settings to pass. Record initial start time and actual inventory.

Optionally inspect the chapter's systemd commands on a separate packaged host, read-only. Record not applicable if systemd or the instance unit is unavailable. This manual lab does not install a new supervisor or test systemd lifecycle actions.

## 2. Smart shutdown: a wait timeout does not cancel shutdown

Terminal A: run the following and keep the application session open without issuing further commands. Record the displayed backend PID.

~~~bash
hold009 smart
~~~

Terminal B: require exactly one matching idle application backend, with no open transaction. A successful check alone is not enough: compare its PID to Terminal A's displayed PID.

~~~bash
(
  token=$(token009) || exit 1
  capture009 smart-held bash postgresql/scripts/008-config-session.sh admin <<SQL
SELECT pid,application_name,state,xact_start,backend_xid
FROM pg_catalog.pg_stat_activity
WHERE application_name='chapter009-smart-$token' AND usename='lab_app' AND datname='ops_lab';
SELECT 1 / CASE WHEN (SELECT count(*) FROM pg_catalog.pg_stat_activity
  WHERE application_name='chapter009-smart-$token' AND usename='lab_app' AND datname='ops_lab'
    AND state='idle' AND xact_start IS NULL AND backend_xid IS NULL)=1
  THEN 1 ELSE 0 END AS held_pass;
SQL
)
~~~

Review smart-held.txt and confirm held_pass=1. Terminal A must remain open. In Terminal B, request smart shutdown with the controller's deliberately short five-second caller wait:

~~~bash
if capture009 smart-request bash postgresql/scripts/004-operations-lab.sh stop-primary-smart; then
  echo "STOP: shutdown completed before expected held-session timeout" >&2
  false
else
  grep -q '^Requesting smart shutdown of the verified primary; caller wait=5s' evidence/chapter009/smart-request.txt &&
    echo "Nonzero stop result; inspect actual request, timeout and server state before accepting."
fi
~~~

Do not accept an arbitrary nonzero result. Review the exact stdout/stderr and timestamp/status files. Confirm the controller got past its identity guards, explicitly requested smart shutdown and pg_ctl reported waiting without completion. In Terminal B:

~~~bash
capture009 smart-waiting bash postgresql/scripts/004-operations-lab.sh primary-status &&
capture009 smart-log bash postgresql/scripts/004-operations-lab.sh primary-log
~~~

Expected: verified RUNNING process and logs showing a smart shutdown request. If status is ambiguous, stop and investigate. Check the listener (not authenticated readiness) with an explicit loopback endpoint. Use only matching-major pg_isready.

~~~bash
if capture009 smart-listener env -i PATH="$PATH" HOME="$HOME" LC_ALL=C \
     pg_isready -h 127.0.0.1 -p 55432 -U lab_app -d ops_lab -t 3; then
  echo "STOP: new connections still accepted; recheck shutdown state" >&2
  false
else
  rc=$?
  [[ "$rc" == 1 && "$(cat evidence/chapter009/smart-listener-status.txt)" == 1 ]] &&
    grep -q 'rejecting connections' evidence/chapter009/smart-listener.txt ||
    { echo "STOP: not the expected connection rejection" >&2; false; }
fi
~~~

Expected: exit 1 (rejecting connections). A timeout or unknown endpoint alone does not prove smart shutdown. In Terminal A, press Ctrl-D to close input and let the existing session exit normally (no COMMIT needed). In Terminal B, use a fresh evidence name for each status poll if needed. Do not start until the controller reports STOPPED and the control-file state is clean.

~~~bash
capture009 smart-stopped bash postgresql/scripts/004-operations-lab.sh primary-status &&
grep -q '^STOPPED:' evidence/chapter009/smart-stopped.txt &&
grep -Eq '^Database cluster state:[[:space:]]+shut down$' evidence/chapter009/smart-stopped.txt
~~~

Only after this passes, review the log, record completed stop separately from the earlier caller timeout and request startup:

~~~bash
capture009 smart-start bash postgresql/scripts/004-operations-lab.sh start-primary &&
capture009 smart-after bash postgresql/scripts/008-config-session.sh observer <<'SQL'
\i postgresql/scripts/009-lifecycle-inspection.sql
SQL
~~~

Expected: startup succeeds, new server start time, intended primary accepts SQL and both standbys stream and receive the probe. If startup/verification fails or times out, preserve the result and inspect status/logs. Do not issue another start while a process exists.

## 3. Fast shutdown: abort an active transaction cleanly

Terminal A: run the following to insert the owned run-token row for ID 9003 in an open transaction. Record RETURNING output, backend PID and assigned transaction ID; leave the session open without typing any SQL, especially COMMIT.

~~~bash
hold009 fast
~~~

In Terminal B, verify the exact token-specific application session has an assigned transaction and is idle in transaction, with its row invisible to this separate session. Require the PID match the output in Terminal A. Then request a fast stop through the verified controller.

~~~bash
(
  token=$(token009) || exit 1
  capture009 fast-held bash postgresql/scripts/008-config-session.sh admin <<SQL
SELECT pid,application_name,state,xact_start,backend_xid
FROM pg_catalog.pg_stat_activity
WHERE application_name='chapter009-fast-$token' AND usename='lab_app' AND datname='ops_lab';
SELECT 1 / CASE WHEN (SELECT count(*) FROM pg_catalog.pg_stat_activity
  WHERE application_name='chapter009-fast-$token' AND usename='lab_app' AND datname='ops_lab'
    AND state='idle in transaction' AND xact_start IS NOT NULL AND backend_xid IS NOT NULL)=1
  AND NOT EXISTS (SELECT FROM public.lab_probe WHERE id=9003)
  THEN 1 ELSE 0 END AS held_pass;
SQL
)
~~~

Review fast-held.txt (held_pass=1) and Terminal A's insertion evidence. If anything does not match, stop. Keep the transaction open and stop the primary:

~~~bash
capture009 fast-stop bash postgresql/scripts/004-operations-lab.sh stop-primary-fast &&
capture009 fast-stopped bash postgresql/scripts/004-operations-lab.sh primary-status &&
grep -q '^STOPPED:' evidence/chapter009/fast-stopped.txt &&
grep -Eq '^Database cluster state:[[:space:]]+shut down$' evidence/chapter009/fast-stopped.txt
~~~

Expected: successful stop, clean state, no remaining process. In Terminal A the server disconnected the session. Press Ctrl-D to finish the wrapper; do not try to commit or reuse the lost session. After verification of clean stop:

~~~bash
capture009 fast-start bash postgresql/scripts/004-operations-lab.sh start-primary &&
capture009 fast-after bash postgresql/scripts/008-config-session.sh app <<'SQL'
SELECT 1 / CASE WHEN NOT EXISTS (SELECT FROM public.lab_probe WHERE id IN (9001,9002,9003))
  THEN 1 ELSE 0 END AS fast_abort_pass;
SQL
~~~

Expected: new login, check 1 (all three IDs absent), successful topology verification. Record a new start time and captured log via controller primary-log if needed. Stop on any unexpected result.

## 4. Immediate shutdown: prove transaction visibility after recovery

Only proceed when fast abort passed. Terminal B commits the unique durable fixture through the verified application role. The SQL wrapper stops on errors; the acknowledgment marker after COMMIT is emitted only when that command succeeds.

~~~bash
(
  token=$(token009) || exit 1
  capture009 commit-fixture bash postgresql/scripts/008-config-session.sh app <<SQL
SET application_name='chapter009-commit-$token';
SET statement_timeout='5s';
SET lock_timeout='1s';
BEGIN;
SET LOCAL synchronous_commit=on;
SHOW synchronous_commit;
SELECT 1 / CASE WHEN current_setting('synchronous_commit')='on'
  AND NOT EXISTS (SELECT FROM public.lab_probe WHERE id IN (9001,9002,9003))
  THEN 1 ELSE 0 END AS durable_guard \gset
INSERT INTO public.lab_probe(id,payload) VALUES (9001,'chapter009-committed-$token') RETURNING id,payload;
COMMIT;
\echo COMMIT_ACKNOWLEDGED
SELECT id,payload FROM public.lab_probe WHERE id=9001;
SQL
)
~~~

Expected: synchronous_commit on, actual returned ID 9001 and exact tokenized payload, COMMIT_ACKNOWLEDGED, zero exit status. Review the capture; if the connection failed around commit, the outcome may be unknown. Reconcile rather than blindly reinserting.

Terminal A opens a new held session for ID 9002:

~~~bash
hold009 crash
~~~

Record its insertion output, PID and assigned transaction ID; leave it open. Terminal B verifies both fixtures and durability in a separate authenticated session:

~~~bash
(
  token=$(token009) || exit 1
  evidence009_ok &&
    [[ -f evidence/chapter009/commit-fixture-status.txt &&
       ! -L evidence/chapter009/commit-fixture-status.txt &&
       "$(cat evidence/chapter009/commit-fixture-status.txt)" == 0 ]] &&
    grep -qx COMMIT_ACKNOWLEDGED evidence/chapter009/commit-fixture.txt || exit 1
  capture009 crash-held bash postgresql/scripts/008-config-session.sh admin <<SQL
SELECT pid,application_name,state,xact_start,backend_xid
FROM pg_catalog.pg_stat_activity
WHERE application_name='chapter009-crash-$token' AND usename='lab_app' AND datname='ops_lab';
SELECT 1 / CASE WHEN
  current_setting('fsync')='on' AND current_setting('full_page_writes')='on'
  AND current_setting('synchronous_standby_names')=''
  AND (SELECT count(*) FROM public.lab_probe WHERE id=9001 AND payload='chapter009-committed-$token')=1
  AND NOT EXISTS (SELECT FROM public.lab_probe WHERE id IN (9002,9003))
  AND (SELECT count(*) FROM pg_catalog.pg_stat_activity
    WHERE application_name='chapter009-crash-$token' AND usename='lab_app' AND datname='ops_lab'
      AND state='idle in transaction' AND xact_start IS NOT NULL AND backend_xid IS NOT NULL)=1
  THEN 1 ELSE 0 END AS crash_preflight_pass;
SQL
)
~~~

Review crash-held.txt (check 1), verify PID matches Terminal A and both actual fixture results and commit acknowledgment are retained. Only then, in Terminal B, explicitly confirm the disposable failure injection. This is not routine maintenance.

~~~bash
capture009 crash-stop env PG_LAB_CONFIRM_IMMEDIATE=yes \
  bash postgresql/scripts/004-operations-lab.sh stop-primary-immediate &&
capture009 crash-stopped bash postgresql/scripts/004-operations-lab.sh primary-status &&
grep -q '^STOPPED:' evidence/chapter009/crash-stopped.txt &&
grep -q '^Database cluster state:' evidence/chapter009/crash-stopped.txt &&
! grep -Eq '^Database cluster state:[[:space:]]+shut down' evidence/chapter009/crash-stopped.txt
~~~

Expected: controlled immediate stop of the verified primary only, no PID or tracked process. Inspect the captured control-file state and log: normal clean shutdown must not be claimed for this experiment. In Terminal A press Ctrl-D to close the disconnected session. Start only after verifying the primary is stopped; do not start a second process or promote a standby.

~~~bash
capture009 crash-start bash postgresql/scripts/004-operations-lab.sh start-primary &&
capture009 crash-log bash postgresql/scripts/004-operations-lab.sh primary-log &&
capture009 crash-after bash postgresql/scripts/008-config-session.sh observer <<'SQL'
\i postgresql/scripts/009-lifecycle-inspection.sql
SQL
~~~

The bounded start may time out while the server continues recovering. If this happens, or if any controller verification fails, preserve all evidence, use separately named captures of primary-status and primary-log, wait only according to the lab's reviewed budget and investigate the actual cause. Never delete PID/WAL files, launch a competing server or issue repeated restart requests. Stop for missing WAL, storage errors or unexpected role changes. Exact recovery log wording varies; retain what the server actually emits.

After authenticated readiness and successful topology verification, use a fresh application connection:

~~~bash
(
  token=$(token009) || exit 1
  capture009 visibility bash postgresql/scripts/008-config-session.sh app <<SQL
SET statement_timeout='5s';
SET lock_timeout='1s';
SELECT id,payload FROM public.lab_probe WHERE id IN (9001,9002,9003) ORDER BY id;
SELECT 1 / CASE WHEN
  (SELECT count(*) FROM public.lab_probe WHERE id=9001 AND payload='chapter009-committed-$token')=1
  AND NOT EXISTS (SELECT FROM public.lab_probe WHERE id IN (9002,9003))
  THEN 1 ELSE 0 END AS visibility_pass;
SQL
)
~~~

Expected: exactly the owned committed row 9001; both unfinished IDs absent; check 1; successful new app connection. The controller verifies both streaming standbys and its owned ID 1 probe after restart. A new session does not restore the disconnected transaction.

## 5. Restore the original lab and clean up

Close all exercise sessions. If any visibility or recovery check failed, preserve evidence and investigate before deleting anything. Review the exact retained fixture and unique token before cleanup. In Terminal B the cleanup is transactional and rejects unexpected rows before deleting only the owned ID/payload:

~~~bash
(
  token=$(token009) || exit 1
  capture009 cleanup bash postgresql/scripts/008-config-session.sh admin <<SQL
BEGIN;
SET LOCAL statement_timeout='5s';
SET LOCAL lock_timeout='1s';
SELECT 1 / CASE WHEN
  (SELECT count(*) FROM public.lab_probe WHERE id=9001 AND payload='chapter009-committed-$token')=1
  AND NOT EXISTS (SELECT FROM public.lab_probe WHERE id IN (9002,9003))
  THEN 1 ELSE 0 END AS cleanup_guard \gset
WITH removed AS (
  DELETE FROM public.lab_probe WHERE id=9001 AND payload='chapter009-committed-$token' RETURNING id
)
SELECT 1 / CASE WHEN count(*)=1 THEN 1 ELSE 0 END AS removed_pass FROM removed;
COMMIT;
\echo CLEANUP_COMMIT_ACKNOWLEDGED
SELECT 1 / CASE WHEN NOT EXISTS (SELECT FROM public.lab_probe WHERE id IN (9001,9002,9003))
  THEN 1 ELSE 0 END AS cleanup_pass;
SQL
) &&
capture009 final-topology bash postgresql/scripts/004-operations-lab.sh verify &&
capture009 final-inventory bash postgresql/scripts/008-config-session.sh observer <<'SQL'
\i postgresql/scripts/009-lifecycle-inspection.sql
SQL
~~~

Expected: removed_pass 1, cleanup commit acknowledged, cleanup_pass 1, original three-instance topology healthy. No service units or durability settings were changed. Keep Chapter 004 for Chapter 010; use its guarded stop/destroy procedure only if no further labs are planned.

## 6. Evidence and acceptance

Create a private acceptance.md with observed results and terminal A's actual PID/RETURNING/transaction evidence. Redact secrets and sensitive paths before sharing. A shell status alone is not proof of a test condition.

| Evidence | Required result |
|---|---|
| Runtime versions and topology | PG18; verified one primary, two standbys; exact unused fixture IDs |
| Smart shutdown | Matching idle session, request and bounded caller timeout, connection rejection, clean stop after it exits |
| Fast shutdown | Matching open transaction, row returned but invisible externally, clean stop, ID 9003 absent |
| Commit acknowledgment | Exact tokenized ID 9001 committed before immediate stop |
| Immediate shutdown and recovery | Matching open transaction for ID 9002, immediate stop, actual recovery/start logs, fresh authenticated readiness |
| Post-recovery SQL | Exact ID 9001 retained; IDs 9002/9003 absent |
| Replication | Controller verifies two streaming senders and probe visible on both standbys after each start |
| Timing | Record stop request, completion, start request, SQL readiness and probe success separately |
| Restoration | Only owned fixture removed, no leftover exercise sessions, original topology healthy |

Report observed elapsed interruption/recovery measurements as lab results, not production RTO or host-loss RPO. Systemd inspection alone does not verify its lifecycle behavior. If interrupted, inspect logs/status and reconcile actual fixtures before any cleanup; do not improvise promotion. Static review is not runtime verification.

[Return to Chapter 009](../chapters/009-systemd-startup-shutdown-and-crash-recovery.md) · [Course index](../README.md)
