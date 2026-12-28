# Chapter 049 — Replication Failover, Rejoin and Timeline Recovery

**Track:** PostgreSQL DBRE/SRE · **Baseline:** PostgreSQL 18 · **Status:** [Partial PostgreSQL 18.7 results and remaining checks](../REVIEW-041-050.md)

## 1. Mission

Operate a PostgreSQL primary/standby failover safely: evaluate standby freshness, fence the failed primary, promote an approved candidate, recognize timeline divergence, and rejoin the old primary with `pg_rewind` or a fresh base backup. This chapter follows [Chapter 048 — Replication Lag, Standby Conflicts and Recovery Operations](048-replication-lag-standby-conflicts-and-recovery-operations.md).

## 2. Failover topology

A fence prevents a former writer from accepting changes, including after an unintended restart. Two servers accepting changes independently create split-brain. PostgreSQL cannot automatically merge those histories. **Verify the fence on A before promoting B.** Keep B isolated from application writes until its role and write path are verified.

| Phase | Node A | Node B | Proof to retain |
|---|---|---|---|
| Normal | Primary on timeline 7 | Standby following 7 | Cluster identifier, direct endpoints and replication state |
| Transition | Fenced, restart blocked | Selected standby | Fence evidence, replay boundary and decision record |
| Promoted | Still fenced | Sole writer on timeline 9 | Timeline history, direct role probe and committed test write |
| Rejoined | Standby following B | Sole writer | Receiver upstream, timeline, replay position and visible test write |

Timeline IDs need not be consecutive. Verify the parent and fork position in the new history file. A larger number alone cannot establish ancestry. A physical copy shares its system identifier with the source, so record separate machine and data directory identities.

## 3. Planned switchover versus unplanned failover

| Aspect | Planned switchover | Unplanned failover |
|---|---|---|
| Old primary | Can be quiesced cleanly | May be unreachable or ambiguous |
| Data-loss risk | Usually minimized with catch-up checks | Depends on surviving WAL, commit policy and records actually recovered |
| Fencing | Planned shutdown and write-routing block | Mandatory independent confirmation |
| Promotion | After verified synchronization | After candidate assessment and approval |
| Rejoin | Rewind or rebuild as appropriate | More likely to require divergence analysis |

For a planned change, stop new writes, drain in-flight transactions and background writers, then capture a committed marker and the primary flush position after it. Require replay through that position and marker visibility in a fresh snapshot before proceeding. Prevent writes from returning while stopping and fencing A.

For an outage, distinguish **durable receipt** from **replay**. WAL already flushed on a candidate may still be replayed. At promotion PostgreSQL uses immediately available local and archived WAL without reconnecting to the former primary. A large replay gap can increase recovery time. Transactions absent from all surviving WAL sources are at risk. If the last acknowledged transaction cannot be established, quantify what is known and record the remaining loss as unknown.

Check synchronous_standby_names, actual participating standbys and the commit settings used by the application. A quorum acknowledgment may have come from a different node. remote_write does not guarantee remote disk persistence. With synchronous replication, on waits for remote flush and remote_apply waits for replay. A session may override defaults. None of these settings proves that the chosen candidate contains every acknowledged transaction.

## 4. Candidate readiness and diagnostic SQL

Use the [primary](../labs/sql/049-primary.sql) and [standby](../labs/sql/049-standby.sql) scripts on direct endpoints. Both require PostgreSQL 18 and stop on the wrong role. The primary query records a durable position and the timeline encoded in the current WAL filename. Corroborate that observation with logs and the history file.

```sql
SELECT pg_is_in_recovery() AS in_recovery,
       CASE WHEN pg_is_in_recovery() THEN pg_get_wal_replay_pause_state() END AS pause_state,
       pg_last_wal_receive_lsn() AS stream_flush_lsn,
       pg_last_wal_replay_lsn() AS replay_lsn,
       pg_last_xact_replay_timestamp() AS last_replayed_xact_time;
```

Use this query on a standby. The pause function requires recovery. If the role changes during sampling, discard the observation and recheck the endpoint. A NULL pause state outside recovery cannot establish a healthy standby. The timestamp reflects a commit or abort record generated on the primary and can look stale during inactivity. The receive position covers streaming only. Archive replay can progress independently. After promotion, receive and replay positions can retain their final values from recovery. They do not track new writes on the promoted server. Switch to the primary-side query after verifying its role. A missing receiver after a primary outage is expected in some cases. Use logs, available WAL, replay movement and committed markers together. Resolve intentional delay or a recovery pause with the recovery owner before any decision.

**Candidate example.** A drained writer records 0/5000000. On that same history B has flushed 0/5000000 but replayed 0/4C00000, a 4 MiB replay gap. C has replayed everything it received through 0/4E00000 but still lacks 2 MiB relative to the reference. Neither is ready for the planned switch. Check B again after replay and verify the marker. These byte differences do not measure seconds or lost orders.

## 5. Safe promotion runbook

