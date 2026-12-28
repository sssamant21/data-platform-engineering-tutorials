# Chapter 096 — Enterprise Incident Response, Escalation and Operational Command Lab

**PostgreSQL 18 · Disposable simulation · [Partial test results](../REVIEW-091-100.md) · Acceptance pending**

## 1. Safety and setup

Use an isolated PostgreSQL 18 test database with a test application. No production session termination, network isolation or destructive incident injection is authorized. Assign incident commander, DBRE, SRE, communications lead and scribe before the drill.

## 2. Define the incident

Choose a bounded scenario: lock contention, connection saturation, high query latency, archive failure or replica lag. Define synthetic application SLO, SEV trigger, abort condition, escalation contacts and communication cadence.

### Reproduce a blocked update

Use three direct psql sessions A, B and C on a fresh disposable PostgreSQL 18 writer named ch096_lab. Use the same restricted fixture owner with schema creation rights. Enable autocommit, verify the endpoint against the lab inventory and run this check in every session. Stop on an unexpected database, server version, role or recovery state. Record the three PIDs and backend start times privately. Use fresh connections with the default READ COMMITTED isolation for this exercise. A different isolation level or an outer transaction can change the result or when it becomes visible.

```sql
SELECT current_database(),current_user,inet_server_addr(),inet_server_port(),
       current_setting('server_version'),pg_is_in_recovery(),pg_backend_pid(),
       current_setting('transaction_isolation'),backend_start
FROM pg_stat_activity WHERE pid=pg_backend_pid();
```

In A create the synthetic fixture once. Stop on any error. Do not reuse an existing schema.

```sql
CREATE SCHEMA ch096_demo;
CREATE TABLE ch096_demo.balance (id integer PRIMARY KEY, units integer NOT NULL);
INSERT INTO ch096_demo.balance VALUES (1,100);
```

Prepare B and C before starting the timed portion. Agree in advance that the fixture owner can abort A at any time. In A run the following and leave the transaction open at the prompt.

```sql
BEGIN;
SET LOCAL idle_in_transaction_session_timeout = '90s';
SET LOCAL lock_timeout = '2s';
SET LOCAL statement_timeout = '5s';
UPDATE ch096_demo.balance SET units = units + 10 WHERE id = 1;
```

Immediately in B run one autocommit update. Keep the prompt open while B waits.

```sql
SET lock_timeout = '45s';
SET statement_timeout = '50s';
UPDATE ch096_demo.balance SET units = units + 1 WHERE id = 1 RETURNING units;
```

## 3. Detect and declare

Generate or simulate a monitored symptom in the disposable environment. Record alert UTC time, incident declaration, impact, affected workload, on-call acknowledgement and initial hypotheses in [096 timeline](../labs/incident/096-incident-command-timeline.csv).

## 4. Triage

Run [096 read-only SQL](../labs/sql/096-incident-command-triage.sql). Collect host/application/pooler metrics and recent change history. Distinguish database bottleneck from upstream client retries or network failures. Record wait-event and blocking evidence before changing anything.

In C run the inspection from the repository root with the psql command below while B waits. Use a fresh session if C already has an open transaction.

```text
\i postgresql/labs/sql/096-incident-command-triage.sql
```

Expect B to be active with a Lock wait and A in its blocker list. A should be idle in transaction with a null active query age. Capture the observation immediately. Match B to an ungranted request by PID and record waitstart if visible. The lock and activity queries run at different times. A cleared wait can disappear between them. If time is short, release A first and complete the paperwork afterward. If B times out or either connection drops, resolve A, check the committed value in C and record the actual outcome before any retry.

## 5. Approve mitigation

Document the smallest reversible action, expected effect, rollback, risk and approver. For a lock-contention lab, resolve the test transaction from its owning session rather than indiscriminately terminating backends. Do not perform production failover.

In A issue `ROLLBACK;` before B reaches its timeout. Confirm B completes successfully and returns 101. In C run a fresh query.

```sql
SELECT units FROM ch096_demo.balance WHERE id = 1;
```

Expect 101 because A discarded its ten-unit increase and B committed one unit. If B timed out and A rolled back, expect 100. An unconfirmed result requires reconciliation. Never repeat the increment blindly. Repeat the inspection to verify the blocking relationship cleared. Disconnect the lab clients after evidence collection and retire the disposable database through its usual teardown procedure.

## 6. Communicate and verify

Use [096 communications template](../labs/incident/096-incident-communications-template.md). Validate application read/write transactions, p95/p99, errors, pool health, WAL/replication/backup status and return to SLO.

Use a training channel or draft messages only. Rehearse an unanswered page and a commander handoff. The incoming commander must acknowledge responsibility and repeat the next action, stop condition and next update time. A single successful row update establishes fixture behavior only. Mark unmeasured service SLOs and missing backup or replica evidence NOT VERIFIED.

## 7. Post-incident review

Build a blameless timeline, distinguish confirmed facts from hypotheses, and assign preventive/detective corrective actions with owners and due dates.

## 8. Acceptance

Complete [096 scorecard](../labs/acceptance/096-incident-command-scorecard.csv). Mark drills not executed as NOT VERIFIED; do not infer production readiness from a tabletop.

**Full exercise acceptance remains pending.**

[Return to Chapter 096](../chapters/096-postgresql-enterprise-incident-response-escalation-and-operational-command.md) · [Course index](../README.md)
