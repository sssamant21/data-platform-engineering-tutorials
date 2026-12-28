# Chapter 044 — WAL Archiving, Restore Commands and PITR Foundations

**Track:** PostgreSQL DBRE/SRE · **Baseline:** PostgreSQL 18 · **Status:** [Partial PostgreSQL 18.7 results and remaining checks](../REVIEW-041-050.md)

## 1. Mission

Understand how a consistent physical base backup and an uninterrupted WAL archive enable point-in-time recovery (PITR). Inspect archive health, design reliable archive/restore commands, choose recovery targets, recognize timeline changes and test recovery only in an isolated environment. This chapter follows [Chapter 043 — Physical Backups](043-physical-backups-with-pg_basebackup-and-backup-manifests.md).

## 2. Recovery architecture

Start with a verified physical backup that **finished before the target**. Keep its consistency WAL from the backup start and a continuous chain through the target on the intended timeline. Retain the necessary timeline history and any parent backups. A logical dump cannot be replayed with WAL.

**Worked example.** A backup ends at 09:00 UTC. A valid order commits at 09:10. An operator creates a named restore point at 09:12, before a faulty update commits at 09:14. Replaying to that name should preserve the order and exclude the update. A backup ending at 09:15 is too late. If a required segment at 09:11 is missing, locate a verified copy or choose another complete recovery path. Skipping that segment cannot produce a valid recovery.

## 3. Essential configuration

```sql
-- Keep commands and credentials out of exported diagnostics.
SELECT name,setting,unit,source,pending_restart
FROM pg_settings
WHERE name IN ('wal_level','archive_mode',
               'archive_library','archive_timeout','full_page_writes',
               'max_wal_senders')
ORDER BY name;

SELECT archived_count,last_archived_wal,last_archived_time,
       failed_count,last_failed_wal,last_failed_time,stats_reset
FROM pg_stat_archiver;
```

Use `wal_level = replica` or `logical` with `archive_mode = on` for an ordinary primary. Changing either requires a restart. Choose one working archive mechanism, `archive_command` or `archive_library`. With archiving enabled and both empty, completed files accumulate. A command that always exits successfully can silently break the chain. The `always` mode also archives during standby and archive recovery, so isolate restored copies from the source archive. Do not make these changes directly on a live production primary without an approved plan.

`archive_timeout` can bound how long a quiet server waits to switch WAL segments, but it does not guarantee end-to-end archive delivery latency or a specific RPO. Monitor actual archival lag and archive integrity.

## 4. Archive command design

The archive command receives `%p` (source WAL path) and `%f` (WAL filename). It must exit with success only when the WAL file is durably stored. A destination collision must not silently overwrite different content. Failed commands are retried; persistent failure can cause `pg_wal` growth and disk exhaustion.

Use a tested archive manager. The following illustrates the configuration interface. The absolute paths represent site-supplied programs. Do not enable a placeholder or use a plain check-then-copy operation that can expose incomplete files.

```conf
archive_mode = on
archive_command = '/opt/site/bin/archive-wal "%p" "%f"'
```

Test four cases before relying on the archive.

| Case | Required behavior |
|---|---|
| First upload | Stage privately, verify complete bytes, publish without overwriting another writer and acknowledge durable storage |
| Retry after lost acknowledgment | Accept an identical, fully persisted copy |
| Same name, different bytes | Fail, preserve both sources of evidence and alert |
| Interrupted upload | Keep partial content out of the published namespace and return failure |

Separate archives by cluster identity and recovery lineage. File names can collide across unrelated clusters. Encrypt the archive, restrict deletion and test retrieval with independent read-only credentials.

Do not delete WAL files manually to resolve archive backlog. Diagnose archiver errors, destination capacity, network, permissions and retention dependencies first.

## 5. Restore command and recovery signals

In `restore_command`, `%f` is the requested archive name and `%p` is the local **destination**. This reverses the source role of `%p` in the archive command. Return zero only after delivering the complete file at the requested path. Return nonzero promptly for an absent file. PostgreSQL can probe for absent timeline history files during normal recovery. A missing required segment that prevents reaching the target is a failure. A shell execution error such as a missing executable can abort recovery.

This example assumes a tested local retrieval program and no timeline change since the backup. Replace the placeholder with the exact recorded name.

```conf
restore_command = '/opt/site/bin/restore-wal "%f" "%p"'
hot_standby = on
recovery_target_name = 'REPLACE_WITH_RECORDED_POINT'
recovery_target_timeline = 'current'
recovery_target_action = 'pause'
```

Create `recovery.signal` only in the isolated, restored working copy. Remove conflicting configuration from the recovery plan, including inherited targets in postgresql.auto.conf. Stop if `standby.signal` is present because standby mode takes precedence.

Select **one** target. A named restore point is a WAL record created by `pg_create_restore_point()`. Reusing a name risks stopping at the first occurrence. A row timestamp or sampled WAL position does not establish a commit boundary.

| Target | Decision |
|---|---|
| `recovery_target_time` | Use a timestamp with explicit UTC offset and evidence of transaction commit timing |
| `recovery_target_xid` | Use a known transaction ID. Transactions can commit out of allocation order |
| `recovery_target_lsn` | Use a verified WAL position on the intended branch |
| `recovery_target_name` | Use a unique recorded name between the desired and unwanted commits |
| `recovery_target = 'immediate'` | Stop at the earliest consistent state |

`recovery_target_inclusive` defaults to on and applies only to time, XID and LSN targets. Turning it off excludes the matching boundary. If archive recovery ends before the configured target, startup fails.

