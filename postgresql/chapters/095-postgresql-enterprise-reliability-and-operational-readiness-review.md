# Chapter 095 — PostgreSQL Enterprise Reliability and Operational Readiness Review

**Track:** PostgreSQL DBRE/SRE | **Baseline:** PostgreSQL 18 | **Status:** [Partial test results](../REVIEW-091-100.md) · Operational acceptance pending

## 1. Mission and decision

Perform an enterprise-grade operational readiness review (ORR) for a PostgreSQL service before production launch, major architecture change, or periodic reliability certification. Consolidate architecture, workload, availability, backups, security, observability, capacity, change controls and ownership.

**Rule:** a configuration value or completed checklist is not proof of operational readiness. Every mandatory gate needs evidence, a named accountable owner and an independent reviewer.

## 2. Review boundaries

Define the exact database cluster, application, environment, cloud region, version, data classification, RPO/RTO, SLO, service owner, DBA/DBRE, SRE, security, platform and business approver. Include direct and indirect dependencies: poolers, DNS, IAM, KMS, secrets, storage, monitoring, backups, CDC and upstream/downstream applications.

Use these decisions in order. A mandatory failure or evidence gap always takes precedence.

1. **NO-GO** if any mandatory gate lacks a current independently verified pass, a material risk is unresolved, an exception is invalid or required signoff is missing.
2. **CONDITIONAL GO** only when all mandatory gates pass and each remaining noncritical finding has an approved compensating control, owner, deadline, expiry and retest plan.
3. **GO** when all mandatory gates pass, all findings are closed and reviewers sign the decision.

A gate marked NOT VERIFIED records missing proof. A FAIL records a control that did not meet its objective. Both block launch. An expired exception requires a new decision before proceeding.


## 3. Architecture and ownership

Review topology, single-writer authority, failure domains, replica placement, storage class, network segmentation, dependency ownership and escalation paths. Capture current architecture diagram, infrastructure-as-code revision, CMDB/service catalog, on-call rota, runbook and change history.

## 4. Reliability scorecard

| Domain | Mandatory acceptance evidence |
|---|---|
| Availability | HA topology, failure detection, fencing, failover and application reconnection tested |
| Recoverability | Backup integrity, WAL continuity, isolated restore/PITR, measured RPO/RTO |
| Performance | Representative peak load, p95/p99, throughput, pool queue, error budget |
| Capacity | CPU, memory, storage, IOPS, WAL and connections with forecast/headroom |
| Data integrity | Constraints, consistency checks, CDC reconciliation, transaction semantics |
| Security | TLS, least privilege, secrets rotation, audit, patching, access review |
| Observability | Metrics, logs, tracing, alert ownership, tested paging and runbooks |
| Change safety | IaC drift review, rollout, rollback, maintenance windows, approvals |
| Lifecycle | VACUUM, bloat, index health, partitions, retention, version/extension support |
| DR | Independent region, fencing, restore, app cutover, safe failback |
| Governance | SLO, service owner, risk register, incident review and signoff |

## 5. Read-only PostgreSQL preflight

Run [095 ORR SQL](../labs/sql/095-enterprise-readiness-preflight.sql) with an approved monitoring role. It inventories role, version, database statistics, long sessions, replication, WAL archive, slots, autovacuum indicators, table size and configuration. Database SQL cannot independently verify host disk, cloud spend, IAM, encryption at rest, external backups, real application SLO or actual failover testing.

Collect timestamped snapshots and use statistics-reset-aware comparisons. A healthy snapshot cannot establish a 30-day availability target.

### Interpret the evidence

- A long-lived pooled connection can be healthy. Compare transaction age with active query age and investigate old idle transactions separately. The report lists up to 20 client sessions, prioritizing open transactions.
- The ssl setting shows server capability. The TLS query samples current TCP client sessions in this database and excludes the observer. No matching rows means no sample. Confirm client certificate and hostname verification settings, enforcement rules and both sides of a pooler separately. Review restricted visibility before interpreting missing values.
- The largest 25 tables are a diagnostic sample. Ranking may size every table, so schedule it outside frequent collection on large catalogs. Total relation bytes already include indexes and TOAST.
- Compare counters only across matching endpoints, roles and reset times. A NULL safe_wal_size can indicate a lost slot or unlimited retention. Check wal_status, configuration and physical disk space. An archiver success does not establish remote WAL continuity.

## 6. Service level and performance acceptance

Define application SLIs for availability, successful business transactions, p95/p99 latency, error rate and saturation. Verify peak and burst workloads, maintenance overlap, batch ingestion, connection pool limits and resource pressure. Review `pg_stat_statements` if enabled, slow query logs, lock contention, temp files, WAL and storage latency.

Reject average-only capacity assessments. Confirm failure-mode performance with one node/zone unavailable where applicable.

### Worked error budget

