# Chapter 39 — Redis Enterprise Observability, Metrics, Alerting & SLO Engineering

[← Previous · 38](38-redis-enterprise-security-authentication-authorization-tls-engineering.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 40 →](40-redis-enterprise-performance-troubleshooting-production-incident-engineering.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 6 — Observability, Reliability, Change & Governance\
**Level:** Advanced → Production Redis Observability Engineering\
**Audience:** SREs, DBREs, Platform Engineers, Redis Administrators,
Developers, Incident Responders\
**Lab type:** Baseline collection, database/node/shard/client telemetry,
latency percentiles, throughput, memory and eviction analysis,
connection saturation, replication/persistence monitoring,
Prometheus/Grafana integration, alert testing, SLI/SLO/error-budget
design, incident correlation, failure injection, troubleshooting,
runbooks, and production acceptance

------------------------------------------------------------------------

# 1. Objective

Monitoring answers:

``` text
What is happening?
```

Observability should help answer:

``` text
Why is it happening?
What changed?
Which layer is responsible?
What should we do next?
```

For Redis Enterprise, a useful operational model is:

``` text
Application
    |
    v
Client / connection pool
    |
    v
Database endpoint
    |
    v
Proxy / routing layer
    |
    v
Shard
    |
    v
Redis Enterprise node
    |
    v
CPU / memory / network / storage
```

A production monitoring system must make it possible to correlate
signals across these layers.

By the end, you should be able to:

-   Build a Redis Enterprise observability model.
-   Define database, node, shard, and client signals.
-   Measure latency percentiles.
-   Monitor throughput and command rate.
-   Monitor memory pressure.
-   Detect eviction and expiration behavior.
-   Monitor connections and pool saturation.
-   Monitor replication and persistence.
-   Identify hot-key and shard-skew symptoms.
-   Integrate Redis Enterprise telemetry with Prometheus/Grafana where
    supported.
-   Build useful dashboards.
-   Design actionable alerts.
-   Define SLIs and SLOs.
-   Use error budgets.
-   Correlate Redis and application incidents.
-   Perform monitoring failure drills.
-   Build production runbooks.

------------------------------------------------------------------------

# 2. Core Production Principle

Do not monitor Redis as one green/red box.

A database can report:

``` text
UP
```

while users experience:

``` text
timeouts
high P99 latency
connection exhaustion
eviction storms
replication lag
hot-shard saturation
```

Availability is only one signal.

------------------------------------------------------------------------

# Part 1 --- Observability Model

## 3. Four Operational Questions

For every Redis incident ask:

``` text
Is Redis available?
Is Redis fast?
Is Redis saturated?
Is Redis correct/current enough?
```

------------------------------------------------------------------------

# Part 2 --- Golden Signals

## 4. Latency

How long operations take.

## 5. Traffic

How much work Redis is processing.

## 6. Errors

How many operations fail.

## 7. Saturation

How close resources are to operational limits.

These provide a strong starting framework.

------------------------------------------------------------------------

# Part 3 --- Scope

## 8. Monitor Multiple Layers

Collect telemetry from:

``` text
application
Redis client
Redis database
Redis shard
Redis Enterprise node
host/container
network
storage
```

A single layer rarely explains a production incident completely.

------------------------------------------------------------------------

# Part 4 --- Application Metrics

## 9. Most Important View

Measure each eligible application operation once, from entry through pool wait, Redis calls, retries and any fallback. Record its final outcome and duration. Separately record each Redis attempt, failure class, retry and fallback request. A timeout followed by a successful retry can appear as one successful application operation and two Redis attempts. Keep both views.

------------------------------------------------------------------------

# Part 5 --- Client Metrics

## 10. Connection Pool

Track:

``` text
pool size
active connections
idle connections
pool wait
pool timeout
connection creation rate
reconnects
```

A healthy Redis server cannot compensate for a broken client pool.

------------------------------------------------------------------------

# Part 6 --- Database Metrics

## 11. Core Signals

Start with application outcomes and compare them with database endpoint traffic, latency, connections, memory pressure and shard activity. The examples in sections 15–26 assume the Redis Software Prometheus v2 endpoint and the single-cluster scrape job in section 41. Check the actual metric names, types, units and labels before adoption.

| Scope | Example v2 series | Meaning |
| --- | --- | --- |
| Proxy endpoint | `endpoint_read_requests` | Cumulative read requests |
| Proxy endpoint | `endpoint_connections_rate` | Connections per second, already a rate |
| Shard | `redis_server_connected_clients` | Connections to this shard |
| Shard | `redis_server_used_memory` | Used bytes, including flash for applicable storage tiers |
| Replica | `redis_server_master_link_status` | Link state code |
| Geo replication | `database_syncer_lag_ms` | Source-to-destination lag in milliseconds |

Proxy client totals and shard connections describe different paths. Avoid summing them into one client count.

------------------------------------------------------------------------

# Part 7 --- Node Metrics

## 12. Infrastructure

Track:

``` text
CPU
memory
network
storage
node health
process health
```

Node saturation can affect multiple databases/shards.

------------------------------------------------------------------------

# Part 8 --- Shard Metrics

## 13. Why Shards Matter

Cluster-wide averages can hide one overloaded shard.

Track where supported:

``` text
per-shard CPU
per-shard memory
ops/sec
latency
network
key count
```

------------------------------------------------------------------------

# Part 9 --- Average Is Dangerous

## 14. Example

Four equally provisioned shards report 20%, 25%, 22% and 95% CPU on the same scale. The arithmetic mean is 40.5%. The busiest shard warrants investigation even though the mean appears low. Check the metric's core normalization, time window, role and latency before calling it saturated. A hot shard can also be processing a background operation.

------------------------------------------------------------------------

# Part 10 --- Latency

## 15. Percentiles

A percentile describes a distribution over a defined population and time window. For example, estimate read P99 in milliseconds over five minutes from compatible classic histogram buckets.

```promql
histogram_quantile(
  0.99,
  sum by (cluster, db, le) (
    rate(endpoint_read_requests_latency_histogram_bucket{job="redis-software-lab"}[5m])
  )
) / 1000
```

Redis reports these bucket boundaries in microseconds. Preserve the upper-bound label `le`, apply rate before aggregation and convert the final estimate to milliseconds. Never average per-instance P99s. Check the event count, bucket coverage and units. Sparse traffic and coarse buckets limit accuracy. This query measures endpoint reads and excludes client pool waits.

------------------------------------------------------------------------

# Part 11 --- Tail Latency

## 16. User Impact

Averages can hide severe outliers.

Example:

``` text
P50 = 1 ms
P95 = 3 ms
P99 = 50 ms
P99.9 = 500 ms
```

Tail latency may explain user-visible timeouts even when average latency
looks healthy.

------------------------------------------------------------------------

# Part 12 --- Latency Layers

## 17. Decompose

Capture the logical request interval, pool acquisition time, connection and TLS setup, each attempt and retry delay using correlated spans. Do not add independently computed P99s or subtract server P99 from client P99 to infer network time. The slowest events in those distributions can be different requests.

------------------------------------------------------------------------

# Part 13 --- Throughput

## 18. Operations

For the single-cluster job, plot read requests per second by database.

```promql
sum by (cluster, db) (
  rate(endpoint_read_requests{job="redis-software-lab"}[5m])
)
```

Repeat for `endpoint_write_requests` and `endpoint_other_requests`. Check coverage before combining categories. Compare with the application attempt rate. Pipelining, multi-command requests, proxy routing and retries can make operation counts differ across layers.

------------------------------------------------------------------------

# Part 14 --- Network Throughput

## 19. Bytes Matter

Two workloads with equal command rate can have very different network
cost.

Track:

``` text
bytes in/sec
bytes out/sec
```

Large values can saturate network/client CPU without extreme ops/sec.

------------------------------------------------------------------------

# Part 15 --- Memory

## 20. Track

Compare `redis_server_used_memory` and `redis_server_maxmemory` for the same shard. Show bytes and utilization only where the denominator is positive and the two measurements represent comparable capacity. Include role, storage tier, buffers and memory excluded from eviction accounting. Track host resident memory and physical headroom separately. An absent or zero limit cannot yield a meaningful percentage.

------------------------------------------------------------------------

# Part 16 --- Memory Headroom

## 21. Capacity

Avoid operating permanently at the memory ceiling.

Headroom supports:

``` text
traffic spikes
replication
persistence/COW
buffers
failover
temporary growth
```

------------------------------------------------------------------------

# Part 17 --- Evictions

## 22. Rate, Not Only Counter

Redis Software v2 lists `redis_server_evicted_keys` as a gauge but describes a cumulative count since restart. The Redis migration guide treats it as a cumulative series for rate calculations. Confirm this behavior on your version. For a five-minute smoothed rate across primary shards use the documented role label after verifying it in your scrape.

```promql
sum by (cluster, db) (
  rate(redis_server_evicted_keys{job="redis-software-lab",role="master"}[5m])
)
```

Calculate rates per series before summing to handle individual resets. Correlate restarts and role changes with apparent spikes or gaps. For a continuous count rising from 5,000,000 to 5,000,600 in 300 seconds, the simple interval rate is 2 evictions/s. Prometheus can extrapolate to the window edges. A missing series needs investigation.

------------------------------------------------------------------------

# Part 18 --- Expirations

## 23. Rate

Use the same verified cumulative semantics and primary filter for `redis_server_expired_keys`. Expiration follows key lifetimes while eviction responds to memory pressure. Plot both with new writes, hit ratio and source load. A shared TTL can concentrate expirations even when memory has ample headroom.

------------------------------------------------------------------------

# Part 19 --- Cache Hit Ratio

## 24. Application Meaning

For one cache population and time window, divide total hits by total hits plus total misses. Sum counts before dividing. A worker with 99 hits in 100 lookups and another with zero hits in one lookup give 99/101, about 98.02%, across both workers. Averaging worker percentages would give 49.5%. Report no traffic when the denominator is zero. Track lookup errors separately and distinguish absent telemetry from zero traffic.

------------------------------------------------------------------------

# Part 20 --- Source Amplification

## 25. Cache Incidents

Track:

``` text
cache misses
source requests
source latency
source errors
```

This connects Redis cache health to downstream database/API health.

------------------------------------------------------------------------

# Part 21 --- Connections

## 26. Server Side

Use `endpoint_client_connections` for cumulative establishment events and `endpoint_client_establishment_failures` for failed setup. Plot rates of these counters. The gauge `endpoint_connections_rate` already reports a rate and should be displayed directly. Pair it with client pool occupancy, creation attempts and handshake errors. Investigate transient churn even when the number of open connections stays flat.

------------------------------------------------------------------------

# Part 22 --- Client Pool Saturation

## 27. Application Side

Track:

``` text
pool utilization
pool wait duration
pool timeout
```

Connection pool exhaustion may appear as Redis latency even before
requests reach Redis.

------------------------------------------------------------------------

# Part 23 --- Reconnect Storm

## 28. Pattern

After failover:

``` text
many clients reconnect
        |
        v
connection spike
        |
        v
authentication/TLS work
        |
        v
temporary pressure
```

Correlate failover and connection metrics.

------------------------------------------------------------------------

# Part 24 --- Errors

## 29. Classify

Do not put every failure into one counter.

Separate:

``` text
timeout
connection error
authentication error
authorization error
OOM/write rejection
command error
application decode error
```

------------------------------------------------------------------------

# Part 25 --- Retries

## 30. Hidden Traffic

Retries can amplify incidents.

Track:

``` text
initial requests
retry attempts
retry success
retry failure
```

------------------------------------------------------------------------

# Part 26 --- Replication

## 31. HA Signals

On confirmed replica shards, the v2 gauge `redis_server_master_link_status` uses 1 for up, 2 for down, 3 for none and 99 for unknown. Inspect the expected role before interpreting a code. Compare actual replica inventory with expected placement so a vanished series cannot hide redundancy loss. Link state alone cannot prove recent writes reached the replica. Check sync events and a controlled freshness marker as in Chapter 35.

------------------------------------------------------------------------

# Part 27 --- Active-Active

## 32. Geo Signals

For each Active-Active direction, inspect `database_syncer_current_status` (0 in sync, nonzero requires investigation), `database_syncer_dst_connectivity_state` (1 connected, 0 disconnected) and `database_syncer_lag_ms`. Correlate with the Chapter 37 remote visibility probe. Connectivity can recover before backlog processing completes.

The [v2 metric table](https://redis.io/docs/latest/operate/rs/references/metrics/prometheus-metrics-v2/) labels 1 as out of sync. The [migration guide](https://redis.io/docs/latest/operate/rs/monitoring/metrics_stream_engine/prometheus-metrics-v1-to-v2/) assigns 1 to syncing and 2 to out of sync. Both use 0 for in sync. Before paging on a specific code, check the exporter HELP text and observe a controlled transition on the installed release. Treat missing series as unknown. Compare lag and a client visibility probe for the affected direction.

------------------------------------------------------------------------

# Part 28 --- Persistence

## 33. Signals

Where persistence is enabled, track:

``` text
persistence status
save/rewrite activity
duration
failures
storage latency
fork/COW impact where relevant
```

------------------------------------------------------------------------

# Part 29 --- Backup

## 34. Signals

Track:

``` text
last successful backup
backup age
duration
size
failure
restore-test status
```

Backup health belongs on reliability dashboards even though it is not
request-path latency.

------------------------------------------------------------------------

# Part 30 --- CPU

## 35. Interpret Carefully

High CPU can be caused by:

``` text
high command rate
expensive commands
large values
hot keys
serialization/network work
background operations
```

Correlate CPU with workload.

------------------------------------------------------------------------

# Part 31 --- Hot Shards

## 36. Detection

Look for:

``` text
one shard CPU >> peers
one shard ops/sec >> peers
one shard network >> peers
one shard latency >> peers
```

This often indicates key-distribution skew or hot keys.

------------------------------------------------------------------------

# Part 32 --- Big Keys

## 37. Symptoms

Big values may create:

``` text
network spikes
latency spikes
client CPU
memory pressure
slow deletion
```

Combine Redis metrics with application value-size telemetry.

------------------------------------------------------------------------

# Part 33 --- Slow Commands

## 38. Command-Level Insight

Where supported and authorized, use a small bounded slow log sample to identify expensive command families. Redis slow log timing excludes client I/O. Low recorded execution time can coexist with high pool wait, network delay or large replies. Entries can contain arguments and client details. Restrict access and retain only sanitized summaries. Avoid continuous high-overhead diagnostics.

------------------------------------------------------------------------

# Part 34 --- Application Tracing

## 39. Trace Attributes

Useful controlled-cardinality fields include:

``` text
Redis operation
database/service
region
success/error
retry count
```

Avoid recording raw sensitive keys or high-cardinality key IDs in every
trace.

------------------------------------------------------------------------

# Part 35 --- Key Cardinality

## 40. Metrics Risk

Do not create a monitoring label for every Redis key.

This can overwhelm the metrics backend.

Prefer:

``` text
key family
service
tenant class
database
shard
```

------------------------------------------------------------------------

# Part 36 --- Prometheus

## 41. Integration

Redis Software documents monitoring v2 as generally available from version 8.0. Verify the installed release and endpoint before migrating earlier deployments. The cluster-wide `/v2` endpoint aggregates nodes. Scrape **one cluster FQDN per cluster per Prometheus replica**. Scraping every node at that path can multiply database totals. For a supported per-node design use `/v2/node` and explicitly supply the cluster and node labels as documented. Do not mix those results into the same totals.

Example fragment for a dedicated lab job. Replace the example FQDN and CA path. Confirm the metrics endpoint certificate covers that FQDN, restrict network access and supply any required authentication through protected configuration.

```yaml
scrape_configs:
  - job_name: redis-software-lab
    scheme: https
    metrics_path: /v2
    scrape_interval: 30s
    scrape_timeout: 10s
    tls_config:
      ca_file: /etc/prometheus/certs/redis-lab-ca.pem
      insecure_skip_verify: false
    static_configs:
      - targets: ["redis-lab.example.org:8070"]
```

Check the merged configuration with `promtool check config prometheus.yml` before rollout. Verify target health and sample labels, then compare one observed workload against the dashboard. During v1/v2 migration keep jobs distinct. When querying redundant Prometheus collectors through a shared backend, verify deduplication before summing.

------------------------------------------------------------------------

# Part 37 --- Scrape Interval

## 42. Tradeoff

A 30-second interval gives roughly ten scrape opportunities in five minutes. A brief gauge peak can fall between samples, while a cumulative counter can retain evidence of activity. Set the scrape timeout below the interval, check collection duration and watch for missed samples. Faster scraping increases sample volume. The number of distinct label combinations drives series cardinality.

------------------------------------------------------------------------

# Part 38 --- Grafana

## 43. Dashboard Principle

Use service, region, cluster and database filters, then link to shard and node detail. Define the unit and aggregation for each panel. Display a missing series as unavailable. Put traffic volume beside tail latency and mark deployment and failover times. Verify dashboard variables cannot silently combine multiple environments or scrape jobs.

------------------------------------------------------------------------

# Part 39 --- Dashboard 1: Service Overview

## 44. Panels

Recommended:

``` text
availability
application Redis P95/P99 latency
error rate
ops/sec
connections
memory %
evictions/sec
```

------------------------------------------------------------------------

# Part 40 --- Dashboard 2: Database

## 45. Panels

``` text
read/write ops
network in/out
memory
keys
expiration rate
eviction rate
connections
latency
```

------------------------------------------------------------------------

# Part 41 --- Dashboard 3: Shards

## 46. Panels

``` text
CPU by shard
memory by shard
ops/sec by shard
network by shard
latency by shard
```

Sort descending to expose skew.

------------------------------------------------------------------------

# Part 42 --- Dashboard 4: Nodes

## 47. Panels

``` text
CPU
memory
network
storage
node health
database/shard placement
```

------------------------------------------------------------------------

# Part 43 --- Dashboard 5: Clients

## 48. Panels

``` text
pool utilization
pool wait
timeouts
reconnects
retries
Redis call latency
```

------------------------------------------------------------------------

# Part 44 --- Dashboard 6: Reliability

## 49. Panels

``` text
replication health
failovers
persistence
backup age
backup failure
Active-Active replication where applicable
```

------------------------------------------------------------------------

# Part 45 --- Dashboard 7: Cache

## 50. Panels

``` text
hit ratio
miss rate
eviction rate
expiration rate
source QPS
source latency
source errors
```

------------------------------------------------------------------------

# Part 46 --- Dashboard Time Windows

## 51. Standardize

During incidents compare:

``` text
last 15 minutes
last 1 hour
last 6 hours
same period yesterday/week
```

Baseline comparison helps identify abnormal behavior.

------------------------------------------------------------------------

# Part 47 --- Deployment Markers

## 52. Correlation

Overlay:

``` text
deployments
configuration changes
failovers
maintenance
traffic events
```

on dashboards.

"What changed?" becomes easier to answer.

------------------------------------------------------------------------

# Part 48 --- Alert Design

## 53. Alert on Symptoms and Risk

Good alerts indicate:

``` text
user impact
imminent capacity risk
loss of redundancy
data protection failure
```

Avoid alerting on every small metric fluctuation.

------------------------------------------------------------------------

# Part 49 --- Actionable Alert

## 54. Every Alert Needs

``` text
meaning
severity
threshold
duration
owner
dashboard
runbook
```

------------------------------------------------------------------------

# Part 50 --- Duration

## 55. Avoid Flapping

Instead of:

``` text
CPU > 80% once
```

consider a sustained condition appropriate to the workload.

Short severe events may still require separate fast-burn alerts.

------------------------------------------------------------------------

# Part 51 --- Static Threshold Limitations

## 56. Context

A threshold such as:

``` text
memory > 80%
```

may be useful but incomplete.

Also monitor:

``` text
growth rate
evictions
headroom
traffic
failover capacity
```

------------------------------------------------------------------------

# Part 52 --- Alert: Latency

## 57. Example Concept

For an objective expressed as the fraction of operations completing successfully within a deadline, alert on the fraction that violates that definition. Use latency histograms and P99 as diagnostic panels. A P99 threshold alone cannot measure compliance with a 99.9% good-event target.

------------------------------------------------------------------------

# Part 53 --- Alert: Error Rate

## 58. Example

``` text
Redis operation error ratio
> allowed SLO rate
```

Classify errors for diagnosis.

------------------------------------------------------------------------

# Part 54 --- Alert: Eviction

## 59. Context

For a cache, some eviction may be expected.

Alert when eviction rate causes:

``` text
hit-ratio degradation
source amplification
latency
```

For workloads where eviction is unacceptable, thresholds should be
stricter.

------------------------------------------------------------------------

# Part 55 --- Alert: Memory

## 60. Use Multiple Signals

Combine:

``` text
memory %
growth rate
evictions
OOM/rejections
```

------------------------------------------------------------------------

# Part 56 --- Alert: Connections

## 61. Signals

Alert on:

``` text
connection exhaustion
rejected connections
abnormal connection creation
pool wait/timeouts
```

------------------------------------------------------------------------

# Part 57 --- Alert: Replication

## 62. Signals

Page for confirmed loss of required redundancy under the service policy. Distinguish a disconnected replica, missing inventory, delayed replication and repeated full syncs. Treat lag as a risk signal. Actual recovery-point exposure requires evidence of which acknowledged writes survived.

------------------------------------------------------------------------

# Part 58 --- Alert: Backup

## 63. Better Signal

Alert on the age of the latest complete usable capture in the required recovery domain. Include missing shard files, failed remote copies and overdue restore checks. A recent job completion can represent an old capture. Use the inventory from Chapter 36.

------------------------------------------------------------------------

# Part 59 --- Alert: Certificate

## 64. Expiration

Use multiple warning windows appropriate to the certificate process.

Example concept:

``` text
30 days
14 days
7 days
```

Do not wait until hours before expiry.

------------------------------------------------------------------------

# Part 60 --- SLI

## 65. Service Level Indicator

An SLI is a measured reliability signal.

Examples:

``` text
successful Redis-dependent requests
Redis request latency
cache availability
replication freshness
```

------------------------------------------------------------------------

# Part 61 --- SLO

## 66. Service Level Objective

Worked example for one service and region over a rolling 30 days. At least **99.9% of eligible Redis-dependent application operations must succeed within 100 ms**. Count each logical operation once, including retries and pool time. A correct fallback within the deadline qualifies only if it satisfies the service contract. Errors, timeouts and successes over 100 ms are bad events. A fast error is still bad.

For section 73, instrument an application counter named `app_redis_operations_total` with bounded labels `service`, `region` and `outcome` (good or bad). Initialize both outcome series to zero. The name is illustrative and must be supplied by the application. Scope the rules to one environment and one SLO definition.

------------------------------------------------------------------------

# Part 62 --- Availability SLI

## 67. Prefer User View

Possible:

``` text
successful Redis-dependent application operations
/
total Redis-dependent application operations
```

This can be more meaningful than process uptime.

------------------------------------------------------------------------

# Part 63 --- Latency SLI

## 68. Example

For the combined objective, divide the number of correct operations completed in at most 100 ms by all eligible operations. Use explicit outcome counters or a successful-request histogram with an exact 0.1-second bucket and a separate complete denominator. Count an operation that is both late and failed only once. Track missing instrumentation separately.

------------------------------------------------------------------------

# Part 64 --- Freshness SLI

## 69. Replication

For HA/geo use cases:

``` text
percentage of time replication freshness
is within required threshold
```

------------------------------------------------------------------------

# Part 65 --- Cache Effectiveness SLI

## 70. Optional

For cache workloads:

``` text
hit ratio
source amplification
```

may be operational objectives, but they are not substitutes for
user-facing reliability.

------------------------------------------------------------------------

# Part 66 --- Error Budget

## 71. Concept

A 99.9% target allows a bad-event fraction of 0.001. With 2,000,000 eligible operations in the window, the budget is 2,000 bad events. If 1,500 were bad, 75% of the budget was consumed and 500 events remain at that volume. A request-based budget cannot be converted to a fixed outage duration without assumptions about traffic.

------------------------------------------------------------------------

# Part 67 --- Burn Rate

## 72. Why Useful

Burn rate equals the observed bad-event fraction divided by the allowed fraction. At 2% bad events and a 0.1% allowance, the burn rate is 20×. With steady traffic, maintaining that fraction for one hour consumes about 20/720, or 2.78%, of a 30-day budget. For variable traffic calculate actual budget use from event counts. Zero traffic gives no observed ratio.

------------------------------------------------------------------------

# Part 68 --- Multi-Window Alerts

## 73. Concept

For the example objective, 14.4× burn corresponds to 1.44% bad events. Require both the one-hour and five-minute ratios to exceed 0.0144 for the same service and region. The longer window establishes budget risk and the short one checks whether the problem is still active. A separate slower page can pair six hours and 30 minutes at 6×, or 0.006.

Save this example as `redis-slo.yml` in a test environment.

```yaml
groups:
  - name: redis-dependent-service
    interval: 30s
    rules:
      - record: service:redis_bad_ratio:5m
        expr: |
          sum by (service, region) (rate(app_redis_operations_total{outcome="bad"}[5m]))
          / sum by (service, region) (rate(app_redis_operations_total[5m]))
      - record: service:redis_bad_ratio:1h
        expr: |
          sum by (service, region) (rate(app_redis_operations_total{outcome="bad"}[1h]))
          / sum by (service, region) (rate(app_redis_operations_total[1h]))
      - alert: RedisDependentServiceFastBurn
        expr: |
          (service:redis_bad_ratio:1h > 0.0144)
          and on (service, region) (service:redis_bad_ratio:5m > 0.0144)
        labels:
          severity: page
          owner: application-oncall
        annotations:
          summary: "Redis-dependent requests exceed both burn thresholds"
          runbook: "Chapter 39, sections 77 and 115"
```

Run `promtool check rules redis-slo.yml` with the target Prometheus release. Use `promtool test rules` with a separate test fixture. Verify 145 bad events per 10,000 in both windows fires, exactly 144 in either window does not, and mismatched regions cannot join. Check counter resets, zero traffic, missing series and insufficient history. A missing or undefined ratio cannot serve as a health signal. Monitor coverage separately and validate low-volume behavior with the owner. Test notification delivery and resolution through a dedicated receiver before enabling paging.

------------------------------------------------------------------------

# Part 69 --- Baselines

## 74. Record Normal

For each database record typical:

``` text
P50/P95/P99 latency
ops/sec
CPU
memory
connections
network
evictions
hit ratio
```

for:

``` text
normal
peak
batch window
maintenance
```

------------------------------------------------------------------------

# Part 70 --- Capacity Trend

## 75. Growth

Track:

``` text
memory growth/day
key growth/day
traffic growth/week
connection growth
network growth
```

Forecast before saturation.

------------------------------------------------------------------------

# Part 71 --- Incident Correlation

## 76. Timeline

Build one timeline:

``` text
application latency rises
Redis P99 rises
one shard CPU rises
evictions start
source QPS rises
deployment occurred
```

Correlation is more useful than isolated screenshots.

------------------------------------------------------------------------

# Part 72 --- Investigation Order

## 77. Practical Flow

``` text
1. Confirm user impact.
2. Check application Redis latency/errors.
3. Check client pool/retries.
4. Check database throughput/latency.
5. Check shard skew.
6. Check node resources.
7. Check memory/evictions.
8. Check replication/persistence.
9. Check network.
10. Check recent changes.
```

------------------------------------------------------------------------

# Part 73 --- Evidence Preservation

## 78. During Incident

Capture:

``` text
timestamps
dashboards
query ranges
deployments
configuration changes
failovers
alerts
```

Do not rely only on memory after recovery.

------------------------------------------------------------------------

# Part 74 --- Monitoring the Monitoring

## 79. Meta-Monitoring

In Prometheus, `up{job="redis-software-lab"} == 0` detects a failed scrape of a known target. If the target disappears from discovery, the series itself may disappear. For the single lab job, also test `absent_over_time(up{job="redis-software-lab"}[5m])`. For multiple clusters compare expected targets against observed series individually. A successful scrape can still omit a required metric.

Monitor rule evaluation errors and collection freshness. Send an end-to-end heartbeat to an independent receiver and verify that missed heartbeats trigger an external alert. A stopped Prometheus cannot report its own outage reliably.

------------------------------------------------------------------------

# Part 75 --- Hands-On Lab

## 80. Safety

Use a disposable standard Redis Software database, an isolated monitoring job and a test notification receiver. Confirm identity, ACLs, TLS, workload ceiling, storage and memory headroom, baseline health and stop conditions. Use synthetic data and change one variable per trial. Stop on unexpected errors, identity mismatches, resource alarms or exceeded deadlines. Never route test notifications to production on-call channels.

Use synthetic metrics when a fault cannot be bounded. Record simulations and live results separately. Allow enough baseline and recovery time for the scrape and query windows in use.

------------------------------------------------------------------------

# Part 76 --- Baseline Workload

## 81. Python

Save as `observe39.py` alongside the [Chapter 11 helper](./11-ttl-expiration-cache-freshness-engineering.md) in `ttl_connection.py`. Use its verified TLS hostname, CA, explicit port and named user. Permit PING and limit SET and GET to the synthetic prefix. Run only after confirming the target.

This single-client probe attempts at most 100 SET/GET pairs. It reports the two command distributions separately and stops on the first unexpected reply. Writes use fresh keys and expire after five minutes. The 30-second budget limits new iterations. An in-flight pair can finish later.

```python
from secrets import token_hex
from time import perf_counter_ns, sleep
from statistics import mean


def summary(samples):
    values = sorted(samples)
    if not values or any(type(x) is not int or x < 0 for x in values):
        raise ValueError("nonnegative integer nanoseconds required")
    n = len(values)
    result = {"n": n, "mean_ms": mean(values) / 1e6}
    for p in (50, 95, 99):
        result[f"p{p}_ms"] = values[(p * n + 99) // 100 - 1] / 1e6
    return result


def baseline(client, clock=perf_counter_ns, pause=sleep):
    prefix = "tutorial:chapter39:" + token_hex(12)
    writes, reads = [], []
    start = clock()
    for i in range(100):
        key = f"{prefix}:{i}"
        value = str(i).encode()
        t0 = clock()
        if t0 - start >= 30_000_000_000:
            raise TimeoutError("iteration deadline reached")
        if client.set(key, value, nx=True, ex=300) is not True:
            raise RuntimeError("collision or unconfirmed write")
        t1 = clock()
        actual = client.get(key)
        t2 = clock()
        if actual != value:
            raise RuntimeError("missing or incorrect read")
        writes.append(t1 - t0)
        reads.append(t2 - t1)
        if i < 99:
            pause(0.1)
    return {"SET": summary(writes), "GET": summary(reads),
            "commands_per_s": 200e9 / (clock() - start)}


if __name__ == "__main__":
    from ttl_connection import connect_approved
    client = connect_approved("DISPOSABLE CH39 OBSERVABILITY LAB")
    try:
        print(baseline(client))
    finally:
        client.close()
```

The rate includes deliberate pauses and excludes the initial connection check. These samples describe a paced client. They cannot establish peak capacity or production SLO compliance. A failed run requires investigation and cannot be counted as a successful sample. The script prints local evidence only. It does not export the section 66 application counter.

------------------------------------------------------------------------

# Part 77 --- Baseline Record

## 82. Capture

Record start and finish in UTC, target identity, release, sample counts, client rate, command percentiles, cluster metrics and scrape coverage. A roughly ten-second probe can fit between 30-second scrapes. Compare cumulative counts across surrounding scrapes and expect the five-minute rate to dilute a brief burst. If a gauge peak was missed, record it as unobserved.

------------------------------------------------------------------------

# Part 78 --- Latency Distribution Lab

## 83. Client Measurement

Run the following offline in the same directory. Section 81 implements nearest-rank percentiles using the one-based rank ceil(p × n). Inputs are nanoseconds.

```python
from observe39 import summary

values = [1_000_000] * 98 + [50_000_000, 500_000_000]
print(summary(values))
```

For 100 observations, P50 and P95 are 1 ms, P99 is 50 ms, the maximum is 500 ms and the mean is 6.48 ms. Distinguish this exact sample statistic from the histogram estimate in section 15. A hundred samples provide little evidence about a 99.9th percentile.

------------------------------------------------------------------------

# Part 79 --- Connection Churn Lab

## 84. Anti-Pattern Demonstration

Compare ten sequential PINGs through one verified connection with ten sequential fresh TLS connections, one at a time. Close every client in a finally block. Record setup and operation latency separately, with a fixed deadline and no retries. Stop on errors. Compare the establishment counter before and after the exercise.

------------------------------------------------------------------------

# Part 80 --- Pool Saturation Lab

## 85. Controlled

In an isolated client test use a blocking pool of two connections, three workers and a finite acquisition timeout. Hold two leases briefly under a test harness with guaranteed release, then observe the third acquisition. Record wait, timeout and whether any command reached Redis. Release all leases and verify a successful control request.

------------------------------------------------------------------------

# Part 81 --- Memory Growth Lab

## 86. Controlled Dataset

Insert bounded test data and observe:

``` text
used memory
key count
memory %
```

Stop before lab safety threshold.

------------------------------------------------------------------------

# Part 82 --- Expiration Wave Lab

## 87. Synchronized TTL

Model 100 writes at the same instant with a 60-second lifetime, then distribute the lifetimes uniformly over 45–75 seconds. Compare per-second expiry histograms and peak source requests in a simulation. For a live repeat, keep both runs within the lab key budget. Identical relative TTLs on writes spread over time need not produce simultaneous expirations. Scrape resolution and Redis expiry processing affect what is visible.

------------------------------------------------------------------------

# Part 83 --- Eviction Lab

## 88. Dedicated Lab Only

Start with a synthetic cumulative eviction count. Replay the increase in section 22 and verify the expected rate, then reset the counter and check for false spikes. For a live drill use only an isolated, pre-sized cache fixture with explicitly disposable data and fixed byte, request and time limits. Stop at the first observed eviction or safety limit. If eviction never occurs, leave the live case pending. Do not force a shared database toward exhaustion.

------------------------------------------------------------------------

# Part 84 --- Hot-Key / Shard-Skew Lab

## 89. Workload

Generate most requests against one key and compare per-shard/resource
metrics where topology exposes them.

Then distribute requests across many keys.

------------------------------------------------------------------------

# Part 85 --- Large-Value Lab

## 90. Compare

Measure:

``` text
1 KB values
100 KB values
1 MB values
```

within safe lab limits.

Observe:

``` text
network
latency
client CPU
Redis resource usage
```

------------------------------------------------------------------------

# Part 86 --- Retry Amplification Lab

## 91. Controlled Failure

Model 100 logical requests with 20 initial timeouts. With no retries there are 100 attempts. One retry per failed request makes 120. Two retries per failed request, if the first retry also fails, make 140. Compare the attempt-to-request ratio and the final outcome separately. In a live drill use bounded, safe reads with jitter and a shared deadline. Never replay an ambiguous write to produce traffic.

------------------------------------------------------------------------

# Part 87 --- Replication Alert Lab

## 92. HA Lab

Use a simulated replica-down metric and an expected-inventory check first. For a live exercise follow Chapter 35's isolated HA procedure. Verify that a missing replica and a disconnected replica are both detected, then confirm alert resolution only after synchronization and required redundancy are restored.

------------------------------------------------------------------------

# Part 88 --- Backup Alert Lab

## 93. Simulate

Use a lab backup workflow or monitoring test signal to represent a
missed backup.

Verify the alert is based on backup age.

------------------------------------------------------------------------

# Part 89 --- Certificate Alert Lab

## 94. Simulate

Use a disposable certificate/metric with a short remaining validity
period.

Verify expiration alert routing and runbook.

------------------------------------------------------------------------

# Part 90 --- Dashboard Drill

## 95. Operator Exercise

Save this synthetic Prometheus test as `redis-slo-test.yml` beside `redis-slo.yml`. Run `promtool test rules redis-slo-test.yml`. The east region has a sustained 2% bad-event ratio. West has 0.1%. Expect exactly one east alert at minute 65.

```yaml
rule_files:
  - redis-slo.yml
evaluation_interval: 30s
tests:
  - interval: 1m
    input_series:
      - series: 'app_redis_operations_total{service="orders",region="east",outcome="bad"}'
        values: '0+200x65'
      - series: 'app_redis_operations_total{service="orders",region="east",outcome="good"}'
        values: '0+9800x65'
      - series: 'app_redis_operations_total{service="orders",region="west",outcome="bad"}'
        values: '0+10x65'
      - series: 'app_redis_operations_total{service="orders",region="west",outcome="good"}'
        values: '0+9990x65'
    alert_rule_test:
      - eval_time: 65m
        alertname: RedisDependentServiceFastBurn
        exp_alerts:
          - exp_labels:
              service: orders
              region: east
              severity: page
              owner: application-oncall
            exp_annotations:
              summary: "Redis-dependent requests exceed both burn thresholds"
              runbook: "Chapter 39, sections 77 and 115"
```

This fixture checks alert evaluation only. For the dashboard exercise, give the operator a separate synthetic incident and ask them to identify the affected region, impact, likely layer, next diagnostic action and runbook. Confirm delivery and resolution through the lab receiver independently.

------------------------------------------------------------------------

# Part 91 --- Failure Injection

## 96. Failure 1 --- High Client Latency

Inject controlled delay or contention and verify P95/P99 alerting.

## 97. Failure 2 --- Pool Exhaustion

Saturate a small lab connection pool and verify client-side monitoring.

## 98. Failure 3 --- Connection Churn

Create bounded repeated connections and verify connection-rate
visibility.

## 99. Failure 4 --- Memory Pressure

Approach a safe lab memory threshold and verify capacity alerting.

## 100. Failure 5 --- Eviction Spike

Generate bounded eviction and verify rate-based detection.

## 101. Failure 6 --- Expiration Storm

Expire many lab keys together and verify expiration-rate visibility.

## 102. Failure 7 --- Hot Shard

Generate skewed workload and verify shard-level detection.

## 103. Failure 8 --- Replication Degradation

Use the section 92 simulation or approved isolated HA drill. Confirm missing-replica coverage and the recovery signal.

## 104. Failure 9 --- Missing Metrics

Stop one lab scrape/export path and verify monitoring-of-monitoring
alerting.

## 105. Failure 10 --- Retry Storm

Replay section 91's attempt counts in a fixture. Verify the amplification panel rises to 1.4 attempts per logical request and check that retry counts do not inflate the SLO denominator.

------------------------------------------------------------------------

# Part 92 --- Troubleshooting

## 106. Application Latency High, Redis CPU Normal

Check:

``` text
connection-pool wait
network
DNS
TLS
retries
large responses
client CPU
```

------------------------------------------------------------------------

## 107. Redis CPU High

Check:

``` text
ops/sec
command mix
hot keys
large values
one hot shard
background operations
```

------------------------------------------------------------------------

## 108. Memory Rising

Check:

``` text
key growth
value growth
TTL coverage
persistent keys
large keys
workload changes
```

------------------------------------------------------------------------

## 109. Evictions Rising

Check:

``` text
memory limit
working-set growth
TTL
value sizes
hot data
policy
```

Then correlate with hit ratio and source load.

------------------------------------------------------------------------

## 110. Latency High on One Shard

Check:

``` text
hot keys
hash-tag concentration
tenant skew
big values
per-shard traffic
```

------------------------------------------------------------------------

## 111. Connection Count Spiking

Check:

``` text
deployment
autoscaling
reconnect storm
connection leak
connection-per-request
```

------------------------------------------------------------------------

## 112. Timeouts Rising but Redis Latency Low

Check:

``` text
client pool
network
application deadlines
DNS
TLS handshake
retry behavior
```

------------------------------------------------------------------------

## 113. Metrics Missing

Check:

``` text
metrics endpoint
exporter/integration
authentication
TLS
network
scrape configuration
monitoring backend
```

------------------------------------------------------------------------

## 114. Alert Fires but No User Impact

Determine whether the alert represents:

``` text
future risk
poor threshold
short harmless spike
wrong aggregation
```

Tune carefully rather than deleting useful protection.

------------------------------------------------------------------------

# Part 93 --- Production Runbooks

## 115. Runbook --- Redis Latency Alert

``` text
1. Confirm application impact.
2. Check P50/P95/P99.
3. Check client pool wait/timeouts.
4. Check database ops/sec.
5. Check per-shard CPU/latency.
6. Check memory/evictions.
7. Check network.
8. Check recent changes.
9. Mitigate identified bottleneck.
10. Confirm latency returns to baseline.
```

------------------------------------------------------------------------

## 116. Runbook --- Memory Pressure

``` text
1. Confirm memory trend.
2. Check headroom.
3. Check eviction/OOM behavior.
4. Identify key/value growth.
5. Check TTL coverage.
6. Check big keys.
7. Protect application/source.
8. Apply approved capacity/data fix.
9. Verify stabilization.
10. Update forecast/threshold.
```

------------------------------------------------------------------------

## 117. Runbook --- Connection Saturation

``` text
1. Confirm server connections.
2. Check client pool utilization.
3. Check pool wait/timeouts.
4. Check connection creation rate.
5. Identify reconnect/deployment event.
6. Stop connection-per-request behavior.
7. Apply bounded pool/backpressure.
8. Verify Redis capacity.
9. Confirm recovery.
10. Update connection budget.
```

------------------------------------------------------------------------

## 118. Runbook --- Hot Shard

``` text
1. Identify saturated shard.
2. Compare peer shards.
3. Check traffic distribution.
4. Identify hot key/key family.
5. Check hash tags.
6. Check tenant skew.
7. Reduce/redistribute workload safely.
8. Validate latency recovery.
9. Add workload-skew monitoring.
10. Review data model.
```

------------------------------------------------------------------------

## 119. Runbook --- Monitoring Blind Spot

``` text
1. Confirm missing telemetry.
2. Determine affected metrics/regions.
3. Check scrape/export path.
4. Check authentication/TLS/network.
5. Restore monitoring.
6. Validate alert pipeline.
7. Review incident period using alternate evidence.
8. Confirm dashboards current.
9. Add meta-monitoring if missing.
10. Document blind-spot duration.
```

------------------------------------------------------------------------

# Part 94 --- Dashboard Design Template

## 120. Service Overview

``` text
Application availability:
Redis-dependent error rate:
Redis P95/P99:
Ops/sec:
Connections:
Memory:
Evictions/sec:
Replication:
Recent deployments:
Active incidents:
```

------------------------------------------------------------------------

# Part 95 --- Alert Definition Template

## 121. Fields

``` text
Alert name:
Service/database:
Signal:
Threshold:
Duration:
Severity:
User impact:
Risk:
Owner:
Dashboard:
Runbook:
Expected action:
Auto-resolution:
Test date:
```

------------------------------------------------------------------------

# Part 96 --- SLO Definition Template

## 122. Fields

``` text
Service:
Redis dependency:
SLI:
Good event:
Bad event:
SLO target:
Measurement window:
Latency target:
Availability target:
Exclusions:
Error budget:
Fast-burn alert:
Slow-burn alert:
Owner:
Review cadence:
```

------------------------------------------------------------------------

# Part 97 --- Baseline Template

## 123. Record

| Signal | Unit and scope | Normal | Peak | Alert or capacity limit |
| --- | --- | --- | --- | --- |
| Application P50, P95, P99 | ms per service and region | TBD | TBD | TBD |
| Endpoint reads and writes | requests/s per database | TBD | TBD | TBD |
| Busiest shard CPU | % on documented CPU scale | TBD | TBD | TBD |
| Memory and headroom | bytes per shard and node | TBD | TBD | TBD |
| Client pool wait | ms per workload | TBD | TBD | TBD |
| Network in and out | bytes/s per node | TBD | TBD | TBD |
| Evictions and expirations | keys/s per database | TBD | TBD | TBD |

Replace TBD with measured values. Record the time window, scrape job, sample coverage and owner for every baseline.

------------------------------------------------------------------------

# Part 98 --- Incident Evidence Template

## 124. Timeline

``` text
Incident:
Database:
Start:
End:
User impact:
Application latency:
Redis latency:
Error rate:
Ops/sec:
Memory:
Evictions:
Connections:
Hot shard:
Replication:
Network:
Deployment/change:
Mitigation:
Recovery:
```

------------------------------------------------------------------------

# Part 99 --- Capacity Review

## 125. Questions

``` text
What is current peak?
What is normal headroom?
What is growth rate?
Can one shard saturate before database average?
Can failover workload fit?
Can reconnect traffic fit?
When will capacity threshold be reached?
```

------------------------------------------------------------------------

# Part 100 --- Alert Review

## 126. Monthly/Periodic

For each alert ask:

``` text
Did it fire?
Was it actionable?
Was it too late?
Was it noisy?
Did it have a runbook?
Did the owner respond correctly?
```

------------------------------------------------------------------------

# Part 101 --- Production Acceptance Checklist

## 127. Observability Engineering

-   [ ] Application Redis latency monitored.
-   [ ] P50/P95/P99 available.
-   [ ] Redis-dependent error rate monitored.
-   [ ] Retry rate monitored.
-   [ ] Client pool utilization monitored.
-   [ ] Pool wait/timeouts monitored.
-   [ ] Database ops/sec monitored.
-   [ ] Network throughput monitored.
-   [ ] Memory usage/headroom monitored.
-   [ ] Eviction rate monitored.
-   [ ] Expiration rate monitored.
-   [ ] Cache hit/miss monitored where applicable.
-   [ ] Source amplification monitored where applicable.
-   [ ] Connection count/rate monitored.
-   [ ] Node CPU/memory/network monitored.
-   [ ] Per-shard metrics available where supported.
-   [ ] Hot-shard detection implemented.
-   [ ] Replication health monitored.
-   [ ] Persistence monitored where enabled.
-   [ ] Backup age monitored.
-   [ ] Active-Active health monitored where applicable.
-   [ ] Certificate expiration monitored.
-   [ ] Prometheus/monitoring integration validated.
-   [ ] Dashboard time windows standardized.
-   [ ] Deployment/change markers available.
-   [ ] Alerts have owners.
-   [ ] Alerts have runbooks.
-   [ ] SLI/SLO defined for critical services.
-   [ ] Error-budget alerting designed where applicable.
-   [ ] Monitoring pipeline itself monitored.
-   [ ] Failure drills completed.
-   [ ] Incident evidence template adopted.

------------------------------------------------------------------------

# Knowledge Validation

## 128. Questions

1.  What is the difference between monitoring and observability?
2.  What are the four golden signals?
3.  Why is Redis "UP" insufficient?
4.  Why should application Redis metrics be monitored?
5.  Why should connection-pool metrics be monitored?
6.  Why can cluster averages hide incidents?
7.  Why are latency percentiles better than average alone?
8.  What is tail latency?
9.  Why should latency be decomposed by layer?
10. Why monitor bytes/sec as well as ops/sec?
11. Why is memory headroom necessary?
12. Why should eviction be monitored as a rate?
13. What can an expiration spike indicate?
14. What is cache source amplification?
15. What causes reconnect storms?
16. Why should errors be classified?
17. How can retries amplify incidents?
18. Which replication signals matter?
19. Why monitor backup age?
20. How can a hot shard be detected?
21. Why avoid raw Redis keys as metric labels?
22. What makes a useful Grafana dashboard?
23. What makes an alert actionable?
24. What is an SLI?
25. What is an SLO?
26. What is an error budget?
27. What is burn rate?
28. Why overlay deployment markers?
29. What is monitoring-of-monitoring?
30. What must pass before Redis observability is production-ready?

------------------------------------------------------------------------

# Hands-On Acceptance Checklist

## 129. Lab Completion

Keep mocked tests, synthetic fixtures and live results separate. Attach evidence for each completed check.

-   [ ] Generated baseline workload.
-   [ ] Recorded latency percentiles.
-   [ ] Recorded ops/sec.
-   [ ] Recorded memory.
-   [ ] Recorded connections.
-   [ ] Recorded CPU/network.
-   [ ] Compared mean vs P99.
-   [ ] Tested connection churn.
-   [ ] Tested pool saturation.
-   [ ] Tested memory growth.
-   [ ] Tested expiration wave.
-   [ ] Tested TTL jitter comparison.
-   [ ] Tested bounded eviction.
-   [ ] Tested hot-key/shard skew.
-   [ ] Tested large-value impact.
-   [ ] Tested retry amplification.
-   [ ] Tested replication alert.
-   [ ] Tested backup-age alert.
-   [ ] Tested certificate-expiration alert.
-   [ ] Performed dashboard drill.
-   [ ] Completed ten failure scenarios.
-   [ ] Completed troubleshooting.
-   [ ] Reviewed five production runbooks.
-   [ ] Completed dashboard template.
-   [ ] Completed alert template.
-   [ ] Completed SLO template.
-   [ ] Completed production acceptance checklist.

------------------------------------------------------------------------

# 130. Lab Cleanup

Stop test clients and remove any temporary faults. Confirm routing, redundancy, freshness and notification delivery. Let the section 81 keys expire. Review the lab inventory before removing only the dedicated test job, fixtures, dashboards, rules and receiver. Preserve sanitized results and verify production monitoring remains unchanged. Stop if ownership is ambiguous.

------------------------------------------------------------------------

# 131. Key Takeaways

1.  Redis observability must cover applications, clients, databases,
    shards, nodes, network, and storage.
2.  Process/database availability alone does not prove user-facing
    health.
3.  Latency, traffic, errors, and saturation provide a strong
    operational foundation.
4.  Application-visible Redis metrics should lead incident
    investigation.
5.  Connection-pool wait can look like Redis latency.
6.  P95/P99 reveal problems hidden by averages.
7.  Cluster averages can hide a saturated shard.
8.  Network bytes/sec matters in addition to operations/sec.
9.  Memory headroom protects failover and workload spikes.
10. Evictions and expirations should be monitored as rates.
11. Cache incidents should be correlated with source load.
12. Connection churn and reconnect storms require dedicated telemetry.
13. Retry metrics reveal hidden traffic amplification.
14. Replication, persistence, and backup are separate reliability
    signals.
15. Hot-shard detection requires per-shard comparison where supported.
16. Monitoring labels must avoid uncontrolled key-level cardinality.
17. Dashboards should support investigation, not display metrics
    indiscriminately.
18. Alerts should represent user impact or meaningful reliability risk.
19. Every production alert should have an owner and runbook.
20. SLIs measure reliability and SLOs define targets.
21. Error budgets quantify allowed unreliability.
22. Burn-rate alerts connect incidents to SLO consumption.
23. Deployment/change markers accelerate root-cause analysis.
24. The monitoring system itself must be monitored.
25. Production observability is proven through baselines, dashboards,
    actionable alerts, SLOs, failure drills, and incident-ready
    runbooks.

------------------------------------------------------------------------

# 132. References

Match endpoints, metric semantics and rule syntax to the deployed releases.

- [Redis Software monitoring v2 and scrape topology](https://redis.io/docs/latest/operate/rs/monitoring/metrics_stream_engine/)
- [Redis Software Prometheus v2 metric catalog](https://redis.io/docs/latest/operate/rs/references/metrics/prometheus-metrics-v2/)
- [Redis v1 to v2 migration and PromQL examples](https://redis.io/docs/latest/operate/rs/monitoring/metrics_stream_engine/prometheus-metrics-v1-to-v2/)
- [Prometheus query functions](https://prometheus.io/docs/prometheus/latest/querying/functions/)
- [Prometheus alerting rules](https://prometheus.io/docs/prometheus/latest/configuration/alerting_rules/)
- [Prometheus rule unit tests](https://prometheus.io/docs/prometheus/latest/configuration/unit_testing_rules/)
- [Google SRE Workbook on SLO alerts](https://sre.google/workbook/alerting-on-slos/)
- [Prometheus histograms and summaries](https://prometheus.io/docs/practices/histograms/)
- [Redis slow log timing and output](https://redis.io/docs/latest/commands/slowlog-get/)

------------------------------------------------------------------------

# Next Chapter

[Chapter 40 — Redis Enterprise Performance Troubleshooting & Production Incident Engineering](40-redis-enterprise-performance-troubleshooting-production-incident-engineering.md)

Chapter 40 will turn the metrics and concepts from the previous chapters
into a structured incident workflow covering:

-   high latency
-   high CPU
-   memory pressure
-   eviction storms
-   connection exhaustion
-   hot keys
-   big keys
-   shard imbalance
-   network saturation
-   replication lag
-   persistence pressure
-   client-side bottlenecks
-   retry storms
-   application correlation
-   evidence collection
-   mitigation
-   root-cause isolation
-   production incident runbooks
-   post-incident validation
