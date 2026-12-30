# Chapter 005 — Partial failures, time and event ordering

[Previous · 004](004-latency-throughput-and-backlog.md) · [Master contents](MASTER-TOC.md#part-01) · Part 01 · Kafka fundamentals and distributed systems

**60 minutes** · Beginner · Complete the investigation on paper. The Python check is optional.

At 10:00 the store’s order service loses its connection to Kafka while publishing a payment update. Later, a dashboard shows one payment twice. A second order appears to have been paid before it was created.

Did Kafka lose a record, duplicate it or change its order? Start by separating what the sender knows, what Kafka stored and what the business recorded.

By the end of this lesson you will be able to explain an uncertain write, reconstruct two order histories and identify when the evidence is insufficient to retry an action.

## 1. What did the sender actually learn? · 10 minutes

A **partial failure** means one part of a system fails while other parts continue working. A producer can lose its network connection while the broker remains healthy. An **acknowledgement** is a reply confirming that the requested write conditions were met.

Assume the producer expects a broker acknowledgement. It sends a record but receives no definitive reply before its deadline.

```mermaid
flowchart TD
    A["Producer sends payment event"] --> B{"What happened on the network?"}
    B -->|"Request lost"| C["Broker never received this attempt"]
    B -->|"Reply lost after commit"| D["Kafka stored the record"]
    C --> E["Sender has no confirmation"]
    D --> E
    E --> F["Check durable evidence before acting"]
```

Both paths can look identical to the sender. A timeout alone establishes that the sender did not receive confirmation in time. It cannot tell us which path occurred. Other errors can be more specific, such as a local failure to encode a record before sending.

**Pause and predict.** If the service sends the same business event again as a fresh request, what could happen in the second path? Both copies could be stored. Repeating the payment itself would be a separate decision with a different risk.

## 2. Which order are we talking about? · 10 minutes

Imagine a shopkeeper writes “order created” on a slip, then “payment received” on another. Two couriers take the slips to the office. The second courier arrives first. The office can accurately record the arrival sequence even though the business steps happened in the opposite sequence.

| Evidence | What it tells you | What it cannot establish alone |
|---|---|---|
| Business time | When the source says the event happened | A reliable global order across machines with different clocks |
| Kafka record timestamp | Producer time under `CreateTime` or broker append time under `LogAppendTime` | When a payment actually settled |
| Partition and offset | The order in which records appear within that partition | Which of two partitions received an event first |
| Processing time | When a particular application handled a record | The order in which the source changed |
| Order version | The sequence assigned by the order’s authoritative source | The sequence of changes to a different order |

**Clock skew** means two clocks disagree. If a payment happens two seconds after order creation but the payment machine’s clock is five seconds slow, the payment timestamp can appear three seconds earlier. Even synchronized clocks cannot prevent an earlier event from spending longer in transit.

**Causality** means one step depends on another. In this store, a payment capture requires an existing order. That rule gives us a dependency to investigate when timestamps disagree.

## 3. What Kafka preserves · 10 minutes

Kafka assigns offsets within a partition. A reader moving forward through that partition sees stored records in offset order. If two publishers send different updates for the same order, Kafka can receive the later business update first. It does not inspect the business fields and rearrange the log.

Using the order ID as a key helps keep one order’s records together when all producers honor the same key bytes with the same deterministic keyed rule, a fixed partition count and no explicit overrides. It cannot correct a publication sequence that was already reversed. Parallel application workers can also finish processing in a different order from the one in which they read records.

### Three ways an event can appear twice

| Observation | Possible explanation | What to check |
|---|---|---|
| Same location read twice in an unchanged log | A reader restarted or replayed a record. | Saved reading position and restart history |
| Same event ID at two offsets | The ID was stored twice. Compare the payloads to rule out conflicting reuse. | Source event, publisher attempts and retry history |
| One stored record, two notifications | The downstream action may have been repeated. | Worker attempts and provider receipts |

**Optional producer detail.** An idempotent producer can prevent duplicates caused by its own protocol retries within Kafka’s guarantees. An application submitting another send for the same business fact is a new operation. Also, with idempotence disabled, retries enabled and more than one request in flight per connection, a later batch can succeed before an earlier failed batch is retried. Chapter 026 revisits producer retries.

## 4. Paper lab · Reconstruct the two orders · 20 minutes

For this exercise the order database assigns a consecutive **version** to each change for one order, starting at 1. Each version has one event ID. Retries preserve both. Independent publishers can deliver updates at different speeds. These are rules of our example application. Kafka does not create the business versions.

Here is the dashboard’s observation sequence for one topic. The times come from the source. The case is independent of the earlier chapters’ example IDs.

| Observed | Partition | Offset | Order | Event ID | Version | State | Source time |
|---:|---:|---:|---|---|---:|---|---|
| 1 | 1 | 30 | B | b2 | 2 | Paid | 10:00:04 |
| 2 | 0 | 80 | A | a1 | 1 | Created | 10:00:01 |
| 3 | 1 | 31 | B | b1 | 1 | Created | 10:00:02 |
| 4 | 0 | 81 | A | a2 | 2 | Paid | 10:00:05 |
| 5 | 0 | 82 | A | a2 | 2 | Paid | 10:00:05 |

1. Read each partition in offset order. Which order has a different business sequence?
2. Circle repeated event IDs. How many records and distinct events are present?
3. Rebuild each order by version. What state would a dashboard show for B if it simply overwrote its state on every arrival?
4. Can the table prove that A was charged twice? Can it prove which publishing attempt timed out?
5. Cover row 3. What information is now missing?

<details>
<summary>Worked solution</summary>

- Partition 0 contains a1, a2, a2. Partition 1 contains b2 followed by b1. Both partitions were read in increasing offset order.
- Five records represent four distinct event IDs. The two a2 copies occupy different offsets.
- A and B both progress from Created to Paid under the version rule. Applying the last arrival blindly leaves B at Created. That would undo the newer state on the dashboard.
- The log establishes two stored copies of a2. Check payment capture IDs in the authoritative ledger to count charges. Check producer attempt logs to investigate the timeout. The table alone cannot identify its cause.
- Without row 3, B starts at version 2. Flag the missing version and recover it from the source or verified history before claiming a complete reconstruction.

</details>

### Optional Python exercise

Save as `ordering.py` and run `python3 ordering.py` or `py -3.13 ordering.py` in Windows PowerShell with Python 3.13 installed. Leave assertions enabled.

This offline exercise works on a finite set of observations. It uses the source version to reconstruct history and excludes timestamps from the comparison. For this simplified contract the complete fact is the order, version and state. Partition and offset remain available as evidence.

```python
# Each row is (partition, offset, order, event ID, version, state).
rows = [
    (1, 30, "B", "b2", 2, "Paid"),
    (0, 80, "A", "a1", 1, "Created"),
    (1, 31, "B", "b1", 1, "Created"),
    (0, 81, "A", "a2", 2, "Paid"),
    (0, 82, "A", "a2", 2, "Paid"),
]


def reconstruct(records):
    seen = {}
    history = {}
    repeats = 0
    for partition, offset, order, event_id, version, state in records:
        if type(version) is not int or version < 1:
            raise ValueError("invalid version")
        if any(type(x) is not int or x < 0 for x in (partition, offset)):
            raise ValueError("invalid record location")
        if any(not isinstance(x, str) or not x.strip() for x in (order, event_id, state)):
            raise ValueError("invalid event identity or state")
        fact = (order, version, state)
        if event_id in seen:
            if seen[event_id] != fact:
                raise ValueError("event ID conflict")
            repeats += 1
            continue
        seen[event_id] = fact
        versions = history.setdefault(order, {})
        if version in versions:
            raise ValueError("version conflict")
        versions[version] = state

    result = {}
    for order, versions in sorted(history.items()):
        if sorted(versions) != list(range(1, len(versions) + 1)):
            raise ValueError("incomplete history")
        result[order] = [versions[v] for v in sorted(versions)]
    return result, repeats


history, repeats = reconstruct(rows)
print(history)
print("Repeated copies:", repeats)

assert history["A"] == ["Created", "Paid"]
assert history["B"] == ["Created", "Paid"]
assert repeats == 1
assert reconstruct(rows[:-1]) == (history, 0)
assert reconstruct([]) == ({}, 0)
for extra, reason in [
    ((0, 83, "C", "c1", True, "Created"), "invalid version"),
    ((0, 83, "A", "a2", 2, "Refunded"), "event ID conflict"),
    ((0, 83, "A", "a3", 2, "Refunded"), "version conflict"),
    ((0, 83, "A", "a4", 4, "Refunded"), "incomplete history"),
]:
    try:
        reconstruct(rows + [extra])
    except ValueError as error:
        assert str(error) == reason
    else:
        raise AssertionError(reason)
print("9 checks passed")
```

Expected output

```text
{'A': ['Created', 'Paid'], 'B': ['Created', 'Paid']}
Repeated copies: 1
9 checks passed
```

Versions must be positive whole numbers. Python treats `True` as equal to 1, so the exercise checks the type before comparing versions. Partition and offset must be nonnegative integers. Order, event ID and state must be nonblank strings. The model counts repeated observations. It does not distinguish a reread from two stored copies. Compare their partition and offset pairs within the same unchanged topic instance. If truncation is possible, also compare leader epochs and payloads as in Chapter 002. It detects gaps through the highest version it receives. If the final update never arrives, earlier versions can appear complete. Compare with the source’s latest version to detect that case. A live processor also needs durable progress, bounded waiting for gaps and a recovery plan for late records.

## 5. Investigate without repeating the payment · 5 minutes

1. **Preserve the evidence.** Record the event ID, order version, topic, partition, offset and time zone. Keep sensitive payment details out of incident notes.
2. **Identify the failed operation.** Publishing a payment event and capturing a payment are separate actions. Verify the financial result with the payments owner.
3. **Compare the source and dashboard.** Flag conflicting versions, missing events and repeated IDs with different payloads. Avoid silently choosing a winner.
4. **Recover the view.** Rebuild in isolation with external actions disabled. Compare the result with the source before switching readers. Keep the current view available if checks fail.

A useful incident update would be “We found two copies of event a2 and a stale dashboard state for B. We are checking the payment ledger and rebuilding the view. The number of successful charges remains unconfirmed.”

## 6. Knowledge check · 5 minutes

1. Can offset 30 in partition 1 establish that it was written before offset 80 in partition 0?
2. What should you do when two different states claim the same order version?
3. **Interview question** — How can a dashboard show Paid before Created when Kafka preserves partition order?

<details>
<summary>Answer key</summary>

1. No. The offsets belong to different partitions.
2. Preserve both observations, flag the conflict and consult the authoritative source.
3. Independent publishers can send the paid update first, or workers can finish out of order. Compare source versions, partition offsets and processing logs to distinguish the cases.

</details>

**Takeaway** — A timeout leaves the result uncertain. An offset orders records within one partition. A trusted source version can establish the sequence of changes to one order.

## Primary references

- [Apache Kafka 4.1 · Delivery semantics and ambiguous network failures](https://kafka.apache.org/41/design/design/)
- [Apache Kafka 4.1 · Partition order and keyed events](https://kafka.apache.org/41/getting-started/introduction/)
- [Apache Kafka 4.1 · Producer and broker timestamp behavior](https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/producer/ProducerRecord.html)
- [Apache Kafka 4.1 · Idempotent producer and application resubmission](https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/producer/KafkaProducer.html)
- [Apache Kafka 4.1 · Producer retries and in-flight requests](https://kafka.apache.org/41/configuration/producer-configs/)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 006, Design an order event stream](006-design-an-order-event-stream.md)
