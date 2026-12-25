# Chapter 043 — Physical Backups with pg_basebackup and Backup Manifests

**Track:** PostgreSQL DBRE/SRE · **Baseline:** PostgreSQL 18 · **Status:** [Partial PostgreSQL 18.7 results and remaining checks](../REVIEW-041-050.md)

## 1. Mission

Produce a consistent physical PostgreSQL base backup, verify its manifest and WAL coverage, and prepare a controlled restore rehearsal. Understand the difference between a successfully copied backup, an integrity-verified backup and a recoverable PostgreSQL cluster. This chapter follows [Chapter 042 — Logical Backups](042-logical-backups-with-pg_dump-pg_restore-and-pg_dumpall.md).

## 2. Physical versus logical backups

A physical backup copies cluster-level data files and requires appropriate WAL for consistency. It is suited to full-cluster restoration and serves as the foundation for point-in-time recovery when combined with a continuous WAL archive. It is not a portable single-table export and cannot simply be restored into a running server's data directory.

A logical `pg_dump` archive can restore selected objects but does not provide arbitrary PITR. A streaming replica improves availability but can replicate accidental changes and is not an independent backup.

## 3. Architecture

An online copy spans time. A data page copied early can be older than a related page copied later. During recovery PostgreSQL replays write-ahead log (WAL) records to make the copy consistent. The manifest records the files and the minimum WAL ranges needed for this process.

| Recovery objective | Inputs | Evidence |
|---|---|---|
| Recover a full base backup | Compatible PostgreSQL 18 installation, files, tablespaces and consistency WAL | Verified files, parsed WAL and a successful isolated restart with data checks |
| Recover to a later point | Base backup completed before the target plus uninterrupted WAL and timeline history through it | Replay logs and known transaction markers around the target |
| Recover an incremental chain | Original full backup and each required incremental in order | Verify inputs, reconstruct with `pg_combinebackup`, verify the synthetic full backup and rehearse recovery |

A PostgreSQL 18 incremental backup needs the previous manifest and continuous WAL summaries from the start of the reference backup to the start of the new backup. Enable summarize_wal on the source in advance and size wal_summary_keep_time for the interval between dependent backups. Archived WAL alone does not satisfy the summary requirement. Keep the entire dependency chain until a newer recovery path has been tested. The lab takes a full backup only.

## 4. Preflight and permissions

Check PostgreSQL version, connection method, available disk and inodes, backup duration, WAL generation, replication slots, network bandwidth, archiving and backup retention. `pg_basebackup` requires a connection authorized for replication (a role with `REPLICATION` privilege or superuser, and suitable `pg_hba.conf` entry). Never embed a password in a command or commit it to a repository.

```sql
SELECT current_setting('server_version') AS server_version,
       current_setting('wal_level') AS wal_level,
       current_setting('max_wal_senders') AS max_wal_senders,
       current_setting('full_page_writes') AS full_page_writes;

SELECT slot_name, slot_type, active, restart_lsn
FROM pg_replication_slots;

SELECT archived_count, last_archived_time, failed_count, last_failed_time
FROM pg_stat_archiver;
```

With `-X stream`, reserve **two free WAL senders** in addition to existing replicas. One sends the base files and one sends WAL. PostgreSQL 18 normally uses a temporary replication slot for streaming when no named slot is supplied. Allow slot capacity and monitor retained WAL on the source. The Chapter 004 lab disables slots, so its dedicated drill uses `--no-slot`. If the receiver falls behind and required segments are recycled, stop and take a fresh backup after addressing the bottleneck.

Inventory tablespaces before choosing paths. Plain mode can use the original absolute tablespace paths on the receiving host. On the source machine those paths may already hold live data. Map every external tablespace with `--tablespace-mapping=oldpath=newpath` to a separate empty absolute path or stop. The lab rejects additional tablespaces.

```sql
SELECT spcname, pg_tablespace_location(oid) AS location
FROM pg_tablespace WHERE spcname NOT IN ('pg_default','pg_global');

SELECT pid, phase, backup_total, backup_streamed,
       tablespaces_total, tablespaces_streamed
FROM pg_stat_progress_basebackup;
```

