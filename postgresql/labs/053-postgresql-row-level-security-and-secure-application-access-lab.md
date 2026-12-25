# Chapter 053 — Row-Level Security and Secure Application Access Lab

**PostgreSQL 18** · [Partial PostgreSQL 18.7 results and remaining checks](../REVIEW-051-060.md)

Can two tenants safely use order number 1? The [chapter](../chapters/053-postgresql-row-level-security-and-secure-application-access.md) explains how the composite key permits both orders and how row-level security (RLS) determines which one each tenant can access.

## 1. Prepare the lab

Use the reserved disposable Chapter 004 Linux primary as its non-root operating system owner. Keep PG_LAB_ROOT exported and the private credentials file in place. Use Python 3.11+ and psql 18. The runner requires lab_admin superuser access to ops_lab at 127.0.0.1 on port 55432. Never use a shared or production cluster. Reserve the ch053 schema and all role names starting with ch053_ exclusively for this run.

Run the offline runner tests from the repository root. They simulate process output and database checks.

~~~bash
python3 -m unittest discover -s postgresql/tests -p test_053_rls.py
~~~

Run the [live lab](../scripts/053-rls-lab.py) from the same directory only after confirming the disposable environment.

~~~bash
python3 postgresql/scripts/053-rls-lab.py --reserved-disposable-lab
~~~

## 2. Follow the transaction

[Provisioning](sql/053-provision.sql) checks the server, data directory, start time and name availability. It creates five roles inside one transaction. The table owner ch053_owner and function owner ch053_lookup cannot log in. The latter receives read access to the private mapping. Its SECURITY DEFINER function uses a fixed search path and a qualified table name. The script revokes public execution and withdraws temporary schema creation rights.

[Verification](sql/053-verify.sql) checks permissions and uses SET LOCAL SESSION AUTHORIZATION to change both session and effective identities. It runs the [same assertions](sql/053-tenant.sql) for both tenants. Keep the SQL files together and run them only through the runner.

## 3. Interpret the results

| Check | Required result |
| --- | --- |
| Tenant A and B | A sees only (101, 1, 'tenant A') and B only (202, 1, 'tenant B'). Each self-join returns one row even after setting a conflicting app.tenant_id. |
| Own writes | Each tenant inserts, updates and deletes order 2. |
| Hidden rows | An update or delete aimed at the other tenant affects zero rows because USING filters the target. |
| Forbidden writes | A foreign insert and reassignment of order 2 each raise SQLSTATE 42501 because WITH CHECK rejects the proposed row. Direct mapping reads also raise 42501. |
| Unmapped login role | The lookup returns NULL, no orders are visible and an insert fails with 42501. |
| Forced owner | RLS is active and no policy grants the owner visibility. The administrator then confirms both original orders are intact. |

## 4. Confirm cleanup

The runner prints a private evidence directory. Inspect checks.out for tenant_isolation, two identity records, unmapped-ok, owner-forced, seeds-intact and rollback-ok. Require an empty checks.err and exit code zero. The runner writes verified.json only after a fresh connection confirms that the schema and all five roles are absent following rollback.

On failure, preserve diagnostics privately, confirm the session has closed and inspect the reserved cluster for leftovers. Stop on a collision. Never drop existing roles or schemas to bypass the checks.

## 5. Validate real connections separately

The three LOGIN roles have no passwords and their creation rolls back. This session simulation cannot exercise authentication or pool routing. Use a separate disposable integration environment with equivalent committed fixtures and managed credentials.

1. Connect independently as A, B and the unmapped identity. Repeat the visibility and write checks in transactions that you roll back.
2. Through the application pool, request A, B, then A again. Record session_user, current_user, pg_backend_pid(), the mapped tenant and visible order on every checkout. Confirm reuse within each login pool. A single shared database login cannot distinguish tenants with this policy.
3. Repeat after a rejected write and rollback. Fail if a request inherits a failed transaction, the wrong identity or another tenant's data. Retain sanitized results and dispose of the integration environment.

Keep live SQL, independent authentication and pool reuse results separate in the validation record.

[Return to Chapter 053](../chapters/053-postgresql-row-level-security-and-secure-application-access.md) · [Course index](../README.md)
