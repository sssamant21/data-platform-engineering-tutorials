# Chapter 065 — PostgreSQL Backup Retention, Automation and Restore Testing

**Track:** PostgreSQL DBRE/SRE | **Baseline:** PostgreSQL 18 | **Status:** [Partial PostgreSQL 18.7 results and remaining checks](../REVIEW-061-070.md)

## 1. Mission

Operate backups as a continuously tested recovery service. Define retention by recovery objectives and legal requirements, automate protected backup creation, monitor archive and backup health, safely expire backups and WAL only after dependency analysis, and prove recoverability through timed isolated restore drills. Builds on [Chapter 061](061-postgresql-backup-strategy-rpo-and-rto-fundamentals.md), [Chapter 063](063-postgresql-physical-backups-with-pg-basebackup-and-backup-verification.md), and [Chapter 064](064-postgresql-wal-archiving-and-point-in-time-recovery.md).

## 2. Backup inventory and dependency model

Suppose the service promises recovery to any instant in the last seven days. At midnight UTC on December 23 the oldest target is midnight on December 16. A backup completed at 02:00 on December 16 is too new to reach that target. Keep a usable base completed before midnight plus the required WAL, even if that base falls outside a seven-day object lifecycle rule.

| Inventory item | What to retain |
|---|---|
| Full physical backup | System identifier, timeline, start and end UTC, consistency LSNs, manifest, tablespace layout and verification receipt |
| Incremental backup | Direct parent and every earlier backup required for reconstruction, manifest and tested combine procedure |
| WAL and timeline history | Exact segment ranges, branch points, history files, verified retrieval and applicable recovery targets |
| Logical export | Snapshot scope, format, global roles, dependency list and tested import path |
| Storage and keys | Object version, region, digest, immutable-until date, hold status, key reference and evidence that recovery credentials work |
| Recovery objective | Window, oldest and recent targets, intermediate branch tests, measured interruption and reconciled data loss |

Keep secrets outside the inventory. Track policy version, owner, inventory time and independent review. A physical system identifier alone cannot distinguish clones with divergent histories. Preserve branch identity and storage namespace.

PostgreSQL 18 can use WAL summaries to create incremental backups. Retain the summaries needed for the next planned incremental or schedule a new full backup. Summaries cannot replace archived WAL for replay. To restore an incremental, reconstruct a full backup with pg_combinebackup using the required chain in order. Verify the reconstructed copy and rehearse startup and target replay.

## 3. Retention policy

| Class | Example policy (illustrative) | Control |
|---|---|---|
| Operational recovery | Daily base backups for 7 days | WAL coverage across all retained recovery bases |
| Weekly recovery | Weekly verified backup for 4 weeks | Preserve dependency chain and offsite copy |
| Monthly compliance | Monthly immutable copy for 12 months | Legal holds, access review and key recovery |
| Logical selective restore | Encrypted weekly pg_dump | Independently test object/role restore |
| Cross-region DR | Replicated protected copies | Verify replication completeness and regional credentials |

These are **examples, not defaults**. Set retention based on RPO/RTO, audit, storage growth and regulations. An object-store lifecycle rule that deletes WAL independently of backup retention can silently destroy PITR. Never apply time-based deletion to WAL without proving the oldest required segment for all supported backups and timelines.

## 4. Automation design

Treat an automated job as a sequence of separately recorded outcomes. A failed later stage must leave the previous verified recovery path intact.

1. Acquire a lease scoped to the source and backup family. Assign an immutable run ID. Ensure an expired lease holder cannot publish over a newer run.
2. Confirm the endpoint, permissions, storage capacity, protected credentials and time budget. Write into a private, unique staging location.
3. Check process exit status and diagnostics. Verify logical archives with an isolated restore or physical artifacts with manifest and consistency WAL checks followed by recovery testing.
4. Transfer to protected storage. Record object versions, independently compare digests, and test retrieval using the recovery identity and keys.
5. Publish the catalog record only after its stated checks complete. Mark pending stages explicitly. Quarantine partial results and alert on missed or failed runs.
6. Run independent restore drills. Recompute expiration candidates from a fresh inventory and the active policy. Keep backup creation credentials separate from deletion authority.

For Kubernetes, concurrencyPolicy set to Forbid applies to Jobs created by the same CronJob. It does not coordinate another CronJob or a manual run. Monitor skipped schedules, set startingDeadlineSeconds for late starts and jobTemplate.spec.activeDeadlineSeconds for total Job runtime. Bound retries, use persistent protected storage and make publication safe to repeat. Job history limits control Job objects, not backup retention.

## 5. Rehearse an expiration decision

Use the [synthetic inventory](../labs/retention/065-retention-decision-template.csv) and [read-only checker](../scripts/065-retention.py) in the lab. The sample models three physical recovery bases, two timelines, one shared key and separate logical copies. Each depends_on entry names an artifact required by that row.

Start with the required recovery targets from the approved policy. Add unexpired, immutable and held artifacts. Follow every dependency until no new items are reached. For example, the oldest target needs inc2, which needs full1. A newer full3 on timeline 2 cannot replace that earlier recovery path. The branch target also needs history2 and both WAL ranges.

A legal hold protects the held copy and its required dependencies even after normal expiration. The end of an object lock removes only that one reason for retention. Unknown status, absent evidence or missing dependencies block the report. An expired item outside all declared paths goes to manual review only.

