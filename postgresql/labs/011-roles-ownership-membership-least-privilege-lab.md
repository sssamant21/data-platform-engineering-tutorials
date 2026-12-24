# Lab 011 — Roles, Ownership, Membership and Least Privilege

**Audience:** DBRE/SRE. **Environment:** disposable Chapter 004 PostgreSQL 18 primary and two standbys.
**Duration:** 90–120 minutes. **Status** · [Partial PostgreSQL 18.7 test results and remaining checks](../REVIEW-011-020.md)

[Chapter](../chapters/011-roles-ownership-membership-and-least-privilege.md) · [Lab controller](../scripts/004-operations-lab.sh) · [Existing lab setup](004-reproducible-postgresql-operations-lab.md) · [Provisioning](../scripts/011-provision-lab.sql) · [Object setup](../scripts/011-provision-objects.sql) · [Runtime acceptance](../scripts/011-runtime-acceptance.sql) · [Inventory](../scripts/011-role-access-inspection.sql) · [Guarded session helper](../scripts/011-role-session.sh)

## Objective and safety boundary

Create five distinct lab roles and one database, verify privileges through the actual restricted logins, demonstrate default grants and revocation, and remove only the recorded fixture identities. **Never run against a shared or production cluster.** Use a non-root Linux/WSL2 shell, PostgreSQL 18 client, the Chapter 004 disposable primary on 127.0.0.1:55432, its original PG_LAB_ROOT and private credentials. Keep all commands in the same shell at the repository root; do not run another provisioning or lifecycle exercise concurrently. The lab's local loopback connection is deliberately non-TLS; production requires its approved transport and authentication policy.

The helper refuses an unowned, unexpected or symlinked lab directory, invalid client major, incorrect authenticated identity, endpoint, recovery state or data directory. For non-admin target sessions it checks the six recorded object OIDs; runtime/deploy also compare primary start identity using a path-checked admin session, then require real password authentication at a terminal. PGREQUIREAUTH=scram-sha-256 makes every session fail unless its SCRAM exchange completes. Stop on any mismatch, nonzero exit or unexpected result. Do not improvise a reconnect using ambient PG* variables.

| Role | Membership | Purpose |
|---|---|---|
| c011_owner | none; NOLOGIN | Own database, schema and fixtures |
| c011_reader | none; NOLOGIN | SELECT and schema USAGE |
| c011_writer | reader: INHERIT true, SET false, ADMIN false | Inherited read; INSERT, UPDATE, sequence USAGE |
| c011_runtime | writer: INHERIT true, SET false, ADMIN false | Actual application login |
| c011_deploy | owner: INHERIT false, SET true, ADMIN false | Actual migration login; explicit SET ROLE |

All five lack SUPERUSER, CREATEDB, CREATEROLE, REPLICATION and BYPASSRLS. The pre-existing lab_observer has read-only monitoring authority; it is not part of this fixture.

## 1. Establish private evidence

From repository root, in a fresh Bash shell:

~~~bash
set -Eeuo pipefail
umask 077
[[ -d postgresql/scripts && -f postgresql/scripts/011-role-session.sh ]]
if [[ ! -e evidence && ! -L evidence ]]; then mkdir -m 700 evidence; fi
[[ -d evidence && ! -L evidence && -O evidence ]]
mkdir -m 700 evidence/chapter011  # must be new; never overwrite a prior run
capture011() (
  set -Eeuo pipefail
  name=$1; shift
  [[ "$name" =~ ^[a-z0-9-]+\.txt$ ]] || exit 125
  dir="$PWD/evidence/chapter011"
  [[ -d evidence && ! -L evidence && -O evidence && -d "$dir" &&
     ! -L "$dir" && -O "$dir" && "$(stat -c %a "$dir")" == 700 ]] || exit 125
  for p in "$dir/$name" "$dir/$name.stderr" "$dir/$name.status"; do
    [[ ! -e "$p" && ! -L "$p" ]] || exit 125
  done
  umask 077
  set -o noclobber
  # Open files before invoking the command; a collision must not start SQL.
  exec 3>"$dir/$name" 4>"$dir/$name.stderr" 5>"$dir/$name.status" || exit 125
  if "$@" >&3 2>&4; then rc=0; else rc=$?; fi
  printf '%s\n' "$rc" >&5
  exit "$rc"
)
session011() { bash postgresql/scripts/011-role-session.sh "$@"; }
bash postgresql/scripts/004-operations-lab.sh verify
capture011 target.txt session011 ops-admin <<'SQL'
SELECT current_database(),session_user,current_user,inet_server_addr(),inet_server_port(),
       current_setting('data_directory'),pg_is_in_recovery();
