# Chapter 012 — Read a Kafka metadata snapshot

[Previous · 011](011-consumer-groups-and-independent-replay.md) · [Master contents](MASTER-TOC.md#part-02) · Part 02 assessment

**90 minutes** · Beginner · Paper and calculator · No Kafka installation required

A maintenance engineer plans to restart broker 2 at 14:05 UTC. The dashboard team reports delayed orders. All three brokers respond to health checks. The engineer asks whether the restart can go ahead.

**Your assignment** is to trace a write, quantify the delay in offset positions, identify the partition most exposed to failure and give a decision supported by evidence. Write a one-page handoff. Keep the worked solution closed until you have made your decision.

## 1. Read the evidence · 10 minutes

A **snapshot** is a picture of the system at one moment. These synthetic tables combine broker metadata, topic settings and consumer group reports captured at 14:00 UTC. They are simplified for teaching. In a real incident, check the collection times before combining reports.

### A. Producer and broker addresses

The order service successfully obtained metadata through broker 1. Its initial setting is `bootstrap.servers=b1.example:9093,b2.example:9093`.

| Broker ID | Advertised address | Health check from monitoring network |
|---:|---|---|
| 1 | b1.example:9093 | Responding |
| 2 | b2.example:9093 | Responding |
| 3 | b3.example:9093 | Responding |

The producer uses the Java 4.1.0 built-in keyed rule from [Chapter 009](009-keys-and-partition-selection.md), UTF-8 string keys and no explicit partition. For key `o42`, the supplied nonnegative hash value is **482,837,896**. Divide by the partition count and use the remainder.

### B. Topic metadata

Topic `orders.events` has three partitions, replication factor three and `min.insync.replicas=2`. The producer requests `acks=all`. Assume no reassignment and a healthy controller quorum. **ISR** means the set of replicas currently in sync. The leader is included in both the replica list and the ISR.

| Partition | Leader | Assigned replicas | ISR |
|---:|---:|---|---|
| 0 | 2 | 2, 1, 3 | 2, 1, 3 |
| 1 | 3 | 3, 2, 1 | 3, 2 |
| 2 | 1 | 1, 3, 2 | 1, 3, 2 |

### C. Group progress

Each group uses automatic assignment. Both subscribe only to this topic. The committed offset is the next position to resume from. The log end is exclusive. Assume valid commits and consecutive records visible to both groups through the stated exclusive ends. These ends match the readable boundaries in this exercise. In a live cluster, replication and open transactions can limit what a consumer can read.

| Partition | Log end | Dashboard reader | Dashboard commit | Warehouse reader | Warehouse commit |
|---:|---:|---|---:|---|---:|
| 0 | 104 | D1 | 100 | W1 | 104 |
| 1 | 230 | D1 | 200 | W2 | 228 |
| 2 | 315 | D2 | 315 | W3 | 312 |

There are no record timestamps, previous samples, application completion counters or broker error logs in this packet.

## 2. Trace order o42 · 15 minutes

1. Calculate the partition number. Show the division or remainder.
2. Read the leader ID from table B and its advertised address from table A. Draw the path from the first metadata request to the actual write.
3. Name the leader, both followers and the follower outside the ISR for that partition.
4. The team wants to inspect offset 200 for this partition. Give its complete location in the training cluster. Can you prove it belongs to o42 from these tables?

## 3. Analyze the maintenance risk · 20 minutes

Copy this worksheet. Remove broker 2 from each current ISR. Assume no other replica catches up or fails during this calculation. For any partition losing its leader, consider the period before and after a successful eligible replacement election.

| Partition | Remaining in-sync broker IDs | Leader change needed? | Can the minimum of two be met? |
|---:|---|---|---|
| 0 | | | |
| 1 | | | |
| 2 | | | |

Answer three questions.

1. Which partition is already under-replicated? Can it currently satisfy the replication requirement for a new write?
2. Which partition would fall below the minimum even though its leader remains in service?
3. Would you approve the restart? State what the team must verify before reconsidering it.

## 4. Diagnose the dashboard report · 20 minutes

Calculate each group’s lag on each partition by subtracting its committed position from the log end. Add the results separately for the two groups.

- Identify the dashboard reader responsible for the largest gap.
- Predict what happens if the dashboard grows from two to four readers. Can that change alone split the busiest partition between two readers?
- Explain whether the snapshot proves that replica lag caused dashboard lag. Name two additional measurements that would help you decide.
- An analyst needs to reread partition 1 from position 200 through 229. Specify the inclusive start, exclusive end and a safe destination. Explain how you would protect the live groups.

## 5. Prepare the handoff · 15 minutes

Write a short message for the maintenance engineer and dashboard owner. Include your decision, the specific failure risk, the size of the dashboard gap and the next checks. Identify one conclusion that the evidence cannot support.

**Optional challenge.** A new snapshot at 14:03 shows all three replicas back in sync on partition 1. The other rows in table B are unchanged. Repeat the removal calculation. Does this single new sample settle the entire maintenance decision?

## 6. Check your work · 10 minutes

<details>
<summary>Worked solution and decision</summary>

### Routing and record identity

482,837,896 = 3 × 160,945,965 + **1**. The producer selects partition 1. Broker 1 supplied metadata. Broker 3 leads partition 1, so the producer must reach `b3.example:9093` from its own network.

```mermaid
sequenceDiagram
    participant P as Order producer
    participant B1 as Broker 1
    participant B3 as Broker 3
    participant B2 as Broker 2
    P->>B1: Request topic metadata
    B1-->>P: Partition 1 is led by broker 3
    P->>B3: Send order o42 to partition 1
    B2->>B3: Fetch records
    B3-->>B2: Return new record
    B2->>B3: Report progress in next fetch
    B3-->>P: Acknowledge if write conditions hold
```

This is a possible successful path. The snapshot does not establish that the write succeeded. Capture the producer acknowledgement with its returned partition and offset. If the result is uncertain, reconcile the event ID before resending. Broker 2 is an in-sync follower. Broker 1 is an assigned follower outside the ISR for this partition even though it can answer metadata requests.

The requested location is the training cluster, topic `orders.events`, partition 1, offset 200. Multiple keys can share a partition. Inspect the actual record key and event ID before linking it to order o42.

### Maintenance decision

| Partition | Remaining ISR after removing broker 2 | Leader change | Write implications |
|---:|---|---|---|
| 0 | 1, 3 | Required | No write destination during the leader gap. Two replicas can meet the minimum after an eligible leader takes over. |
| 1 | 3 | None | The leader survives but one in-sync replica falls below the minimum. New writes with the stated settings cannot succeed in this state. |
| 2 | 1, 3 | None | Two replicas remain. Both must replicate the write under stable membership. |

**Hold the restart.** Partition 1 has only two in-sync replicas out of three assigned. It can currently satisfy the stated replication requirement if both make progress. Removing broker 2 would take away its only in-sync follower. A green broker health check cannot show whether every replica is caught up.

Ask the broker operator to investigate why broker 1 is outside the ISR on partition 1. Check follower fetch progress, storage latency and network errors. Verify sustained ISR recovery, controller health, client write success and the other partitions and topics hosted on broker 2. Keep the minimum ISR unchanged during diagnosis.

**Optional challenge.** With full recovery on partition 1, removing broker 2 leaves brokers 3 and 1 in sync there. All three partitions would retain two in-sync copies under the stated assumptions. Partition 0 still needs a leader change. The sample removes one known blocker. A wider check is still necessary because the packet covers one topic at one instant.

### Consumer progress

| Partition | Dashboard lag | Warehouse lag |
|---:|---:|---:|
| 0 | 104 − 100 = 4 | 104 − 104 = 0 |
| 1 | 230 − 200 = 30 | 230 − 228 = 2 |
| 2 | 315 − 315 = 0 | 315 − 312 = 3 |
| **Total** | **34** | **5** |

D1 owns partition 1, which contributes 30 of the dashboard’s 34 positions. D1 also owns partition 0. Four dashboard members can own at most three partitions concurrently in this conventional group. At least one member will have no assignment. A rebalance might separate D1’s two partitions, but it cannot divide partition 1 between two members.

**Replica lag** concerns a follower copying data from its leader. **Consumer group lag** compares a group’s saved progress with the log end. The reduced ISR and the largest dashboard gap coincide on partition 1. The snapshot supplies no measured follower lag. Their cause is still unknown. Compare follower fetch lag over time with dashboard processing rates, commit timing and downstream database latency. Measure the age of a known recent order to quantify customer-visible delay. A single offset difference cannot establish elapsed time or a recovery estimate.

For the analyst, use an isolated reader with a dedicated group ID and a temporary output table. Verify the full interval is retained and visible. Keep that input available throughout the replay. Explicitly start partition 1 at 200 and process only offsets below 230, filtering out any later records returned in the final batch. Expect 30 records under the supplied assumptions. Leave the dashboard and warehouse commits untouched, disable external actions and pause the replay if live processing deteriorates.

### Example handoff

> Hold the 14:05 restart. Broker 2 is the only in-sync follower for orders.events partition 1. Taking it down would leave one in-sync copy where writes require two. The dashboard is 34 positions behind, including 30 on partition 1. We have yet to establish the cause of the delay. The broker team will check replica recovery and the dashboard team will compare update rates with downstream latency before we reassess.

</details>

### Scoring rubric

Award one point per criterion. Show the evidence for each point.

| Area | First point | Second point |
|---|---|---|
| Causal explanation | Traces the key through metadata to the leader | Distinguishes replica lag from consumer lag |
| Correct analysis | Computes all three remaining ISR sets | Calculates both groups’ per-partition and total lag |
| Reproducible evidence | Gives the full location and explains why the key is uncertain | Specifies correct replay boundaries and verification |
| Failure handling | Holds the unsafe restart and names the recovery checks | Keeps replay output and live progress isolated |
| Communication | Names the affected partition, broker and write consequence | States a limitation and assigns next checks |

**Pass with 8/10 or higher and no unresolved unsafe action.** Revisit any answer that authorizes the original restart without resolving the risk, weakens durability to meet the schedule or changes live group offsets for the analyst’s replay.

For targeted practice, revisit [client discovery](007-clusters-brokers-and-client-discovery.md), [record locations](008-topics-partitions-and-offsets.md), [key selection](009-keys-and-partition-selection.md), [replication](010-partition-leaders-followers-and-replication.md) or [group progress](011-consumer-groups-and-independent-replay.md).

## Primary references

- [Apache Kafka 4.1 · Producer routing and replication](https://kafka.apache.org/41/design/design/)
- [Apache Kafka 4.1 · Minimum ISR requirements](https://kafka.apache.org/41/configuration/topic-configs/)
- [Apache Kafka 4.1 · Topic and consumer group reports](https://kafka.apache.org/41/operations/basic-kafka-operations/)
- [Apache Kafka 4.1 · Consumer positions and group assignment](https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/consumer/KafkaConsumer.html)
- [Apache Kafka 4.1 · Replication monitoring](https://kafka.apache.org/41/operations/monitoring/)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 013, Build a disposable Kubernetes workspace](013-build-a-disposable-kubernetes-workspace.md)