This small model relies on supplied references. It cannot discover missing segments inside a range, validate an actual branch point, inspect provider locks or prove the catalog is complete. Reconcile the plan with immutable object inventories and actual restore results before making a retention decision.

For a branch drill, check the fork LSN in the timeline history against the end of the selected base backup. A base on a parent timeline taken after the child branched cannot reach the child. Comparing numeric timeline IDs alone misses this case.

## 6. Physical backup and WAL lifecycle

Use the backup manager's supported retention procedure for its repository. Evaluate the union of dependencies across all protected windows, copies, consumers and timelines. A recovery point inside a window requires a usable earlier base and uninterrupted replay to the stopping boundary. A newer verified backup alone does not establish that coverage.

Do not use a single standby's pg_archivecleanup cutoff against a shared or long-term archive. Its standby-specific cleanup use is intended for a transient staging area serving that standby. Never manually delete live pg_wal files.

Before any production expiration, refresh the inventory, review hold and key status, verify offsite copies, simulate the proposed removal and test recovery using only the surviving artifacts. Identify every object version in the change record. Obtain the documented two-person production approval. Stop if the inventory or policy changes before execution. Recheck coverage and restore results afterwards. This chapter supplies no deletion command.

## 7. Observability and alerts

| Signal | Warning condition | Critical condition |
|---|---|---|
| Last valid backup age | Exceeds planned cadence + grace | RPO protection cannot be met |
| Last successful archive / archive failures | Sustained failures or unexpected lag | WAL accumulating / recoverability threatened |
| Verified offsite copy age | Copy delayed | No independent recoverable copy |
| Backup duration | Growing vs baseline | Cannot finish within window |
| Restore drill age | Missed scheduled drill | Recovery assurance out of policy |
| Recovery RTO | Drill nearing target | Timed drill exceeds RTO |
| Storage / immutable retention | Growth or expiry risk | Full disk or unrecoverable key/copy |

Use alert windows that account for low WAL generation, archive_timeout and backup cadence. pg_stat_archiver is useful but does not prove archived files are intact or readable. Alert on exporter/telemetry loss separately.

## 8. Restore drill schedule and evidence

Schedule deterministic tests of the oldest promised target, the most recent recoverable point and both sides of relevant timeline changes. Rotate additional randomly selected retained backups. Verify all required segment ranges between sampled points. Test full cluster startup, required extensions/tablespaces, application queries, roles, encryption keys, timeline changes and WAL availability. Include one controlled PITR test before and after a known transaction. Record restore start/end, transfer time, replay time, validation time, achieved recovery timestamp, and RPO/RTO. A drill should not touch production routing or data.

## 9. Failure cases

| Failure | Impact | Response |
|---|---|---|
| Backup job green but archive missing | PITR gap | Fail recovery acceptance; repair archiving |
| Object lifecycle deletes WAL too early | Unrecoverable targets | Freeze cleanup, evaluate surviving chains |
| Backup and WAL in same compromised account | Shared blast radius | Separate identity, immutable/offsite copy |
| Encryption key retired | Backups unreadable | Key retention and tested key recovery |
| Job overlaps | Resource pressure, inconsistent inventory | Singleton lease / concurrency control |
| Restore exceeds RTO | Recovery objective missed | Optimize transfer, provisioning and replay |
| Oldest backup untested | Hidden dependency break | Sample oldest retained point in drill rotation |

## 10. Hands-on lab

See [Chapter 065 lab](../labs/065-postgresql-backup-retention-automation-and-restore-testing-lab.md), [backup inspection SQL](../labs/sql/065-backup-inspect.sql) and [retention decision worksheet](../labs/retention/065-retention-decision-template.csv). The lab exercises a bounded logical backup and isolated restore using Chapter 062, builds a dependency inventory and rehearses a **dry-run-only** expiry decision. Actual physical/WAL expiry is deliberately not automated.

## 11. Acceptance

Require a versioned backup policy, inventory, tested artifact, verified offsite copy, WAL dependency analysis, protected keys, timed isolated restore within RTO, achieved RPO, a non-destructive retention dry run and an on-call alert response. Full recovery acceptance remains open.

## Official references

- [PostgreSQL backup methods](https://www.postgresql.org/docs/18/backup.html)
- [Continuous archiving and incremental backups](https://www.postgresql.org/docs/18/continuous-archiving.html)
- [pg_basebackup](https://www.postgresql.org/docs/18/app-pgbasebackup.html)
- [pg_verifybackup](https://www.postgresql.org/docs/18/app-pgverifybackup.html)
- [pg_combinebackup](https://www.postgresql.org/docs/18/app-pgcombinebackup.html)
- [Archiver statistics](https://www.postgresql.org/docs/18/monitoring-stats.html)
- [pg_archivecleanup](https://www.postgresql.org/docs/18/pgarchivecleanup.html)
- [Kubernetes CronJobs](https://kubernetes.io/docs/concepts/workloads/controllers/cron-jobs/)

[Previous · 064](064-postgresql-wal-archiving-and-point-in-time-recovery.md) · [Course index](../README.md) · [Lab 065](../labs/065-postgresql-backup-retention-automation-and-restore-testing-lab.md) · [Next · 066 — PostgreSQL Backup and Disaster Recovery Acceptance Lab](066-postgresql-backup-and-disaster-recovery-acceptance-lab.md)
