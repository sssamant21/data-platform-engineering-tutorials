# Chapter 061 — PostgreSQL Backup Strategy, RPO and RTO Fundamentals

**Track:** PostgreSQL DBRE/SRE · **Baseline:** PostgreSQL 18 · **Status:** [Partial PostgreSQL 18.7 results and remaining checks](../REVIEW-061-070.md)

## 1. Mission

Design PostgreSQL backups from business recovery objectives rather than from a cron schedule. Select logical, physical, WAL-based and managed-service protection appropriately; calculate recovery coverage, prove recoverability in isolation, and document an actionable restoration decision tree.

This chapter begins the backup and disaster recovery track after [Chapter 060 — Connection Pooling Acceptance](060-postgresql-connection-pooling-and-availability-acceptance-project.md).

## 2. Define RPO and RTO precisely

The recovery point objective (RPO) is the maximum tolerable loss of recent data expressed in time. The recovery time objective (RTO) is the maximum acceptable service interruption. Set both before testing. Agree on the failure scenario, critical transactions, service threshold, clock source and person authorized to accept recovery.

| Quantity | How to measure it |
|---|---|
| Observed recovery point gap | Subtract the latest demonstrated consistent recovery point from the incident time. Reconcile acknowledged operations with the recovered state. |
| Observed service recovery time | Measure elapsed time from the agreed interruption boundary through detection, decision, provisioning, restore, validation, routing and sustained service checks. |
| Restore duration | Time the restore command alone for engineering analysis. This is one part of service recovery. |

Suppose a service stops at 10:00 UTC. A consistent recovery point verified through 09:52 leaves an eight-minute gap. If the service passes its agreed checks at 11:40, elapsed recovery is 100 minutes. Both meet illustrative objectives of 15 and 120 minutes for this incident. A marker from 09:52 alone cannot prove that every earlier write survived. Reconcile the independent journal and report the sampling interval, clock uncertainty and any missing transactions.

A nightly logical dump cannot guarantee a 15-minute RPO. A dump started at 01:00 and completed at 01:40 normally represents a snapshot near the start. At 02:00 its data can be about an hour old. For accidental deletion, choose the last safe point before the damaging commit and separately reconcile legitimate later work.

## 3. Protection methods and tradeoffs

| Method | Best use | Recovery granularity | Important limits |
|---|---|---|---|
| `pg_dump` / `pg_restore` | Portable database/object restore, migration | Database/object | Plain SQL uses psql. Archive formats use pg_restore. Capture cluster globals separately. |
| `pg_dumpall --globals-only` | Roles and global objects | Cluster globals | Secure handling of role definitions; restore ordering |
| `pg_basebackup` | Physical cluster backup | Cluster-wide base | Needs consistency WAL. Standalone recovery with bundled WAL differs from replay beyond backup completion. |
| Base backup + WAL archive | PITR and full cluster recovery | Time/LSN target | Continuous WAL chain and matching timeline required |
| Storage snapshots | Fast volume recovery when consistent | Snapshot point | Multi-volume consistency and WAL integration essential |
| Managed-service backups | Platform-native retention/PITR | Provider-dependent | Check RPO/RTO, region, encryption, export and restore behavior |
| Replica | High availability / read scaling | Current replicated state | Unwanted writes and deletes can replicate. Retain independent history. |

A backup strategy typically combines physical backup/PITR for cluster disaster recovery, logical backups for selective recovery and independently protected copies for ransomware or operator error.

Inventory unlogged tables before promising recovery. PostgreSQL does not replicate their contents to physical standbys. Identify an authoritative reload source and include the rebuild and validation time in the service recovery exercise.

## 4. PostgreSQL WAL and PITR fundamentals

PostgreSQL WAL records changes required for crash recovery and continuous archive recovery. A valid physical base backup plus **all required WAL segments** enables replay to a target timestamp, transaction ID, restore point or LSN (depending on supported recovery settings). Missing WAL breaks the recovery chain.

A recovery target must be reachable from the selected base. For a target at 09:52, use a base whose required end-of-backup consistency point precedes that target. A backup still being taken at 09:52 cannot roll the database backward to it. Record cluster identity, target timeline, UTC offset, target type and inclusive or exclusive boundary where supported. Verify the intended stopping point in recovery logs and check data on both sides of it.

Run the [inspection SQL](../labs/sql/061-backup-inspect.sql) to collect redacted configuration and archiver counters. A nonempty command can be a placeholder. Check archive objects independently.

- File archiving operates on completed WAL segments. At low volume, archive_timeout can encourage earlier segment switches. Transfer delays, retries and archive outages still contribute to exposure. Very short intervals can inflate storage.
- last_archived_time records an archive operation. During a quiet period an old timestamp alone does not establish data loss. Conversely, last_archived_wal cannot prove that all earlier segments arrived. Reconcile segment sequence, timeline history and actual retrieval.
- Compare counters only across a stable stats_reset interval. Monitor server logs and free space in pg_wal as well. A failing archiver can fill local storage. Escalate before exhaustion and never manually delete required WAL.

## 5. Recovery coverage model

Keep a recovery catalog linking each retained target window to its required full backup, incremental dependencies, WAL ranges, timeline history, tablespaces, keys, extension binaries, compatible PostgreSQL major version, configuration and access path. Archive external configuration and credentials separately under appropriate protection.

PostgreSQL 18 incremental physical backups use WAL summaries and a prior backup manifest. Retain every required parent. Use pg_combinebackup to reconstruct a full backup before starting recovery. Validate inputs and the reconstructed backup as applicable. A missing parent can invalidate multiple descendants. pg_verifybackup checks supported physical backup artifacts against their manifests. It cannot validate a pg_dump archive or establish that the application works.

