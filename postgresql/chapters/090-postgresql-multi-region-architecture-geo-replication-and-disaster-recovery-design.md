# Chapter 090 — PostgreSQL Multi-Region Architecture, Geo-Replication and Disaster Recovery Design

**Track:** PostgreSQL DBRE/SRE | **Baseline:** PostgreSQL 18 | **Status:** [Partial test results](../REVIEW-081-090.md) · Acceptance pending

## 1. Mission

Design a PostgreSQL architecture that survives a regional failure with explicitly agreed RPO/RTO, an authoritative writer, verified replication, recoverable backups, and an executable failover/failback runbook. This chapter extends earlier streaming replication, HA, backup/PITR and operational acceptance chapters.

**Safety invariant:** never promote a remote standby until independent evidence proves the former writer and competing promotion paths are fenced. A network partition is not proof that the old primary has stopped accepting writes.

## 2. Reference architecture

| Function | Region A during normal service | Region B during normal service |
|---|---|---|
| Application | Active pool and write endpoint | Standby services with write traffic blocked |
| Database | Primary and local HA standby | Asynchronous physical standby with capacity for peak load |
| Recovery | Base backups and continuous WAL archive | Independently accessible copies, keys and restore infrastructure |
| Control | One authority for promotion and fencing across both regions | Authority must remain usable after loss of A |

The primary sends WAL directly to both standbys in this design. If the local HA standby takes over, verify that B follows the new writer on the correct timeline and that the new source can supply the required WAL.

Separate regional compute, storage, networking, IAM, secrets, monitoring and backup failure domains where practical. A second AZ is not a second region.

## 3. Define RPO and RTO before choosing replication

- **Recovery point objective (RPO)** limits how far back the recovered state may fall relative to the disruption. Record missing acknowledged business operations separately.
- **Recovery time objective (RTO)** limits elapsed time from service disruption to validated application service. Include detection, declaration, fencing, promotion, routing and application verification. Track incident declaration and database promotion as separate milestones. Apply the same start and end events to streaming, logical migration and backup recovery. Starting at detection leaves the undetected outage out of the measurement.
- **Recovery consistency:** require an explicit policy for transactions committed in the old region but absent from the promoted standby.

Asynchronous physical replication usually permits some data loss at region failure. Synchronous cross-region replication can reduce the commit-loss window but increases write latency and may reduce availability when the remote region is unreachable. PostgreSQL synchronous settings and application commit behavior must be validated for the chosen durability guarantee.

## 4. Replication choices

| Design | Advantages | Tradeoffs |
|---|---|---|
| Physical streaming replication | Whole-cluster WAL-based standby; efficient DR | Same major PostgreSQL version; standby read-only; failover coordination |
| Logical replication | Selected tables, schema flexibility, migration use cases | DDL/sequences/roles not automatically fully covered; conflict/consistency planning |
| WAL archive + base backups | PITR and independent recovery | Restore and replay can exceed tight RTO |
| Managed cross-region replica | Provider-integrated deployment | Service-specific lag, promotion and pricing behavior |
| Application-level multi-writer | Potential locality | Not native PostgreSQL physical DR; requires conflict resolution |

A cross-region replica is **not** a substitute for independently tested backups. Logical replication is not a transparent full-cluster DR replacement.

### Which region acknowledged the commit?

With synchronous replication configured, `synchronous_commit=on` waits for durable flush on the required synchronous standbys. `remote_apply` also waits for replay. `remote_write` can acknowledge before remote durable flush. The modes `local` and `off` do not wait for a remote copy. An empty `synchronous_standby_names` provides no remote acknowledgment guarantee.

For example, `ANY 1 (local_ha, remote_dr)` allows the local standby alone to acknowledge. Loss of Region A can still lose acknowledged transactions. Requiring the remote standby specifically can stall synchronous commits during a WAN outage. Verify the membership, actual application transaction settings and behavior after local failover before assigning a regional durability guarantee. A monitoring session reports its own settings.

## 5. PostgreSQL physical DR prerequisites

Confirm `wal_level=replica` or higher, `max_wal_senders`, `max_replication_slots`, network/TLS, `pg_hba.conf`, replication identity and correct standby bootstrap using `pg_basebackup` or a supported provider/operator method. Configure `primary_conninfo`, `primary_slot_name` where applicable, `standby.signal`, and a robust WAL archive/restore path.

Replication slots can prevent required WAL removal but may fill disk if the consumer stalls. Use capacity alarms and a recovery procedure; `max_slot_wal_keep_size` can cap retention at the cost of standby catch-up failure.

## 6. Network and latency budget

Estimate round-trip latency, throughput and failure behavior between regions. Account for TLS, DNS, routing, bandwidth, WAL bursts, large transactions, archive delivery, and storage write throughput in the DR region. For synchronous replication, evaluate commit latency at p95/p99 and the effect of remote disconnection on availability.

```text
Required sustained replication bandwidth
  > peak WAL generation rate × safety factor
WAL retention exposure
  ≈ WAL generation rate × maximum expected disconnect duration
```

For a steady 20 MiB/s WAL stream, one hour offline produces about 70.31 GiB of backlog. If end-to-end replay sustains 50 MiB/s while new WAL continues at 20 MiB/s, the net drain rate is 30 MiB/s and catch-up takes about 40 minutes. At or below 20 MiB/s the backlog cannot drain under that load. Measure transport, flush and replay bottlenecks independently. Verify retained segments or archive access before relying on catch-up.

## 7. Observability and lag interpretation

Inspect `pg_stat_replication` on the primary, `pg_stat_wal_receiver` on the standby, `pg_last_wal_receive_lsn()`, `pg_last_wal_replay_lsn()`, `pg_last_xact_replay_timestamp()`, WAL archive status and slots.

