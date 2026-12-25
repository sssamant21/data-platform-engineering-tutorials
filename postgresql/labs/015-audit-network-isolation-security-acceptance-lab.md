# Lab 015 — Audit Evidence, Network Isolation and Security Acceptance

**Audience:** DBRE/SRE. **Baseline:** Chapter 004 PostgreSQL 18 Linux lab.
**Duration:** 90–120 minutes; optional pgAudit track adds 45–60 minutes.
**Status** · [Partial PostgreSQL 18.7 test results and remaining checks](../REVIEW-011-020.md)

[Chapter](../chapters/015-audit-logging-network-isolation-and-security-acceptance.md) · [Setup](004-reproducible-postgresql-operations-lab.md) · [Inspection](../scripts/015-security-acceptance-inspection.sql) · [Core helper](../scripts/015-security-lab.py) · [Report template](../projects/015-security-acceptance-report.md)

Use only the disposable primary. Complete Chapters 013–014 cleanup first. Run from the `postgresql/` directory as the non-root lab owner. Reserve the lab exclusively: no simultaneous configuration/credential changes or log rotation. No persistent schema, logging override, listener, firewall or cloud rule is changed by the core audit helper.

## 1. Verify prerequisites and collect baseline

~~~bash
set -euo pipefail
: "${PG_LAB_ROOT:?Export the Chapter 004 disposable lab root}"
bash scripts/004-operations-lab.sh verify
python3 scripts/012-hba-lab.py admin < scripts/015-security-acceptance-inspection.sql
~~~

The Chapter 012 helper proves the actual database, role, version, primary, loopback endpoint and data/HBA path in the same connection; it uses a clean libpq environment and the private lab credential file. Do not substitute a production connection or print the credential file.

Require the original HBA, logging collector off, stderr destination, Chapter 004 prefix `%m [%p] %a %u@%d `, baseline statement/error logging, and the Chapter 004 probe table and permissions. The core helper verifies these prerequisites and refuses unexpected states. The inspection is diagnostic, not a pass/fail certificate. Keep output private; it includes role, endpoint and rule inventory, not password verifiers or query payloads.

## 2. Generate bounded core logging evidence

~~~bash
python3 scripts/015-security-lab.py
~~~

The helper opens a private, uniquely named evidence directory under the verified lab root. It records the original log device/inode/byte offset and primary start epoch. It runs small, independently guarded psql sessions:

- In an admin transaction, suppress bind parameter logging and set `log_statement=all` locally. Create a temporary table, insert one synthetic row, read its count and roll back. Verify that the table no longer exists.
- As the real application login, read only the count of the verified Chapter 004 probe row. Attempt DELETE with a false predicate; the expected result is the exact permission-denied SQLSTATE 42501, not an arbitrary connection failure. If the grant is unexpectedly present, stop before the test.
- Observe only appended log records from the same file and primary epoch. Match the exact per-run label, backend PID, actor, event and error. The helper saves the selected synthetic entries and outcome metadata, not the whole log window. Rotation, truncation, excessive log growth or missing required events fails the test.

Inspect the printed evidence path and its `window.txt`, `client-results.txt` and `events.txt` as the lab owner. Do not treat stale records as evidence or publish these files automatically. A failed helper may leave incomplete evidence; preserve it and rerun only after diagnosis. The transaction and temporary objects disappear on rollback/disconnect; there is no global logging change to reset.

Expected: administrator DDL, insert, read and rollback appear; the app login reads one row and its DELETE is denied. Successful application read text is not required in the core log. This is a deliberate coverage gap: success is evidenced by the authenticated client result, not an audit record. Logged writes do not prove committed business state.

## 3. Plan connection logging without an unreviewed global change

PostgreSQL 18 supports `log_connections = 'receipt,authentication,authorization'` and `log_disconnections = on` in the deployment configuration. Earlier major versions use the corresponding version-specific boolean configuration. Connection logging cannot be toggled in an already connected session.

If successful connection/disconnection logs are required, record the actual source and baseline of both settings, plus the destination and prefix. Stage the scoped change through the approved disposable deployment configuration, reload and verify with fresh connections. Correlate authentication, authorization and disconnection with the real login, backend/session identifier, server-visible source and timestamps; a client-supplied application name is only a correlation label. Reconcile the baseline on rollback. The core helper intentionally does not change `postgresql.auto.conf` or claim these events were observed. This separate connection-event test remains Pending until executed.

## 4. Assess listener exposure and HBA admission separately

~~~bash
ss -lntp '( sport = :55432 or sport = :55433 or sport = :55434 )'
~~~

Review only the expected three lab endpoints, listening on 127.0.0.1, with matching PostgreSQL processes. Require no wildcard/non-loopback/IPv6 listener for these lab ports. Missing process information means the ownership check is not established. Chapter 004 verifies the expected topology and probe; an OS listing in this namespace is not proof of cloud, proxy, NAT, container or firewall isolation.