For a seven-day recovery window, a base older than seven days may be the only usable starting point for the earliest target. Before expiration, prove an alternative path to the oldest promised point, a recent point and relevant timeline transitions. Include retrieval from protected storage with recovery credentials. Record gaps explicitly and suspend expiration of dependencies until coverage is restored.

## 6. Backup design checklist

1. **Inventory:** database size, growth, write rate, WAL generation, peak load, object storage and replication topology.
2. **Objectives:** RPO/RTO per service tier, business hours, compliance retention and regional disaster scenarios.
3. **Methods:** physical base backup frequency, continuous WAL archiving, logical exports where required, snapshot consistency.
4. **Security:** encrypted transit/storage, KMS/key recovery, least-privilege backup identities, access logs and separation of duties.
5. **Resilience:** offsite/cross-region copies, immutable or write-protected copies, independent credentials and restore infrastructure.
6. **Performance:** backup I/O throttling, compression, concurrency, network throughput and recovery parallelism.
7. **Observability:** age of latest valid backup, archive failures/lag, backup duration, storage growth, restore drill age and failed verification.
8. **Lifecycle:** version compatibility, extension availability, global objects, ownership, tablespaces and decommissioning.

## 7. Estimate restore time

For sequential phases, add the duration of detection, decision, provisioning, retrieval, restore, WAL replay, verification and cutover. If tasks overlap, use elapsed time along the critical path. Keep an external monotonic timer for the drill and UTC timestamps for correlation.

| Phase | Illustrative minutes |
|---|---:|
| Detection and decision | 20 |
| Provisioning | 15 |
| Retrieval and restore | 40 |
| WAL replay | 15 |
| Verification and cutover | 10 |
| **Total** | **100** |

The estimate leaves 20 minutes against a 120-minute objective. A retrieval rate of 200 MiB/s takes about 87.4 minutes to transfer 1 TiB before decompression or restore. With that volume and rate the 40-minute assumption fails. Measure actual transferred bytes, effective throughput, WAL volume and replay speed during peak conditions.

## 8. Common failure modes

| Failure | Why backups fail | Preventive control |
|---|---|---|
| Missing WAL segment | Broken PITR chain | Archive-lag monitoring and restore drills |
| Backup completed but unreadable | Corruption/incomplete copy | Checksums/manifests and isolated restore |
| Lost KMS key | Encrypted copy inaccessible | Key lifecycle and recovery rehearsal |
| Logical dump misses roles | Cluster globals separate | `pg_dumpall --globals-only` and restore plan |
| Snapshot inconsistent across volumes | No coordinated consistency point | Provider-supported coordinated snapshot method |
| Backup stored in same blast radius | Ransomware/operator error | Offsite/immutable copy and separate credentials |
| Restore exceeds RTO | Transfer/replay/provisioning too slow | Timed drills and capacity modeling |
| Replica assumed to be backup | Deletes propagate | Independent historical backups |

## 9. Production incident recovery decision tree

- **Single table accidentally deleted:** evaluate a logical restore into a separate database or use isolated cluster PITR followed by selective export. Reconcile dependencies, sequences, related rows and later valid writes. Avoid overwriting the live cluster.
- **Database corruption or lost primary:** use a verified physical base backup plus WAL and restore to isolated infrastructure; validate consistency before routing writes.
- **Region loss:** invoke cross-region backups and separately recoverable encryption keys; verify DNS, network and client configuration.
- **Ransomware:** isolate compromised identities, preserve evidence and restore from independently protected, known-clean backups.

Never execute a destructive restore over the original production data directory without a separately approved, validated recovery plan.

## 10. Lab and acceptance

The [Chapter 061 lab](../labs/061-postgresql-backup-strategy-rpo-and-rto-fundamentals-lab.md) includes read-only configuration inspection, a disposable `pg_dump`/`pg_restore` exercise, and an RPO/RTO acceptance worksheet. The [inspection SQL](../labs/sql/061-backup-inspect.sql) does not modify server configuration.

The logical exercise covers one synthetic schema. End-to-end acceptance also requires dependency retrieval, physical recovery where applicable, application validation, measured recovery point gap and service recovery time.

## Official references

- [Unlogged tables](https://www.postgresql.org/docs/18/sql-createtable.html)

- [PostgreSQL backup and restore](https://www.postgresql.org/docs/18/backup.html)
- [SQL dump](https://www.postgresql.org/docs/18/backup-dump.html)
- [Continuous archiving and PITR](https://www.postgresql.org/docs/18/continuous-archiving.html)
- [pg_basebackup](https://www.postgresql.org/docs/18/app-pgbasebackup.html)
- [pg_dump](https://www.postgresql.org/docs/18/app-pgdump.html)
- [pg_restore](https://www.postgresql.org/docs/18/app-pgrestore.html)
- [Archiver statistics](https://www.postgresql.org/docs/18/monitoring-stats.html)
- [WAL and recovery settings](https://www.postgresql.org/docs/18/runtime-config-wal.html)
- [pg_combinebackup](https://www.postgresql.org/docs/18/app-pgcombinebackup.html)
- [pg_verifybackup](https://www.postgresql.org/docs/18/app-pgverifybackup.html)

[Previous · 060](060-postgresql-connection-pooling-and-availability-acceptance-project.md) · [Course index](../README.md) · [Lab 061](../labs/061-postgresql-backup-strategy-rpo-and-rto-fundamentals-lab.md) · [Next · 062 — PostgreSQL Logical Backups with pg_dump, pg_restore and pg_dumpall](062-postgresql-logical-backups-with-pg-dump-pg-restore-and-pg-dumpall.md)
