# Chapter 074 — PostgreSQL Cross-Region Replication, DR Cutover and Failback

**Track:** PostgreSQL DBRE/SRE | **Baseline:** PostgreSQL 18 | **Status:** [Partial PostgreSQL 18.7 evidence](../REVIEW-071-080.md)

## 1. Mission

Design, rehearse and operate cross-region PostgreSQL disaster recovery with measurable RPO/RTO, independently recoverable backups, safe cutover, transaction reconciliation and controlled failback. This chapter extends [Chapter 073 — Multi-Zone HA and DR Design](073-postgresql-multi-zone-high-availability-and-disaster-recovery-design.md) and [Chapter 066 — Backup and DR Acceptance](066-postgresql-backup-and-disaster-recovery-acceptance-lab.md).

## 2. Reference topology

```text
          Region A (active)                           Region B (DR)
   +-----------------------------+          +-----------------------------+
   | Primary + in-region HA      | --WAL--> | Async physical standby      |
   | Regional DCS / writer route |          | Separate recovery controls  |
   | WAL archive + backups       | --copy-> | Independent backup archive  |
   +-----------------------------+          +-----------------------------+
                    |                                      |
             Application writer endpoint / controlled DNS or proxy
                    |                                      |
             Monitoring, IAM, certificates, IaC, runbooks, incident command
```

Cross-region asynchronous replication usually avoids WAN commit latency, but recent acknowledged writes may be absent from Region B after a sudden loss of Region A. Streaming replication is not a substitute for immutable/offsite backups or PITR. Do not stretch a single quorum across distant regions without a reviewed failure-domain and latency model.

## 3. Recovery objectives and failure modes

| Scenario | Preferred response | Data-loss concern |
|---|---|---|
| Single instance failure | In-region HA failover | Depends on local replication |
| Single AZ failure | In-region HA if quorum survives | Depends on eligible standby |
| Regional outage | Assess recovery options and authorize DR only after fencing | Async WAL not yet durable in DR |
| Regional network partition | **Do not assume original region is dead** | Split-brain if both accept writes |
| Corruption / accidental delete | Isolated PITR or backup restore | Replication propagates bad writes |
| Archive or DR standby lag | Repair replication/archive | DR RPO may be out of policy |
| Original region returns | Controlled rejoin/failback | Divergent WAL timelines |

Specify **RPO** (maximum acceptable lost committed data) and **RTO** (time to restore usable application service) for regional DR separately from local HA.

## 4. Cross-region replication setup

A physical standby can be initialized with a verified `pg_basebackup -R` and a dedicated replication role. Use protected credentials, TLS, tightly scoped `pg_hba.conf`, independent storage and a unique standby `application_name`. The standby needs sufficient CPU, disk, IOPS, WAN throughput and WAL retention for catch-up.

Illustrative settings, **not production sizing defaults**:

```conf
wal_level = replica
max_wal_senders = 10
max_replication_slots = 10
wal_keep_size = '256MB'
```

A physical replication slot can protect required WAL but may exhaust the source disk when DR is unreachable. `max_slot_wal_keep_size` bounds retention at checkpoints but can invalidate a lagging slot. A lost slot cannot resume. Check whether retained or archived WAL covers the entire gap on the correct history. Arrange a replacement slot and verify continuous replay through the handoff. Reseed if the gap cannot be bridged. Archive completed WAL independently and verify restore continuity.

Use a new empty target on separate storage. Inspect the standby.signal and connection settings produced by -R before startup. If using a Patroni standby cluster, its local leader can hold the regional lock while PostgreSQL remains in recovery. This lock does not transfer global write authority. Arrange the named upstream slot on the source cluster and verify it follows local primary changes.

Check the archive path in **both** directions. With archive_mode=on, a standby does not archive received segments during recovery. If the standby must archive replayed or streamed WAL itself, review archive_mode=always and a separate destination. Prevent overwriting different content under the same name. Verify the old timeline, history files and new WAL are independently retrievable after promotion.

## 5. Inspect RPO exposure

On Region A primary:

```sql
SELECT application_name,state,sync_state,
       sent_lsn,write_lsn,flush_lsn,replay_lsn,
       pg_wal_lsn_diff(pg_current_wal_flush_lsn(),flush_lsn) AS remote_flush_gap_bytes
FROM pg_stat_replication;
```

