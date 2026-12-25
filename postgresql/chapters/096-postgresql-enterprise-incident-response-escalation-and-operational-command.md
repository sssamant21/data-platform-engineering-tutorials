# Chapter 096 — PostgreSQL Enterprise Incident Response, Escalation and Operational Command

**Track:** PostgreSQL DBRE/SRE | **Baseline:** PostgreSQL 18 | **Status:** [Partial test results](../REVIEW-091-100.md) · Operational acceptance pending

## 1. Mission

Establish a reproducible enterprise incident response framework for PostgreSQL availability, latency, integrity, backup and replication incidents. Connect [Chapter 095 — Operational Readiness Review](095-postgresql-enterprise-reliability-and-operational-readiness-review.md) with production incident command, technical diagnosis, stakeholder communications, safe mitigations and post-incident learning.

**Rule:** restore customer service safely while protecting data integrity, preserving evidence and maintaining one incident commander and a single authoritative change log.

## 2. Incident severity and triggers

| Severity | Example impact | Response expectation |
|---|---|---|
| SEV1 | Broad outage, confirmed data loss, split-brain risk | Immediate incident command, executive/business escalation |
| SEV2 | Material latency, partial outage, replication/backup degradation | On-call response and coordinated mitigation |
| SEV3 | Limited impact, warning threshold or recoverable maintenance issue | Tracked response within team policy |

Severity thresholds, paging SLAs and communication cadence must be defined by the organization. Do not infer customer impact from one PostgreSQL metric alone.

## 3. Command roles and decision rights

- **Incident commander (IC):** sets severity, priorities, decisions, communication cadence and recovery declaration.
- **DBRE technical lead:** owns PostgreSQL diagnosis, data safety and database recovery plan.
- **SRE operations lead:** owns application SLO, telemetry, infrastructure, traffic and automation.
- **Communications lead:** sends factual, timestamped updates and manages stakeholder channels.
- **Scribe:** maintains UTC timeline, action owner, hypothesis, evidence and decision record.
- **Security/data owner:** approves sensitive data, access or integrity decisions where needed.
- **Business/application owner:** confirms user impact, transaction correctness and restoration.

A single person may fill multiple roles during a small incident, but role ownership must remain explicit.

If the primary responder does not acknowledge within the service's escalation window, page the designated backup and then the duty manager. Record dispatch, acknowledgment and who currently owns the decision. During handoff the outgoing commander briefs the incoming commander on impact, active changes, stop conditions and the next update. Record explicit acceptance and UTC time before transferring command.

## 4. Safe triage in the first 15 minutes

1. Acknowledge alert, identify affected application, environment and customer impact.
2. Open incident channel, ticket and UTC timeline; assign IC and technical lead.
3. Confirm database role and cluster topology before any write or failover operation.
4. Compare application p95/p99, errors, throughput and pool waits with database sessions, waits, locks, WAL, disk and host metrics.
5. Check recent deploys, config changes, ingestion/batch jobs and infrastructure events.
6. State working hypothesis, uncertainty, next check and mitigation owner.
7. Preserve pre-mitigation snapshots and avoid simultaneous uncontrolled changes.

Use [096 read-only SQL](../labs/sql/096-incident-command-triage.sql) for safe inspection; it does not replace host/cloud and application telemetry.

### Reading the triage report

Run the report in a fresh connection to the verified endpoint. Capture the external node identity, environment and collection time. The activity sample prioritizes heavyweight lock waits and excludes the observer. Limited privileges or the 50-row cap can hide a blocker. Never interpret a missing row as clearance to intervene.

- Transaction age measures time since the transaction began. Query age is meaningful for a currently active statement. State age measures time in the current state. None of these alone times a specific lock wait. For an outstanding heavyweight lock request, inspect `pg_locks.waitstart` on the ungranted row. It can briefly be NULL just after waiting begins. If the wait disappears before sampling, record that the duration is unknown.
- A blocker may hold a conflicting lock or be ahead in the wait queue. Follow the chain to the owner. A zero blocker PID denotes a prepared transaction. Escalate to the transaction coordinator and never signal PID zero.
- The lock summary covers the cluster. A process can appear in several groups, and a prepared transaction may lack a backend PID. Avoid summing the counts as a session total.
- Recheck in a fresh snapshot because locks can change during sampling. Avoid tight polling of pg_blocking_pids. Compare counters only on the same node and role across a continuous interval without a reset or restart.

## 5. Diagnosis by symptom

| Symptom | Investigate | Avoid |
|---|---|---|
| Query latency | Wait events, `pg_stat_statements`, plans, I/O, locks | Killing sessions without impact review |
| Connection exhaustion | Pooler, `pg_stat_activity`, max connections, client retries | Raising limits without memory model |
| Lock pileup | Blocking chain, long transactions, idle-in-transaction | Terminating unknown business transactions |
| WAL/disk growth | Slots, archiving, replication, checkpoints, storage | Deleting `pg_wal` files manually |
| Replica lag | Receive/replay positions, WAN, CPU/I/O, large transactions | Assuming lag bytes equal RPO seconds |
| Primary unavailable | Control plane, quorum, fencing, backup/DR | Promoting without single-writer proof |
| Data deletion/corruption | Scope, audit, backups/PITR, application reconciliation | Overwriting live data with unverified restore |

## 6. Mitigation safety hierarchy

Prefer reversible, scoped changes: rate limiting, reducing batch concurrency, pausing approved ingestion, fixing pooler retry storms, or cancelling a **known** runaway statement after ownership review. Escalate to session termination, config restart, storage changes or failover only with explicit risk assessment, approval and rollback.

