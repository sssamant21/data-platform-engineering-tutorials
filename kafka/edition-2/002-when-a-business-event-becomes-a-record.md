# Chapter 002 — When a business event becomes a record

[Previous · 001](001-what-is-apache-kafka.md) · [Master contents](MASTER-TOC.md#part-01) · Part 01 · Kafka fundamentals and distributed systems

**60 minutes** · Beginner · Read Chapter 001 first. No Kafka installation required. Use the table for the paper exercise or Python 3.11+ for the optional check.

A customer confirms order `o42`. The dashboard shows two payment notifications. Support asks, **“Was the customer charged twice?”**

By the end of this lesson you will be able to describe a business fact as a Kafka record, choose a key and an event ID, interpret timestamps and explain which evidence can settle the payment question.

**Beginner route** — Work through the order example and the table in Section 4 on paper. The Python exercise and details of producer internals are optional. A payload is the business data inside a record. A retry is another attempt to complete an operation. An idempotent operation can be repeated without repeating its intended effect.

## 1. Start with the business decision · 10 minutes

A **command** asks a service to act. An **event** reports something that already happened. The distinction matters because a request can fail.

| Message | Meaning | What can you conclude? |
|---|---|---|
| `CreateOrder` | The customer submitted checkout. | The caller asked to create an order. The outcome is unknown. |
| `OrderCreated` | The order service accepted and saved the order. | An order exists according to the service. Payment may still be pending. |
| `PaymentCaptured` | The payment service recorded a successful capture. | The service reports a capture. Verify disputed charges against the payment ledger. |

Treat each fact as immutable. If the customer later receives a refund, preserve the history by emitting a new `PaymentRefunded` event with its own ID. A dashboard can update its current view while the history explains how that view changed. Retention and compaction policies determine which records remain available for replay.

## 2. Follow the event · 10 minutes

A **producer** writes records to a named stream called a **topic**. A **broker** is a Kafka server that stores and serves records. A **consumer** reads those records. In this example, order and payment services share a topic so that two independent readers can observe the order lifecycle.

```mermaid
flowchart TD
    A["Order service"] -->|"OrderCreated"| C["Kafka topic orders.events"]
    B["Payment service"] -->|"PaymentCaptured"| C
    C --> D["Dashboard consumer"]
    C --> E["Reconciliation consumer"]
    E --> F["Compare capture IDs"]
    G["Payment ledger"] --> F
```

The two readers use separate consumer groups, so each can track its own progress. A dashboard failure can delay the view while reconciliation continues. A successful Kafka write gives no evidence that either reader finished its work.

For this exercise, assume the services have already saved the facts and their event IDs durably. A real system must also address the gap between saving a database change and publishing it. One approach is a transactional outbox, where the business change and publication intent share one database transaction. The publisher may still retry.

## 3. Design the record · 15 minutes

The following JSON shows the **value** of the first record. Our application chooses the field names. Kafka does not generate the business event ID.

```json
{
  "event_id": "e1",
  "order_id": "o42",
  "event_type": "OrderCreated",
  "occurred_at": "2026-12-24T12:00:00Z"
}
```

| Field or metadata | Example | Purpose |
|---|---|---|
| Topic | `orders.events` | Names the stream. |
| Record key | `o42` | Groups records for one order under the configured partitioning rule. |
| Event ID in the value | `e1` | Identifies one fact across retries. We assume IDs are unique across both services. |
| Business time in the value | `occurred_at` | Captures when the service says the event occurred. The suffix `Z` means UTC. |
| Optional header | `schema-version=1` | Tells cooperating readers which contract to expect. |
| Partition and offset | Partition 2, offset 18 | Illustrative location assigned within this topic. Offsets are local to a partition. |

**Why keep both IDs?** A single order can be created, paid and refunded. Deduplicating on `order_id` alone would discard valid transitions. Generate an event ID once for each fact and retain it when retrying. If two services use independent ID spaces, include the source in the identity or use globally unique IDs.

**Optional deeper look.** A partitioner is the rule the producer uses to choose a partition. A serializer converts the key and value into bytes. With Kafka 4.1’s built-in Java partitioner and `partitioner.ignore.keys=false`, identical key bytes and a fixed partition count route the order to the same partition, assuming no explicit partition override. The producer can batch records before sending them to the broker. The partition log establishes append order. Independent producers can publish in a different order from business time.

**Which clock matters?** With `CreateTime`, Kafka uses the producer record timestamp, which the producer can supply or default to its current time. With `LogAppendTime`, the broker assigns its append time. The payload field `occurred_at` remains independent of either choice. If the event occurred at 12:00:00 UTC, reached the broker at 12:00:04 and appeared on screen at 12:00:09, the observed end-to-end delay is nine seconds, assuming synchronized clocks. Those observations alone cannot isolate the cause.

## 4. Investigate the duplicate · 15 minutes

All three observations come from the same topic and partition. The short labels stand for the complete event types above.

| Arrival | Offset | Key | Event ID | Fact | Business time (UTC) |
|---|---|---|---|---|---|
| 1 | 18 | o42 | e1 | Created | 12:00:00 |
| 2 | 19 | o42 | e2 | Paid | 12:01:00 |
| 3 | 20 | o42 | e2 | Paid | 12:01:00 |

Before running the code, count the distinct offsets, orders and event IDs. Predict what should happen if the last row instead says “Refunded” with the same ID.

Save the following as `events.py`. Run `python3 events.py` on Linux or macOS, or `py -3.13 events.py` in Windows PowerShell with Python 3.13 installed. The pairs represent decoded keys and values. No network, credentials or third-party packages are used.

```python
from datetime import datetime, timedelta


def reconcile(records):
    seen = {}
    for key, value in records:
        if not isinstance(value, dict):
            raise ValueError("expected an event object")
        for field in ("event_id", "order_id", "event_type", "occurred_at"):
            if not isinstance(value.get(field), str) or not value[field].strip():
                raise ValueError(f"missing or invalid {field}")
        if len(value) != 4:
            raise ValueError("unexpected event field")
        if key != value["order_id"]:
            raise ValueError("key and order_id differ")
        when = datetime.fromisoformat(value["occurred_at"])
        if when.utcoffset() != timedelta(0):
            raise ValueError("expected a UTC timestamp")
        event_id = value["event_id"]
        if event_id in seen and seen[event_id] != value:
            raise ValueError(f"conflicting payload for {event_id}")
        seen[event_id] = value
    return len(seen), len(records) - len(seen)


created = {
    "event_id": "e1",
    "order_id": "o42",
    "event_type": "OrderCreated",
    "occurred_at": "2026-12-24T12:00:00Z",
}
paid = {
    "event_id": "e2",
    "order_id": "o42",
    "event_type": "PaymentCaptured",
    "occurred_at": "2026-12-24T12:01:00Z",
}
records = [("o42", created), ("o42", paid), ("o42", paid.copy())]
distinct, repeats = reconcile(records)
print(f"arrivals={len(records)} distinct_events={distinct} repeats={repeats}")
```

Expected output

```text
arrivals=3 distinct_events=2 repeats=1
```

**Interpretation.** Three offsets identify three stored records. There is one order and there are two distinct event IDs. Offsets 19 and 20 contain the same decoded key and value for `e2`. The exercise compares those fields only. It cannot establish byte-for-byte equality of the stored records or compare their Kafka timestamps and headers. Reading offset 19 twice would instead be a repeated read of one stored record. Both cases can produce repeated notifications. Kafka producer idempotence can suppress internal retry duplicates within its guarantees. An application that submits the same event again can still create a second record.

**Try a conflict.** Change the last `paid.copy()` to `paid | {"event_type": "PaymentRefunded"}`. Expect `ValueError: conflicting payload for e2`. Restore the original line afterward. A genuine refund needs its own ID. Preserve conflicting evidence for investigation.

<details>
<summary>Optional regression checks · append to the restored script and run again</summary>

```python
assert reconcile(records) == (2, 1)
assert reconcile([]) == (0, 0)
assert reconcile(records[:2]) == (2, 0)
assert reconcile(records + [records[0]]) == (2, 2)
for key, change, expected in [
    ("o43", {}, "key and order_id differ"),
    ("o42", {"event_id": ""}, "missing or invalid event_id"),
    ("o42", {"occurred_at": "2026-12-24T12:01:00"}, "expected a UTC timestamp"),
    ("o42", {"event_type": "PaymentRefunded"}, "conflicting payload for e2"),
]:
    try:
        reconcile(records + [(key, paid | change)])
    except ValueError as error:
        assert str(error) == expected
    else:
        raise AssertionError(expected)
print("8 checks passed")
```

Run with normal Python settings so assertions are enabled. The last line should read `8 checks passed`.

</details>

This exercise accepts a list of decoded pairs with exactly the four named string fields. An extra field stops this lab for review. In a real application, define compatible extensions in the event contract. Python can compare a Boolean and an integer as equal, so unrestricted dictionary equality could miss a type change in an extra field. The timestamp must parse with Python’s `datetime.fromisoformat` and have a zero UTC offset. This accepts `+00:00` as well as `Z`. It checks neither a strict wire format nor a list of allowed event types. The script compares complete dictionaries in memory. Its storage grows with the number of distinct IDs and disappears on restart. It performs no payment action. In a real payment workflow, use durable idempotency at the business operation boundary, such as a stable payment request ID accepted by the provider. Different event IDs can still refer to the same payment attempt.

## 5. Respond to support · 5 minutes

1. Preserve the cluster, topic instance, partition, offsets, leader epochs when available, event IDs and observation times. Avoid copying customer or payment secrets into logs.
2. Compare the service's payment attempt reference with authoritative capture IDs and statuses. The teaching fixture deliberately omits those references.
3. If the reference is missing or conflicting, escalate to the payments owner. Avoid retrying a charge or issuing a refund based on notification count.
4. Check dashboard freshness, repeat counts and conflicting-ID counts separately. An increase in repeat counts warrants investigation even when the ledger is correct.

A defensible response is “We found two records for the same reported payment event. We need the payment ledger to confirm how many captures succeeded.”

## 6. Knowledge check · 5 minutes

1. Which ID should remain constant when an order goes from created to paid?
2. Can two different partitions both contain offset 18?
3. **Interview question** — What evidence distinguishes a repeated read from a second publication?

<details>
<summary>Answer key</summary>

1. Keep the order ID and use a new event ID because payment is a new fact.
2. Yes. Compare offsets within a partition of the same topic and cluster.
3. Compare the cluster, topic instance, partition and offset. In an unchanged log, observing the same location twice indicates a repeated read. If the log was truncated, compare the event ID, payload and leader epoch (leadership generation) before drawing that conclusion. Distinct locations with identical event identities and payloads show multiple stored copies. Investigate producer and relay logs before assigning a cause.

</details>

**Takeaway** — The order ID groups related facts, the event ID identifies a fact, and the offset locates a stored record. Use the payment ledger to establish financial outcomes.

## Primary references

- [Apache Kafka 4.1 · Events, topics and partitions](https://kafka.apache.org/41/getting-started/introduction/)
- [Apache Kafka 4.1 · ProducerRecord and timestamp behavior](https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/producer/ProducerRecord.html)
- [Apache Kafka 4.1 · ConsumerRecord and record location](https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/consumer/ConsumerRecord.html)
- [Apache Kafka 4.1 · KafkaProducer and idempotent retry limits](https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/producer/KafkaProducer.html)
- [AWS Prescriptive Guidance · Transactional outbox pattern](https://docs.aws.amazon.com/prescriptive-guidance/latest/cloud-design-patterns/transactional-outbox.html)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 003, Requests, queues and replayable logs](003-requests-queues-and-replayable-logs.md)
