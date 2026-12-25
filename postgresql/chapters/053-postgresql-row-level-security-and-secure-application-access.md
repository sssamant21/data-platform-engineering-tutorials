# Chapter 053 — PostgreSQL Row-Level Security and Secure Application Access

**Track:** PostgreSQL DBRE/SRE · **Baseline:** PostgreSQL 18 · **Status:** [Partial PostgreSQL 18.7 results and remaining checks](../REVIEW-051-060.md)

## 1. Mission

Design, implement, test and operate Row-Level Security (RLS) for a shared-table, multi-tenant PostgreSQL application. Demonstrate that authenticated application identities can only read and modify rows permitted by policy, even when SQL statements omit tenant filters. This chapter follows [Chapter 052 — Authentication and TLS](052-postgresql-authentication-pg-hba-conf-and-tls-security.md).

## 2. Security boundaries

A shared orders table contains two rows with order ID 1. One belongs to tenant 101 and the other to tenant 202. Even when an application forgets the tenant filter, each login should see exactly its own order. Keep explicit tenant predicates in application queries for clarity and test joins on both tenant ID and business key.

Authentication establishes the session identity. Table grants determine which commands may run. Row-level security (RLS) then filters rows and checks proposed values. Keep parameterized queries, auditing and application authorization in place.

When RLS is enabled on a table and no applicable policy grants access, normal users are denied access to its rows (default deny). A role still needs appropriate table privileges before RLS is evaluated.

## 3. Policy semantics

Create the lookup and restrict its execution in Section 6 before creating this policy. Run both excerpts within the role and transaction boundaries of the lab script. In particular, committing CREATE FUNCTION before the PUBLIC revoke can expose the definer function. The complete transaction appears in the lab.

```sql
ALTER TABLE ch053.orders ENABLE ROW LEVEL SECURITY;
ALTER TABLE ch053.orders FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON ch053.orders
FOR ALL TO ch053_tenant_a, ch053_tenant_b, ch053_unmapped
USING (tenant_id = ch053.current_tenant_id())
WITH CHECK (tenant_id = ch053.current_tenant_id());
```

| Operation | Condition | Expected outcome |
|---|---|---|
| SELECT another tenant’s order | Existing row fails USING | Row hidden |
| UPDATE or DELETE another tenant’s order | Existing row fails USING | Zero affected rows for ordinary filtered statements |
| INSERT with another tenant’s ID | Proposed row fails WITH CHECK | Statement rejected with SQLSTATE 42501 |
| Move an owned row to another tenant | Existing row passes USING but replacement fails WITH CHECK | Statement rejected and original row preserved |
| Unmapped identity | Lookup returns null | No visible rows and inserts rejected |

An expression must return true to allow a row. False and null both fail. For ALL and UPDATE policies, an omitted WITH CHECK uses the USING expression. Explicit clauses make the intended boundary easier to review. UPDATE can also require SELECT access and applicable SELECT policies when reading existing values.

Applicable permissive policies combine with OR. Restrictive policies combine with AND and still require at least one permissive policy to allow the operation. Check inherited roles and PUBLIC when reviewing every policy. An added permissive policy can expand visibility even if the original policy is unchanged.

## 4. Who can bypass RLS?

Superusers and roles with `BYPASSRLS` bypass RLS. Table owners normally bypass RLS unless `ALTER TABLE ... FORCE ROW LEVEL SECURITY` is used; owners retain powerful DDL rights and can change policies. Roles that inherit owner privileges can also undermine intended boundaries.

Use separate NOLOGIN table owner, migration identity and low-privilege application login roles. Ensure the application login is not an owner, superuser or BYPASSRLS role. `FORCE ROW LEVEL SECURITY` is defense in depth for owner queries, not a protection against a malicious owner able to alter the table.

RLS does not govern TRUNCATE or REFERENCES. Keep both away from runtime roles. Unique and foreign key checks can reveal that a hidden key exists. Where IDs are tenant-local, use a composite key such as (tenant_id, id) and include tenant_id in corresponding foreign keys. Review globally unique business rules separately.

## 5. Tenant identity patterns

| Pattern | Benefits | Risks |
|---|---|---|
| Dedicated DB role per tenant | Tenant identity tied to authenticated DB role | Role lifecycle and connection pool complexity |
| Shared app role + tenant session setting | Operationally simple | Session context is client-writable; SQL injection can switch tenants |
| Trusted gateway / SECURITY DEFINER API | Centralizes authorization | Requires careful function ownership, pinned search_path and argument validation |
| Database-per-tenant | Stronger operational separation | Higher administration overhead |

For untrusted clients, prefer a database-verifiable identity or a trusted service boundary that prevents arbitrary SQL and independently authorizes tenant claims. The lab uses **dedicated tenant login roles** and a fixed role-to-tenant mapping in the policy, avoiding user-controlled tenant context as the sole boundary.

## 6. Protected role mapping

The [provisioning script](../labs/sql/053-provision.sql) creates a private mapping with one row per login. A direct policy subquery would require callers to read the mapping. Instead, a narrow SECURITY DEFINER function returns only the caller’s tenant ID. It takes no tenant argument.