For read-only inspection use hot standby and pause. Without hot standby, pause acts like shutdown. A pause request alone is insufficient. Require `pg_get_wal_replay_pause_state() = 'paused'`, the target log entry and row checks. Calling `pg_wal_replay_resume()` at the target ends recovery. Do not use it as a diagnostic. The promote action ends recovery automatically. The shutdown action leaves recovery.signal in place, so review settings before restarting.

## 6. Timelines and PITR boundaries

Promotion creates a new timeline. A timeline history file records ancestry; the same wall-clock time may appear on multiple branches. `recovery_target_timeline` determines which timeline to follow. The default `latest` follows the latest available applicable branch. Use `current` to stay on the backup timeline or supply an explicit descendant timeline after checking ancestry. Keep timeline history files with the WAL archive, and confirm the desired branch after failover. Never assume that a timestamp alone uniquely identifies a transaction across diverged histories.

## 7. Archive and recovery observability

```sql
-- Primary only
WITH sample AS MATERIALIZED (SELECT pg_current_wal_lsn() AS pos)
SELECT pos AS current_lsn, pg_walfile_name(pos) AS segment_for_lsn
FROM sample;

SELECT archived_count,failed_count,last_archived_time,last_failed_time
FROM pg_stat_archiver;

SELECT slot_name,active,restart_lsn
FROM pg_replication_slots;
```

Sample the write position once so the reported filename and LSN refer to the same observation. At an exact segment boundary in PostgreSQL 18, pg_walfile_name identifies the segment beginning there. To locate the **last byte of a completed restore-point record**, the lab passes the record’s end LSN minus one byte to pg_walfile_name. Retain the original LSN for the recovery comparison. With 16 MiB segments, 0/2000000 starts segment 2 and 0/1FFFFFF is the final byte of segment 1.

Compare archive inventory with the required range. Archiving can complete out of order, so last_archived_wal cannot certify all earlier segments. A WAL switch requests completion of a segment and does not confirm delivery. Counters may reset, and archive statistics can lag actual work. Monitor WAL directory free space, failed archive attempts, archive delivery latency, replication slot retention, backup age and last successful isolated PITR test.

## 8. PITR investigation and recovery runbook

1. Classify incident and freeze further damaging writes where operationally safe.
2. Capture target timestamp with timezone, or a known LSN/transaction marker; obtain business approval for expected data loss.
3. Identify verified base backup, backup manifest, timeline and continuous required WAL.
4. Restore to a **separate, empty, lab-owned** data directory on an isolated host. Fence network access, source storage, outbound archive writes, jobs and replication. Verify tablespace links and effective configuration paths before startup.
5. Configure `restore_command`, selected target and `recovery.signal`; review permissions and PostgreSQL 18 compatibility.
6. Start the isolated instance and monitor recovery logs, WAL requests and target reached.
7. Validate critical records, schema, roles, extensions, sequence state, consistency and application invariants.
8. Measure achieved RPO and RTO; document cutover fencing and rollback before serving traffic.

For a single-table accidental deletion, restoring a separate cluster and reconciling selected rows may be safer than rolling back the whole production cluster.

## 9. Troubleshooting

| Symptom | Evidence | Response |
|---|---|---|
| WAL archive backlog | failed_count, pg_wal growth | Fix destination/permissions, preserve files |
| WAL segment missing | restore logs request filename | Verify archive chain, base backup and timeline |
| Target not reached | Recovery logs, chosen target | Check target timezone, LSN and available WAL |
| Wrong timeline | History files, promotion events | Select correct ancestor/branch |
| Restore loops on file | restore_command exit status | Fix file naming, permissions, command semantics |
| Backup verifies but recovery fails | WAL gap, external dependencies | Test full recovery chain, not manifest alone |

## 10. Lab and acceptance

[Chapter 044 lab](../labs/044-wal-archiving-restore-commands-and-pitr-foundations-lab.md) supplies read-only preflight SQL, a WAL-archive audit checklist, and an isolated PITR exercise. No automated destructive changes to production configuration or PGDATA are included.

**Acceptance:** distinguish base backup from WAL continuity; design safe archive/restore commands; identify recovery targets and timelines; document an isolated restore rehearsal and measured RPO/RTO.

## Official references

- [Continuous archiving and PITR](https://www.postgresql.org/docs/18/continuous-archiving.html)
- [WAL archiving settings](https://www.postgresql.org/docs/18/runtime-config-wal.html)
- [Recovery target settings](https://www.postgresql.org/docs/18/runtime-config-wal.html#RUNTIME-CONFIG-WAL-RECOVERY-TARGET)
- [Backup and replay control functions](https://www.postgresql.org/docs/18/functions-admin.html)
- [PostgreSQL 18 WAL filename implementation](https://raw.githubusercontent.com/postgres/postgres/REL_18_STABLE/src/backend/access/transam/xlogfuncs.c)
- [Archiver statistics](https://www.postgresql.org/docs/18/monitoring-stats.html)
- [pg_basebackup](https://www.postgresql.org/docs/18/app-pgbasebackup.html)

### Additional primary sources

- [PostgreSQL 18 · pg_settings](https://www.postgresql.org/docs/18/view-pg-settings.html)
- [PostgreSQL 18 · pg_replication_slots](https://www.postgresql.org/docs/18/view-pg-replication-slots.html)

[Previous · 043](043-physical-backups-with-pg_basebackup-and-backup-manifests.md) · [Course index](../README.md) · [Lab 044](../labs/044-wal-archiving-restore-commands-and-pitr-foundations-lab.md) · [Next · 045 — Point-in-Time Recovery and Disaster Recovery Lab](045-point-in-time-recovery-and-disaster-recovery-lab.md)
