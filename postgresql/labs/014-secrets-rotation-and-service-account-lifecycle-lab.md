# Lab 014 — Credential Rotation and Service Account Lifecycle

**Audience:** DBRE/SRE. **Environment:** disposable Chapter 004 PostgreSQL 18 Linux/WSL2 lab.
**Duration:** 90–120 minutes. **Status** · [Partial PostgreSQL 18.7 test results and remaining checks](../REVIEW-011-020.md)

[Chapter](../chapters/014-secrets-rotation-and-service-account-lifecycle.md) · [Setup](004-reproducible-postgresql-operations-lab.md) · [Lab controller](../scripts/004-operations-lab.sh) · [Guarded lifecycle helper](../scripts/014-account-lab.py) · [Provisioning](../scripts/014-provision-lab.sql) · [Object setup](../scripts/014-provision-objects.sql) · [Access checks](../scripts/014-service-access-check.sql) · [Inventory](../scripts/014-account-lifecycle-inspection.sql)

## Objective and safety boundary

Use the original isolated Chapter 004 loopback SCRAM/no-TLS baseline after Chapter 013 restoration. Never execute against shared or production infrastructure. Create one database and five chapter-specific roles; do not change lab_admin, lab_app, replication passwords or HBA rules. The three service logins inherit only the read-only fixture contract.

Use two terminals under the same non-root lab OS account, at repository root with the original PG_LAB_ROOT exported. A holds real service sessions; B provisions and exercises the lifecycle. Keep the verified administrative and out-of-band OS recovery paths available. No concurrent changes, restarts or other provisioning/role exercises are permitted while the receipt is active. Production secret rotation requires protected verified transport, an approved secret store and consumer rollout; none is simulated as a completed production test here.

## 1. Provision isolated identities (Terminal B)

~~~bash
set -Eeuo pipefail
umask 077
: "${PG_LAB_ROOT:?Export existing Chapter 004 disposable root}"
[[ -f postgresql/scripts/014-account-lab.py ]]
acct014() { python3 postgresql/scripts/014-account-lab.py "$@"; }
bash postgresql/scripts/004-operations-lab.sh verify
acct014 provision
acct014 objects
~~~

The helper reuses Chapter 012's exact root, ownership, mode, original HBA, PostgreSQL 18 client, required SCRAM and authenticated primary/HBA-path guards. It creates a new private evidence-014 directory, refuses occupied role/database names, and records the database, five roles and current primary start identity in identities.json. Role creation and database creation cannot be one transaction. Partial failure is a stop/reconciliation condition, never an invitation to rerun provisioning over occupied names.

The separate object setup session verifies the exact six OIDs. The access contract:

| Role | Purpose |
|---|---|
| c014_owner | NOLOGIN; owns database, schema and fixture |
| c014_reader | NOLOGIN; schema USAGE and SELECT only |
| c014_single | LOGIN; same-role credential exercise |
| c014_blue | LOGIN; old staged-cutover identity |
| c014_green | LOGIN; replacement staged-cutover identity |

Each login has exactly one reader edge (INHERIT true, SET false, ADMIN false), no powerful attributes and owns no durable objects. Only c014_db's PUBLIC admission/schema grants are removed; existing database grants are unchanged.

Use a private no-overwrite capture function in Terminal B. Do **not** invoke it around password-setting actions.

