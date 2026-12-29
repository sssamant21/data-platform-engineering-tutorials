# Chapter 033 — Quorum elections and majority loss

[Previous · 032](032-metadata-records-snapshots-and-epochs.md) · [Master contents](MASTER-TOC.md#part-06) · Part 06 · KRaft metadata and controller operations

**60 minutes** · Incident exercise · Paper or [Python 3.11+ worksheet](quorum-outage.py) · No cluster required

At 09:21 UTC a request to create a topic times out. At 09:22 an existing orders producer receives a successful acknowledgement. All three controller processes appear healthy on the infrastructure dashboard. **Can these observations describe the same outage?**

You will reconstruct two network failures, predict which operations can proceed and write an update that separates observed customer impact from the risk of a second failure.

## 1. Establish the last healthy state · 10 minutes

Assume controller 103 from [Chapter 032](032-metadata-records-snapshots-and-epochs.md) has finished recovery. Fresh observations at 09:16 confirm the following synthetic baseline. No membership change is underway.

| Evidence | Baseline |
|---|---|
| Current metadata voters | 101, 102, 103 |
| Active controller | 102 in metadata leader epoch 8 |
| Observer | 104, still outside the voter set |
| Orders partition 0 | Broker 201 leads. Brokers 202 and 203 follow. |
| Partition write conditions | All three replicas in sync, minimum ISR 2, producer requests `acks=all` |

The **control plane** coordinates metadata changes such as topic creation and partition leader elections. The **data plane** serves records through brokers using the partition assignments they know. The paths interact whenever a broker needs a new cluster decision.

For the first two incidents, assume the fault affects communication among controllers. Brokers can still reach one another and existing clients can reach their partition leaders. The examples use ordinary nontransactional records. Treat consumer group coordination and transaction completion as separate checks.

## 2. Trace an election after isolation · 10 minutes

At 09:17, controller 102 loses contact with both other voters. Controllers 101 and 103 can still exchange requests and responses. All three processes remain running.

| Network group | Votes available | Can it form a majority? |
|---|---:|---|
| 102 alone | 1 | No |
| 101 and 103 together | 2 | Yes, if the election succeeds |

A **candidate** is a voter seeking leadership. A **term**, called a leader epoch in Kafka, identifies an election period. Here is one possible successful election, simplified to the deciding vote.

1. Followers lose successful metadata fetches from the prior leader. With Kafka 4.1.2 peers, a prospective candidate first seeks pre-votes without increasing the epoch. A successful pre-vote lets it start the actual election. A pre-vote does not bind the later vote.
2. In this example, 101 campaigns in epoch 9 and votes for itself. It presents its log history to the other voter.
3. Voter 103 checks the candidate’s history and grants its vote. A voter can support only one candidate in the same election epoch.
4. Controller 101 has two votes. It takes leadership and can make progress once it establishes the new term and replicates metadata to a majority.

This sequence illustrates a possible outcome. Either eligible voter could win. If both vote for themselves in the same term, neither has two votes. A later election can resolve the split. An outdated candidate can also fail to win support.

**Why can’t 102 keep committing changes?** The configured majority remains two. A disconnected leader cannot replicate new decisions to that majority. Kafka 4.1.2 uses a separate leader quorum check timer of 1.5 times `controller.quorum.fetch.timeout.ms`. For example, a 2,000 ms setting gives a 3,000 ms timer. Here the voting leader counts itself and needs valid fetch or snapshot-fetch activity from at least one other voter to refresh that timer. Expiry prompts resignation. This is a leader-side check. It does not schedule a successful election exactly 3,000 ms after a fault. Fetch activity before the fault, candidate retries and network delay affect the observed timing. A stale dashboard can continue displaying its old leader ID.

For a fixed set of three voters, any two groups of two share a voter. That voter cannot grant two different candidates a vote in the same term. An observer cannot supply the missing vote.

## 3. Predict the impact of losing the majority · 15 minutes

At 09:19 the operator confirms 101 is active in epoch 9. At 09:20 connectivity deteriorates again. Now each voter can reach only itself. The process dashboard still reports three running controllers. No pair can form a majority.

Before reading the answers, classify each operation as **may continue**, **requires quorum recovery** or **needs separate evidence**. Assume the outage persists and the requested metadata changes have not already committed.

| Operation | Prediction | Reason |
|---|---|---|
| Read a committed order from healthy broker 201 | May continue | The leader can serve existing partition data using its current state. |
| Append an order with `acks=all` while the full ISR is healthy | May continue | The existing leader and replicas can satisfy the write without changing the assignment or ISR. |
| Create a new topic or increase the partition count | Requires quorum recovery | The new assignment needs a committed metadata change. |
| Change the topic retention override | Requires quorum recovery | The controller must commit the configuration update. |
| Elect a replacement if partition leader 201 fails | Requires quorum recovery | A replacement leader must be selected and recorded in cluster metadata. |
| Confirm a consumer group offset commit | Needs separate evidence | Check the group coordinator and the relevant internal offsets partition. An orders acknowledgement proves neither. |

### A second failure changes the answer

Suppose follower 203 stops fetching orders while 201 and 202 remain available. The last recorded ISR is still 201, 202 and 203. The controller quorum cannot commit an ISR shrink.

Can the producer rely on two copies because the minimum ISR is two? **No.** As [Chapter 020](020-replica-placement-and-in-sync-replicas.md) explains, `acks=all` depends on the current ISR. New writes can time out waiting for replication even though the broker count appears sufficient.

Now consider an alternative failure. If broker 201 stops, the remaining followers cannot independently declare themselves the new orders leader. Normal leader-based reads and writes for that partition stall until leadership is restored. Other partitions with healthy leaders may still serve traffic.

**Important distinction.** A timeout reports that the client did not receive a successful result in time. For a real request close to the outage boundary, verify whether the topic or configuration change already committed before submitting it again.

## 4. Compare the connectivity scenarios · 10 minutes

Run from the Edition 2 directory. On Windows with the Python 3.13 launcher, substitute `py -3.13` for `python3`.

```bash
python3 quorum-outage.py isolated
python3 quorum-outage.py split
python3 quorum-outage.py split --broker-down
```

Expected output follows.

```text
majority group=[101, 103] | NEW LEADER NEEDED
P0 may continue with its healthy existing leader and ISR
majority group=[] | NO MAJORITY
P0 may continue with its healthy existing leader and ISR
majority group=[] | NO MAJORITY
P0 needs a replacement leader
```

Each command starts from the **09:16 baseline**. The first trial asks which voters could replace 102. The second isolates all three voters. The third also removes broker 201. The empty list means no group has enough votes. It does not mean that membership has been erased.

Try `python3 quorum-outage.py one`. Only voter 101 remains online. Compare the output with `split`. Both lack a majority, but the repair work differs. One incident calls for checking stopped nodes. The other calls for checking communication between running nodes.

The worksheet assumes each listed group can communicate in both directions internally and has no links to other groups. It cannot assess asymmetric network failures, candidate eligibility, storage health or election timing. Its broker line assumes healthy replication unless the leader is explicitly removed.

## 5. Direct the incident response · 10 minutes

The on-call engineer receives a suggestion to restart all controllers because the pods are running but topic creation is failing. **Defer the blanket restart.** The evidence points to lost communication. Stopping additional processes could interrupt the surviving path to recovery.

1. **Confirm identity and timing.** Match the cluster ID and voter set with [Chapter 031](031-controller-roles-and-quorum-membership.md). Compare timestamped leader IDs, epochs and evidence of metadata progress from more than one vantage point. A timed-out inspection from one workstation cannot prove majority loss.
2. **Check controller communication.** Review listener errors, name resolution, connectivity, authentication failures, disk stalls and recent network changes. Distinguish failed controller-to-controller communication from a client that cannot reach its bootstrap broker.
3. **Measure customer impact separately.** Review produce acknowledgements, fetch progress, unavailable leaders, ISR changes and coordinator errors by partition. Report observed failures and the time window of successful traffic.
4. **Restore the existing quorum.** Prioritize communication between a majority of the original voters with intact metadata. Preserve logs and directory identities. Do not format storage, invent a new voter set or force a one-node bootstrap to bypass the outage.
5. **Verify recovery.** Confirm stable leadership and follower catch-up. A stationary high watermark is normal when there is no new metadata. Check the status of the original request and verify progress through an authorized pending change or isolated test. Reconcile uncertain client outcomes before retrying.

If a majority of the original metadata stores may be permanently lost, preserve the remaining evidence and escalate to the cluster’s disaster recovery procedure. The worksheet cannot determine a safe recovery history.

### Incident update example

> At 09:20 UTC the three metadata voters lost contact with one another. Topic creation timed out at 09:21. We confirmed one successful write to orders partition 0 at 09:22. Other partitions and consumer commits are still being checked. The platform team is restoring controller connectivity and has paused planned restarts.

## 6. Check your understanding · 5 minutes

1. Controller 102 is isolated. Can it form a majority with observer 104?
2. Voters 101 and 103 can communicate. Does that prove 101 is active?
3. What does the successful order write prove about topic creation?
4. Three controllers are running, but each can reach only itself. How many votes can one candidate collect under this assumption?

**Answers**

1. No. Only current voters count.
2. No. The pair has enough votes for an election. Verify the actual leader and epoch.
3. Nothing about the topic change. It confirms that one data request met its acknowledgement conditions.
4. One, its own vote. The quorum requires two.

## Primary references

- [Kafka 4.1.2 · Pre-votes and candidate transitions](https://github.com/apache/kafka/blob/4.1.2/raft/src/main/java/org/apache/kafka/raft/KafkaRaftClient.java)
- [Kafka 4.1.2 · Leader quorum check timer](https://github.com/apache/kafka/blob/4.1.2/raft/src/main/java/org/apache/kafka/raft/LeaderState.java)
- [Apache Kafka 4.1 · KRaft controllers, majority requirements and recovery precautions](https://kafka.apache.org/41/operations/kraft/)
- [Apache Kafka 4.1 · Quorum election and fetch timeouts](https://kafka.apache.org/41/configuration/broker-configs/)
- [Apache Kafka KIP-595 · Votes, epochs and log reconciliation](https://cwiki.apache.org/confluence/spaces/KAFKA/pages/148647470/KIP-595+A+Raft+Protocol+for+the+Metadata+Quorum)
- [Confluent Platform · Operational behavior during KRaft quorum loss](https://docs.confluent.io/platform/current/kafka-metadata/kraft.html)
- [Apache Kafka 4.1 · Minimum ISR and acknowledgement conditions](https://kafka.apache.org/41/configuration/topic-configs/)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 034, Inspect quorum health](034-inspect-quorum-health.md)