Before considering a signal, independently recheck cluster, database, PID, backend start, transaction start, active query start, owner and blocking relationship. Stop if any identity or workload changed. A PID can be reused and a pooled session can start new work between observation and action. Prefer the owning client whenever possible.

The pg_cancel_backend function targets an active statement. An idle transaction has no active statement to cancel. Ask the owner to resolve the transaction according to its business outcome. Termination can abort uncommitted work and trigger retries. With the default zero timeout, a true pg_terminate_backend result proves only signal delivery. Verify session exit, wait clearance and application results separately. Reconcile uncertain commits by business ID before retrying. Keep signal commands out of the diagnostic script.

For an unavailable writer use the [single-writer runbook](../labs/dr/091-single-writer-failover-runbook.md). Block promotion if fencing or recovery exposure is uncertain. For suspected data loss preserve evidence and follow the [isolated restore procedure](../labs/dr/092-isolated-restore-automation-runbook.md).

## 7. Incident command cycle

The commander assigns one change owner. The scribe records the hypothesis and predicted result before execution. After the agreed observation interval, compare customer impact and safety metrics with the prediction. Stop further changes if evidence is missing, and invoke the approved fallback if the abort condition is reached.

For every change record owner, reason, expected result, abort threshold, exact UTC time, rollback and observed result. Freeze unrelated risky changes during SEV1/SEV2 unless required for recovery.

## 8. Communications and escalation

Provide a consistent update: current impact, start time, verified facts, mitigation in progress, uncertainty, next update and responsible team. Do not speculate on root cause or blame individuals. Escalate when RTO/SLO breach approaches, data integrity is uncertain, restore/failover is required, or the current team lacks permissions/authority.

### Example progress update

> 14:08 UTC · Checkout writes are delayed. In the last five minutes, 48 of 1,200 attempts timed out (4%). The normal timeout rate is 0.2%. DBRE confirmed a lock wait. The application owner is checking the transaction holding the lock. We are reconciling timed-out requests before retrying them. The next update is due at 14:15 UTC.

These figures are illustrative. A timeout describes a client observation. It does not establish whether the database committed the operation.

## 9. Recovery acceptance

Service is not recovered merely because PostgreSQL accepts connections. Verify successful application transactions, p95/p99, error rate, pool routing, business record correctness, replica health, WAL archiving, backup protection, monitoring and on-call ownership. Continue heightened monitoring after recovery and declare closure with the IC.

Record service disruption, detection, declaration, validated restoration and closure separately. Measure service recovery from disruption through application acceptance. Agree on the observation window and representative traffic before declaring success. If service resumes with degraded backup or replica protection, publish that residual risk and keep restoration of protection assigned. A post-incident review can follow operational closure. Track its corrective actions to verified completion.

## 10. Evidence and post-incident review

Capture timestamped dashboards, SQL outputs, logs, cloud events, changes, alerts, stakeholder updates and data recovery decisions. Redact secrets and customer data. PIR should include impact, timeline, contributing conditions, detection/response gaps, what helped, what delayed recovery, corrective actions, owners, due dates and verification plan. Avoid unsupported causal claims.

## 11. Practice scenarios

- Long-running transaction blocks critical writes.
- Connection pool retry storm saturates PostgreSQL.
- WAL archiver failure causes disk pressure.
- Replica lag during planned maintenance.
- Region failure with ambiguous fencing; expected decision **STOP**.
- Accidental deletion requiring isolated PITR and controlled data reconciliation.

Run only bounded failure injection in disposable environments.

## 12. Lab and acceptance

Use [Chapter 096 lab](../labs/096-postgresql-enterprise-incident-response-escalation-and-operational-command-lab.md), [read-only triage SQL](../labs/sql/096-incident-command-triage.sql), [incident timeline template](../labs/incident/096-incident-command-timeline.csv), [incident communications template](../labs/incident/096-incident-communications-template.md), and [acceptance scorecard](../labs/acceptance/096-incident-command-scorecard.csv).

**PASS requires:** clear IC, measured impact, evidence-based triage, approved reversible mitigation, customer/application recovery, communications, preserved timeline and assigned corrective actions. Full exercise acceptance remains pending.

## References

- <https://www.postgresql.org/docs/18/transaction-iso.html>

- <https://www.postgresql.org/docs/18/functions-info.html>
- <https://www.postgresql.org/docs/18/view-pg-locks.html>
- <https://www.postgresql.org/docs/18/runtime-config-client.html>

- <https://www.postgresql.org/docs/18/monitoring-stats.html>
- <https://www.postgresql.org/docs/18/functions-admin.html>
- <https://www.postgresql.org/docs/18/explicit-locking.html>
- <https://www.postgresql.org/docs/18/continuous-archiving.html>
- <https://www.postgresql.org/docs/18/high-availability.html>

### Additional primary sources

- [PostgreSQL 18 · pg_stat_statements](https://www.postgresql.org/docs/18/pgstatstatements.html)

[Previous · 095](095-postgresql-enterprise-reliability-and-operational-readiness-review.md) · [Course index](../README.md) · [Lab 096](../labs/096-postgresql-enterprise-incident-response-escalation-and-operational-command-lab.md) · [Next · 097 — PostgreSQL Production Incident Simulation, Root Cause Analysis and Corrective Actions](097-postgresql-production-incident-simulation-root-cause-analysis-and-corrective-actions.md)