~~~bash
capture014() (
  set -Eeuo pipefail
  name=$1; shift
  [[ "$name" =~ ^[a-z0-9-]+\.txt$ ]] || exit 125
  [[ "$PG_LAB_ROOT" =~ ^/tmp/postgresql-dbre-lab\.[A-Za-z0-9]+$ &&
     -d "$PG_LAB_ROOT" && ! -L "$PG_LAB_ROOT" && -O "$PG_LAB_ROOT" &&
     "$(realpath -e -- "$PG_LAB_ROOT")" == "$PG_LAB_ROOT" &&
     "$(stat -c %a -- "$PG_LAB_ROOT")" == 700 ]] || exit 125
  dir="$PG_LAB_ROOT/evidence-014"
  [[ -d "$dir" && ! -L "$dir" && -O "$dir" && "$(stat -c %a -- "$dir")" == 700 ]] || exit 125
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
capture014 initial-inventory.txt acct014 inventory
cat "$PG_LAB_ROOT/evidence-014/initial-inventory.txt"
~~~

Require five expected roles, exactly three original membership edges (bootstrap grantor lab_admin), expected database/schema/fixture access, no unauthorized membership, roles or objects. Review total counts, not only bounded samples. The inventory does not read password verifiers or session SQL text.

## 2. Set distinct passwords interactively and verify actual logins

~~~bash
acct014 password-single
acct014 password-blue
acct014 password-green
~~~

On a real controlling terminal, use distinct private disposable values for each login. The helper sets SCRAM password_encryption and calls psql's interactive password command after confirming the active unexpired role and basic server statement-logging baseline. It does not save secret-bearing SQL or raw password-change diagnostics. Each action must report PASSWORD_PRECHECK|1 and PASSWORD_CHANGED. No new password files are created. If a prompt fails, stop and inspect protected logs with appropriate secret handling. Do not enable shell tracing.

Refer to the initial single password as P1 and its replacement as P2; keep values only in your private approved temporary handling process, not this repo, evidence, CLI or shell environment. The human operator must enter the intended distinct value when prompted; the helper cannot prove which version was typed or certify the secret manager.

~~~bash
# Enter the respective current password at each prompt.
capture014 single-before.txt acct014 access-single
capture014 blue-before.txt acct014 access-blue
capture014 green-before.txt acct014 access-green
capture014 baseline.txt acct014 inventory
cat "$PG_LAB_ROOT/evidence-014/single-before.txt"
~~~

Every accepted SQL connection uses the actual respective login, fixed loopback TCP, validated primary start/OID receipt and required SCRAM exchange. The helper clears ambient libpq settings, uses PGPASSFILE=/dev/null for service prompts, and does not substitute admin SET ROLE. Require READ|1 and IDENTITY|1 plus ten exact 42501 denial receipts: INSERT, UPDATE, DELETE, TRUNCATE, CREATE_TABLE, CREATE_SCHEMA, CREATE_TEMP, SET_OWNER, SET_READER and GRANT_READER. The script uses direct statements with savepoints and captures SQLSTATE before rollback; unexpected success is rolled back and fails. An authentication failure is never a permission-test pass.

In Terminal A, at repo root with PG_LAB_ROOT exported:

~~~bash
python3 postgresql/scripts/014-account-lab.py hold-single
~~~

Enter P1. Record identity privately (type SQL into the open session, no Readline prompt is guaranteed):

~~~sql
SELECT 'SINGLE_BEFORE',session_user,current_user,pg_backend_pid(),
       extract(epoch FROM backend_start)::text,pg_postmaster_start_time()
FROM pg_stat_activity WHERE pid=pg_backend_pid();
SELECT id,payload FROM c014_data.probe WHERE id=1;
~~~

Keep the connection idle outside any transaction.

## 3. Same-role replacement and controlled rollback

Terminal B: change the single role password to a distinct P2:

~~~bash
acct014 password-single
# Enter old P1 (the expected stale version) at the first prompt.
capture014 old-p1-denied.txt acct014 expect-stale-single
# Enter P2 at this prompt.
capture014 new-p2-access.txt acct014 access-single
cat "$PG_LAB_ROOT/evidence-014/old-p1-denied.txt" "$PG_LAB_ROOT/evidence-014/old-p1-denied.txt.stderr"
~~~

Require old P1 fails the exact expected password-authentication diagnostic (psql exit 2 and precise loopback/user error), with the single role confirmed LOGIN and unexpired before/after, and new P2 completes SCRAM and all access checks. A refused port, timeout, wrong role, SQL error, missing credential or unexpected success stops the exercise. The helper brackets the failure with verified admin/OID state, not just text matching; English diagnostic patterns are deliberately scoped to this C-locale PG18 lab.

Terminal A:

~~~sql
SELECT 'SINGLE_AFTER_ROTATE',session_user,current_user,pg_backend_pid(),pg_postmaster_start_time();
SELECT id,payload FROM c014_data.probe WHERE id=1;
~~~

Require the same PID/primary start and successful query. This retained session proves nothing about P1 on a new connection.

Rehearse rollback only because the disposable P1 is known and uncompromised:

~~~bash
# At the new-password prompts restore P1.
acct014 password-single
# Enter P1: positive current credential.
capture014 p1-restored.txt acct014 access-single
# Enter P2: stale replacement.
capture014 p2-denied.txt acct014 expect-stale-single
~~~

Require the current P1 succeeds and P2 is explicitly rejected. Do not restore a suspected compromised production credential; there is no live external secret-manager or consumer rollout here.

## 4. Expiry versus established sessions

With P1 currently verified, expire the password on the same role:

~~~bash
capture014 expire.txt acct014 expire-single
# Enter the proven current P1.
capture014 expiry-denied.txt acct014 expect-expired-single
capture014 expired-inventory.txt acct014 inventory
cat "$PG_LAB_ROOT/evidence-014/expiry-denied.txt"
~~~

Require admin state t|expired both before/after the attempt and exact password-authentication failure. Password expiration and a wrong password can produce the same client diagnostic; the confirmed past role expiry and a known-good P1 before/after restoration distinguish the lab scenario. If any evidence is missing, do not claim expiry validation.

Terminal A:

~~~sql
SELECT 'SINGLE_AFTER_EXPIRY',session_user,pg_backend_pid(),pg_postmaster_start_time();
SELECT id,payload FROM c014_data.probe WHERE id=1;
~~~

Require same session and successful read. Restore password validity:

~~~bash
capture014 expiry-restored.txt acct014 restore-expiry
# Enter P1.
capture014 restored-expiry-access.txt acct014 access-single
~~~

Require t|valid and all fresh access tests. Close Terminal A's retained single session using \q.

## 5. Staged blue/green cutover

In Terminal A open the old blue service session; use the actual blue password.

~~~bash
python3 postgresql/scripts/014-account-lab.py hold-blue
~~~

~~~sql
SELECT session_user,current_user,pg_backend_pid() AS held_pid,
       extract(epoch FROM backend_start)::text AS held_backend_start,
       application_name,pg_postmaster_start_time()
FROM pg_stat_activity WHERE pid=pg_backend_pid();
~~~

Record exact PID and full decimal backend-start epoch, chapter014-blue-held label, primary start, role and database. Keep the session idle outside a transaction. Record overlap time.

Terminal B verifies the replacement before disabling blue:

~~~bash
# Enter the green password.
capture014 green-canary.txt acct014 canary-green
capture014 overlap.txt acct014 inventory
capture014 disable-blue.txt acct014 disable-blue
# Enter the correct old blue password, not a deliberately wrong value.
capture014 blue-nologin.txt acct014 expect-nologin-blue
capture014 green-after-disable.txt acct014 access-green
cat "$PG_LAB_ROOT/evidence-014/blue-nologin.txt" "$PG_LAB_ROOT/evidence-014/blue-nologin.txt.stderr"
~~~

Require GREEN_CANARY|1 (fresh green access receipt valid for 15 minutes before disabling blue), verified blue f|valid (NOLOGIN), and exact role-is-not-permitted-to-log-in diagnostic. Password-authentication failure does **not** satisfy the NOLOGIN acceptance check. Confirm green remains permitted. This is a measured conceptual cutover; production needs actual version publication and consumer/pool reconnection evidence before disabling old admission.

Terminal A:

~~~sql
SELECT 'BLUE_AFTER_NOLOGIN',session_user,pg_backend_pid(),pg_postmaster_start_time();
SELECT id,payload FROM c014_data.probe WHERE id=1;
~~~

Require same blue PID/start and successful read despite disabled direct admission. NOLOGIN does not terminate sessions or prohibit another authorized role from assuming blue; role assumption paths must be reviewed separately.

## 6. Retire the precisely identified old backend

Ordinarily drain voluntarily. For the targeted exercise, ensure the blue session is still idle with no transaction, no reconnect loop and no other blue sessions anywhere. Compare the inventory’s `backend_start_epoch` directly with the held session’s full decimal value. Never round it or convert a formatted timestamp by hand. Review the scoped inventory and verify the exact PID and backend-start epoch from Terminal A.

~~~bash
capture014 pre-terminate.txt acct014 inventory
cat "$PG_LAB_ROOT/evidence-014/pre-terminate.txt"
read -r -p 'Confirmed idle blue PID: ' BLUE_PID </dev/tty
read -r -p 'Exact held blue backend-start epoch: ' BLUE_START </dev/tty
capture014 terminate-blue.txt acct014 terminate-blue --pid "$BLUE_PID" --backend-start "$BLUE_START"
cat "$PG_LAB_ROOT/evidence-014/terminate-blue.txt"
~~~

The helper requires NOLOGIN, exactly one blue session, exact database and role OIDs, PID, backend-start, expected label/client address, client backend type and idle state without active transaction. In the same statement it selects only the matching backend, invokes pg_terminate_backend with a positive wait, and asserts precisely one true termination result. A separate fresh statement requires no blue sessions. Zero matches, false/timeout, additional unexplained sessions or identity changes are failures. This is an operator-coordinated idle-session exercise; even a narrowly matched signal has a small PID/state race and does not justify broad production session termination. Termination aborts active transactions, so drain whenever possible.

Terminal A's next SQL command must fail. If interactive psql reports a failed reset and leaves a disconnected prompt, exit with `\q`. Confirm the original session is absent using the server evidence. Do not reconnect blue. Verify green fresh again.

~~~bash
capture014 green-after-termination.txt acct014 access-green
~~~

## 7. Retire blue's credentials, grants and role

~~~bash
capture014 pre-retire.txt acct014 inventory
cat "$PG_LAB_ROOT/evidence-014/pre-retire.txt"
capture014 retire-blue.txt acct014 retire-blue
capture014 after-retire.txt acct014 inventory
capture014 green-after-retire.txt acct014 access-green
bash postgresql/scripts/004-operations-lab.sh verify
~~~

Before proceeding require no blue sessions, exactly the original reader membership (including grantor/options), and no role dependencies except the known c014_db ACL. Unknown shared/catalog/cross-database dependencies or extra membership/assumption paths are a stop; identify objects in their own database, preserve necessary data, never force via DROP OWNED or CASCADE.

The guarded retirement runs in one transaction: clear blue password, revoke its exact reader member and CONNECT, assert no remaining role dependencies or membership edges, drop blue, and verify absence. Only then it saves a private blue-retired receipt tied to the original blue OID. All remaining connections require the other original OIDs and verify blue was not recreated. No reactivation by LOGIN alone can restore a removed role/password; this is a new rollback boundary.

## 8. Scoped destructive cleanup (only dedicated fixture)

Close all c014_db/service sessions including held sessions. Review the final inventory and verify all evidence. The helper guards the original OIDs and blue retirement, rejects sessions anywhere under original roles or in the fixture database, rejects foreign dependencies outside c014_db and shared entries other than the dedicated database, and checks the exact two remaining membership edges before dropping anything. Read and confirm the database OID from its private receipt; no FORCE, CASCADE or broad drop.

~~~bash
receipt_db=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["db"])' \
  "$PG_LAB_ROOT/evidence-014/identities.json")
