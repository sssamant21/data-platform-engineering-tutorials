# Chapter 047 — PostgreSQL Replication Slots, WAL Retention and Failure Modes

**Track:** PostgreSQL DBRE/SRE · **Baseline:** PostgreSQL 18 · **Status:** [Partial PostgreSQL 18.7 results and remaining checks](../REVIEW-041-050.md)

## 1. Mission

Diagnose WAL retention caused by physical and logical replication slots; distinguish healthy lag from an abandoned consumer; understand `restart_lsn`, `confirmed_flush_lsn`, `wal_status`, `safe_wal_size`, `max_slot_wal_keep_size` and PostgreSQL 18 slot behavior; and respond without losing replica or CDC continuity. This chapter follows [Chapter 046 — Backup Monitoring](046-backup-monitoring-restore-validation-and-recovery-automation.md).

## 2. How slots work

A replication slot records the WAL and, for logical slots, catalog history needed by a replication consumer. Slots can prevent required WAL from being recycled. A physical slot can retain WAL for a standby and, with standby feedback, hold a cleanup horizon even after disconnect. Inspect xmin alongside restart_lsn. A logical slot retains WAL and may hold back catalog cleanup until its consumer progresses.

A physical consumer streams WAL records. A logical consumer decodes changes for a particular database and output plugin. Logical decoding may still need WAL from the start of a long transaction even after the consumer has acknowledged newer changes. Investigate long transactions and decoding progress when confirmed_flush_lsn moves but restart_lsn stays fixed.

A slot is not a backup. Slots do not replace base backups or WAL archives and may amplify a storage incident when a consumer is offline.

## 3. Important fields

| Field | Meaning | Operational interpretation |
|---|---|---|
| `slot_name`, `slot_type` | Slot identity and physical/logical kind | Map to replica or CDC owner |
| `active`, `active_pid` | Slot currently in use and backend PID | Inactive does not automatically mean unused |
| `restart_lsn` | Oldest WAL position potentially needed | A null position can mean WAL has not yet been reserved |
| `confirmed_flush_lsn` | Logical consumer's acknowledged position | Does not establish downstream application processing |
| `wal_status` | WAL retention state | `reserved`, `extended`, `unreserved`, `lost` |
| `safe_wal_size` | Bytes that may be written before slot risks `lost` | NULL when unlimited retention or already lost |
| `xmin`, `catalog_xmin` | Tuple/catalog retention horizons | Investigate vacuum/catalog bloat |
| `inactive_since` | Time slot became inactive | On a synced standby slot, time synchronization most recently stopped |
| `invalidation_reason` | Why a slot was invalidated | Relevant when slot becomes unusable |

For logical slots, `failover` indicates that synchronization to a standby is enabled for the slot. Check actual synchronization and readiness before relying on it. On a hot standby, `synced` slots cannot be manually dropped or used for decoding. After promotion this flag alone has no operational meaning.

Check `invalidation_reason` even when disk pressure is low. PostgreSQL 18 reports `wal_removed` for missing required WAL and `idle_timeout` for timeout invalidation. Logical slots can also report `rows_removed` or `wal_level_insufficient`. Recreating the same name does not recover the lost position.

## 4. Read-only investigation

Use the [diagnostic SQL](../labs/sql/047-investigate.sql) for a complete sample. Retain slots with null positions and check the server role first.

```sql
WITH sample AS MATERIALIZED (
  SELECT CASE WHEN pg_is_in_recovery() THEN pg_last_wal_replay_lsn()
              ELSE pg_current_wal_lsn() END AS reference_lsn
)
SELECT slot_name, slot_type, database, temporary, active, active_pid,
       xmin, catalog_xmin,
       restart_lsn, confirmed_flush_lsn, wal_status, safe_wal_size,
       inactive_since, invalidation_reason, failover, synced,
       reference_lsn, pg_wal_lsn_diff(reference_lsn,restart_lsn) AS distance_bytes
FROM pg_replication_slots CROSS JOIN sample
ORDER BY slot_name;
```

