# Chapter 055 — Security Hardening and Access Control Acceptance Lab

**PostgreSQL 18 · Disposable integration environment** · [Partial PostgreSQL 18.7 results and remaining checks](../REVIEW-051-060.md)

## 1. Establish a single target

Use [Chapter 055](../chapters/055-postgresql-security-hardening-and-access-control-acceptance-lab.md) for the acceptance rubric. Practice with [051](051-postgresql-security-architecture-roles-and-privilege-boundaries-lab.md), [052](052-postgresql-authentication-pg-hba-conf-and-tls-security-lab.md), [053](053-postgresql-row-level-security-and-secure-application-access-lab.md), [054](054-postgresql-auditing-logging-and-security-monitoring-lab.md) first. The rollback-only fixtures disappear, and the TLS exercise uses its own endpoint. Do not commit those fixtures or combine unrelated receipts to claim acceptance.

Use an independently provisioned, persistent disposable integration fixture for the duration of this run. This exercise assesses an existing configuration. If a prerequisite is absent, record the gap and leave acceptance pending.

| Profile | Required baseline |
|---|---|
| Target | Isolated PostgreSQL 18 primary, database ch055_lab, standard public schema, separate owner and administrator. Record the approved endpoint, system identifier, run ID, build, change window and delivery deadline before testing. |
| Connections | Direct libpq service ch055_admin with explicit host, port, database, inspection administrator, trusted CA, sslmode=verify-full and gssencmode=disable. Use private password files. Verify pg_control_system and pg_hba_file_rules access. Keep an independent recovery session. |
| Runtime identities | Four distinct authenticated logins named ch055_a_reader, ch055_a_writer, ch055_b_reader and ch055_b_writer. Use SCRAM and corresponding verified TLS services. Map both A logins to 101 and both B logins to 202 using the protected lookup pattern from Chapter 053. |
| Data | Ordinary table ch055.orders with tenant_id, id and note, composite key (tenant_id,id), enabled and forced RLS, separate NOLOGIN owner, one distinct synthetic row per tenant with id 1. Reserve id 2 for writes. |
| Permissions | Readers have table SELECT. Writers also have INSERT, UPDATE and DELETE. Require CONNECT and schema USAGE. Use dedicated NOLOGIN groups. The strict profile excludes ownership anywhere in this disposable cluster, administrative attributes, ADMIN OPTION, predefined roles, other login memberships and CREATE in public, ch055 or the database for each runtime identity and its membership paths. |
| Operations | Back up configuration, included HBA files and TLS material securely. Confirm rollback access, monitoring and replication probes, central audit access and a test alert route. |

**Mapping for two logins per tenant.** Keep db_role as the primary key of the protected mapping. Use tenant_id integer NOT NULL without the single-column UNIQUE constraint in the Chapter 053 fixture. The reader and writer for tenant A both map to 101, and both B logins map to 202. Keep the composite orders key unchanged. Verify the mapping as its owner and test each login independently.

## 2. Capture baseline and metadata

Run in Bash from the repository root with a trusted psql 18 client and private evidence directory. Set EXPECTED_SYSTEM_ID from approved inventory and RUN_ID to a unique run reference. Verify endpoint and database independently because physical replicas and clones can share a system identifier. Use an empty directory for each run.

~~~bash
set -eu
umask 077
: "${EXPECTED_SYSTEM_ID:?required}" "${RUN_ID:?required}" "${EVIDENCE_DIR:?required}"
mkdir -m 700 -- "$EVIDENCE_DIR"
psql -X -w -v ON_ERROR_STOP=1 -d 'service=ch055_admin' -f postgresql/labs/sql/055-inspect.sql > "$EVIDENCE_DIR/baseline.txt"
psql -X -w -v ON_ERROR_STOP=1 -v expected_system_id="$EXPECTED_SYSTEM_ID" -d 'service=ch055_admin' -f postgresql/labs/sql/055-assertions.sql > "$EVIDENCE_DIR/metadata.txt"
~~~

Review the [inventory](sql/055-inspect.sql) privately. HBA error details and policy text may contain sensitive values. Check host firewall, DNS, listeners, approved CIDRs and include order separately. The [assertions](sql/055-assertions.sql) require exact role and table presence, inspect direct and indirect memberships conservatively and check a candidate hostssl SCRAM rule. A matching candidate anywhere in the file cannot establish the effective first match. Require zero exit status and a metadata-only result. Stop on any error. An administrator TLS row describes only that session.

