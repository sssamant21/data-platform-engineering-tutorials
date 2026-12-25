# Chapter 097 — PostgreSQL Production Incident Simulation, Root Cause Analysis and Corrective Actions

**Track:** PostgreSQL DBRE/SRE | **Baseline:** PostgreSQL 18 | **Status:** PostgreSQL 18.7 lock drill verified. Application and incident command acceptance pending.

## 1. Mission

Rehearse a complete production-style PostgreSQL incident, from alert to application recovery, then produce a blameless, evidence-backed RCA and corrective action plan. Build on [Chapter 096 — Incident Response and Operational Command](096-postgresql-enterprise-incident-response-escalation-and-operational-command.md).

**Safety:** all fault injection must use an isolated disposable PostgreSQL instance. Read-only diagnostics may be used in production with approved privileges; cancellation, termination, failover and DDL require explicit change authorization.

## 2. Scenario: transaction blocking causes application timeouts

A transaction holds a row lock while a second application transaction attempts to update the same record. Waiting requests accumulate, client pools saturate, and p95/p99 latency and errors rise. This is a **simulated hypothesis** until supported by SQL and application evidence. The initiating long transaction is not automatically the root cause; missing transaction timeouts, retry storms, pool sizing, weak alerting and workflow design may contribute.

| Claim | Evidence needed |
|---|---|
| B waited for A | Timestamped blocker relationship and lock wait |
| B reached its lock timeout | Client error message, SQLSTATE and elapsed time |
| The pool saturated | Pool utilization, queue depth and connection acquisition delay |
| Customers experienced timeouts | Correlated request traces, eligible request count and observed failures |

The database drill covers the first two claims. Treat the remaining claims as hypotheses until the corresponding telemetry is available.

## 3. Learning outcomes

- Detect incident onset and measure customer-facing impact.
- Identify blocking sessions using `pg_stat_activity`, `pg_locks` and `pg_blocking_pids`.
- Correlate database wait events with application traces, pooler telemetry and deployments.
- Evaluate reversible mitigation and protect transaction integrity.
- Produce a UTC timeline separating observations, hypotheses, decisions and actions.
- Distinguish trigger, contributing conditions, detection gaps and systemic causes.
- Create corrective actions with owner, due date, measurable verification and rollback.
- Demonstrate recurrence prevention through repeat testing and alert acceptance.

## 4. Incident roles and severity

Assign incident commander, DBRE lead, SRE/application lead, communications owner and scribe. Define severity using real impact, not simply the number of blocked sessions. Confirm affected services, tenant scope, duration, error rate, p95/p99 and critical transaction success rate. Record an explicit next-update time and escalation thresholds.

## 5. Reproducible lab design

Use the [three-session exercise](../labs/097-postgresql-production-incident-simulation-root-cause-analysis-and-corrective-actions-lab.md) on a fresh disposable PostgreSQL 18 writer. A holds an uncommitted update, B attempts a conflicting update with a ten-second lock timeout, and C observes both sessions. A remains connected while the team changes one factor in the retest, the duration of its open transaction.

A row update commonly waits on the transaction ID of the current holder. Look for a Lock wait and confirm A appears in the blocker list for B. A missing tuple lock in pg_locks does not rule out row contention. Lock records and session counts measure different things. The report groups cluster-wide lock records separately from clients in the current database.

When A is idle in transaction, query_start describes the last statement. Use transaction age and state age to understand the open transaction. The report displays query age only for active statements. It limits the sample to 60 rows and calls pg_blocking_pids only for lock waiters. Restricted visibility, rapid state changes and sampling limits can hide relationships. Record uncertainty and avoid tight polling.

## 6. Detection and diagnosis workflow

1. Capture baseline application latency, errors, throughput, pool wait and active connections.
2. Start the bounded disposable fault and note UTC time.
3. Observe database wait events and blocker/waiter relationship.
4. Check recent releases, migrations, batch jobs and pool retries.
5. Establish evidence supporting or rejecting each hypothesis.
6. Request approval for the smallest scoped mitigation.
7. Execute, monitor, and roll back if acceptance fails.
8. Confirm app read/write recovery and database health.

A single `pg_stat_activity` snapshot is not a complete causal history; correlate with historical metrics, logs and traces.

## 7. Root cause analysis framework

