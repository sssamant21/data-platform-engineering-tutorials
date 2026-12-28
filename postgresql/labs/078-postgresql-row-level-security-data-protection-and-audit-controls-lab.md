# Chapter 078 — Row-Level Security, Data Protection and Audit Controls Lab

**PostgreSQL 18 · Disposable cluster only · [Partial PostgreSQL 18.7 evidence](../REVIEW-071-080.md)**

## 1. Prepare the environment

Provision a fresh, administrator-owned ch078_lab database on a dedicated private PostgreSQL 18 cluster. Use synthetic data and restrict authentication before creating cluster-wide logins. Configure direct TLS-verified psql services lab078_admin, ch078_tenant_a and ch078_tenant_b targeting this database. Each tenant service must authenticate as its namesake. Verify the cluster system identifier, server IP and port independently and set LAB_ID, LAB_IP and LAB_PORT. Keep credentials outside the scripts and evidence.

Set up an isolated log receiver. Agree on the permitted event types, retention, redaction and evidence owner. Capture connection and permission error events with UTC, database, authenticated role, backend PID and session identifier. Review parameter and statement logging separately because SQL literals can still appear even with parameter logging disabled.

## 2. Create and inspect the fixture

From the postgresql directory use a dedicated lab superuser for the [fixture](sql/078-rls-fixture.sql) and [inspection](sql/078-rls-and-audit-inspect.sql).

~~~bash
set -eu
psql -X "service=lab078_admin" -v expected_id="${LAB_ID:?}" -v confirm=disposable078 \
  -f labs/sql/078-rls-fixture.sql
psql -X "service=lab078_admin" -f labs/sql/078-rls-and-audit-inspect.sql
~~~

The fixture refuses existing names and commits setup only after checking the NOLOGIN owner under SET LOCAL ROLE. Before FORCE expect two visible rows with RLS inactive for the owner. After FORCE expect zero with RLS active. The administrator can still verify one seed per tenant. Neither tenant may own the table, inherit the owner, bypass RLS or switch into the other tenant. Require broad_rights, can_reference and secret_access to be false and permitted_read to be true for each tenant. Inspect memberships as in [Chapter 076](076-postgresql-security-architecture-roles-and-privileges-lab.md). Confirm all four policies, both enforcement flags and the effective column grants.

Use temporary credentials or certificate mappings as described in [Chapter 077](077-postgresql-authentication-pg-hba-conf-tls-and-connection-security-lab.md). The fixture stores no passwords.

## 3. Exercise both tenant logins

Run the [session tests](sql/078-tenant-tests.sql) in fresh psql processes. Capture output and error streams securely.

~~~bash
set -eu
for login in ch078_tenant_a ch078_tenant_b
do
  psql -X "service=$login" -v login="$login" -v expected_ip="${LAB_IP:?}" \
    -v expected_port="${LAB_PORT:?}" -f labs/sql/078-tenant-tests.sql
done
~~~

Check the identity column grants separately. Both tenants may read id but must lack INSERT and UPDATE on that column. A successful insert using a generated identity does not establish that these grants are absent.

Require each login's completion message and zero exit. The script checks one correct seed, inserts a unique own-row probe, updates and deletes it once each, and requires zero rows affected for UPDATE and DELETE targeting the other tenant. Cross-tenant INSERT, reassignment of a visible row and the private column query must each yield 42501. The column query uses LIMIT 0 to avoid returning values even if grants drift. Check the error reasons too. The first two should identify a row security violation and the third a permission denial. An unrelated error is a failed test.

The script uses savepoints for expected failures and rolls back the transaction. Identity values can still advance. Repeat admin inspection to confirm both original seeds remain. Do not use rolled-back writes as proof of durable audit history.

## 4. Verify delivery and identity reuse

Match the emitted probe UUID, UTC window, session identity and PID to records at the receiver. Verify allowed activity with the approved audit source, permission errors in server logs and final rollback in the client transcript. Record actual row counts outside statement logs. Check that retained records exclude secrets and private field values. A local configuration query alone cannot prove delivery.

For optional pgAudit coverage use a PostgreSQL 18-compatible build, include pgaudit in shared_preload_libraries through the lab configuration manager and restart under the lab runbook. Install the extension in the test database before enabling the required audit classes. Check the effective configuration, repeat the tests and verify the intended events downstream. If unavailable, keep that gate NOT VERIFIED. If service policy requires pgAudit, missing coverage blocks acceptance.

For a pooler repeat A, B, A through the actual application path, including an aborted transaction and connection reuse. Record session_user and current_user and require only the correct seed after each handoff. A shared effective login requires its own trusted mapping and different test design. Direct sessions alone cannot verify a pool.

## 5. Close the drill

Complete the [scorecard](acceptance/078-rls-audit-scorecard.csv) with redacted evidence, scope and owner. Mark skipped controls NOT VERIFIED. Preserve failures before retesting. Retire the entire disposable cluster and revoke temporary access. Dropping only the database leaves cluster-wide logins behind.

[Return to Chapter 078](../chapters/078-postgresql-row-level-security-data-protection-and-audit-controls.md) · [Course index](../README.md)
