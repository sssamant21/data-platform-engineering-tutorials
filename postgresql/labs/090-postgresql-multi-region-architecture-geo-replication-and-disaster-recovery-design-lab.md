# Chapter 090 — Multi-Region Architecture, Geo-Replication and DR Design Lab

**PostgreSQL 18 · Disposable two-cluster simulation or tabletop · [Partial test results](../REVIEW-081-090.md) · Acceptance pending**

## 1. Safety

Do not promote, fence or reconfigure a production PostgreSQL instance for this lab. Use isolated disposable primary/standby clusters, or complete a documented tabletop if infrastructure is unavailable. Avoid presenting two containers on one host as a genuine regional fault-isolation test.

## 2. Define recovery objectives

Specify target RPO, RTO, acceptable write downtime, source-region outage assumptions, application routing method, approval roles, backup retention and disaster declaration criteria. Identify source and DR failure domains and independent dependencies.

### Worked tabletop with synthetic evidence

Assume synchronized UTC clocks, a 30-second RPO and a 10-minute RTO. A serial test client records committed operation IDs in a durable independent ledger. Each operation represents all work in this simplified example. Preserve actual production evidence separately.

| UTC | Event |
|---|---|
| 11:59:40 | Last contiguous recovered operation 104 acknowledged |
| 11:59:55 | Operation 105 acknowledged but absent after recovery |
| 12:00:00 | Application unavailable |
| 12:01:00 | Incident declared |
| 12:03:00 | Independent fence confirmed and loss assessment approved |
| 12:04:00 | Promotion starts |
| 12:04:30 | Database leaves recovery |
| 12:08:30 | Application write, read-back and service checks pass |

The verified recovery point is 20 seconds before disruption. One acknowledged operation is missing. The observed 20-second exposure is within the 30-second RPO. The 510-second interruption is within the 600-second RTO with 90 seconds to spare. Starting at declaration would understate the outage by 60 seconds. Both time objectives pass under these assumptions, but a separate zero-loss requirement would fail. Promotion itself took 30 seconds. If the ledger is incomplete or acknowledgments are ambiguous, mark the loss assessment NOT VERIFIED. Never infer a recovery point from the largest ID alone. Compare complete committed sets and separately investigate uncertain retries.

## 3. Architecture review

Complete [090 architecture matrix](../labs/dr/090-multi-region-architecture-matrix.csv) for physical async, physical sync, logical replication and backup/PITR options. Include latency, data loss, recovery time, cost, operational complexity and provider support.

## 4. Build or inspect disposable replication

For self-managed test instances, initialize a standby from a consistent base backup, configure replication TLS and access, and verify streaming. Run [090 inspection SQL](../labs/sql/090-geo-replication-inspect.sql) on each node; standby-only and primary-only queries are separated by role. Capture primary/standby LSNs, WAL slots, archiving, lag and UTC time.

Run each sample in a fresh connection. Record endpoint identity, physical cluster system identifier and timeline history from the authorized HA inventory or control tools. The receiver timeline alone cannot establish ancestry. Compare directly connected peers using the correct application name and controller mapping. Redact host, slot and topology identifiers before sharing. The inspection intentionally omits connection strings and archive commands. Test actual archive retrieval on the isolated restore target.

## 5. Model regional disconnection

Use a controlled test-network isolation only in the disposable lab. Observe WAL backlog, slot growth, archive behavior and recovery after reconnection. Use a fixed-duration interruption and a documented reconnect procedure. Set disk, slot, lag and application stop limits in advance. Keep the management path available and stop the workload on a breach. Compare two primary wal_bytes samples over elapsed seconds only if identity, role and reset time are unchanged. Estimate catch-up using the chapter example. Confirm actual backlog drains and archive continuity survives. Use an independently persisted acknowledgment ledger to measure the recovery point. Never assume replay timestamp difference on an idle primary equals true replication delay.

## 6. Promotion and fencing tabletop

Follow [090 regional failover runbook](../labs/dr/090-regional-failover-runbook.md). Before promotion, require independent evidence that the original primary cannot accept writes. If fencing is not demonstrable, **STOP** and mark the failover gate NOT VERIFIED. A tabletop cannot prove fencing effectiveness.

Repeat the tabletop with only DNS switched and no verified fence. The required outcome is STOP before promotion even if the RTO will expire. Repeat with a promotion timeout. Determine writer state through the controller before any further action. Repeated promotion requests or a second candidate could create competing writers.

## 7. Failback planning

Document how to preserve the old primary for investigation, identify timeline divergence, reseed/rewind only when supported, reestablish a standby and perform a controlled switchover. Verify backup protection in the new active region.

## 8. Acceptance

Complete [090 scorecard](../labs/acceptance/090-multi-region-dr-scorecard.csv). Record measured promotion time, RPO evidence, application smoke tests, single-writer proof, routing and backup restore evidence. Mark regional isolation and live fencing NOT VERIFIED if not exercised.

**Full lab acceptance** remains pending.

[Return to Chapter 090](../chapters/090-postgresql-multi-region-architecture-geo-replication-and-disaster-recovery-design.md) · [Course index](../README.md)
