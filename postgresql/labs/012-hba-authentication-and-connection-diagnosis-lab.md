# Lab 012 — HBA, Authentication and Connection Diagnosis

**Audience:** DBRE/SRE. **Baseline:** Chapter 004 PostgreSQL 18 Linux/WSL2 lab.
**Duration:** 75–100 minutes. **Status** · [Partial PostgreSQL 18.7 test results and remaining checks](../REVIEW-011-020.md)

[Chapter](../chapters/012-pg-hba-conf-authentication-and-connection-diagnosis.md) · [Lab setup](004-reproducible-postgresql-operations-lab.md) · [Lab controller](../scripts/004-operations-lab.sh) · [Guarded HBA and connection helper](../scripts/012-hba-lab.py) · [Inspection SQL](../scripts/012-authentication-inspection.sql)

## Objective and boundaries

Use the Chapter 004 isolated primary and both standbys; never run these experiments against production. We will briefly reject only lab_app's unencrypted TCP connections to ops_lab, then deliberately reload one malformed file. No trust rule, remote listener, TLS configuration, password rotation or promotion is involved. Do not restart while the HBA is malformed.

Use three terminals under the same non-root lab OS account: A holds an authenticated app connection, B performs the exercise, and C holds a verified administrator connection and OS recovery access. Use the repository root in each terminal and export the existing PG_LAB_ROOT established by Chapter 004. Do not allow concurrent configuration or lifecycle changes. The staging helper is not a lock shared with configuration management or PostgreSQL.

## 1. Prepare and verify baseline (Terminal B)

~~~bash
set -Eeuo pipefail
umask 077
: "${PG_LAB_ROOT:?Export the existing Chapter 004 lab root}"
[[ -d postgresql/scripts && -f postgresql/scripts/012-hba-lab.py ]]
bash postgresql/scripts/004-operations-lab.sh verify
hba012() { python3 postgresql/scripts/012-hba-lab.py "$@"; }
hba012 prepare
socket_mode_012=SOCKET
if [[ -e "$PG_LAB_ROOT/TCP_ONLY" ]]; then
  socket_mode_012=TCP_ONLY
fi
~~~

Prepare requires the exact Chapter 004 HBA baseline, a canonical owned root and primary, private files, the PostgreSQL 18 client and an authenticated administrator on the actual writable primary with the expected hba_file. It creates a new, mode-700 evidence-012 directory beneath the disposable root, a private original backup and empty/wrong/socket password probes. It refuses an occupied directory; do not delete or overwrite evidence to rerun. If provisioning is partial, reconcile manually. The password probes contain no production credentials.

All successful SQL uses an isolated libpq environment with required SCRAM, explicit port/database/role and disabled TLS/GSS **only for the disposable loopback/socket lab**. The admin guard checks data_directory and hba_file. The restricted app guard compares the primary start identity from an authenticated admin connection and checks session/current user and actual TCP/socket addresses. The -c guard precedes -f - in the same psql session. Do not call \connect or supply alternate connection arguments.

Capture private evidence without overwriting files. Keep this function in Terminal B:

~~~bash
capture012() (
  set -Eeuo pipefail
  name=$1; shift
  [[ "$name" =~ ^[a-z0-9-]+\.txt$ ]] || exit 125
  [[ "$PG_LAB_ROOT" =~ ^/tmp/postgresql-dbre-lab\.[A-Za-z0-9]+$ &&
     -d "$PG_LAB_ROOT" && ! -L "$PG_LAB_ROOT" && -O "$PG_LAB_ROOT" &&
     "$(realpath -e -- "$PG_LAB_ROOT")" == "$PG_LAB_ROOT" &&
     "$(stat -c %a -- "$PG_LAB_ROOT")" == 700 ]] || exit 125
  dir="$PG_LAB_ROOT/evidence-012"
  [[ -d "$dir" && ! -L "$dir" && -O "$dir" &&
     "$(stat -c %a -- "$dir")" == 700 ]] || exit 125
  for p in "$dir/$name" "$dir/$name.stderr" "$dir/$name.status"; do
    [[ ! -e "$p" && ! -L "$p" ]] || exit 125
  done
  umask 077
  set -o noclobber
  exec 3>"$dir/$name" 4>"$dir/$name.stderr" 5>"$dir/$name.status" || exit 125
  if "$@" >&3 2>&4; then rc=0; else rc=$?; fi
  printf '%s\n' "$rc" >&5
  exit "$rc"
)
capture012 baseline.txt hba012 admin <<'SQL'
\i postgresql/scripts/012-authentication-inspection.sql
SELECT CASE WHEN current_setting('unix_socket_directories')='' THEN 'TCP_ONLY' ELSE 'SOCKET' END;
SELECT 'BASELINE',1 / CASE WHEN count(*)=3 AND count(error)=0 THEN 1 ELSE 0 END
FROM pg_hba_file_rules;
SQL
grep -Fxq "$socket_mode_012" "$PG_LAB_ROOT/evidence-012/baseline.txt" || exit 1
capture012 tcp.txt hba012 app <<'SQL'
SELECT session_user,current_user,current_database(),inet_client_addr(),inet_server_addr(),
       inet_server_port(),pg_postmaster_start_time();
