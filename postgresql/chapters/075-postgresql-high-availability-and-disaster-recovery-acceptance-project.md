# Chapter 075 — PostgreSQL High Availability and Disaster Recovery Acceptance Project

**Track:** PostgreSQL DBRE/SRE | **Baseline:** PostgreSQL 18 | **Status:** [Partial PostgreSQL 18.7 evidence](../REVIEW-071-080.md)

## 1. Capstone mission

Prove, with reproducible evidence, that a PostgreSQL service can survive node and availability-zone failures, recover from a regional disaster, safely fail back and restore application service within approved RPO/RTO. Integrate [Chapter 067](067-postgresql-streaming-replication-and-high-availability-architecture.md) through [Chapter 074](074-postgresql-cross-region-replication-dr-cutover-and-failback.md) plus the [backup/DR capstone in Chapter 066](066-postgresql-backup-and-disaster-recovery-acceptance-lab.md).

**A successful promotion is not an acceptance PASS** without single-writer safety, transaction reconciliation, client routing, recovered redundancy, and independently verified backup/WAL continuity.

## 2. Reference system under test

```text
          Region A — active                     Region B — DR
    AZ A          AZ B          AZ C           independent recovery
  PG primary    PG standby   PG standby      PG standby / PITR restore
  DCS voter     DCS voter    DCS voter       independent backup + WAL
       +-------------+------------+                 |
                 HA manager                          |
                 fencing                             |
                 writer endpoint <--- authorized cutover/failback
                       |
              synthetic application
                       |
       metrics + logs + transaction ledger + incident evidence
```

Use PostgreSQL 18, a supported HA orchestrator (Patroni-style), quorum-backed DCS, independent fencing, a test writer endpoint, verified backups and a restore target. A single-host simulation **cannot** validate physical AZ or region independence. Record which claims are simulated versus physically exercised.

## 3. Scope and ownership

| Role | Responsibility |
|---|---|
| Incident commander | Approve start, stop, DR cutover and failback |
| DBRE lead | Replication, WAL, promotion, rewind/rebuild and consistency |
| Platform/SRE lead | DCS, fencing, infrastructure and routing |
| Application owner | Write freeze, idempotency and client recovery |
| Backup owner | WAL archive, backup validation and PITR |
| Observer / recorder | UTC timeline, evidence and scorecard |
| Change approver | RPO/RTO and durability/availability tradeoffs |

Require explicit approvals for any change to synchronous commit policy, fencing, routing, promotion or regional cutover. Lab-only commands do not authorize production changes.

## 4. Acceptance prerequisites

1. Written service-level objectives: write availability, RPO, RTO, acceptable replication lag and backup retention.
2. Topology and shared-dependency inventory: nodes, AZs, regions, DCS voters, network, disks, DNS, IAM and secrets.
3. Verified single-leader control: leader lease/quorum, independent fencing and fail-closed routing.
4. WAL retention capacity model: replication slots, archive and time-to-disk-exhaustion.
5. Verified backup and PITR restore in an isolated environment.
6. Application probe with unique transaction IDs, timestamped commit acknowledgments and read-back verification.
7. Monitoring/alerts for DCS quorum, leader state, WAL lag, blocked synchronous commits, archive failures, endpoint routing and app errors.
8. Dedicated test infrastructure, rollback and emergency STOP plan.

If a prerequisite is absent, mark the dependent acceptance gates **BLOCKED / NOT VERIFIED**, never PASS.

## 5. Execution phases

### Phase A — Baseline and observability

Record PostgreSQL role and WAL LSNs on every node, DCS quorum and leader, fencing status, proxy backend, replication mode, slot status, WAL archive and backup freshness. Establish application write success rate and latency percentiles. Run [075 read-only SQL](../labs/sql/075-ha-dr-acceptance-inspect.sql) on each PostgreSQL node.

### Phase B — Durability and standby failure

Test `synchronous_commit` policy and standby eligibility. Simulate a standby failure in the disposable lab. Observe write latency, `IPC/SyncRep` remote confirmation waits, fallback policy, WAL retained and recovery time. Verify that no durability policy silently changes.

### Phase C — Planned switchover

Freeze writers, resolve pending transactions and commit a unique final marker. Verify the candidate replays through the post-commit flush position on the correct branch and exposes that marker in a fresh snapshot. Require independent exclusion of the former writer before replacement promotion. Verify new timeline, one writable leader, writer routing, application marker and safe rejoin.

### Phase D — Unplanned primary failure

Induce an isolated primary failure. Capture detection, DCS quorum, fencing, candidate eligibility, promotion, routing, first successful application write and restoration of standby redundancy. A local restart may retain the same leader. It cannot satisfy the replacement gate. Measure interruption and reconcile uncertain commits.

### Phase E — AZ and coordination failures

Simulate loss of a standby AZ, primary AZ and one DCS voter. Verify surviving quorum, correct promotion policy and no dual writer. Separately simulate DCS quorum loss and a partition **only if independently verifiable fencing is available**. Loss of majority prevents a new etcd-backed election. Under Patroni failsafe mode an existing leader may continue for eligible DCS failures if all required peers acknowledge it. Verify the effective policy and actual exclusion evidence. Zero writers can preserve safety while missing the availability objective.

### Phase F — Regional DR cutover

Demonstrate that Region A cannot accept writes before Region B promotion. Separate planned transfer from sudden loss. Record durable and replayed positions, their branch, observation age and accepted exposure. A final source sample may be unavailable. Keep unknown loss unverified. Promote exactly one DR writer, change endpoint, reconcile transactions, verify application SLOs, backup/archive continuity and regional recovery time.

### Phase G — Controlled failback