On Region B standby:

```sql
SELECT pg_is_in_recovery(),pg_last_wal_receive_lsn(),
       pg_last_wal_replay_lsn(),pg_last_xact_replay_timestamp();
```

Compare LSNs only for the same WAL history/timeline and understand each node's role. Byte lag is **not** a direct number of lost transactions or seconds of RPO. `pg_last_xact_replay_timestamp()` can look stale when idle. Track commit markers, generation rate, WAN delay, archive freshness and last durable/replayed WAL. See [074 inspection SQL](../labs/sql/074-cross-region-dr-inspect.sql).

Match the sender to the expected direct peer. A cascading link requires inspection at every hop. Sender feedback can be stale. A missing row means the gap cannot be calculated from that view. Check the receiver identity and timeline. Streaming receive position tracks WAL synced to disk by streaming. Replay may also consume archived WAL, so it can advance without fresh streaming evidence.

For example, on a common branch the source flush is 0/5000000, remote flush is 0/4800000 and remote replay is 0/4400000. The measured remote flush gap is 8 MiB. Another 4 MiB is already flushed remotely but awaits replay. Counting all 12 MiB as lost would overstate the evidence. Reconcile request IDs after recovery.

Run the planned barrier check while the direct stream still exists. Even when both LSNs reach the barrier, require replay to be unpaused and read the exact marker in a fresh snapshot. If the timeline differs or the stream disappears, stop and verify the history before retrying. A previously successful check cannot establish current authority.

## 6. DR cutover decision and authorization

### Planned move

Freeze writers, drain in-flight work and resolve prepared transactions through their owners. Use a logged table and commit a unique final marker with local WAL flush guaranteed by the approved commit mode (for example, `synchronous_commit=on`). Require a successful acknowledgment before sampling the source flush LSN in the same session. With asynchronous commit the flush position could still precede the marker. On the direct streaming candidate verify common ancestry, receipt and replay through that barrier and visibility of the exact marker. Keep the freeze in place. Another business write invalidates the check. A gap blocks the planned move. Complete the exclusion and promotion checks below.

### Sudden regional loss

1. Declare regional incident, identify incident commander and freeze conflicting automation.
2. Verify whether Region A is actually unavailable or merely unreachable from Region B.
3. **Fence Region A** through an independent authority. Cover every possible writer, local promotion automation, restart paths and direct clients. If exclusion cannot be proved, keep routes closed and escalate.
4. Record the last trusted source evidence and its age. Verify candidate ancestry, durable WAL, replay, archives and consistent recovery. The original final flush may be unknowable. Record unknown exposure explicitly.
5. Compare potential loss with the agreed recovery point objective. Escalate unknown or excessive exposure to the designated decision owner. Require a documented decision under the loss policy before proceeding.
6. Promote **exactly one** DR candidate through the supported orchestrator; record timeline and promotion time.
7. Verify the new timeline, leader authorization, effective synchronous policy and available acknowledgers. Change the writer endpoint and invalidate stale pools/sessions. Verify old routing cannot send writes to Region A.
8. Reconcile ambiguous COMMIT outcomes using idempotency keys; validate critical tables and application transactions.
9. Restore DR-region redundancy, archive continuity, backups and monitoring. Measure achieved RPO/RTO.

**Never promote Region B merely because a health check cannot reach Region A.** Network partitions can leave Region A writable.

If promotion times out, track the original operation to a definitive outcome. Maintain isolation, avoid a second request and keep traffic gated. Abort back to A only if the controller proves no pending transfer and A remains the sole authorized writer. After B is promoted, recover forward on B.

## 7. Data reconciliation

A client timeout during COMMIT does not prove rollback. Maintain stable request/transaction identifiers, query the authoritative new primary for outcomes, and reconcile source events against downstream queues/CDC consumers. Capture an application-specific consistency report before re-enabling write-heavy jobs. Do not replay all failed requests blindly.

## 8. Controlled failback to Region A

Failback is **not** a reverse DNS change. Once Region B accepts writes, its timeline is authoritative. Before moving back:

