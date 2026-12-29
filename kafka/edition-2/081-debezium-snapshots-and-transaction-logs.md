# Chapter 081 — Debezium snapshots and transaction logs

[Previous · 080](080-source-and-sink-connector-lifecycles.md) · [Master contents](MASTER-TOC.md#part-14) · Part 14 · Kafka Connect and change data capture

**60 minutes** · [Python 3.11+ SQLite lab](snapshot-handoff.py) · No Kafka or PostgreSQL installation required

## 1. Can an order change during a snapshot? · 5 minutes

An order starts in state NEW. A payment commits while the connector scans the orders table. The first event you see for that order still says NEW. Did the connector miss the payment?

A **snapshot** describes rows visible at a particular point in the database's history. A **change stream** describes subsequent changes. The important question is whether the stream covers the work that the snapshot could not see.

In [Chapter 080](080-source-and-sink-connector-lifecycles.md) a source read an immutable row by increasing row ID. Updating an existing row leaves its ID unchanged. Deleting it removes it from later scans. This lesson follows both operations through a PostgreSQL change data capture (CDC) design.

By the end you will be able to mark the transition between snapshot and streaming events, detect a gap and explain why a matching final table can hide repeated delivery.

## 2. Understand the PostgreSQL path · 15 minutes

**Debezium** provides source connectors that capture database changes. Here the PostgreSQL connector runs in Kafka Connect, uses the PostgreSQL `pgoutput` plugin and performs a conventional initial snapshot with a consistent read view. We assume a new connector without prior offsets, a stable primary key and no transformations that remove the event envelope.

| Component | What it does | What to verify |
| --- | --- | --- |
| Write-ahead log (WAL) | Records database changes used for recovery and replication | The required history is still available |
| Log sequence number (LSN) | Identifies a position in PostgreSQL WAL | Positions are compared in the correct source history |
| Logical decoding | Interprets WAL changes for logical replication | The connector can read the expected committed changes |
| Publication | Selects tables and operations for logical replication | The orders table and required operations are included |
| Logical replication slot | Tracks a logical change stream and can retain required WAL | The intended slot exists and retention is within capacity |
| Connect source offsets | Record connector-specific progress, including snapshot state | The expected connector can recover its saved progress |

An LSN addresses a position in the database log. A Kafka offset addresses a position in one Kafka topic partition. Neither number alone identifies a unique business change. Do not copy one into the other or use an LSN alone as a universal deduplication key.

### Why the handoff matters

For the initial snapshot workflow described in the Debezium PostgreSQL guide, the connector obtains a database read view and a corresponding log position, scans the selected rows, completes the snapshot transaction and records completion in its offsets. Streaming then uses the position captured for that snapshot. A write committed during the scan can appear later in the stream even when the snapshot reported the previous value.

If the connector stops before initial snapshot completion has been recorded, it can begin a new snapshot on restart. Previously emitted rows may appear again. Once the initial snapshot is complete, a normal streaming restart uses saved progress and requires the corresponding source history. Check the configured snapshot mode and connector version when investigating a real restart. Incremental snapshots use a different process and can interleave reads with ongoing changes.

### Read the event envelope

| Operation | Meaning | What to look for |
| --- | --- | --- |
| `r` | Snapshot read | The row visible to the snapshot in `after` |
| `c` | Create | A newly inserted row in `after` |
| `u` | Update | The new row state in `after` and available prior information in `before` |
| `d` | Delete | The row key and available prior information, with `after` null |

An update need not contain a complete replacement row. Under default replica identity, an unchanged out-of-line TOAST value outside the key can appear as a Debezium unavailable-value placeholder. Preserve the verified prior value or reconcile with the source at the same boundary. Never persist the placeholder as business data.

The PostgreSQL table's replica identity controls which old values are available for updates and deletes. With the default primary-key identity, do not assume a complete old row. If `tombstones.on.delete` is enabled, a delete can be followed by a Kafka record with the same key and a null value. That tombstone supports log compaction. It is separate from the delete envelope.

## 3. Predict the event history · 10 minutes

Our lab starts with two orders, 42 and 43. Both are NEW. A reader opens a consistent view and observes the last change sequence as 2. The numbers below belong to the lab's change table. They are unrelated to PostgreSQL LSNs.

| Step | Database activity | Expected observation |
| --- | --- | --- |
| 1 | Reader establishes its view at sequence 2 | Rows 42 and 43 are visible as NEW |
| 2 | Writer commits payment for 42 and inserts 44 in one transaction | Changes 3 and 4 become visible to new readers |
| 3 | Writer changes 42 to VOID and rolls back | No committed VOID change survives |
| 4 | Reader scans orders using its original view | Snapshot still returns 42 and 43 as NEW |
| 5 | Reader finishes the snapshot. Writer deletes 43 | Change 5 records the deletion |
| 6 | Reader processes committed changes after sequence 2 | Update 42, create 44 and delete 43 |

**Predict the final table.** Order 42 should be PAID, order 44 should be NEW and order 43 should be absent. The transition from snapshot to ongoing changes occurs between the second read event and the update at sequence 3.

The simulation uses two SQLite connections to a temporary database in WAL mode. The first read inside the reader transaction establishes its snapshot. SQLite triggers append changes to a normal table inside the writer's transaction. Rolling back the writer also rolls back the trigger's insert.

This arrangement demonstrates concurrent reads and writes without a PostgreSQL server. The script reads the teaching table directly. It does not decode SQLite WAL, run Debezium, or implement PostgreSQL's snapshot and replication slot coordination.

## 4. Run the handoff three ways · 20 minutes

Download [snapshot-handoff.py](snapshot-handoff.py) and run it from its directory. On Windows with the Python 3.11 launcher, substitute `py -3.11` for `python3`. Each run creates a fresh temporary database and removes it after both connections close.

```bash
python3 snapshot-handoff.py --case normal
```

Expected output

```text
boundary=2 stream_after=2
snapshot r 42 NEW
snapshot r 43 NEW
stream 3 u 42 PAID
stream 4 c 44 NEW
stream 5 d 43 None
repeated sequences: []
view: {42: 'PAID', 44: 'NEW'}
source: {42: 'PAID', 44: 'NEW'}
state matches: True
```

The last snapshot row is order 43. The first streamed change concerns order 42. The earlier read and later update are both correct for their respective points in time. The script prints a compact trace. Its `None` for the delete represents an absent new state. The lab does not emit a separate Kafka tombstone.

### Case 2 — Capture the position too late

```bash
python3 snapshot-handoff.py --case late
```

The reader takes a new maximum sequence after closing its original snapshot. That value is now 4. Reading only changes after 4 returns the deletion of order 43. The destination contains only order 42 in state NEW.

Two changes fell into the gap. The snapshot could not see the payment or the insert, and the newly selected stream position skipped both. Advancing to the newest position during recovery can recreate this error. Preserve the original boundary and investigate the missing history before changing any offsets.

### Case 3 — Replay an update

```bash
python3 snapshot-handoff.py --case replay
```

The script deliberately delivers sequence 3 twice. Applying the absolute state PAID twice leaves the same final row. The repeated sequence list still contains 3. A downstream service that issued a new charge for each observed update could behave differently.

| Case | Stream sequences | Final state matches | Evidence to investigate |
| --- | --- | --- | --- |
| normal | 3, 4, 5 | Yes | Expected transition and final rows |
| late | 5 | No | Stale order 42 and missing order 44 |
| replay | 3, 3, 4, 5 | Yes | Duplicate delivery of the payment update |

**Exercise** — Find the line that calls `writer.rollback()`. Explain why the snapshot output alone cannot prove that rollback worked. The snapshot was already isolated from later writes. Check the committed change history and the writer's final state as independent evidence.

**Check the capture scope.** Debezium treats each entry in `table.include.list` as an anchored regular expression. For this single table, use the JSON fragment `"table.include.list": "public\\.orders"`. JSON decoding leaves one backslash before the dot, so it matches the literal separator. Check the event's database, schema and table, then compare its key with the primary key in the row image. Use the prior image for this lab's delete.

**Before starting capture**, check the worker's header converter as well as the key and value converters. A byte-array header converter failed on a string header in this lab. With topic auto-creation disabled, provision the heartbeat topic when heartbeats are enabled. The lab uses the default heartbeat prefix and topic prefix `lab`, giving `__debezium-heartbeat.lab`. Verify that source offsets advance before testing a restart.

## 5. Diagnose a restart · 10 minutes

A responder reports that a PostgreSQL connector restarted halfway through a large initial scan. Several keys appeared twice and one destination row is stale. Collect the following evidence before recommending a new snapshot.

1. **Connector state.** Record the connector version, snapshot mode, task history and evidence of snapshot completion in persisted offsets.
2. **Source history.** Verify publication coverage, replica identity, slot health and availability of the required WAL. Coordinate with the database owner if retained WAL is growing.
3. **Event history.** For affected keys, distinguish snapshot reads from streamed operations. Compare source metadata and Kafka topic-partition offsets while preserving the ordering context.
4. **Business results.** Compare destination values with source values at an agreed cutoff. Reconcile missing and repeated effects separately, including any external notifications or payments.

Avoid dropping the slot or clearing connector offsets as a diagnostic shortcut. Those actions can remove the evidence and history required for a safe restart. A new snapshot may recover current rows while omitting intermediate transitions that matter to an audit or billing system.

**Example handoff**

> The snapshot read order 42 as NEW. Its payment committed during the scan. The late-start exercise resumed after sequence 4, excluding the payment and the creation of order 44. We will verify the original source position and retained history before selecting a recovery path. The replay exercise also showed why matching final rows cannot rule out repeated effects.

**Lab observation.** Debezium read orders 41 and 42 from a PostgreSQL 17 snapshot. With the connector stopped, the test rolled back a VOID update, inserted 43, updated 41, deleted 42 and updated 41 again. On resume, the topic contained those four committed changes in order. Delete tombstones were disabled in this fixture. Count them separately when enabled.

### Primary references

- [Debezium PostgreSQL connector, snapshot workflow and event structure](https://debezium.io/documentation/reference/stable/connectors/postgresql.html)
- [PostgreSQL logical decoding, slots and exported snapshots](https://www.postgresql.org/docs/17/logicaldecoding-explanation.html)
- [PostgreSQL publications and replica identity](https://www.postgresql.org/docs/17/logical-replication-publication.html)
- [SQLite isolation and concurrent readers in WAL mode](https://www.sqlite.org/isolation.html)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 082, Backpressure, retries and dead-letter queues](082-backpressure-retries-and-dead-letter-queues.md)
