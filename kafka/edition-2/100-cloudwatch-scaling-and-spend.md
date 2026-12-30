# Chapter 100 — CloudWatch, scaling and spend

[Previous · 099](099-provisioning-and-configuration.md) · [Master contents](MASTER-TOC.md#part-17) · Part 17 · AWS and Amazon MSK

**60 minutes** · Professional · [Offline Python 3.11+ lab](msk-spend.py) · No credentials or AWS charges

## 1. Triage a traffic spike · 5 minutes

The orders team is testing Chapter 099's three Standard brokers across three Availability Zones. At 10:05 UTC a historical replay begins. The dashboard team reports slower orders. Someone proposes doubling the broker count. The cluster's average CPU is only 47.3%.

Your job is to identify what changed, choose a reversible first response and estimate the monthly impact of three proposed capacity changes. All measurements and prices in this exercise are synthetic.

## 2. Build the CloudWatch view · 15 minutes

A **dimension** identifies which resource a metric describes. A **statistic** summarizes observations during a period. Select the correct AWS account, Region and cluster in the `AWS/Kafka` namespace. Use the same UTC boundaries and period for the compared series. Start with one-minute averages for rates and CPU. Inspect the surrounding trend and maxima before treating one period as sustained load.

| Question | CloudWatch metrics | How to read them |
|---|---|---|
| Are producers sending more data? | `BytesInPerSec` | Sum the aligned per-broker average client rates once. |
| Are clients reading more? | `BytesOutPerSec` | Compare the corresponding outbound rates with client fetch activity. |
| Which broker is busiest? | `CpuUser` and `CpuSystem` | Add the two percentages for the same broker and period before comparing brokers. |
| Is data-log storage filling up? | `KafkaDataLogsDiskUsed` | Follow the highest broker percentage and growth rate over time. |
| Is replication healthy? | `UnderReplicatedPartitions`, `OfflinePartitionsCount` | Investigate nonzero readings and missing telemetry before adding disruption. |
| Is the dashboard falling behind? | `SumOffsetLag` | Select cluster, consumer group and topic. Compare the dashboard and replay groups separately. |

Use the cluster name and broker ID for CPU, data-log disk use and under-replicated partitions. Query `OfflinePartitionsCount` once at cluster scope. Require every expected broker in the same period before computing the mean. Use one dimension set per calculation. Combining broker totals with their topic breakdowns counts the same traffic twice. Client byte rates and replication traffic are separate measurements. To convert bytes per second to MiB/s, divide by 1,048,576. To estimate a volume, multiply each average rate by its duration and add the resulting bytes.

When using `GetMetricData`, match results by query ID and pair each value with its timestamp. Preserve fractional values. For example, 65.125% user CPU plus 9.25% system CPU gives 74.375%. For this one-minute exercise, hold the comparison until each requested series has one complete reading for the same minute. Investigate missing points and retrieve remaining pages when available.

A missing lag point is unknown. MSK emits consumer lag only for groups in `STABLE` or `EMPTY` state. Even then, check for a committed offset and inspect the exact group name. A colon can prevent emission, and CloudWatch drops lag metrics for non-ASCII group names. Verify that the expected series exists before drawing a conclusion. Offset lag alone does not tell you how old the dashboard data is.

## 3. Locate the bottleneck · 15 minutes

Compare the minute beginning at 10:00 UTC with the minute beginning at 10:10 UTC. Each arrow points from the earlier average to the later average.

| Broker | Client in, MiB/s | Client out, MiB/s | User CPU | System CPU | Disk used |
|---|---:|---:|---:|---:|---:|
| 1 | 1 → 1 | 1 → 1 | 30% → 31% | 6% → 6% | 55% → 55% |
| 2 | 1 → 1 | 1 → 5 | 29% → 65% | 6% → 9% | 56% → 56% |
| 3 | 0.5 → 0.5 | 0.5 → 0.5 | 25% → 26% | 5% → 5% | 54% → 54% |

**Calculate first.** Inbound traffic remains 2.5 MiB/s. Outbound traffic increases from 2.5 to 6.5 MiB/s, a 160% increase. Broker 2 accounts for the entire 4 MiB/s difference. Its CPU rises from 35% to 74%. The new mean is (37 + 74 + 31) ÷ 3 = 47.3%.

AWS recommends keeping Standard broker CPU User plus CPU System below 60% to preserve operating headroom. Broker 2 warrants investigation even though the average looks comfortable. A one-minute measurement cannot establish a permanent sizing problem.

**Collect independent evidence.** In this scenario the replay group is fetching older records from partitions led by broker 2. The dashboard group's lag rises from 120 to 4,800 offset positions while the replay group's lag falls. Replication indicators stay healthy. These observations support a competing-read hypothesis. Check consumer processing time and sink latency as alternative explanations.

With the replay owner's approval, lower the replay application's fetch rate using its existing rate limiter. Preserve its offsets and verify that the slower replay will still finish within the available history. If the recovery deadline is at risk, escalate the tradeoff before slowing it further.

For the next comparable observation window, suppose broker 2 falls to 43% CPU, total outbound traffic settles at 3 MiB/s and dashboard lag falls to 300. This strengthens the hypothesis. Keep watching until downstream freshness meets the service objective. Record the actual replay completion time and repeat the comparison under representative peak traffic.

## 4. Price the alternatives · 15 minutes

Save [msk-spend.py](msk-spend.py) and run it from its directory.

```bash
python3 msk-spend.py
```

Expected output

```text
PASS 8 results and 10 invalid inputs
before: in=2.5 out=2.5 mean=33.7% busiest=1 cpu=36%
during: in=2.5 out=6.5 mean=47.3% busiest=2 cpu=74%
current: USD 642.00
larger: USD 966.00
more: USD 1284.00
storage: USD 672.00
halfway: USD 657.00
```

The script uses fictional USD rates to isolate the cost drivers. Assume a 30-day month with 720 hours, constant capacity, $0.20 per current broker-hour, $0.35 per larger broker-hour and $0.10 per provisioned GB-month. The storage input here is a billing quantity. Reconcile the quote's units with Chapter 099's GiB sizing before using real prices.

| Option | Broker cost | Storage cost | Monthly subtotal | Change |
|---|---:|---:|---:|---:|
| Three current brokers, 700 GB each | $432 | $210 | $642 | $0 |
| Three larger brokers, 700 GB each | $756 | $210 | $966 | +$324 |
| Six current brokers, 700 GB each | $864 | $420 | $1,284 | +$642 |
| Three current brokers, 800 GB each | $432 | $240 | $672 | +$30 |

For the current option, multiply 3 × 720 × $0.20 for compute and 3 × 700 × $0.10 for storage. If a Standard cluster's provisioned storage changes mid-month, weight the quantities by hours in effect. Use total provisioned GB-hours divided by total hours in that month. Do not substitute the observed disk utilization percentage into the storage bill.

**Challenge.** Increase each of three brokers from 700 to 800 billing GB exactly halfway through the month. The worksheet’s `monthly_cost` takes (hours, billing GB per broker) pairs and requires coverage of the entire month. For the example use `[(360, 700), (360, 800)]`. The average is 750 GB per broker. Storage becomes $225, so the subtotal is $657. A full month at 800 GB costs $672.

These subtotals exclude additional provisioned throughput, applicable data transfer, telemetry, logs, client compute and other services. For an actual forecast, use the Region's current rates, expected traffic paths, account discounts and the real billing period. A rise in outbound bytes can affect transfer charges depending on the route. The byte metric alone cannot determine the bill.

**Do two independent checks before expanding.** First, a CloudWatch response can include a continuation token even when the returned rows look complete. Collect the remaining pages and reconcile the requested IDs and timestamps. The one-page lab stops on a token. Second, refresh the cluster ARN, state, current broker count and version token. For this three-zone design, reject a missing or inconsistent baseline before evaluating the target total.

## 5. Choose the next action · 10 minutes

| Evidence | Candidate response | Verify before proceeding |
|---|---|---|
| A replay temporarily concentrates reads | Schedule or rate-limit the replay | Dashboard freshness and recovery deadline both hold |
| One broker stays hot | Review partition leaders, key distribution and client fetch patterns | A proposed move would reduce load without creating a new hotspot |
| CPU remains elevated across brokers | Benchmark a larger broker or additional brokers | Test the workload during maintenance and account for redistribution |
| Disk usage trends toward the reserve | Review retention obligations, growth and storage expansion | Capacity arrives before exhaustion and fits the budget |

For this three-zone cluster, six brokers is a possible expansion target. The target is the new total and must be a multiple of the zone count. Plan reassignment of existing partitions and budget for the extra replication load. Check actual placement afterward. Adding brokers alone cannot establish that the hot leader moved. One hot partition still has one leader at a time. Storage auto scaling expands disk capacity subject to its policy and timing limits. It does not add broker CPU. AWS permits at most one automatic storage increase per six hours. That is the minimum spacing. Optimization after a storage increase can take more than 24 hours, depending on storage size and utilization. Check the cluster’s actual readiness before planning a second increase. Size the first increase for peak growth through the expected cooldown and include time to respond if the projection changes. Storage does not shrink again when utilization falls.

**Decision record.** Keep the three-broker configuration for the next controlled test. The replay owner will cap historical fetch traffic and measure completion time. The platform team will compare per-broker CPU, client throughput, replica health and dashboard freshness. If both workloads cannot meet their objectives together, benchmark the larger and wider configurations before committing extra spend.

**Exit check.** Explain why the least expensive capacity change fails to address the evidence, calculate the incremental cost of six brokers and name a measurement that could overturn the replay hypothesis.

**Lab observation.** The test supplied 15 CloudWatch series in reverse order. Looking up the series by query ID recovered a 74% peak on broker 2 and a 47.3% mean. Missing, duplicate, partial and misaligned readings each invalidated the comparison. A simulated expansion requested six brokers in total and rejected targets of four and five across three zones. The $657 subtotal uses the worksheet’s fictional rates.

### Primary references

- [AWS — Standard broker CloudWatch metrics and dimensions](https://docs.aws.amazon.com/msk/latest/developerguide/metrics-details.html)
- [AWS — Consumer lag visibility](https://docs.aws.amazon.com/msk/latest/developerguide/consumer-lag.html)
- [AWS — Standard broker CPU and scaling guidance](https://docs.aws.amazon.com/msk/latest/developerguide/bestpractices.html)
- [AWS — Broker count expansion](https://docs.aws.amazon.com/msk/latest/developerguide/msk-update-broker-count.html) · [Storage cooldown](https://docs.aws.amazon.com/msk/latest/developerguide/msk-update-storage.html) · [Storage auto scaling](https://docs.aws.amazon.com/msk/latest/developerguide/msk-autoexpand.html)
- [AWS — CloudWatch result status, timestamps and numeric values](https://docs.aws.amazon.com/AmazonCloudWatch/latest/APIReference/API_MetricDataResult.html)
- [AWS — Amazon MSK pricing and billing examples](https://aws.amazon.com/msk/pricing/)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 101, Maintenance and regional recovery](101-maintenance-and-regional-recovery.md)
