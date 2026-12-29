# Chapter 029 — Transactions and external side effects

[Previous · 028](028-group-coordination-and-rebalancing.md) · [Master contents](MASTER-TOC.md#part-05) · Part 05 · Producers, consumers and delivery semantics

**60 minutes** · Failure investigation · [Python 3.11+ and SQLite lab](transaction-boundary.py) or paper · No Kafka cluster required

A payment worker receives `pay-42`. The payment provider accepts the charge, then the Kafka transaction aborts. After restart, the worker reads the same event again. **Can the customer be charged twice even if a downstream Kafka reader sees only one result?**

You will trace the input offset and output record through a transaction, reproduce the failure with two temporary databases and decide what the worker should do when the commit response never arrives.

## 1. Draw the transaction boundary · 10 minutes

A **transaction** groups changes under one commit or abort decision. **Atomic** means the included changes succeed or fail together. A **side effect** is an observable change caused by processing, such as writing a receipt or sending a payment request.

Start with a Kafka-only workflow. A consumer in group `payment-checks` reads a payment request, checks its format and produces a validation result. The input and output topics belong to the same Kafka cluster.

| Item | Before processing | After a successful transaction | After a confirmed abort |
|---|---|---|---|
| Input record at partition 0, offset 40 | Present | Still present | Still present |
| Group’s committed next position | 40 | 41 | 40 |
| New validation result visible to a `read_committed` reader | No | Yes, once the partition is readable through that record | No |
| Running consumer’s position after polling offset 40 | 41 | 41 | Still 41 unless repositioned |

The transaction includes the **output write and the group offset update**. Polling the input does not remove it. Aborting does not rewind the consumer’s in-memory position. That distinction matters if a worker keeps running after a failure.

Now add a payment provider. Its database has a separate commit decision.

```mermaid
flowchart TD
    A["Input pay-42 at offset 40"] --> B["Payment worker"]
    B --> C["Provider accepts charge"]
    B --> D["Kafka transaction"]
    D --> E["Payment result"]
    D --> F["Group next offset 41"]
    C --> G["Provider ledger"]
```

The two Kafka changes share a decision. A Kafka abort cannot reverse a charge already recorded in the provider ledger. The arrows show ownership of changes. Section 4 traces their timing.

## 2. Follow the Kafka 4.1 Java API · 15 minutes

Assume a single processing worker, a subscribed consumer and a transactional producer. All records returned by one poll are processed together. Use the following settings for the Kafka-only validation workflow.

| Component | Setting | Purpose |
|---|---|---|
| Producer | `transactional.id=payment-checks-worker-0` | A stable ID for this logical worker across restarts. Concurrent workers need distinct IDs. |
| Input consumer | `group.id=payment-checks` | Identifies the offsets being advanced. |
| Input consumer | `enable.auto.commit=false` | Prevents independent automatic commits. |
| Input and downstream consumers | `isolation.level=read_committed` | Excludes aborted transactional records from processing. |

Setting a transactional ID enables producer idempotence and its configuration requirements. [Chapter 026](026-retries-idempotence-and-ordering.md) explains why a new application submission can still represent a duplicate business operation.

The following Java fragment shows the successful path. The application supplies initialized clients and a pure `validationResult` function that builds an output record without calling an external service. Imports, resource management and the failure paths in Section 3 are omitted.

```java
producer.initTransactions();  // Once per producer instance, before the poll loop.

var records = consumer.poll(java.time.Duration.ofMillis(250));
if (!records.nextOffsets().isEmpty()) {
    producer.beginTransaction();
    for (var record : records) {
        producer.send(validationResult(record));
    }
    producer.sendOffsetsToTransaction(
        records.nextOffsets(), consumer.groupMetadata());
    producer.commitTransaction();
}
```

1. **Initialize.** The producer resolves unfinished work from an earlier instance with the same transactional ID and obtains its producer identity. A newer instance can fence the old one, preventing it from continuing to write under that identity.
2. **Begin and send.** Each output belongs to the current transaction. An individual send can succeed while the transaction is still open.
3. **Stage offsets.** Supply the next positions for the fully processed poll and the consumer’s current group metadata. Successful return from `sendOffsetsToTransaction` means the coordinator acknowledged the request. The group offsets are still pending.
4. **Commit.** The producer completes outstanding sends and requests the transaction decision. A failed transactional send can cause the commit to throw. Treat only a successful commit as confirmation. Do not also call `consumer.commitSync()` or `consumer.commitAsync()` for this workflow. An independent commit could advance the group without the output.

An empty record list does not prove there was no progress. The map can contain progress past control records even when the loop produces no output. In that case this path commits only the input positions. Keep the whole processing cycle within the poll budget and the open transaction within its transaction timeout.

If you process only part of a poll, the complete `records.nextOffsets()` map can skip unfinished records. Review [Chapter 027](027-consumer-polling-and-offset-commits.md) before designing partial checkpoints.

## 3. Distinguish an abort from an unknown outcome · 10 minutes

Choose the recovery path from the operation that failed and its documented exception. A blanket catch block that aborts every error can issue the wrong operation.

| Observation | Response |
|---|---|
| A recoverable processing failure occurs before commit begins | Abort the open transaction if the producer is still usable. After confirmed abort, resume from verified committed positions before processing another batch. |
| `commitTransaction()` times out | The commit may already be completing. Retry the same commit on the same usable producer within a bounded policy, or close the producer. Do not switch to abort. |
| `abortTransaction()` times out | Retry that abort on the same usable producer or close it. Do not switch to commit. |
| The producer is fenced | Stop and close the old instance. Investigate duplicate worker identities before restarting. |
| A rebalance invalidates ownership | Stop using stale group metadata. Check transaction status and current ownership before recovery. |

After closing a producer with an uncertain outcome, initialize its replacement with the correct stable transactional ID. Let initialization resolve earlier transactions. Rejoin the group and verify stored positions before resuming. If continuing after a confirmed abort, seek only partitions still owned or recreate the consumer to resume from committed positions. Follow the handoff rules in [Chapter 028](028-group-coordination-and-rebalancing.md).

### Why can a reader appear stuck?

Imagine an open transaction begins at output offset 120. An unrelated nontransactional event follows at 121 on that partition. A `read_committed` reader can be held before 120 until the earlier transaction resolves. If it aborts, the reader can skip the aborted record and proceed to 121 once the range is stable.

A `read_uncommitted` consumer can see aborted writes. Kafka 4.1 uses that isolation level by default. Check the actual reader configuration before interpreting a duplicate or a gap. Even a committed transaction spanning several partitions need not arrive in one consumer poll.

## 4. Reproduce the external charge failure · 15 minutes

Return to the payment incident. This deliberately unsafe worker contacts the provider before committing its Kafka result. Assume the provider records the charge and replies successfully. The worker then aborts the stream transaction. Its replacement starts at the unchanged group offset and completes a second attempt.

Run the worksheet from the Edition 2 directory. Windows users with the Python 3.13 launcher can use `py -3.13 transaction-boundary.py`.

```bash
python3 transaction-boundary.py
```

The script creates two temporary SQLite files per trial. One stores a mock charge. The other stores result rows and a simulated Kafka group position in one local transaction. Connections close and reopen between attempts. The script removes its temporary files on completion and never contacts Kafka or a real provider.

```text
guard=False first | next=40 results=0 charges=1
guard=False restart | next=41 results=1 charges=2
guard=True first | next=40 results=0 charges=1
guard=True restart | next=41 results=1 charges=1
```

**Read the second line carefully.** The stream contains one committed result and the next position is 41. The provider recorded two charges. Counting Kafka results alone would miss the incident.

In the guarded trial, the provider uses a unique index on `event_id`. A repeated insert for `pay-42` leaves the existing charge in place. This works because the example defines exactly one intended charge per event ID. A legitimate second charge requires its own operation ID.

SQLite rolls back the staged result row. Kafka can retain aborted records in its physical log while filtering them from committed readers. The exercise models **visible outcomes**. It does not simulate Kafka transaction markers, fencing, network timeouts or concurrent requests.

### Design the recovery contract

| Destination | Practical approach | Verification |
|---|---|---|
| Another Kafka topic in the same cluster | Commit the output and input group offsets together. | Inspect the committed output and stored next positions after recovery. |
| An application database | Save the event ID and business effect in one database transaction. On replay, allow the effect only for a newly accepted ID. | Verify a repeated delivery leaves balances and row counts correct. |
| An external payment service | Persist a stable operation key before attempting the charge. Use the provider’s documented idempotency and lookup facilities where available. | Reconcile the provider reference, amount, currency and final status before another attempt. |

A provider may retain idempotency keys for a limited period. Confirm the scope and lifetime cover the recovery window. If the outcome remains ambiguous and the provider cannot safely identify the earlier operation, hold it for reconciliation. Issuing a fresh key could create another charge.

Reversing the order also creates a failure window. If Kafka commits a payment-success record before the provider call and the worker crashes, the stream can claim success for a charge that never happened. A safer design can publish a payment **intent**, then let a dedicated worker perform and reconcile the external operation before recording its outcome.

## 5. Make the incident decision · 5 minutes

The dashboard shows one committed result for `pay-42`. The provider shows two request IDs. One is settled and the other has an unknown status.

1. Pause further attempts for this operation. Preserve the redacted operation key, provider references, Kafka topic-partition, input offset and transaction error.
2. Compare provider outcomes against the internal ledger. Two requests alone cannot establish two settlements.
3. If a duplicate settlement is confirmed, follow the payment owner’s approved correction process. An offset reset cannot reverse a settlement.
4. Resume only after the expected business state is verified and a repeated request can be handled safely.

## 6. Check your understanding · 5 minutes

1. The producer successfully staged offset 41 and then confirmed an abort. What is the group’s committed next position?
2. The running consumer already advanced to 41. Will aborting automatically return offset 40 on its next poll?
3. Can a worker immediately abort after `commitTransaction()` times out?
4. Which two counts reveal the failure in the unguarded trial?

**Answers**

1. It remains 40 because the staged update never committed.
2. No. Restore the position from the verified group checkpoint while respecting current ownership.
3. No. The commit may be in progress. Retry that operation as documented or close the producer and recover.
4. One committed stream result and two mock charges. Reconcile the external outcome separately.

## Primary references

- [Apache Kafka 4.1 · Transactional producer methods and error handling](https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/producer/KafkaProducer.html)
- [Apache Kafka 4.1 · Delivery semantics and external systems](https://kafka.apache.org/41/design/design/)
- [Apache Kafka 4.1 · Consumer isolation and the last stable offset](https://kafka.apache.org/41/configuration/consumer-configs/)
- [Apache Kafka 4.1 · Transactional IDs and producer settings](https://kafka.apache.org/41/configuration/producer-configs/)
- [SQLite · Conflict handling for duplicate keys](https://www.sqlite.org/lang_upsert.html)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 030, Replay a failed payment workflow](030-replay-a-failed-payment-workflow.md)
