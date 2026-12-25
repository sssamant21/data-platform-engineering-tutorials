# Chapter 051 — PostgreSQL Security Architecture, Roles and Privilege Boundaries

**Track:** PostgreSQL DBRE/SRE · **Baseline:** PostgreSQL 18 · **Status:** [Partial PostgreSQL 18.7 results and remaining checks](../REVIEW-051-060.md)

## 1. Learning outcomes

Design least-privilege PostgreSQL access with login and group roles, role membership, schema/object ownership, explicit GRANT/REVOKE, default privileges and role-boundary testing. This chapter begins the security track after [Chapter 050 — HA/DR Acceptance](050-high-availability-and-disaster-recovery-acceptance-project.md).

## 2. Security model

Trace a request from connection to row access. A successful connection proves only the first step. Review each layer for the actual application identity.

| Layer | Question | Evidence |
|---|---|---|
| Admission | Can the client reach the intended endpoint and authenticate? | Network policy, TLS, matching pg_hba.conf rule, LOGIN and database CONNECT |
| Membership | Which rights are immediately available? Which roles can this session assume? | pg_auth_members, pg_has_role, session_user and current_user |
| Namespace | Can the role resolve an object or create a new one? | Schema USAGE and CREATE checked separately |
| Object | Which statements can the role execute? | Ownership, direct and inherited grants, PUBLIC and column privileges |
| Row | Which rows can the role read or change? | Row security policies tested with the runtime identity |

Roles and memberships span the cluster. Schema and table grants belong to objects in a particular database. A dedicated database on a shared server still shares its role catalog. Use a disposable cluster for the lab.

## 3. Core role attributes

| Attribute | Purpose | Production guidance |
|---|---|---|
| `LOGIN` / `NOLOGIN` | Client identity vs permission group | Prefer NOLOGIN group roles |
| `SUPERUSER` | Bypasses most permission checks | Avoid for applications |
| `CREATEDB` | Create databases | Administrative scope only |
| `CREATEROLE` | Manage roles within PostgreSQL rules | Restrict to approved admins |
| `REPLICATION` | Replication connections and functions | Dedicated identities |
| `BYPASSRLS` | Bypass row-level security | Highly privileged |
| `INHERIT` / `NOINHERIT` | Default inheritance for new memberships | Design intentionally |
| `CONNECTION LIMIT` | Role connection limit | Not a substitute for pool controls |

Since PostgreSQL 16, each membership carries three independent options. INHERIT controls automatic use of ordinary object privileges. SET controls switching to the granted identity. ADMIN permits administration of that membership. Changing the role-level INHERIT attribute changes the default for future grants. Check existing membership records separately.

**Example.** A login created with NOINHERIT can still read through a membership explicitly granted WITH INHERIT TRUE, SET FALSE. Its current_user remains the login, and it cannot switch to the group through that grant. Inspect all paths because another chain of memberships may still allow switching. Special attributes such as CREATEDB do not flow through ordinary privilege inheritance. Keep permission groups free of object ownership.

## 4. Privilege boundaries and ownership

Keep four responsibilities separate.

- **Object owner:** `NOLOGIN` role owning schema and tables; migrations run through a controlled owner context.
- **Application writer:** `LOGIN` identity belonging to an app-write permission group; DML only, no schema DDL.
- **Application reader:** `LOGIN` identity belonging to a read-only group; SELECT only.
- **Operational administrator:** separately authenticated, audited identity for approved changes.

For a schema, `USAGE` permits lookup of objects but does **not** grant SELECT/INSERT on its tables. Database `CONNECT` does not grant schema/table access. An identity column can generate an ID during an authorized insert without direct sequence access. A serial default calls nextval, which requires USAGE or UPDATE on its sequence. Grant USAGE on the specific sequence when needed. SELECT alone cannot call nextval. A role can also acquire rights via ownership, `PUBLIC`, other memberships or database defaults.

CONNECT and TEMPORARY are normally available to PUBLIC on a new database. An explicit CONNECT grant does not by itself restrict access. Inventory other clients before changing PUBLIC grants. Restrict untrusted CREATE access on schemas in search_path and qualify application object names.

When row-level security is enabled, applicable policies further restrict ordinary access. With no applicable policy the default is deny. Owners normally bypass row security unless FORCE ROW LEVEL SECURITY applies. Superusers and BYPASSRLS roles bypass it. The lab tests object permissions only.

