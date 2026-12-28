# Chapter 098 — PostgreSQL Reliability Automation, Continuous Validation and Operational Excellence

**Track:** PostgreSQL DBRE/SRE | **Baseline:** PostgreSQL 18 | **Status:** Linux collector tested. Operational acceptance pending

## 1. Mission

Build a safe, repeatable PostgreSQL reliability validation system that collects evidence, evaluates acceptance gates, detects drift and triggers human-reviewed remediation. Integrate [Chapter 095 ORR](095-postgresql-enterprise-reliability-and-operational-readiness-review.md), [Chapter 096 incident command](096-postgresql-enterprise-incident-response-escalation-and-operational-command.md) and [Chapter 097 RCA/COA](097-postgresql-production-incident-simulation-root-cause-analysis-and-corrective-actions.md).

**Rule:** automated validation is not automated authority to terminate sessions, fail over, delete backups or change production configuration.

## 2. Reliability control loop

| State | Criteria | Response |
|---|---|---|
| PASS | Current, complete evidence satisfies the approved control | Retain the result until expiry or a material change |
| WARN | Evidence shows a defined warning threshold crossed | Notify the owner and investigate the trend |
| FAIL | A measured requirement is breached | Escalate and preserve evidence |
| UNKNOWN | Evidence is absent, stale, incomplete or from the wrong endpoint | Alert on the evidence gap and block dependent approval |

A collector failure and a service failure are distinct. A missed run fails the collection requirement and leaves current service health unknown. Keep prior confirmed breaches open until resolved.

Each control needs an owner, collection frequency, target, evidence location, last verified time and escalation. Treat missing metrics as UNKNOWN rather than PASS.

## 3. Continuous validation domains

| Domain | Automated evidence | Human acceptance |
|---|---|---|
| Availability | Role, replication sender/receiver, connection checks | Actual failover and fencing drill |
| Recoverability | Backup age, archive status, restore-job evidence | Verified isolated restore and PITR |
| Performance | p95/p99, pool wait, deadlocks, temp files, I/O | Workload and SLO review |
| Capacity | Storage growth, WAL retention, connections, CPU, IOPS | Forecast and headroom decision |
| Configuration | Approved baseline versus observed settings | Change approval and drift resolution |
| Security | TLS, role/privilege inventory, patch version | Access review, secret rotation, compliance |
| Data integrity | Reconciliation and anomaly tests | Business owner validation |
| Operations | Alert paging, runbook links, incident COAs | Drill and independent signoff |

## 4. Automation design principles

- **Read-only by default:** SQL uses catalog/statistics views and no mutation.
- **Least privilege:** monitoring identity has only necessary permissions; use approved `pg_monitor` where required.
- **Timeouts:** The runner supplies session settings through `PGOPTIONS` at connection startup. Statement timing begins when the server receives the command, and `lock_timeout` applies to each lock acquisition. Neither bounds DNS resolution or connection establishment. The client connection timeout and outer job deadline serve separate purposes.
- **Idempotency:** reruns create new timestamped evidence, not conflicting database changes.
- **Separation:** evidence collector cannot approve or execute production failover.
- **Failure transparency:** nonzero exit, missing output, stale evidence and authentication errors are FAIL/UNKNOWN, never silent success.
- **Data minimization:** do not store query literals, secrets, connection strings or PII in published artifacts.
- **Environment allowlist** — enforce approved endpoint, database, identity and network access in the job configuration. The script checks inputs but cannot establish authorization.
- **Retention:** store evidence securely with audit controls and expiry policy.

## 5. Read-only SQL controls

Run [098 reliability validation SQL](../labs/sql/098-reliability-validation.sql) against PostgreSQL 18. It samples database health, activity, autovacuum, replication, slots and archive. Interpret counters using `stats_reset` and multiple time samples; a single snapshot cannot establish rates or SLO compliance.

A non-superuser login can still have powerful memberships. Review inherited grants and effective permissions separately. Compare server_ip and server_port with the intended endpoint. Check has_read_all_stats before interpreting other sessions. A successful collection may have restricted visibility or empty views. Check the expected role and replication topology before evaluating stream health. Never interpret a missing receiver as zero lag. Separate server restarts and statistics resets before computing counter deltas. The ssl setting alone cannot establish connection encryption.

Not all metrics are available from SQL. Integrate application telemetry, cloud host metrics, backup/restore tool logs, IAM/KMS probes and independent regional monitoring.

## 6. PowerShell evidence runner

Use the [PowerShell runner](../labs/scripts/098-run-reliability-validation.ps1) as a child process with trusted PostgreSQL 18 client tools on PATH. Provision a private output directory first. Use a restricted passfile or approved secret provider. This example assumes a verified local lab and runs from the repository root.

```powershell
$env:PGHOST = "127.0.0.1"
$env:PGPORT = "5432"
$env:PGDATABASE = "postgres"
$env:PGUSER = "monitor"
pwsh -NoProfile -NonInteractive -File ./postgresql/labs/scripts/098-run-reliability-validation.ps1 -SqlPath ./postgresql/labs/sql/098-reliability-validation.sql -OutputDirectory ./evidence/pg098
if ($LASTEXITCODE -ne 0) { throw "Collection failed. Health UNKNOWN." }
```

