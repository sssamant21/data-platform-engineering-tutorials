# Chapter 008 — Topics, partitions and offsets

[Previous · 007](007-clusters-brokers-and-client-discovery.md) · [Master contents](MASTER-TOC.md#part-02) · Part 02 · Kafka architecture and internals

**60 minutes** · Beginner · Paper and pencil · Optional Python 3.11+ exercise

Support sends you a short message. “Please check offset 18. The customer says the wrong order appeared.”

You find **two records at offset 18** in the same Kafka topic. Which one should you inspect? What if you ask Kafka to start reading at 18 and the first record you receive has offset 20?

By the end of this lesson, you will be able to locate a stored record, explain where a consumer resumes and distinguish a gap in the log from a request for expired history.

## 1. Find the record · 10 minutes

Imagine a library with several volumes of the same journal. Asking for page 18 leaves the librarian guessing. Naming the journal, volume and page gives the librarian a place to look.

| Kafka term | Meaning | Example |
|---|---|---|
| Topic | A named stream of related records | `orders.events` |
| Partition | One ordered log within the topic | Partition 0 |
| Offset | A numerical position within that partition | 18 |

For a given cluster and topic instance, **topic + partition + offset** identifies a record’s location. Include the cluster or environment in a support request. Test and production can both contain a topic named `orders.events`. If a topic was deleted and recreated, verify which instance the evidence refers to.

The broker ID from [Chapter 007](007-clusters-brokers-and-client-discovery.md) tells a client where to connect. Leadership can move to another broker while the same retained record keeps its topic, partition and offset.

### Read the store’s log

Here are two partitions from a training cluster. Partition 0 continues the [Chapter 006 case](006-design-an-order-event-stream.md). Partition 1 contains other orders. The event IDs are application data. Use the supplied partition assignments. For example, a producer can explicitly select partition 1 for o90. The UTF-8 keyed rule in Chapter 009 would select partition 0 for o90 with two partitions (912,416,966 divided by two leaves no remainder).

| Topic | Partition | Offset | Order | Event ID | Fact |
|---|---:|---:|---|---|---|
| orders.events | 0 | 18 | o42 | e1 | Created |
| orders.events | 0 | 19 | o42 | e2 | Paid |
| orders.events | 0 | 20 | o42 | e2 | Paid |
| orders.events | 1 | 17 | o81 | e3 | Created |
| orders.events | 1 | 18 | o81 | e4 | Paid |
| orders.events | 1 | 19 | o90 | e5 | Created |

If support means order `o81` at offset 18, the matching location is `orders.events`, partition 1, offset 18. Partition 0 at the same offset describes creation of order `o42`.

**Try the reverse lookup.** Can you give a single location for event `e2`? There are two stored copies at offsets 19 and 20 in partition 0. Record location and business identity answer different questions.

## 2. Why split a topic into partitions? · 10 minutes

Kafka appends each new record to one partition. Splitting a topic lets different brokers serve different partitions and allows consumers in a group to divide the work. Replicas keep copies of those partitions for recovery. A follower copy of partition 0 still represents partition 0.

```mermaid
flowchart TD
    T["Topic orders.events"] --> P0["Partition 0"]
    T --> P1["Partition 1"]
    P0 --> A["18 · e1"] --> B["19 · e2"] --> C["20 · e2"]
    P1 --> D["17 · e3"] --> E["18 · e4"] --> F["19 · e5"]
```

Follow the arrows within one partition. In partition 1, e3 precedes e4 in the log. No arrow connects e1 and e4. Their matching offsets tell us nothing about which one was written first.

**Predict the next offset.** Assume a simple append of one ordinary record, no concurrent writes and no other log entries. The next write to partition 0 takes offset 21. A write to partition 1 takes offset 20. Each partition advances independently.

## 3. Record offset or reading position? · 10 minutes

Suppose the dashboard reads partition 0 in order.

| Step | Next reading position | Group’s saved position |
|---|---:|---:|
| The consumer starts from its last commit. | 18 | 18 |
| A poll returns records 18 and 19. | 20 | 18 |
| The application finishes both updates and commits 20. | 20 | 20 |
| It restarts with the saved position still valid. | 20 | 20 |

A **poll** is a call the application makes to receive records. The current position advances as records are returned. A poll can also move past hidden entries such as transaction markers without returning an application record. The **committed position** is the saved point for recovery. In this example, a crash after the poll but before the commit can cause records 18 and 19 to be read again.

A commit of 20 means “resume at position 20.” In a compacted log the next returned record could have a higher offset. The record at 20 is still waiting. After processing that record, the next position is 21. At that moment, 21 is a valid place to wait for new data even though no record exists there yet.

## 4. Paper lab · When offset 18 is missing · 15 minutes

The store also maintains a separate `orders.status` topic for rebuilding current order states. It uses **log compaction**, a cleanup process that can remove older values for a key while retaining a newer value. Compaction leaves the remaining records at their original offsets.

Use the following fixed snapshots. The **start** is the earliest permitted reading position. The **exclusive end** is the position just beyond the last entry in this simplified log. All retained records in these snapshots are visible to the reader. In a live system, a consumer using `isolation.level=read_committed` can stop at an open transaction and skip aborted records. Its visible end can differ from the log end.

| Topic | Partition | Start | Exclusive end | Visible offsets and event IDs |
|---|---:|---:|---:|---|
| orders.events | 0 | 18 | 21 | 18 → e1, 19 → e2, 20 → e2 |
| orders.events | 1 | 17 | 20 | 17 → e3, 18 → e4, 19 → e5 |
| orders.status | 0 | 17 | 21 | 17 → s1, 20 → s4 |

In the status log, offset 17 belongs to another key. Offsets 18 and 19 were earlier values for the key at 20 and were compacted away. For each case, decide whether the requested record exists and what a forward read can return first. Assume no automatic reset or new arrivals during the exercise.

| Case | Topic | Partition | Requested position |
|---|---|---:|---:|
| A | orders.events | 0 | 18 |
| B | orders.events | 1 | 18 |
| C | orders.status | 0 | 18 |
| D | orders.events | 0 | 17 |
| E | orders.events | 0 | 21 |
| F | orders.events | 0 | 22 |

<details>
<summary>Worked answers</summary>

| Case | Result | Why |
|---|---|---|
| A | 18 → e1 | Exact match in partition 0. |
| B | 18 → e4 | Exact match in a different partition. |
| C | 20 → s4 | Position 18 lies inside the range. The next surviving record is at 20. |
| D | Outside the range | Position 17 precedes the current start of 18. Verify whether older history is available elsewhere. |
| E | At the end | The reader can wait at 21. No record is currently available there. |
| F | Outside the range | Position 22 is beyond the current end of 21. Check the snapshot, cluster and partition. |

For the status log, 21 − 17 = 4 offset positions, yet only two records are visible. This is why an offset difference can overstate the number of records a consumer will receive.

</details>

**Operational distinction.** Kafka can read forward across a compacted gap. When a group has no saved position or the position is out of range, the consumer’s `auto.offset.reset` policy can select a new starting point or surface an error. If the investigation requires the exact record at offset 18, compare the returned offset with the requested one before reporting a match.

## 5. Optional Python check or partner exercise · 10 minutes

On paper, ask a partner for a topic, partition and position. Identify the range first, then find the first visible offset at or above the requested position. Have your partner confirm whether you found an exact match.

Alternatively, save the following as `offsets.py`. Run `python3 offsets.py` or `py -3.13 offsets.py` in Windows PowerShell with Python 3.13. Keep assertions enabled. The model inspects the supplied snapshots locally. Its labels describe the exercise and are not Kafka client error messages.

```python
# Each entry contains the start, exclusive end and visible records.
logs = {
    ("orders.events", 0): (18, 21, {18: "e1", 19: "e2", 20: "e2"}),
    ("orders.events", 1): (17, 20, {17: "e3", 18: "e4", 19: "e5"}),
    ("orders.status", 0): (17, 21, {17: "s1", 20: "s4"}),
}


def inspect_position(topic, partition, offset):
    if type(partition) is not int or partition < 0 or type(offset) is not int:
        raise ValueError("expected a nonnegative partition and an integer offset")
    if (topic, partition) not in logs:
        return "unknown partition", None
    start, end, visible = logs[topic, partition]
    if offset < start or offset > end:
        return "outside range", None
    if offset == end:
        return "at end", None
    next_offset = min((x for x in visible if x >= offset), default=None)
    if next_offset is None:
        return "no visible record", None
    kind = "exact" if next_offset == offset else "gap"
    return kind, (next_offset, visible[next_offset])


events = "orders.events"
status = "orders.status"
for topic, partition in logs:
    print(topic, partition, inspect_position(topic, partition, 18))

assert inspect_position(events, 0, 18) == ("exact", (18, "e1"))
assert inspect_position(events, 1, 18) == ("exact", (18, "e4"))
assert inspect_position(status, 0, 18) == ("gap", (20, "s4"))
assert inspect_position(status, 0, 19) == ("gap", (20, "s4"))
assert inspect_position(status, 0, 20) == ("exact", (20, "s4"))
assert inspect_position(events, 0, 17) == ("outside range", None)
assert inspect_position(events, 0, 21) == ("at end", None)
assert inspect_position(events, 0, 22) == ("outside range", None)
assert inspect_position(events, 9, 18) == ("unknown partition", None)
assert inspect_position(events, 0, 19)[1] != inspect_position(events, 0, 20)[1]
print("10 checks passed")
```

Expected output

```text
orders.events 0 ('exact', (18, 'e1'))
orders.events 1 ('exact', (18, 'e4'))
orders.status 0 ('gap', (20, 's4'))
10 checks passed
```

An integer below the retained start is outside this snapshot. A fractional offset is invalid input, so the model rejects it before looking for a gap. The final assertion compares the complete pairs for e2. The event ID repeats, while the offsets differ. The model has no live connections, transactions or automatic reset behavior.

## 6. Support handoff and knowledge check · 5 minutes

A useful response to the opening request would be “Please confirm the cluster, topic, partition and order ID. In the training cluster, offset 18 on orders.events refers to o42 in partition 0 and o81 in partition 1.”

For an investigation, preserve the supplied coordinates, the range at observation time and the actual returned offset. Use an isolated reader with appropriate access. Leave the live group’s saved position unchanged. If history is missing, check the cleanup policy and source records before concluding that a write failed.

1. A partition changes leaders. Which record coordinates should you preserve?
2. Does a saved position of 20 prove that the application processed record 20?
3. **Interview question** — A lookup starting at offset 18 returns offset 20. What would you check before calling this data loss?

<details>
<summary>Answer key</summary>

1. Preserve the cluster, topic instance, partition and offset. Look up the current leader separately.
2. No. The saved position indicates where to resume. Check application evidence for completed work.
3. Confirm the topic and partition, compare the request with the current start and end, inspect cleanup and consumer visibility rules, and verify the returned event ID. A gap alone does not establish unexpected loss.

</details>

**Takeaway** — Always give the partition with the offset. When exact identity matters, check both the returned location and the business event ID.

## Primary references

- [Apache Kafka 4.1 · Topics, partitions and order](https://kafka.apache.org/41/getting-started/introduction/)
- [Apache Kafka 4.1 · Consumer positions, commits and nonconsecutive offsets](https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/consumer/KafkaConsumer.html)
- [Apache Kafka 4.1 · Log compaction and reads across gaps](https://kafka.apache.org/41/design/design/)
- [Apache Kafka 4.1 · Offset reset policy](https://kafka.apache.org/41/configuration/consumer-configs/)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 009, Keys and partition selection](009-keys-and-partition-selection.md)
