# Chapter 050 — High Availability and Disaster Recovery Acceptance Project

**Track:** PostgreSQL DBRE/SRE · **Baseline:** PostgreSQL 18 · **Status:** [Partial PostgreSQL 18.7 results and remaining checks](../REVIEW-041-050.md)

## 1. Mission

Assess two different failures. High availability (HA) restores the writer after a node outage. Disaster recovery (DR) uses a physical backup and archived write-ahead log (WAL) to recover data from before a bad transaction. A healthy standby can replay the same damaging update, so test both paths.

## 2. Acceptance architecture

Use two independently reserved environments. This keeps the [Chapter 045 recovery fixture](../labs/045-point-in-time-recovery-and-disaster-recovery-lab.md) on its required Chapter 004 topology and the [Chapter 049 failover drill](../labs/049-replication-failover-rejoin-and-timeline-recovery-lab.md) on a pair whose roles may change. Do not promote a node controlled by the fixed-role Chapter 004 scripts.

| Exercise | Initial state | Required outcome |
|---|---|---|
| Point-in-time recovery (PITR) | Reserved source, completed full backup and continuous WAL archive | Isolated copy C reaches the named point, excludes the incident and accounts for valid later orders |
| HA failover | A serves writes and B follows A | A is fenced before B is promoted. After validation, only B receives application writes |
| Rejoin | A remains fenced and B owns the new timeline | A rejoins as a standby and replays a new B commit |

Keep the exercise ID, environment ID, cluster system identifier, host identities, database, timeline and UTC clock source with each record. A physical clone shares the source system identifier. Keep C isolated from live writers, archive destinations and background jobs.

All destructive, promotion, rewind and routing exercises must occur in an **isolated disposable environment**. Do not run this capstone on production or shared staging. Production use requires a separate change-approved runbook and qualified operator.

## 3. Scenario and acceptance objectives

A critical service requires HA for infrastructure failures and PITR for operator mistakes. The test simulates (a) a primary outage and controlled promotion, (b) an unwanted data change followed by isolated PITR, and (c) rejoin of the former primary. Allow zero writers during transition. Never permit two writers for the same service.

| Requirement | Illustrative target | Pass evidence |
|---|---|---|
| Single-writer safety | At most one writer during transition | Fencing proof, topology and routing checks |
| HA RPO | <= 5 minutes | Independent ledger compared with the contiguous recovered commits on B |
| HA RTO | <= 15 minutes | Service disruption through validated reopening |
| PITR RPO | <= 5 minutes | Independent commit ledger, recovered rows and reconciled exceptions |
| PITR RTO | <= 60 minutes | Service disruption through validated reopening after recovery |
| Backup integrity | 100% of selected artifacts verified | Manifest/hash and tool exit status |
| Recovery correctness | Critical invariants pass | SQL and application checks |
| Rejoin | No dual-writer condition | Timeline/rewind or rebuild evidence |

Zero writers can satisfy the safety rule while the service is unavailable. Require a committed application-role probe, fresh read and validated routing to establish restored write service. Targets are **examples**, not defaults. Record actual business SLOs, data-loss policy and test measurements. A failover RPO claim cannot be inferred from LSN bytes alone; use committed business transaction evidence.

### Measure the two objectives separately

- **Recovery point objective (RPO).** For this exercise, compute a conservative loss window from the last time through which all legitimate commits are accounted for to the agreed disruption reference. Check the ledger for earlier gaps. If every commit through disruption is accounted for, use that boundary for zero loss. A quiet workload or a sampled LSN cannot establish the result by itself.
- **Recovery time objective (RTO).** Measure from service disruption through validated application reopening. Include time before detection and count overlapping activities once. A paused restore supplies a validation milestone only. If the exercise does not reopen a test service, leave RTO unknown.

**Worked example.** The service fails at 10:00 UTC, detection occurs at 10:03 and validated traffic resumes at 10:16. The 16-minute outage misses a 15-minute objective by one minute. Starting at detection would incorrectly yield 13 minutes. If the independent ledger confirms complete recovery through 09:58, the conservative loss window is two minutes.

## 4. Phase A — Preflight and risk controls

1. Inventory cluster IDs, major versions, timeline, primary/standby endpoints, slots, synchronous replication policy and connection routing.
2. Verify backup schedule, last successful physical backup, manifest, archive continuity and restore credentials.
3. Validate monitoring of `pg_stat_replication`, `pg_stat_wal_receiver`, `pg_stat_archiver`, `pg_replication_slots`, WAL disk headroom and standby conflicts.
4. Confirm **independent fencing** method, business owner approval, abort conditions and a fresh isolated restore target.
5. Confirm backup and recovery artifacts are protected, access-controlled and retained throughout the exercise.

On the separate HA pair, run the [read-only preflight SQL](../labs/sql/050-primary-preflight.sql) on the primary and [standby preflight SQL](../labs/sql/050-standby-preflight.sql) on the standby.

## 5. Phase B — Backup and PITR acceptance

1. Confirm independent archive delivery. Complete the [Chapter 043 physical backup](../labs/043-physical-backups-with-pg_basebackup-and-backup-manifests-lab.md) **before** running the Chapter 045 fixture. Preserve the verified manifest and receipt. A target during the backup is unreachable with that backup.
2. Run the Chapter 045 fixture once. It creates 1,000 valid orders, commits the before marker, writes the named restore point, corrupts 100 statuses and commits a legitimate later order. Do not repeat the included incident scripts.
3. Verify continuity through the target on the correct branch using the [Chapter 044 archive checks](044-wal-archiving-restore-commands-and-pitr-foundations.md) and Chapter 045 checker. Manifest verification covers the backup’s own requirements. Later archive segments still need verification.
4. Replay on C with hot standby enabled. Require target logs, actual paused state, matching LSN, only the before marker and every original order with the correct amount and status. The expected total is 4,995.00. Retain the exact row comparison.
5. Account for legitimate order 1001 worth 12.34. Decide how to preserve it during selective repair or restore it exactly once after a full recovery. Record application validation and reconciliation evidence separately.

