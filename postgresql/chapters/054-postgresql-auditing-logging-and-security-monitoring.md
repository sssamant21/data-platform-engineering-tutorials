# Chapter 054 — PostgreSQL Auditing, Logging and Security Monitoring

**Track:** PostgreSQL DBRE/SRE · **Baseline:** PostgreSQL 18 · **Status:** [Partial PostgreSQL 18.7 results and remaining checks](../REVIEW-051-060.md)

## 1. Mission

Build a defensible PostgreSQL security observability program: collect authentication and authorization evidence, monitor role/privilege and schema changes, use native logging and pgAudit appropriately, and investigate suspicious activity without leaking secrets or overloading the database. This chapter follows [Chapter 053 — Row-Level Security](053-postgresql-row-level-security-and-secure-application-access.md).

## 2. Security telemetry architecture

Start with a question. If an alert reports GRANT SELECT, did the account gain lasting access? A statement log can show an attempt. Even a successful GRANT can be reversed by a later REVOKE or transaction rollback. Correlate errors and transaction outcomes with independent before-and-after privilege checks. Current access alone cannot reconstruct a past exposure.

Choose the route that matches the deployment. PostgreSQL can send stderr through a service manager or use its logging collector for files. CSV and JSON file output require the collector. Syslog is a separate destination. Forward records to restricted central storage and preserve the cluster ID, source timestamps and ingestion times. If several routes carry the same event, account for duplicates before counting incidents.

PostgreSQL server logs and pgAudit provide **different** kinds of evidence. Native logs can report failed authentication, connection lifecycle, statements and errors according to settings. pgAudit provides structured session/object audit entries for configured statement classes, but requires an installed compatible extension and carefully selected scope. Neither replaces host, network, IAM or application audit logs.

## 3. Native logging controls

| Setting | Operational purpose | Caution |
|---|---|---|
| `logging_collector` | Collect server log output into files | Startup/restart requirement |
| `log_destination` | stderr, csvlog, jsonlog, syslog, etc. | Availability depends on platform |
| `log_line_prefix` | Correlate time, PID, user, DB, app, session | Ensure consistent identity fields |
| `log_connections` / `log_disconnections` | Connection lifecycle | High-volume pooler environments |
| `log_min_error_statement` | Statements producing errors | May expose literals/secrets |
| `log_min_duration_statement` | Slow statement evidence | Performance-oriented; sensitive query text |
| `log_statement` | Statement classes | Broad `all` is high-volume and sensitive |
| `log_lock_waits` | Long lock waits | Useful in investigations |
| `log_checkpoints` | Checkpoint activity | Operational correlation |
| `log_timezone` | Consistent timestamps | Prefer UTC |

PostgreSQL 18 lets log_connections select receipt, authentication, authorization and setup_durations. The compatibility value on selects the first three. A receipt only shows that a connection reached the server. For a rejected login, check the server error, SQLSTATE and source. Test changes using a fresh connection.

Even log_statement=all can miss simple syntax errors and extended-protocol failures before Execute. In an isolated pilot, check log_min_error_statement at ERROR or a more inclusive level with a synthetic malformed query. Inspect the resulting statement text for sensitive content before approving collection.

For text output, a useful log_line_prefix is `%m [%p] %c %l %u@%d %a %r %e `. It includes a session identifier (%c), per-session line number (%l) and SQLSTATE (%e). Parse native fields for JSON or CSV. A client can supply application_name, and a pool may hide the end user. Verify attribution with trusted application and proxy records.

Prefer structured `jsonlog` or `csvlog` where supported and compatible with the log pipeline. When using `stderr` text logs, ensure prefixes include time, PID, user, database, application and session identifiers. For forensic reliability, synchronize clocks and retain source metadata.

## 4. Read-only configuration audit

```sql
SELECT name,setting,unit,context,source,pending_restart
FROM pg_settings
WHERE name IN (
 'logging_collector','log_destination','log_line_prefix','log_connections',
 'log_disconnections','log_min_error_statement','log_min_duration_statement',
 'log_statement','log_min_messages','log_parameter_max_length',
 'log_parameter_max_length_on_error','log_lock_waits','log_checkpoints','log_timezone',
 'shared_preload_libraries'
)
ORDER BY name;

SELECT extname,extversion FROM pg_extension WHERE extname='pgaudit';
SELECT name,setting,source FROM pg_settings WHERE name LIKE 'pgaudit.%' ORDER BY name;
```

Read the effective values for this connection. Check role and database overrides using a representative login. A pending restart indicates a configuration change awaiting restart. An empty extension query describes only this database. Check package availability, preload state, extension version and actual event output independently.

## 5. pgAudit scope and tradeoffs

Common pgAudit session audit classes include `READ`, `WRITE`, `FUNCTION`, `ROLE`, `DDL`, `MISC`, and `MISC_SET` (consult the installed pgAudit release for exact options). Object auditing can narrow coverage using role-based object permissions. Audit volume can grow dramatically for high-throughput queries, and logged statements/parameters may include sensitive data.

### Configure a disposable pilot

1. Install a PostgreSQL 18 compatible pgAudit build. Preserve every existing shared_preload_libraries entry when adding pgaudit. Restart through the platform's maintenance procedure and check the active list.
2. Run `CREATE EXTENSION pgaudit` in each target database before enabling pgaudit.log. The event triggers add object information for DDL. Preloading alone can produce records with incomplete DDL details.
3. Start with the following pilot scope after installation. Reconnect and verify effective settings and representative events.

