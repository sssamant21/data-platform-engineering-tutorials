# Chapter 094 — PostgreSQL Multi-Region Disaster Recovery Simulation and Acceptance Project

**Track:** PostgreSQL DBRE/SRE | **Baseline:** PostgreSQL 18 | **Status:** [Partial test results](../REVIEW-091-100.md) · Operational acceptance pending

## 1. Capstone mission

Combine [Chapter 090 — Multi-Region DR Architecture](090-postgresql-multi-region-architecture-geo-replication-and-disaster-recovery-design.md), [Chapter 091 — Fencing and Split-Brain Prevention](091-postgresql-cross-region-failover-fencing-and-split-brain-prevention.md), [Chapter 092 — Cross-Region Backup/Restore](092-postgresql-cross-region-backup-restore-and-disaster-recovery-automation.md), and [Chapter 093 — Observability and DR Drills](093-postgresql-multi-region-observability-dr-drills-and-reliability-testing.md) into one evidence-based recovery acceptance project.

**Success is application recovery with one authoritative writer, measured RPO/RTO, recoverable backups and a safe return to protected steady state.**

## 2. Scenario and scope

Design a regional failure exercise using two independent failure domains. A two-container single-host lab is useful for learning but does **not** demonstrate true regional resilience.

| Component | Normal service | Recovery requirement |
|---|---|---|
| Application | Region A through its writer pool | Drain stale sessions and verify the new route before releasing traffic |
| Physical replication | A streams WAL to B | Validate ancestry and the candidate recovery point |
| Backups | Independent backup and WAL copy accessible in B | Rehearse isolated recovery without A |
| Writer authority | One controller coordinates both regions | Independently fence A and inhibit competing promotions |
| Monitoring | Independent observer | Preserve the timeline and transaction evidence during loss of A |

Scope application read/write correctness, routing, replication, WAL archiving, backup restore, security, IAM/KMS, DNS, on-call and change control.

## 3. Acceptance contract

Define and approve before the exercise:

| Objective | Definition | Evidence |
|---|---|---|
| RPO | Maximum acceptable age of the consistent recovery point at disruption | Durable transaction markers and recovered state |
| RTO | Service disruption to validated application acceptance | UTC timeline and application smoke test |
| Writer safety | At most one authoritative writer at every point | Independent fencing and routing proof |
| Application SLO | p95/p99, throughput and errors under DR load | Application and pooler telemetry |
| Data correctness | Expected business records and constraints intact | SQL reconciliation and app assertions |
| Recoverability | Isolated PITR restore available | Restore logs and recovered marker |
| Failback | Separate controlled return after standby rejoin | Timeline and replication evidence |

Targets must be supplied by service owners. Do not invent universal RPO/RTO limits or report an unexecuted drill as PASS.

## 4. Preconditions and readiness

- Incident commander, database operator, SRE, application owner and independent verifier assigned.
- Production-like dataset and load profile; test environment separated from production.
- Current backup generation, WAL archive and isolated restore verified.
- DR region has capacity for peak load and dependencies.
- Fencing mechanism tested, including direct and privileged writer routes.
- Change ticket, blast radius, abort triggers and rollback documented.
- Observability accessible outside simulated failed region.
- Time synchronization and durable transaction markers available.

## 5. Exercise phases

### Phase A — Baseline

Capture PostgreSQL version, role, timeline, send/receive/replay LSN, slots, archive state, backup status, application p95/p99 and error rate. Insert unique business transaction markers via a test application and record UTC commit evidence.

### Phase B — Fault injection

Inject one approved fault at a time in an isolated topology: clean primary shutdown, WAN partition, standby lag, failed WAL archive, or regional control-plane dependency. Record the exact fault and its detection time. Do not equate failed health checks with proven primary fencing.

### Phase C — Declare and decide

Incident commander compares failover versus backup/PITR. Compare the independent acknowledgment ledger with the last contiguous verified recovery point. Block promotion if the loss bound is unknown or outside policy. If writer fencing is uncertain, **STOP**; do not promote.

### Phase D — Fence and recover

Choose one recovery path and record its scope.

- **Standby promotion.** Verify independent fencing, restart protection, direct and pooled paths, scheduled jobs, privileged access and controller ownership. Recheck resource identities and grant freshness. Submit one promotion request for one candidate. A timeout can leave the operation running. Keep traffic closed and reconcile the original request, role and timeline before further action.
- **Isolated point-in-time recovery (PITR).** Restore from the remote backup and WAL under Chapter 092. Keep the instance quarantined. Confirm the target in logs, actual replay pause and markers on both sides of the boundary. Perform reads only while paused. A restore drill can run without changing production writer authority. Any transition to authoritative writes requires a separate decision and all Chapter 091 gates.

### Phase E — Application acceptance

For a service recovery drill, confirm the active controller grant, continued fencing and intended writer identity. A false result from pg_is_in_recovery() alone cannot establish exclusive authority. Commit a unique canary through the isolated application route and read it from a fresh writer connection. Reconcile a lost reply by ID before retrying. Release traffic in stages and require correct records, constraints, extensions, credentials, throughput, p95/p99 and errors over the agreed observation window.

### Phase F — Restore protection

Reestablish replicas, WAL archive, backups, alerts and capacity headroom. Quarantine old primary; inspect timeline divergence and rebuild or rewind only under supported prerequisites.

### Phase G — Failback and closure

Rejoin the former primary as a standby and prove catch-up. Record a separately approved return switchover as its own exercise. Until it is tested, full failback acceptance remains unverified. Close with independent acceptance and corrective actions.

