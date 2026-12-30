# Chapter 107 — Azure Monitor, capacity and resilience

[Previous · 106](106-kafka-client-compatibility-and-migration.md) · [Master contents](MASTER-TOC.md#part-18) · Part 18 · Azure, AKS and Event Hubs

**60 minutes** · Professional · [Python 3.11+ offline lab](azure-capacity.py) · No Azure credentials required

## 1. Explain the slowdown · 5 minutes

The orders dashboard and a historical replay share an Event Hubs Standard namespace with four throughput units (TUs). The dashboard falls behind when the replay starts. Producers are still sending normally. A reviewer sees outbound traffic below 8 MB/s and concludes that four units are enough.

The team has two different measurements. Azure Monitor shows what clients received. The replay planner estimates what clients must receive to meet the recovery deadline. Work out whether the two agree, then explain how your investigation would change for Kafka on AKS.

This is a new synthetic workload measured at the Azure endpoint. The compressed source rate from Chapter 099 cannot substitute for these measurements. Use decimal MB and GB throughout the exercise.

## 2. Collect comparable evidence · 15 minutes

Open Azure Monitor Metrics for the intended Event Hubs namespace. Choose the same UTC interval and one-minute granularity for each series below. Use **Total (Sum)** for the interval. Divide a complete minute's byte or message total by 60 to get its average per second. Preserve missing intervals as unknown.

| Question | Event Hubs Standard | Kafka on AKS with Strimzi |
|---|---|---|
| Is new traffic increasing? | IncomingBytes and IncomingMessages | Producer rates and broker client ingress |
| Are consumers reading more? | OutgoingBytes and OutgoingMessages | Consumer fetch rates and broker client egress |
| What is limiting service? | ThrottledRequests, server errors and client latency | Broker CPU, request latency, disk and network pressure, ISR changes and pod events |
| Who is falling behind? | Group-specific client lag, committed positions and order age at the sink | Consumer group lag from a configured exporter, client metrics and the same sink check |

A namespace's TUs are shared across its event hubs. Start with the namespace total. Split by `EntityName` to investigate contributors. Avoid adding the total to the breakout. The outgoing byte metric cannot identify which of two consumer groups reading the same event hub caused the increase. Correlate the replay start time with group-specific client telemetry.

For AKS, enable the required Azure Monitor and Prometheus collection. Confirm that Kafka metrics are actually being scraped. A healthy node view alone cannot tell you whether a consumer has committed progress. Compare the busiest broker with its peers before deciding that every broker needs more capacity.

**Incident evidence.** During the same minute as the traffic sample below, the dashboard's oldest unprocessed order ages from 20 to 65 seconds. The replay client reports slower fetches than planned. Inspect throttling and retry evidence, downstream write latency and partition skew. A one-minute average can hide a short burst.

## 3. Calculate the limiting rate · 15 minutes

For this Standard-tier screen, one TU provides up to 1 MB/s or 1,000 events/s inbound and 2 MB/s or 4,096 events/s outbound. Each applicable limit matters. These are namespace capacity figures. Partitions do not each receive a separate allowance.

The replay planner estimates that the dashboard and other ongoing reads require 1.5 MB/s. The isolated replay must read 32,400 MB in 3,600 seconds, requiring another 9 MB/s. Its total outbound requirement with other readers is therefore 10.5 MB/s. The event counts below come from a separate workload estimate.

| Metric | Observed one-minute total | Required one-minute total | Required rate per second | TUs after rounding up |
|---|---:|---:|---:|---:|
| IncomingBytes | 90,000,000 | 90,000,000 | 1,500,000 bytes | 2 |
| IncomingMessages | 108,000 | 108,000 | 1,800 events | 2 |
| OutgoingBytes | 456,000,000 | 630,000,000 | 10,500,000 bytes | 6 |
| OutgoingMessages | 547,200 | 756,000 | 12,600 events | 4 |

For each row, divide the rate by its individual allowance and round upward. Take the **largest** result because the same unit supplies all four allowances. The measured egress is 7.6 MB/s, which fits four TUs on average. The required egress is 10.5 MB/s, which needs at least six. Adding all four results would count the same capacity repeatedly.

At four TUs, reserving 1.5 MB/s for ongoing reads leaves at most 6.5 MB/s for replay. Even at that sustained rate the replay takes about 83 minutes. The reservation is a planning assumption. Enforce workload priorities at the client if needed.

**Decision.** Benchmark six TUs under concurrent load and measure dashboard freshness and replay completion together. The arithmetic omits bursts, control traffic, retries and client bottlenecks. Six is a starting point for testing. If a slower replay is acceptable, test a client rate limit instead.

## 4. Estimate the cost of the decision · 15 minutes

Download [azure-capacity.py](azure-capacity.py) and run it from its directory.

```bash
python3 azure-capacity.py
```

Expected output

```text
PASS 36 boundaries, 4 invalid inputs and 2 traffic profiles
observed (2, 2, 4, 3) floor=4 TU
requested (2, 2, 6, 4) floor=6 TU
0 hours at 6 TU: USD 231.84
60 hours at 6 TU: USD 236.64
720 hours at 6 TU: USD 289.44
```

The first two tuples follow the table's row order. The script uses integer arithmetic to round capacity up. The rate floor can be zero on an idle sample. A deployed Standard namespace still needs provisioned capacity. The calculator cannot grant quota or establish the maximum available in an account. It checks each limit just below, at and just above one, four and six units.

The cost exercise uses **fictional rates** of USD 0.04 per TU-hour and USD 0.025 per million billable ingress events. Assume a 720-hour month, steady input of 1,800 individually billable small events per second and no other billable ingress. Use the maximum TU count selected within each billing hour. The event charge is 4,665.6 million × USD 0.025 = USD 116.64.

| Monthly schedule | TU-hours | Capacity | Ingress | Subtotal |
|---|---:|---:|---:|---:|
| Four throughout | 2,880 | $115.20 | $116.64 | $231.84 |
| Six for 60 billing hours, four for 660 | 3,000 | $120.00 | $116.64 | $236.64 |
| Six throughout | 4,320 | $172.80 | $116.64 | $289.44 |

The worksheet uses the published Standard maximum of 40 TUs per namespace. A calculated floor above 40 is a signal to revisit workload demand, partitioning across namespaces or tier selection. Do not round it down to 40. The cost model rejects an hourly schedule outside 1–40. Confirm the actual namespace quota and auto-inflate ceiling separately.

The worksheet requires one observation per billing hour in the 720-hour fixture. Missing or invalid readings raise an error. The middle option adds $4.80 only if capacity actually returns to four for the remaining hours. Event Hubs auto-inflate can raise TUs up to its configured maximum. It does not automatically reduce them after traffic falls. Assign a capacity owner to review the measured load before reducing units. Recheck storage allowance as well.

**Retention check.** At 1.5 MB/s, 60 hours represents 324 GB of incoming payload. Four TUs give 336 GB of included retention storage at 84 GB per TU. That leaves just 12 GB under this simplified estimate. If tooling rounds retention up to three days, the same rate yields 388.8 GB in 72 hours, exceeding the four-unit allowance by 52.8 GB. Verify actual retained volume across the namespace, retention settings and potential overage charges. Microsoft bills ingress in 64 KB units. A 96 KB event consumes two billable units. Keep this billing count separate from the observed message rate. The exercise assumes one billable unit per event.

For a real comparison, price the Region, network paths, monitoring, storage, Capture if enabled and regional recovery resources. For AKS, include workers, disks, networking, cluster management charges where applicable and the labor needed for Kafka operations. TU prices cannot be used to estimate an AKS broker fleet.

**Challenge.** At the Python prompt, load the file with `runpy` and increase only the required outbound event count to 1,500,000 per minute. Predict which limit now dominates.

```python
import runpy
lab = runpy.run_path("azure-capacity.py")
print(lab["minimum"]((90_000_000, 108_000, 630_000_000, 1_500_000)))
```

The result is `(2, 2, 6, 7)`. At 25,000 events/s, six units cover only 24,576 outbound events/s. Smaller messages can make the count limit dominant at the same byte rate.

**Reject a misleading total.** Imagine an IncomingBytes result marked Count, or a failed metric query that also contains a numeric value. The local adapter rejects both. Require `errorCode` to be `Success`, inspect any error message and verify Bytes for byte totals and Count for message totals. Requery the affected minute before calculating a capacity floor.

## 5. Check the recovery promise · 10 minutes

A regional outage interrupts the replay. The team presents an Event Hubs Standard metadata geo-disaster recovery pairing as proof that the secondary contains the previous 60 hours. **Hold that claim.** Metadata geo-disaster recovery copies configuration and metadata without copying event data. An endpoint switch alone cannot produce the missing history. For metadata geo-disaster recovery, configure and verify entity-level RBAC assignments separately on the secondary. They are not copied. After failover, plan a new pairing to restore protection. Repointing the alias does not merge histories.

| Risk | Event Hubs | Kafka on AKS |
|---|---|---|
| Zone failure | Verify zone redundancy for the actual namespace and Region, then test client reconnection and delivery. | Inspect node and disk topology, controller quorum, replica placement and ISR recovery. |
| Region failure | For Standard, prove an independent data recovery path. Evaluate Premium or Dedicated geo-replication if managed replication of event data is required. | Prepare a second cluster, a tested data replication or restore path and client routing in the recovery Region. |
| Duplicate or missing effects | Reconcile the target against the accepted order ledger. | Run the same reconciliation and verify translated or reconstructed consumer positions. |

Event Hubs regional promotion or failover requires operator action for the features discussed here. Document who can switch writers, how to prevent simultaneous writes and how to verify the target. Reuse the Chapter 101 objectives of 60 seconds of exposure and 15 minutes to restore service. Treat both as unproven until a timed rehearsal produces evidence.

**Exit exercise.** Submit the limiting metric, a costed experiment and one recovery blocker. Explain why the observed four-TU workload can still miss its deadline and why a successful metadata failover cannot establish replay readiness.

**Lab observation.** The Azure Monitor API represents totals as doubles. For these count and byte metrics, the adapter accepts a whole-valued reading such as `108000.0` and rejects a fractional or nonfinite count. Match the namespace, aggregation, units and one-minute interval before calculating capacity. The synthetic metric adapter calculated four TUs from observed totals and six from requested demand. Missing, duplicate, null, shifted and entity-specific inputs invalidated the namespace comparison. In a separate Kafka test, a replay reader had consumed 250 records when the next batch arrived. Both readers verified all 2,000 IDs. This test did not measure Azure throughput.

### Primary references

- [Microsoft Learn — Azure Monitor metrics for Event Hubs namespaces](https://learn.microsoft.com/en-us/azure/azure-monitor/reference/supported-metrics/microsoft-eventhub-namespaces-metrics)
- [Microsoft Learn — Event Hubs quotas and limits](https://learn.microsoft.com/en-us/azure/event-hubs/event-hubs-quotas) · [Auto-inflate behavior](https://learn.microsoft.com/en-us/azure/event-hubs/event-hubs-auto-inflate)
- [Microsoft Learn — Azure Monitor metric values and timestamps](https://learn.microsoft.com/en-us/rest/api/monitor/metrics/list?view=rest-monitor-2023-10-01)
- [Microsoft Azure — Event Hubs billing and pricing](https://azure.microsoft.com/en-us/pricing/details/event-hubs/)
- [Microsoft Learn — Event Hubs zone and regional reliability](https://learn.microsoft.com/en-us/azure/reliability/reliability-event-hubs)
- [Microsoft Learn — Monitor AKS](https://learn.microsoft.com/en-us/azure/aks/monitor-aks) · [Strimzi — Kafka monitoring and consumer lag](https://strimzi.io/docs/operators/latest/deploying.html)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 108, Review an Azure migration](108-review-an-azure-migration.md)
