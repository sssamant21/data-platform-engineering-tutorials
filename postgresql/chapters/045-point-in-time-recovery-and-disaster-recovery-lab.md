# Chapter 045 — Point-in-Time Recovery and Disaster Recovery Lab

**Track:** PostgreSQL DBRE/SRE · **Baseline:** PostgreSQL 18 · **Status:** [Partial PostgreSQL 18.7 results and remaining checks](../REVIEW-041-050.md)

## 1. Mission

Execute a disaster-recovery tabletop and an isolated PostgreSQL point-in-time recovery (PITR) drill. Simulate accidental modification of application data, select a recovery point, restore a verified physical base backup, replay archived WAL to a safe target, validate the recovered state and measure achieved RPO/RTO. This capstone integrates [Chapter 041](041-postgresql-backup-architecture-and-recovery-objectives.md), [042](042-logical-backups-with-pg_dump-pg_restore-and-pg_dumpall.md), [043](043-physical-backups-with-pg_basebackup-and-backup-manifests.md) and [044](044-wal-archiving-restore-commands-and-pitr-foundations.md).

**Safety:** use a dedicated self-managed PostgreSQL 18 lab cluster, an isolated restore host/container, an empty restore data directory, and test-only data. Never overwrite production PGDATA or run intentional destructive drills on a shared database.

## 2. Incident scenario

A service stores critical order records. After a known-good base backup and verified WAL archiving, a test operator commits an accidental update that corrupts order status. The DBRE must identify a recovery target **before** the unwanted commit, restore an isolated cluster, verify that good records remain and the accidental change is absent, and propose a safe reconciliation/cutover plan.

**Important:** a timestamp sampled before a transaction is not proof of the exact commit boundary. Record UTC timestamps, WAL LSNs, application markers and logs. If possible, use a PostgreSQL named restore point or an independently verified LSN/transaction boundary for precise drills. Do not claim zero loss without measuring the recovered commit state.

## 3. What replay must prove

The full backup finishes **before** the synthetic schema exists. Replaying archived WAL must therefore reconstruct the orders and the known-good marker. A second marker commits in the same transaction as the simulated incident. A legitimate order arrives afterward. That last order makes the cost of a whole-cluster rewind visible.

| Source event in commit order | Expected at the named point |
|---|---|
| Create 1,000 valid orders with IDs 1 through 1000 | All present with original amounts |
| Commit the before marker, then write a unique named restore point | Before marker present and replay paused at the named record |
| Change orders 1 through 100 to corrupted and insert the after marker | Both changes absent |
| Accept order 1001 for 12.34 | Absent and listed for reconciliation |

The original amounts run from 0.01 through 9.99, followed by 0.00 for order 1000. The sum is 4,995.00. Swapping two amounts preserves that total, so the checker compares every ID, status and amount. The incident source totals 5,007.34 across 1,001 orders.

## 4. Recovery objectives and measurement

| Objective | Example target | Evidence |
|---|---|---|
| RPO | 5 minutes | Compare the agreed disruption reference with the latest continuously recovered good commits |
| RTO | 60 minutes | Elapsed time from service disruption through validated reopening |
| Retention | 7 days PITR window | Base backup + uninterrupted WAL and history |
| Integrity | No unapproved corrupt updates | Row-level verification and business invariants |

**Worked tabletop.** At 10:00 UTC service is suspended. An independent ledger confirms complete recovery through 09:57. An unwanted update committed at 09:58 and a valid order arrived at 09:59. The conservative gap is three minutes, within the example five-minute objective. The missing order still needs reconciliation. If validated traffic resumes at 11:08, the outage lasted 68 minutes and exceeded the example RTO by eight minutes.

Report gaps as unknown without reliable commit evidence. The lab records WAL positions after commits. Those observations cannot be converted directly into elapsed data loss. A pause for inspection gives a time to validation. End-to-end RTO stays open until service actually resumes.

## 5. Preflight and readiness gates

1. Confirm PostgreSQL 18 major version, compatible binaries, replication permissions, archiving and `full_page_writes`.
2. Confirm a recent physical base backup, successful `pg_verifybackup`, and independently verified archive continuity to the intended recovery target.
3. Check backup/restore host disk, tablespace mapping, WAL transfer, encryption, access controls and timeline history.
4. Check primary WAL archiver health, failed attempts, replication slots and `pg_wal` headroom.
5. Confirm test data ownership, restore isolation, recovery target approval, operator roles and stop conditions.

Run [preflight SQL](../labs/sql/045-preflight.sql) read-only on the disposable primary.

## 6. Drill sequence

### A. Establish the backup and source identity

Follow the [hands-on lab](../labs/045-point-in-time-recovery-and-disaster-recovery-lab.md) in order. Confirm working archival before making a fresh full backup with Chapter 043. Preserve its protected integrity.json and backup_manifest. The source must stay on one timeline without restarting. Use a new, private backup location outside live PGDATA.

### B. Establish the recovery boundary