SELECT ssl FROM pg_stat_ssl WHERE pid=pg_backend_pid();
SELECT encrypted FROM pg_stat_gssapi WHERE pid=pg_backend_pid();
SQL
cat "$PG_LAB_ROOT/evidence-012/baseline.txt" "$PG_LAB_ROOT/evidence-012/tcp.txt"
~~~

Keep Terminal B open. The verified Chapter 004 mode must agree with the running server. In `setup-tcp` mode record all three Unix socket checks as **unexecuted**. All references to socket success below apply only to the default socket-enabled topology. TCP checks remain mandatory in both modes.

Review both status files (0 required) and stderr. The first output line from a successful SQL session is its guard receipt (1). Baseline requires exactly three HBA rows, zero errors, expected file path and non-recovery. Actual TCP session is lab_app twice, ops_lab, 127.0.0.1 at both network endpoints, 55432, SSL false and GSS encryption false.

In Terminal A, open and keep the app session. In Terminal C, separately open the administrator session. Use the same exported PG_LAB_ROOT and repository root; type SQL directly into the open psql input (no Readline/prompt is guaranteed with -f -).

~~~bash
# Terminal A only
python3 postgresql/scripts/012-hba-lab.py app
~~~

~~~sql
SELECT 'APP_BEFORE',pg_backend_pid(),pg_postmaster_start_time(),session_user,current_user;
~~~

~~~bash
# Terminal C only
python3 postgresql/scripts/012-hba-lab.py admin
~~~

~~~sql
SELECT 'ADMIN_BEFORE',pg_backend_pid(),session_user,current_user,current_setting('hba_file');
~~~

Keep both connections open without beginning a transaction. Record the app backend PID/start identity privately for comparison. Terminal C is a recovery path, not permission to bypass the disposable target.

## 2. Compare TCP and Unix socket authentication (Terminal B)

~~~bash
if [[ "$socket_mode_012" == SOCKET ]]; then
capture012 socket.txt hba012 socket <<'SQL'
SELECT session_user,current_user,current_database(),
       inet_client_addr() IS NULL AS client_is_socket,
       inet_server_addr() IS NULL AS server_is_socket,
       inet_server_port() IS NULL AS no_tcp_port,pg_postmaster_start_time();
SQL
cat "$PG_LAB_ROOT/evidence-012/socket.txt"
fi
~~~

In socket mode expect lab_app/ops_lab, three true socket checks and the same primary start identity. The local rule applies. The socket-specific protected passfile entry is needed because password-file matching follows the specified custom socket path, not the 127.0.0.1 TCP entry. Both connections require a completed SCRAM exchange; neither proves production transport security.

## 3. Classify missing and incorrect credentials

~~~bash
capture012 missing.txt hba012 empty
capture012 wrong.txt hba012 wrong
capture012 after-credential-probes.txt hba012 wait-allow
cat "$PG_LAB_ROOT/evidence-012/missing.txt" "$PG_LAB_ROOT/evidence-012/missing.txt.stderr"
cat "$PG_LAB_ROOT/evidence-012/wrong.txt" "$PG_LAB_ROOT/evidence-012/wrong.txt.stderr"
~~~

The helper returns 0 only when each intended psql result is observed: exit 2 with no password supplied (client failure), exit 2 with password authentication failed for lab_app (server failure), then fresh correct SCRAM authentication and target check. Every negative attempt is bracketed by authenticated admin probes confirming the same primary start identity. A refused port, timeout, wrong database, unexpected successful login or unknown diagnostic stops the procedure. On a failed password exchange, libpq may append a line identifying the password file. Only the exact path of the verified wrong-password fixture is accepted for this probe. Redact the path before sharing evidence. The diagnostic classifier is intentionally scoped to the C-locale PG18 lab; do not generalize its English strings to all drivers and locales.

