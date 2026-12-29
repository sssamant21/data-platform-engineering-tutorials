# Chapter 069 — Producer errors and consumer stalls

[Previous · 068](068-broker-quorum-and-storage-failures.md) · [Master contents](MASTER-TOC.md#part-12) · Part 12 · Troubleshooting and incident response

**60 minutes** · [Python 3.11+ trace exercise](client-triage.py) · No cluster required

## 1. Follow one order · 5 minutes

A checkout request times out. The orders dashboard shows zero consumer group lag. The customer still cannot see the order. Should support submit it again?

First find the event ID and the last confirmed step. A second submission could create a second order. In this lesson you will distinguish three producer timeout paths and locate unfinished work on a consumer. Each example is an independent synthetic trace.

Use a Java producer with `acks=all` and a nontransactional consumer that writes order status to an external database. The consumer uses automatic partition assignment, dynamic membership and `enable.auto.commit=false`. The application owns its commit decisions.

| Question | Evidence to preserve |
| --- | --- |
| Did the producer accept the record for delivery? | Time entering and leaving `send()`, immediate errors and the eventual callback or future result |
| Did Kafka acknowledge the write? | Successful delivery metadata, including topic, partition and offset |
| Did the consumer receive the record? | Assignment history, returned record offsets and poll times |
| Did the customer-visible change happen? | Durable database result and a read through the application |

Use UTC timestamps to correlate services and a monotonic clock for elapsed durations inside each process. Keep sensitive payloads out of the incident log.

## 2. Find the producer timeout · 15 minutes

A Java producer can spend time waiting to accept a record, delivering it and reporting the outcome. Separately, application code can set its own deadline for waiting on the result.

| Lab setting | Value | What it controls |
| --- | ---: | --- |
| `max.block.ms` | 5,000 | Combined metadata and buffer allocation wait in `send()`. Time in user serializers and partitioners is excluded |
| `request.timeout.ms` | 10,000 | How long the client waits for a request response before retrying or failing as applicable |
| `linger.ms` | 5 | Batching delay for a partially filled batch under normal conditions |
| `delivery.timeout.ms` | 30,000 | Upper bound for reporting delivery success or failure after `send()` returns, including queueing and retries |
| Application wait | 2,000 ms | How long this caller waits on the returned future |

A timeout from a timed wait on a future leaves the send outstanding or already completed in a race. Keep the same future or callback and correlate its eventual result by event ID. Starting a new send is a separate operation even with producer idempotence enabled.

These are teaching values. The delivery budget satisfies the constraint of at least request timeout plus linger. A record can fail earlier, including when it joins a batch with an earlier expiration.

### P1 — Buffer pressure

The call spends about 5,000 ms in `send()`. The error reports buffer allocation failure. During the wait, `buffer-available-bytes` falls to zero and `waiting-threads` reaches four. Those are client-wide observations. The error detail ties them to this attempt.

In Kafka 4.1.2 buffer allocation can fail with `BufferExhaustedException`. The producer can invoke the callback with an error before `send()` returns and return an already failed future. A returned future alone does not establish admission. Correlate the callback and future by attempt so you count the failure once.

Compare incoming send volume with delivery throughput. Check `record-queue-time-avg`, request latency, throttling and broker health. When metadata is unavailable, a similar wait can occur even with free memory. Inspect metadata errors and topic availability before changing buffer sizes. Elapsed time alone cannot identify the cause.

### P2 — Delivery expiration

The call returns in 3 ms. Later, the completion callback reports that the batch expired. The producer's `record-retry-rate` rose during the same interval. Look for the first retriable error and correlate it with the partition leader, replica health and network path. A rising retry rate alone cannot tell you which record was retried.

A missing acknowledgement can leave the write outcome uncertain. Reconcile the event ID with authoritative evidence before manual replay. Producer idempotence protects against certain producer retries. A fresh application submission can still create a duplicate business operation.

### P3 — The caller stops waiting

The call returns in 2 ms. The application calls `future.get(2, TimeUnit.SECONDS)` and catches `java.util.concurrent.TimeoutException`. The callback records success 2.4 seconds after submission. The caller's wait expired while delivery continued.

A timeout from the timed wait differs from a Kafka delivery failure reported through a callback or wrapped in an `ExecutionException`. Capture the exception class, cause and operation. For P3, use the returned partition and offset to trace the consumer. Avoid resubmitting the order.

## 3. Locate unfinished consumer work · 15 minutes

Consider one partition with stable ownership during each snapshot, no seeks or resets, and a contiguous stream of ordinary records. All four numbers below use **next-offset** conventions. For example, after successfully processing offset 1099 the next offset is 1100.

| Symbol | Meaning | Source |
| --- | --- | --- |
| E | Log end | Broker or group inspection |
| P | Consumer position after records have been returned by poll | Consumer application |
| D | Next offset after the contiguous sequence of durable writes | Application checkpoint confirmed against the database |
| C | Committed next offset for the group | Group coordinator |

D is an application measurement. Kafka cannot infer which database writes succeeded. If work finishes out of order, advance D only across a continuous run of confirmed outcomes. A later successful record cannot fill an earlier hole.

| Case | E | P | D | C | Seconds since poll |
| --- | ---: | ---: | ---: | ---: | ---: |
| C1 | 1400 | 1200 | 1100 | 1100 | 34 |
| C2 | 1400 | 1400 | 1400 | 1100 | 1 |
| C3 | 1400 | 1400 | 1300 | 1400 | 1 |
| C4 | 1400 | 1400 | 1400 | 1400 | 1 |

**C1 — Processing delay.** The committed gap is 300 positions. Of these, 200 have yet to be returned to the application and 100 have been returned but lack confirmed durable progress. With `max.poll.interval.ms=30000`, 34 seconds since the last poll exceeds the budget. Inspect slow database calls, thread dumps and assignment changes. A rebalance may already have occurred. Verify the current owner before acting on the snapshot.

**C2 — Commit delay.** The same committed gap of 300 appears, yet the durable checkpoint has caught up. Check the expected commit schedule, commit exceptions and coordinator connectivity. A restart from 1100 could repeat effects. Confirm deduplication before restarting.

**C3 — Premature commit.** The committed gap is zero. The group could resume at 1400 while offsets 1300 through 1399 still lack a contiguous durable confirmation. Escalate the risk of skipped work, preserve the evidence and reconcile the individual IDs. Do not assume all 100 writes failed.

**C4 — Aligned snapshot.** The four positions agree. Confirm progress over subsequent intervals and check the customer-visible result. An idle stream can also have equal positions.

Real offsets can contain gaps. Treat differences as distances in offset space. After a rebalance or a seek, collect a fresh set of comparable observations before using this model.

## 4. Test the diagnosis · 15 minutes

Download [client-triage.py](client-triage.py) and run it from its directory. On Windows with the Python 3.11 launcher use `py -3.11 client-triage.py`.

```bash
python3 client-triage.py
```

Expected output

```text
P1 investigate buffer pressure
P2 investigate delivery and retries
P3 check eventual delivery result
C1 poll budget reached / check processing / check fetch progress
C2 check commits
C3 commit ahead of durable work / check processing
C4 aligned snapshot
```

The script uses the observed producer outcome as input. It cannot derive an exception type from elapsed time or diagnose a live cluster. Consumer findings identify checks to perform. A single snapshot does not establish a sustained stall.

Try these changes in a local copy.

1. In P1 set free bytes to 8192 and waiting threads to zero. The admission timeout remains. The script asks for metadata and buffer history because the snapshot no longer shows pressure.
2. In C1 change poll age to 29 seconds. The poll warning clears while both progress gaps remain.
3. In C3 change C from 1400 to 1300. The commit warning clears while processing remains incomplete. This is a paper exercise. Never reset a live group to test this hypothesis.

For a real investigation compare `last-poll-seconds-ago` with the configured interval after converting units. Review `time-between-poll-max` for prior delays. The consumer's `records-lag-max` uses current position and can diverge from committed lag. The worksheet flags 30 seconds as the warning boundary. This does not prove a rebalance. The classic Java coordinator records `commit-rate` from commit responses, including responses with partition errors. Verify commit outcomes separately.

If processing is slow, test a smaller `max.poll.records` under representative load. It limits records returned by each poll while the client can still cache fetched records. For static members with a configured `group.instance.id`, exceeding the poll interval can delay reassignment until the session timeout. Check the membership mode before predicting recovery time.

## 5. Write the handoff · 10 minutes

Return to checkout. Suppose the evidence matches P3 and C3 for the same partition and the acknowledged event is at offset 1350. Write a decision that names the risk, assigns an owner and states what would resolve the uncertainty.

> Kafka acknowledged the checkout event at offset 1350 after the caller timed out. The group committed 1400, while confirmed database progress extends only through 1299. Hold manual resubmission. The application owner will verify this event in the database and customer view. Kafka operations will preserve assignment and commit history. We will review the affected range before approving any replay.

**Self-check** — Why is a timeout increase insufficient here? A longer wait might have let checkout see the successful acknowledgement. It would leave the consumer's premature commit unresolved.

**Lab observation.** Four isolated groups reproduced the table’s offsets against separate SQLite sinks. Event 1350 existed in C2 even though the commit lagged. It was missing in C3 despite a zero committed gap. Inspecting the event ID distinguished those outcomes.

### Primary references

- [Kafka 4.1.2 · Classic commit metrics](https://github.com/apache/kafka/blob/4.1.2/clients/src/main/java/org/apache/kafka/clients/consumer/internals/ConsumerCoordinator.java)
- [Kafka 4.1.2 · Producer failure reporting](https://github.com/apache/kafka/blob/4.1.2/clients/src/main/java/org/apache/kafka/clients/producer/KafkaProducer.java)
- [Java producer API](https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/producer/KafkaProducer.html) and [producer timeouts](https://kafka.apache.org/41/configuration/producer-configs/)
- [Java consumer positions and commits](https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/consumer/KafkaConsumer.html) and [poll and membership settings](https://kafka.apache.org/41/configuration/consumer-configs/)
- [Kafka client monitoring metrics](https://kafka.apache.org/41/operations/monitoring/)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 070, DNS, TLS, authentication and authorization errors](070-dns-tls-authentication-and-authorization-errors.md)