SQL
cat evidence/chapter011/target.txt
~~~

Expect ops_lab, lab_admin twice, 127.0.0.1, 55432, the Chapter 004 primary and false recovery. Capture files contain identities and ACLs: keep local, private and out of Git. Review stderr and exit-status evidence after each step. The capture wrapper preserves the exact command exit status; a failed capture is not a successful test.

## 2. Provision, record identity, then set passwords

Run the provisioning script only once. It refuses existing fixture names before creating roles. Database creation cannot be part of the role transaction; a partial failure can leave roles or a database, so stop and reconcile manually rather than retrying.

~~~bash
capture011 identities.txt session011 ops-admin <<'SQL'
\i postgresql/scripts/011-provision-lab.sql
SQL
[[ "$(cat evidence/chapter011/identities.txt.status)" == 0 ]]
grep -Eq '^([1-9][0-9]*\|){5}[1-9][0-9]*$' evidence/chapter011/identities.txt
cat evidence/chapter011/identities.txt
capture011 objects.txt session011 db-admin <<'SQL'
\i postgresql/scripts/011-provision-objects.sql
SQL
cat evidence/chapter011/objects.txt
~~~

Expect one receipt row with database, owner, reader, writer, runtime and deployment OIDs in that order, then lab_admin|lab_admin after object creation. The separate, verified database session creates the schema as owner, sets owner-specific default grants and creates jobs with a bigserial sequence and one fixture row. No grants to PUBLIC remain on this database, c011_data or its public schema; its database CONNECT grants explicitly admit runtime, deployment and observer. Runtime and deployment initially have no database-level CREATE or TEMP.

Set distinct lab-only passwords in a controlling terminal using psql's interactive password command, not a captured SQL literal. Do not enable shell tracing. Confirm the Chapter 004 primary has its expected SCRAM authentication rules before proceeding; if local authentication was changed, stop and restore the reviewed lab configuration in the appropriate exercise.

~~~bash
(: </dev/tty)
session011 db-admin <<'SQL'
SET password_encryption='scram-sha-256';
\password c011_runtime
\password c011_deploy
SQL
~~~

Enter the new passwords when prompted. Keep them in your approved temporary credential handling process; do not add them to source files, shell history, evidence or CLI arguments. Later runtime/deploy commands prompt via /dev/tty for the respective password. If authentication fails, stop rather than treating connection rejection as proof of authorization.

## 3. Inspect the contract

~~~bash
capture011 inventory-before.txt session011 db-observer <<'SQL'
\i postgresql/scripts/011-role-access-inspection.sql
SQL
cat evidence/chapter011/inventory-before.txt
~~~

Check five roles and exactly three membership edges with the options in the table; the grantor should be lab_admin (Chapter 004 initializes it as the bootstrap superuser). The object owner must be c011_owner for c011_data, jobs and its sequence. Confirm future owner ACLs grant SELECT to reader, INSERT/UPDATE and sequence USAGE to writer. The runtime has CONNECT, schema USAGE, SELECT/INSERT/UPDATE and sequence USAGE, but no database CREATE/TEMP, schema CREATE, DELETE or TRUNCATE. The deploy login can SET the owner, not inherit it. Inspect the matching counts, not only the bounded sample. Stop on additional edges, unexpected privileges or ownership.

## 4. Test real runtime authorization