`pg_wal_lsn_diff` measures byte differences; timestamp-based replay delay can be misleading on an idle primary. Differentiate send, write, flush and replay positions, and distinguish byte backlog from recovery time. With a successful full inventory, a missing expected sender row means there is no matching direct sender at that instant. Restricted visibility can hide fields needed to identify a peer. Treat a failed query or an unidentifiable peer as an evidence gap.

Compare LSNs only for the same physical cluster and compatible timeline history. A primary flush position ahead of a reported standby flush indicates a possible durability gap. A standby flush ahead of replay indicates unapplied WAL that may still be recovered. Neither distance counts lost commits. Streaming receive positions exclude archive-only recovery. Record sample age, feedback delay and archive continuity. Do not subtract unrelated timeline positions or convert byte lag directly to seconds of data loss.

## 8. Fencing and single-writer promotion

Promotion workflow must enforce:

1. Incident commander declares regional failover with evidence.
2. Block incoming writes and suspend competing promotions. Independently fence the former writer using infrastructure controls or an enforced lease that stops writes on loss of authority.
3. Verify isolation survives restart and covers existing sessions, direct connections, jobs and local HA candidates. DNS or routing changes alone are insufficient.
4. Record timeline, durable WAL and acknowledged-operation evidence. If loss is unknown or exceeds policy, stop and escalate to the data owner and incident commander.
5. Promote eligible DR standby through supported HA/operator/provider process or `pg_ctl promote` on a self-managed standalone standby.
6. Verify recovery state changed, writable transactions work, required extensions/roles/config are present, and app traffic routes only to new primary.
7. Rebuild replication/backup protection in the new active region and monitor.

**Do not automatically promote on an isolated cross-region network timeout.** If fencing cannot be established, stop and escalate instead of risking split-brain.

## 9. Failback is a separate migration

The old primary must **not** simply restart as a writer. Determine divergence, preserve forensic backups, rebuild/reseed it as a standby of the new primary, or use a validated `pg_rewind` path when prerequisites are met. Confirm timeline history, replication slots, WAL availability, data reconciliation, extension parity, and routing. Plan a new controlled switchover only after catch-up and acceptance.

Before rewind, verify common ancestry, target checksums or wal_log_hints enabled before divergence, full_page_writes enabled, and access to the required WAL back to the checkpoint before divergence. Preserve divergent writes for reconciliation before modifying the target. Use the new writer as source and the isolated former primary as target. Confirm a clean target shutdown, review copied configuration and configure standby recovery before starting. Rebuild from a fresh base backup if prerequisites cannot be proven or rewind fails.

## 10. Backups and regional independence

Keep independent, encrypted, access-controlled backups and WAL archives in another failure domain; verify retention, immutability where required, key availability and periodic isolated restores. Confirm that control-plane credentials, DNS, KMS, object storage and monitoring remain usable during a source-region outage.

## 11. Failure-mode matrix

| Failure | Risk | Safe response |
|---|---|---|
| Region A unavailable | Writes lost or delayed; uncertain writer | Fence and verify before promotion |
| Inter-region partition | Both sides may appear alive | Quorum/fencing; no automatic dual promotion |
| Standby replay lag | Stale reads or longer recovery | Quantify backlog; compare alternate recovery |
| WAL slot growth | Primary disk full | Add headroom, repair consumer; no blind slot deletion |
| Archive outage | PITR gap | Repair archive; stop risky changes |
| DNS/control-plane failure | App routes to stale primary | Test TTL, routing, credentials and manual bypass |
| DR region capacity shortfall | RTO/latency failure | Provision and load-test DR capacity |
| Failback divergence | Conflicting transaction histories | Rebuild/reconcile, never rejoin as dual writer |

## 12. Lab and acceptance

Use [Chapter 090 DR design lab](../labs/090-postgresql-multi-region-architecture-geo-replication-and-disaster-recovery-design-lab.md), [read-only DR inspection SQL](../labs/sql/090-geo-replication-inspect.sql), [architecture decision matrix](../labs/dr/090-multi-region-architecture-matrix.csv), [failover runbook](../labs/dr/090-regional-failover-runbook.md), and [acceptance scorecard](../labs/acceptance/090-multi-region-dr-scorecard.csv).

**PASS requires:** approved RPO/RTO, replication and archive verification, independent backup restore, tested fencing, single-writer proof, timed promotion, application acceptance and safe failback. Full lab acceptance remains pending.

## References

- <https://www.postgresql.org/docs/18/app-pg-ctl.html>
- <https://www.postgresql.org/docs/18/runtime-config-replication.html>
- <https://www.postgresql.org/docs/18/logical-replication-restrictions.html>

- <https://www.postgresql.org/docs/18/runtime-config-wal.html>
- <https://www.postgresql.org/docs/18/warm-standby-failover.html>
- <https://www.postgresql.org/docs/18/functions-admin.html>

- <https://www.postgresql.org/docs/18/warm-standby.html>
- <https://www.postgresql.org/docs/18/high-availability.html>
- <https://www.postgresql.org/docs/18/logical-replication.html>
- <https://www.postgresql.org/docs/18/monitoring-stats.html>
- <https://www.postgresql.org/docs/18/app-pgbasebackup.html>
- <https://www.postgresql.org/docs/18/app-pgrewind.html>

[Previous · 089](089-postgresql-cloud-cost-governance-rightsizing-and-finops-acceptance-project.md) · [Course index](../README.md) · [Lab 090](../labs/090-postgresql-multi-region-architecture-geo-replication-and-disaster-recovery-design-lab.md) · [Next · 091 — PostgreSQL Cross-Region Failover, Fencing and Split-Brain Prevention](091-postgresql-cross-region-failover-fencing-and-split-brain-prevention.md)
