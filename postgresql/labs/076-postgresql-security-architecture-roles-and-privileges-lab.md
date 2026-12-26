# Chapter 076 — Security Architecture, Roles and Privileges Lab

**PostgreSQL 18 · Disposable cluster only · [Partial PostgreSQL 18.7 evidence](../REVIEW-071-080.md)**

## 1. Prepare isolated access

Use a fresh private PostgreSQL 18 cluster with no shared databases or unrelated users. Roles and pg_monitor reach across databases. Restrict network and authentication rules to the lab before enabling logins. Provision an empty ch076_lab database owned by the lab administrator with standard schema defaults and trusted PL/pgSQL. The application owner will own only the app schema and its objects.

Configure direct TLS-verified psql services lab076_admin, ch076_app_login, ch076_analyst_login and ch076_monitor_login. All target ch076_lab. Each login service must authenticate as its own named user. Record the system identifier, server IP and port independently from the lab inventory as LAB_ID, LAB_IP and LAB_PORT. Keep credentials outside Git and logs.

## 2. Provision and inspect

From the postgresql directory use a dedicated lab superuser for the [transactional fixture](sql/076-security-role-fixture.sql) and [inspection](sql/076-security-roles-and-privileges-inspect.sql).

~~~bash
set -eu
psql -X "service=lab076_admin" -v expected_id="${LAB_ID:?}" -v confirm=disposable076 \
  -f labs/sql/076-security-role-fixture.sql
psql -X "service=lab076_admin" -f labs/sql/076-security-roles-and-privileges-inspect.sql
~~~

The fixture refuses existing lab roles or schema. It creates passwordless LOGIN roles. Use an approved certificate mapping or provision temporary secrets through a protected channel before the login tests. Never loosen authentication to make a test pass.

Require control_column_read false for all three logins. Require analyst_column_write false, including any grants limited to particular columns. Verify all three direct memberships have inherit_option true, set_option false and admin_option false. For this fixture, require only the assigned direct membership for each login. Require all three logins to lack administrative attributes, database CREATE and TEMP, CONNECT with grant option, schema CREATE, delegable app schema USAGE and owner membership. The monitor must lack USAGE on app. Check database_create, delegate_connect and app_usage in the inventory. A monitor with schema USAGE alone can still be denied every table read. Inspect the raw database and schema ACLs for PUBLIC, which appears as an empty grantee before the equals sign. Expect only the writer to have USAGE on future_id and neither runtime bundle to have direct privileges on orders_id_seq.

## 3. Verify each actual identity

Run [the test script](sql/076-security-login-tests.sql) using three separate authenticated sessions. Preserve stdout, notices, errors and exit status for each identity.

~~~bash
set -eu
for login in ch076_app_login ch076_analyst_login ch076_monitor_login
do
  psql -X "service=$login" -v expected_login="$login" \
    -v expected_ip="${LAB_IP:?}" -v expected_port="${LAB_PORT:?}" \
    -f labs/sql/076-security-login-tests.sql
done
~~~

| Identity | Required successes | Required denials |
|---|---|---|
| Application | Existing table CRUD, future table read and insert | App DDL, direct identity nextval, other creator table |
| Analyst | Existing and future table reads | Writes, sequence advancement, app DDL and other creator table |
| Monitor | Inherited pg_read_all_stats and activity query | Application data reads, writes and DDL |

Every login must fail to switch into its bundle or grant itself owner membership. Each expected denial must report SQLSTATE 42501. Unexpected success aborts the test. Authentication failure, missing objects and unrelated errors cannot satisfy a denial. The transaction rolls back test rows and DDL. Sequence values already allocated remain consumed, so never assert consecutive IDs.

The administrator-created other_creator table is the control for the two roles with app USAGE. Inspect its owner and grants independently. Monitoring access may expose query text even without table SELECT. Keep all test payloads synthetic.

## 4. Verify revocation and recovery

On the verified disposable admin connection, confirm the analyst reads orders solely via ch076_readonly. As ch076_owner commit the following change.

~~~sql
BEGIN;
SET LOCAL ROLE ch076_owner;
REVOKE SELECT ON app.orders FROM ch076_readonly;
COMMIT;
~~~

In a fresh analyst session run `SELECT count(*) FROM app.orders;` with verbose errors. Require 42501. Confirm future_orders remains readable. If orders is still readable inspect alternate grants, PUBLIC and nested memberships. Restore the baseline in the same verified administrator context even if the assertion failed.

~~~sql
BEGIN;
SET LOCAL ROLE ch076_owner;
GRANT SELECT ON app.orders TO ch076_readonly;
COMMIT;
~~~

Repeat inspection and all three login checks in fresh sessions. Retain failures with their original evidence.

## 5. Score and retire

Complete the [scorecard](acceptance/076-security-access-scorecard.csv) with redacted evidence and owners. Retire the entire isolated cluster through its provisioning workflow and invalidate temporary credentials. Removing only the database leaves cluster-wide roles behind. Mark every unexecuted gate NOT VERIFIED.

[Return to Chapter 076](../chapters/076-postgresql-security-architecture-roles-and-privileges.md) · [Course index](../README.md)