~~~bash
capture011 runtime-before.txt session011 runtime <<'SQL'
\i postgresql/scripts/011-runtime-acceptance.sql
SQL
cat evidence/chapter011/runtime-before.txt
cat evidence/chapter011/runtime-before.txt.stderr
~~~

Expected: READ, INSERT_UPDATE and IDENTITY each return 1. Ten forbidden operations each report 42501 and 1: DELETE, TRUNCATE, CREATE_TABLE, ALTER_TABLE, SET_OWNER, SET_WRITER, SET_READER (nested), GRANT_MEMBERSHIP, CREATE_SCHEMA and CREATE_TEMP. Each command is attempted directly within a savepoint; psql saves SQLSTATE immediately, rolls back the savepoint, then asserts the exact code. Expected permission errors appear in stderr. An unexpected success is rolled back and fails the assertion; an unrelated error is not a pass. The transaction rolls back positive writes, but sequences may advance. Zero exit status and all expected receipts are required.

## 5. Verify migration identity and future objects

The deploy login is a member of the owner, but cannot use inherited owner rights. Verify a direct SELECT is denied before switching; create a future object while explicitly assuming c011_owner. Fresh runtime sessions must obtain the owner defaults without an object-specific grant.

~~~bash
capture011 migration.txt session011 deploy <<'SQL'
\set ON_ERROR_ROLLBACK off
BEGIN;
SELECT 1 / CASE WHEN pg_has_role(session_user,'c011_owner','MEMBER')
  AND NOT pg_has_role(session_user,'c011_owner','USAGE')
  AND pg_has_role(session_user,'c011_owner','SET') THEN 1 ELSE 0 END AS membership_guard \gset
SAVEPOINT forbidden;
\set ON_ERROR_STOP off
SELECT id FROM c011_data.jobs LIMIT 1;
\set observed_state :SQLSTATE
\set ON_ERROR_STOP on
ROLLBACK TO SAVEPOINT forbidden;
RELEASE SAVEPOINT forbidden;
SELECT 'DEPLOY_READ_BEFORE_SET', :'observed_state', 1 / CASE WHEN :'observed_state'='42501' THEN 1 ELSE 0 END;
ROLLBACK;
BEGIN;
SET LOCAL ROLE c011_owner;
SELECT 1 / CASE WHEN session_user='c011_deploy' AND current_user='c011_owner'
  THEN 1 ELSE 0 END AS owner_guard \gset
CREATE TABLE c011_data.future_jobs(id bigserial PRIMARY KEY,payload text NOT NULL);
INSERT INTO c011_data.future_jobs(payload) VALUES ('future-owner-fixture');
COMMIT;
SELECT session_user,current_user;
SQL
cat evidence/chapter011/migration.txt
capture011 future.txt session011 runtime <<'SQL'
BEGIN;
SELECT 'FUTURE_READ',1 / CASE WHEN count(*)=1 THEN 1 ELSE 0 END
FROM c011_data.future_jobs WHERE payload='future-owner-fixture';
INSERT INTO c011_data.future_jobs(payload) VALUES ('future-runtime-rollback') RETURNING id AS future_id \gset
SELECT 'FUTURE_INSERT',1 / CASE WHEN :'future_id'::bigint>0 THEN 1 ELSE 0 END;
ROLLBACK;
SQL
cat evidence/chapter011/future.txt
~~~

Expect DEPLOY_READ_BEFORE_SET|42501|1 and c011_deploy|c011_deploy after commit; FUTURE_READ|1, FUTURE_INSERT|1. Future relation and sequence should be owned by c011_owner. SET LOCAL ROLE expires with the transaction.

## 6. Demonstrate creator drift and repair

Here lab_admin, not the restricted deployment login, deliberately creates a table under a different creator. Transferring its ownership to c011_owner afterward does not automatically apply the owner's default ACLs. No change is made to a production database.

