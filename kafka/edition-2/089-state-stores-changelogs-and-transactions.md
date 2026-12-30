# Chapter 089 — State stores, changelogs and transactions

[Previous · 088](088-event-time-windows-and-joins.md) · [Master contents](MASTER-TOC.md#part-15) · Part 15 · Schemas and Kafka Streams

**60 minutes** · [Python 3.11+ recovery lab](streams-commit-lab.py) · No Kafka cluster required

## 1. Can a record run twice and count once? · 5 minutes

An order processor adds $7 to Ada's running total and calls a notification service. The worker fails. After recovery the dashboard shows the correct $17 total, but Ada received two notifications.

Which part of the system recovered correctly? To answer, trace three things separately. Where does the application remember Ada's total? Which input will it process next? Who can undo a notification that was already delivered?

This lesson uses one Kafka Streams task, one input partition and a logged key-value store. Each input represents an accepted order. Amounts are integer cents. We assume the records are already keyed by customer as discussed in [Chapter 087](087-streams-topologies-and-repartitioning.md).

## 2. Locate the state · 15 minutes

A **state store** holds information a processor needs across records. A stateless filter can evaluate one order in isolation. A running total needs the previous value for the same customer.

| Input offset | Event ID | Customer | Amount added | Store value after the update |
| ---: | --- | --- | ---: | ---: |
| 0 | e1 | Ada | 1,000 | Ada = 1,000 |
| 1 | e2 | Bo | 500 | Bo = 500 |
| 2 | e3 | Ada | 700 | Ada = 1,700 |

A task owns the local portion of the store for its assigned work. A persistent local store can help restart a task quickly when its files remain usable. If the task moves to a machine with no local copy, it needs another way to recover.

### What a changelog preserves

For the logged store in this example, Kafka Streams records state changes in an internal Kafka **changelog topic**. Imagine the committed store updates are Ada → 1000, Bo → 500 and Ada → 1700. Restoring the latest value for each key yields Ada = 1700 and Bo = 500.

**Do not add 1000 and 1700 during restoration.** The changelog values in this example are replacement totals. The original order events contain the amounts to add. Applying the same arithmetic to both histories would overcount Ada's orders.

A compacted key-value changelog can discard older values for the same key. Caching can also combine intermediate updates. Preserve an independent event history if you need to audit every individual order. Windowed stores can have different retention requirements because several windows for one key may still matter.

| Artifact | Question it answers |
| --- | --- |
| Input topic | Which events were available to process? |
| Local store | What state does this task currently hold? |
| Changelog | Which logged updates can rebuild the store? |
| Committed input position | Where should processing resume? |
| Output topic | Which results were published for downstream readers? |

A standby replica can maintain a local copy of task state on another instance. It may reduce restoration time, but can still need to catch up. Check that there is enough capacity and an independent failure domain for any standby you depend on.

## 3. Draw the transaction boundary · 15 minutes

The Kafka Streams default processing guarantee in Kafka 4.1 is `at_least_once`. The following application property selects exactly-once processing for a compatible deployment.

```properties
processing.guarantee=exactly_once_v2
```

For this Kafka-to-Kafka path, the transaction ties together committed input positions, records written to the state changelog and results written to Kafka output topics. The local store can be updated during processing. Recovery must bring it back into agreement with committed progress before resuming.

A separate Kafka consumer reading transactional output should use the following consumer setting when it must exclude aborted writes.

```properties
isolation.level=read_committed
```

This consumer can wait behind an open transaction. It still receives nontransactional records. Check the actual output producer and downstream consumer settings when investigating unexpected results.

### Compare two crash points

Assume e1 and e2 have committed. The next input position is 2. The task processes e3 and sends a notification before the Kafka transaction finishes.

| Observation | Failure before commit, transaction aborted | Failure after successful commit |
| --- | --- | --- |
| Committed next input position | 2 | 3 |
| Restored Ada total | 1,000 | 1,700 |
| Does this restart process offset 2 again? | Yes | No |
| Final committed Ada total | 1,700 after retry | 1,700 |
| External notification effects without protection | Two if both attempts succeed | One in this trace |

The table assumes a known transaction outcome. A lost response alone does not tell an operator whether the commit succeeded. Recover using the framework's committed state and inspect durable evidence before initiating any manual replay.

### Where exactly-once processing ends

An HTTP request, email or independent database update does not automatically participate in a Kafka transaction. A crash can leave an external effect visible even when Kafka aborts the corresponding transaction.

One design publishes a notification request to a Kafka topic inside the Streams transaction. A separate dispatcher reads committed requests and supplies a stable event ID to a destination that durably enforces idempotency. The dispatcher can still fail after delivery and before saving its own progress. Test that retry against the destination. Keep evidence of the accepted request and reject conflicting payloads under the same ID.

## 4. Reproduce the failure · 15 minutes

Download [streams-commit-lab.py](streams-commit-lab.py). Run it from its directory. On Windows with the Python 3.11 launcher, use `py -3.11` in place of `python3`.

```bash
python3 streams-commit-lab.py --case before
```

Expected output

```text
restart (2, {'Ada': 1000, 'Bo': 500})
attempts [0, 1, 2, 2]
committed [(0, 'Ada', 1000), (1, 'Bo', 500), (2, 'Ada', 1700)]
restored {'Ada': 1700, 'Bo': 500}
effects ['e1', 'e2', 'e3', 'e3']
```

Read the first line as the next input position followed by the restored store at restart. The attempt list contains offset 2 twice. The committed output includes one result for that offset. The last line records two successful external effects for e3.

Open `simulate()`. The program writes a state update, output row and next input position inside one SQLite transaction. A Python list records external effects outside that transaction. When the simulation rolls back, the list survives. The program discards its working state and calls `restore()` to rebuild it from committed replacement values.

The script uses an in-memory database that survives the simulated task reset within one process. It models one transaction per record for clarity. Kafka Streams can group multiple records into a transaction. The exercise does not run a Kafka transaction coordinator, persist files through a real process crash or measure RocksDB restoration.

### Compare the other runs

```bash
python3 streams-commit-lab.py --case clean
python3 streams-commit-lab.py --case after
python3 streams-commit-lab.py --case protected
python3 streams-commit-lab.py --case duplicate
```

| Case | Input offsets attempted | Final Ada total | Successful e3 effects |
| --- | --- | ---: | ---: |
| clean | 0, 1, 2 | 1,700 | 1 |
| before | 0, 1, 2, 2 | 1,700 | 2 |
| after | 0, 1, 2 | 1,700 | 1 |
| protected | 0, 1, 2, 2 | 1,700 | 1 |
| duplicate | 0, 1, 2, 3 | 2,400 | 2 |

The protected case models a destination that recognizes a repeated event ID. It compares the customer and cents on retry and raises an error on conflicting content. This protection covers notifications only. A second input offset still contributes to the aggregate. The in-memory dictionary records the first payload and the list records successful effects. Both disappear on process exit. A production destination must retain its idempotency records across failures and for the required replay period.

**Why does the duplicate case reach $24?** The input now contains e3 at two different offsets. The application adds $7 for each input record. Kafka's transaction guarantee cannot infer that those records represent a single business event. A unique-order total requires a separate deduplication rule and a retention policy for event identities.

**Investigate a stalled committed reader.** An open transaction can hold the last stable offset behind the high watermark, delaying later records in that partition even when they are nontransactional. Inspect transaction completion before declaring records missing. The configured commit interval helps explain timing but cannot guarantee a delivery deadline.

## 5. Verify recovery and report · 10 minutes

A replacement task reports RUNNING. Collect these checks before closing the incident.

1. Confirm the application ID, topology version, store identity and assigned input partitions. A changed application ID can select a different consumer group and internal topics.
2. Check changelog availability, restoration progress and the resumed input positions. Preserve the evidence before considering any state deletion or application reset.
3. Compare the restored totals with an independent calculation from the same input boundary. Use the same key, filtering, duplicate and window rules. For time-based reports, include the [late-event policy](088-event-time-windows-and-joins.md).
4. Verify committed downstream results and reconcile external requests using stable event IDs. Record unresolved duplicates separately.

**Example handoff**

> The task retried offset 2 after the first transaction aborted. The restored store and committed output agree on Ada's $17 total. The notification history contains two effects for e3. The dispatcher owner will verify destination idempotency and reconcile the duplicate before we close the incident.

**Self-check** — If compaction leaves one changelog entry for Ada, can you prove how many orders she placed? The entry can restore her total. Recover the individual events from an appropriate retained history to establish the order count.

**Lab observation.** The process stopped after calculating Bo’s new total of 700 and before forwarding that result. The committed next input offset remained 4. After restart, the application attempted the same calculation again and published one committed update. A separate transaction probe exposed both an aborted and a committed value to a read-uncommitted consumer. Only the committed value reached the read-committed consumer.

### Primary references

- [Kafka Streams processing guarantees](https://kafka.apache.org/41/streams/core-concepts/) and [state restoration architecture](https://kafka.apache.org/41/streams/architecture/)
- [Kafka Streams configuration](https://kafka.apache.org/41/configuration/kafka-streams-configs/) and [consumer isolation levels](https://kafka.apache.org/41/configuration/consumer-configs/)
- [Managing Kafka Streams internal topics](https://kafka.apache.org/41/streams/developer-guide/manage-topics/)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 090, Recover a stateful application](090-recover-a-stateful-application.md)
