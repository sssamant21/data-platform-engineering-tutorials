# Chapter 010 — Partition leaders, followers and replication

[Previous · 009](009-keys-and-partition-selection.md) · [Master contents](MASTER-TOC.md#part-02) · Part 02 · Kafka architecture and internals

**60 minutes** · Beginner · Paper exercise with optional Python 3.11+ · No cluster required

The store publishes an order. Two brokers have already stored the record. The topic requires a minimum of two in-sync replicas, yet the producer is still waiting for confirmation. Is something wrong?

By the end of this lesson you will be able to trace a write through three replicas, explain why the producer may still be waiting and decide when to pause broker maintenance.

## 1. Count the copies · 10 minutes

In [Chapter 009](009-keys-and-partition-selection.md), the producer chose a partition. Now follow the record after that decision.

A **replica** is a copy of one partition’s log on a broker. The **replication factor** counts the assigned copies, including the leader. A healthy partition with replication factor three has one leader and two followers.

| Partition of orders.events | Broker 1 | Broker 2 | Broker 3 |
|---|---|---|---|
| 0 | Leader | Follower | Follower |
| 1 | Follower | Leader | Follower |
| 2 | Follower | Follower | Leader |

This example has three partitions and nine assigned replicas. Broker 1 leads partition 0 while following partitions 1 and 2. Its role depends on the partition.

**Predict.** If the producer writes one OrderCreated record for a new order to partition 0, how many new orders should the dashboard count after replication? One. The three copies share the same partition and offset. A normal consumer reading that partition sees one logical record. By contrast, the repeated event in [Chapter 008](008-topics-partitions-and-offsets.md) occupied two separate offsets.

## 2. Trace a write · 15 minutes

Assume the three replicas of partition 0 are healthy and the next offset is 21. The producer requests `acks=all`. A successful acknowledgement confirms that the requested write conditions have been met. An error response can arrive even after a local append.

```mermaid
sequenceDiagram
    participant P as Producer
    participant L as Broker 1 leader
    participant F as Broker 2 follower
    participant G as Broker 3 follower
    P->>L: Write order to partition 0
    L->>L: Append at offset 21
    F->>L: Fetch from 21
    L-->>F: Record 21
    F->>L: Fetch from 22
    G->>L: Fetch from 21
    L-->>G: Record 21
    G->>L: Fetch from 22
    L-->>P: Successful acknowledgement
```

The diagram shows one possible sequence. Followers fetch records from the leader independently. After appending record 21 locally, a follower’s next fetch from 22 lets the leader observe its progress. The producer sends the order to the leader once in this example.

The **in-sync replica set**, abbreviated **ISR**, includes the leader and followers that meet Kafka’s synchronization requirements. A follower can briefly be one record behind and still belong to the ISR. A follower that cannot catch up within the configured time can be removed even if its broker is running.

| Moment | Copies of record 21 known to the leader | ISR | Can the leader confirm this write? |
|---|---|---|---|
| After the leader appends | 1 | 1, 2, 3 | Wait for both followers. |
| After broker 2 catches up | 1, 2 | 1, 2, 3 | Wait for broker 3. |
| After broker 3 catches up | 1, 2, 3 | 1, 2, 3 | Yes, assuming no other error. |

The ISR stays unchanged throughout this trace. That detail explains the opening puzzle.

## 3. Read the settings together · 10 minutes

The producer chooses how much confirmation it requests. For Kafka 4.1 Java producers, idempotence requires `acks=all`, `retries>0` and `max.in.flight.requests.per.connection` at most 5. Setting `acks=0` or `acks=1` disables implicit idempotence. Explicit `enable.idempotence=true` with either setting causes a configuration error. For an ordinary partition with a stable assignment, Kafka 4.1.2 caps the effective minimum at the replication factor (see [Chapter 020](020-replica-placement-and-in-sync-replicas.md)). This lesson uses two, below the replication factor of three. The effective minimum sets a lower limit for successful writes using `acks=all`.

| Producer setting | What the producer waits for | Risk to consider |
|---|---|---|
| `acks=0` | No broker response | The producer lacks confirmation that Kafka received the record. |
| `acks=1` | The leader appends locally | A leader failure before replication can lose an acknowledged record. |
| `acks=all` | The full current ISR meets the replication condition, subject to the minimum ISR | A slow replica can increase latency. Too few in-sync replicas can prevent success. |

For the rest of the lesson, use **replication factor 3**, **minimum ISR 2** and **acks=all**. The topic setting is named `min.insync.replicas`.

- With three replicas in sync, all three must have the record.
- With two replicas in sync before the write, both must have it. The partition has less protection against another failure.
- With only the leader in sync before the write, Kafka rejects the request under these settings.

These examples assume stable membership during each request, ordinary replication and no reassignment. The minimum matters both before append and when confirming success. An `acks=1` reply alone does not establish consumer visibility. With strict minimum ISR enforcement the high watermark (the replicated read boundary) cannot advance below the minimum. It does not let the leader choose the fastest two out of three current ISR members.

**If the ISR changes during a write**, a producer can receive an error after the leader has appended a record. A missing success response leaves room for uncertainty. Check the event ID and the application’s retry behavior as discussed in [Chapter 005](005-partial-failures-time-and-event-ordering.md).

## 4. Paper lab · Assess six snapshots · 15 minutes

Treat each case independently. The last column lists the brokers whose copies of this particular record are known to the leader. A dash means none. For each row, decide whether there is no leader, the ISR is below the minimum, replication is still pending or the replication condition is met.

| Case | Leader | ISR | Confirmed copies |
|---|---:|---|---|
| A | 1 | 1, 2, 3 | 1, 2 |
| B | 1 | 1, 2, 3 | 1, 2, 3 |
| C | 1 | 1, 2 | 1, 2 |
| D | 1 | 1 | — |
| E | — | — | — |
| F | 2 | 2, 3 | 2, 3 |

<details>
<summary>Worked answers</summary>

- **A — Waiting.** Broker 3 is still in the ISR. Its progress matters.
- **B — Condition met.** All three current members have the record.
- **C — Condition met.** Both members have the record. Broker 3 was already outside the ISR.
- **D — Below minimum.** A new write with these requirements cannot proceed.
- **E — No leader.** There is no current destination for a partition write.
- **F — Condition met.** Broker 2 is now the leader. Both current members have the record. Clients need current metadata to find the new leader.

Cases A and C have the same confirmed copies. Compare the ISR column to see why the outcomes differ.

</details>

### Optional Python check

Save as `replicas.py`. Run `python3 replicas.py` or `py -3.13 replicas.py` in Windows PowerShell with Python 3.13. Leave assertions enabled. Python sets such as `{1, 2}` list broker IDs. For sets, `isr <= copied` asks whether every ISR member is in the confirmed set.

```python
def assess(leader, isr, copied):
    """One partition, three assigned replicas, minimum ISR two."""
    assigned = {1, 2, 3}
    if leader is not None and (type(leader) is not int or leader not in assigned):
        raise ValueError("invalid leader")
    for group in (isr, copied):
        if not isinstance(group, set) or any(type(node) is not int for node in group):
            raise ValueError("expected a set of integer broker IDs")
    if not isr <= assigned or not copied <= assigned:
        raise ValueError("unknown replica")
    if leader is None:
        return "no leader"
    if leader not in isr:
        raise ValueError("leader missing from ISR")
    if copied and leader not in copied:
        raise ValueError("follower copy without leader append in this trace")
    if len(isr) < 2:
        return "below minimum"
    if not isr <= copied:
        return "waiting"
    return "replication condition met"


cases = [
    (1, {1, 2, 3}, {1, 2}),
    (1, {1, 2, 3}, {1, 2, 3}),
    (1, {1, 2}, {1, 2}),
    (1, {1}, set()),
    (None, set(), set()),
    (2, {2, 3}, {2, 3}),
]
answers = [assess(*case) for case in cases]
for label, result in zip("ABCDEF", answers):
    print(label, result)

assert answers[0] == "waiting"
assert answers[1] == "replication condition met"
assert answers[2] == "replication condition met"
assert answers[3] == "below minimum"
assert answers[4] == "no leader"
assert answers[5] == "replication condition met"
assert assess(1, {1, 2}, {1}) == "waiting"
assert assess(1, {1, 2}, {1, 3}) == "waiting"
for invalid in [(1, {2, 3}, set()), (1, {1, 4}, set())]:
    try:
        assess(*invalid)
    except ValueError:
        pass
    else:
        raise AssertionError("invalid snapshot accepted")
print("10 checks passed")
```

Expected output

```text
A waiting
B replication condition met
C replication condition met
D below minimum
E no leader
F replication condition met
10 checks passed
```

Validate IDs before building sets from raw evidence. Python can collapse `1` and `True` into a single set member, losing the original distinction. The model assumes a single unchanged leader for each write. It rejects a follower copy without a leader copy under that assumption. The model evaluates a snapshot. It cannot predict timeouts, elections, membership changes, transaction visibility or whether the acknowledgement reaches the producer.

## 5. Decide whether to continue maintenance · 5 minutes

A maintenance engineer wants to restart broker 2 during case C. Broker 3 is still outside the ISR. Should the restart proceed?

**Pause the planned restart.** Removing broker 2 could leave only broker 1 in sync. The store could lose write availability for this partition even though its leader remains online.

| Signal | Meaning | First check |
|---|---|---|
| `UnderReplicatedPartitions` | Fewer in-sync copies than expected during ordinary operation | Identify affected brokers and partitions. |
| `AtMinIsrPartitionCount` | ISR size equals the effective minimum | Check whether the next restart would remove a required member. |
| `UnderMinIsrPartitionCount` | ISR size is below the minimum | Check failed writes and restore replica health. |

These are broker-local counts for partitions led by that broker. Check all brokers and current leadership. A lower count on one broker can reflect a leadership move. A count can fall when a partition moves from at-minimum to below-minimum, so read all three together and identify the affected partitions. Examine follower fetch lag, storage latency and network errors. Confirm broker 3 has rejoined the ISR and check all partitions affected by the next restart. Verify that writes succeed and latency has recovered before resuming. Lowering the minimum changes the durability trade-off and needs a separate decision.

If a leader fails, the active KRaft controller coordinates selection of an eligible replacement. The producer refreshes metadata to locate it. Eligibility depends on cluster state and configuration. Eligible Leader Replicas (ELR) are enabled by default on new Kafka 4.1 clusters. Check the actual feature level on upgraded clusters. ELR can make a replica outside the current ISR eligible for a safe election. It does not count as an extra ISR member in this exercise. The paper exercise gives you the leader explicitly.

## 6. Knowledge check · 5 minutes

1. How many followers does a healthy partition with replication factor three have?
2. Does a responding broker prove that all its replicas are in sync?
3. **Interview question** — Why can a successful Kafka write coexist with an under-replicated partition?

<details>
<summary>Answer key</summary>

1. Two followers and one leader make three copies.
2. No. A follower can respond to requests while failing to keep pace with the leader.
3. In case C the ISR has fallen from three to two. Both remaining replicas have the record and meet the minimum. The write can succeed while the third replica is still catching up.

</details>

**Takeaway** — Check the assigned replicas, current ISR and producer acknowledgement setting together. The number of running brokers alone cannot tell you whether another restart is safe.

## Primary references

- [Kafka 4.1.2 · Effective minimum ISR and partition health checks](https://github.com/apache/kafka/blob/4.1.2/core/src/main/scala/kafka/cluster/Partition.scala)
- [Apache Kafka 4.1 · Partition replication, follower fetches and ISR membership](https://kafka.apache.org/41/design/design/)
- [Apache Kafka 4.1 · Minimum ISR and write errors](https://kafka.apache.org/41/configuration/topic-configs/)
- [Apache Kafka 4.1 · Producer acknowledgements](https://kafka.apache.org/41/configuration/producer-configs/)
- [Apache Kafka 4.1 · Replication health metrics](https://kafka.apache.org/41/operations/monitoring/)
- [Apache Kafka 4.1 · Eligible Leader Replicas](https://kafka.apache.org/41/operations/eligible-leader-replicas/)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 011, Consumer groups and independent replay](011-consumer-groups-and-independent-replay.md)