1. Restore Region A infrastructure while keeping former primary stopped/fenced.
2. Decide whether `pg_rewind` is safe (required WAL, checksums or wal_log_hints, full_page_writes, compatible system ID/timeline) or rebuild Region A from a new base backup from Region B.
3. Start Region A as a **standby of Region B**, not as an independent primary.
4. Verify WAL receive/replay catch-up, backup/archive configuration, replication slots and capacity.
5. Repeat the planned move with the roles reversed. Freeze B and generate a new marker on B's current timeline. Require A to replay through this new barrier and show the row. Retire B's write authority and independently verify fencing before promoting A.
6. Update routing and credentials; reconcile transactions and verify application health.
7. Restore standby redundancy and backups in both regions, and capture final evidence.

Preserve divergent data before overwriting A. B is the rewind source and the stopped former writer A is the target. Checksums or wal_log_hints must cover the relevant history. Check target WAL back to the checkpoint before divergence and source WAL for recovery. Review copied configuration, upstream connection, standby.signal and slots before managed startup. If prerequisites fail or rewind is interrupted, keep A isolated and rebuild from a verified B backup.

## 9. Observability and alerts

Monitor regional leader/fencing status, WAN connectivity, receive/flush/replay LSNs, WAL bytes/sec, slots and `safe_wal_size`, archive failures, backup freshness, proxy backend, DNS/client reconnection, application synthetic writes, regional capacity, IAM/key availability and achieved RPO/RTO. Alert on **time to disk exhaustion** and DR replication falling outside approved data-loss policy.

## 10. Failure modes and safe actions

| Symptom | Risk | Response |
|---|---|---|
| DR standby disconnected | Increasing potential data loss | Restore WAN/receiver, check WAL availability |
| Replication slot retains excessive WAL | Source disk exhaustion | Repair consumer, add headroom; do not blindly drop slot |
| Slot `wal_status=lost` | Slot unusable | Verify retained or archived WAL and arrange a replacement slot. Rebuild if continuity cannot be recovered |
| Region A status uncertain | Dual-writer risk | No DR promotion until fencing is proven |
| DR promoted but app fails | RTO not achieved | Inspect routing, secrets, pools, dependencies |
| Region A returns as old primary | Timeline divergence | Keep fenced; rewind or rebuild |
| Backups unavailable in DR | No independent recoverability | Repair archive/backup chain before declaring readiness |

## 11. Hands-on lab and acceptance

Use [Chapter 074 lab](../labs/074-postgresql-cross-region-replication-dr-cutover-and-failback-lab.md), [inspection SQL](../labs/sql/074-cross-region-dr-inspect.sql) and [DR cutover scorecard](../labs/acceptance/074-cross-region-dr-scorecard.csv).

**PASS requires:** independent fencing evidence, one writable region, verified DR candidate, measured RPO/RTO, application routing and transaction reconciliation, regional backup/PITR continuity, safe rejoin/failback and no unexplained data divergence. If the lab uses simulated regions or lacks fencing, mark physical regional resilience and fencing **NOT VERIFIED**.

**Full acceptance remains pending.**

## References

- <https://www.postgresql.org/docs/18/runtime-config-wal.html>

- <https://www.postgresql.org/docs/18/warm-standby.html>
- <https://www.postgresql.org/docs/18/warm-standby-failover.html>
- <https://www.postgresql.org/docs/18/continuous-archiving.html>
- <https://www.postgresql.org/docs/18/app-pgrewind.html>
- <https://www.postgresql.org/docs/18/functions-admin.html>
- <https://www.postgresql.org/docs/18/monitoring-stats.html>
- <https://www.postgresql.org/docs/18/view-pg-replication-slots.html>
- <https://www.postgresql.org/docs/18/app-pgbasebackup.html>
- <https://patroni.readthedocs.io/en/latest/standby_cluster.html>

[Previous · 073](073-postgresql-multi-zone-high-availability-and-disaster-recovery-design.md) · [Course index](../README.md) · [Lab 074](../labs/074-postgresql-cross-region-replication-dr-cutover-and-failback-lab.md) · [Next · 075 — PostgreSQL High Availability and Disaster Recovery Acceptance Project](075-postgresql-high-availability-and-disaster-recovery-acceptance-project.md)