Keep C paused during inspection. Chapter 045 ends there. To measure service RTO, conduct a separately authorized, isolated service-restoration rehearsal with independent fencing, reconciliation, write validation and reopening evidence. Never route users to the paused copy. Without that rehearsal the overall timing requirement remains pending.

## 6. Phase C — HA failover acceptance

1. Record an independent ledger of acknowledged writes, a unique test marker, application commit policy and primary/standby positions. A planned drained switchover tests a different failure mode from an unexpected outage.
2. Record the disruption and detection times separately. Simulate loss of A only on the reserved HA pair.
3. **Prove fencing** prevents A from accepting writes before B is promoted or application writes are redirected.
4. Assess B’s durable receipt, available archive, applied position and business markers. Verify common timeline history. Missing final source evidence leaves loss uncertain. A decision to accept uncertainty cannot prove the RPO.
5. Follow Chapter 049 with one promotion controller. Verify recovery ended on B, the history file identifies the expected branch, and A remains fenced. Test a committed write and fresh read on B. Validate routing and monitoring.
6. Record validated reopening time. Reconcile recovered transactions with the independent ledger and account for missing or duplicate writes.
7. If fencing, recovery position or application checks fail, **abort** and preserve evidence; do not promote another node.

**Gate:** no confirmed fencing means failover acceptance fails, even if promotion technically succeeds.

## 7. Phase D — Former-primary rejoin and timelines

Preserve A's original data directory and logs. Verify cluster ancestry, divergent timelines, `wal_log_hints` or checksums, `full_page_writes`, required WAL and compatibility. Assess `pg_rewind --dry-run` on a stopped, fenced target; if unsuitable, rebuild A from a verified base backup. Configure A as a standby of B and verify streaming catch-up. Never resume A as an independent writable primary.

Record the actual result. A dry run or approved rebuild plan earns no rejoin credit until A follows B on the correct branch and replays a new committed probe. Recheck archive delivery, backup schedules, physical slots and CDC continuity on B. If rewind fails after modifying A, preserve the failed target and provision a fresh copy.

## 8. Phase E — Failure injection and recovery decisions

| Injected failure | Expected detection | Required response |
|---|---|---|
| Primary unreachable | Health and client errors | Fence, evaluate B, controlled promotion |
| Standby behind | LSN gaps and business marker | Quantify loss, approve or reject |
| WAL archive missing segment | Recovery logs | Reject PITR, select valid chain |
| Replication slot abandoned | restart_lsn and disk trend | Owner review, safe remediation |
| Standby conflicts | Conflict counters and canceled queries | Adjust workload/replay policy |
| Rewind prerequisites absent | Historical settings, WAL inventory and dry-run results | Rebuild from base backup |
| Dual-writer risk | Routing/fencing evidence | Immediate stop; preserve data |

## 9. Operational acceptance rubric

| Gate | Weight | Must pass? |
|---|---:|---|
| Backup integrity and WAL continuity | 15 | Yes |
| Independent PITR restore and row validation | 20 | Yes |
| Primary fencing and single-writer proof | 20 | Yes |
| Controlled failover and business validation | 15 | Yes |
| Verified rejoin after rewind or rebuild | 10 | Yes |
| Measured HA/PITR RPO and RTO | 10 | Yes |
| Alerting, runbooks and audit evidence | 10 | Yes |

Each row is mandatory. Award its full weight only when every required check has supporting evidence. A failed check blocks acceptance. Untested or unknown results stay pending and also block acceptance. Tabletop work earns no live points. Even 100 points requires independent review and conveys no production change authority.

## 10. Deliverables

Submit the [acceptance worksheet and operator checklist](../labs/050-high-availability-and-disaster-recovery-acceptance-project-lab.md) with protected references to the topology, backup and WAL chain, recovery target, transaction ledger, fencing and promotion decisions, application probes, rejoin results and time measurements. Assign an owner, corrective action and retest date to each gap. Require the incident lead, application owner and recovery operator to review the results.

## 11. Troubleshooting and stop conditions

Stop if cluster identity is ambiguous, the old primary cannot be fenced, the backup/WAL chain is incomplete, the restore target is not isolated, replica loss exceeds the approved RPO, a rewind target is still running, or the application cannot prove a single writer. Preserve logs and escalate rather than improvising.

## Official references

- [Continuous archiving and PITR](https://www.postgresql.org/docs/18/continuous-archiving.html)
- [Failover](https://www.postgresql.org/docs/18/warm-standby-failover.html)
- [pg_rewind](https://www.postgresql.org/docs/18/app-pgrewind.html)
- [Backup verification](https://www.postgresql.org/docs/18/app-pgverifybackup.html)
- [Recovery functions](https://www.postgresql.org/docs/18/functions-admin.html)
- [Streaming replication](https://www.postgresql.org/docs/18/warm-standby.html)
- [Monitoring](https://www.postgresql.org/docs/18/monitoring-stats.html)
- [PostgreSQL 18 · `restart_lsn`](https://www.postgresql.org/docs/18/view-pg-replication-slots.html)

[Previous · 049](049-replication-failover-rejoin-and-timeline-recovery.md) · [Course index](../README.md) · [Lab 050](../labs/050-high-availability-and-disaster-recovery-acceptance-project-lab.md) · [Next · 051 — PostgreSQL Security Architecture, Roles and Privilege Boundaries](051-postgresql-security-architecture-roles-and-privilege-boundaries.md)