~~~bash
capture011 drift.txt session011 db-admin <<'SQL'
BEGIN;
CREATE TABLE c011_data.creator_drift(id int PRIMARY KEY);
ALTER TABLE c011_data.creator_drift OWNER TO c011_owner;
INSERT INTO c011_data.creator_drift VALUES (1);
SELECT 'DRIFT',1 / CASE WHEN NOT has_table_privilege('c011_runtime',
  'c011_data.creator_drift','SELECT') THEN 1 ELSE 0 END;
COMMIT;
SQL
cat evidence/chapter011/drift.txt
capture011 drift-denied.txt session011 runtime <<'SQL'
\set ON_ERROR_ROLLBACK off
BEGIN;
SAVEPOINT forbidden;
\set ON_ERROR_STOP off
SELECT id FROM c011_data.creator_drift;
\set observed_state :SQLSTATE
\set ON_ERROR_STOP on
ROLLBACK TO SAVEPOINT forbidden;
RELEASE SAVEPOINT forbidden;
SELECT 'DRIFT_READ', :'observed_state', 1 / CASE WHEN :'observed_state'='42501' THEN 1 ELSE 0 END;
ROLLBACK;
SQL
cat evidence/chapter011/drift-denied.txt
capture011 drift-repair.txt session011 deploy <<'SQL'
BEGIN;
SET LOCAL ROLE c011_owner;
GRANT SELECT ON c011_data.creator_drift TO c011_reader;
GRANT INSERT,UPDATE ON c011_data.creator_drift TO c011_writer;
COMMIT;
SELECT session_user,current_user;
SQL
capture011 drift-restored.txt session011 runtime <<'SQL'
SELECT 'DRIFT_RESTORED',1 / CASE WHEN count(*)=1 THEN 1 ELSE 0 END
FROM c011_data.creator_drift WHERE id=1;
SQL
cat evidence/chapter011/drift-restored.txt
~~~

A DRIFT|1 receipt, DRIFT_READ|42501|1 and DRIFT_RESTORED|1 show three independent facts: effective access was missing, the actual login was denied, and explicit grants fixed it. The correct future creation procedure remains SET LOCAL ROLE c011_owner before DDL.

## 7. Test ordered membership revocation and restoration

Revoke only the original writer membership; keep CONNECT explicit to isolate authorization from authentication. Use a fresh connection for the denied probe. Require exactly the original grantor and all membership options before making a change.

~~~bash
capture011 revoke.txt session011 db-admin <<'SQL'
BEGIN;
SELECT 1 / CASE WHEN (SELECT count(*) FROM pg_auth_members
  WHERE roleid='c011_writer'::regrole AND member='c011_runtime'::regrole)=1
  AND EXISTS (SELECT FROM pg_auth_members WHERE roleid='c011_writer'::regrole
    AND member='c011_runtime'::regrole AND grantor='lab_admin'::regrole
    AND inherit_option AND NOT set_option AND NOT admin_option)
  THEN 1 ELSE 0 END AS edge_guard \gset
REVOKE c011_writer FROM c011_runtime;
COMMIT;
SELECT 'REVOKED',1 / CASE WHEN NOT pg_has_role('c011_runtime','c011_writer','MEMBER')
  AND NOT pg_has_role('c011_runtime','c011_reader','MEMBER') THEN 1 ELSE 0 END;
SQL
cat evidence/chapter011/revoke.txt
capture011 revoked-denied.txt session011 runtime <<'SQL'
\set ON_ERROR_ROLLBACK off
BEGIN;
SAVEPOINT forbidden;
\set ON_ERROR_STOP off
SELECT id FROM c011_data.jobs LIMIT 1;
\set observed_state :SQLSTATE
\set ON_ERROR_STOP on
ROLLBACK TO SAVEPOINT forbidden;
RELEASE SAVEPOINT forbidden;
SELECT 'REVOKED_READ', :'observed_state', 1 / CASE WHEN :'observed_state'='42501' THEN 1 ELSE 0 END;
ROLLBACK;
SQL
cat evidence/chapter011/revoked-denied.txt
~~~

Expect REVOKED|1 and REVOKED_READ|42501|1. If the actual login cannot connect, that is not a successful privilege-revocation test.