The progress view describes active transfers. A row disappearing can mean success or failure. Check the client exit status and logs.

## 5. Backup formats and WAL methods

| Method | When WAL arrives | Failure to plan for |
|---|---|---|
| `-X stream` (default) | During the copy over a second connection | Receiver lag, slot limits or source disk pressure |
| `-X fetch` | At the end over the backup connection | Required segments recycled before collection. Size source retention for peak generation and backup duration |
| `-X none` | Supplied separately during recovery | Missing archive segments prevent consistency |

The following Bash templates assume a verified local source, two free senders, a free replication slot, a protected password file, no external tablespaces and a private backup filesystem. Use the Chapter 043 runner for the zero-slot lab. Choose one format. Leave out `-R` for an independent recovery copy because it writes standby configuration. Still inspect inherited settings and signal files. A source that is itself a standby may already contain standby.signal and upstream connection settings.

```bash
set -euo pipefail
umask 077
dest=$(mktemp -d /secure/backups/pg18-plain.XXXXXXXX)
pg_basebackup -w -h 127.0.0.1 -p 5432 -U backup_user -D "$dest" -Fp -Xs --manifest-checksums=SHA256
pg_verifybackup "$dest"
```

```bash
set -euo pipefail
umask 077
dest=$(mktemp -d /secure/backups/pg18-tar.XXXXXXXX)
pg_basebackup -w -h 127.0.0.1 -p 5432 -U backup_user -D "$dest" -Ft -Xs --manifest-checksums=SHA256
pg_verifybackup --no-parse-wal "$dest"
```

## 6. Verify backup manifest

PostgreSQL 18 can verify tar archives directly, including supported compressed archives. **The tar command skips WAL parsing.** For the uncompressed example, stage base.tar in a new private directory, place the contents of pg_wal.tar under its pg_wal directory, and copy backup_manifest to the staging root. Preserve the original archives. For additional tablespaces, restore each separate archive into its approved location and validate links before proceeding. Run plain verification on the reconstructed layout before modifying it.

```bash
pg_verifybackup "${STAGED_PGDATA:?set the isolated staging directory}"
```

Plain verification checks the manifest, expected file inventory and recorded checksums. It uses matching-version `pg_waldump` to parse the WAL intervals specified in `WAL-Ranges`. Record each timeline, start LSN and end LSN. WAL beyond these intervals can still be missing or damaged. For example, a backup verified through 10:00 cannot establish that a 10:30 PITR target is reachable if the archive lost a segment at 10:15.

Review postgresql.auto.conf, standby.signal and recovery.signal separately. pg_verifybackup ignores changes to those files, so a verification pass can coexist with unsafe startup settings. Keep an independently protected copy of the manifest or its digest. If someone can replace both files and manifest, matching checksums alone cannot establish provenance. Preserve external configuration, extension libraries and encryption keys separately.

## 7. Restore rehearsal (isolated only)

1. Record source major version, tablespaces, backup start/end, manifest, timeline and required WAL.
2. Provision a new isolated host or container with compatible PostgreSQL 18 binaries and filesystem layout.
3. Restore the backup into an **empty**, exclusively owned PGDATA directory, including tablespace paths and required WAL.
4. Ensure correct ownership and restrictive permissions. Keep the original cluster untouched.
5. Fence inbound and outbound traffic before startup. Review included configuration, postgresql.auto.conf, data_directory, tablespace links, sockets, ports, archive destinations, replication connections and scheduled workers. Block access to source storage and services. For a standalone full backup with streamed WAL, preserve backup_label and ensure neither standby.signal nor recovery.signal is present. Use explicit recovery settings only for the intended exercise.
6. Start isolated PostgreSQL, inspect startup/recovery logs and confirm consistency.
7. Run application smoke tests, relation checks and business invariants; measure elapsed restore and replay time.
8. Retain evidence and securely remove only the lab-owned environment after approval.

**Do not run `initdb` on top of a restored PGDATA, overwrite a live PGDATA, or point two running postmasters at the same data directory.**