Separate:
- **Impact:** what customers experienced and for how long.
- **Trigger:** immediate event that preceded degradation.
- **Mechanism:** how lock waits or retries produced latency.
- **Contributing conditions:** transaction duration, missing timeout, pool behavior, workload shape.
- **Detection gap:** why monitoring did not catch it sooner.
- **Response gap:** what slowed diagnosis or mitigation.
- **Evidence and uncertainty:** observed data, timestamps, alternative hypotheses and limits.

Use counterfactual checks: would the incident still occur if the long transaction ended promptly, or if pool retries were bounded? Do not attribute human fault without evidence.

### Worked finding

Use the client's elapsed time, the observed wait and the server error as separate evidence. Client elapsed time includes transport and execution, while `pg_locks.waitstart` refers to the current ungranted lock request. A timeout can remove that row before the next observation.

In the controlled run, B waited for A's transaction and returned a lock timeout. When A rolled back before B started, the same B statement succeeded. The experiment supports an open transaction as the immediate blocking mechanism. It does not establish why a real application would leave that transaction open. To test a suspected external API call inside a transaction, compare trace spans with transaction boundaries and replay the same request with the external call outside the transaction, preserving business consistency.

A lock timeout limits each acquisition attempt. A statement timeout bounds the statement. An idle-in-transaction timeout disconnects a session waiting for a client command within a transaction. It cannot bound an actively running statement.

## 8. Corrective and preventive actions

| Action type | Example | Acceptance test |
|---|---|---|
| Prevention | Limit idle time inside transactions with an approved `idle_in_transaction_session_timeout` policy | Long idle transactions terminated in disposable test without application regression |
| Prevention | Shorten transaction scope in application code | No sustained blocker under peak workload |
| Protection | Bounded pool sizes and retry jitter | No cascading retry storm in load test |
| Detection | Alert on blocked critical transactions and app p99 | Alert fires within policy and pages correct owner |
| Response | Blocking-chain runbook and scoped cancel/rollback | On-call identifies blocker within target time |
| Recovery | Application transaction reconciliation | No missing or duplicate critical updates |

Avoid deploying timeouts blindly: they can abort legitimate work. Validate with application owners and representative tests.

## 9. RCA evidence and publication

Use [RCA template](../labs/incident/097-blameless-rca-template.md), [incident event timeline](../labs/incident/097-incident-simulation-timeline.csv) and [COA tracker](../labs/incident/097-corrective-action-tracker.csv). Preserve original evidence, anonymize SQL samples and customer details, and explicitly label simulated values.

A corrective action is ready for closure only when its baseline, changed behavior, acceptance threshold, rollback plan, retest result and independent review are recorded. A shorter timeout can reduce wait duration while increasing failed requests. Compare successful business operations and retry volume before claiming improvement.

## 10. Acceptance gates

- Incident commander and severity established.
- Application impact quantified from real test metrics.
- Blocker/waiter chain observed and correlated with symptoms.
- Scoped mitigation approved, executed and measured.
- Database and application recover without integrity violations.
- RCA distinguishes facts, hypotheses and systemic contributors.
- Preventive, detective and recovery COAs assigned and verified.
- Repeat fault test demonstrates improvement.
- Independent reviewer signs off.

Use [097 scorecard](../labs/acceptance/097-incident-rca-scorecard.csv). An authored RCA without an executed drill is **NOT VERIFIED**.

## 11. References

- <https://www.postgresql.org/docs/18/app-psql.html>

- <https://www.postgresql.org/docs/18/functions-info.html>
- <https://www.postgresql.org/docs/18/view-pg-locks.html>
- <https://www.postgresql.org/docs/18/errcodes-appendix.html>

- <https://www.postgresql.org/docs/18/monitoring-stats.html>
- <https://www.postgresql.org/docs/18/explicit-locking.html>
- <https://www.postgresql.org/docs/18/runtime-config-client.html>
- <https://www.postgresql.org/docs/18/functions-admin.html>

[Previous · 096](096-postgresql-enterprise-incident-response-escalation-and-operational-command.md) · [Course index](../README.md) · [Lab 097](../labs/097-postgresql-production-incident-simulation-root-cause-analysis-and-corrective-actions-lab.md) · [Next · 098 — PostgreSQL Reliability Automation, Continuous Validation and Operational Excellence](098-postgresql-reliability-automation-continuous-validation-and-operational-excellence.md)