~~~bash
capture011 restore.txt session011 db-admin <<'SQL'
BEGIN;
SELECT 1 / CASE WHEN NOT EXISTS (SELECT FROM pg_auth_members
  WHERE roleid='c011_writer'::regrole AND member='c011_runtime'::regrole)
  AND NOT pg_has_role('c011_runtime','c011_writer','MEMBER')
  THEN 1 ELSE 0 END AS restore_guard \gset
GRANT c011_writer TO c011_runtime WITH INHERIT TRUE, SET FALSE, ADMIN FALSE;
COMMIT;
SELECT 'RESTORED',1 / CASE WHEN pg_has_role('c011_runtime','c011_writer','USAGE')
  AND NOT pg_has_role('c011_runtime','c011_writer','SET') THEN 1 ELSE 0 END;
SQL
cat evidence/chapter011/restore.txt
capture011 runtime-restored.txt session011 runtime <<'SQL'
\i postgresql/scripts/011-runtime-acceptance.sql
SQL
cat evidence/chapter011/runtime-restored.txt
capture011 inventory-after.txt session011 db-observer <<'SQL'
\i postgresql/scripts/011-role-access-inspection.sql
SQL
cat evidence/chapter011/inventory-after.txt
~~~

Repeat all positive and negative acceptance checks, review final memberships, ownership, default ACLs and expected future/drift objects. No extra runtime privilege or owner membership is acceptable.

## 8. Dependency-aware cleanup (destructive; isolated fixture only)

Review all evidence, close any remaining c011_db connections, and ensure no concurrent lab activity. The helper for cleanup authenticates in ops_lab and verifies the exact recorded six OIDs. First inspect shared dependencies and active sessions. The preflight is not a production role-retirement procedure.

~~~bash
capture011 cleanup-inventory.txt session011 cleanup <<'SQL'
SELECT pid,usename,application_name,state FROM pg_stat_activity
WHERE datname='c011_db' ORDER BY pid LIMIT 50;
SELECT roleid::regrole,member::regrole,grantor::regrole,inherit_option,set_option,admin_option,
       count(*) OVER () AS matching_edges
FROM pg_auth_members WHERE roleid IN ('c011_owner'::regrole,'c011_reader'::regrole,
  'c011_writer'::regrole,'c011_runtime'::regrole,'c011_deploy'::regrole)
 OR member IN ('c011_owner'::regrole,'c011_reader'::regrole,
  'c011_writer'::regrole,'c011_runtime'::regrole,'c011_deploy'::regrole)
 OR grantor IN ('c011_owner'::regrole,'c011_reader'::regrole,
  'c011_writer'::regrole,'c011_runtime'::regrole,'c011_deploy'::regrole)
ORDER BY roleid,member,grantor LIMIT 50;
SELECT d.dbid,d.classid::regclass,d.objid,d.deptype,pg_get_userbyid(d.refobjid),
       count(*) OVER () AS matching_dependencies
FROM pg_shdepend d WHERE d.refclassid='pg_authid'::regclass AND d.refobjid IN
  ('c011_owner'::regrole,'c011_reader'::regrole,'c011_writer'::regrole,
   'c011_runtime'::regrole,'c011_deploy'::regrole)
ORDER BY d.dbid,d.classid,d.objid,d.refobjid LIMIT 100;
SQL
cat evidence/chapter011/cleanup-inventory.txt
~~~

Review dependencies; no unrelated database, tablespace, or object grants/ownership are allowed. The next guard rejects membership edges besides the original three and any role dependency outside the target database, except the target database's own shared ownership/ACL entries. If unexpected dependencies are found, stop and investigate. Never use FORCE, CASCADE or DROP OWNED to bypass failure.