Avoid relying on the default `public` schema for application object creation. PostgreSQL 15+ defaults removed broad CREATE permission on the public schema for newly initialized databases, but upgraded clusters may retain older ACLs. **Inspect actual grants rather than assuming defaults.**

## 5. Safe reference architecture

```sql
-- Illustrative transaction for an authorized administrator on a disposable cluster.
BEGIN;
CREATE ROLE app_owner NOLOGIN;
CREATE ROLE app_read NOLOGIN;
CREATE ROLE app_write NOLOGIN;
CREATE ROLE app_reader LOGIN NOINHERIT;
CREATE ROLE app_writer LOGIN NOINHERIT;
GRANT app_read TO app_reader WITH INHERIT TRUE, SET FALSE, ADMIN FALSE;
GRANT app_write TO app_writer WITH INHERIT TRUE, SET FALSE, ADMIN FALSE;
CREATE SCHEMA app AUTHORIZATION app_owner;
SET LOCAL ROLE app_owner;
CREATE TABLE app.events (id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, payload text);
GRANT USAGE ON SCHEMA app TO app_read, app_write;
GRANT SELECT ON ALL TABLES IN SCHEMA app TO app_read;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA app TO app_write;
-- Define defaults before migrations as shown below.
ROLLBACK;
```

The example rolls back all changes. It does not create usable credentials. The lab below uses its own role names and includes both existing and future tables.

**Future tables are not covered by `GRANT ... ON ALL TABLES`.** Define `ALTER DEFAULT PRIVILEGES FOR ROLE app_owner IN SCHEMA app` for objects created by that owner. Default privileges are tied to the creating role; privileges inherited from membership are not used to determine which role's defaults apply. Validate migrations create objects as the intended owner.

## 6. Default privileges and grant drift

```sql
ALTER DEFAULT PRIVILEGES FOR ROLE app_owner IN SCHEMA app
  GRANT SELECT ON TABLES TO app_read;
ALTER DEFAULT PRIVILEGES FOR ROLE app_owner IN SCHEMA app
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO app_write;
-- Global for this creator in this database. Review the impact on every schema.
ALTER DEFAULT PRIVILEGES FOR ROLE app_owner
  REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;
```

These statements assume the roles and schema already exist. Run them as the creator or an authorized administrator before object creation. Per-schema defaults add to global defaults. A schema-specific revoke cannot remove the built-in global EXECUTE grant to PUBLIC. If only one function should be private, create it, revoke PUBLIC execution and grant access to the intended roles in one transaction. Audit existing functions separately.

**Migration failure example.** A deployment account inherits rights from app_owner but creates a table as itself. PostgreSQL applies the deployment account’s default privileges. Inspect current_user in the migration and the resulting table owner. Correct the migration role, repair the existing object’s grants and test a new object.

## 7. Inspection and verification

```sql
SELECT rolname,rolcanlogin,rolsuper,rolcreatedb,rolcreaterole,rolreplication,rolbypassrls
FROM pg_roles ORDER BY rolname;

SELECT r.rolname AS member, g.rolname AS granted_role,
       m.admin_option,m.inherit_option,m.set_option
FROM pg_auth_members m
JOIN pg_roles r ON r.oid=m.member
JOIN pg_roles g ON g.oid=m.roleid
ORDER BY 1,2;

SELECT nspname,pg_get_userbyid(nspowner) AS owner,nspacl
FROM pg_namespace WHERE left(nspname,3) <> 'pg_' AND nspname <> 'information_schema';

SELECT defaclrole::regrole AS creator,
       CASE WHEN defaclnamespace=0 THEN '(global)' ELSE defaclnamespace::regnamespace::text END AS scope,
       defaclobjtype,defaclacl FROM pg_default_acl;
```

Also use `has_schema_privilege`, `has_table_privilege`, `has_sequence_privilege` and real negative-access tests. `\dp` and `\ddp` in `psql` help inspect object and default privileges.

A comma-separated privilege list in has_table_privilege returns true when **any** listed permission is held. To prove that all four DML grants exist, test each independently. Test delegation separately. A reader with SELECT WITH GRANT OPTION can pass every read and write test while retaining the ability to grant access to others. Check has_any_column_privilege with SELECT WITH GRANT OPTION to include column grants. Include negative checks for TRUNCATE, REFERENCES, TRIGGER and MAINTAIN. Review column grants separately because a role may be able to read selected columns without table-wide SELECT.

