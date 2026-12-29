# Chapter 051 — Consumer fetch tuning and parallelism

[Previous · 050](050-producer-batching-and-compression.md) · [Master contents](MASTER-TOC.md#part-09) · Part 09 · Performance, capacity and cost

**60 minutes** · Paper or [Python 3.11+ capacity worksheet](consumer-capacity.py) · No cluster required

## 1. Diagnose a slow recovery · 5 minutes

Two promotion tests end with 360,000 unprocessed orders each. Both use six consumers and the same 12 partitions. One group catches up in 26 seconds. The other takes three minutes. A teammate suggests doubling the fetch size.

**What would you check before changing it?**

Use the [Chapter 049 workload](049-workload-profiles-and-benchmark-design.md) to separate three questions. Can the broker deliver data efficiently? Can each consumer process its assignment? Can the busiest partition keep up even when it has a consumer to itself?

## 2. Follow the data from fetch to completion · 15 minutes

A **fetch** is a request for data from a broker. The Java client can hold fetched records locally. The application calls `poll()` to receive records, processes them and tracks progress by partition. A single fetch can supply several polls.

| Kafka 4.1 Java setting | Default | Effect |
|---|---:|---|
| `fetch.min.bytes` | 1 byte | Minimum data the broker tries to collect for a fetch before replying. A larger value can reduce request frequency at the cost of waiting. |
| `fetch.max.wait.ms` | 500 ms | Maximum broker wait for the minimum data on a local-log fetch. This excludes network and application delays. |
| `max.partition.fetch.bytes` | 1 MiB | Requested data limit per partition in a fetch. |
| `fetch.max.bytes` | 50 MiB | Requested data limit for a fetch response. A consumer can fetch from multiple brokers in parallel. |
| `max.poll.records` | 500 | Maximum number of records returned to the application by one poll. The client can retain more fetched records internally. |
| `max.poll.interval.ms` | 300,000 ms | Maximum interval between poll calls under group management. Exceeding it risks losing the assignment. |

The first batch in the first nonempty partition can exceed either fetch byte limit so the client can make progress. Memory planning must also account for compressed batches expanding, deserialized objects and application queues. Review [producer batching](050-producer-batching-and-compression.md) before changing these limits.

**Low-traffic example.** Assume a pending local fetch starts empty and receives 32 KiB/s across its requested partitions. A 64 KiB minimum would take two seconds to accumulate. With a 500 ms wait, the broker can respond with about 16 KiB when the wait expires. A large minimum may add delay to a quiet stream. A busy broker that already has the requested bytes need not wait.

**Slow-processing example.** A serial handler taking 250 microseconds per record needs about 125 ms for 500 records. During a downstream slowdown at 700 ms per record, the same poll takes 350 seconds before commits or retries. That exceeds the default five-minute interval. A limit of 100 records brings the processing estimate to 70 seconds. Inspect actual time between polls and allow for retries, pauses and commits. Reducing the poll count alone leaves the per-record cost unchanged.

For a static member with `group.instance.id`, reassignment after exceeding the poll interval can be delayed until the session timeout expires. Check membership and group protocol before predicting recovery time.

## 3. Calculate capacity by assignment · 20 minutes

### A. Establish the model

Use one ordinary [consumer group](011-consumer-groups-and-independent-replay.md) subscribed to one topic. Each partition is assigned to one member at a time. Each member processes records serially at a constant 250 microseconds per record, giving **4,000 records/s**. The worksheet assigns partition number modulo member count. Real assignments depend on the group assignor and membership.

Assume an empty initial backlog, a 60-second burst at 30,000 records/s, then 10,000 records/s during recovery. The exercise goal is to clear the backlog within 120 seconds while normal traffic continues. Keep the assignment fixed throughout each run. Assume fetching, CPU and downstream services can sustain the stated processing rate with no additional overhead.

| Input | Even distribution | Skewed distribution |
|---|---|---|
| Burst | 2,500 records/s on every partition | P0 gets 8,000/s. Each other partition gets 2,000/s. |
| Recovery | 10,000 ÷ 12 records/s on every partition | P0 gets 1,200/s. Each other partition gets 800/s. |

For each member, sum the rates of its assigned partitions. Calculate the following quantities separately for each member.

- **Backlog** = max(0, burst arrival rate − processing rate) × burst duration.
- **Spare capacity** = processing rate − recovery arrival rate.
- **Drain time** = backlog ÷ spare capacity when backlog and spare capacity are positive. With zero backlog and a sustainable recovery load, the drain time is zero.

If a member has work waiting and no spare capacity, it cannot catch up at that rate. If arrivals exceed capacity during recovery, its queue grows. The group finishes when its **last** member catches up.

### B. Work through six consumers

With even traffic each member owns two partitions and receives 5,000 records/s. Each accumulates (5,000 − 4,000) × 60 = 60,000 records. The group accumulates 360,000. Each member has 4,000 − 10,000 ÷ 6 ≈ 2,333.33 records/s of spare capacity, so all six finish in about **25.71 seconds**.

With skewed traffic the assignment looks different.

| Member | Partitions | Burst rate | Backlog after 60 s | Recovery rate |
|---|---|---:|---:|---:|
| C0 | P0, P6 | 10,000/s | 360,000 | 2,000/s |
| C1 | P1, P7 | 4,000/s | 0 | 1,600/s |
| C2 | P2, P8 | 4,000/s | 0 | 1,600/s |
| C3 | P3, P9 | 4,000/s | 0 | 1,600/s |
| C4 | P4, P10 | 4,000/s | 0 | 1,600/s |
| C5 | P5, P11 | 4,000/s | 0 | 1,600/s |

C0 must drain 360,000 records with only 2,000 records/s to spare. That takes **180 seconds**. At the 120-second deadline, 120,000 records remain. Other consumers cannot use their idle time to fetch C0’s assigned partitions independently within this group.

### C. Test the scaling proposal

Save [consumer-capacity.py](consumer-capacity.py) locally and run it with Python 3.11 or later.

```bash
python3 consumer-capacity.py
```

The model reports backlog at the end of the burst and seconds to clear it under continued recovery traffic.

```text
load members active idle backlog drain_s
even 3 3 0 1080000 540.00
even 6 6 0 360000 25.71
even 12 12 0 0 0.00
even 16 12 4 0 0.00
skew 3 3 0 1080000 1500.00
skew 6 6 0 360000 180.00
skew 12 12 0 240000 85.71
skew 16 12 4 240000 85.71
```

**Interpretation.** With 12 members, P0 has a dedicated consumer. It still accumulates (8,000 − 4,000) × 60 = 240,000 records. Recovery takes 240,000 ÷ (4,000 − 1,200) ≈ 85.71 seconds. Sixteen members leave four idle. Twelve is the smallest tested group that meets the skewed recovery goal.

This model starts each run with the stated membership. Scaling from six to twelve **after** the burst starts with the existing backlog and incurs assignment changes. The 85.71-second result cannot predict that live transition.

**Try a slower handler.** In a local copy, change the default `service_us=250` to `service_us=500`. Predict the result for 12 members with even traffic. Each member can now process 2,000/s. The group builds 360,000 records of backlog and needs 25.71 seconds to recover. Restore the original value after the exercise.

## 4. Choose a controlled experiment · 10 minutes

Begin with a time-aligned view of arrival rate, partition ownership, completed records, downstream latency and the age of the oldest unfinished event. Averages across the group can conceal one overloaded member.

| Observation | Evidence to collect | First experiment |
|---|---|---|
| Many small responses on a busy stream | `fetch-size-avg`, `fetch-rate`, `fetch-latency-avg` and CPU | Raise the minimum fetch size in isolation and check quiet-period latency too. |
| Quiet traffic arrives in delayed bursts | Effective minimum bytes, wait time and event timestamps | Lower the minimum or test a shorter wait, changing one setting at a time. |
| Poll intervals spike during database writes | Handler traces, retries, `time-between-poll-max` and rebalances | Reduce the poll record count and bound database waits. Measure sustained completion rate. |
| One member falls behind while peers are idle | Per-partition arrivals, assignments and key distribution | Test a dedicated assignment in the lab. Investigate the busiest key and handler cost. |
| Consumer lag looks low but orders are stale | In-flight queue depth, completion timestamps and committed offsets | Bound queued work and instrument durable completion before increasing fetch sizes. |

Kafka’s client metric `records-lag-max` reports the maximum partition lag in the observation window using the consumer’s current position. Committed group offsets and completed business operations can tell different stories. A consumer can poll quickly, queue thousands of unfinished writes and appear healthy on a fetch dashboard.

For a controlled fetch comparison, keep six consumers, identical assignments and the same traffic. Compare the default `fetch.min.bytes=1` with `fetch.min.bytes=65536` while holding `fetch.max.wait.ms=500` fixed. Collect CPU, fetch rate, memory, processing throughput and p99 scheduled-to-completion latency. Use the same completion point for both runs. In the Java lab, completion means the consumer has checked the record. The lab uses manual assignment and measures CPU for the entire client JVM, including its producer. Neither measurement isolates downstream processing.

Before comparing trials, inspect the p99 time from the scheduled send to the actual producer call. The lab applies the Chapter 049 limit of 5 ms to the unrounded delay. If either run misses that limit, keep the delivery evidence and repeat with an isolated generator before drawing a performance conclusion. A faster recovery alone does not establish the Chapter 049 latency target.

## 5. Protect ordering and verify recovery · 10 minutes

The Java KafkaConsumer is not thread-safe. Keep polling, partition control and commits on the consumer’s owning thread. For the completion-based commit exercise set `enable.auto.commit=false`. Commit explicit per-partition next offsets. A no-argument `commitSync()` can advance to the positions from the last poll while delegated work is still pending. If processing is delegated, use bounded queues and preserve ordering where required. Pause assigned partitions when their queues fill, continue polling within the interval and resume when capacity returns. Handle revocation so stale worker results cannot advance offsets for partitions the member lost.

**Commit exercise.** For one partition, offsets 40 and 42 have completed successfully. Offset 41 is still pending. Assuming all earlier work is complete, the safe next offset to commit is **41**. Committing 43 would skip unfinished work after a restart. After a restart at 41, offset 42 can be processed again. Make that effect idempotent. When 41 completes, 43 becomes safe if 42’s completion is still confirmed. See [polling and offset commits](027-consumer-polling-and-offset-commits.md).

**Rollback.** If the trial increases stale orders, memory pressure or rebalances, stop expanding it. Restore the prior settings through the application rollout, reconcile outstanding IDs and confirm assignments stabilize. Check that completion rate exceeds arrival rate on each backlogged member. Avoid resetting offsets to make the lag graph fall.

**Knowledge check**

1. Why can 16 consumers have the same throughput ceiling as 12 here?
2. Will lowering `max.poll.records` guarantee a smaller fetch response?
3. What processing time would let a dedicated consumer just match P0’s 8,000/s peak?

**Answers**

1. Twelve partitions provide at most twelve simultaneous owners in this single-topic group.
2. No. That setting limits records delivered per poll. The client can cache a larger fetch.
3. 1,000,000 ÷ 8,000 = 125 microseconds per record. Matching the average leaves no margin for variation or retries.

**Deliverable.** Submit both six-member calculations, a recommendation for the skewed case and a single-variable fetch experiment. State which evidence would change your recommendation. The worksheet creates no Kafka resources.

## Primary references and validation

The course uses Kafka 4.1.2. The Linux worksheet was checked against 500 independently simulated assignment cases, eight invalid inputs and two capacity boundaries. A small Java lab compared the two minimum fetch sizes with six fixed consumers. Both trials delivered all 1,200 records. In the repeat run both exceeded the 5 ms generator limit, so neither supports a tuning recommendation. Rebalances, downstream processing and production rollback remain untested.

- [Kafka 4.1.2 · Fetch and poll defaults](https://github.com/apache/kafka/blob/4.1.2/clients/src/main/java/org/apache/kafka/clients/consumer/ConsumerConfig.java)
- [Kafka 4.1 · Consumer settings and fetch limits](https://kafka.apache.org/41/configuration/consumer-configs/)
- [Kafka 4.1 · Consumer metrics and lag definitions](https://kafka.apache.org/41/operations/monitoring/)
- [Kafka 4.1 · KafkaConsumer group management, offsets and concurrency](https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/consumer/KafkaConsumer.html)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 052, Broker CPU, JVM, network and disk](052-broker-cpu-jvm-network-and-disk.md)
