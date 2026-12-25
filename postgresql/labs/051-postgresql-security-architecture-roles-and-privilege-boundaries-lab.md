# Chapter 051 — Security architecture, roles and privilege boundaries lab

**PostgreSQL 18 · Reserved Chapter 004 primary** · [Partial PostgreSQL 18.7 results and remaining checks](../REVIEW-051-060.md)

## 1. Scope and prerequisites

This drill tests object authorization in ops_lab. Use Linux, Python 3.11 or later, PostgreSQL 18 psql and the non-root Chapter 004 owner with PG_LAB_ROOT and protected lab_admin credentials. Reserve the entire disposable cluster. Role names are shared by every database on an instance.

Confirm that the ch051 schema and all roles beginning with ch051_ are absent. The [runner](../scripts/051-role-lab.py) checks the lab marker, authenticated primary, database, version and server start time. It refuses a collision. Do not remove an existing role to make the exercise run.

## 2. Run one transaction

Run once from the repository root.

~~~bash
python3 postgresql/scripts/051-role-lab.py --reserved-disposable-lab
~~~

The [provisioning script](sql/051-provision.sql) opens a transaction and creates a NOLOGIN owner, two NOLOGIN groups and two LOGIN roles without passwords. It creates events as the owner, grants existing table rights, sets default table privileges and creates after_default_grants. The [verification script](sql/051-verify.sql) runs in that same session before rollback. Do not run the included file separately.

The verification query expands the owner’s schema-specific default ACL with `aclexplode`. Check each grantee, privilege, grant option and grantor. A role name alone cannot establish which operations future tables will allow.

The two login roles have NOINHERIT as their role-level default. Each explicit membership specifies INHERIT TRUE, SET FALSE and ADMIN FALSE. The reader and writer therefore use their group grants automatically. Neither can assume its group through this membership or administer the grant.

## 3. Check the privilege matrix

| Operation in ch051 | Reader | Writer |
|---|---|---|
| Look up objects and read both seed rows | Allowed | Allowed |
| Insert, update and delete table rows | Denied | Allowed |
| Create a table in the schema | Denied | Denied |
| Truncate, maintain, define triggers or references | Denied | Denied |
| Use the owner role | No membership | No membership |
| Call nextval on the identity sequence directly | Denied | Denied |

The matrix checks privileges individually on both tables and verifies their owner. It also rejects elevated role attributes. Actual statements exercise these cases.

- The reader reads both seeds. Inserts into either table, an update, a delete and schema object creation must each raise SQLSTATE 42501.
- The writer reads and modifies test rows on both tables. An insert with an automatically generated ID must succeed. Creating a table, truncating or dropping events, and calling nextval directly must each raise 42501.
- Each expected denial is caught in a separate PL/pgSQL exception block. Unexpected success or a different SQL error stops the exercise. The test does not depend on matching translated error messages.

A successful identity insert paired with a denied direct sequence call illustrates why granting USAGE on every sequence would expand the writer’s rights unnecessarily.

## 4. Inspect evidence and cleanup

Keep the printed private evidence directory. Review checks.out for matrix-ok, the two membership records, owner default privileges, reader-ok, writer-ok and rollback-ok. Inspect checks.err for diagnostics. The runner creates verified.json only after a fresh administrator connection confirms the schema and roles are absent on the same primary.

If the run fails, preserve diagnostics. Closing the connection aborts an open transaction. Confirm the source session ended before inspecting the catalog. Never use a broad role or database drop to recover from an unexpected collision. The lab requires no permanent database or role provisioning.

SET LOCAL ROLE changes current_user for the tested statements while session_user remains lab_admin. The script uses pg_has_role with the named login to check switching permissions. A superuser session attempting SET ROLE directly would give misleading results. The rolled-back logins cannot be used in another connection. Record authentication, CONNECT enforcement, HBA rules, TLS, row security policies and independent application logins as separate checks.

## 5. Offline tests and acceptance

~~~bash
python3 -m unittest discover -s postgresql/tests -p test_051_roles.py
~~~

The suite uses synthetic evidence and a mocked psql process. It checks membership options, missing results, collisions and the cleanup decision. It does not run SQL. For live authorization acceptance, retain the actual role matrix, successful and denied statement results, default ACL and rollback receipt. Explain how a migration under the wrong creator can leave a new table inaccessible.

[Return to Chapter 051](../chapters/051-postgresql-security-architecture-roles-and-privilege-boundaries.md) · [Course index](../README.md)
