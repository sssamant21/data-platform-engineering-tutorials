# Chapter 083 — Database log retention and restart safety

[Previous · 082](082-backpressure-retries-and-dead-letter-queues.md) · [Master contents](MASTER-TOC.md#part-14) · Part 14 · Kafka Connect and change data capture

**60 minutes** · [Python 3.11+ retention worksheet](wal-retention-review.py) · No database required for the exercise

## 1. How long can the connector stay offline? · 5 minutes

The PostgreSQL connector for orders stopped at 09:00 UTC. At 09:15 the application is still accepting orders. The database owner sees free space falling. The connector owner expects 40 more minutes to restore processing and verify sustained progress.

Two risks compete. PostgreSQL can retain enough write-ahead log (WAL) for a stalled logical replication slot to put pressure on storage. If required WAL becomes unavailable, Debezium may lose the ability to resume from its saved position.

Your job is to estimate the **remaining** response window, identify the limiting resource and decide what evidence would support a restart. The examples use PostgreSQL 17 on a writable primary and one Debezium logical slot named `orders_cdc`.

## 2. Inspect the replication slot · 15 minutes

Recall the [snapshot handoff](081-debezium-snapshots-and-transaction-logs.md). The connector reads a consistent view and then needs the corresponding history of changes. A Kafka topic's retention policy controls how long Kafka retains its records. It cannot preserve changes that the source connector has yet to read from PostgreSQL.

Use the following query only on an authorized PostgreSQL 17 primary. It reads metadata without modifying the slot. Substitute the approved slot name if necessary.

```sql
WITH sample AS MATERIALIZED (
    SELECT clock_timestamp() AS observed_at,
           pg_current_wal_lsn() AS current_write_lsn
)
SELECT observed_at,
       current_database() AS connected_database,
       slot_name, database, plugin, active, active_pid,
       restart_lsn, confirmed_flush_lsn,
       wal_status, invalidation_reason, safe_wal_size,
       current_setting('max_slot_wal_keep_size') AS slot_limit,
       current_write_lsn,
       pg_wal_lsn_diff(current_write_lsn, restart_lsn)
           AS restart_distance_bytes
FROM pg_replication_slots CROSS JOIN sample
WHERE slot_type = 'logical'
  AND slot_name = 'orders_cdc';
```

Materializing the single reading keeps the displayed write position and distance calculation consistent. Slot data can still change during collection. Repeat anomalous samples. A null restart position means there is no usable distance estimate.

Record the server identity, observation time, database and plugin. A missing row requires investigation. Check the endpoint and expected configuration before assuming the slot was dropped. If the slot is active, identify the attached process before attempting to start another reader.

| Field | Interpretation |
| --- | --- |
| `restart_lsn` | Oldest WAL position the slot may still require. It can trail acknowledged progress |
| `confirmed_flush_lsn` | Position through which the logical client has confirmed receipt. It cannot establish the downstream business result |
| `restart_distance_bytes` | Distance from the restart position to the current WAL write location. Measure actual disk use separately |
| `safe_wal_size` | Additional WAL bytes that can be written before this slot is in danger of becoming lost under the configured limit |
| `invalidation_reason` | Reason an invalidated slot became unusable. Preserve it for diagnosis |

### Interpret the status before doing arithmetic

- **reserved** — The claimed WAL files are within `max_wal_size`.
- **extended** — The usual WAL size target has been exceeded, but required files are still retained. Check storage and the trend.
- **unreserved** — Required WAL is no longer fully protected by the slot. Files may be removed at the next checkpoint. Escalate immediately. This state can recover before removal.
- **lost** — The slot is unusable. Stop the routine restart plan and assess recovery options with the database owner.

PostgreSQL enforces `max_slot_wal_keep_size` at checkpoint time. Its default of −1 permits unlimited slot retention under that setting. A null `safe_wal_size` can indicate an uncapped slot or a lost slot. Check status, invalidation and the configured limit together. An uncapped slot can still exhaust storage. The retention boundary depends on WAL segments. Do not substitute the configured limit minus the restart distance for the reported safe byte count.

## 3. Estimate the remaining window · 15 minutes

Take repeated readings from the same primary and WAL history. Over a measured interval, subtract the earlier WAL write position from the later one with `pg_wal_lsn_diff`. Divide bytes by 1,048,576 to obtain MiB, then by elapsed minutes. Use cluster-wide WAL production, including writes outside the captured tables.

Obtain free space and net consumption for the volume containing `pg_wal` from storage monitoring. WAL generation and net disk consumption can differ because of segment recycling, archiving, other slots and other files on the volume.

At 09:15 the team records the following synthetic measurements.

| Evidence | Value |
| --- | ---: |
| Slot status | reserved |
| Additional safe WAL | 12,288 MiB |
| Measured WAL production | 256 MiB/min |
| Free space on WAL volume | 20,480 MiB |
| Protected operational reserve | 8,192 MiB |
| Net disk consumption | 192 MiB/min |
| Remaining repair and verification budget | 40 minutes |

1. **Slot window** — 12,288 ÷ 256 = 48 minutes.
2. **Disk window** — (20,480 − 8,192) ÷ 192 = 64 minutes.
3. **Limiting window** — The smaller estimate is 48 minutes, leaving eight minutes beyond the planned work.

The measurements already reflect the 15 minutes since the connector stopped. Start the estimate at **09:15**. The repair forecast ends at 09:55. The modeled slot risk boundary is 10:03 and the volume reaches its reserve around 10:19. Do not subtract the first 15 minutes again.

**Stress the assumption.** If WAL production rises to 512 MiB/min while other inputs remain fixed, the slot estimate becomes 24 minutes, reaching the risk boundary at 09:39. The repair forecast misses it by 16 minutes. Escalate now and refresh both rates. A write burst can change disk consumption too.

These are planning estimates. Workload changes, long transactions and checkpoint timing affect the outcome. Crossing the estimate does not prove the slot has been lost. An available time margin does not prove the saved connector offset is usable.

## 4. Test six recovery cases · 15 minutes

Download [wal-retention-review.py](wal-retention-review.py). Run it from its directory. On Windows with the Python 3.11 launcher use `py -3.11 wal-retention-review.py`.

```bash
python3 wal-retention-review.py
```

Expected output

```text
baseline | REVIEW: slot 48 min, margin 8 min
burst | ESCALATE: slot 24 min, margin -16 min
uncapped | REVIEW: disk 64 min, margin 24 min
unknown | HOLD: incomplete or inconsistent estimate
at-risk | ESCALATE: WAL at risk
lost | HOLD: slot unusable
```

The worksheet rounds each time estimate down to whole minutes. It requires a positive margin for REVIEW. That result invites a recovery discussion. It never authorizes a restart. HOLD means the evidence is incomplete or the slot cannot support the routine plan. ESCALATE means the database and connector owners need to act on a capacity or retention risk.

The uncapped case uses the disk estimate because the operator has independently confirmed the −1 setting and usable slot status. The unknown case lacks that evidence. A measured zero rate also needs review before extrapolation. A short quiet sample cannot establish unlimited headroom.

### Try three changes

Append these lines to the file and run it again.

```python
print(assess(Sample(needed=48)))
print(assess(Sample(free=11264)))
print(assess(Sample(status="extended", safe=24576)))
```

- A 48-minute repair consumes the entire estimated slot window. Expect ESCALATE with zero margin.
- With 11,264 MiB free, only 3,072 MiB remains above reserve. Disk becomes limiting at 16 minutes.
- With 24,576 MiB of safe WAL at the original rate, the slot estimate is 96 minutes. Disk limits the review window to 64 minutes. The extended status still deserves investigation.

**Compare two observations.** When the reader disconnects, expect an inactive slot with a null `active_pid`. On PostgreSQL 17, correlate `inactive_since` with worker logs. After resume, match the attached PID to the expected session and trace fresh writes to the destination. If `wal_status` is `lost`, stop the normal restart plan.

## 5. Choose a restart or recovery path · 10 minutes

| Evidence | Next action |
| --- | --- |
| Intended slot exists, required history is available and saved offsets match the source history | Review a controlled restart. Track task state, advancing offsets, WAL retention and destination results |
| Slot exists but the required source position is uncertain | Preserve connector offsets and slot evidence. Check source identity, failover history and connector logs before proceeding |
| WAL is at risk or storage is close to reserve | Escalate to the database owner. Review capacity relief and recovery time together. Avoid further delay while investigating |
| Slot is lost or required history is unavailable | Evaluate an independent change history or a supported new snapshot and reconciliation plan |

For logical replication, PostgreSQL starts at the greater of the requested LSN and the slot’s `confirmed_flush_lsn`. If the slot has advanced beyond the saved connector position, verify what was durably published across that interval. Retained WAL alone cannot guarantee that this slot will resend it.

Never delete files from `pg_wal` manually. Dropping or advancing a slot, clearing Connect offsets or starting a replacement snapshot can remove recovery options. Preserve the evidence and obtain a reviewed recovery plan before changing state.

**Why a new snapshot may be insufficient.** An order inserted and deleted during the outage can be absent from a later table snapshot. A current-state dashboard might be rebuildable from that snapshot. A complete billing audit would still need an independent history of the two transitions.

After a restart, check that new changes reach Kafka and the sink. Compare accepted event IDs with durable results and inspect repeats. Confirm that the slot's acknowledged position advances during source activity and that the storage trend stabilizes. A running task alone cannot establish recovery.

**Example handoff**

> At 09:15 UTC the orders slot had an estimated 48 minutes of WAL headroom and 64 minutes before the disk reserve. Our 40-minute plan leaves eight minutes at the measured rate. A doubling of WAL production cuts the window to 24 minutes. The database owner will refresh both rates while the connector owner verifies saved progress and source history. Escalate if the repair budget reaches either limit.

**Compare two slot limits.** On a separate idle PostgreSQL 17.6 test instance, the same reserved slot reported 78,691,208 safe bytes with a 64 MB cap and a null value after the cap was removed. Its restart distance remained 56 bytes. The second reading removes the slot-cap estimate from this worksheet. Continue to monitor disk space and slot validity.

**Lab observation.** The PostgreSQL 17 query returned a reserved slot before, during and after a short connector stop. During the stop, active changed to false while restart distance increased. The reported safe byte count exceeded the nominal 64 MB setting in this run. Read the server fields together and measure disk space separately. Treating the setting minus restart distance as the reported safe byte count would have produced a different answer.

### Primary references

- [PostgreSQL 17 streaming replication protocol](https://www.postgresql.org/docs/17/protocol-replication.html)
- [PostgreSQL 17 replication slot fields and status values](https://www.postgresql.org/docs/17/view-pg-replication-slots.html)
- [PostgreSQL 17 WAL retention settings](https://www.postgresql.org/docs/17/runtime-config-replication.html) and [WAL position functions](https://www.postgresql.org/docs/17/functions-admin.html)
- [Debezium PostgreSQL connector snapshots, offsets and WAL management](https://debezium.io/documentation/reference/stable/connectors/postgresql.html)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 084, Recover a stalled CDC pipeline](084-recover-a-stalled-cdc-pipeline.md)