## 8. Failure scenarios and troubleshooting

| Symptom | Likely cause | Safe response |
|---|---|---|
| Replication connection denied | Role privilege or pg_hba mismatch | Review dedicated backup role and connection rules |
| WAL sender unavailable | max_wal_senders capacity | Reschedule or adjust approved capacity |
| Backup stalls or destination fills | I/O/network/disk constraints | Stop safely, retain logs, choose new destination |
| Manifest verification fails | Missing/changed files or WAL | Treat backup as unverified; do not mark usable |
| Restore cannot find tablespace | Missing mapped path | Restore approved tablespace mapping |
| Startup requests missing WAL | Incomplete WAL chain | Inspect archive continuity and backup method |
| Restored data appears stale | Recovery target or replay gap | Measure achieved recovery point and reconcile RPO |

## 9. Monitoring and production acceptance

Alert on backup failures, last successful backup age, manifest verification failures, WAL archive errors, replication-slot WAL retention, backup duration, backup storage growth, last successful isolated restore and achieved RPO/RTO. Retain encrypted, access-controlled copies in a separate failure domain; test access and restore procedures periodically.

**Acceptance:** record backup command, destination, WAL method, manifest result, independent startup and query verification, backup duration, recovery duration and a documented stop/rollback plan.

## 10. Hands-on lab

[Chapter 043 lab](../labs/043-physical-backups-with-pg_basebackup-and-backup-manifests-lab.md) includes a safe preflight SQL script, a guarded physical backup runner, manifest verification, restore checklist and acceptance matrix. The lab deliberately does not automate destructive PGDATA replacement.

## Official references

- [pg_basebackup](https://www.postgresql.org/docs/18/app-pgbasebackup.html)
- [pg_verifybackup](https://www.postgresql.org/docs/18/app-pgverifybackup.html)
- [Continuous archiving](https://www.postgresql.org/docs/18/continuous-archiving.html)
- [Manifest fields](https://www.postgresql.org/docs/18/backup-manifest-toplevel.html)
- [Required WAL ranges](https://www.postgresql.org/docs/18/backup-manifest-wal-ranges.html)
- [WAL summary settings](https://www.postgresql.org/docs/18/runtime-config-wal.html#RUNTIME-CONFIG-WAL-SUMMARIZATION)
- [Combining incremental backups](https://www.postgresql.org/docs/18/app-pgcombinebackup.html)
- [Backup progress](https://www.postgresql.org/docs/18/progress-reporting.html)
- [Backup manifest file format](https://www.postgresql.org/docs/18/backup-manifest-format.html)

### Additional primary sources

- [PostgreSQL 18 · pg_tablespace_location](https://www.postgresql.org/docs/18/functions-info.html)
- [PostgreSQL 18 · pg_tablespace](https://www.postgresql.org/docs/18/catalog-pg-tablespace.html)
- [PostgreSQL 18 · pg_replication_slots](https://www.postgresql.org/docs/18/view-pg-replication-slots.html)
- [PostgreSQL 18 · pg_default, pg_global](https://www.postgresql.org/docs/18/storage-file-layout.html)
- [PostgreSQL 18 · `archived_count`, `failed_count`, `last_archived_time`, `last_failed_time`](https://www.postgresql.org/docs/18/monitoring-stats.html#PG-STAT-ARCHIVER-VIEW)
- [PostgreSQL 18 · `current_setting`](https://www.postgresql.org/docs/18/functions-admin.html#FUNCTIONS-ADMIN-SET-TABLE)
- [PostgreSQL 18 · `data_directory`](https://www.postgresql.org/docs/18/runtime-config-file-locations.html#GUC-DATA-DIRECTORY)

[Previous · 042](042-logical-backups-with-pg_dump-pg_restore-and-pg_dumpall.md) · [Course index](../README.md) · [Lab 043](../labs/043-physical-backups-with-pg_basebackup-and-backup-manifests-lab.md) · [Next · 044 — WAL Archiving, Restore Commands and PITR Foundations](044-wal-archiving-restore-commands-and-pitr-foundations.md)