printf 'Dedicated fixture: c014_db OID %s\n' "$receipt_db"
read -r -p "Type DROP c014_db $receipt_db to approve fixture deletion: " confirmation </dev/tty
capture014 cleanup.txt acct014 cleanup --confirm "$confirmation"
cat "$PG_LAB_ROOT/evidence-014/cleanup.txt"
bash postgresql/scripts/004-operations-lab.sh verify
~~~

Require CLEANUP_GUARD|1 and CLEANUP|1, all dedicated names absent and the original topology/probe healthy. DROP DATABASE and the following transactional DROP ROLE cannot be one atomic transaction. On partial failure after database deletion, do not rerun against missing/recreated identities or bypass the guards; inspect exact remaining original OIDs with the lab owner. Dispose of private lab-password retention material through its original approved process. Keep only sanitized role/version/time/receipt/error evidence.

## Acceptance checklist

- [ ] Original target, exact database/role receipts and least-privilege matrix verified.
- [ ] Both credential versions tested in fresh same-role sessions; exact stale-password diagnostics, retained connection and rollback.
- [ ] Past expiry, actual current password rejection, retained session and restored fresh access.
- [ ] Green verified before blue disabled; exact NOLOGIN failure and same retained blue session.
- [ ] Precisely identified idle backend retired; no remaining blue sessions.
- [ ] Known membership/admission/credential dependencies removed; blue dropped and green reverified.
- [ ] Explicit cleanup approval, original dedicated objects and roles removed; original topology healthy.
- [ ] No passwords/verifiers or raw password-change diagnostics captured; status and expected error evidence reviewed.

Production secret-manager publication, application/pool adoption, credential compromise containment, external token/cert rotation and live PostgreSQL execution remain separate verification gates.

## Diagnostic text provenance

The strict expected login diagnostics were reviewed against PostgreSQL 18 stable source. They are not a general error parser for arbitrary clients or locales.

- [Password authentication error](https://github.com/postgres/postgres/blob/REL_18_STABLE/src/backend/libpq/auth.c)
- [NOLOGIN admission diagnostic](https://github.com/postgres/postgres/blob/REL_18_STABLE/src/backend/utils/init/miscinit.c)
- [Password expiry handling](https://github.com/postgres/postgres/blob/REL_18_STABLE/src/backend/libpq/crypt.c)
- [Role membership and dependency removal](https://github.com/postgres/postgres/blob/REL_18_STABLE/src/backend/commands/user.c)

**Next:** [Chapter 015 — Audit Logging, Network Isolation and Security Acceptance](../chapters/015-audit-logging-network-isolation-and-security-acceptance.md).

[Return to Chapter 014](../chapters/014-secrets-rotation-and-service-account-lifecycle.md) · [Course index](../README.md)