Use the Chapter 012 classified HBA denial and restoration workflow, **only** after it is safe to change the disposable HBA. If the evidence directory is not present, run `python3 scripts/012-hba-lab.py prepare` using that chapter; if it exists but is not verified, stop. Require original disk state before staging:

~~~bash
python3 scripts/012-hba-lab.py status
python3 scripts/012-hba-lab.py wait-allow
~~~

If the status is original, perform the guarded experiment:

~~~bash
python3 scripts/012-hba-lab.py reject
python3 scripts/012-hba-lab.py admin <<'SQL'
SELECT 1 / CASE WHEN count(*)=0 THEN 1 ELSE 0 END
FROM pg_hba_file_rules WHERE error IS NOT NULL;
SQL
python3 scripts/012-hba-lab.py reload
python3 scripts/012-hba-lab.py wait-reject
~~~

Always restore even if a check failed; run the following as a separate recovery block (do not let a failed previous command skip recovery). If the verified admin path is unavailable, follow the offline restore/reload procedure in Chapter 012:

~~~bash
python3 scripts/012-hba-lab.py restore
python3 scripts/012-hba-lab.py reload
python3 scripts/012-hba-lab.py wait-allow
python3 scripts/012-hba-lab.py status
~~~

Record exact classified rejection for the intended tuple and fresh restoration. HBA denial occurs after reaching PostgreSQL; it is not a firewall result. Reuse Chapter 012 evidence rather than rerunning this experiment if appropriate. Do not remove another chapter's evidence or credential files.

Production-source tests must come from authorized intended and forbidden client paths in the actual deployment. Verify DNS/routing, TCP reachability, authenticated action, source as seen by PostgreSQL and actual network-control evidence. A timeout alone does not identify the rule that blocked a connection. Leave these gates Pending without the real environment.

## 5. Optional pgAudit 18.x track — separate provisioned lab

Do not install packages, overwrite `shared_preload_libraries`, restart the shared Chapter 004 topology or drop an existing extension to run this track. Provision an approved disposable PG18 instance with a matching pgAudit release; retain the existing preload list, add pgAudit through the owning configuration, restart and create the extension in the target database **before** enabling audit settings. Record the exact versions and rollback owner. If unsupported/unavailable, record Pending, not Pass.

For a Chapter 004-compatible disposable primary that is already provisioned with pgAudit, use the guarded administrator session to inspect availability, installed version, preload list and settings. Confirm the extension is installed, loaded, and scope is none before using this example. Do not run on an instance with existing mandatory audit configuration.

~~~bash
python3 scripts/012-hba-lab.py admin <<'SQL'
SELECT name,default_version,installed_version
FROM pg_available_extensions WHERE name='pgaudit';
SELECT extname,extversion FROM pg_extension WHERE extname='pgaudit';
SHOW shared_preload_libraries;
SELECT current_setting('pgaudit.log',true);
SQL
~~~

The following optional synthetic transaction requires the reviewer to confirm those prerequisites. It changes session scope only; compare local records since a new, bounded cursor, using a distinct correlation label and backend PID. The helper's core log parser is not a pgAudit parser.

~~~bash
python3 scripts/012-hba-lab.py admin <<'SQL'
BEGIN;
SET LOCAL application_name='c015-pgaudit-synthetic';
SET LOCAL pgaudit.log_parameter=off;
SET LOCAL pgaudit.log='read,write,ddl,role,misc_set';
SELECT pg_backend_pid();
CREATE TEMP TABLE c015_audit_probe(id integer);
INSERT INTO pg_temp.c015_audit_probe VALUES (1);
SELECT count(*) FROM pg_temp.c015_audit_probe;
ROLLBACK;
SELECT to_regclass('pg_temp.c015_audit_probe') IS NULL AS rolled_back;
SQL
~~~

Require installed-version proof, the applicable DDL/WRITE/READ records for this exact session, and rollback showing the table absent. ROLE/MISC_SET coverage requires additional representative events; do not infer it from the selected settings. Confirm in a fresh session that the original audit settings persist. Rollback the disposable deployment via its owner if provisioned solely for the test. Do not delete extension objects or reset global config as part of this SQL example.

## 6. Security acceptance and cleanup

~~~bash
python3 scripts/012-hba-lab.py status
python3 scripts/012-hba-lab.py wait-allow
python3 scripts/012-hba-lab.py admin < scripts/015-security-acceptance-inspection.sql
bash scripts/004-operations-lab.sh verify
~~~

Compare before/after logging values and sources, HBA disk state/error count, application admission and topology. Require no persistent core objects or overrides. Retain only sanitized, protected evidence in the report. If the optional track changed deployment configuration, confirm its independent rollback and lifecycle results.

Complete the report with Chapters 011–015 evidence. Core local results do not establish global audit coverage, production TLS, secret-store adoption, firewall paths, central delivery, retention or regulatory compliance. Every unexecuted mandatory gate remains Pending.

[Return to Chapter 015](../chapters/015-audit-logging-network-isolation-and-security-acceptance.md) · [Course index](../README.md)
