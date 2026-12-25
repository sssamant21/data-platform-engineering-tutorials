# Chapter 055 — PostgreSQL Security Hardening and Access Control Acceptance Lab

**Track:** PostgreSQL DBRE/SRE · **Baseline:** PostgreSQL 18 · **Status:** [Partial PostgreSQL 18.7 results and remaining checks](../REVIEW-051-060.md)

## 1. Mission and scope

This capstone integrates [Chapter 051 — Roles and Privileges](051-postgresql-security-architecture-roles-and-privilege-boundaries.md), [Chapter 052 — Authentication and TLS](052-postgresql-authentication-pg-hba-conf-and-tls-security.md), [Chapter 053 — RLS](053-postgresql-row-level-security-and-secure-application-access.md) and [Chapter 054 — Audit Monitoring](054-postgresql-auditing-logging-and-security-monitoring.md). Prove that an application database is configured and **behaves** according to its security design, with repeatable evidence and safe rollback.

This project is for a **disposable PostgreSQL 18 lab environment**. Never execute role, HBA, TLS or RLS changes from this capstone on production without separate approved procedures.

## 2. Target architecture

Trace one request from the approved network through server identity verification, HBA selection, SCRAM authentication, object grants and row policies. Then find its audit record. Each layer answers a different question. For example, a connection can use TLS while accepting the wrong server certificate. Only the client can demonstrate that it verified the expected name and CA.

Use the [integration profile](../labs/055-postgresql-security-hardening-and-access-control-acceptance-lab.md) for a single acceptance run. Chapters 051, 053 and 054 roll back their test roles. Chapter 052 uses a separate TLS endpoint. Those exercises teach individual techniques. Their evidence cannot establish combined coverage on a different deployment.

Separate the database owner/migration identity, application writer, application reader, replication identity, monitoring identity and security auditor. Application identities must not be superusers, object owners or BYPASSRLS roles.

## 3. Security acceptance contract

Before execution, record system owner, PostgreSQL version, environment, maintenance window, approved client CIDRs, tenant isolation model, recovery contacts, secrets manager, backup snapshot and security requirements. Define required evidence, thresholds and exceptions with explicit approvers.

| Gate | Required evidence | Mandatory |
|---|---|---|
| Network exposure | Approved listeners/firewall/CIDRs | Yes |
| Authentication | SCRAM verifier rotation plan and successful login | Yes |
| Transport | TLS `verify-full` with valid CA and hostname | Yes |
| HBA deny tests | Non-TLS/unapproved source rejected | Yes |
| Least privilege | Application DML allowed; unauthorized DDL denied | Yes |
| Tenant isolation | Cross-tenant reads/writes denied | Yes |
| Owner and bypass | No runtime SUPERUSER/BYPASSRLS/ownership | Yes |
| Auditing | Authentication, ROLE and DDL events attributable | Yes |
| Detection and retention | Central delivery, retention and alert tests | Yes |
| Rollback | Known-good config restored and revalidated | Yes |

An untested mandatory gate is **NOT VERIFIED**, not PASS.

## 4. Phase A — Inventory and preflight

1. Confirm the lab is disposable and isolated. Capture cluster system identifier, version, databases and active sessions.
2. Export current role membership, object ownership, schema/table ACLs, default privileges and RLS policies.
3. Inspect `listen_addresses`, `ssl`, `password_encryption`, `hba_file`, `pg_hba_file_rules`, `pg_stat_ssl` and server log settings.
4. Record `pg_hba.conf` and TLS certificate backups, break-glass access and a working admin session.
5. Verify central log collector capacity, time synchronization, access controls and evidence retention.

Use [read-only acceptance inspection SQL](../labs/sql/055-inspect.sql). Review HBA files by rule_number across includes. The view describes files currently on disk. Check reload diagnostics and probe fresh connections to verify enforcement. A clean parse cannot prove the intended rule matched.

## 5. Phase B — Identity and least privilege

- Use the integration identities described in the lab and inspect role membership `INHERIT`, `SET`, `ADMIN` options.
- Test reader SELECT success and INSERT/UPDATE/DELETE failure.
- Test writer approved DML success and CREATE/DROP failure.
- Verify application identities cannot read protected mappings, modify policies or grant themselves privilege.
- Check for unintended delegation on the schema, table and individual columns. The metadata assertions reject grant options on schema USAGE and the application DML privileges, including grants obtained through groups. Inspect other objects and default ACLs separately.
- Validate default privileges on tables created **after** the grant policy was configured.

Do not use a superuser query as proof of application access. Use independent authenticated connections. Simulating a role in an administrator session cannot validate login, role defaults or connection routing.

## 6. Phase C — Authentication and TLS

- Require `scram-sha-256` for designated application HBA rules; rotate old MD5 verifiers rather than assuming a configuration change converts them.
- Test an approved source with `sslmode=verify-full`, a trusted CA and certificate-matching DNS name.
- Test wrong hostname, untrusted CA, non-TLS and unapproved source; each must fail for the expected reason.
- Confirm HBA first-match behavior and that include order does not unintentionally allow broader access.
- Verify fresh sessions, replication and monitoring after any approved reload.

Do not weaken TLS verification to make a failed test pass.

## 7. Phase D — RLS and secure application access

