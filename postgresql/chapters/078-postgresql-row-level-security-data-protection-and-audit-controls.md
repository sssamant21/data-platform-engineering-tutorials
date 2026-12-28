# Chapter 078 — PostgreSQL Row-Level Security, Data Protection and Audit Controls

**Track:** PostgreSQL DBRE/SRE | **Baseline:** PostgreSQL 18 | **Status:** [Partial PostgreSQL 18.7 evidence](../REVIEW-071-080.md)

## 1. Mission

Enforce tenant isolation with PostgreSQL Row-Level Security (RLS), protect sensitive data through layered controls and capture trustworthy audit evidence. Extends [Chapter 076 — Roles and Privileges](076-postgresql-security-architecture-roles-and-privileges.md) and [Chapter 077 — Authentication and TLS](077-postgresql-authentication-pg-hba-conf-tls-and-connection-security.md).

**Security invariant:** a session authenticated as tenant A cannot read, insert, update or delete tenant B's records, even when it holds table-level DML privileges.

## 2. Security boundaries

```text
Client identity + TLS + authentication
              |
          LOGIN role
              |
     database/schema/table GRANT
              |
       RLS policy evaluation
              |
      permitted tenant rows
              |
   audit evidence + retention
```

SQL privileges determine which operations and columns a role can use. RLS then restricts rows. Export queries can be subject to RLS, but copied files, backups, logs and monitoring data require independent controls.

## 3. PostgreSQL RLS mechanics

- `ALTER TABLE ... ENABLE ROW LEVEL SECURITY` activates RLS. With no applicable policy, ordinary users are denied row access by default.
- `USING` controls which existing rows are visible/eligible for SELECT, UPDATE and DELETE.
- `WITH CHECK` controls which new row values may be inserted or produced by UPDATE.
- Policies are command-specific (`SELECT`, `INSERT`, `UPDATE`, `DELETE`, `ALL`) and may target roles.
- Permissive policies are OR-combined; restrictive policies are AND-combined, but at least one applicable permissive policy is required.
- Table owners normally bypass RLS unless `FORCE ROW LEVEL SECURITY` is enabled. Superusers and roles with `BYPASSRLS` bypass it regardless; do not use these as application accounts.
- Referential integrity checks, including primary key, unique and foreign key checks, bypass RLS to preserve database integrity; do not treat RLS as a complete inference-proof isolation boundary.
- `TRUNCATE` and `REFERENCES` are not controlled by row security; deny these privileges to tenant accounts. Check REFERENCES at column level as well. A foreign key constraint can reveal whether a value exists outside the visible rows.

The tenant fixture also excludes TRIGGER, MAINTAIN and permission to grant its DML rights to others. Test those grants explicitly. A successful two-tenant row test alone cannot detect excess maintenance rights.

### What a denial looks like

| Ordinary statement under tenant A | Expected outcome | Reason |
|---|---|---|
| Read or modify an existing B row | Zero visible or affected rows | USING filters the existing row |
| Insert a row labeled B | SQLSTATE 42501 | WITH CHECK rejects the proposed row |
| Change A's visible row to B | SQLSTATE 42501 | The old row passes USING and the new row fails WITH CHECK |
| Select secret_note on an A row | SQLSTATE 42501 | Column privilege is absent |

For this comparison grant the exact columns needed by the first three tests. Otherwise a missing grant can mask a broken policy. Verify a successful operation on an owned row first. UPDATE and DELETE with predicates that read columns also depend on SELECT privileges and policies. Test RETURNING and ON CONFLICT separately when an application uses them because additional policy checks may raise errors.

## 4. Identity binding and tenant isolation

For a simple, robust lab, bind each tenant to a distinct LOGIN role and use `current_user` in the policy. This avoids trusting arbitrary session variables that an untrusted SQL client can set.