Neither command rotates a real credential. Review protected logs without copying passfiles or enabling shell tracing. On unexpected results, restore/verify the original file before proceeding.

## 4. First matching rule and existing-session behavior

Stage the narrow rule *before* the broad allow and inspect the file:

~~~bash
capture012 stage-reject.txt hba012 reject
capture012 reject-on-disk.txt hba012 admin <<'SQL'
\i postgresql/scripts/012-authentication-inspection.sql
SELECT 'REJECT_STAGED',1 / CASE WHEN count(*)=4 AND count(error)=0
  AND count(*) FILTER (WHERE rule_number=1 AND type='hostnossl'
    AND database=ARRAY['ops_lab'] AND user_name=ARRAY['lab_app']
    AND address='127.0.0.1' AND netmask='255.255.255.255' AND auth_method='reject')=1
  THEN 1 ELSE 0 END
FROM pg_hba_file_rules;
SQL
cat "$PG_LAB_ROOT/evidence-012/reject-on-disk.txt"
~~~

Expected first rule:

~~~text
hostnossl ops_lab lab_app 127.0.0.1/32 reject
~~~

Require four rows and zero parse errors. Inspect the unchanged subsequent local/TCP/replication allows. The file is on disk, not yet loaded. The explicit reload action signals the verified primary and requires a fresh administrator connection with an advanced configuration-load timestamp. This is signal/processing evidence, not proof that the HBA was accepted.

~~~bash
capture012 reject-reload.txt hba012 reload
capture012 rejected.txt hba012 wait-reject
capture012 readiness.txt hba012 readiness
capture012 admin-after-reject.txt hba012 admin <<'SQL'
SELECT session_user,current_user,current_database(),pg_postmaster_start_time();
SQL
if [[ "$socket_mode_012" == SOCKET ]]; then
capture012 socket-after-reject.txt hba012 socket <<'SQL'
SELECT session_user,current_user,inet_server_addr() IS NULL;
SQL
fi
cat "$PG_LAB_ROOT/evidence-012/rejected.txt" "$PG_LAB_ROOT/evidence-012/rejected.txt.stderr"
cat "$PG_LAB_ROOT/evidence-012/readiness.txt"
~~~

Within a bounded 15-second window, require an explicit HBA rejection for the exact host/user/database/no-encryption tuple. Only a still-accepted app connection may be retried while waiting for rejection; unrelated errors stop. Readiness can still succeed; fresh administrator and socket app sessions must also work. The later TCP SCRAM rule is not a fallback.

In Terminal A's retained app session:

~~~sql
SELECT 'APP_AFTER_REJECT',pg_backend_pid(),pg_postmaster_start_time(),session_user,current_user;
SELECT 1 AS existing_session_still_usable;
~~~

Require the same PID and primary start identity as APP_BEFORE, lab_app and 1. Record the outputs privately. A retained pool session is not proof of new admission. Terminal C remains available.

Restore the original bytes and verify fresh TCP admission:

~~~bash
capture012 restore-after-reject.txt hba012 restore
capture012 restore-reload.txt hba012 reload
capture012 allowed-again.txt hba012 wait-allow
capture012 original-again.txt hba012 admin <<'SQL'
SELECT 'ORIGINAL',1 / CASE WHEN count(*)=3 AND count(error)=0 THEN 1 ELSE 0 END
FROM pg_hba_file_rules;
SQL
cat "$PG_LAB_ROOT/evidence-012/allowed-again.txt"
~~~

Require original disk contents, advancing load timestamp, fresh SCRAM acceptance and clean baseline counts. Only the previously expected explicit rejection can be retried within the wait-allow window.

## 5. Invalid disk rules versus last loaded policy

The next section intentionally requests an invalid reload **only inside this disposable lab**. In production stop at the disk parse error and restore the reviewed file without reloading invalid contents.

~~~bash
capture012 stage-malformed.txt hba012 malformed
capture012 malformed-on-disk.txt hba012 admin <<'SQL'
\i postgresql/scripts/012-authentication-inspection.sql
SELECT 'MALFORMED',1 / CASE WHEN count(*) FILTER (WHERE error IS NOT NULL)=1
    AND count(*) FILTER (WHERE error LIKE '%not_an_auth_method%')=1
    AND count(*) FILTER (WHERE error IS NULL)=3 THEN 1 ELSE 0 END
FROM pg_hba_file_rules;
SQL
cat "$PG_LAB_ROOT/evidence-012/malformed-on-disk.txt"
~~~

