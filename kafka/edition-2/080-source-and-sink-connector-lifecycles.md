# Chapter 080 — Source and sink connector lifecycles

[Previous · 079](079-workers-tasks-and-internal-topics.md) · [Master contents](MASTER-TOC.md#part-14) · Part 14 · Kafka Connect and change data capture

**60 minutes** · [Python 3.11+ SQLite lab](connector-row-lifecycle.py) · No Kafka installation required

## 1. Follow one order · 5 minutes

An order for $25.99 enters a database. After a restart, the destination team sees three attempts to deliver the same change. How many orders should appear in the destination?

In this exercise a **source** reads an immutable order event from the input database. A **sink** stores a receipt for that event in a second database. Kafka carries the event between them. The receipt should appear once, even if delivery repeats.

You will trace a single event through both task lifecycles and identify which checkpoint explains each repeated attempt. The two database operations use SQLite. A Python list represents one Kafka partition, and the script models restarts by resuming from the last saved position.

## 2. Agree on the record shape · 10 minutes

A **schema** defines the fields, their types and what they mean. Use this fixed contract for the entire exercise. Every field is required.

| Field | Type | Example | Purpose |
| --- | --- | --- | --- |
| `event_id` | Nonblank string | `evt-42-1` | Stable identity of this specific change |
| `order_id` | Nonblank string | `ord-42` | Business identity and Kafka record key |
| `revision` | Integer from 1 through 2⁶³ − 1 | 1 | Version of the order represented by this change |
| `amount_cents` | Integer from 0 through 2⁶³ − 1 | 2599 | Amount in US cents |

The integer bounds reflect this SQLite worksheet’s signed 64-bit storage. The Kafka key is `ord-42`. The value represents the following object.

```json
{
  "event_id": "evt-42-1",
  "order_id": "ord-42",
  "revision": 1,
  "amount_cents": 2599
}
```

**Why use two IDs?** A later change to the same order can have key `ord-42`, revision 2 and event ID `evt-42-2`. Deduplicating solely by order ID would discard that legitimate change. Generating a fresh event ID on every retry would make the same change look new.

The destination table stores one receipt per event ID. A repeated ID with identical content is a replay. A repeated ID with different content is a conflict that requires investigation. The table is an event history. A current-order table would also need rules for newer and older revisions.

## 3. Walk through both task lifecycles · 15 minutes

As [Chapter 079](079-workers-tasks-and-internal-topics.md) explained, a connector divides work into task configurations. The worker runs those tasks. Source and sink connectors have independent assignments and restart positions.

### Source side

1. **Start.** The worker initializes the connector and calls `start()`. The connector supplies configurations through `taskConfigs(maxTasks)`. A worker initializes and starts the source task.
2. **Locate the next row.** The task uses the saved source position for its input stream. The exercise starts with cursor 0 and reads the row with SQLite row ID 1.
3. **Poll.** The worker calls `SourceTask.poll()`. A source record can carry the source partition and offset, destination topic, key, value and their schemas. Here the destination is `orders.events`.
4. **Publish.** The worker runs configured transformations and converts the key and value to bytes for Kafka. Our example has no transformations. The Python lab encodes the value as UTF-8 JSON and keeps the key as a string. Its decoder rejects duplicate field names so that a second amount cannot silently replace the first. Revision and amount must fit SQLite signed 64-bit integers.
5. **Save progress.** In this at-least-once example, Kafka can acknowledge publication before the worker persists the source position. A failure in that interval can cause another publication of the same event.
6. **Stop.** A normal shutdown gives the task an opportunity to release resources. An abrupt process failure can interrupt the lifecycle before the latest position is saved.

The SQLite row ID is a teaching cursor for one immutable row. A query that only looks for larger row IDs can miss updates and deletes. Chapter 081 introduces a database transaction log as a source of changes.

### Sink side

1. **Start and assign.** The sink task starts. Its `open()` callback receives assigned topic partitions. Assignments may change during the task's lifetime.
2. **Read and convert.** The worker's consumer reads Kafka records. Converters reconstruct Connect data from key and value bytes. The source and sink must agree on the wire format, including whether schema information travels with the value.
3. **Apply.** The worker calls `SinkTask.put()` with a collection of records. A plugin can write immediately or buffer a batch. In this lab the sink validates each event and completes its SQLite transaction before returning.
4. **Commit safe progress.** Connect calls `preCommit()` to determine which offsets are safe to commit. Its default implementation calls `flush()` and returns the supplied offsets. The worker records input progress after a successful `put()`. That call may only have buffered the data. A buffering sink must ensure that reported progress covers only durable work.
5. **Revoke or stop.** The task uses `close()` when partitions are taken away and `stop()` for shutdown. After reassignment, a worker resumes from the group's available committed position.

A database commit and a Kafka consumer group commit are separate operations in this example. After the sink applies Kafka offset 0, the next position is 1. If the database transaction succeeds but the group commit does not, the consumer can read offset 0 again.

## 4. Run four delivery scenarios · 20 minutes

Download [connector-row-lifecycle.py](connector-row-lifecycle.py) and run it from its directory. It uses only Python's standard library. On Windows with the Python 3.11 launcher, replace `python3` with `py -3.11`.

```bash
python3 connector-row-lifecycle.py --case normal
python3 connector-row-lifecycle.py --case source
python3 connector-row-lifecycle.py --case sink
python3 connector-row-lifecycle.py --case both
```

Each run creates fresh in-memory databases. Read the output from left to right using the following answer key. All four runs finish with source cursor 1 and one destination receipt for 2,599 cents.

| Case | Simulated interruption | Published records | Kafka offsets delivered in order | Final next offset |
| --- | --- | ---: | --- | ---: |
| normal | None | 1 | 0 | 1 |
| source | After publication, before saving the source cursor | 2 | 0, 1 | 2 |
| sink | After inserting the receipt, before committing consumer progress | 1 | 0, 0 | 1 |
| both | Once at each boundary | 2 | 0, 0, 1 | 2 |

Expected output for `--case both`

```text
source cursor=1 records=2
offset=0 insert
offset=0 replay
offset=1 replay
next offset=2 rows=1 amount_cents=2599
```

### Explain each attempt

- **Offset 0, first delivery.** The receipt is absent. The sink inserts it and commits the database transaction. The simulated interruption leaves the group's next position at 0.
- **Offset 0, second delivery.** The consumer receives the same Kafka record. The receipt already matches every field, so the sink returns `replay` and advances to 1.
- **Offset 1.** The source had published the event a second time. This is a distinct Kafka record with the same business event ID. The receipt still matches, and the consumer advances to 2.

The distinction matters during incident response. In this fixed one-partition exercise, repeated delivery at the same offset points to a consumer reread. The same ID at two offsets establishes that two copies exist in the log. In a real investigation, compare producer and source evidence before attributing both copies to a specific restart.

### Inspect the database safeguards

Open `decode()` and `apply()`. The decoder rejects missing or extra fields, a key that disagrees with the order ID, and values outside the allowed types or ranges. The sink looks up the event ID and compares all four fields. It raises an error on conflicting content before advancing the simulated group position.

Why compare the fields? SQLite's `INSERT OR IGNORE` can skip a duplicate key even when the amount has changed. A row count of one would hide that conflict. This lab has one writer. With concurrent writers, handle a competing insert by reading the durable row again and comparing it before marking the delivery successful. If the comparison fails or the outcome is uncertain, hold the offset and investigate.

**Try a conflict.** In a local copy, insert the following lines inside the source loop immediately after the assignment to `payload` and before `log.append`. Match the indentation of `log.append`.

```python
if log:
    payload = json.dumps(dict(zip(FIELDS, row), amount_cents=2600)).encode("utf-8")
```

Run the source case. The second publication now claims that the same event was worth $26.00. Expect `ValueError: Same event ID with different content`. The program exits with an error. Restore the original script after the exercise.

**Limits of the model.** The log, cursor and group position are in memory. The program does not launch Connect, persist checkpoints across process exits, or test distributed transactions. Its lookup and insert run with one writer. For concurrent writers, use a database-enforced unique key and transaction handling that resolves a competing insert and compares the committed content. A receipt alone cannot make an external payment or notification idempotent.

## 5. Write the recovery handoff · 10 minutes

Prepare a handoff for the combined scenario. Include the source position, topic partition, event ID, delivery attempts, destination evidence and one remaining uncertainty.

> The source saved cursor 1. Event evt-42-1 appeared at offsets 0 and 1 on orders.events partition 0. The sink read offset 0 twice and offset 1 once. Its final next offset was 2. The receipt database contains one matching row for 2,599 cents. Any external side effects require separate verification.

**Self-check** — A sink reports RUNNING and its consumer group has caught up. Can you close a duplicate billing incident? Check the payment provider's durable transaction history against the expected business operation. A caught-up group establishes consumer progress. It cannot establish how often the provider acted.

**Lab observation.** A Connect file sink projected the same event ID from two Kafka records and committed 2. A separate SQLite consumer restarted after applying the first row, accepted both repeated deliveries without changing the amount and rejected a conflicting payload at offset 2. Its commit remained at 2 so the conflict stayed visible for investigation.

### Primary references

- [Kafka 4.1.2 · Sink worker processing](https://github.com/apache/kafka/blob/4.1.2/connect/runtime/src/main/java/org/apache/kafka/connect/runtime/WorkerSinkTask.java)
- [Kafka 4.1.2 · Source worker processing](https://github.com/apache/kafka/blob/4.1.2/connect/runtime/src/main/java/org/apache/kafka/connect/runtime/AbstractWorkerSourceTask.java)
- [Kafka Connect user guide and converters](https://kafka.apache.org/41/kafka-connect/user-guide/)
- [Kafka Connect connector development guide](https://kafka.apache.org/41/kafka-connect/connector-development-guide/)
- Kafka 4.1.2 API source for [Connector](https://github.com/apache/kafka/blob/4.1.2/connect/api/src/main/java/org/apache/kafka/connect/connector/Connector.java), [SourceTask](https://github.com/apache/kafka/blob/4.1.2/connect/api/src/main/java/org/apache/kafka/connect/source/SourceTask.java) and [SinkTask](https://github.com/apache/kafka/blob/4.1.2/connect/api/src/main/java/org/apache/kafka/connect/sink/SinkTask.java)
- [SQLite constraint conflict handling](https://www.sqlite.org/lang_conflict.html)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 081, Debezium snapshots and transaction logs](081-debezium-snapshots-and-transaction-logs.md)