~~~bash
receipt=$(cat evidence/chapter011/identities.txt)
db_oid=${receipt%%|*}
read -r -p "Type DROP c011_db $db_oid to approve fixture removal: " confirm </dev/tty
[[ "$confirm" == "DROP c011_db $db_oid" ]] || { echo "STOP: cleanup not approved"; exit 1; }
capture011 cleanup.txt session011 cleanup <<'SQL'
SELECT 1 / CASE WHEN NOT EXISTS (SELECT FROM pg_stat_activity WHERE datname='c011_db')
  AND (SELECT count(*) FROM pg_auth_members WHERE roleid IN
      ('c011_owner'::regrole,'c011_reader'::regrole,'c011_writer'::regrole,
       'c011_runtime'::regrole,'c011_deploy'::regrole)
    OR member IN ('c011_owner'::regrole,'c011_reader'::regrole,'c011_writer'::regrole,
       'c011_runtime'::regrole,'c011_deploy'::regrole)
    OR grantor IN ('c011_owner'::regrole,'c011_reader'::regrole,'c011_writer'::regrole,
       'c011_runtime'::regrole,'c011_deploy'::regrole))=3
  AND (SELECT count(*) FROM pg_auth_members WHERE grantor='lab_admin'::regrole AND NOT admin_option
    AND ((roleid='c011_reader'::regrole AND member='c011_writer'::regrole AND inherit_option AND NOT set_option)
      OR (roleid='c011_writer'::regrole AND member='c011_runtime'::regrole AND inherit_option AND NOT set_option)
      OR (roleid='c011_owner'::regrole AND member='c011_deploy'::regrole AND NOT inherit_option AND set_option)))=3
  AND NOT EXISTS (
    SELECT FROM pg_shdepend d
    WHERE d.refclassid='pg_authid'::regclass AND d.refobjid IN
      ('c011_owner'::regrole,'c011_reader'::regrole,'c011_writer'::regrole,
       'c011_runtime'::regrole,'c011_deploy'::regrole)
    AND NOT (d.dbid=:'receipt_db'::oid OR
      (d.dbid=0 AND d.classid='pg_database'::regclass AND d.objid=:'receipt_db'::oid)))
  THEN 1 ELSE 0 END AS cleanup_guard \gset
DROP DATABASE c011_db;
BEGIN;
DROP ROLE c011_runtime,c011_deploy,c011_writer,c011_reader,c011_owner;
COMMIT;
SELECT 'CLEANUP',1 / CASE WHEN NOT EXISTS (SELECT FROM pg_database WHERE datname='c011_db')
  AND NOT EXISTS (SELECT FROM pg_roles WHERE rolname IN
    ('c011_owner','c011_reader','c011_writer','c011_runtime','c011_deploy'))
  THEN 1 ELSE 0 END;
SQL
cat evidence/chapter011/cleanup.txt
~~~

Expect CLEANUP|1 and exit 0. DROP DATABASE is not transactional with DROP ROLE; no concurrent session/role changes are allowed. On partial failure, stop with evidence, reconcile the remaining original OIDs manually and do not rerun cleanup against a missing/recreated database. Preserve the receipt and status files.

## Acceptance checklist

- [ ] Correct target and exact object identities recorded.
- [ ] Exact role attributes, membership edges, owner, default ACLs and effective accesses verified.
- [ ] Real runtime and deploy authentication performed with separately scoped lab passwords.
- [ ] Positive read/insert/update and all ten SQLSTATE 42501 negative tests passed before and after restoration.
- [ ] Future-object defaults, creator drift and repair demonstrated.
- [ ] Revocation denied the original reader path on a fresh connection; restoration retested.
- [ ] All statuses zero, expected errors individually classified; no unexpected failures or output.
- [ ] Dependency review and explicit cleanup confirmation; fixture database and roles removed.

This exercise does not certify production authentication/TLS, RLS, SECURITY DEFINER functions, credential rotation or other databases. Until real PostgreSQL evidence exists, the lab remains pending, regardless of static review.

**Next:** [Chapter 012 — pg_hba.conf, Authentication and Connection Diagnosis](../chapters/012-pg-hba-conf-authentication-and-connection-diagnosis.md).

[Return to Chapter 011](../chapters/011-roles-ownership-membership-and-least-privilege.md) · [Course index](../README.md)