- Repeat Chapter 053's checks on the integration target with both reader and writer connections.
- Verify tenant A sees only A rows and tenant B sees only B rows.
- For each writer, require zero rows affected by UPDATE or DELETE targeting hidden rows. Require SQLSTATE 42501 for a foreign INSERT or tenant reassignment. Verify positive controls first so a missing grant cannot mimic correct filtering.
- Inspect table ownership, `BYPASSRLS`, `FORCE ROW LEVEL SECURITY`, permissive policy composition and definer function `search_path`.
- Test application pool reuse; session variables alone are not a trusted tenant identity boundary.

## 8. Phase E — Audit and detection

- Generate a known failed login, an authorized DDL change and a lab GRANT/REVOKE.
- Confirm event capture by native logging or installed/configured pgAudit as applicable.
- Validate source, role, DB, timestamp and session correlation in the central log store.
- Trigger a test alert for an unauthorized-like role change and confirm responder ownership.
- Verify audit retention, access control, integrity, log rotation and disk-pressure monitoring.

Configure statement capture before the run. Use native logs for authentication. Match ROLE and DDL records to expected commands, then independently check committed state. Fail coverage if an expected event is missing after the delivery deadline.

## 9. Failure injection matrix

Use isolated copies or sanitized event replays for fault demonstrations. Keep the acceptance baseline intact.

| Scenario | Expected result | Abort / response |
|---|---|---|
| Broad `PUBLIC` grant | Excessive access detected | Revoke in lab, retest |
| Application role is owner | Privilege-boundary failure | Separate owner, retest |
| Earlier permissive `host` accepts plaintext | TLS requirement bypassed | Correct HBA order and deny rules |
| Expired/untrusted TLS cert | `verify-full` fails | Rotate cert/CA safely |
| Tenant context swapped | Cross-tenant denial | Stop and fix trust boundary |
| Last applicable permissive policy removed with RLS enabled | Ordinary tenant loses access under default deny | Restore policy and rerun positive and negative tests |
| pgAudit unavailable | Assess required event coverage | If mandated, block acceptance until restored and tested |
| Log delivery interrupted | Alert on missing telemetry | Restore pipeline, preserve local evidence |
| Admin access lost | Change abort | Use documented break-glass rollback |

## 10. Acceptance rubric

| Category | Points |
|---|---:|
| Identity, roles and object privilege isolation | 20 |
| Authentication, HBA and TLS | 20 |
| Tenant RLS enforcement | 20 |
| Audit logging and detection | 20 |
| Operational runbooks, rollback and evidence | 20 |

Award 20 points per category only when the reviewer verifies every corresponding worksheet item. Award zero for a failed category and leave the total pending while any check is unverified. Network exposure belongs to the connection category. Ownership belongs to identity. A worksheet completeness check cannot award points.

**PASS requires all mandatory gates, 100/100 evidence points, and no unresolved critical/high exposure.** Exceptions require explicit documented risk acceptance and cannot be labeled a clean PASS. A lab PASS does not authorize a production deployment.

## 11. Evidence and handoff

Deliver a signed acceptance pack containing sanitized topology, role and ACL inventory, TLS certificate verification, HBA review, positive/negative test results, RLS isolation results, audit events and ingestion timestamps, incident response playbook, rollback proof, residual risks, owners and retest date.

## 12. Troubleshooting and rollback

If a critical control fails, stop further change, preserve evidence and restore the last known-good configuration through the authorized admin path. Roll back specific grants or policy changes using captured ACLs; do **not** disable RLS, use `trust`, weaken TLS or grant SUPERUSER to restore functionality. Re-run every affected gate after remediation.

## 13. Lab

See [Chapter 055 acceptance lab](../labs/055-postgresql-security-hardening-and-access-control-acceptance-lab.md) and its read-only [inspection SQL](../labs/sql/055-inspect.sql) and [acceptance assertions](../labs/sql/055-assertions.sql).

## References

- [Role privileges](https://www.postgresql.org/docs/18/ddl-priv.html)
- [Client authentication](https://www.postgresql.org/docs/18/client-authentication.html)
- [HBA evaluation](https://www.postgresql.org/docs/18/auth-pg-hba-conf.html)
- [HBA file inspection](https://www.postgresql.org/docs/18/view-pg-hba-file-rules.html)
- [Privilege checks and cluster identity](https://www.postgresql.org/docs/18/functions-info.html)
- [Ownership dependencies](https://www.postgresql.org/docs/18/catalog-pg-shdepend.html)
- [Server identity verification by libpq](https://www.postgresql.org/docs/18/libpq-ssl.html)
- [SSL support](https://www.postgresql.org/docs/18/ssl-tcp.html)
- [Row security](https://www.postgresql.org/docs/18/ddl-rowsecurity.html)
- [Logging](https://www.postgresql.org/docs/18/runtime-config-logging.html)

### Additional primary sources

- [PostgreSQL 18 · pg_stat_ssl](https://www.postgresql.org/docs/18/monitoring-stats.html)
- [PostgreSQL 18 · `password_encryption`](https://www.postgresql.org/docs/18/runtime-config-connection.html#GUC-PASSWORD-ENCRYPTION)

[Previous · 054](054-postgresql-auditing-logging-and-security-monitoring.md) · [Course index](../README.md) · [Lab 055](../labs/055-postgresql-security-hardening-and-access-control-acceptance-lab.md) · [Next · 056 — PostgreSQL Connection Management and PgBouncer Fundamentals](056-postgresql-connection-management-and-pgbouncer-fundamentals.md)