On a primary this measures distance from the WAL write position. The standby uses replay position, which can lag received WAL. Missing positions yield unknown distances. A physical slot created without immediate reservation can show a NULL restart_lsn and a numeric safe_wal_size. Check the reservation and validity first. A positive number alone cannot establish continuity. If two slots span the latest 8 GiB and 5 GiB on the same branch, their ranges overlap. Adding them would double-count 5 GiB. Measure actual filesystem use and check other retention causes, including archive backlog, checkpoints and wal_keep_size.

For a connected standby, match active_pid to the WAL sender PID and compare successive samples. A null lag interval on a quiet, caught-up replica does not imply failure.

```sql
SELECT pid,application_name,client_addr,state,sync_state,
       sent_lsn,write_lsn,flush_lsn,replay_lsn,
       write_lag,flush_lag,replay_lag
FROM pg_stat_replication;
```

For logical replication subscribers, also inspect subscription workers and the publisher's slot. Subscriber progress and publisher WAL retention require both sides' evidence.

## 5. Retention controls

- The lab checks the numeric `setting` column in `pg_settings`. The display value from `current_setting` can include units such as `128MB`, so casting that text directly to an integer fails. Inspect `unit` before comparing absolute sizes.
- `max_slot_wal_keep_size = -1` permits unbounded slot-related WAL retention, subject to disk limits. Set an approved finite cap only after evaluating replica/CDC recovery needs.
- `max_slot_wal_keep_size` is enforced at checkpoints; exceeding the cap can make required WAL unavailable and invalidate a slot. It is not a guarantee that disk usage will stay below the configured size at every instant.
- `wal_keep_size` is a minimum WAL retention target for standbys, not a per-slot upper bound.
- `max_wal_size` is a soft checkpoint/WAL management target, not a hard disk limit.
- `idle_replication_slot_timeout` in PostgreSQL 18 can invalidate slots inactive beyond a configured duration, at a checkpoint. The default zero disables it. Slots that do not reserve WAL and synchronized standby slots are exempt. A quiet but connected consumer can still retain WAL. Do not force a checkpoint as a diagnostic during a retention incident.
- `pg_replication_slot_advance` can skip WAL; it can create irreversible replication/CDC gaps. Never use it as a routine disk-pressure workaround.

## 6. Incident response for a filling WAL filesystem

**Worked estimate.** A primary has 60 GiB free, with 12 GiB reserved for emergency response. Net filesystem growth is 4 GiB per hour, so the working margin lasts about 12 hours. An inactive slot has 18 GiB of safe_wal_size while the primary generates 6 GiB of WAL per hour. With no consumer progress, that slot has about three hours of WAL headroom. Investigate the slot first while arranging storage relief.

Use rates from multiple observations. Filesystem growth and WAL generation are different measurements. Recalculate after a checkpoint or workload change. For a 24 GiB backlog, if the consumer advances restart_lsn by 10 GiB per hour while the primary generates 6 GiB per hour, the estimated catch-up time is 24 ÷ (10 − 6) = 6 hours. With zero or negative net progress there is no finite catch-up estimate at those rates. These estimates assume stable rates and a usable slot.

1. Declare storage risk; record `pg_wal` free space, growth rate, archive health, checkpoint pressure and all slot metadata.
2. Identify the owning standby, subscriber or CDC service and the last acknowledged position. Contact the owner.
3. Check whether the consumer can resume safely and catch up before disk exhaustion. Confirm network, authentication, throughput and upstream errors.
4. Evaluate immediate safe capacity relief (storage expansion, fixing archiving, reducing WAL-generating workload with approval).
5. Before any slot change, document recovery strategy, resnapshot/reinitialization cost, business impact and approval.
6. **Only if explicitly approved and proven obsolete:** drop an inactive slot using the appropriate PostgreSQL function. A slot cannot normally be dropped while active; dropping it may make a disconnected replica or CDC consumer unrecoverable without reinitialization.
7. Verify WAL retention and disk behavior after checkpoints, replica/CDC health and data consistency. Record incident actions.

