# Chapter 084 — Recover a stalled CDC pipeline

[Previous · 083](083-database-log-retention-and-restart-safety.md) · [Master contents](MASTER-TOC.md#part-14) · Part 14 · Kafka Connect and change data capture

**60 minutes** · Part 14 practical assessment · [Python 3.11+ recovery lab](cdc-recovery-lab.py)

## 1. Take the incident · 5 minutes

The warehouse dashboard shows order 42 waiting for fulfillment. The order service says it was deleted. The source team also reports a new order and two updates that the dashboard has yet to show.

You own the change data capture (CDC) pipeline. Your assignment is to locate the stall, restore the destination and prove that every expected change was accounted for. The service requires both a correct current view and an audit receipt for each change after the baseline.

Download [cdc-recovery-lab.py](cdc-recovery-lab.py). It creates separate SQLite source and destination databases in a temporary directory. Triggers record committed changes in a teaching table. The program closes and reopens the destination connection and removes the temporary files on exit. Each scenario starts fresh.

The database writes, transactions and rollback are real SQLite operations. The change journal, delivery interruptions and restart positions model a pipeline. The script does not launch PostgreSQL, Debezium or Kafka Connect.

## 2. Locate the stalled stage · 10 minutes

Read this synthetic operations report before running the recovery.

| UTC | Observation |
| --- | --- |
| 09:00 | Source and destination agree on orders 41 and 42. The last baseline sequence is 2 |
| 09:02 | The sink reports a database connection refusal. Its task enters FAILED |
| 09:04 | The source journal reaches sequence 6. Independent inspection finds changes 3 through 6 in the Kafka topic |
| 09:05 | No destination receipts exist after the baseline. The sink group's committed next offset has stayed at 900 while the partition end advanced to 904 |
| 09:07 | The database owner restores connectivity. A test from the worker network succeeds |

**Before proceeding**, name the failed stage, the last verified good boundary and one action that could make recovery harder.

The source changes reached Kafka. The first confirmed failure is on the sink's destination connection. A successful connectivity probe removes one obstacle. Check the failed task and its error trace, verify destination permissions and inspect its actual restart position before resuming delivery.

The four Kafka records in this fixture occupy offsets 900 through 903 in one partition. The source uses sequences 3 through 6. These values identify different positions. Use the record contents and the supplied mapping below to relate them. Never infer a general conversion formula from the numerical difference.

### Decide whether to resume

- Confirm the correct connector, topic, partition, group and destination. Check the task assignment and status again because worker status updates are asynchronous.
- Confirm that Kafka still retains the required interval and the records can be decoded. Check whether any earlier attempt committed a destination effect without advancing consumer progress.
- Keep the source slot and connector offsets intact. If the source is also stalled, return to the [WAL retention assessment](083-database-log-retention-and-restart-safety.md).
- If the destination remains unavailable, follow the [retry and backpressure procedure](082-backpressure-retries-and-dead-letter-queues.md). Check the configured endpoint, network path and database listener. A refusal alone does not identify which failed. Quarantining valid orders would leave the outage unresolved.

## 3. Establish the expected result · 10 minutes

Both tables begin with orders 41 and 42 in state NEW. The application commits the following four changes in one source transaction while delivery is stalled. The journal records one change per affected row.

| Source sequence | Kafka offset in briefing | Operation | Expected destination effect |
| ---: | ---: | --- | --- |
| 3 | 900 | Create | Insert order 43 in state NEW |
| 4 | 901 | Update | Set order 41 to PAID |
| 5 | 902 | Delete | Remove order 42 |
| 6 | 903 | Update | Set order 41 to SHIPPED |

The briefing assumes one data record per change and no separate tombstone in the interval. A Debezium delete can also be followed by a null-valued tombstone for the same key. Check the connector settings and distinguish that record from a second business deletion.

Write the two acceptance checks on paper.

1. **Current state** — Order 41 is SHIPPED, order 43 is NEW and order 42 is absent. Both the baseline and final tables contain two rows. A row count cannot distinguish them.
2. **History** — Exactly four receipts match the expected sequence, operation, order ID and resulting state. In this exercise, the receipt for sequence 5 identifies the deleted order even though its row is gone.

The briefing assumes the task failed. Restoring connectivity alone does not restart a FAILED task. After verifying the cause, retained input and destination state, have the authorized operator restart the affected task and check its new status and first processed position.

The script applies each change and records its receipt in one destination transaction. It processes the four changes separately, so an observer could see intermediate states. If the business requires atomic visibility of an entire source transaction, this lab's destination design is insufficient.

## 4. Recover the tables and challenge the result · 20 minutes

Run the commands from the script's directory. On Windows with the Python 3.11 launcher use `py -3.11` instead of `python3`.

```bash
python3 cdc-recovery-lab.py --case stalled
python3 cdc-recovery-lab.py --case recover
```

The first run leaves delivery stopped. The second reconstructs the same starting conditions and processes all retained changes after sequence 2. Compare the source and target rows printed at the end of each run.

```text
recover | rows=True history=True missing=[] repeats=[] REVIEW
source [(41, 'SHIPPED'), (43, 'NEW')]
target [(41, 'SHIPPED'), (43, 'NEW')]
```

Run the full assessment.

```bash
python3 cdc-recovery-lab.py
```

Expected output

```text
stalled | rows=False history=False missing=[3, 4, 5, 6] repeats=[] HOLD
recover | rows=True history=True missing=[] repeats=[] REVIEW
replay | rows=True history=True missing=[] repeats=[3] REVIEW
gap | rows=True history=False missing=[4] repeats=[] HOLD
miss-delete | rows=False history=False missing=[5] repeats=[] HOLD
rollback | rows=True history=True missing=[] repeats=[] REVIEW
```

The `rows` field compares every current key and value. The `history` field compares complete receipt tuples sorted by sequence against the source journal. It does not independently prove arrival order. The `repeats` list records repeat delivery attempts recognized by the sink. REVIEW means both automated comparisons passed. The service owner still needs to verify any external effects.

### Investigate each failure boundary

**Replay after commit.** In `replay`, the destination commits order 43 and receipt 3 before the reader saves progress. After reopening the database, the reader delivers event 3 again. The receipt matches, so the sink skips a second insert. A conflicting payload under the same identity raises an error.

**Missing update.** In `gap`, sequence 4 is omitted and sequence 6 overwrites the original NEW state with SHIPPED. The latest rows agree, but the payment transition is missing. Reapplying PAID directly to the current table would regress a shipped order. Verify the authoritative payment record and reconstruct the affected history in isolation before approving a repair. Do not initiate a second charge.

**Missing delete.** In `miss-delete`, order 42 survives at the destination. Verify the original key, delete event and any later recreation of that key. A delayed delete applied to a newer order could remove valid data.

**Failure inside the transaction.** In `rollback`, the script raises an exception after inserting order 43 but before inserting its receipt. SQLite rolls back the row insert. The receipt insert never ran. The script checks the unchanged baseline and empty receipts before retrying. Compare this with `replay`, where both changes were already committed.

### Inspect the implementation

Find `apply()` and `run()` in the script. Identify the receipt lookup, the transaction boundary and the point where the destination connection reopens. Explain why the two restart scenarios produce the same final table but different repeat counts.

Validate the change before touching the destination. In this journal, sequence and order ID must be positive integers. SQLite can assign a new row ID when a null value is inserted into an `INTEGER PRIMARY KEY` column. Accepting a missing sequence could therefore create a receipt for a change the source never identified. The state on a delete must be null in this exercise. A Debezium delete envelope and a Kafka tombstone have different representations.

The sequence is unique only in this disposable journal. For a real system, select a stable identity that survives retries and distinguishes different sources and changes. A database receipt protects only work covered by its transaction. Separate billing, messaging and fulfillment operations need their own verification.

**Keep receipt identities stable.** The single-partition test uses offsets 2 through 6 as receipt IDs for five changes. Two snapshot rows initialize the target separately. In a multi-partition sink, scope positions to the source cluster, topic incarnation and partition. Preserve a stable upstream event ID when replay crosses topics because republishing can assign new positions.

## 5. Submit the recovery handoff · 15 minutes

Prepare a short timeline, a comparison of the six scenarios and a recommendation to the incident commander. State which facts came from the simulated briefing and which results you measured in SQLite.

**Example handoff**

> The source changes reached Kafka, while the sink failed to connect to the destination. The database owner restored connectivity at 09:07 UTC. In the recovery lab, orders 41 and 43 matched the source, order 42 was absent and all four change receipts matched. The missing-update exercise showed that row equality alone could hide an omitted payment transition. Before closing the live incident, verify group progress, new end-to-end events and the payment and fulfillment records.

For the live equivalent, observe the expected next group position of 904 at the fixed cutoff, then follow a fresh synthetic order through the pipeline. Recheck connector and task status, backlog, error reports and source storage pressure over an agreed interval. Record any unresolved discrepancy and assign an owner.

### Score the exercise

Award two points for a complete answer, one for a partial answer and zero for missing evidence.

| Skill | Full credit |
| --- | --- |
| Diagnosis | Locates the sink failure and identifies the data already retained in Kafka |
| Position tracking | Distinguishes the source sequence, Kafka offset and committed next position |
| Reconciliation | Verifies both current rows and all four change receipts |
| Restart safety | Explains rollback, repeat delivery and why a late repair can regress state |
| Handoff | Separates lab results from live evidence and assigns the remaining checks |

Aim for eight out of ten. Repeat the gap and missing-delete cases if your decision relied only on row counts, a running task or a caught-up consumer group.

**Lab observation.** The live fixture used offsets 0 and 1 for snapshot rows, then 2 through 5 for changes. The SQLite consumer rolled back an interrupted write, applied all four changes and recognized a repeated delivery. It committed 6, then accepted a new order at 6 and advanced to 7. Compare identities and next positions within each trace. The briefing’s offset 904 belongs to its own log.

### Primary references

- [Debezium PostgreSQL change events and tombstones](https://debezium.io/documentation/reference/stable/connectors/postgresql.html)
- [Kafka Connect administration and task status](https://kafka.apache.org/41/kafka-connect/administration/)
- [PostgreSQL 17 replication slot status](https://www.postgresql.org/docs/17/view-pg-replication-slots.html)
- [SQLite triggers and OLD and NEW row values](https://www.sqlite.org/lang_createtrigger.html)
- [SQLite automatic row IDs and null integer primary keys](https://www.sqlite.org/autoinc.html)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 085, Event contracts and schema registries](085-event-contracts-and-schema-registries.md)
