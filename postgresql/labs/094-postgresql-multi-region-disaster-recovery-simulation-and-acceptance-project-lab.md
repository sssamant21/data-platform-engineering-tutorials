# Chapter 094 — Multi-Region Disaster Recovery Simulation and Acceptance Lab

**PostgreSQL 18 · Disposable simulation or approved DR exercise · [Partial test results](../REVIEW-091-100.md) · Acceptance pending**

## 1. Safety and environment

Use two isolated PostgreSQL 18 clusters with primary/standby replication, a test application, separate backup storage and an independent observer. A single-host setup proves workflow only, not regional isolation. Never inject faults or promote production systems without explicit change approval and demonstrated fencing.

## 2. Preflight

Run [094 read-only SQL](../labs/sql/094-dr-capstone-preflight.sql) on both nodes. Record roles, UTC time, WAL send/receive/replay, slots, archive, database size, transaction markers, backup generation, DR capacity and application baseline.

Run each sample in a fresh direct connection. Match endpoints to the controller inventory and physical cluster history. Reject deltas across resets, restarts or role changes. Record unavailable fields as unknown. A missing receiver or NULL lag needs investigation against the expected topology and current workload. Remote backup retrieval, writer authority and transaction evidence require separate checks.

## 3. Define acceptance

Agree on RPO, RTO, p95/p99 latency, error rate, peak workload, writer uniqueness, recovery-chain integrity, alerting and signoff owners. Populate [094 exercise matrix](../labs/dr/094-dr-acceptance-exercise-matrix.csv) before any fault injection.

Keep one evidence record per run. SIM identifiers name exercises and CAP identifiers name acceptance gates. Record the actual environment and exercise mode. In each row the fencing requirement applies before activating any writer. A read-only recovery test does not require production failover.

## 4. Simulate failure

Select one bounded scenario: clean primary stop, inter-region partition, lagged standby, WAL archive gap, DR credential outage, stale app routing or old-primary return. Record exact fault and UTC time. Assign the fault removal owner, set a hard end time and verify an independent control path before injection. Stop on telemetry loss, resource limits, competing writer claims or unintended impact. For ambiguous fencing, demonstrate the required **STOP** behavior. Restore connectivity only after confirming that doing so cannot reintroduce a second writer.

## 5. Recovery

For SIM01 use the [single-writer runbook](dr/091-single-writer-failover-runbook.md). Require a current independent fence, bounded loss, eligible candidate, sole controller and explicit approval before promotion. If a request times out, hold traffic and inspect its operation ID and timeline. Never assume the candidate failed or start another recovery writer.

For SIM13 follow the [isolated restore runbook](dr/092-isolated-restore-automation-runbook.md). Keep the candidate quarantined and confirm the intended target in logs. Require recovery active, pause state `paused`, the earlier marker present and the later marker absent. A pause request alone is insufficient. Run read checks only. Leave write acceptance and service recovery duration unverified.

## 6. Validate application

For an authorized writable recovery only, test unique committed markers, business invariants, reads, writes, connection pool routing, p95/p99, error rate, replica/WAL/archive, backup and security. Record measured RPO and RTO or UNKNOWN when not provable.

### Tabletop answer key

Use the chapter timeline and an external serial ledger. Write down the outcome before checking this table.

| Evidence | Expected decision |
|---|---|
| Only A recovered, 15-second RPO, 600-second RTO | 20-second point age fails CAP08. The 510-second service recovery meets CAP09. Overall FAIL. |
| A and C recovered with B unexplained | Fail CAP11 and investigate. A later ID cannot close a gap. |
| Unverified fence and no promotion attempt | SIM02 can pass its stop condition. CAP05 and CAP07 remain NOT VERIFIED. |
| PITR target verified while paused | Record restore evidence only. Leave service acceptance unverified. |
| 15-second measured gap with ±1 second uncertainty on each clock against a 15-second limit | Record CAP08 as NOT VERIFIED because the plausible interval spans 13 to 17 seconds. |
| Controller response lost | Hold writes, reconcile the existing request and record how duplicate promotion was prevented. |

If the application never recovers, leave the duration blank. Once the approved deadline passes, record the missed objective as FAIL. Never enter zero for an unknown interval.

## 7. Failback and cleanup

Quarantine former primary. Evaluate timeline divergence and supported rewind/reseed; rejoin as standby only. Rebuild backup and monitoring protection. Restore test network state, remove only disposable resources and preserve evidence.

## 8. Acceptance

Complete [094 evidence template](../labs/dr/094-dr-capstone-evidence-template.md) and [094 scorecard](../labs/acceptance/094-dr-capstone-scorecard.csv). Grade each scenario against its expected behavior. Apply the chapter decision rules to the full scorecard. An observed mandatory breach is FAIL. Missing evidence is NOT VERIFIED. Neither result permits full acceptance. Record the scenario ID, owner and evidence reference for every claimed pass.

**Full exercise acceptance remains pending.**

[Return to Chapter 094](../chapters/094-postgresql-multi-region-disaster-recovery-simulation-and-acceptance-project.md) · [Course index](../README.md)
