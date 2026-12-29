# Chapter 054 — Defend a capacity recommendation

[Previous · 053](053-storage-forecasting-and-cloud-cost.md) · [Master contents](MASTER-TOC.md#part-09) · Part 09 · Performance, capacity and cost

**60 minutes** · Capstone · [Synthetic trial data](capacity-trials.csv) · [Optional Python 3.11+ reviewer](capacity-review.py)

## 1. Read the proposal · 8 minutes

A retailer expects 30,000 order events per second during a promotion. The Kafka team proposes six brokers with 6,700 GiB each. The healthy cluster has met the latency targets in three trials. Finance asks whether the same design can serve the promotion after losing a broker and while rebuilding its replicas.

**Would you approve the rollout, limit it or hold it?** Submit a one-page recommendation with a failure scenario, a cost estimate, a reason to reconsider your decision and an owner for the next test.

The exercise uses synthetic observations for Kafka 4.1.2. All figures are for an isolated lab. No broker shutdown or production load generation is required.

| Requirement | Acceptance rule for this exercise |
|---|---|
| Demand | Schedule 30,000 events/s for 60 seconds in every trial |
| Latency | Producer acknowledgement p99 ≤ 50 ms and scheduled-to-receipt p99 ≤ 200 ms |
| Recovery after traffic burst | Clear unfinished work within 120 seconds while 10,000 events/s continue |
| Delivery | Zero missing and duplicate IDs after reconciliation |
| Replication | No offline partitions. Minimum observed ISR of three when healthy and at least two during failure and rebuild |
| Replica copy | Finish within four hours from copy start while protecting client traffic |
| Repetition | Every trial must meet its applicable limits. A final sign-off also requires a timed full rebuild and verified return to healthy replication. |

Use the [benchmark design](049-workload-profiles-and-benchmark-design.md) to define latency and [consumer recovery model](051-consumer-fetch-tuning-and-parallelism.md) to distinguish application backlog from replica backlog. They have different deadlines.

## 2. Construct the failure scenario · 12 minutes

Assume 12 partitions, replication factor three, `min.insync.replicas=2`, `acks=all`, three failure zones and one replica of each partition per zone. Dedicated controllers remain healthy. The test removes one broker from service and later brings up an empty replacement. The failure scenario covers one broker only.

| Phase | Brokers serving client traffic | Replica activity |
|---|---:|---|
| healthy | 6 | All assigned replicas in sync |
| degraded | 5 | One broker absent, leadership already restored |
| moderate | 5 | Replacement fetching lost replicas under a moderate copy limit |
| fast | 5 | Same replacement scenario with a higher copy limit |

The replacement takes no client leadership during the sampled windows. The two rebuild modes are separate trials starting from equivalent data. Keep the [producer configuration](050-producer-batching-and-compression.md), input sequence, partition layout and consumer assignment fixed. Assume no skipped sends, fresh trial IDs and an independent observer.

**Calculate before reading the answer key.**

1. How many events must each trial schedule? What happens to average leader ingress per serving broker if the load is evenly redistributed?
2. With 12 equal-rate partitions, how many events/s could a broker owning three leaders receive? Why is an average across five brokers inadequate?
3. A partition falls from three in-sync replicas to two. Can it still accept an all-acknowledgement write? What happens if one more replica leaves its ISR?

A healthy five-broker sample after leadership recovery cannot establish how long the election took or how many requests were retried during the transition. Record this limitation in the decision.

## 3. Score the evidence · 15 minutes

Open the [CSV](capacity-trials.csv). Each row summarizes one burst and its subsequent application drain. Times in the two latency columns are per-trial p99 values in milliseconds. The ISR column is the smallest observed in-sync replica count for any test partition. The offline column is the maximum number of offline test partitions observed. A blank copy rate means no replacement copy was running.

| Phase | Ack p99 in trials 1–3 (ms) | Receipt p99 (ms) | Drain time (s) | Gross copy rate (MiB/s) |
|---|---|---|---|---|
| healthy | 37 / 39 / 38 | 162 / 169 / 165 | 17 / 19 / 18 | — |
| degraded | 46 / 49 / 47 | 190 / 198 / 194 | 36 / 42 / 39 | — |
| moderate | 47 / 49 / 48 | 192 / 196 / 195 | 46 / 49 / 48 | 300 / 296 / 304 |
| fast | 49 / 57 / 50 | 197 / 216 / 199 | 58 / 66 / 61 | 320 / 318 / 322 |

### A. Rebuild the largest broker

Carry forward the [Chapter 053 forecast](053-storage-forecasting-and-cloud-cost.md). The initial replica log is 4,300.8 GiB. New writes to that replica set average 8 MiB/s. Assume no expiry credit. The gross copy rates are synthetic observations from the burst windows. The following projections assume each rate persists throughout the rebuild.

**Projected hours** = (4,300.8 × 1,024) ÷ (gross MiB/s − 8) ÷ 3,600.

Calculate the slowest moderate and fast cases. Compare each with the four-hour deadline before rounding. Identify the smallest gross rate that can meet it. Use achieved rates over representative intervals. A configured quota can allow short bursts and cannot establish sustained copy throughput.

### B. Run the reviewer

Save [capacity-review.py](capacity-review.py) and [capacity-trials.csv](capacity-trials.csv) together. Run the script from their directory.

```bash
python3 capacity-review.py
```

Expected output follows.

```text
healthy sample checks met
degraded sample checks met
moderate HOLD | T1 copy (4.19 h projected) | T2 copy (4.25 h projected) | T3 copy (4.13 h projected)
fast HOLD | T2 ack_ms, delivery_ms (3.95 h projected)
```

The script checks all 12 trial summaries and lists failed checks. It checks the scheduled total only. Verify the 60-second duration, arrival spacing, skipped sends and generator delay independently. Under the Chapter 049 workload rules, any skipped send or a phase with generator p99 above 5 ms invalidates the trial for capacity decisions, even if every row in the summary passes. For example, 15,000 events/s for 120 seconds gives the same count and fails the workload requirement. The projected time beside a failure gives context. A time below four hours can appear beside a latency failure. A normal program exit means the review completed. It does not approve the deployment.

**Fault exercise.** In a disposable copy, change only fast trial 2 from 57 to 50 ms for acknowledgement. The receipt failure should remain. Change its receipt value from 216 to 200 ms. The fast sample now meets the numerical checks. Explain why the full rebuild remains unverified. Restore the original data before submitting your recommendation.

## 4. Compare options and cost · 10 minutes

Use the fictional 30-day rate card below. Assume six provisioned brokers throughout the month. A failed instance does not create an assumed billing discount.

| Item | Calculation | Monthly USD |
|---|---|---:|
| Compute | 6 × 720 hours × $0.50 | $2,160 |
| Storage | 6 × 6,700 GiB × $0.08 | $3,216 |
| Client transfer | 6,000 GiB × $0.01 | $60 |
| **Subtotal** | | **$5,436** |

A storage team offers a performance upgrade at an illustrative $24 per broker per month. The new subtotal would be $5,580. Controller costs, backup, support and any metered rebuild traffic are still outside this estimate. The two copy modes above use the existing infrastructure. Neither measures the upgrade.

Before paying for extra throughput, inspect source read latency, replacement write latency, network limits, follower progress and client request queues over aligned windows. Use [Chapter 052](052-broker-cpu-jvm-network-and-disk.md) to identify the resource that constrains the workload. Extra disk throughput may have little effect if the shared network link is saturated.

**Decision task.** Decide whether the current configuration qualifies. Specify what result would justify the extra $144 per month. State whether a lower promotion traffic limit has actually been tested.

## 5. Compare your decision with the worked review · 10 minutes

### Demand and failure margin

Each burst schedules 1,800,000 events. Mean leader ingress rises from 5,000 to 6,000 events/s per serving broker, an increase of 20%. With equal partition rates, each leader handles 2,500 events/s. At least one of five brokers must own three or more of the 12 leaders. Three leaders imply 7,500 events/s, 50% above the healthy two-leader average. Check actual bytes and rates by leader because keys and payload sizes can skew this further.

With two replicas in sync, both must acknowledge a successful `acks=all` write. Losing one more leaves the partition below the required minimum, so those writes cannot succeed. Track `AtMinIsrPartitionCount` and `UnderMinIsrPartitionCount` separately. A partition at the minimum has no remaining ISR margin.

### Timing and uncertainty

- **Degraded.** The highest reported acknowledgement and receipt p99 values are 49 and 198 ms. They pass with only 1 and 2 ms of margin. The 42-second maximum drain time meets the recovery target.
- **Moderate.** At 296 MiB/s the net rate is 288 MiB/s. The projected copy takes about 4.25 hours. Even the fastest moderate trial misses four hours.
- **Fast.** At 318 MiB/s the net rate is 310 MiB/s. The projected copy takes about 3.95 hours. Trial 2 exceeds the acknowledgement target by 7 ms and the receipt target by 16 ms.
- **Threshold.** The required gross rate is about 313.835 MiB/s. Round up to 314 MiB/s for a whole-number rate. A one-minute sample provides little evidence that this rate can be sustained for hours.

Averaging the fast receipt percentiles would obscure the requirement to pass every trial. The three summaries cannot reconstruct a combined p99 or quantify failure probability.

### Example recommendation

> **Hold the 30,000 events/s rollout.** The healthy and degraded samples met the limits. The moderate rebuild missed the copy deadline, and the faster rebuild breached both latency targets once. Retain the six-broker, 6,700 GiB design as the test baseline at an illustrative $5,436 per month. No lower traffic ceiling has been validated.
>
> The Kafka owner will repeat the failure transition and time a complete rebuild under the agreed workload. The storage and network owners will compare resource limits against client latency. Approve an upgrade only if controlled runs isolate its benefit, all acceptance criteria pass and Finance accepts the revised estimate.

**Safety and rollback.** In an authorized isolated drill, stop increasing load on any offline partition, ISR below two, missing telemetry or client limit breach. Restore the last approved test load and copy controls. Keep the recovery owner engaged until assignments, full ISR and delivery are verified. Preserve event IDs and record any unresolved retries. Leave durability settings unchanged.

## 6. Score the capstone · 5 minutes

Award one point for each demonstrated item.

| Area | First point | Second point |
|---|---|---|
| Demand | Computes the scheduled events | Explains the three-leader load |
| Resilience | Distinguishes at-minimum from below-minimum ISR | Identifies the election evidence gap |
| Recovery | Computes the net copy rate | Separates projected hours from measured completion |
| Cost | Reconciles the monthly subtotal | Gives a reason to test or decline the upgrade |
| Decision | Identifies both rebuild failures | Assigns the next test and defines stop conditions |

Pass with **8/10 and no unresolved unsafe action**. Rework any recommendation that ignores a failed trial, weakens durability or claims a timed recovery from a short sample. The offline exercise creates no cloud or cluster resources.

## Primary references and validation

Linux tests covered 486 combinations of latency, drain, ISR and copy rate, plus missing and duplicate trials. The data is fictional. A small Kafka lab stopped broker 12 and started the same broker ID on an empty directory. Its 26 application partitions returned to full ISR. The lab did not reproduce the target traffic, copy volume or service continuity requirements. Keep the capacity decision on hold.

- [Kafka 4.1.2 · Minimum ISR](https://github.com/apache/kafka/blob/4.1.2/core/src/main/scala/kafka/cluster/Partition.scala)
- [Kafka 4.1 · Minimum ISR and producer acknowledgements](https://kafka.apache.org/41/configuration/topic-configs/)
- [Kafka 4.1 · Replication health metrics](https://kafka.apache.org/41/operations/monitoring/)
- [Kafka 4.1 · Replication throttles and verification](https://kafka.apache.org/41/operations/basic-kafka-operations/)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 055, JMX, Prometheus and metric collection](055-jmx-prometheus-and-metric-collection.md)