1. Declare the incident, identify the authoritative HA controller and freeze competing automation. Preserve monitoring and application evidence.
2. Block writes and independently fence the former primary. Confirm the outcome using the infrastructure or cluster control plane. DNS changes, a timeout or a failed ping cannot establish the fence. Stop if evidence is ambiguous.
3. Select one candidate using compatible timeline history, surviving WAL, health and expected loss. Record approval, the current backup path and any uncertainty.
4. Use the HA manager when it owns promotion. In a standalone lab, use one approved PostgreSQL promotion mechanism. A timeout leaves the outcome uncertain. Recheck the same endpoint, logs and controller state before any further action. Never promote another candidate on timeout.
5. Confirm recovery ended, inspect the new timeline and independently reconfirm A remains fenced. Verify a controlled application-role commit and read it back over a new connection. A server outside recovery can still reject writes.
6. Route clients only to B. Drain cached connections, check read routing and reconcile affected transactions. Verify archive delivery, new backups, synchronous standby requirements and physical and logical slot continuity.
7. Record disruption through validated service reopening for RTO. Compare recovered commits with the business ledger for RPO. Keep unknown values explicit. Rebuild redundancy before closing the incident.

## 6. Timeline divergence and pg_rewind

**Source B** is the authoritative new primary. **Target A** is the fenced, stopped former primary whose data directory may be changed. Preserve A and any divergent transactions before rewind. Rewind discards target-only changes. Reconcile those transactions separately with the data owner.

| Check | Evidence required |
|---|---|
| Identity | Compatible PostgreSQL 18 binaries and layout, same system identifier, verified common history and distinct storage |
| Change tracking | Target had checksums or wal_log_hints enabled before divergence, with full_page_writes on. Current settings alone cannot establish history |
| Target WAL | Rewind scans A’s WAL from the last checkpoint before divergence. Preserve its archive and history files |
| Source WAL | After rewind, A needs WAL from B’s history to replay to consistency. Ensure the required range remains available through restart |
| Safety | Confirm clean shutdown, fencing, protected target backup, correct paths and permissions, and separate recovery configuration |

The option `--restore-target-wal` can invoke A’s configured restore_command to retrieve missing target WAL. Review the command, credentials and archive namespace first. It does not supply the later source-side replay chain. The [lab dry run](../labs/049-replication-failover-rejoin-and-timeline-recovery-lab.md) uses `--no-ensure-shutdown` to refuse an unclean target. By default pg_rewind can invoke single-user crash recovery. Preserve evidence before any such recovery.

A successful dry run can report that no rewind is required. Record that outcome separately from an actual rewind that copies changed blocks. In either case, prove the rejoined node is following B with a fresh committed marker.

If the prerequisites are uncertain, rebuild from a verified backup of B. If a real rewind fails partway, quarantine the target and plan a fresh copy. Starting partially rewritten files can jeopardize recovery.

## 7. Rejoin and rollback decisions

1. Review configuration copied from B, including postgresql.auto.conf. Restore A’s own paths, ports, access rules, certificates and archive policy. Verify external tablespaces and prevent shared writable storage.
2. Before starting A, configure standby.signal, primary_conninfo pointing to B, the intended timeline and any required restore_command and replication slot. Remove conflicting recovery targets from the plan. Ensure the HA controller recognizes A only as a standby.
3. Allow the replication path while keeping A fenced from application writes. Verify A remains in recovery, receives from B on the intended timeline and replays through a fresh test commit. Confirm the row in a new read transaction on A.
4. Check other standbys and CDC consumers individually. Reopen eligible read paths only after validation. Returning the writer role to A requires a separate planned switchover. Never reverse routing to a divergent writer.

## 8. Troubleshooting

| Symptom | Risk | Safe response |
|---|---|---|
| Old primary intermittently reachable | Split-brain | Prove fencing before promotion |
| Candidate behind | Data loss | Quantify gap and obtain approval |
| `pg_rewind` lacks WAL | Incomplete rewind | Before modification, locate the correct WAL. After a partial failure, rebuild |
| Rewind prerequisites absent | Unsupported target reconciliation | Fresh base backup |
| Rejoined standby will not connect | Auth/slot/configuration | Inspect receiver logs and connection settings |
| Timeline mismatch | Wrong branch | Review timeline history and restore configuration |
| Applications writing to both | Divergent data | Stop writes, preserve evidence, incident escalation |

## 9. Monitoring and acceptance

Monitor leader identity, fencing status, WAL replay LSN, timeline transitions, slot health, replica catch-up, endpoint routing, application errors and last validated backup. Record measured RPO/RTO and explicit failover decision evidence.

[Chapter 049 lab](../labs/049-replication-failover-rejoin-and-timeline-recovery-lab.md) includes read-only primary/standby checks, a controlled tabletop, a dry-run `pg_rewind` worksheet and an isolated failover/rejoin checklist. No automatic promotion, rewind or production routing change is provided.

## Official references

- [Recovery and promotion functions](https://www.postgresql.org/docs/18/functions-admin.html)
- [Replication statistics](https://www.postgresql.org/docs/18/monitoring-stats.html)
- [Control data inspection](https://www.postgresql.org/docs/18/app-pgcontroldata.html)
- [Failover](https://www.postgresql.org/docs/18/warm-standby-failover.html)
- [pg_rewind](https://www.postgresql.org/docs/18/app-pgrewind.html)
- [Streaming replication](https://www.postgresql.org/docs/18/warm-standby.html)
- [Recovery configuration](https://www.postgresql.org/docs/18/runtime-config-wal.html)

[Previous · 048](048-replication-lag-standby-conflicts-and-recovery-operations.md) · [Course index](../README.md) · [Lab 049](../labs/049-replication-failover-rejoin-and-timeline-recovery-lab.md) · [Next · 050 — High Availability and Disaster Recovery Acceptance Project](050-high-availability-and-disaster-recovery-acceptance-project.md)