Suppose a 30-day request-based SLO requires 99.95% success. With 2,000,000 eligible requests, the budget allows 1,000 failures. At 1,200 failures the service achieves 99.94% and exceeds the budget by 200. Define retries, exclusions and eligible outcomes before collecting data. Under this example's mandatory SLO rule the decision is NO-GO even if current CPU and latency look healthy. A time-based availability objective needs a separate duration calculation.

## 7. Backup, HA and DR acceptance

Require a recent **successful isolated restore** and tested application recovery. Verify retention, WAL archiving, PITR target, immutable/independent backup copies and decryption access. For HA/DR, prove fencing, one authoritative writer, application routing and measured RPO/RTO. Unexecuted restore or failover tests are **NOT VERIFIED**, not PASS.

Use the [Chapter 094 acceptance project](094-postgresql-multi-region-disaster-recovery-simulation-and-acceptance-project.md) for recovery evidence. Permit a short interval with no writer during fencing. Require at most one authoritative writer throughout and exactly one when service resumes. Measure from disruption to application acceptance. Use the last contiguous verified recovery point and reconcile missing or uncertain business operations. Read-only PITR evidence alone cannot satisfy application write recovery.

## 8. Security and compliance

Inspect authentication policy, roles, privileges, default privileges, TLS, secrets storage, credential rotation, network policy, audit logging, data encryption, extensions, OS/PostgreSQL patch status and data retention. Confirm policy applicability and approvals. Do not publish credential, connection string, user PII or customer data in evidence.

## 9. Operations and maintenance

Validate vacuum/autovacuum health, transaction ID age, index and table growth, checkpoints, WAL slots, backup jobs, archive lag, configuration drift, version compatibility and maintenance automation. Confirm runbooks for disk-full, replication lag, blocking, connection exhaustion, backup failure, certificate expiration and failover.

## 10. Evidence, risk and remediation

Each finding must record:
- Control/gate ID, risk severity and blast radius.
- Expected state, observed state, evidence link and collection timestamp.
- Owner, remediation action, deadline, rollback and compensating controls.
- Retest evidence and independent closure approval.

Prioritize risks by customer impact and recovery difficulty. Never silently waive mandatory security, data-loss or writer-safety gates.

Tie each evidence item to the reviewed deployment revision and a UTC validity interval. Set expiry using the approved control policy before the meeting. Invalidate affected evidence after a material change even if its date is still current. Use an independent reviewer who can inspect the underlying artifacts. A different name in a CSV cannot establish independence. Compare each gate ID, domain and expected outcome with the reviewed template. An assessment that replaces an isolated recovery test with a backup job status has changed the control even if it retains the same gate ID.

## 11. ORR workflow

1. Register service scope, owners, approved SLO/RPO/RTO and architecture.
2. Gather SQL/host/cloud/application evidence and operational documents.
3. Complete [readiness checklist](../labs/acceptance/095-enterprise-readiness-scorecard.csv).
4. Conduct failure-mode tabletop and validate backup/restore, failover and alerting.
5. Assign and remediate findings; capture independent retest evidence.
6. Hold go/no-go review with DBRE, SRE, app, security and business owners.
7. Archive signed [ORR decision memo](../labs/acceptance/095-enterprise-readiness-decision-record.md).
8. Schedule periodic re-review and review after material changes/incidents.

## 12. Practical lab

Use [Chapter 095 lab](../labs/095-postgresql-enterprise-reliability-and-operational-readiness-review-lab.md), [read-only preflight SQL](../labs/sql/095-enterprise-readiness-preflight.sql), [risk register](../labs/acceptance/095-enterprise-risk-register.csv), [readiness scorecard](../labs/acceptance/095-enterprise-readiness-scorecard.csv), and [decision record](../labs/acceptance/095-enterprise-readiness-decision-record.md).

**PASS:** mandatory controls verified by current evidence, owners and independent approval. **Full exercise acceptance remains pending.**

## References

- <https://www.postgresql.org/docs/18/view-pg-replication-slots.html>
- <https://www.postgresql.org/docs/18/libpq-ssl.html>
- <https://www.postgresql.org/docs/18/functions-admin.html>

- <https://www.postgresql.org/docs/18/monitoring-stats.html>
- <https://www.postgresql.org/docs/18/continuous-archiving.html>
- <https://www.postgresql.org/docs/18/high-availability.html>
- <https://www.postgresql.org/docs/18/routine-vacuuming.html>
- <https://www.postgresql.org/docs/18/client-authentication.html>

### Additional primary sources

- [PostgreSQL 18 · pg_stat_statements](https://www.postgresql.org/docs/18/pgstatstatements.html)

[Previous · 094](094-postgresql-multi-region-disaster-recovery-simulation-and-acceptance-project.md) · [Course index](../README.md) · [Lab 095](../labs/095-postgresql-enterprise-reliability-and-operational-readiness-review-lab.md) · [Next · 096 — PostgreSQL Enterprise Incident Response, Escalation and Operational Command](096-postgresql-enterprise-incident-response-escalation-and-operational-command.md)