**Table owner regression check.** In a separate disposable fixture, assign orders to a synthetic LOGIN owner with no password and no permitted connection path. The metadata check must reject that owner even when all four runtime logins have the expected privileges. Repeat with a separate NOLOGIN owner and check that the clean baseline passes. Review membership and role-switching paths independently. NOLOGIN alone does not prevent another role from assuming the owner role.

**Column privilege regression check.** In a disposable copy, have the owner grant a reader REFERENCES on just one orders column. Repeat the assertions and require rejection. Revoke the test grant and rerun the checks. A table-level privilege test alone misses a column-only grant. The check uses has_any_column_privilege to cover both scopes.

**Delegation regression check.** In a fresh disposable copy with table SELECT and no explicit column ACL, grant the reader SELECT on one column WITH GRANT OPTION. Ordinary reads should still work. Require the metadata check to reject the ability to delegate. Revoke the test column grant and confirm the original metadata result before continuing.

## 3. Perform the live checks

Use the same run and target throughout. Record UTC timestamps, identity, source, expected and actual results, SQLSTATE or row count, and a sanitized evidence reference per check. Use separate transactions for denied actions and roll them back after errors.

1. **Identity.** Authenticate independently as each login. Record session_user, current_user and pg_backend_pid(). Require own-row SELECT. Readers must receive 42501 on otherwise valid own-row writes. Writers must insert, update and delete their own test row. Verify denied CREATE and DROP against disposable fixtures, protected mapping access and policy changes. Inspect default ACLs and test a new table created as the real migration owner within a rollback-only transaction using privilege checks. Review all group paths and definer functions.
2. **Connection.** Repeat verified TLS connections with require_auth=scram-sha-256 and inspect pg_stat_ssl on those connections. Use a wrong host name pinned to the same address and an unrelated CA separately. Require certificate errors. Test plaintext only with a disposable test identity on an isolated path. Verify the expected rejection before credentials are sent. Correlate a disallowed source with the intended firewall or HBA denial. An unexplained timeout is inconclusive. Verify replication and monitoring on fresh connections.
3. **Isolation.** From both readers and writers, require exactly the expected tenant, id and note. As each writer, target the other tenant with UPDATE and DELETE and require zero affected rows. Try a foreign INSERT with an unused key and reassignment of an own test row. Require 42501 for each. Check that an additional unmapped test login with equivalent table grants sees nothing and cannot insert. Repeat A, B, A through the real pool before and after a denied write and rollback. Check login identity, backend reuse within each login pool and original rows.
4. **Audit.** Correlate a controlled failed login, transactional GRANT and REVOKE, and synthetic DDL with server and central records. Check transaction outcomes separately. Measure delivery against the agreed deadline. Replay approved and unapproved cases into a test rule, verify responder routing, retrieval, retention, access restrictions and integrity. Require pgAudit records if mandated.
5. **Operations.** Rehearse a reversible lab change with a known baseline and a tested recovery path. Restore the captured configuration and grants, use the required reload or restart and review diagnostics. Reconnect and repeat affected positive and negative checks, including monitoring and replication. Compare fresh inventory with baseline and verify removal of temporary objects. Preserve sanitized evidence, contacts, outstanding risks and retest dates before disposing of the environment.

## 4. Record the decision

Create the [worksheet](../scripts/055-security-review.py) once in the new directory. Keep its identifiers as strings. Populate the reviewer, owner, status and evidence reference for each item. Use pending, fail, exception or pass. Set risks to clear only after review confirms no open exceptions or unresolved high or critical exposures.

~~~bash
set -C
python3 postgresql/scripts/055-security-review.py --template > "$EVIDENCE_DIR/worksheet.json"
~~~

After review, run the completeness check and the independent offline tests.

~~~bash
python3 postgresql/scripts/055-security-review.py --system-id "$EXPECTED_SYSTEM_ID" --run "$RUN_ID" "$EVIDENCE_DIR/worksheet.json"
python3 -m unittest discover -s postgresql/tests -p test_055_security.py
~~~

The checker rejects missing items, duplicate keys, mismatched identifiers and incomplete results. It cannot inspect the referenced records or authenticate a reviewer. A reviewer must reconcile the source evidence with the target and run, score all five categories and sign the decision. Leave the score pending while evidence is missing. A lab result grants no production authorization.

[Return to Chapter 055](../chapters/055-postgresql-security-hardening-and-access-control-acceptance-lab.md) · [Course index](../README.md)
