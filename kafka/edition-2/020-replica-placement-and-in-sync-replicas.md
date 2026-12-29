# Chapter 020 — Replica placement and in-sync replicas

[Previous · 019](019-topic-design-and-partition-growth.md) · [Master contents](MASTER-TOC.md#part-04) · Part 04 · Topics, replication and storage

**60 minutes** · Incident exercise · Paper or [Python 3.11+ worksheet](isr-worksheet.py) · No cluster required

At 10:00, the fulfillment team reports that some orders are still arriving while others keep timing out. Two brokers in one availability zone have gone offline. Every partition has three assigned replicas. **Why can one partition still accept writes while two others cannot?**

Use the supplied snapshots to identify the affected orders, explain the risk to the incident lead and decide whether a planned broker restart can proceed.

## 1. Map brokers to failure domains · 10 minutes

A **failure domain** is a set of components that can fail together. Two brokers on separate machines may still share a power supply or a network path. For this exercise, losing a zone disconnects every broker in it.

| Zone | Broker IDs |
|---|---|
| A | 1, 2 |
| B | 3 |
| C | 4 |

[Chapter 019](019-topic-design-and-partition-growth.md) considered expanding the topic. Assume the team kept its original three partitions. This scenario uses a separate multi-broker deployment. The single-node teaching lab cannot reproduce it.

Here is the last snapshot before the outage. Each row describes one partition of `orders.lifecycle.v1`. The numbers in the last three columns are broker IDs.

| Partition | Current leader | Assigned replicas | In-sync replicas (ISR) |
|---|---:|---|---|
| P0 | 1 | 1, 3, 4 | 1, 3, 4 |
| P1 | 3 | 3, 1, 2 | 3, 1, 2 |
| P2 | 4 | 4, 2, 3 | 4, 2 |

- **Replication factor (RF)** counts assigned copies, including the leader. All three rows have RF 3.
- **ISR** includes the active leader and the followers Kafka currently considers sufficiently caught up. A follower may lag briefly while remaining in the ISR.
- **Under-replicated** means fewer in-sync copies than assigned copies in this steady-state example. P2 is already under-replicated. Broker 3 can lead P1 while its copy of P2 is behind.

Circle the partition with two copies in the same zone. P1 places brokers 1 and 2 together in A. This could be a legacy assignment. Check the actual broker locations against `broker.rack` and the replica assignment. Changing a label alone does not move existing data.

## 2. Predict the acknowledgement · 10 minutes

Recall the write path from [Chapter 010](010-partition-leaders-followers-and-replication.md). The producer sends to the partition leader. Followers fetch from it. The producer setting `acks` controls the confirmation requested. Set the topic minimum, `min.insync.replicas`, to **2** for the exercise.

Assume a reachable, writable leader, stable membership during each request, ordinary replicated partitions, no reassignment and enough time for each in-sync follower to catch up. The table isolates the replication requirement. Other errors can still prevent delivery.

| ISR size | With `acks=all` | With `acks=1` | With `acks=0` |
|---:|---|---|---|
| 3 | All three copies must participate | Local leader acknowledgement possible | No broker reply requested |
| 2 | Both copies must participate | Local leader acknowledgement possible | No broker reply requested |
| 1 | Below minimum, write rejected before append under these stable conditions | Local leader acknowledgement possible | No broker reply requested |

**Kafka 4.1.2 uses the smaller of the configured minimum and the assigned replica count in this stable layout. For example, configuring four on a three-replica partition still gives an effective threshold of three. Flag that mismatch in a design review. It cannot create a fourth copy. The effective minimum matters at admission and when confirming success.** With three members in the ISR, the leader cannot confirm an `acks=all` write as soon as the fastest two have copied it. With two members, both must have it. With no leader, there is no active broker to accept the partition write, even if the client requests no reply.

A local acknowledgement and consumer visibility are different observations. Kafka 4.1 applies a strict minimum ISR rule. Below the minimum, the **high watermark**, the boundary of replicated data available for ordinary consumption, cannot advance. A producer using `acks=1` could receive a reply while a consumer still cannot read that new record. Previously committed records may remain readable through a healthy leader.

These are comparisons of producer behavior. Keep the application’s durability settings intact. A producer configured explicitly for idempotence requires `acks=all`.

## 3. Reconstruct the outage · 15 minutes

At 10:00 brokers 1 and 2 become unreachable. Assume the controller quorum remains healthy. Cross those broker IDs out of each **ISR** column before checking the answer. If the leader was lost, mark the partition unavailable until a new leader is elected and reachable.

At 10:02 the incident team obtains this second snapshot. Broker 3 has become leader of P0. Broker 3’s follower for P2 has yet to catch up.

| Partition | Leader | ISR | Result for a new `acks=all` request |
|---|---:|---|---|
| P0 | 3 | 3, 4 | Can succeed after both copies replicate the record |
| P1 | 3 | 3 | Blocked. Zone A held two copies. |
| P2 | 4 | 4 | Blocked. Zone A held one of only two in-sync copies. |

All three partitions now have leaders. All three are under-replicated. **Only P1 and P2 are below the minimum.** P0 is exactly at the minimum and has no margin for another ISR loss.

Using the three-partition routing examples from Chapter 019, o44 maps to P0, o42 to P1 and o43 to P2. The producer could receive confirmation for o44 while requests for o42 and o43 fail or retry. A timeout alone cannot establish the fate of a particular order.

### What if membership changes while a request is in flight?

- `NotEnoughReplicas` can indicate the leader refused the append because the ISR was already too small.
- `NotEnoughReplicasAfterAppend` can occur when the record was appended and the required replication condition subsequently failed. Preserve the event ID and reconcile the outcome.
- A client may retry and eventually report a timeout. Check the final delivery result and downstream evidence before manually replaying a business operation.

### A Kafka 4.1 election detail

Eligible Leader Replicas (ELR) are enabled by default on new Kafka 4.1 clusters. Under specific conditions Kafka can track a replica outside the ISR as a safe leadership candidate. Check the actual feature state on upgraded clusters. An ELR entry does not count toward the current ISR size. The exercise supplies the elected leader so you never have to guess an election result from surviving broker IDs.

## 4. Compare three possible outages · 10 minutes

Return to the **original** snapshot before each trial. Lose one zone at a time. Count the members of each original ISR outside the failed zone. Assume no other followers catch up during the count.

| Partition | Lose A | Lose B | Lose C |
|---|---:|---:|---:|
| P0 | 2 | 2 | 2 |
| P1 | 1 | 2 | 3 |
| P2 | 1 | 2 | 1 |

Losing zone B removes broker 3. P2 still has two in-sync copies because its replica on broker 3 was already outside the ISR. P1 still has two copies but loses its leader. The counts show replication capacity after a failure. Actual availability also requires a working leader and a reachable client path.

Run the worksheet from the Edition 2 directory. On Windows with the Python 3.13 launcher, use `py -3.13 isr-worksheet.py`.

```bash
python3 isr-worksheet.py
```

Expected output follows.

```text
P0 | WAIT FOR 3 ISR MEMBERS | surviving ISR counts A=2 B=2 C=2
P1 | WAIT FOR 3 ISR MEMBERS | surviving ISR counts A=1 B=2 C=3
P2 | WAIT FOR 2 ISR MEMBERS | surviving ISR counts A=1 B=2 C=1
P1 after A loss | acks=all | BELOW MINIMUM
P1 after A loss | acks=1 | LOCAL ACK POSSIBLE
P1 after A loss | acks=0 | NO BROKER REPLY REQUESTED
```

The first three acknowledgement predictions describe the healthy-zone baseline. The final three use the P1 snapshot after losing A. The worksheet reads fixed data locally. It does not simulate elections, network delays, retries or recovery.

## 5. Make the operational decision · 10 minutes

At 10:03 another engineer asks whether to restart broker 4 for scheduled maintenance. **Defer the restart.** P0 needs broker 4 for its second in-sync copy. Use the current ISR in this decision. Counting all assigned replicas would incorrectly treat the lagging P2 copy on broker 3 as available. P2 depends on it for its only current in-sync copy and active leader.

1. **Preserve evidence.** Record timestamps, affected topic and partitions, leader IDs, assignments, ISR membership, effective minimum ISR, producer settings and delivery errors. Keep order payloads out of incident notes.
2. **Check shared dependencies.** Confirm controller health and zone connectivity. Check broker 3’s disk latency, replication traffic and follower lag for P2. Its leadership of P1 alone cannot establish that its P2 replica is healthy.
3. **Restore replication.** Follow the approved recovery procedure for the failed infrastructure. Track returning replicas until they actually rejoin the ISR. Keep the minimum ISR and acknowledgement policy in place.
4. **Verify recovery.** Check that all expected replicas are back in sync over the agreed observation interval. Confirm successful writes and consumer progress on each affected partition with approved test traffic or existing telemetry. Reconcile uncertain order IDs and verify that the backlog is draining.
5. **Prevent recurrence.** Plan a reviewed reassignment for P1 across A, B and C. For example, brokers 3, 1 and 4 span all three zones. Check capacity before moving data and verify the new assignment afterward. Revisit maintenance only after repeating the failure analysis.

**Incident update example**

> At 10:02, two of three order partitions were below the minimum of two in-sync replicas. P0 meets the replica requirement after leadership moved to broker 3. We are verifying client delivery. P1 and P2 cannot currently confirm writes with the required durability. We deferred the broker 4 restart and are restoring zone A and investigating follower lag on broker 3. The team is reconciling timed-out orders.

## 6. Check your understanding · 5 minutes

1. Broker 3 catches up on P2 while A remains down. What changes?
2. P1 regains broker 1 in its ISR. Can the team declare full recovery?
3. Would moving P1’s leader from broker 3 to broker 1 before the incident have fixed the placement risk?

**Answers**

1. P2 now has ISR 4 and 3. With a reachable leader and stable membership, writes can succeed after both copies participate. It remains under-replicated.
2. P1 reaches the minimum and can confirm writes again. Its third replica is still missing from the ISR. Confirm recovery across all partitions and reconcile outstanding orders.
3. No. The assigned replicas would still include two brokers in zone A. Changing which copy leads leaves the placement risk intact.

## Primary references

- [Kafka 4.1.2 · Partition.effectiveMinIsr and leader append checks](https://github.com/apache/kafka/blob/4.1.2/core/src/main/scala/kafka/cluster/Partition.scala)
- [Apache Kafka 4.1 · Replica placement across racks](https://kafka.apache.org/41/operations/basic-kafka-operations/)
- [Apache Kafka 4.1 · Topic settings and minimum ISR](https://kafka.apache.org/41/configuration/topic-configs/)
- [Apache Kafka 4.1 · Producer acknowledgements and idempotence](https://kafka.apache.org/41/configuration/producer-configs/)
- [Apache Kafka 4.1 · Eligible Leader Replicas and strict minimum ISR](https://kafka.apache.org/41/operations/eligible-leader-replicas/)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 021, Log segments, indexes and retention](021-log-segments-indexes-and-retention.md)
