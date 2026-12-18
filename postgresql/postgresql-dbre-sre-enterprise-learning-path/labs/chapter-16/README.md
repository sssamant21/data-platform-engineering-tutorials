# Chapter 16 Lab — Least-Privilege Roles and Security Evidence

**Platform:** Windows 11 PowerShell + Docker Desktop Linux containers · **Reference:** PostgreSQL 18 · **Duration:** 30–35 minutes · **Status:** Source reviewed; not runtime-executed or independently certified.

[Chapter 16](../../chapters/16-security-roles-secrets-and-compliance.md)

## Safety and prerequisites

Use an approved **local disposable Docker engine**, never a production or shared context. This lab publishes no TCP ports and uses synthetic rows only. It creates a dedicated container `pg18-dbre-ch16` and named volume `pg18_dbre_ch16_data` mounted at `/var/lib/postgresql` (PostgreSQL 18 PGDATA: `/var/lib/postgresql/18/docker`). Do not reuse a PostgreSQL 17 volume. The password below is a disposable training placeholder, not a production credential.

## 1. Fail-closed preflight (PowerShell)

```powershell
$ErrorActionPreference = 'Stop'
$labContext = (docker context show).Trim()
if ($LASTEXITCODE -ne 0 -or -not $labContext) { throw 'Docker context unavailable' }
docker context inspect $labContext
if ($LASTEXITCODE -ne 0) { throw 'Cannot inspect Docker endpoint' }
$engine = docker info --format '{{.OSType}}'
if ($LASTEXITCODE -ne 0 -or $engine -ne 'linux') { throw 'Linux Docker engine required' }
$names = @(docker ps -a --format '{{.Names}}')
if ($LASTEXITCODE -ne 0 -or $names -contains 'pg18-dbre-ch16') { throw 'Container name occupied' }
$volumes = @(docker volume ls --format '{{.Name}}')
if ($LASTEXITCODE -ne 0 -or $volumes -contains 'pg18_dbre_ch16_data') { throw 'Volume name occupied' }
# Manually verify that the displayed endpoint is your approved local disposable engine.
docker pull postgres:18
if ($LASTEXITCODE -ne 0) { throw 'Image pull failed' }
```

## 2. Create isolated PostgreSQL 18

```powershell
$labVolume = docker volume create --label training.postgresql.chapter=16 pg18_dbre_ch16_data
if ($LASTEXITCODE -ne 0 -or $labVolume.Trim() -ne 'pg18_dbre_ch16_data') { throw 'Volume creation failed' }
$labContainerId = docker run -d --name pg18-dbre-ch16 --label training.postgresql.chapter=16 -e POSTGRES_PASSWORD=local_lab_only_change_me -v pg18_dbre_ch16_data:/var/lib/postgresql postgres:18
if ($LASTEXITCODE -ne 0 -or -not $labContainerId) { throw 'Container creation failed; retain volume for review' }
$labContainerId = $labContainerId.Trim()
Write-Host "Record privately: context=$labContext container=$labContainerId volume=$labVolume"
docker exec pg18-dbre-ch16 pg_isready -U postgres -d postgres
docker exec pg18-dbre-ch16 psql -X -v ON_ERROR_STOP=1 -U postgres -d postgres -c "SELECT current_setting('server_version'), pg_is_in_recovery();"
```

Wait and retry readiness if initialization is ongoing. Confirm server major version **18** and `pg_is_in_recovery() = false` before continuing. No host port is published.

## 3. Create roles and synthetic table

Open an interactive PowerShell terminal and connect:

```powershell
docker exec -it pg18-dbre-ch16 psql -X -v ON_ERROR_STOP=1 -U postgres -d postgres
```

Run the following **inside psql**, only once on the fresh disposable instance:

```sql
CREATE ROLE ch16_owner NOLOGIN;
CREATE ROLE ch16_reader NOLOGIN;
CREATE ROLE ch16_writer NOLOGIN;
CREATE ROLE ch16_login LOGIN;
GRANT ch16_reader TO ch16_login;
CREATE SCHEMA ch16_demo AUTHORIZATION ch16_owner;
REVOKE ALL ON SCHEMA ch16_demo FROM PUBLIC;
GRANT USAGE ON SCHEMA ch16_demo TO ch16_reader, ch16_writer;
SET ROLE ch16_owner;
CREATE TABLE ch16_demo.tickets (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    title text NOT NULL
);
INSERT INTO ch16_demo.tickets(title) VALUES ('synthetic ticket');
RESET ROLE;
GRANT SELECT ON ch16_demo.tickets TO ch16_reader;
GRANT SELECT, INSERT, UPDATE ON ch16_demo.tickets TO ch16_writer;
ALTER DEFAULT PRIVILEGES FOR ROLE ch16_owner IN SCHEMA ch16_demo
  GRANT SELECT ON TABLES TO ch16_reader;
```

