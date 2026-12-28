# Chapter 091 — PostgreSQL Cross-Region Failover, Fencing and Split-Brain Prevention

**Track:** PostgreSQL DBRE/SRE | **Baseline:** PostgreSQL 18 | **Status:** [Partial test results](../REVIEW-091-100.md) · Operational acceptance pending

## 1. Mission

Turn [Chapter 090 multi-region DR design](090-postgresql-multi-region-architecture-geo-replication-and-disaster-recovery-design.md) into a safe operational failover protocol. Prevent dual-writer divergence during partial outages, distinguish loss of visibility from loss of the primary, and demonstrate recovery within agreed RPO/RTO.

**Safety invariant:** the old primary must be conclusively fenced from writes before promoting a remote standby. DNS changes, failed pings, expired connections and a region timeout do not by themselves prove fencing.

## 2. Failure states and decisions

| Observation | Decision | Required action |
|---|---|---|
| Writer authority, fencing or recovery point is uncertain | STOP | Keep new writes paused and escalate |
| All preconditions verified for one candidate | ELIGIBLE | Recheck evidence and obtain the designated controller's approval before one promotion request |
| Promotion outcome unknown | RECONCILE | Keep traffic blocked and query the original operation and candidate |
| Two writers may have accepted changes | CONTAIN | Isolate both write paths and preserve both histories |
| One confirmed leader with old writer fenced | VALIDATE | Run a controlled canary before reopening traffic |
| Former primary returns | QUARANTINE | Maintain isolation through investigation and standby rebuild |

Treat eligibility as a decision to request approval. The failure matrix is a tabletop aid and cannot authorize a promotion.

## 3. Split-brain failure modes

- Network partition isolates DR observer while the old primary continues accepting writes.
- Automated HA controllers in different regions independently elect leaders without shared quorum.
- Connection pools or DNS caches continue routing to the former primary.
- An old primary restarts automatically after promotion and resumes writing.
- Stale cloud API responses or expired fencing credentials lead to false success.
- Logical replication conflicts or multi-writer application patterns create divergent histories.

Physical PostgreSQL streaming replication is **not** a distributed consensus protocol. Promotion alone cannot guarantee global single-writer authority.

## 4. Fencing mechanisms and trust

| Control | Strength | Limitation |
|---|---|---|
| Infrastructure power-off / instance isolation | Strong when independently verified | Cloud control-plane failure may block action |
| Storage/network isolation | Can block old writer from clients or durable storage | Must cover all write paths and bypass routes |
| Quorum-based HA with DCS lease | Coordinates leadership and failover | Requires correctly designed quorum and fencing behavior |
| Database read-only setting | Weak as sole fencing | A writable primary can override a read-only transaction default |
| DNS or load balancer switch | Routing mitigation only | Stale clients and direct connections remain |
| Application write-disable | Useful supplementary control | Cannot guarantee database-level fencing alone |

Use a trusted authority that cannot issue simultaneous valid writer grants to both regions. Validate lease expiration, fencing ordering, control-plane reachability, clock assumptions and operational override permissions. Never rely on a single health-check result.

### Evidence that expires

Record the immutable identity of the old writer, replacement instances, affected storage, controller term or lease generation, observation time and independent verifier. An accepted power-off request does not prove shutdown. Confirm the resulting state and that auto-restart, replacement and competing local promotions remain inhibited. A second view of the same cached API response adds no independent evidence.

Recheck immediately before promotion and again before opening writes. If the controller generation changes, the instance is replaced, evidence exceeds its approved freshness interval or quorum disappears, hold the operation and repeat verification. A leadership lease is effective only if an isolated former leader reliably loses write capability before another leader can write.

## 5. Replication eligibility and data-loss decision

On the original primary, `pg_stat_replication` exposes sent, write, flush and replay LSNs for connected standbys. On a standby, `pg_stat_wal_receiver` and receive/replay LSNs show its progress. A standby may have received WAL that is not yet replayed; promotion replays available WAL before becoming writable.

Capture candidate timeline, receive/replay positions, WAL archive continuity and latest verified application transaction marker. If the primary is unavailable, the true latest committed LSN may be unknown. State uncertainty rather than claiming zero data loss.

Compare positions only on the same physical cluster with compatible timeline history. On the sender, subtract reported standby flush from local flush to estimate a possible durability gap. Subtract standby replay from standby flush to measure reported durable WAL awaiting replay. Feedback may be stale and archive replay may advance beyond streamed WAL. Neither byte distance identifies lost business transactions.

Measure recovery point age from disruption back to the last contiguous recoverable business checkpoint. Compare an independent ledger of acknowledged operations against recovered IDs. Separate missing acknowledged operations from requests whose commit outcome is unknown. A maximum ID can hide gaps. Unknown exposure blocks this exercise even if a decision-maker acknowledges the uncertainty.

## 6. Automatic versus manual failover

Automated failover is acceptable only with tested quorum, fencing, bounded promotion eligibility, routing integration and failure-mode coverage. Cross-region DR often uses a human-approved promotion because partition ambiguity and potential data loss require business decisions. Test simultaneous controller failure and partial network partitions, not only clean instance shutdown.

## 7. Pre-promotion STOP gates