Require exactly one expected invalid-method row and three valid baseline rows. The server is deliberately not restarted. Record the primary log cursor **after** the disk inspection because reading pg_hba_file_rules itself can cause parse diagnostics. Then signal the verified running primary and wait for newly appended matching log evidence.

~~~bash
capture012 log-cursor.txt hba012 mark-log
capture012 malformed-reload.txt hba012 reload
capture012 failed-reload-log.txt hba012 wait-malformed
capture012 prior-policy.txt hba012 wait-allow
cat "$PG_LAB_ROOT/evidence-012/failed-reload-log.txt"
cat "$PG_LAB_ROOT/evidence-012/prior-policy.txt"
~~~

Require new log lines containing the specific invalid method and this primary's HBA reload failure; the helper refuses a rotated, truncated or excessively growing log and verifies the same primary start identity. A successful app login by itself, a stale log line, or a true pg_reload_conf() alone is not evidence. Together, the invalid disk view, fresh failed-reload log and subsequent proven fresh app login show the previous valid HBA remains active. The helper observes only up to ten seconds of newly appended log data; if evidence is missing, do not claim a pass.

Restore immediately, even after a failed check (use section 8 if interrupted):

~~~bash
capture012 restore-after-malformed.txt hba012 restore
capture012 final-reload.txt hba012 reload
capture012 final-allow.txt hba012 wait-allow
capture012 final-inspection.txt hba012 admin <<'SQL'
\i postgresql/scripts/012-authentication-inspection.sql
SELECT 'RESTORED',1 / CASE WHEN count(*)=3 AND count(error)=0 THEN 1 ELSE 0 END
FROM pg_hba_file_rules;
SQL
capture012 final-disk.txt hba012 status
cat "$PG_LAB_ROOT/evidence-012/final-inspection.txt" "$PG_LAB_ROOT/evidence-012/final-disk.txt"
~~~

Require exact original SHA256/disk state, advanced load time, no parse errors, fresh SCRAM and no new reload failure in protected logs. Check logs using the controller's bounded primary-log action; a positive load timestamp alone does not certify HBA. Do not start or stop the topology if the file is not restored and admitted.

## 6. Authorization after successful authentication

~~~bash
capture012 authorization.txt hba012 app <<'SQL'
\set ON_ERROR_ROLLBACK off
BEGIN;
SELECT 'READ',1 / CASE WHEN EXISTS (SELECT FROM public.lab_probe WHERE id=1) THEN 1 ELSE 0 END;
SAVEPOINT forbidden;
\set ON_ERROR_STOP off
DELETE FROM public.lab_probe WHERE false;
\set observed_state :SQLSTATE
\set ON_ERROR_STOP on
ROLLBACK TO SAVEPOINT forbidden;
RELEASE SAVEPOINT forbidden;
SELECT 'DELETE', :'observed_state',1 / CASE WHEN :'observed_state'='42501' THEN 1 ELSE 0 END;
ROLLBACK;
SQL
cat "$PG_LAB_ROOT/evidence-012/authorization.txt" "$PG_LAB_ROOT/evidence-012/authorization.txt.stderr"
~~~

Expected READ|1 and DELETE|42501|1 (insufficient privilege). The direct statement's SQLSTATE is recorded before rollback, so successful or unrelated failures do not pass. The WHERE false predicate and rollback avoid deleting even if privileges are unexpectedly broader. The actual login succeeded, therefore changing HBA or passwords would not fix this authorization error.

## 7. Restoration and physical replication reconnect

Close Terminal A and C using \q. Require reviewed, original disk state, valid rows, functioning fresh admin/app/socket logins, and successful loaded-policy evidence before intentionally interrupting the disposable topology.

~~~bash
capture012 before-reconnect.txt hba012 status
capture012 before-reconnect-allow.txt hba012 wait-allow
capture012 stop.txt bash postgresql/scripts/004-operations-lab.sh stop
capture012 start.txt bash postgresql/scripts/004-operations-lab.sh start
capture012 reconnect-admin.txt hba012 admin <<'SQL'
SELECT session_user,current_user,pg_postmaster_start_time();
SELECT 'SENDERS',1 / CASE WHEN count(*)=2 AND count(*) FILTER (WHERE state='streaming')=2
  THEN 1 ELSE 0 END FROM pg_stat_replication;
