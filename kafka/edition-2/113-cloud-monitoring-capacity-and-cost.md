# Chapter 113 — Cloud Monitoring, capacity and cost

[Previous · 112](112-managed-provisioning-and-client-compatibility.md) · [Master contents](MASTER-TOC.md#part-19) · Part 19 · Google Cloud and managed Kafka

**60 minutes** · Professional · [Python 3.11+ offline calculator](gcp-capacity.py) · No cloud resources required

## 1. Triage the request · 5 minutes

The orders team is benchmarking the six-vCPU, 24 GiB cluster from Chapter 112. Three brokers have two vCPUs each. When a historical replay starts, the dashboard falls behind. An engineer proposes nine vCPUs and 36 GiB of memory. The request exceeds the project's available regional CPU quota.

Does the quota explain why orders were late before anyone tried to resize? Investigate two questions separately. What constrained the running workload? What prevents the proposed change?

The measurements, project quota and hourly price in this exercise are fictional. The metric types and compute conversion factors follow the Google Cloud references below.

## 2. Build a comparable view · 15 minutes

In Cloud Monitoring's Metrics Explorer, select the correct project, location and cluster. Use complete, aligned one-minute intervals in UTC. Keep the broker index until you understand the distribution. The metric names below omit the common `managedkafka.googleapis.com/` prefix.

| Metric | Scope and interpretation | How to use it |
|---|---|---|
| `byte_in_count` and `byte_out_count` | Topic byte changes over an interval, split by broker | Select orders. Divide interval bytes by duration for bytes per second. |
| `cpu/core_usage_time` | Broker CPU time consumed during the interval in vCPU-seconds | Divide by elapsed seconds to obtain average cores used. |
| `cpu/limit` | Broker CPU capacity in vCPUs | Use the matching broker's limit to calculate utilization. |
| `broker/under_replicated_partitions` | Partitions with replicas outside the ISR | Investigate persistent replication deficits before adding disruption. |
| `offset_lag` | Consumer group progress by topic partition | Compare dashboard and replay groups separately with application freshness. |

A **delta** reports the change over its interval. A **gauge** reports a level at a point in time. For raw byte deltas use a rate alignment, or divide the delta by its actual interval once. If the chart already shows bytes per second, dividing by 60 again understates throughput by a factor of 60.

Use the topic series for orders or the cluster byte series for all topics. Adding them together counts the same traffic twice. Check the descriptor's sampling and visibility delay before treating the newest blank point as a failure. For topic bytes and broker CPU, samples arrive every 60 seconds and can take up to another 120 seconds to appear. These series alone cannot detect a 30-second freshness breach in time. Use an independent application timer. An incomplete interval stays unknown.

**Check the resource type before paging.** Use `offset_lag` on `TopicPartitionConsumerGroup` for the dashboard group. Despite its name, `consumer_lag` on `TopicPartition` measures follower replica lag. Healthy replicas can coexist with a stalled application. For CPU, select the managed Kafka resource `managedkafka.googleapis.com/Cluster` and match both series by cluster, interval and `broker_index`. Other services also use the suffix `cpu/limit`. For each broker, divide the `cpu/core_usage_time` delta by interval seconds once, then compare it with the matching `cpu/limit` gauge. Skip the first division if the chart already shows a per-second rate.

**CPU example.** A broker consuming 108 vCPU-seconds in a minute has used an average of 1.8 cores. With a steady limit of two cores, its average utilization is 90%. If capacity changes during the window, split the measurement at the change or use the actual available core-seconds.

## 3. Locate the constraint · 15 minutes

Each cell shows the minute before replay followed by a minute during replay. Outgoing bytes have already been converted to MiB by dividing by 1,048,576. The CPU readings cover the whole broker.

| Broker | Orders output, MiB per minute | CPU time, vCPU-seconds | Broker utilization |
|---|---:|---:|---:|
| 0 | 120 → 120 | 42 → 42 | 35% → 35% |
| 1 | 120 → 600 | 48 → 108 | 40% → 90% |
| 2 | 120 → 120 | 42 → 42 | 35% → 35% |

Orders output rises from 360 ÷ 60 = 6 MiB/s to 840 ÷ 60 = 14 MiB/s. Broker 1 accounts for the entire 8 MiB/s increase. The cluster used 192 of 360 available core-seconds during replay, or 53.3%. That average hides broker 1's 90% reading.

Check the measurement before acting. A missing broker 1 series would leave 84 core-seconds over 240 observed core-seconds, or 35%. That describes only brokers 0 and 2. Mark cluster utilization unknown and investigate the missing series. Never count missing samples as zero.

The dashboard's oldest unprocessed order ages from 12 to 67 seconds against the team's 30-second objective. Producer traffic stays steady. The replay group is reading older records from partitions led by broker 1. Replication remains healthy.

**Working hypothesis.** Replay traffic competes with live reads on broker 1. Test it by comparing partition leadership, per-client fetch rates, request latency and sink processing time. Check other topics before attributing all broker CPU to orders.

With the replay owner's approval, run a bounded test at a lower replay rate. Hold incoming traffic and client versions steady. Measure dashboard freshness and replay completion together. If broker CPU falls but dashboard age keeps growing, investigate consumer processing and sink latency. If the slower replay would miss its recovery deadline, benchmark alternative capacity or partition placement before accepting the change.

A quota controls what the project can provision. A refused resize does not establish that current data traffic is being throttled. Preserve the exact quota name, location and request error alongside the runtime measurements.

## 4. Price the choices and check quota · 20 minutes

The hypothetical project has a 12-vCPU managed Kafka broker quota in this region. Other clusters already use four vCPUs. The orders cluster uses six, so two remain available. For an update, compare the **new total** for orders plus the other clusters against the limit. Avoid counting the existing six twice.

- Eight vCPUs for orders plus four elsewhere reaches the limit exactly.
- Nine plus four requires thirteen, leaving a one-vCPU shortfall.
- Check regional memory, disk and other applicable quotas independently. Inspect the actual project values before making a request.

Google bills broker compute in Data Compute Units (DCUs). One vCPU contributes 0.6 DCU and one GiB of RAM contributes 0.1 DCU. At four GiB per vCPU, the DCU count equals the vCPU count. A different memory ratio changes that relationship.

Use a fictional USD 0.10 per DCU-hour for a constant 720-hour month. For six vCPUs and 24 GiB, compute costs (6 × 0.6 + 24 × 0.1) × 720 × 0.10 = USD 432.

| Cluster vCPUs / GiB | DCUs | Monthly compute | Change | Regional CPU check |
|---|---:|---:|---:|---|
| 6 / 24 | 6.0 | $432.00 | — | Two spare |
| 8 / 32 | 8.0 | $576.00 | +$144.00 | No spare |
| 9 / 36 | 9.0 | $648.00 | +$216.00 | Short by one |
| 6 / 36 | 7.2 | $518.40 | +$86.40 | Two spare |

More RAM at the same CPU count costs less than the eight-vCPU option. The observations do not establish memory pressure. Check heap, garbage collection and cache behavior before choosing it. An eight-vCPU benchmark also needs a plan for the lack of remaining quota. A capacity update can cause rolling broker restarts. Benchmark the actual batch sizes, especially below 10 KB, before using a published throughput estimate.

**Check the resize separately.** Broker count never decreases on a resize. Allow at least one vCPU and one GiB per existing broker. During an upscale, neither average vCPUs nor average memory per broker may fall by more than 10%. Going from 45 to 48 vCPUs adds a fourth broker and cuts average vCPUs from 15 to 12, a 20% drop. That request fails even with spare quota. Check disk constraints and address headroom too. The worksheet models compute and quota only.

The table is a compute subtotal. Add local storage, long-term storage, applicable data transfer, networking, monitoring and any connector resources for a deployment estimate. Use the actual location, billing period and contractual rates. A temporary fall in CPU usage does not by itself reduce provisioned compute charges.

Save [gcp-capacity.py](gcp-capacity.py) and run it from its directory.

```bash
python3 gcp-capacity.py
```

Expected output

```text
before out=6.0 MiB/s CPU=36.7% broker=1 peak=40.0%
replay out=14.0 MiB/s CPU=53.3% broker=1 peak=90.0%
6/24 DCU=6.0 USD=432.00 shortfall=0
8/32 DCU=8.0 USD=576.00 shortfall=0
9/36 DCU=9.0 USD=648.00 shortfall=1
6/36 DCU=7.2 USD=518.40 shortfall=0
PASS 90 quota checks and 6 invalid inputs
```

The output's peak is the highest broker average in that minute. The script checks 90 CPU quota boundaries, six invalid inputs, both telemetry samples and all four compute subtotals. It assumes a fixed three-broker inventory for the telemetry and uses separate cluster-wide inputs for pricing.

**Challenge.** In a scratch copy change `LIMIT = 12` to `LIMIT = 13`. The nine-vCPU proposal should now have zero shortfall. Its monthly compute subtotal and the original broker measurements should remain unchanged. Explain which decision the additional quota enables and which performance claim still requires a test.

## 5. Write the recommendation · 5 minutes

> Broker 1 carried the extra 8 MiB/s of orders output and reached 90% CPU during replay. First test a replay rate that keeps the dashboard within 30 seconds while meeting the recovery deadline. If both objectives cannot be met, benchmark the eight-vCPU option after confirming other quotas and change readiness. The nine-vCPU proposal needs one additional regional vCPU and would add USD 216 per month in this compute model.

**Exit check.** Identify one signal that would weaken the replay hypothesis, one quota that still needs verification and one expense absent from the calculator. Bring the before-and-after measurements to the deployment review in Chapter 114.

**Lab observation.** The synthetic replay raised average CPU to 53.3% while broker 1 reached 90%. Moving from six vCPUs and 24 GiB to nine vCPUs and 36 GiB raised modeled compute from six to nine DCUs and added 216 USD at the worksheet rate. With four vCPUs in use elsewhere, the proposal exceeded the regional quota of 12 vCPUs by one vCPU. No Google Cloud bill or monitoring series was collected.

### Primary references

- [Google Cloud — Managed Kafka monitoring](https://docs.cloud.google.com/managed-service-for-apache-kafka/docs/monitor-cluster) · [Metric descriptors and units](https://docs.cloud.google.com/monitoring/api/metrics_gcp_i_o)
- [Google Cloud — Quotas and limits](https://docs.cloud.google.com/managed-service-for-apache-kafka/docs/quotas) · [Capacity planning](https://docs.cloud.google.com/managed-service-for-apache-kafka/docs/plan-cluster-size)
- [Google Cloud — Cluster update behavior](https://docs.cloud.google.com/managed-service-for-apache-kafka/docs/update-cluster)
- [Google Cloud — Pricing components and DCU conversion](https://cloud.google.com/managed-service-for-apache-kafka/pricing)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 114, Review a Google Cloud deployment](114-review-a-google-cloud-deployment.md)