Manual SQL can expose limited visibility for diagnosis. The scheduled runner passes require_activity_stats=on and fails before the report starts unless pg_read_all_stats privileges are immediately available to the login. This check protects the cross-session activity breakdown. It does not authorize access or establish service health.

The runner requires one explicit host, numeric port, simple database name and login. It rejects PGSERVICE and PGHOSTADDR overrides. For remote TLS collection, use a DNS name covered by the server certificate, set `PGSSLMODE=verify-full` and point `PGSSLROOTCERT` to the approved trust file. Set `PGGSSENCMODE=disable` when this test specifically requires TLS, since GSS encryption can otherwise take precedence. These settings belong to the deployment profile. The runner does not enforce them. The process uses a five-second connection timeout, 15-second statement timeout, three-second lock timeout and a 60-second wait for psql after sending the script. Configure a separate scheduler deadline for the entire job including startup and filesystem operations.

The runner reads the SQL once, normalizes CRLF to LF, verifies its UTF-8 SHA-256 digest and sends the same text to psql. Review SQL and the pinned digest together when making changes. Protect the runner itself through code review and deployment access controls. A read-only transaction alone does not constrain arbitrary psql client commands.

Only a zero exit and a nonempty report bracketed by both expected markers permit a final file. The runner writes a unique partial file and renames it within the directory. Ignore partial files and investigate abandoned ones. Raw client errors are excluded from reports. Use restricted server logs and the reported failure stage for investigation. Evidence includes operational identifiers and must remain private.

## 7. CI/CD and scheduling

The schedule and scorecard use separate ID columns. For example, scheduled control AUTO02 checks replication, while acceptance gate AUTO02 checks successful runner execution. Use the schedule’s `gate_ids` column to find the relevant gates. Preserve the run ID and scope when linking evidence. A scheduled run can contribute to a gate without proving all its requirements.

Schedule read-only checks at an appropriate frequency with concurrency limits and secrets injected at runtime. Add policy-as-code checks for required evidence files, stale timestamps and reviewer approvals. Keep destructive recovery drills in a separate explicitly approved workflow.

Do not run production restore tests on production databases. Schedule isolated restores, replay tests, application smoke tests and DR drills on independent infrastructure.

## 8. Alerting and reliability reviews

Alert on failed collector runs, archive errors, unhealthy replication, excessive WAL retention, backup age, failed isolated restore and missed acceptance gates. Link each alert to runbook, owner and escalation. Use weekly reviews for trend and drift, monthly reviews for risk closure, and periodic disaster recovery exercises based on policy.

## 9. Continuous improvement

Feed incident and RCA corrective actions into automated checks. For each action capture a regression test, expected outcome, evidence, owner and independent verifier. An action is not closed until the failure mode has been retested and the improvement measured.

## 10. Failure and safety scenarios

- Collector credentials expire: exit nonzero, alert, no false PASS.
- Monitoring server unreachable: evidence marked UNKNOWN, preserve last known timestamp.
- Replication receiver absent: investigate role and topology before escalation.
- Archive failure rises: inspect archive durability and disk headroom; do not delete WAL.
- Backup catalog healthy but restore fails: mark recoverability FAIL.
- Configuration drift appears: open change review; do not auto-restart PostgreSQL.
- Regional partition: no automatic promotion without fencing proof.

## 11. Lab and acceptance

Use [Chapter 098 lab](../labs/098-postgresql-reliability-automation-continuous-validation-and-operational-excellence-lab.md), [SQL checks](../labs/sql/098-reliability-validation.sql), [PowerShell runner](../labs/scripts/098-run-reliability-validation.ps1), [validation schedule](../labs/automation/098-reliability-validation-schedule.csv) and [acceptance scorecard](../labs/acceptance/098-reliability-automation-scorecard.csv).

**PASS:** collector runs safely with evidence, errors fail closed, owners and alerts are defined, restore/DR validation is independently verified, and corrective actions are regression-tested. Linux collector tested. Windows and operational acceptance pending.

## References

- <https://www.postgresql.org/docs/18/app-psql.html>
- <https://www.postgresql.org/docs/18/libpq-envars.html>
- <https://www.postgresql.org/docs/18/libpq-ssl.html>

- <https://www.postgresql.org/docs/18/monitoring-stats.html>
- <https://www.postgresql.org/docs/18/runtime-config-client.html>
- <https://www.postgresql.org/docs/18/continuous-archiving.html>
- <https://www.postgresql.org/docs/18/high-availability.html>

### Additional primary sources

- [PostgreSQL 18 · pg_monitor](https://www.postgresql.org/docs/18/predefined-roles.html)
- [PostgreSQL 18 · connection options and timeout](https://www.postgresql.org/docs/18/libpq-connect.html)

[Previous · 097](097-postgresql-production-incident-simulation-root-cause-analysis-and-corrective-actions.md) · [Course index](../README.md) · [Lab 098](../labs/098-postgresql-reliability-automation-continuous-validation-and-operational-excellence-lab.md) · [Next · 099 — PostgreSQL Enterprise Reliability Engineering and Operational Acceptance Project](099-postgresql-enterprise-reliability-engineering-and-operational-acceptance-project.md)