SQL
capture012 reconnect-app.txt hba012 wait-allow
if [[ "$socket_mode_012" == SOCKET ]]; then
capture012 reconnect-socket.txt hba012 socket <<'SQL'
SELECT session_user,current_user,inet_server_addr() IS NULL;
SQL
fi
cat "$PG_LAB_ROOT/evidence-012/start.txt" "$PG_LAB_ROOT/evidence-012/reconnect-admin.txt"
~~~

The controller's start action verifies both recovering standbys, their exact streaming senders and a replicated probe. New primary start identity and fresh app/socket authentication are required; SENDERS|1 confirms two streaming senders. A previously streaming connection alone does not establish reconnect eligibility. If a lifecycle command fails, follow Chapter 009's timeout procedure without blind retries. This does not demonstrate unchanged application-specific logical replication or production pool reconnection.

Acceptance checklist:

- [ ] All captures have exit status 0; expected negative errors are explicitly classified.
- [ ] Baseline and final exact disk states, file path and actual authenticated identities.
- [ ] TCP/socket distinct SCRAM paths, exact missing/wrong credential outcomes.
- [ ] First-match rejection and still-usable existing session, admin and socket.
- [ ] Readiness distinguished from real admission; restoration of fresh TCP.
- [ ] One expected disk error, newly emitted failed-reload evidence, retained prior policy and final clean restoration.
- [ ] Actual authorization failure returns 42501; positive read works.
- [ ] Full guarded reconnect of primary and both standbys, probe and new app/socket connections.
- [ ] Probe credential files removed.

Only after restoration and review:

~~~bash
capture012 cleanup.txt hba012 clean-secrets
~~~

Keep sanitized evidence, not the copied secret or wrong-password files. Do not upload raw logs/credentials. Keep the Chapter 004 lab for Chapter 013, or use its guarded stop/destroy process.

## 8. If interrupted mid-exercise

Do not restart with malformed disk contents. In Terminal B, with the original root exported and the repository root selected, restore the exact known backup via the helper. If a helper refuses unknown contents or identity, stop; do not bypass guard checks.

~~~bash
set -Eeuo pipefail
umask 077
python3 postgresql/scripts/012-hba-lab.py restore
python3 postgresql/scripts/012-hba-lab.py status
python3 postgresql/scripts/012-hba-lab.py reload
python3 postgresql/scripts/012-hba-lab.py wait-allow
~~~

If fresh SQL administrator access is unavailable, use the retained verified Terminal C session to signal reload (SELECT pg_reload_conf(); requires true), then verify fresh connections. If that is unavailable, use the pre-established OS owner recovery path: the controller verifies the actual primary PID, executable, directory and port; then explicitly issue an OS-owner reload. Require the RUNNING status, never implicitly start.

~~~bash
set -Eeuo pipefail
status=$(bash postgresql/scripts/004-operations-lab.sh primary-status)
printf '%s\n' "$status"
grep -Fxq 'RUNNING: verified local primary process (readiness not established)' <<<"$status"
[[ "$(pg_ctl --version)" =~ \(PostgreSQL\)[[:space:]]18(\.|[[:space:]]|$) ]]
pg_ctl -D "$PG_LAB_ROOT/primary" reload
~~~

Only after restoration, inspect new log evidence and verify clean parsed rules plus fresh successful admin/app/socket sessions before lifecycle operations. A reload signal is not an acceptance receipt. If the guard or recovery step fails, stop and reconcile with the lab owner; never edit unknown HBA contents or add trust.

## Diagnostic text provenance

The helper's strict C-locale error patterns were reviewed against the PostgreSQL 18 stable source; these are implementation diagnostics, not a portable driver API. Live confirmation is still required.

- [Authentication error messages](https://github.com/postgres/postgres/blob/REL_18_STABLE/src/backend/libpq/auth.c)
- [HBA parser diagnostics](https://github.com/postgres/postgres/blob/REL_18_STABLE/src/backend/libpq/hba.c)
- [Postmaster reload diagnostics](https://github.com/postgres/postgres/blob/REL_18_STABLE/src/backend/postmaster/postmaster.c)
- [Libpq missing-password diagnostic](https://github.com/postgres/postgres/blob/REL_18_STABLE/src/interfaces/libpq/libpq-fe.h)
- [Libpq connection diagnostics](https://github.com/postgres/postgres/blob/REL_18_STABLE/src/interfaces/libpq/fe-connect.c)

**Next:** [Chapter 013 — TLS Certificates, Verification and Rotation](../chapters/013-tls-certificates-verification-and-rotation.md).

[Return to Chapter 012](../chapters/012-pg-hba-conf-authentication-and-connection-diagnosis.md) · [Course index](../README.md)