After successful backup verification, the [fixture](../labs/sql/045-fixture.sql) checks the disposable primary, opens a session-specific guard and creates the synthetic orders. It includes the [marker script](../labs/sql/045-good-marker.sql) and [incident script](../labs/sql/045-incident.sql) in the same session. Keep autocommit enabled so each intended transaction completes separately.

A unique name identifies the WAL record written by pg_create_restore_point after the good marker commits. The archive inventory uses the segment containing the last byte of the restore-point record, as explained in [Chapter 044](044-wal-archiving-restore-commands-and-pitr-foundations.md). Keep the unmodified end LSN for the pause check. The incident and the late order commit separately afterward. A WAL switch requests completion of the segment. Wait for durable archive delivery and check the inventory before attempting recovery.

### C. Recover in isolation

Restore a working copy on an independent host with read-only archive access. Verify storage mappings, ownership, configuration includes and postgresql.auto.conf. Fence source storage, outbound archive writes, jobs and replication. Stop if standby.signal or competing target settings are present. Create recovery.signal in the isolated working copy only.

Use a previously tested retrieval program. The example path and target name are placeholders. The current timeline setting assumes no branch change since backup.

```conf
restore_command = '/opt/site/bin/restore-wal "%f" "%p"'
hot_standby = on
recovery_target_name = 'REPLACE_WITH_EXACT_RECORDED_NAME'
recovery_target_timeline = 'current'
recovery_target_action = 'pause'
```

Start the isolated copy. Require logs showing retrieval from the intended archive and a stop at the named point. A server can accept read-only connections before it reaches the requested point. Connection readiness alone cannot establish that replay stopped at the target. Confirm actual paused state before collecting [read-only evidence](../labs/sql/045-verify.sql). A pause request can precede the actual stop. Do not call pg_wal_replay_resume at the target because it ends recovery. Never promote in this exercise.

### D. Select the recovery strategy

If the source remains trustworthy and the impact is limited to those 100 orders, compare the recovered rows with current versions. Reconcile only confirmed unwanted changes under approval. Preserve legitimate updates, including order 1001. If the source has failed, plan a full cutover and reconstruct later legitimate transactions from an independent ledger. Check for duplicates and conflicting versions before any replay.

## 7. Disaster recovery cutover plan

1. Have the business owner review missing transactions, reconciliation and residual loss. Obtain the change decision before switching traffic.
2. Fence writers, background jobs and competing primaries. Verify the fence independently.
3. Check credentials, extensions, roles, sequences, application behavior, latency, replication and backup readiness. Preserve the original source and logs.
4. Record the point at which the recovered service accepts writes. Monitor errors, freshness and duplicate orders.
5. If checks fail before new writes, reassess the preserved source under the same fencing controls. After new writes, stop traffic and reconcile divergent transactions before any return. Switching DNS alone cannot undo those writes.

## 8. Failure drills and troubleshooting

| Failure | Evidence | Response |
|---|---|---|
| Missing WAL segment | Recovery log requests unavailable file | Verify archive chain; select another valid base backup |
| Target before base backup | Recovery never reaches requested point | Choose backup preceding target |
| Wrong timezone | Unexpected recovered rows | Normalize to UTC, verify commit boundary |
| Wrong timeline | Timeline history and replay divergence | Select correct recovery timeline |
| WAL archive backlog | pg_stat_archiver failures, disk growth | Fix archival, preserve WAL, avoid manual deletion |
| Manifest passes but restore fails | Startup errors or missing tablespaces | Test actual restore and dependencies |
| Bad update still present | Verification query | Reject target, restore again from clean backup |
| Excess data loss | Missing good transactions | Revisit target, reconcile with business approval |

## 9. Acceptance and evidence

Record base backup manifest, archive continuity proof, recovery target, restore logs, row-level validation, actual recovered timestamp/LSN, measured RPO/RTO, security controls, approval, stop conditions and post-incident actions.

**Drill acceptance** requires archive replay to the named point, a verified paused copy, exact original orders, application checks and a written decision for order 1001. Service cutover and end-to-end recovery objectives require separate evidence.

## Official references

- [Continuous archiving and PITR](https://www.postgresql.org/docs/18/continuous-archiving.html)
- [pg_basebackup](https://www.postgresql.org/docs/18/app-pgbasebackup.html)
- [pg_verifybackup](https://www.postgresql.org/docs/18/app-pgverifybackup.html)
- [Restore points and recovery control](https://www.postgresql.org/docs/18/functions-admin.html)
- [psql script processing](https://www.postgresql.org/docs/18/app-psql.html)
- [Recovery target settings](https://www.postgresql.org/docs/18/runtime-config-wal.html#RUNTIME-CONFIG-WAL-RECOVERY-TARGET)

[Previous · 044](044-wal-archiving-restore-commands-and-pitr-foundations.md) · [Course index](../README.md) · [Lab 045](../labs/045-point-in-time-recovery-and-disaster-recovery-lab.md) · [Next · 046 — Backup Monitoring, Restore Validation and Recovery Automation](046-backup-monitoring-restore-validation-and-recovery-automation.md)