## 8. Threat scenarios and troubleshooting

| Symptom / risk | Root cause | Safe response |
|---|---|---|
| Application can CREATE/DROP | Owner or broad membership | Separate owner and runtime roles |
| Reader can modify rows | Broad GRANT, PUBLIC, membership | Inspect effective grants and revoke unnecessary access |
| New tables inaccessible | Missing default privileges | Configure creator-specific defaults |
| INSERT fails on sequence | Sequence privileges absent | Check the default expression and grant targeted USAGE if nextval is required |
| Role appears granted but access denied | Membership INHERIT/SET option | Inspect pg_auth_members |
| Unauthorized schema object shadowing | Unsafe search_path or CREATE | Lock down schema CREATE and qualify objects |
| Function escalation | SECURITY DEFINER with unsafe search_path | Review owner, function body and pinned search_path |
| RLS assumed sufficient | BYPASSRLS/owner privileges | Validate policy under actual identity |

## 9. Production change and rollback runbook

1. Inventory roles, dependencies, memberships, object owners and application service identities.
2. Export current grants/ownership and obtain change approval.
3. Test in a disposable database with positive and negative privilege assertions.
4. Apply narrowly scoped grants; avoid broad `PUBLIC` and `SUPERUSER` shortcuts.
5. Verify login, DML, migration and read-only flows; monitor permission-denied errors.
6. Roll back using captured ACLs/memberships, not an indiscriminate `GRANT ALL`.
7. Review access quarterly and after team/service ownership changes.

**Do not run `DROP ROLE`, `REASSIGN OWNED` or `DROP OWNED` as generic cleanup on shared systems; they can affect objects across databases.**

## 10. Lab and acceptance

The [Chapter 051 lab](../labs/051-postgresql-security-architecture-roles-and-privilege-boundaries-lab.md) creates five roles and a schema inside one transaction. It checks the effective privilege matrix, runs successful and denied statements as the runtime roles, rolls back and checks cleanup from a new connection. Independent authentication, production search paths and RLS policies require separate tests.

**Acceptance:** app reader can SELECT but not INSERT; writer can DML but not CREATE/DROP; owner can migrate; default privileges cover future tables; no SUPERUSER/BYPASSRLS for runtime identities.

## References

- [CREATE ROLE](https://www.postgresql.org/docs/18/sql-createrole.html)
- [GRANT](https://www.postgresql.org/docs/18/sql-grant.html)
- [SET ROLE](https://www.postgresql.org/docs/18/sql-set-role.html)
- [Privilege inquiry functions](https://www.postgresql.org/docs/18/functions-info.html)
- [Sequence functions](https://www.postgresql.org/docs/18/functions-sequence.html)
- [Identity columns](https://www.postgresql.org/docs/18/ddl-identity-columns.html)
- [Row security](https://www.postgresql.org/docs/18/ddl-rowsecurity.html)
- [Database roles](https://www.postgresql.org/docs/18/user-manag.html)
- [Privileges](https://www.postgresql.org/docs/18/ddl-priv.html)
- [Role membership](https://www.postgresql.org/docs/18/role-membership.html)
- [ALTER DEFAULT PRIVILEGES](https://www.postgresql.org/docs/18/sql-alterdefaultprivileges.html)

### Additional primary sources

- [PostgreSQL 18 · pg_default_acl](https://www.postgresql.org/docs/18/catalog-pg-default-acl.html)
- [PostgreSQL 18 · pg_namespace](https://www.postgresql.org/docs/18/catalog-pg-namespace.html)
- [PostgreSQL 18 · pg_auth_members](https://www.postgresql.org/docs/18/catalog-pg-auth-members.html)
- [PostgreSQL 18 · pg_roles](https://www.postgresql.org/docs/18/view-pg-roles.html)

[Previous · 050](050-high-availability-and-disaster-recovery-acceptance-project.md) · [Course index](../README.md) · [Lab 051](../labs/051-postgresql-security-architecture-roles-and-privilege-boundaries-lab.md) · [Next · 052 — PostgreSQL Authentication, pg_hba.conf and TLS Security](052-postgresql-authentication-pg-hba-conf-and-tls-security.md)