## 6. Incident timeline and measurements

Use synchronized UTC clocks and report each interval in seconds. Record the fault and first application disruption separately.

```text
Detection interval = alert receipt - fault injection
Fencing interval = independent fence confirmation - declaration
Recovery duration = validated application acceptance - service disruption
Recovery point age = service disruption - last contiguous verified checkpoint
```

For a serial synthetic ledger, assume A, B and C were acknowledged at 11:59:40, 11:59:50 and 11:59:55 UTC. Service failed at noon. Only A is recovered. The verified point is 20 seconds old even though the newest missing acknowledgment is only five seconds old. A 15-second objective fails. If service returns at 12:08:30, the 510-second duration meets a 600-second objective. These example thresholds illustrate independent decisions.

Record the uncertainty of each timestamp before comparing against a limit. If the measured gap is 15 seconds and each endpoint can be off by one second independently, the gap can range from 13 to 17 seconds. That interval straddles a 15-second limit. Withhold a pass until better evidence resolves it.

If A and C return without B, investigate the gap and withhold integrity acceptance. Record known missing IDs and ambiguous commits separately. With incomplete evidence, incompatible clocks or no consistent checkpoint, leave the affected measurement UNKNOWN. WAL byte distance cannot establish elapsed loss. A drill without a service interruption cannot supply a zero-second recovery time.

## 7. Failure injection matrix

| Fault | Expected safe behavior | Pass evidence |
|---|---|---|
| Clean primary failure | Fence then promote eligible standby | Single writer, app recovery |
| Network partition | No promotion without fencing | STOP decision and alert |
| Replica lag | RPO gate before promotion | Transaction-marker comparison |
| Archive gap | Fail PITR closed | Missing WAL detected and escalated |
| DR IAM/KMS failure | Block inaccessible restore | Alert and alternate plan |
| Stale DNS/pooler | Prevent old-writer traffic | Direct and pooled route tests |
| Old primary reappears | Quarantine, never dual-write | Rejoin only as standby |
| DR capacity shortage | Fail SLO acceptance | Measured load and scale decision |
| Promotion timeout | Hold traffic and reconcile the existing operation | One request and confirmed outcome |
| Conflicting writer claims | Contain both paths and preserve divergent histories | Independent isolation and reconciliation record |
| Unexplained transaction gap | Block acceptance | Ledger comparison and investigation |
| Isolated PITR | Remain paused and quarantined | Target logs and boundary markers |
| Planned return | Recheck authority with regions reversed | Catch-up, approved switchover and application evidence |

## 8. Observability and evidence

Preserve: redacted topology, exact commands/controller actions, timestamps, SQL inspection snapshots, fencing proof, WAL/timeline positions, backup/restore logs, application traces, dashboard screenshots, business transaction markers, alerts, approvals and deviations. Store evidence outside the failed region and avoid sensitive data in public repositories.

## 9. STOP and rollback rules

Stop the drill immediately if:
- Original writer cannot be conclusively fenced.
- Multiple active writer claims appear.
- Data loss exceeds approved RPO or cannot be assessed.
- Backup or WAL recovery chain is broken.
- DR application error budget or critical security controls fail.
- The test impacts unapproved production resources.

Rollback is **not** restarting the old primary as a writer. Use supported HA failback, restore/reseed and approved routing with a single authoritative timeline.

## 10. Operational acceptance and signoff

Use [Chapter 094 capstone lab](../labs/094-postgresql-multi-region-disaster-recovery-simulation-and-acceptance-project-lab.md), [read-only DR preflight SQL](../labs/sql/094-dr-capstone-preflight.sql), [exercise matrix](../labs/dr/094-dr-acceptance-exercise-matrix.csv), [incident evidence template](../labs/dr/094-dr-capstone-evidence-template.md), and [acceptance scorecard](../labs/acceptance/094-dr-capstone-scorecard.csv).

Distinguish a scenario result from full acceptance. A partition exercise can pass its expected STOP behavior without demonstrating application recovery. Use the following order for the overall decision.

1. **FAIL** if any mandatory control failed, even if other evidence is incomplete.
2. **NOT VERIFIED** if any mandatory result is missing, pending, untested or lacks evidence and an owner.
3. **CONDITIONAL** only after every mandatory gate passes with independent signoff and a noncritical follow-up remains explicitly accepted with an owner and due date.
4. **PASS** when all mandatory gates have supporting evidence and independent signoff with no unresolved findings.

Full exercise acceptance remains pending.

## References

- <https://www.postgresql.org/docs/18/functions-admin.html>
- <https://www.postgresql.org/docs/18/app-pg-ctl.html>
- <https://www.postgresql.org/docs/18/runtime-config-wal.html>
- <https://www.postgresql.org/docs/18/high-availability.html>
- <https://www.postgresql.org/docs/18/warm-standby-failover.html>
- <https://www.postgresql.org/docs/18/continuous-archiving.html>
- <https://www.postgresql.org/docs/18/monitoring-stats.html>
- <https://www.postgresql.org/docs/18/app-pgrewind.html>

[Previous · 093](093-postgresql-multi-region-observability-dr-drills-and-reliability-testing.md) · [Course index](../README.md) · [Lab 094](../labs/094-postgresql-multi-region-disaster-recovery-simulation-and-acceptance-project-lab.md) · [Next · 095 — PostgreSQL Enterprise Reliability and Operational Readiness Review](095-postgresql-enterprise-reliability-and-operational-readiness-review.md)