```sql
CREATE POLICY tenant_select ON app.tenant_orders
FOR SELECT TO ch078_tenant_a,ch078_tenant_b
USING (tenant_role = current_user);

CREATE POLICY tenant_insert ON app.tenant_orders
FOR INSERT TO ch078_tenant_a,ch078_tenant_b
WITH CHECK (tenant_role = current_user);

CREATE POLICY tenant_update ON app.tenant_orders
FOR UPDATE TO ch078_tenant_a,ch078_tenant_b
USING (tenant_role = current_user)
WITH CHECK (tenant_role = current_user);

CREATE POLICY tenant_delete ON app.tenant_orders
FOR DELETE TO ch078_tenant_a,ch078_tenant_b
USING (tenant_role = current_user);
```

In pooled applications using one shared database role, `current_user` cannot distinguish tenants. A user-settable `current_setting('app.tenant_id')` alone is **not an authentication boundary** when arbitrary SQL execution is possible. Use an independently authenticated identity mapping, tightly controlled transaction-scoped context, carefully reviewed SECURITY DEFINER interface, or distinct database roles. Validate behavior with your pooler and ORM, including transaction reuse and error paths.

The lab assumes stable role names and no membership permitting a switch to another tenant. A role rename can orphan rows and reuse of a retired name can expose historical rows. In a service with identity changes, use a stable tenant key and a protected identity mapping. A session's effective current_user can change under SET ROLE or inside an owner-privileged function. Capture session_user as well and test all authorized role paths.

## 5. Owner and bypass hazards

Never connect tenant applications as the table owner or a `BYPASSRLS` role. Use a separate NOLOGIN owner, `FORCE ROW LEVEL SECURITY` where appropriate, and test the effective privileges of all service accounts. Restrict membership that permits `SET ROLE` into owner or privileged roles. Do not assume a policy protects queries executed by superusers.

FORCE affects ordinary owner queries, but the owner still controls the policies and can change enforcement. Keep that identity outside application reach. In this lab no policy admits the owner, so the forced owner sees zero rows. Setting row_security=off does not confer bypass rights. A query that would be filtered instead raises an error for an ordinary user.

## 6. Data protection beyond RLS

| Data path | Controls |
|---|---|
| Network transit | TLS `verify-full`, restricted endpoints and credential rotation |
| Storage / backups | Disk encryption, managed keys, backup access control and restore tests |
| Sensitive columns | Narrow column grants, views or approved masking/tokenization |
| Application output | Redaction, parameterized queries and least-privilege APIs |
| Monitoring and logs | Avoid secrets/PHI/PII in query text, logs, metrics labels and traces |
| Replication and exports | Dedicated permissions, secure channels and downstream controls |
| Retention/deletion | Documented lifecycle, legal hold and backup retention boundaries |

RLS filters rows, not sensitive columns within allowed rows. Column privileges and security-reviewed views may be needed; evaluate view ownership and `security_invoker` behavior. Use explicit threat modeling for timing/error and unique-key inference channels.

A table-level SELECT grant still allows secret_note even after a column-level revoke. Grant only the allowed columns and review inherited access. For a view, verify the underlying permissions and policies in the actual execution context. A security_invoker view uses the caller's underlying access. A default view can apply its owner's RLS context instead. Scope business uniqueness and foreign keys by tenant when appropriate to limit cross-tenant inference.

## 7. Audit controls

PostgreSQL built-in logs can record connections, disconnections, errors and selected statements. The `pgaudit` extension can provide richer statement/object audit coverage **when installed and configured**; it is not built into every PostgreSQL deployment or managed service.

Recommended audit fields: UTC time, database, session ID, authenticated user, effective user, client address, application name, command/object, result/error and incident correlation ID. Avoid logging parameter values containing sensitive data. Ship logs to a restricted, tamper-resistant destination with access control, retention and alerting. Do not claim built-in logging proves every row read or captures old/new row values; specialized application audit events or reviewed triggers may be required.

Distinguish an attempted statement from a committed change. A filtered UPDATE can finish successfully with zero affected rows. A logged INSERT can later roll back. Correlate application row counts and outcomes with timestamped server events. Failed statements may require PostgreSQL error logs even with pgAudit enabled. Client-supplied application_name is a correlation hint and cannot establish identity.

## 8. Audit and RLS inspection