**Do not manually delete files from `pg_wal`, blindly drop slots or advance a logical slot to hide lag.**

## 7. Failure patterns

| Symptom | Likely cause | Response |
|---|---|---|
| WAL grows despite low traffic | Old inactive slot, archive backlog | Correlate slot LSN, archiver and disk |
| Slot `extended` | WAL exceeds max_wal_size but remains available due to a slot or wal_keep_size | Check consumer catch-up and storage headroom |
| Slot `unreserved` | Required WAL no longer fully reserved | Act urgently before checkpoint removal. Catch-up can restore reserved or extended status |
| Slot `lost` | Slot unusable | Check invalidation_reason and apply the recovery plan below |
| Logical CDC stops progressing | Consumer errors or blocked acknowledgments | Check consumer logs and confirmed_flush_lsn |
| Vacuum/catalog bloat | Logical slot xmin/catalog_xmin horizon | Diagnose logical decoding and retention |
| Slot appears inactive | Planned maintenance or orphaned consumer | Verify owner before intervention |

For a physical standby, check the required WAL range, archive access and timeline before deciding whether catch-up remains possible. Rebuild from a verified base backup if the gap cannot be filled. For logical CDC, preserve the downstream offset and reconcile the last applied event. Coordinate a consistent resnapshot or supported recovery path with the consumer owner. Test for missing and duplicate events before resuming writes downstream.

## 8. Monitoring and SLOs

Track restart LSN distance by slot, active state, `inactive_since`, `wal_status`, `safe_wal_size`, `catalog_xmin`, `pg_wal` filesystem headroom, WAL generation rate, archive lag and subscriber replay/CDC delay. Alert on predicted time to disk exhaustion rather than relying only on absolute bytes. Use separate alerts for slot data-loss risk (`unreserved`/`lost`) and storage pressure.

## 9. Lab and acceptance

[Chapter 047 lab](../labs/047-postgresql-replication-slots-wal-retention-and-failure-modes-lab.md) creates a private PostgreSQL 18 cluster, takes a read-only baseline and immediately reserves WAL for a temporary physical slot. It inserts 2,000 synthetic rows in a transaction, rolls back, disconnects and checks for automatic slot removal. The exercise demonstrates WAL position changes. It does not measure sustained disk growth or consumer lag.

**Acceptance:** identify slot owner and retained-WAL estimate; explain physical/logical fields; distinguish slot lag from archive backlog; document a safe response and reinitialization consequences.

## Official references

- [Cluster initialization](https://www.postgresql.org/docs/18/app-initdb.html)
- [Server control](https://www.postgresql.org/docs/18/app-pg-ctl.html)
- [Replication statistics](https://www.postgresql.org/docs/18/monitoring-stats.html)
- [Streaming replication slots](https://www.postgresql.org/docs/18/warm-standby.html#STREAMING-REPLICATION-SLOTS)
- [pg_replication_slots](https://www.postgresql.org/docs/18/view-pg-replication-slots.html)
- [Replication settings](https://www.postgresql.org/docs/18/runtime-config-replication.html)
- [Replication management functions](https://www.postgresql.org/docs/18/functions-admin.html#FUNCTIONS-REPLICATION)
- [PostgreSQL 18 · `setting`, `unit`](https://www.postgresql.org/docs/18/view-pg-settings.html)

[Previous · 046](046-backup-monitoring-restore-validation-and-recovery-automation.md) · [Course index](../README.md) · [Lab 047](../labs/047-postgresql-replication-slots-wal-retention-and-failure-modes-lab.md) · [Next · 048 — Replication Lag, Standby Conflicts and Recovery Operations](048-replication-lag-standby-conflicts-and-recovery-operations.md)
