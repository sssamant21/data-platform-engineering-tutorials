# Chapter 056 — Broker and controller dashboards

[Previous · 055](055-jmx-prometheus-and-metric-collection.md) · [Master contents](MASTER-TOC.md#part-10) · Part 10 · Observability and service reliability

**60 minutes** · [Grafana dashboard JSON](broker-controller-dashboard.json) · Paper incident drill or monitored lab

## 1. Decide which number to trust · 5 minutes

At 09:02 the monitoring team sees five successful broker scrapes out of six. The active Kafka controller still reports six active brokers. Producers continue to receive acknowledgements.

**Has a broker failed?** Build a view that distinguishes a broken observation path, reduced replication and a controller problem. Your handoff should explain which facts are known, which are uncertain and which check comes next.

This exercise assumes Kafka 4.1.2, six dedicated brokers, three dedicated KRaft controller voters and one Prometheus target per process. The dashboard uses the same six-broker design as [Chapter 054](054-defend-a-capacity-recommendation.md). The original single-node course cluster cannot reproduce this topology.

## 2. Define the dashboard inputs · 15 minutes

Brokers serve application records. The active controller manages cluster metadata. Controller voters replicate that metadata through a quorum. Prometheus observes each process independently. Losing access to one metrics endpoint can leave the process itself running.

Start with the target inventory from [Chapter 055](055-jmx-prometheus-and-metric-collection.md). For this lab the cluster label is `orders-lab`. The broker job is `kafka-brokers` and the controller job is `kafka-controllers`. Every series needs matching `cluster`, `job` and `instance` labels. Each instance must identify exactly one target within its job and cluster.

### Map the gauges before import

The dashboard uses **course aliases** for the following gauges. Prometheus creates `up` itself. The other names depend on the exporter or recording rules. Inspect the actual series in your lab and substitute their names in a copy of the JSON, or map the gauges through reviewed recording rules that preserve the three target labels.

| Dashboard metric | Kafka measurement | Expected scope |
|---|---|---|
| `lab_under_replicated` | ReplicaManager · UnderReplicatedPartitions | One gauge per broker |
| `lab_at_min_isr` | ReplicaManager · AtMinIsrPartitionCount | One gauge per broker |
| `lab_under_min_isr` | ReplicaManager · UnderMinIsrPartitionCount | One gauge per broker |
| `lab_active_controller` | KafkaController · ActiveControllerCount | One 0 or 1 per controller |
| `lab_active_brokers` | KafkaController · ActiveBrokerCount | Active controller’s view |
| `lab_offline_partitions` | KafkaController · OfflinePartitionsCount | Leaderless topic partitions reported by the selected controller |
| `lab_raft_high_watermark` | raft-metrics · high-watermark | One metadata high watermark per voter |

**Version check.** The 4.1 monitoring table describes this offline count as non-internal. In the 4.1.2 controller implementation the snapshot path iterates all topics in the metadata image and the incremental path counts leadership changes without an internal-topic filter. Include internal topics such as `__consumer_offsets` in the investigation. The dashboard selects the active controller’s view. Its active broker count tracks unfenced registrations and does not test client connectivity.

For example, an exporter might rename `kafka.server:type=ReplicaManager,name=UnderReplicatedPartitions`. Identify the gauge by its source and meaning. Avoid mixing per-topic breakdowns with a broker-wide total. If label sets differ between exporter samples and `up`, the matching queries can drop valid observations.

**Read the replication indicators together.** With replication factor three and minimum ISR two, a partition with two in-sync replicas is under-replicated and exactly at minimum. A partition with only one is below minimum. The same partition can contribute to more than one panel. Adding these indicators would double-count problems.

## 3. Build and inspect the panels · 20 minutes

### A. Import the template

1. Save [broker-controller-dashboard.json](broker-controller-dashboard.json) using the raw file download from GitHub. Check that the file opens as JSON.
2. In an authorized Grafana lab, open **Dashboards → New → Import**, upload the file and select the Prometheus data source. Use a dedicated practice folder and a new dashboard identity. Avoid overwriting a shared dashboard.
3. Set **Cluster** to the exact Prometheus label value. The initial view covers 30 minutes in UTC and refreshes every 30 seconds. Panel titles assume six broker and three controller targets. Update the denominators if your inventory differs.
4. Open Explore with the same data source. Compare the unaggregated `up` results with the independent inventory. Check unique instance labels and sample timestamps before reading a total.
5. Inspect each panel query after mapping the aliases. A successful import can still show no data. Check the time range, selected source, labels, exported names and target health first.

The JSON uses Grafana’s classic dashboard model. It includes four instant statistics and eight time series. It contains no credentials, scrape configuration or alert rules.

| Dashboard row | Left to right | Decision |
|---|---|---|
| 1 | Broker scrapes up, controller scrapes up, active controllers observed, brokers seen by active controller | Is the observation set complete and internally consistent? |
| 2 | Broker and controller scrape history | When did collection change, and for which instance? |
| 3 | Under-replicated partitions and offline topic partitions | Is replication degraded or has a partition lost its leader? |
| 4 | At minimum ISR and below minimum ISR | Which brokers lead partitions with no remaining margin or insufficient ISR? |
| 5 | Active flag and metadata high watermark by voter | Is leadership stable and is metadata progress visible? |

### B. Rebuild a panel manually

Create a temporary time-series panel. Use this query with the literal lab cluster name in Explore. The imported dashboard uses the `$cluster` variable.

```promql
lab_under_min_isr{cluster="orders-lab",job="kafka-brokers"}
and on (cluster, job, instance)
(up{cluster="orders-lab",job="kafka-brokers"} == 1)
```

Set the legend to `{{instance}}`, display whole numbers and leave gaps disconnected. The comparison filters to successful scrape targets. The set operator retains matching values from the left side. A reported zero means the broker reported no partitions below minimum. A missing line needs investigation.

To identify reachable brokers missing that gauge, reverse the question.

```promql
(up{cluster="orders-lab",job="kafka-brokers"} == 1)
unless on (cluster, job, instance)
lab_under_min_isr{cluster="orders-lab",job="kafka-brokers"}
```

This diagnostic finds successful targets lacking the metric. It cannot list targets absent from discovery. Compare identities with inventory. A duplicate target can offset a missing one in a simple sum.

### C. Check controller evidence

The active-controller statistic sums the observed active flags from successfully scraped controllers. Expect one active flag and two standby flags. A sum of one with only two reporting voters is incomplete evidence. The active-broker panel selects active-controller reports and displays their maximum. If active flags disagree, inspect individual series before interpreting that maximum.

The metadata high watermark tracks committed progress in the KRaft metadata log. A value of −1 means unknown. This is separate from the offsets of the orders topic. A flat line alone cannot establish a stalled quorum. Compare voters during a known metadata change and check sample freshness.

For a read-only cross-check, use the Kafka 4.1 distribution in an approved lab. Supply an authorized broker bootstrap address and the path to an existing protected client configuration. These commands inspect the metadata quorum.

```bash
bin/kafka-metadata-quorum.sh --bootstrap-server "${LAB_BOOTSTRAP:?set lab endpoint}" \
  --command-config "${REVIEWER_CONFIG:?set client file}" describe --status &&
bin/kafka-metadata-quorum.sh --bootstrap-server "${LAB_BOOTSTRAP:?set lab endpoint}" \
  --command-config "${REVIEWER_CONFIG:?set client file}" describe --replication
```

Confirm the cluster ID, leader ID, voter membership, high watermark and follower lag. Separate observers from voters. A failed command can also reflect a connectivity or permissions problem. Preserve the sanitized error before diagnosing quorum loss.

## 4. Investigate an incident · 10 minutes

Use these synthetic snapshots. All three controller targets report throughout. Replication columns summarize the reporting brokers only. Assume all affected partitions use RF 3 and minimum ISR 2, with no reassignments. Live broker gauges include other topics with potentially different settings. Verify partition identities before inferring overlap from totals. The active controller reports zero offline topic partitions at each time.

| UTC | Broker scrapes up | Active brokers | Under-replicated | At minimum | Below minimum |
|---|---:|---:|---:|---:|---:|
| 09:00 | 6 | 6 | 0 | 0 | 0 |
| 09:02 | 5 | 6 | 0 | 0 | 0 |
| 09:04 | 5 | 5 | 6 | 6 | 0 |
| 09:06 | 5 | 5 | 6 | 5 | 1 |
| 09:12 | 6 | 6 | 2 | 2 | 0 |
| 09:16 | 6 | 6 | 0 | 0 | 0 |

**Pause before reading the answer.** When is the first evidence of lost replication margin? When would an `acks=all` producer first face an explicit minimum-ISR problem? When can you declare recovery?

- **09:02.** Check the missing target, the controller’s last sample and the broker’s registration. Five successful scrapes do not establish broker loss. The observed zeros cover only reporting brokers.
- **09:04.** The controller now sees five active brokers. Six partitions have lost replication margin. Confirm the broker identity and affected leader assignments. Avoid another planned disruption.
- **09:06.** One partition is below minimum. Even with a leader, it cannot satisfy an `acks=all` write under the exercise settings. Investigate follower health and producer failures. The offline count alone misses this write risk.
- **09:12.** All processes appear back, but two partitions still lack full replication. Keep monitoring catch-up.
- **09:16.** The sample is consistent with recovery. Verify stable target coverage, full ISR, quorum progress and application delivery over the agreed observation period before closing.

**Controller variation.** Suppose the active flags are 1, 0 and missing. The two visible high watermarks match. You cannot infer that the third voter is offline from this chart. Check its scrape path and compare live voter replication. Avoid restarting a second controller while the first voter’s condition is unresolved.

## 5. Hand off the findings · 10 minutes

**Example update at 09:06 UTC**

> The active controller sees five of six brokers. Six partitions are under-replicated, including one below minimum ISR. The controller reports no offline topic partitions. The Kafka owner is checking the affected leader and followers. The application owner will confirm write errors and reconcile order IDs. Further maintenance is on hold.

**Knowledge check**

1. Why can the active-broker count be six when only five broker scrapes succeed?
2. If six partitions are under-replicated and six are at minimum, how many distinct affected partitions are shown in the 09:04 example?
3. Does a healthy controller dashboard prove that a customer can place an order?

**Answers**

1. Controller registration and Prometheus collection travel through different paths and may have different timestamps.
2. Six. With the stated replication factor and minimum ISR, the same six partitions contribute to both counts.
3. No. Verify producer acknowledgements and downstream receipt. Chapter 057 adds lag and freshness evidence.

**Deliverable.** Submit the dashboard or a paper panel map, a sanitized target inventory and a timestamped diagnosis. If a panel is wrong, restore the working dashboard revision or discard the practice copy. Leave shared monitoring and Kafka settings unchanged.

## Primary references and validation

The JSON passed offline layout and data source checks. Promtool evaluated the 12 panel queries and two investigation queries against [synthetic series](observability.test.yml). The disposable lab mapped the gauges through JMX Exporter and ran both quorum commands. Grafana 11.6.0 imported the file. Chromium displayed all 12 panel titles and first-row values of 6, 3, 1 and 6. This result covers the tested data source and layout.

- [Kafka 4.1.2 · Metadata high watermark](https://github.com/apache/kafka/blob/4.1.2/raft/src/main/java/org/apache/kafka/raft/internals/KafkaRaftMetrics.java)
- [Kafka 4.1.2 · Leader partition metrics](https://github.com/apache/kafka/blob/4.1.2/core/src/main/scala/kafka/server/ReplicaManager.scala)
- [Kafka 4.1.2 · Incremental controller metrics](https://github.com/apache/kafka/blob/4.1.2/metadata/src/main/java/org/apache/kafka/controller/metrics/ControllerMetricsChanges.java)
- [Kafka 4.1.2 · Controller snapshot metrics](https://github.com/apache/kafka/blob/4.1.2/metadata/src/main/java/org/apache/kafka/controller/metrics/ControllerMetadataMetricsPublisher.java)
- [Kafka 4.1 · Broker, controller and Raft metrics](https://kafka.apache.org/41/operations/monitoring/)
- [Kafka 4.1 · KRaft metadata quorum operations](https://kafka.apache.org/41/operations/kraft/)
- [Grafana · Importing dashboards](https://grafana.com/docs/grafana/latest/visualizations/dashboards/build-dashboards/import-dashboards/)
- [Grafana · Dashboard JSON model](https://grafana.com/docs/grafana/latest/visualizations/dashboards/build-dashboards/view-dashboard-json-model/)
- [Prometheus · Set operators and vector matching](https://prometheus.io/docs/prometheus/latest/querying/operators/)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 057, Client lag and event freshness](057-client-lag-and-event-freshness.md)