**Identity-column note:** PostgreSQL manages the implicit identity sequence; inserting without an explicit ID does not require the application role to have separate `USAGE` on that sequence. Ordinary `serial`/explicit `nextval()` patterns differ.

## 4. Positive and negative authorization checks

While connected as the disposable `postgres` administrator, use `SET ROLE` to test effective privileges; this **does not** test login passwords or network authentication.

```sql
SET ROLE ch16_login;
SELECT current_user, count(*) AS visible_rows FROM ch16_demo.tickets GROUP BY current_user;
RESET ROLE;
SELECT rolname, rolcanlogin, rolsuper, rolcreatedb, rolcreaterole,
       rolreplication, rolbypassrls
FROM pg_roles WHERE rolname LIKE 'ch16_%' ORDER BY rolname;
```

Expected: one synthetic row and no elevated flags for `ch16_login`.

**Negative test:** In a *separate* psql invocation, so an expected SQL error does not disrupt the setup session:

```powershell
$denial = docker exec pg18-dbre-ch16 psql -X -v ON_ERROR_STOP=1 -U postgres -d postgres -c "SET ROLE ch16_login; INSERT INTO ch16_demo.tickets(title) VALUES ('must be denied');" 2>&1
$denialExit = $LASTEXITCODE
$denialText = ($denial | Out-String)
if ($denialExit -eq 0 -or $denialText -notmatch 'permission denied for table tickets') {
    throw 'Negative authorization test did not produce the expected table privilege denial'
}
Write-Host 'PASS: reader INSERT denied for the intended table'
```

A nonzero exit alone is not proof of a successful negative test. Retain sanitized stderr evidence.

## 5. Grant scoped writer and verify

Back in the interactive psql session:

```sql
GRANT ch16_writer TO ch16_login;
SET ROLE ch16_login;
INSERT INTO ch16_demo.tickets(title) VALUES ('synthetic writer check');
SELECT count(*) AS visible_rows FROM ch16_demo.tickets;
RESET ROLE;
SELECT grantee, privilege_type
FROM information_schema.role_table_grants
WHERE table_schema='ch16_demo' AND table_name='tickets'
ORDER BY grantee, privilege_type;
```

Expected: two rows. `ch16_login` remains non-superuser and receives DML through the scoped `ch16_writer` bundle. The initial role membership and role inheritance must be reviewed if actual results differ.

## 6. Security and compliance discussion

Document: effective role membership, schema/table/default privilege scope, `PUBLIC` grants, SCRAM password authentication, `pg_hba.conf` rule ordering, TLS certificate verification, secret rotation and emergency access. These last controls are **not exercised or certified** by the local socket-based lab. Never capture actual passwords, patient data, or production connection strings in evidence.

## 7. Troubleshooting and retention

- **Container not ready:** retry `pg_isready` after initialization; inspect sanitized logs.
- **Role/schema already exists:** stop and inspect; never reset an unknown resource.
- **Reader SELECT denied:** verify schema `USAGE`, table `SELECT`, and role membership.
- **Reader INSERT succeeds:** stop; inspect membership and ownership before claiming least privilege.
- **Writer INSERT denied:** inspect role membership, table INSERT and identity-column behavior.

Exit psql with `\q`. Retain the container and named volume for independent review. This document deliberately contains **no destructive cleanup commands**. Later disposal requires separate approval, creation-time IDs, endpoint and mount checks, and a reviewed removal procedure.

## Acceptance and evidence

- [ ] Confirmed approved local Docker context, PostgreSQL 18 and isolated storage.
- [ ] Created synthetic roles, schema and table.
- [ ] Verified reader SELECT succeeds.
- [ ] Verified reader INSERT fails **specifically** with table privilege denial.
- [ ] Verified writer INSERT succeeds and row count becomes two.
- [ ] Captured role flags, memberships and grants without secrets.
- [ ] Distinguished SQL authorization tests from TLS, password and compliance certification.
- [ ] Captured sanitized execution evidence **only if actually run**; independent review remains separate.

**Current evidence status:** Commands are source-reviewed but not executed. Expected results are not test evidence.

## Official PostgreSQL 18 references

- [Roles](https://www.postgresql.org/docs/18/user-manag.html)
- [GRANT](https://www.postgresql.org/docs/18/sql-grant.html)
- [Privileges](https://www.postgresql.org/docs/18/ddl-priv.html)
- [Identity columns](https://www.postgresql.org/docs/18/ddl-identity-columns.html)
- [Client authentication](https://www.postgresql.org/docs/18/client-authentication.html)
- [TLS](https://www.postgresql.org/docs/18/ssl-tcp.html)
