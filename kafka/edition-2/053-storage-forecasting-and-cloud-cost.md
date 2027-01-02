# Chapter 053 — Storage forecasting and cloud cost

[Previous · 052](052-broker-cpu-jvm-network-and-disk.md) · [Master contents](MASTER-TOC.md#part-09) · Part 09 · Performance, capacity and cost

**60 minutes** · Paper or [Python 3.11+ calculator](storage-forecast.py) · No cloud account required

## 1. Define the decision · 5 minutes

The orders team needs seven days of replay history. Finance wants a monthly estimate. Operations wants to rebuild the largest broker’s lost replicas on an empty replacement within four hours of starting the copy.

**Can the same design meet the replay, disk and recovery requirements?**

Prepare a per-broker volume size, a recovery traffic estimate and an itemized monthly subtotal. All workloads, allowances and prices here are fictional. This is a self-managed cluster with local replicated logs, no tiered storage and no log compaction.

## 2. Forecast retained bytes · 15 minutes

A **logical byte** in this worksheet counts once before replication. Measure stored log growth across partition leaders after compression, including record framing. For a topic that is already deleting old segments, the net change in occupied disk can be near zero even while new data arrives. Use appended bytes over representative intervals and reconcile with measured segment sizes. Avoid counting follower copies twice.

| Input | Exercise value | Replace in a real forecast with |
|---|---:|---|
| Daily log additions before replication | 1,024 GiB | Representative daily volumes and the busiest rolling retention window |
| Retention | 7 days | Approved replay requirement and effective topic settings |
| Replication factor | 3 | Actual replica assignments per topic |
| Brokers | 6 | Active data brokers, excluding dedicated controllers |
| Largest broker relative to average | 1.20× | Measured replica bytes by broker, including followers |
| Additional occupied space | 10% | Measured indexes, segment cleanup delay and operational overhead |
| Free space target | 25% | Approved minimum free capacity at the modeled peak |
| Volume increment | 100 GiB | Available volume sizes and limits |

One GiB is 1,024 MiB. One TiB is 1,024 GiB. Confirm the billing unit before converting a provider quote. Use [Chapter 050](050-producer-batching-and-compression.md) to distinguish the producer’s traffic from bytes actually stored.

### Calculate the largest broker

1. One retained copy requires 1,024 × 7 = **7,168 GiB**.
2. Three copies require 7,168 × 3 = **21,504 GiB** across the cluster.
3. The average broker holds 21,504 ÷ 6 = 3,584 GiB. The largest is estimated at 3,584 × 1.20 = **4,300.80 GiB** of log data.
4. Add occupied overhead. The estimate becomes 4,300.80 × 1.10 = 4,730.88 GiB.
5. Only 75% of a volume may be occupied. Divide 4,730.88 by 0.75 to get 6,307.84 GiB. Round up to **6,400 GiB per broker** for steady operation.

Why divide? Adding 25% to occupied space leaves only 20% of the resulting volume free. The free-space target uses provisioned capacity as its denominator.

The calculator caps the largest broker’s log estimate at one full logical copy because a broker cannot hold two assigned replicas of the same partition. It assumes one volume per broker. With multiple log directories, check the busiest volume separately.

### Verify the replay assumption

Kafka removes eligible segments under the delete policy. A configured `retention.bytes` applies per partition and can shorten history on a busy partition. Time-based cleanup can also leave segments on disk beyond the nominal interval. Check the earliest readable timestamps across partitions and measure cleanup behavior. A seven-day disk estimate alone cannot certify seven days of replay.

## 3. Model a replacement broker · 20 minutes

The old disk is unavailable. A replacement takes the missing replicas while the remaining brokers serve clients. This exercise restores the original six-broker layout. Redistributing all replicas permanently across five survivors requires a separate placement and capacity calculation.

| Recovery input | Value |
|---|---:|
| Initial replica log to copy | 4,300.80 GiB |
| Gross replica data received by replacement | 160 MiB/s |
| New data arriving for those replicas | 8 MiB/s |
| Net catch-up rate | 152 MiB/s |

The gross rate includes new data. The 8 MiB/s estimate is for the lost replica set during recovery, measured separately from the daily cluster average. Assume constant rates and no credit for expiring segments during the copy.

- **Copy time** = 4,300.80 × 1,024 ÷ (160 − 8) ≈ 28,974 seconds, or **8.05 hours**.
- **Total incoming replica data** = gross rate × unrounded seconds ÷ 1,024 ≈ **4,527.16 GiB**.
- **Peak provisioned size** = 4,527.16 × 1.10 ÷ 0.75 ≈ 6,640 GiB, rounded up to **6,700 GiB per broker** for identical volumes.

The size above covers the replacement through catch-up only. For each surviving volume add its own new writes during that time and any other simultaneous growth. For example, a survivor starting at 4,300.80 GiB and adding 12 MiB/s for 28,974 seconds reaches about 4,640.34 GiB before overhead. With the same overhead and reserve it needs a 6,900 GiB volume. A uniform 6,700 GiB layout would fail that separate scenario. Verify all volumes before approval.

The replacement receives about 226.36 GiB beyond the original snapshot because writes continue. This traffic estimate excludes protocol overhead, retransmissions and unrelated replication. The source brokers collectively transmit the replica data that the replacement receives. Check both ends of the path.

If the copy rate is at or below the incoming rate, the backlog cannot shrink under this model. With four hours available, the required gross rate is 8 + (4,300.80 × 1,024 ÷ 14,400) ≈ 313.8347 MiB/s, rounded up to **313.84 MiB/s**. That is a mathematical minimum under the assumptions. Provisioning, startup, leader changes and final health checks need separate time.

### Run the calculator

Save [storage-forecast.py](storage-forecast.py) locally. The first command uses the baseline assumptions.

```bash
python3 storage-forecast.py
```

```text
Replicated log: 21504 GiB | largest broker: 4300.80 GiB
Steady volume: 6400 GiB | rebuild volume: 6700 GiB per broker
Rebuild: 8.05 h | incoming replica data: 4527.16 GiB
Four-hour copy target: HOLD
Monthly subtotal: USD 5,436.00
```

The calculator reports HOLD because the copy exceeds four hours. Test these alternatives one at a time.

```bash
python3 storage-forecast.py --copy 320
python3 storage-forecast.py --days 14
python3 storage-forecast.py --daily 1280 --growth 10
```

| Scenario | Peak volume per broker | Copy time | Monthly subtotal |
|---|---:|---:|---:|
| Baseline | 6,700 GiB | 8.05 h | $5,436 |
| 320 MiB/s gross copy | 6,500 GiB | 3.92 h | $5,340 |
| 14 days of retention | 13,300 GiB | 16.10 h | $8,604 |
| 25% more daily data and recovery arrivals | 8,500 GiB | 10.19 h | $6,300 |

The faster copy apparently saves $96 per month because less new data accumulates during recovery. The model rounds each scenario to a newly sized volume and assumes the same storage price. An existing volume may not support shrinking. Faster throughput may cost extra, and a 3.92-hour estimate leaves less than five minutes of margin.

**Fault exercise.** Run `python3 storage-forecast.py --copy 8`. Expect an input error because the copy cannot close the gap. Try `--reserve 100` and explain why no finite volume satisfies that request.

## 4. Price the design · 10 minutes

The sample rate card assumes 30 days, six identical brokers and full-month provisioned storage. It includes one fictional metered transfer category. No vendor prices are embedded.

| Item | Calculation | Monthly USD |
|---|---|---:|
| Broker compute | 6 × 720 hours × $0.50 per broker-hour | $2,160 |
| Provisioned volumes | 6 × 6,700 GiB × $0.08 per GiB-month | $3,216 |
| Metered client transfer | 6,000 GiB × $0.01 per GiB | $60 |
| **Modeled subtotal** | | **$5,436** |

**What is missing?** Price dedicated controllers, extra throughput and IOPS, snapshots, cross-zone paths, recovery traffic, observability, support and any temporary overlap with replacement resources. The calculator keeps the client transfer quantity fixed across scenarios. Update it if consumer traffic changes.

For a recovery event, map the actual source and destination zones to the relevant billing rules. If all 4,527.16 GiB were charged once at a hypothetical $0.01/GiB, the incremental cost would be $45.27 per event. Keep this separate from the recurring subtotal. A provider may include some replication paths in the service price. Check the service, region, billing units and chargeable direction before adding a line item.

For Amazon EBS gp3, price the provisioned capacity and any IOPS or throughput above the included baseline. For the [Amazon MSK Provisioned estimate](https://aws.amazon.com/msk/pricing/), enter $0 for replication traffic within the cluster. This covers broker-to-broker copies and exchanges between brokers and metadata nodes. Leave the hypothetical $45.27 out of this line item. Check client paths and cross-cluster replication separately. Compare a managed service against its own rate card to avoid charging twice for bundled resources.

## 5. Defend the recommendation · 10 minutes

**Recommendation.** Hold the baseline design against the four-hour copy objective. Budget for the 6,700 GiB layout provisionally. Test whether a faster replacement can sustain well above the minimum required rate under peak application traffic before revising volume sizes or committing to a higher storage tier.

Use a disposable environment and an approved recovery exercise. Check source read throughput, replacement write throughput, network limits, in-sync replica membership and client tail latency using [Chapter 052](052-broker-cpu-jvm-network-and-disk.md). Record the actual bytes transferred and time until all affected replicas are healthy. A configured throttle limits selected replication traffic over quota windows. Short bursts can exceed the configured rate. Measure achieved throughput.

Stop increasing recovery traffic if client limits are breached or additional replicas fall out of sync. Restore the previously approved transfer limits through the change owner, continue monitoring the degraded cluster and escalate if the recovery objective is at risk. Avoid shortening retention or weakening durability to make the estimate fit.

### Knowledge check

1. Why should you avoid multiplying an all-replica disk total by three again?
2. Would six 6,400 GiB disks preserve the 25% reserve on the modeled replacement?
3. What is the maximum extra monthly performance charge that leaves the faster scenario at cost parity with the baseline, assuming all other costs stay fixed?

**Answers**

1. The total already includes the follower copies. Multiplying again overstates the required space.
2. No. The replacement needs about 4,980 GiB including overhead. The 75% occupancy budget is only 4,800 GiB. The data fits physically but violates the free-space target.
3. $96 across the cluster, or $16 per broker if split equally. This compares estimated recurring costs only.

**Deliverable.** Submit the rate card, largest-broker calculation, copy-time decision and the three measurements most likely to change your recommendation. The calculator allocates no cloud resources.

## Primary references and validation

The course uses Apache Kafka 4.1.2. Linux checks covered 432 sizing combinations and 11 invalid inputs. Prices are illustrative. In a two-partition lab, six replica log segments totaled 10,530 bytes. Their individual file lengths matched the JMX log sizes. This narrow check omits filesystem overhead, remote copies and provider billing.

- [Kafka 4.1 · Topic retention and cleanup settings](https://kafka.apache.org/41/configuration/topic-configs/)
- [Kafka 4.1 · Replica reassignment and throttling](https://kafka.apache.org/41/operations/basic-kafka-operations/)
- [Amazon EBS · Provisioned storage and performance pricing](https://aws.amazon.com/ebs/pricing/)
- [Amazon MSK · Service-specific transfer pricing](https://aws.amazon.com/msk/pricing/)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 054, Defend a capacity recommendation](054-defend-a-capacity-recommendation.md)
