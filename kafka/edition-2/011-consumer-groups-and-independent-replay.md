# Chapter 011 — Consumer groups and independent replay

[Previous · 010](010-partition-leaders-followers-and-replication.md) · [Master contents](MASTER-TOC.md#part-02) · Part 02 · Kafka architecture and internals

**60 minutes** · Beginner · Paper and pencil · Optional Python 3.11+ exercise

The store doubles its dashboard readers from four to eight. Two readers receive no partitions. Meanwhile, an analyst asks to reread yesterday’s orders without disturbing the live dashboard.

Are the two readers broken? Can they rebuild the report just by joining the dashboard group?

By the end of this lesson you will be able to assign six partitions to four readers, explain what changes when a reader leaves and plan a replay with its own progress.

## 1. Decide who shares the work · 10 minutes

A **consumer** is a client that reads Kafka records. A **consumer group** is a team of consumers that share the work of reading subscribed topics. In this example, all dashboard instances use the same group identifier, `dashboard-live`. The warehouse uses a different identifier, `warehouse-live`.

Imagine two teams reviewing the same six folders. The dashboard team divides the folders among its members. The warehouse team needs its own pass through all six. Each team keeps its own bookmarks.

```mermaid
flowchart TD
    T["orders.events · partitions 0 through 5"] --> D["dashboard-live"]
    T --> W["warehouse-live"]
    D --> A["Reader A · 0 and 1"]
    D --> B["Reader B · 2 and 3"]
    D --> C["Reader C · 4"]
    D --> E["Reader D · 5"]
    W --> F["Warehouse reader · 0 through 5"]
```

Both teams can read partition 0. Within one conventional group using automatic subscription, each partition has one assigned reader at a time once the group is stable. If the warehouse joins the dashboard group by mistake, the two applications divide the partitions. Each can miss records its own workflow needs.

**Scope.** This chapter uses ordinary Kafka consumer groups with automatic assignment. Manual partition assignment and Kafka share groups have different behavior. Replication from [Chapter 010](010-partition-leaders-followers-and-replication.md) protects stored data. Adding followers does not create more partitions for readers to share.

## 2. Assign six partitions · 10 minutes

An **assignor** is the rule used to divide partitions among readers. Use the Java classic group protocol’s `RangeAssignor` for this paper exercise. There is one topic, all members subscribe to it, and their IDs sort as A, B, C, D. Assume dynamic membership without rack-aware matching. Static instance IDs or rack locality can change the assignment. The range rule assigns consecutive partition numbers to each member.

1. Divide six partitions by four readers. Each reader gets one partition, with two left over.
2. Give one extra partition to each of the first two readers.
3. Walk through partitions 0 to 5 in order. A gets 0 and 1, B gets 2 and 3, C gets 4, and D gets 5.

| Readers in this group | Number of partitions assigned to each reader | Readers with no partition |
|---:|---|---:|
| 1 | 6 | 0 |
| 3 | 2, 2, 2 | 0 |
| 4 | 2, 2, 1, 1 | 0 |
| 6 | 1, 1, 1, 1, 1, 1 | 0 |
| 8 | 1, 1, 1, 1, 1, 1, 0, 0 | 2 |

At eight readers, two have no partition to read. They can still be healthy group members. The limit here is six simultaneous partition owners for this topic in this group. Other assignors can produce different layouts.

**Predict.** If partition 5 alone receives 70% of the traffic, how many members of this group can own it at once? One. A balanced count of partitions can hide a very uneven workload.

## 3. What happens when a reader stops? · 10 minutes

A **rebalance** changes partition assignments as membership or subscriptions change. A broker acting as the **group coordinator** tracks the group. Consumers send periodic messages called heartbeats so that the coordinator can detect a lost member.

Suppose B stops and the group recognizes the departure. A, C and D remain. Apply the same range rule after the group settles.

| Reader | Before | After |
|---|---|---|
| A | 0, 1 | 0, 1 |
| B | 2, 3 | Left the group |
| C | 4 | 2, 3 |
| D | 5 | 4, 5 |

Where does C start on partition 2? The bookmark belongs to the group and partition. Suppose B completed offset 304 but crashed before advancing the committed position from 304 to 305. If C resumes from that valid commit, it can process offset 304 again. Design the update so repeating it has the same effect as completing it once.

This is why one assigned reader per partition does not guarantee one business action per record. See [Chapter 008](008-topics-partitions-and-offsets.md) for the distinction between a record offset and the next reading position.

## 4. Paper lab · Rebuild a report independently · 15 minutes

Return to a fresh snapshot of the six partitions. All offsets in each interval are consecutive and visible. Freeze the end positions for the exercise. An **exclusive end** of 104 means the last included record is at 103.

| Partition | Earliest available position | Live group commit | Exclusive end |
|---:|---:|---:|---:|
| 0 | 100 | 104 | 104 |
| 1 | 200 | 201 | 203 |
| 2 | 300 | 304 | 305 |
| 3 | 400 | 402 | 402 |
| 4 | 500 | 503 | 504 |
| 5 | 600 | 604 | 606 |

For this lab, assume the analyst needs the entire retained interval shown. A new group named `report-rebuild-01` has no saved offsets. For this exercise configure `auto.offset.reset=earliest` before the first poll. A new group ID by itself does not select the beginning. The Java 4.1 default is `latest`, which would miss the existing records here.

1. Subtract the live commit from the exclusive end on each row. How many positions remain for the live group in total?
2. Repeat using the earliest positions. How many records can the rebuild read?
3. The rebuild finishes partition 1 and commits 203 there. How much work remains in the rebuild? What happens to the live group’s commit on partition 1?
4. A teammate proposes changing `auto.offset.reset` to `earliest` on the running dashboard group. Would that rewind its valid saved positions?

<details>
<summary>Worked answers</summary>

| Partition | Live positions remaining | Rebuild records at the start |
|---:|---:|---:|
| 0 | 0 | 4 |
| 1 | 2 | 3 |
| 2 | 1 | 5 |
| 3 | 0 | 2 |
| 4 | 1 | 4 |
| 5 | 2 | 6 |
| **Total** | **6** | **24** |

The rebuild processes 200, 201 and 202 on partition 1. Its remaining count falls to 21. Its commit of 203 leaves the live group’s saved position at 201 in this frozen example.

The reset policy applies when the group lacks a saved position or that position is out of range. Valid commits remain in effect. A fresh group using `earliest` starts with the earliest data still available. It cannot restore expired history.

The subtraction counts visible records here because we assumed consecutive offsets. In a real log, gaps and transaction visibility can make the counts differ. A saved position also cannot prove that a dashboard update succeeded.

</details>

### Optional Python check

Save as `groups.py` and run `python3 groups.py` or `py -3.13 groups.py` on Windows with Python 3.13 installed. Keep assertions enabled. The function `divmod` returns the whole-number quotient and remainder. Each inner list represents one reader’s partitions. An empty list means the reader has no assignment.

```python
def assign(count, members):
    if any(type(n) is not int or n < 1 for n in (count, members)):
        raise ValueError("positive counts required")
    base, extra = divmod(count, members)
    start = 0
    result = []
    for i in range(members):
        stop = start + base + (i < extra)
        result.append(list(range(start, stop)))
        start = stop
    return result


def remaining(positions, starts, ends):
    if not len(positions) == len(starts) == len(ends):
        raise ValueError("missing partition")
    total = 0
    for pos, start, end in zip(positions, starts, ends):
        if any(type(n) is not int or n < 0 for n in (pos, start, end)):
            raise ValueError("nonnegative integer offsets required")
        if not start <= pos <= end:
            raise ValueError("position outside snapshot")
        total += end - pos
    return total


starts = [100, 200, 300, 400, 500, 600]
ends = [104, 203, 305, 402, 504, 606]
live = [104, 201, 304, 402, 503, 604]
saved = live.copy()
rebuild = starts.copy()
print("Four readers:", assign(6, 4))
print("Eight readers:", assign(6, 8))
print("Live remaining:", remaining(live, starts, ends))
print("Rebuild remaining:", remaining(rebuild, starts, ends))

assert assign(6, 4) == [[0, 1], [2, 3], [4], [5]]
assert assign(6, 3) == [[0, 1], [2, 3], [4, 5]]
assert assign(6, 8).count([]) == 2
assert assign(6, 1) == [list(range(6))]
assert remaining(live, starts, ends) == 6
assert remaining(rebuild, starts, ends) == 24
rebuild[1] = 203
assert remaining(rebuild, starts, ends) == 21
assert live == saved
assert remaining(ends, starts, ends) == 0
try:
    remaining([99] + starts[1:], starts, ends)
except ValueError:
    pass
else:
    raise AssertionError("expired position accepted")
print("10 checks passed")
```

Expected output

```text
Four readers: [[0, 1], [2, 3], [4], [5]]
Eight readers: [[0], [1], [2], [3], [4], [5], [], []]
Live remaining: 6
Rebuild remaining: 24
10 checks passed
```

The model calculates one assignment rule and stores two independent sets of positions in memory. It does not contact a coordinator, simulate a network failure or commit real Kafka offsets.

## 5. Review the replay plan · 10 minutes

Independent offsets protect reading progress. Both groups still use broker resources and could write to the same external systems. Before running a replay, make the boundaries explicit.

| Decision | What to verify |
|---|---|
| Input | Define the report interval and verify retained data covers it. Record a starting position and exclusive end for every partition. |
| Group | Use a dedicated ID. Check for saved offsets if the ID was previously used. |
| Output | Write to a temporary report table. Disable payment, notification and warehouse actions. |
| Capacity | Compare live processing latency, broker load and lag before and during the replay. Pause the rebuild if live service deteriorates. |
| Completion | Stop at the recorded boundaries, reconcile the results with the source and confirm the live group progressed normally. |

A date-based report needs an additional check for late-arriving events. An exclusive end bounds a read. For repeatable results, preserve the input against expiry and compaction, use consistent transaction visibility and discard any records at or beyond each boundary. Reconcile late publications separately.

**Incident practice.** The dashboard is behind and two readers appear idle. First compare the number of subscribed partitions with group membership. Then inspect assignment and lag per partition. If one partition is responsible for most of the delay, examine its keys and the downstream processing time before adding readers. If assignments keep changing, check member departures and processing delays.

## 6. Knowledge check · 5 minutes

1. Can one warehouse reader and one dashboard reader both read partition 4?
2. Why might two readers own no partitions even though the application has a backlog?
3. **Interview question** — Can a report replay affect customers even if its group ID is unique?

<details>
<summary>Answer key</summary>

1. Yes. Separate groups track their progress independently.
2. Eight members share six partitions in this example. Pending work can accumulate on partitions already assigned to other readers.
3. Yes. Additional reads can consume shared capacity, and a replay can repeat external actions if the outputs are connected. Isolate the destination, monitor live service and define stop conditions.

</details>

**Takeaway** — Use the same group ID to divide work among instances of one application. Use separate groups when applications need independent reading positions. Isolate replay outputs as carefully as the offsets.

## Primary references

- [Apache Kafka 4.1 · Consumer groups, positions, rebalances and manual assignment](https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/consumer/KafkaConsumer.html)
- [Apache Kafka 4.1 · RangeAssignor and per-topic allocation](https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/consumer/RangeAssignor.html)
- [Apache Kafka 4.1 · Group IDs, heartbeat behavior and offset reset policy](https://kafka.apache.org/41/configuration/consumer-configs/)
- [Apache Kafka 4.1 · Inspecting group membership, assignments and offsets](https://kafka.apache.org/41/operations/basic-kafka-operations/)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 012, Read a Kafka metadata snapshot](012-read-a-kafka-metadata-snapshot.md)