Keep former Region A primary fenced. Rebuild/rewind it from the Region B leader only after validating timeline and `pg_rewind` prerequisites. Catch up Region A as a standby. Freeze B, commit a fresh marker and verify its new flush barrier on A. Fence B before the separate approved promotion of A. Restore original routing, replica redundancy and backup/WAL protection.

### Phase H — Independent PITR and closure

Restore a **copy** of a verified backup with WAL into an isolated target. Validate transaction markers and recovery timestamp, inspect archive continuity, and document backup age. Confirm no active lab failure injection remains.

## 6. RPO/RTO and evidence method

- **RTO:** measure from agreed incident start until the application can reliably complete a verified write/read through the authorized endpoint. Record promotion time and endpoint update time separately.
- **RPO:** establish the last continuous recovery point from comparable UTC evidence and an independent request ledger. Check every acknowledged key through the incident boundary, including gaps before the newest surviving key. Record unknown outcomes separately. A byte gap or a single timestamp cannot prove compliance.
- **Data correctness:** reconcile missing, duplicate and uncertain transaction IDs using an immutable lab transaction ledger; do not equate WAL byte lag with lost transactions.
- **Durability:** record which acknowledgments were local, remote_write, remote flush or remote apply.
- **Safety:** capture independent fencing evidence, DCS leader/term, role and proxy backend at every transition.

### Worked decision

Suppose writes fail at 14:00:00 UTC, promotion finishes at 14:00:30, and sustained read/write service resumes at 14:01:20. The observed interruption is 80 seconds. If the last failed probe was at 14:01:15 and the first sustained success was at 14:01:20, service may have returned anywhere in that five-second interval. For a fixed start and a 78-second target, the observations alone cannot establish a pass. Record the conservative upper bound and the sampling interval. A 60-second RTO is missed even though promotion took 30 seconds. Record time to restored redundancy independently.

For a time-based RPO, subtract the proven continuous recovery point from the incident boundary. If complete evidence establishes recovery through 13:59:45 only, the exposure window is 15 seconds. Record the affected IDs separately. Use zero only with proof of complete coverage. If requests 101 and 103 survive but acknowledged request 102 is absent, investigate the gap and withhold acceptance even if 103 is recent. Distinguish approved, explained loss from an unexplained discrepancy.

Use [075 scorecard](../labs/acceptance/075-ha-dr-acceptance-scorecard.csv) and [075 evidence template](../labs/acceptance/075-ha-dr-evidence-template.md). A passing RTO without single-writer safety is a **FAIL**.

## 7. Incident stop conditions

Immediately halt promotion/cutover when: old-primary fencing is unproven; two nodes appear writable; DCS leader identity conflicts; standby candidate exceeds approved RPO; required WAL/backup chain is unavailable; or application reconciliation indicates unexplained data divergence. Preserve evidence, isolate writes and escalate.

Keep the distributed scorecard template unchanged. Save observations in a separate file and compare the signed objectives with the submitted limits before review. A consistent but incorrectly transcribed limit can pass a numeric comparison.

## 8. Acceptance decision

| Gate | Required result |
|---|---|
| Single writer | At most one authorized writer throughout and exactly one after service recovery |
| Quorum and fencing | Independent proof of safe leader election and old-writer isolation |
| HA switchover/failover | Orchestrated cutover with correct application routing |
| Zone resilience | Survives one AZ failure where topology claims tolerance |
| Regional DR | Cutover meets approved RPO/RTO, including app verification |
| Failback | Rejoined former region as standby before controlled switch |
| Transaction correctness | All acknowledged and uncertain transactions reconciled |
| Backup/PITR | Independent restore with WAL continuity verified |
| Observability | Critical alerts fired, routed and cleared |
| Operational recovery | Replica redundancy, slots, archive and backups healthy |

**FAIL** takes precedence for a safety breach, a missed approved objective or an observed failed gate. Use **BLOCKED** when prerequisites prevent execution and **NOT VERIFIED** for missing proof or a simulation used to support a physical claim. **PENDING** is an initial state. Only reviewers may award **PASS** after checking all mandatory gates, original evidence and owner approvals. Retain failed attempts and issue a new run ID for a retest.

The [offline scorecard checker](../scripts/check_075.py) detects incomplete records and objective overruns. It cannot authenticate evidence, grant approval or establish runtime safety.

## 9. Deliverables

- [Complete Chapter 075 execution lab](../labs/075-postgresql-high-availability-and-disaster-recovery-acceptance-project-lab.md)
- [Read-only HA/DR inspection SQL](../labs/sql/075-ha-dr-acceptance-inspect.sql)
- [Acceptance scorecard CSV](../labs/acceptance/075-ha-dr-acceptance-scorecard.csv)
- [Evidence and signoff template](../labs/acceptance/075-ha-dr-evidence-template.md)

## References

- <https://www.postgresql.org/docs/18/warm-standby-failover.html>
- <https://www.postgresql.org/docs/18/continuous-archiving.html>
- <https://www.postgresql.org/docs/18/app-pgrewind.html>
- <https://www.postgresql.org/docs/18/functions-admin.html>
- <https://www.postgresql.org/docs/18/monitoring-stats.html>
- <https://www.postgresql.org/docs/18/runtime-config-wal.html>
- <https://patroni.readthedocs.io/en/latest/dcs_failsafe_mode.html>
- <https://etcd.io/docs/v3.6/op-guide/failures/>

[Previous · 074](074-postgresql-cross-region-replication-dr-cutover-and-failback.md) · [Course index](../README.md) · [Lab 075](../labs/075-postgresql-high-availability-and-disaster-recovery-acceptance-project-lab.md) · [Next · 076 — PostgreSQL Security Architecture, Roles and Privileges](076-postgresql-security-architecture-roles-and-privileges.md)