1. Incident commander and failover authority identified.
2. Old primary fencing completed and independently verified.
3. Direct, pooled and privileged write paths to old primary blocked.
4. Candidate standby is healthy, consistent and has required WAL.
5. Recovery point exposure bounded, within policy and approved by the data owner.
6. DR region capacity, secrets, extensions, networking and monitoring ready.
7. Backup/archive recovery alternative available.
8. Application routing plan and abort/escalation path approved.

If any critical gate fails, **do not promote**; escalate through the incident command process.

## 8. Controlled promotion sequence

For an approved disposable self-managed standby only, a promotion may be initiated through `pg_ctl promote` or the supported HA operator. In production use the HA/controller/provider interface to preserve authority and state.

Submit one request through the designated authority and record its operation ID. A pg_ctl wait timeout can leave the operation running. A nonwaiting pg_promote call can report successful signaling before promotion finishes. If the result is ambiguous, keep the fence and traffic hold in place. Reconcile the controller operation, leadership term, candidate role and timeline. Never start a second promotion or release the old writer on the strength of a timeout.

After confirmation, follow this sequence.

1. Match the current controller grant to the intended candidate. Confirm recovery ended and record timeline history. A false pg_is_in_recovery() result alone cannot establish exclusive writer authority.
2. Recheck fencing and synchronous acknowledgment paths. Drain stale pools and block scheduled jobs until validation succeeds.
3. Permit only an isolated application canary. Commit a unique marker and read it through a fresh writer connection. Reconcile uncertain outcomes by marker before considering any retry.
4. Open traffic gradually after confirming sole authority, correct routing and canary success. Monitor errors, p95/p99 latency and downstream consumers. Verify new timeline archiving, standby protection and backups.

If both histories may contain writes, stop admission to both sides, isolate them through the control plane and preserve snapshots, WAL, timeline history and acknowledgment records. Escalate to incident command and data owners. Do not select a winner by numeric LSN or overwrite either history before reconciling divergent transactions.

## 9. Old-primary return and failback

Treat the old primary as **quarantined**. Never restart it as a second writer. Preserve forensic snapshots and timeline history. Evaluate `pg_rewind` prerequisites (including WAL availability and required checksums or `wal_log_hints`) or rebuild from a fresh base backup. Rejoin as a standby only after validation. For rewind, verify common ancestry, full_page_writes enabled, checksums or wal_log_hints active before divergence, and the required WAL back to the preceding checkpoint. Confirm the target is the isolated former writer and the source is the authoritative new writer. Verify standby configuration before restart. If prerequisites cannot be established, rebuild after preserving and reconciling evidence. A later planned switchover requires a separate approval, write-drain, synchronization and routing procedure.

## 10. Observability and alerting

Alert on competing writer claims, failed fencing, lost quorum, stale leases, replication disconnect, growing lag, WAL slot retention, archive failure, stale routing, and DR capacity. Distinguish informational replica disconnect alerts from permission to promote.

Measure:
- Detection time and incident declaration time.
- Fencing completion and independent verification time.
- Promotion duration and application routing recovery.
- Application errors, throughput and tail latency.
- Missing business transaction markers, RPO and RTO.
- Time to restore HA, backups and replica protection.

## 11. Failure injection and recovery

Use a disposable topology to simulate: clean primary stop, network partition, delayed standby replay, fencing API failure, stale pooler route, and former-primary reappearance. For each scenario record the **decision from section 2** and verify that two writers never served concurrently. During an uncertain transfer, zero writers preserves the safety invariant while service downtime continues. Require exactly one authorized writer before reopening traffic. Never test fencing by disconnecting production infrastructure.

## 12. Lab and acceptance

Use [Chapter 091 lab](../labs/091-postgresql-cross-region-failover-fencing-and-split-brain-prevention-lab.md), [read-only failover preflight SQL](../labs/sql/091-failover-fencing-preflight.sql), [failure injection matrix](../labs/dr/091-failover-failure-matrix.csv), [single-writer runbook](../labs/dr/091-single-writer-failover-runbook.md), and [acceptance scorecard](../labs/acceptance/091-failover-fencing-scorecard.csv).

**PASS requires:** independently verified fencing, one authoritative writer, bounded and approved data-loss exposure, application read/write recovery, tested routing and safe old-primary quarantine. Full exercise acceptance remains pending.

## References

- <https://www.postgresql.org/docs/18/functions-admin.html>
- <https://www.postgresql.org/docs/18/warm-standby.html>

- <https://www.postgresql.org/docs/18/warm-standby-failover.html>
- <https://www.postgresql.org/docs/18/monitoring-stats.html>
- <https://www.postgresql.org/docs/18/app-pg-ctl.html>
- <https://www.postgresql.org/docs/18/app-pgrewind.html>
- <https://www.postgresql.org/docs/18/high-availability.html>

[Previous · 090](090-postgresql-multi-region-architecture-geo-replication-and-disaster-recovery-design.md) · [Course index](../README.md) · [Lab 091](../labs/091-postgresql-cross-region-failover-fencing-and-split-brain-prevention-lab.md) · [Next · 092 — PostgreSQL Cross-Region Backup, Restore and Disaster Recovery Automation](092-postgresql-cross-region-backup-restore-and-disaster-recovery-automation.md)
