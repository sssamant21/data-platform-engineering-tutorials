# Chapter 049 — Workload profiles and benchmark design

[Previous · 048](048-rotate-a-client-identity.md) · [Master contents](MASTER-TOC.md#part-09) · Part 09 · Performance, capacity and cost

**60 minutes** · Benchmark planning · Paper or [Python 3.11+ worksheet](workload-profile.py) · No cluster required

## 1. Ask a measurable question · 5 minutes

An orders team reports that Kafka handled six million events with a 99th-percentile delivery time of 180 milliseconds. The service target is 200 milliseconds. During a one-minute promotion, customers still saw delays.

**Did the benchmark pass?** Before answering, decide which events belong in the measurement, when the clock starts and stops, and whether the target applies during the promotion.

Your deliverable is a test plan another engineer can repeat. Review [latency, throughput and backlog](004-latency-throughput-and-backlog.md) if these measurements are new to you. The figures below are synthetic exercise inputs. They do not describe the capacity of a real cluster.

## 2. Define the workload · 15 minutes

A **workload profile** describes the traffic arriving at a system. A **benchmark** runs a defined workload under recorded conditions so that results can be compared. Start with an explicit question.

> Can the proposed deployment accept 10,000 events per second, sustain a 60-second burst at 30,000, and return to baseline while meeting both latency targets in every measured phase?

### Work out the byte rate

Use one event per Kafka record. The following sizes describe the serialized value before compression. Keys, headers, protocol framing, replication and consumer traffic are outside this calculation.

| Value size | Share by event count | Events in each block of 100 | KiB per block |
|---|---:|---:|---:|
| 1 KiB | 80% | 80 | 80 |
| 4 KiB | 15% | 15 | 60 |
| 16 KiB | 5% | 5 | 80 |
| **Total** | **100%** | **100** | **220** |

The mean value is 220 ÷ 100 = **2.2 KiB**. At 10,000 events/s the payload rate is 22,000 KiB/s, or **21.48 MiB/s**. The burst reaches **64.45 MiB/s**. The largest 5% of events contribute 80 ÷ 220, about 36.4% of all value bytes. Replacing every event with a 1 KiB value would substantially understate the load.

### Set the schedule

| Phase | Duration | Scheduled events/s | Event count | Scored? |
|---|---:|---:|---:|---|
| Warm-up | 60 s | 10,000 | 600,000 | No |
| Steady | 300 s | 10,000 | 3,000,000 | Yes |
| Burst | 60 s | 30,000 | 1,800,000 | Yes |
| Recovery | 120 s | 10,000 | 1,200,000 | Yes |

The measured interval lasts 480 seconds. The average rate is 6,000,000 ÷ 480 = 12,500 events/s. Running at that constant average removes the promotion from the test. After recovery, stop scheduling new records and allow up to 60 seconds to reconcile outstanding IDs. Record outstanding events as failures if that deadline expires.

### Specify repeatable inputs

For the baseline, number records from zero across all four phases. Within each block of 100 use the first 80 positions for small values, the next 15 for medium and the last five for large. This fixed ordering deliberately creates short runs of similar sizes. Preserve that ordering across comparisons.

Use UTF-8 keys of the form `order-000000` through `order-099999`, cycling by event number modulo 100,000. Put a unique run and sequence ID in a header. Fill values with synthetic bytes from a documented generator, for example Python 3.12.16 using one `random.Random(49)` instance and one `randbytes(size)` call per record in sequence order. Prepare inputs outside the timed path. Record the generator version, seed and input checksum.

Random bytes compress poorly. For a compression study prepare a separate, versioned set of representative synthetic business records with realistic repetition. Compare codecs on the same input. Record events and bytes by partition because a large key space alone does not guarantee balanced load.

## 3. Measure and score the run · 20 minutes

### Place the clocks

Use one monotonic clock in a test harness with independent scheduling, producer callbacks and a consumer observer. Across hosts, never subtract values from unrelated monotonic clock origins. Use a common synchronized time base for cross-host intervals, bound its error and mark a threshold decision inconclusive if that uncertainty could change it. Assign every event to the phase of its **scheduled send**, even if it arrives during recovery.

| Timestamp | Capture point | What it reveals |
|---|---|---|
| T0 | Planned send time | Original demand |
| T1 | Immediately before calling the producer | Generator delay, T1 − T0 |
| T2 | Successful producer acknowledgement callback | Producer acknowledgement latency, T2 − T1 |
| T3 | Observer receives the matching event | Scheduled-to-receipt latency, T3 − T0 |

The observer measures visibility to that consumer. If the business target ends at a database commit, add a timestamp there. A producer callback and a consumer receipt are independent observations. Avoid assuming that their callbacks always arrive in a particular order.

Schedule arrivals independently of previous acknowledgements. Waiting for each reply can reduce offered load during a stall and hide the slowest periods, a problem called **coordinated omission**. Record late and skipped sends. Bound queues and stop if the generator cannot sustain the target safely. An overloaded generator makes the capacity result inconclusive.

### Declare acceptance rules before testing

For each measured phase, require p99 acknowledgement latency at most **50 ms** and p99 scheduled-to-receipt latency at most **200 ms**. Also require all scheduled IDs acknowledged and observed once, no terminal send errors, and no remaining backlog after the drain period. Report missing IDs, unexpected IDs and duplicate receipts separately. Equal totals can hide one missing ID paired with a duplicate. Report retries separately. For this exercise, invalidate a run with any skipped sends or generator p99 delay above 5 ms.

**Measured example.** The local lab used six brokers and a single controller on one host. Its scaled schedule differs from the three-broker design above. A smaller local trial reconciled all 6,600 IDs with zero producer retries. Generator p99 delay was 14.80 ms in steady traffic, 15.45 ms in the burst and 28.69 ms during recovery. Each exceeded the 5 ms limit. Mark the run invalid for capacity decisions. First check whether the load generator can meet its schedule on an isolated host. Keep the original run in the evidence when testing a lower rate.

**p99** here means the observation at rank ⌈0.99 × N⌉ after sorting N values from smallest to largest, starting at rank 1. Keep latency samples or compatible histograms. An average of several p99 values does not yield the combined p99.

### Check the synthetic observations

The worksheet uses just two distinct latency pairs per phase. Each pair below gives acknowledgement and scheduled-to-receipt milliseconds. The counts represent exact repeated observations. Actual measurements usually have many more distinct values.

| Phase | First pair | Count | Second pair | Count |
|---|---|---:|---|---:|
| Steady | 12 / 55 | 2,970,000 | 36 / 180 | 30,000 |
| Burst | 20 / 95 | 1,764,000 | 48 / 310 | 36,000 |
| Recovery | 14 / 65 | 1,194,000 | 30 / 160 | 6,000 |

Save [workload-profile.py](workload-profile.py) and run it locally.

```bash
python3 workload-profile.py
```

The output lists p99 acknowledgement first and p99 scheduled-to-receipt second.

```text
steady: 3000000 events | 21.48 MiB/s | p99 12/55 ms | PASS
burst: 1800000 events | 64.45 MiB/s | p99 48/310 ms | HOLD
recovery: 1200000 events | 21.48 MiB/s | p99 14/65 ms | PASS
pooled: 6000000 events | p99 36/180 ms | PASS (diagnostic only)
Phase decision: HOLD | failed latency limits: burst
```

**Check the burst by hand.** The p99 rank is 1,782,000. Only 1,764,000 events arrived in 95 ms. The requested rank falls among the 36,000 events that took 310 ms. Acknowledgements meet the limit, but scheduled-to-receipt latency exceeds its limit by 110 ms.

**Check the combined result.** Across all six million events the rank is 5,940,000. Exactly 5,934,000 observations are below 180 ms. The next 30,000 take 180 ms. Only 0.6% of all events take 310 ms, even though they represent 2% of burst traffic. The whole-run p99 hides the burst failure.

**Decision — HOLD.** The worksheet checks counts and the two latency limits only. It does not simulate Kafka, reconcile IDs, measure scheduling delay or establish recovery. Those checks remain open. One failed required phase already rules out a pass.

## 4. Design a fair comparison · 10 minutes

Use this proposed test environment as a starting point. Record actual values before running anything. The Chapter 016 single-node course lab cannot reproduce this topology.

| Control | Proposed baseline |
|---|---|
| Software | Kafka 4.1.2 brokers and Java clients. Record JVM, operating system and client build. |
| Topology | Three brokers, 12 partitions, replication factor 3, minimum ISR 2, all replicas in sync. Record controller placement, CPU, memory, disk and network limits. |
| Producer | One asynchronous producer, default partition selection for keyed records, `acks=all`, idempotence enabled, `linger.ms=5`, `batch.size=16384`, `compression.type=none`. |
| Consumer | One dedicated group with three consumers, four partitions each after assignment. Record fetch settings and processing work. |
| Transport | Same authenticated TLS listener, quotas and client placement in every run. |
| Repetition | Three measured runs per configuration. Alternate A then B, B then A, A then B. Record each run separately. |

With `acks=all`, all current in-sync replicas must acknowledge. Minimum ISR 2 is the minimum required ISR size for those writes. Changing durability settings changes the question being tested. Keep them fixed.

Before each run verify the isolated target, equivalent starting data, free space, stable assignments and healthy replication. Use a unique run ID. Check that warm-up traffic has settled before scoring. Abort on an unexpected production target, offline partitions, ISR loss or an agreed resource safety limit. Record the cause and exclude interrupted runs from capacity claims.

### Investigate the burst

1. Compare scheduled rate, actual submissions and generator delay. Check generator CPU before attributing delays to brokers.
2. Compare producer queue time, request latency and retries. Kafka’s `record-queue-time-avg` is an average for buffered batches. It cannot replace the event p99.
3. Inspect partition-level input, consumer lag and processing time. Compare with broker request queues, disk latency and network utilization over the same interval.
4. Test one hypothesis at a time. Timely acknowledgements and slow receipts suggest inspecting observer scheduling and consumer work. The two p99 values may describe different events, so subtracting them cannot isolate consumer latency.

## 5. Defend the result · 10 minutes

Submit the workload schedule, payload mix, configuration snapshot, run identifiers, phase results and remaining unknowns. Keep the synthetic worksheet output separate from any live measurements. After a live test, stop generators, reconcile outstanding events and release only the disposable resources assigned to the run. The offline worksheet creates no cluster resources.

**Example review note**

> The synthetic burst exceeded the 200 ms delivery target with a p99 of 310 ms. The aggregate p99 of 180 ms masks that failure. Before recommending capacity, we need measured generator delay, partition-level lag and delivery reconciliation from an isolated run.

**Knowledge check**

1. How many 16 KiB values occur in the measured phases? What share of the measured payload bytes do they contribute?
2. A burst event is scheduled one millisecond before recovery starts and arrives 310 ms later. Which phase owns it?
3. A second run enables compression and doubles the partition count. Can you attribute a throughput improvement to compression?
4. What is the first decision if the load generator silently drops scheduled work?

**Answers**

1. 300,000 events, about 36.4% of payload bytes.
2. Burst. Classifying by completion time would shift slow events into recovery.
3. No. Restore the original partition count and repeat with only the codec changed.
4. Mark the comparison inconclusive, preserve the shortfall and address the generator bottleneck before retesting.

## Primary references and validation

Linux checks compared 500 nearest-rank calculations with independently sorted samples and 100 payload totals with expanded size lists. Three latency boundaries and seven invalid inputs were checked. The worksheet uses synthetic inputs. The scaled Kafka trial above missed its scheduling target, so it did not establish capacity.

- [Apache Kafka 4.1 · Producer settings and batching](https://kafka.apache.org/41/configuration/producer-configs/)
- [Apache Kafka 4.1 · Producer, consumer and broker metrics](https://kafka.apache.org/41/operations/monitoring/)
- [Apache Kafka 4.1 · Minimum in-sync replicas](https://kafka.apache.org/41/configuration/topic-configs/)
- [HdrHistogram · Expected sampling intervals and coordinated omission](https://hdrhistogram.github.io/HdrHistogram/JavaDoc/org/HdrHistogram/Histogram.html)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 050, Producer batching and compression](050-producer-batching-and-compression.md)