```conf
pgaudit.log = 'role,ddl'
pgaudit.log_parameter = off
```

ROLE covers privilege and role changes. DDL covers other schema changes. This scope leaves ordinary SELECT and data writes outside session audit coverage. Object auditing uses a designated audit role's privileges to select relations and operations. Test new relations and changes to those grants.

Native log_parameter_max_length and log_parameter_max_length_on_error control bind values on different logging paths. Zero suppresses the respective bind values. SQL literals, error details and separate audit records may still expose data. Test with synthetic values, restrict raw access and review every destination.

## 6. Security events to monitor

- Repeated failed authentication from the same identity/source or many identities.
- New superuser, replication or BYPASSRLS privileges; changes to role membership and default privileges.
- `GRANT`, `REVOKE`, `ALTER ROLE`, `CREATE ROLE`, `DROP ROLE` and object ownership changes.
- `ALTER TABLE ... DISABLE ROW LEVEL SECURITY`, RLS policy changes and SECURITY DEFINER function modifications.
- Changes to `pg_hba.conf`, TLS files, logging settings and `shared_preload_libraries`.
- Unusual bulk reads, unexpected data exports, `COPY` activity and high-volume errors.
- Logging gaps, agent failures, clock skew, disk-full conditions and missing audit data.

For every alert, define baseline, severity, environment, identity, source, time window, suppression and an actionable runbook. Distinguish authorized migrations from unauthorized changes.

## 7. Investigation workflow

1. Establish incident scope, detection time and affected PostgreSQL cluster.
2. Preserve raw log files and centralized copies with timestamps, checksums and access controls.
3. Correlate PostgreSQL session/process identifiers, client address, application_name, database, authenticated role and SQLSTATE with proxy/app/host logs.
4. Inspect current `pg_roles`, `pg_auth_members`, `pg_policies`, `pg_default_acl`, `pg_stat_activity` and schema ownership; current catalog state is **not** historical proof of what happened.
5. Determine whether a privileged change, failed login, exfiltration or RLS bypass occurred. Avoid printing credentials or sensitive query parameters in shared tickets.
6. Contain using approved credential rotation, network restrictions or role changes, preserving a break-glass path.
7. Verify containment, restore approved grants/policies and document timeline, evidence gaps and follow-up actions.

## 8. Operational failure modes

| Symptom | Likely cause | Response |
|---|---|---|
| No audit entries | pgAudit not loaded, wrong scope, collector failure | Check preload, extension, GUC and pipeline |
| Excessive audit volume | Broad READ/WRITE/all logging | Preserve mandatory events, scale delivery and narrow optional coverage with approval |
| Missing client identity | Pooler or incomplete log prefix | Correlate proxy/application identity |
| Audit events arrive late | Collector backpressure | Check queue, disk and ingest delay |
| Authentication errors spike | Credential rotation, attack or bad rollout | Correlate sources and recent changes |
| Logs expose sensitive values | Broad statement/parameter logging | Restrict access, adjust capture and retention |
| Disk pressure from logs | Rotation/retention failure | Restore rotation, offload securely, preserve evidence |

## 9. Production acceptance and rollback

Define event coverage, required retention, central log delivery SLO, alert response owner, least-privilege access and evidence integrity. Pilot changes in a lab, measure event volume and performance, then roll out gradually. Rollback should restore previous GUCs and pipeline routing without deleting existing audit evidence. Log setting changes may require reload or restart depending on `pg_settings.context`.

A slow collector can block backends under load. Monitor write latency, free space, forwarding backlog and the age of the last expected test event. Rotation alone does not enforce retention. Verify retrieval and expiry against policy.

## 10. Hands-on lab

The [Chapter 054 lab](../labs/054-postgresql-auditing-logging-and-security-monitoring-lab.md) generates transactional role and DDL events with a temporary logging setting. Check server logs, pgAudit records, alert routing and downstream delivery separately.

**Acceptance:** required security events are observable, correctly attributed, delivered centrally and retained; alert tests distinguish authorized from suspicious changes.

## Official references

- [Error reporting and logging](https://www.postgresql.org/docs/18/runtime-config-logging.html)
- [Effective configuration](https://www.postgresql.org/docs/18/view-pg-settings.html)
- [Monitoring statistics](https://www.postgresql.org/docs/18/monitoring-stats.html)
- [pgAudit project](https://github.com/pgaudit/pgaudit)
- [Database roles](https://www.postgresql.org/docs/18/user-manag.html)

### Additional primary sources

- [PostgreSQL 18 · pg_default_acl](https://www.postgresql.org/docs/18/catalog-pg-default-acl.html)
- [PostgreSQL 18 · pg_auth_members](https://www.postgresql.org/docs/18/catalog-pg-auth-members.html)
- [PostgreSQL 18 · pg_extension](https://www.postgresql.org/docs/18/catalog-pg-extension.html)
- [PostgreSQL 18 · pg_roles](https://www.postgresql.org/docs/18/view-pg-roles.html)
- [PostgreSQL 18 · pg_policies](https://www.postgresql.org/docs/18/view-pg-policies.html)
- [PostgreSQL 18 · pg_hba](https://www.postgresql.org/docs/18/auth-pg-hba-conf.html)

[Previous · 053](053-postgresql-row-level-security-and-secure-application-access.md) · [Course index](../README.md) · [Lab 054](../labs/054-postgresql-auditing-logging-and-security-monitoring-lab.md) · [Next · 055 — PostgreSQL Security Hardening and Access Control Acceptance Lab](055-postgresql-security-hardening-and-access-control-acceptance-lab.md)
