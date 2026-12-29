# Chapter 055 — JMX, Prometheus and metric collection

[Previous · 054](054-defend-a-capacity-recommendation.md) · [Master contents](MASTER-TOC.md#part-10) · Part 10 · Observability and service reliability

**60 minutes** · [Practice observations](scrape-slots.csv) · [Python 3.11+ worksheet](scrape-review.py) · Optional access to a monitored lab

## 1. Decide whether the chart can be trusted · 5 minutes

At 09:00 an orders dashboard falls to zero. The producer team still sees acknowledgements. The on-call engineer is considering a broker restart.

**How can you tell whether the order count stopped changing or the monitoring system stopped seeing it?**

By the end of this lesson you should be able to identify an expected scrape target, verify a Kafka metric and explain a gap without replacing missing data with zero. The exercise uses Kafka 4.1.2 and Strimzi 1.0.1.

## 2. Trace one measurement · 15 minutes

**Java Management Extensions (JMX)** lets a Java application expose manageable objects called MBeans. An MBean has a name and attributes. Kafka uses these objects to publish measurements such as incoming messages, request timing and replica health.

A **Prometheus exporter** reads selected measurements and exposes them in a format Prometheus understands. A **target** is an endpoint Prometheus monitors. A **scrape** is one attempt to retrieve its metrics. Each stored sample has a timestamp and a value. The metric name and complete set of labels identify its time series.

```mermaid
flowchart TD
    K["Kafka broker MBeans"] --> E["JMX Exporter"]
    C["Mapping rules"] --> E
    D["Service discovery"] --> P["Prometheus"]
    P -->|Scrape| E
    E -->|Samples| P
    P --> Q["Query and dashboard"]
    I["Expected broker inventory"] --> Q
```

The inventory gives you an independent list of what should exist. A dashboard showing two healthy targets cannot tell you whether a third target disappeared unless you know to expect three.

### Follow a counter

Kafka publishes a topic-specific MBean with an object name such as `kafka.server:type=BrokerTopicMetrics,name=MessagesInPerSec,topic=orders`. Omitting the topic property selects the broker-wide metric. Avoid summing the broker-wide value together with the per-topic values.

For this exercise, assume an exporter rule maps the meter’s cumulative `Count` attribute to a **counter** called `lab_kafka_messages_total`. This name is illustrative. Inspect the actual exporter rules and exposed metric type before adapting the queries. A meter’s already calculated per-second rate is a different attribute. Applying `rate()` to an existing rate would answer the wrong question.

| Measurement | Meaning | Appropriate use |
|---|---|---|
| Counter | Accumulates events and can reset when the process or metric restarts | Calculate the increase per second over a time range |
| Gauge | Represents a current value that can rise or fall | Inspect the current number of under-replicated partitions |
| `up` | Prometheus records 1 for a successful scrape and 0 for a failed attempt | Check whether Prometheus reached and scraped a target successfully |

In Strimzi 1.0.1, a Kafka resource can reference a ConfigMap containing exporter rules through `spec.kafka.metricsConfig` with type `jmxPrometheusExporter`. The exporter exposes metrics on HTTP port 9404. Prometheus still needs discovery, matching selectors and an allowed network path. An existing monitor may use another collection method. Check that first. Keep metrics access restricted to approved monitoring clients. Remote JMX access is unnecessary for this in-process exporter path.

## 3. Investigate three brokers · 20 minutes

### A. Read the synthetic scrape history

The inventory expects b10, b11 and b12 every 15 seconds. For this case all three brokers are expected to expose the orders counter. The CSV contains observations for exact scheduled slots. A blank counter means no value was observed. An absent row means there is no observation for that target and slot in the file.

Save [scrape-slots.csv](scrape-slots.csv) and [scrape-review.py](scrape-review.py) together. Before running the worksheet, locate the first failed scrape, the first successful scrape missing the counter and the first missing row.

```bash
python3 scrape-review.py
```

Expected output follows.

```text
s b10 b11 b12
0 BASE BASE BASE
15 ZERO DOWN +30
30 ZERO BASE NO_METRIC
45 +30 RESET? NO_ROW
60 +30 +30 BASE
75 +30 +30 +30
```

| Observation | Interpretation | Next check |
|---|---|---|
| b10 at 15 s, ZERO | The counter remained at 100 across two adjacent successful scrapes. | Check the other brokers and producer evidence before declaring a topic-wide stop. |
| b11 at 15 s, DOWN | The target has an explicit failed scrape. | Read the last scrape error and timestamp. |
| b12 at 30 s, NO_METRIC | The scrape succeeded but the expected topic counter was absent. | Compare exporter output, metric filters and topic placement. |
| b12 at 45 s, NO_ROW | The file contains neither success nor failure for this slot. | Compare inventory, discovered targets and collection history. A file gap is also possible. |
| b11 at 45 s, RESET? | The count fell from 260 to 5. | Check process start time, MBean recreation and identity changes. |
| b12 at 60 s, BASE | A value is available again after a gap. | Wait for a second adjacent observation before calculating the worksheet delta. |

At 75 seconds each counter has increased by 30 over 15 seconds. That gives 2 messages/s per broker and **6 messages/s across the three observed counters**. The last interval has full sample coverage. This is an observed net rate. A broker message count alone cannot establish unique logical orders or destination visibility. At 15 seconds b12 also gained 30, but b11 was unavailable. Reporting a complete cluster total for that earlier interval would be misleading.

The worksheet deliberately compares adjacent slots only. It does not implement Prometheus lookback, staleness, reset adjustment or range extrapolation. A positive difference is a net observed change. Two samples alone cannot rule out a reset between them.

### B. Verify one live target, if available

Use an approved read-only Prometheus console for a monitored lab. The original single-broker course deployment does not supply this three-broker fixture. If live access is unavailable, record that check as pending.

1. Obtain the expected broker IDs from the workload inventory. In Prometheus, open the targets view or inspect `GET /api/v1/targets?state=active` through the approved interface.
2. Match the scrape URL, final labels and last scrape timestamp to one broker. Inspect health and the last error. If a broker is absent, request `GET /api/v1/targets?state=dropped` separately. The active-only response excludes dropped targets. Review discovery and relabeling, including namespace and label selectors. A broker that discovery never returned can be missing from both lists.
3. Check whether a known Kafka metric is present in the exporter output and then in Prometheus. An endpoint can respond successfully while exposing only JVM or exporter metrics.
4. Confirm whether the current broker should expose the topic. Track partition leadership, recent traffic and metric registration. Store sanitized evidence without credentials or unrestricted endpoint details.

### C. Query the collection path

The example assumes a single cluster, one scrape job called `kafka-lab`, one target per broker and a 15-second scrape interval. Substitute actual labels. With multiple clusters include the cluster label in selectors, matching keys and grouping.

**Which discovered targets are failing?**

```promql
up{job="kafka-lab"} == 0
```

This filters for explicit failures. An empty result also occurs when the selector matches no targets. Inspect the unfiltered `up{job="kafka-lab"}` against your inventory.

**Which currently successful targets lack the expected orders series?**

```promql
(up{job="kafka-lab"} == 1)
unless on (job, instance)
lab_kafka_messages_total{job="kafka-lab",topic="orders"}
```

This set difference returns successful target identities with no matching counter at evaluation time. Check timestamps and stale series behavior. This is a useful investigation query only where the topic metric is expected on those targets.

**Has a specific expected target stopped producing any scrape-status samples?**

```promql
absent_over_time(up{job="kafka-lab",instance="b12"}[2m])
```

The result is 1 if the entire range contains no matching samples. Explicit zeros are still samples. One missed 15-second slot in the worksheet cannot satisfy a two-minute absence check when other samples are present. Use the exact instance label, which can include a port.

**How fast is the observed counter increasing?**

```promql
sum by (job, topic) (
  rate(lab_kafka_messages_total{job="kafka-lab",topic="orders"}[2m])
)
```

Calculate each series’ rate before summing so counter resets can be handled per series. Prometheus extrapolates across the range. A range with insufficient samples can omit a series. The sum may therefore be partial. Display collection coverage alongside the rate and keep gaps visible. The 75-second worksheet is too short to demonstrate a full two-minute observation window.

## 4. Narrow the failure · 10 minutes

| Evidence | Likely investigation path |
|---|---|
| Target absent from discovery | Check the inventory, monitor selectors, namespace scope and discovery permissions. |
| Target present with `up=0` | Inspect the scrape error. Verify the path, port, DNS, network policy, TLS and timeout from the collector’s network. |
| Target healthy but most metrics disappeared | Compare `scrape_samples_scraped` with its baseline and `scrape_samples_post_metric_relabeling`. Inspect mapping and ingestion filters. |
| Broker-wide metric present but topic series missing | Check topic labels, placement and the exporter’s topic rules. |
| Counters flat across all verified targets | Compare producer acknowledgements, client errors, actual destination cluster and independent consumer receipts. |

**Controlled fault exercise.** In a disposable CSV copy, change b11’s row at 15 seconds from `15,b11,0,` to `15,b11,1,200`. The result becomes ZERO because the prior count was 200. At 30 seconds the result becomes +60. Next remove the entire 15-second b11 row. The results change to NO_ROW and BASE. Restore the supplied file.

For real troubleshooting, compare the last known working exporter and scrape configurations. If a recent rule excluded a required metric, restore the reviewed rule through its owner. Verify collection before restarting any Kafka component. Avoid labels containing order IDs, user identifiers or message payloads. Each distinct label combination creates a separate series and can increase monitoring cost.

## 5. Verify recovery and hand off · 10 minutes

Declare collection restored for this exercise only after every expected target reports successful scrapes, the required series are present and the chosen rate window contains sufficient fresh samples. Confirm a known synthetic event appears in the producer and consumer evidence. Check application health separately from monitoring health.

**Example update**

> At 15 seconds b11 failed a scrape. At 30 seconds b12 was reachable but its orders metric was missing. All three counters advanced in the final interval. The monitoring owner will verify a complete two-minute window and reconcile the target inventory before closing the collection issue.

**Knowledge check**

1. Does `up=1` establish that the broker can accept an order?
2. Why might a dashboard display a falling cluster rate when one exporter disappears?
3. How would you distinguish a healthy, quiet topic from a failed collection path?
4. Why is replacing every missing value with zero dangerous?

**Answers**

1. It establishes scrape success. Verify an authorized write and receipt to assess the application path.
2. The sum may include fewer broker series. Compare the observed set with the independent inventory.
3. Confirm successful scrapes, expected counters, fresh samples and unchanged counts over a defined interval. Corroborate with producer activity.
4. A zero implies an observation. Filling gaps can hide outages and create false traffic drops.

**Deliverable.** Submit the three-broker status table, the final interval calculation and the evidence needed to distinguish a missing target from a missing metric. Remove disposable CSV copies. The worksheet changes no cluster resources.

## Primary references and validation

The Linux worksheet was checked against 49 adjacent-slot combinations and 136 invalid input cases. Prometheus scraped the self-managed Kafka lab through JMX Exporter. The orders counters summed to 308 records across leaders. The Strimzi metrics deployment remains unverified. Promtool evaluated the four queries against synthetic series.

- [Apache Kafka 4.1 · Broker MBeans and topic metrics](https://kafka.apache.org/41/operations/monitoring/)
- [Strimzi 1.0.1 · Enabling Prometheus JMX Exporter](https://strimzi.io/docs/operators/1.0.1/deploying)
- [Prometheus · Jobs, instances and scrape metrics](https://prometheus.io/docs/concepts/jobs_instances/)
- [Prometheus · Target discovery API](https://prometheus.io/docs/prometheus/latest/querying/api/)
- [Prometheus · Rate and absence functions](https://prometheus.io/docs/prometheus/latest/querying/functions/)
- [Prometheus · Set operators and label matching](https://prometheus.io/docs/prometheus/latest/querying/operators/)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 056, Broker and controller dashboards](056-broker-and-controller-dashboards.md)
