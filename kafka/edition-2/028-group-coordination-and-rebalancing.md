# Chapter 028 — Group coordination and rebalancing

[Previous · 027](027-consumer-polling-and-offset-commits.md) · [Master contents](MASTER-TOC.md#part-05) · Part 05 · Producers, consumers and delivery semantics

**60 minutes** · Incident investigation · Paper or [Python 3.11+ worksheet](group-handoff.py) · No cluster required

A third worker joins the receipts service. A minute later, the on-call engineer sees a different worker reading partition 1. The old worker still has a database request in progress. **Who can commit the next offset, and what happens if that database request finishes late?**

You will reconstruct the change from a group snapshot, identify the relevant Kafka 4.1 settings and calculate the new worker’s replay exposure.

## 1. Identify who owns the work · 10 minutes

A **consumer group** is a set of consumers using the same `group.id` to divide work. In this lesson the Java consumers call `subscribe()` and Kafka manages their assignments. Manual `assign()` and share groups are outside this exercise.

The **group coordinator** is the broker responsible for a group’s membership and coordination. An **assignor** decides how to distribute subscribed partitions. A **rebalance** changes or reconciles assignments when membership or subscriptions change, or when new partitions become available.

A partition leader serves Kafka data. A consumer assigned to that partition processes records for its group. Moving the assignment from worker A to worker C leaves the broker replicas in place.

Here are two stable snapshots for group `receipts` and topic `payments.v1`. The workers subscribe to all four partitions. The letters are short labels for the observed members.

| Partition | Before C joins | After the group settles |
|---|---|---|
| P0 | A | A |
| P1 | A | C |
| P2 | B | B |
| P3 | B | B |

Only P1 changed owners. This is one possible allocation. Neither the name C nor its join time predicts which partition it will receive. With four partitions, at least one of five consumers would have no partition to process from this topic. The idle member need not be the last one to join.

## 2. Locate the protocol settings · 10 minutes

Two clusters can both run Kafka 4.1 and coordinate consumers differently. Check the application’s effective `group.protocol` before tuning timeouts. Kafka 4.1 supports the newer protocol on the server by default. The Java client still defaults to `classic`.

| Question | `group.protocol=classic` | `group.protocol=consumer` |
|---|---|---|
| Who computes the assignment? | A selected group member uses a client-side assignor. | The broker coordinator uses a server-side assignor. |
| Where is the strategy selected? | Client `partition.assignment.strategy` | Broker `group.consumer.assignors` with optional client preference `group.remote.assignor` |
| Who controls heartbeat frequency? | Client `heartbeat.interval.ms` | Broker `group.consumer.heartbeat.interval.ms` |
| Who controls the session timeout? | Client `session.timeout.ms` within broker limits | Broker `group.consumer.session.timeout.ms` |
| How does ownership change? | An eager assignor revokes all assignments during a rebalance. A cooperative assignor can release a subset over multiple rounds. | Members reconcile changes incrementally without a group-wide synchronization barrier. |

For the consumer protocol, inspect per-group `consumer.heartbeat.interval.ms` and `consumer.session.timeout.ms` overrides as well as the broker defaults in the table.

A **heartbeat** lets the coordinator track membership. The **session timeout** limits how long the coordinator waits without a heartbeat. The client’s `max.poll.interval.ms` addresses another problem. A consumer can continue sending heartbeats while its application takes too long to poll again.

For dynamic members, exceeding the poll interval can lead to reassignment. With a non-null `group.instance.id`, a static member that reaches this limit stops heartbeating and reassignment waits for session expiry. Give each static member a unique, stable ID. Static membership can delay recovery from a genuine failure.

**Decision exercise.** The receipts application uses `group.protocol=consumer`. A proposed fix changes only the client’s `session.timeout.ms`. That setting is unsupported for this protocol. First establish whether the incident involved missing heartbeats, slow polling or a planned membership change.

## 3. Read the handoff evidence · 15 minutes

Use a separate P1 example with the same three offsets as [Chapter 027](027-consumer-polling-and-offset-commits.md). Automatic commits are disabled. The initial group commit is 40, the end is 43 and all three records are retained. The following entries summarize synthetic telemetry in UTC. They are paraphrased observations, so exact client log wording can differ.

| Time | Source | Observation |
|---|---|---|
| 10:00:00 | A | Poll returns P1 offsets 40, 41 and 42. The consumer position becomes 43. |
| 10:00:01 | Database | Receipts for 40 and 41 are durable. The operation for 42 is pending. |
| 10:00:02 | Deployment | The replica count increases from two to three. Worker C joins. |
| 10:00:03 | A | The revocation callback lists P1. A stops dispatching P1 work. |
| 10:00:04 | A | The group commit for P1 succeeds at 42. A releases P1. |
| 10:00:05 | C | The assignment callback lists P1. C resumes from 42. |

**What triggered the change?** The scale-out, new member and assignment transition support a planned handoff. A heartbeat failure is unnecessary to explain the observations. A partial revocation alone cannot identify the protocol because classic cooperative assignment can also move a subset.

**Why commit 42?** It is the next unfinished position. Committing 43 would skip 42 if the pending write failed. The successful commit at 42 still permits two attempts if A’s database operation succeeds after C starts.

### Use the Java listener callbacks

| Callback | Application action |
|---|---|
| `onPartitionsRevoked` | Stop dispatching new work for the listed partitions. Bound the wait for outstanding work. While still authorized, attempt to commit only the completed portion and record the outcome. |
| `onPartitionsLost` | Treat ownership as gone. Invalidate local work for those partitions and avoid committing their offsets. Another member may already be processing them. |
| `onPartitionsAssigned` | Initialize newly assigned work, check the starting position and restore any needed state. The callback can receive an empty collection. |

The Java listener’s default `onPartitionsLost` delegates to `onPartitionsRevoked`. If revocation code commits offsets, implement loss handling explicitly. A dead process cannot run a cleanup callback. Recovery must work even when there is no final handoff.

### Protect the database from late work

Keep the consumer on its owning thread. Tag worker tasks with a local assignment generation. Keep the token specific to the partition so that a partial revocation does not invalidate work on retained partitions. Invalidate that generation when ownership ends, and ignore stale completions when calculating future checkpoints. A task token cannot cancel a database write that already reached the server.

For receipts, use an event ID that remains stable across attempts and a database uniqueness rule. For a balance update, accept the ID and apply the corresponding change in the same transaction. If the operation depends on strict ordering, also enforce an appropriate sequence or ownership check at the destination.

## 4. Test four restart outcomes · 10 minutes

Run from the Edition 2 directory. On Windows with the Python 3.13 launcher, substitute `py -3.13` for `python3`.

```bash
python3 group-handoff.py confirmed
python3 group-handoff.py lost
python3 group-handoff.py confirmed --done 40 42
python3 group-handoff.py unknown
```

Pass completed offsets as integers from 40 through 42. Repeating an offset does not count as additional work. The worksheet assumes the starting group commit is 40. By default, 40 and 41 have completed. In the lost case the exercise explicitly assumes no later commit reached Kafka. In the unknown case a commit was attempted but its result is unavailable.

```text
resume=42 | delivered=[42] | repeated=[]
resume=40 | delivered=[40, 41, 42] | repeated=[40, 41]
resume=41 | delivered=[41, 42] | repeated=[42]
Verify stored commit and durable work before choosing a position.
```

In the third trial, 42 completed before 41. The first unfinished offset remains 41. The new owner must handle a possible repeat of 42. The fourth trial deliberately gives no predicted position. A timeout alone cannot establish whether Kafka stored the request.

The model freezes completed work at handoff. The first line’s empty repeat list cannot rule out a late database write by A. The script runs locally and simulates neither heartbeats nor an actual group coordinator.

## 5. Investigate repeated rebalances · 10 minutes

Suppose assignments now change every few minutes with no planned deployments. Capture a timeline before changing group settings.

If you have a Kafka 4.1 distribution and an authorized environment, the following optional Bash commands inspect the group. Set `BOOTSTRAP` to the reviewed cluster endpoint and `CLIENT_CONFIG` to the path of the approved client properties file. Run from the distribution root. The group name is specific to the exercise.

```bash
(
  : "${BOOTSTRAP:?Set the reviewed bootstrap endpoint}"
  : "${CLIENT_CONFIG:?Set the client properties path}"
  describe=(bin/kafka-consumer-groups.sh --bootstrap-server "$BOOTSTRAP"
            --command-config "$CLIENT_CONFIG" --describe --group receipts)
  "${describe[@]}" --state &&
  "${describe[@]}" --members --verbose &&
  "${describe[@]}" --offsets
)
```

These read-only queries return separate observations. Timestamp each capture and compare repeated samples. With the consumer protocol, the admin client also needs DESCRIBE access to all topics used by the group. Keep member addresses and identities private.

| Observation | Next check |
|---|---|
| Member count tracks deployments | Compare rollout events, readiness failures and restart counts. |
| Long gaps between polls while the process stays alive | Inspect batch processing time, worker backlog, pauses and downstream latency against `max.poll.interval.ms`. |
| Session expiry across several members | Correlate network disruption, coordinator availability, CPU starvation and runtime pauses. Confirm which protocol controls the timeout. |
| One member’s commit fails after reassignment | Verify the current owner, stored position and durable effects. Prevent stale workers from advancing checkpoints. |

Confirm recovery by checking stable ownership across several observations, continued polling, completed work and reconciled receipt IDs. A single stable snapshot can miss repeated churn.

## 6. Check your understanding · 5 minutes

1. Does moving P1 to C move P1’s broker leader?
2. Can A safely commit its old position during `onPartitionsLost`?
3. With the consumer protocol, where should you inspect the heartbeat interval?
4. Why can C repeat a receipt even if A committed the correct position?

**Answers**

1. No. Consumer assignment and broker leadership are independent.
2. No. Ownership may already have transferred. Check the stored commit and reconcile work.
3. Inspect the broker’s `group.consumer.heartbeat.interval.ms` and effective group settings.
4. An earlier operation may complete after ownership changes. Duplicate protection must cover the destination effect.

## Primary references

- [Kafka 4.1 · Group heartbeat and session overrides](https://kafka.apache.org/41/configuration/group-configs/)
- [Apache Kafka 4.1 · Consumer rebalance protocol](https://kafka.apache.org/41/operations/consumer-rebalance-protocol/)
- [Apache Kafka 4.1 · Consumer settings, static membership and poll intervals](https://kafka.apache.org/41/configuration/consumer-configs/)
- [Apache Kafka 4.1 · Java ConsumerRebalanceListener callbacks](https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/consumer/ConsumerRebalanceListener.html)
- [Apache Kafka 4.1 · Inspecting consumer groups](https://kafka.apache.org/41/operations/basic-kafka-operations/)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 029, Transactions and external side effects](029-transactions-and-external-side-effects.md)