```sql
-- Excerpt created under the dedicated NOLOGIN lookup role in one transaction.
CREATE FUNCTION ch053.current_tenant_id() RETURNS integer
LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $lookup$
  SELECT m.tenant_id FROM ch053.tenant_mapping AS m
  WHERE m.db_role = session_user
$lookup$;
REVOKE ALL ON FUNCTION ch053.current_tenant_id() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION ch053.current_tenant_id()
  TO ch053_owner, ch053_tenant_a, ch053_tenant_b, ch053_unmapped;
```

Inside the function, current_user is the function owner. The lookup uses session_user to identify the database login. The owner has SELECT on the mapping, no mapping write privileges and no standing CREATE grant on the application schema. The function qualifies the table name, searches trusted namespaces first and puts pg_temp last. Create it and restrict execution within one transaction.

The example uses fixed login names. A renamed role can lose its association, while reusing a dropped role’s name can attach an obsolete mapping to a new identity. Review mapping creation and retirement with the role lifecycle. The lab’s unique tenant_id constraint models a single login per tenant. For multiple logins, allow several protected mappings to the same tenant and keep the login key unique.

## 7. Application and connection pools

A pool that authenticates every backend as one shared service role presents the same session_user for every tenant. SET ROLE changes current_user while leaving session_user unchanged. This policy requires dedicated server login identities, including when clients connect through a pooler. Separate pools by authenticated backend identity and verify the mapping on checkout.

Never treat a client-writable setting such as app.tenant_id as the sole authorization source. SET LOCAL limits a setting to a transaction but cannot establish who authorized its value. The lab deliberately supplies a conflicting hint to confirm the policy ignores it.

Test the real application path after changes. Alternate requests for A, B and A again, including a failed transaction and a returned connection. Verify session_user, current_user, the mapped ID and exact visible rows each time. Reject a request if its authorized tenant differs from the database mapping. Record pool mode and backend identity with the test results.

## 8. Monitoring and incident response

Inspect `pg_policies`, `pg_class.relrowsecurity`, `pg_class.relforcerowsecurity`, role attributes and table ACLs. Audit privileged DDL, policy changes and unexpected cross-tenant result counts. A query returning zero rows can mean an RLS restriction, an incorrect role, or simply no data; correlate identity and policies before diagnosing.

| Symptom | Likely cause | Response |
|---|---|---|
| All rows invisible | No applicable permissive policy | Inspect pg_policies and effective role |
| INSERT rejected | WITH CHECK fails | Verify tenant assignment and role mapping |
| UPDATE unexpectedly blocked | USING or WITH CHECK fails | Evaluate old and new row constraints |
| Tenant data leak | Owner/BYPASSRLS or permissive OR policy | Stop exposure; inspect effective identity and policies |
| Mapping function permission denied | EXECUTE grant or definer privilege | Check function owner, search_path and ACL |
| Cross-tenant results after pooling | Session identity/context reuse | Isolate sessions and correct pooler lifecycle |

## 9. Production deployment runbook

1. Inventory application roles, tenant model, existing data quality, tables and migrations.
2. Backfill and validate tenant IDs; reject NULL/unknown ownership before enabling policies.
3. Deploy tested policies and role mappings in staging with negative tests. Use one transaction for policy and access changes where appropriate to avoid an exposure window.
4. Enable RLS in an approved window, confirm application query and DML paths, and monitor errors.
5. Use independent tests for two or more tenants, including SELECT/INSERT/UPDATE/DELETE and joins.
6. Verify no runtime role has owner/BYPASSRLS/SUPERUSER privilege.
7. For rollback, prefer reverting faulty policy definitions while maintaining isolation. **Do not simply disable RLS in production to restore functionality.**

## 10. Hands-on lab and acceptance

The [Chapter 053 lab](../labs/053-postgresql-row-level-security-and-secure-application-access-lab.md) uses a rollback-only transaction on the reserved Chapter 004 primary. It checks two mapped identities, an unmapped identity, a forced owner and both original rows. Separate login and application pool tests remain necessary.

**Acceptance:** tenant A cannot read, insert, update or delete tenant B rows; policy violations are rejected; application roles cannot change mapping or bypass RLS; pooled context risks are documented.

## Official references

- [Row security policies](https://www.postgresql.org/docs/18/ddl-rowsecurity.html)
- [CREATE POLICY](https://www.postgresql.org/docs/18/sql-createpolicy.html)
- [Security definer functions](https://www.postgresql.org/docs/18/sql-createfunction.html)
- [Session authorization](https://www.postgresql.org/docs/18/sql-set-session-authorization.html)
- [SET ROLE](https://www.postgresql.org/docs/18/sql-set-role.html)
- [Privilege and row security functions](https://www.postgresql.org/docs/18/functions-info.html)
- [Role attributes](https://www.postgresql.org/docs/18/role-attributes.html)

### Additional primary sources

- [PostgreSQL 18 · pg_policies](https://www.postgresql.org/docs/18/view-pg-policies.html)

[Previous · 052](052-postgresql-authentication-pg-hba-conf-and-tls-security.md) · [Course index](../README.md) · [Lab 053](../labs/053-postgresql-row-level-security-and-secure-application-access-lab.md) · [Next · 054 — PostgreSQL Auditing, Logging and Security Monitoring](054-postgresql-auditing-logging-and-security-monitoring.md)
