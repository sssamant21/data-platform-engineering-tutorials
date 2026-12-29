# Chapter 027 — Consumer polling and offset commits

[Previous · 026](026-retries-idempotence-and-ordering.md) · [Master contents](MASTER-TOC.md#part-05) · Part 05 · Producers, consumers and delivery semantics

**60 minutes** · Recovery lab · [Python 3.11+ and SQLite worksheet](consumer-restart.py) or paper · No Kafka cluster required

A payments worker receives three events and saves two receipts before it stops. On restart, the dashboard reports zero consumer lag. The database still has only two receipts. **Which offset did the worker save too early?**

You will trace a Java consumer through one poll, predict what survives a restart and use a temporary database to check your answer. The exercise writes synthetic receipts only. It never contacts a payment system.

## 1. Track three positions · 10 minutes

A Kafka consumer calls `poll()` to obtain records. For a consumer group, Kafka stores a committed offset for each topic-partition. On a normal restart with a valid commit and no explicit seek, the group resumes from that saved **next position**.

Use group `receipts` and partition 0 of `payments.v1`. The group has already completed everything before offset 40. The last committed offset is 40. The partition contains three more records at 40, 41 and 42. Its end position is 43. Assume no new arrivals, open transactions, retention changes or assignment changes during the example.

| Position | Who tracks it? | Immediately after polling all three records |
|---|---|---:|
| Consumer position | The running consumer, for the next fetch | 43 |
| Group commit | Kafka, for resuming the group | 40 |
| Durable next position | The application, based on completed work | 40 |

**Durable** means the work survives the worker stopping. In this exercise a database transaction must commit before a receipt counts. The durable next position is the first unfinished record in processing order. Kafka cannot read that fact from the application database.

After saving receipts 40 and 41, the durable next position becomes **42**. The consumer position is still 43. If the group now commits 43, it tells the next worker to start after the unfinished record.

## 2. Identify the crash windows · 10 minutes

Assume each row begins with the same three-record poll. The worker stops at the point shown. The committed offset in each row is the value actually stored by Kafka.

| Where the worker stops | Durable receipts | Committed next | What the next worker receives |
|---|---|---:|---|
| Before any writes or new commit | None | 40 | 40, 41, 42 |
| After two writes, before committing | 40, 41 | 40 | 40, 41, 42, including two repeats |
| After committing the full poll too early | 40, 41 | 43 | Nothing. Receipt 42 is missing. |
| After committing only the completed portion | 40, 41 | 42 | 42 |
| After all writes, before committing | 40, 41, 42 | 40 | All three again |
| After all writes and a successful commit | 40, 41, 42 | 43 | Nothing. All receipts exist. |

The third and sixth rows both have zero committed lag because 43 − 43 = 0. Only one has complete business results. In the third row the record is still in Kafka. The group skipped it.

Saving work before committing offsets allows redelivery after a crash. This is the usual **at-least-once** processing pattern when failures are retried and history remains available. Committing first creates a window where the application can miss work permanently unless an operator repairs it.

[Chapter 026](026-retries-idempotence-and-ordering.md) covered producer retries. A producer can write a single Kafka record and the consumer can still process that one record twice.

## 3. Run the restart lab · 15 minutes

Run from the Edition 2 directory. On Windows with the Python 3.13 launcher, use `py -3.13 consumer-restart.py`.

```bash
python3 consumer-restart.py
```

The script uses Python’s standard `sqlite3` module. Each trial creates a private temporary database, commits one receipt at a time, closes the connection and reopens it. The second connection processes every fixture record at or beyond the supplied group commit. The temporary directory is removed when the trial ends.

The connection change models loss of the worker’s memory. Kafka positions are supplied inputs. The exercise does not kill a process, interrupt a database transaction or run a broker.

```text
done=0 commit=40 | repeated=[] | missing=[] | rows=3
done=2 commit=40 | repeated=[40, 41] | missing=[] | rows=3
done=2 commit=43 | repeated=[] | missing=[42] | rows=2
done=2 commit=42 | repeated=[] | missing=[] | rows=3
done=3 commit=40 | repeated=[40, 41, 42] | missing=[] | rows=3
done=3 commit=43 | repeated=[] | missing=[] | rows=3
```

- `done` counts receipts committed before the simulated stop.
- `commit` is the group’s next position at restart.
- `repeated` lists offsets attempted again whose event IDs already existed.
- `missing` lists offsets with no receipt after replay. `rows` counts stored IDs.

**Why did five repeated insert attempts across the second and fifth trials create no extra rows?** The database uses the stable event ID as a primary key. Each insert uses `ON CONFLICT(event_id) DO NOTHING`. A repeated ID cannot create a second receipt in that database.

Here the receipt is the entire local effect. If a worker also changes an account balance, apply that change only when the event ID is newly accepted and commit both in one database transaction. A local receipt cannot guarantee that an external card processor charged the account exactly once.

## 4. Design a safe commit loop · 15 minutes

The Kafka 4.1 Java client enables automatic offset commits by default. Automatic commits track consumer progress. They cannot determine whether an asynchronous worker finished a database write. For the explicit checkpoint pattern below, set `enable.auto.commit=false` and keep ownership of the consumer on one thread.

### Start with one complete poll

The following Java fragment assumes an initialized, subscribed `KafkaConsumer<String, String>` named `consumer`. The application supplies `saveReceiptOnce`, which returns only after durable success or verification of an identical prior receipt. It throws if processing fails. The enclosing worker stops on any unhandled failure and closes its consumer.

```java
var records = consumer.poll(java.time.Duration.ofMillis(250));
for (var record : records) {
    saveReceiptOnce(record);
}
if (!records.nextOffsets().isEmpty()) {
    consumer.commitSync(records.nextOffsets());
}
```

The commit is reached only when the entire returned set has completed. A poll can advance past transaction markers without returning application records. Checking the next-offset map also captures that progress. This assumes no unfinished work from an earlier poll. If a write fails, stop this processing path. Catching the error and polling again without repositioning can advance past the failed record. Restart from the verified group commit or deliberately seek to an appropriate recovery position while the partition is still assigned.

`commitSync` waits for the commit result or an error. A timeout does not establish which offset was saved. Inspect the actual group commit and durable results before recovery. `commitAsync` returns without waiting. Observe its callback and guard against sending an older failed checkpoint after newer work has advanced. Neither method commits a database transaction.

### Handle partial work by partition

Suppose a poll returns records from two partitions. The worker pool reports these completions.

| Partition | Returned offsets | Durable completions | Next position safe to commit |
|---|---|---|---:|
| P0 | 40, 41, 42 | 40 and 42 | 41 |
| P1 | 80, 83, 87 | 80 and 83 | 87 |

P0 must resume at 41. Committing 43 because 42 completed would skip unfinished work. If 42 is delivered again, duplicate protection matters.

P1 has gaps, as can happen after [compaction](022-compaction-tombstones-and-state-reconstruction.md). The next actual unprocessed record is 87. Track completion in the order records were returned for that partition. Once all its records are finished, use that partition’s entry from `records.nextOffsets()`. Preserve the leader epoch when constructing partial checkpoints from the next record.

With asynchronous workers, pause outstanding partitions as needed, keep polling for group progress and commit only completed work for partitions still assigned. Before sending a delayed checkpoint, verify that the same assignment still owns the work. A partition may have been revoked and then reassigned to this very process. A pause affects future polls. It does not put already returned records back. Chapter 028 examines what to do when ownership changes.

## 5. Check the time budget · 5 minutes

The team proposes processing 500 records sequentially. Assume each database write takes 650 ms, other work including the commit takes 5 seconds and `max.poll.interval.ms` is 300,000 ms.

- Processing takes 500 × 650 ms = 325 seconds.
- Total time between polls is about 330 seconds, exceeding the budget by 30 seconds.
- With 300 records at the same rate, the estimate falls to 200 seconds, leaving 100 seconds for variation.

`max.poll.records` limits how many records a poll returns. The client may cache additional fetched records. The timeout passed to `poll()` controls waiting for records and does not grant extra processing time. Exceeding the maximum poll interval can lead to loss of partition ownership and failed commits.

Benchmark the slowest expected batches, including downstream retries and pauses, before choosing a limit. The arithmetic above is a planning example.

## 6. Check your understanding · 5 minutes

1. The poll returns 40–42. Only receipt 40 has committed. What is the largest safe next position?
2. The group committed 43, but receipt 42 is missing. Will changing `auto.offset.reset` to `earliest` repair the gap?
3. A commit request times out after all three database writes succeed. What evidence should the operator preserve?

**Answers**

1. Commit 41. The next worker still needs to process 41 and 42.
2. No. The current commit is valid. Confirm the missing event ID and use a controlled repair, as in [Chapter 024](024-investigate-missing-history.md).
3. Capture the topic-partition, group, attempted next position, actual stored commit, error and durable event IDs. Reconcile the database before assuming a replay is harmless.

## Primary references

- [Apache Kafka 4.1 · Java consumer positions, polling, thread safety and commit methods](https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/consumer/KafkaConsumer.html)
- [Apache Kafka 4.1 · Per-partition next offsets](https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/consumer/ConsumerRecords.html)
- [Apache Kafka 4.1 · Automatic commits, poll limits and offset reset behavior](https://kafka.apache.org/41/configuration/consumer-configs/)
- [SQLite · UPSERT and conflict handling](https://www.sqlite.org/lang_upsert.html)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 028, Group coordination and rebalancing](028-group-coordination-and-rebalancing.md)