```sql
SELECT schemaname,tablename,policyname,permissive,roles,cmd,qual,with_check
FROM pg_policies WHERE schemaname='app';

SELECT c.relname,c.relrowsecurity,c.relforcerowsecurity
FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
WHERE n.nspname='app' AND c.relkind IN ('r','p');
```

Use [078 inspection SQL](../labs/sql/078-rls-and-audit-inspect.sql) for additional role and configuration review. Validate access with independent tenant login sessions, not only `SET ROLE`.

## 9. Incident troubleshooting

| Symptom | Potential cause | Investigation |
|---|---|---|
| Tenant sees zero rows | Missing permissive SELECT policy or identity mismatch | `current_user`, grants, `pg_policies` |
| INSERT rejected | `WITH CHECK` fails | Verify row tenant identity |
| UPDATE unexpectedly succeeds | Overly broad permissive policy | Inspect all policies and OR composition |
| Owner sees every row | Owner bypass | Check owner and FORCE RLS |
| Cross-tenant access | Privileged role, pool context leak, broad policy | Stop affected writes, preserve evidence, review sessions |
| Audit gap | Logging/pgaudit not enabled or collector failure | Check settings, extension, retention and delivery |
| Query slowdown | Policy predicates lack supporting indexes | Explain plans under tenant role; index tenant keys |

## 10. Safe rollout

1. Inventory sensitive tables, owners, app roles, pools, query patterns and data flows.
2. Create a threat model, including superuser, owner, shared-role and arbitrary SQL cases.
3. Add tenant-key constraints and appropriate indexes; verify uniqueness rules and FK semantics.
4. Write explicit SELECT/INSERT/UPDATE/DELETE policies; keep owners separate.
5. Test all CRUD and negative scenarios with actual nonprivileged sessions.
6. Stage with representative performance and transaction pooling behavior.
7. Roll out behind approved change control with logs and rollback plan.
8. Audit policy drift after migrations, restores, role changes and upgrades.

## 11. Hands-on lab and acceptance

Use [Chapter 078 lab](../labs/078-postgresql-row-level-security-data-protection-and-audit-controls-lab.md), [fixture SQL](../labs/sql/078-rls-fixture.sql), [inspection SQL](../labs/sql/078-rls-and-audit-inspect.sql) and [acceptance scorecard](../labs/acceptance/078-rls-audit-scorecard.csv).

Run [tenant session checks](../labs/sql/078-tenant-tests.sql) under each login.

**PASS requires:** isolated tenant reads/writes, denied cross-tenant INSERT/UPDATE/DELETE, owner and BYPASSRLS behavior documented, sensitive-column controls verified, audit events delivered and evidence redacted. Full acceptance remains pending.

## References

- <https://www.postgresql.org/docs/18/ddl-rowsecurity.html>
- <https://www.postgresql.org/docs/18/sql-createpolicy.html>
- <https://www.postgresql.org/docs/18/runtime-config-logging.html>
- <https://www.postgresql.org/docs/18/monitoring-stats.html>
- <https://www.pgaudit.org/>

- <https://www.postgresql.org/docs/18/sql-grant.html>
- <https://www.postgresql.org/docs/18/functions-info.html>
- <https://www.postgresql.org/docs/18/sql-createview.html>
- <https://www.postgresql.org/docs/18/sql-altertable.html>
- <https://www.postgresql.org/docs/18/app-psql.html>
- <https://github.com/pgaudit/pgaudit>

### Additional primary sources

- [PostgreSQL 18 · pg_namespace](https://www.postgresql.org/docs/18/catalog-pg-namespace.html)
- [PostgreSQL 18 · pg_policies](https://www.postgresql.org/docs/18/view-pg-policies.html)
- [PostgreSQL 18 · `current_setting`](https://www.postgresql.org/docs/18/functions-admin.html#FUNCTIONS-ADMIN-SET-TABLE)

[Previous · 077](077-postgresql-authentication-pg-hba-conf-tls-and-connection-security.md) · [Course index](../README.md) · [Lab 078](../labs/078-postgresql-row-level-security-data-protection-and-audit-controls-lab.md) · [Next · 079 — PostgreSQL Encryption, Secrets Management and Security Hardening](079-postgresql-encryption-secrets-management-and-security-hardening.md)
