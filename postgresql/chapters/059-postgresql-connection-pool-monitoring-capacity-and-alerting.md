# Chapter 059 — PostgreSQL Connection Pool Monitoring, Capacity and Alerting

**Track:** PostgreSQL DBRE/SRE · **Baseline:** PostgreSQL 18 and versioned PgBouncer · **Status:** [Partial PostgreSQL 18.7 results and remaining checks](../REVIEW-051-060.md)

## 1. Mission

Build actionable, low-noise observability for PostgreSQL connections, PgBouncer queues, and application connection acquisition. Translate the incident patterns in [Chapter 058 — Pool Saturation and Recovery](058-postgresql-connection-pool-saturation-timeouts-and-recovery.md) into dashboards, capacity forecasts, alerts, and response runbooks.

## 2. Observe all three layers

| Layer | Question | First evidence |
|---|---|---|
| Application | Can a request borrow a connection? | Checkout duration, pending borrowers, failures and retries |
| PgBouncer | Can an accepted query obtain a server? | Waiting clients, oldest wait and linked servers per pool |
| PostgreSQL | What is holding each backend? | Client counts, transaction age, blockers, CPU and I/O |

A database can have free connection slots while requests wait at an undersized application pool or a PgBouncer per-user pool. Conversely, a pooler can show low queue depth while direct clients exhaust PostgreSQL slots. Collect correlated timestamps and endpoint labels.

## 3. SLIs and operational signals

| Signal | Definition | Why it matters |
|---|---|---|
| PostgreSQL backend utilization | Application client backends / budget for those same clients | Detect headroom loss |
| PgBouncer waiting clients | `cl_waiting` by pool | Immediate queue pressure |
| PgBouncer queue age | Longest waiting client, where exported | User-visible latency risk |
| PgBouncer server utilization | Linked servers / configured finite pool ceiling, labeled as a planning ratio | Distinguish idle vs saturated |
| Application acquisition latency | p50/p95/p99 time to acquire connection | Detect upstream pool bottleneck |
| Connection errors | Failed logins, connection limits, TCP/TLS errors | Availability and security |
| Long transaction count | Transactions older than workload threshold | Backends held unnecessarily |
| Connection churn | New connections/sec and disconnects/sec | Reconnect storms and overhead |
| Pooler scrape health | Exporter success / last successful scrape | Detect telemetry gaps |

### Match the numerator to the budget

Suppose 200 total slots include 3 superuser and 5 privileged reserves. Hold back 20 more for operational headroom and 12 for other direct users. The application budget is 160. Count 112 pooled and 16 direct application backends against it. Utilization is 128 / 160 = 80%, leaving 32 planned application slots. Adding the 12 other users again would overstate application pressure. Track total client backends against the server limit separately, including the observer.

Use an approved mapping of database, login and route to classify sessions. A client can set application_name and a forced server login can merge identities. If classification is ambiguous, show unclassified counts and investigate before claiming headroom. A missing or nonpositive budget makes the ratio unavailable. Alert on configuration gaps separately.

## 4. Read-only PostgreSQL inspection

```sql
SELECT current_setting('max_connections')::int AS max_connections,
       current_setting('superuser_reserved_connections')::int AS superuser_reserved,
       current_setting('reserved_connections')::int AS reserved;

SELECT datname,usename,application_name,state,count(*) AS sessions
FROM pg_stat_activity WHERE backend_type='client backend' GROUP BY 1,2,3,4 ORDER BY sessions DESC;

SELECT pid,datname,usename,application_name,state,wait_event_type,wait_event,
       clock_timestamp()-xact_start AS xact_age
FROM pg_stat_activity
WHERE backend_type='client backend' AND pid<>pg_backend_pid()
  AND xact_start IS NOT NULL ORDER BY xact_start LIMIT 20;
```

Use a fresh, short transaction per sample. In a long observer transaction now() remains fixed at transaction start. clock_timestamp() advances, but cached activity data can still be stale until the observer ends its transaction.

Use [Chapter 059 SQL](../labs/sql/059-monitoring.sql) for a repeatable baseline. Some details of other users' sessions require monitoring privileges such as `pg_read_all_stats`; do not grant SUPERUSER to exporters.

## 5. PgBouncer administrative signals

Run each command separately in the PgBouncer administrative database using a restricted observer.

```sql
SHOW VERSION;
SHOW POOLS;
SHOW STATS;
SHOW DATABASES;
SHOW CLIENTS;
SHOW SERVERS;
```

- SHOW POOLS is per alias and user on one instance. cl_active includes idle clients, and sv_active counts linked servers even during idle transactions. Shared user or database caps can constrain a pool before it reaches its nominal ceiling. Record ordinary and reserve limits separately.
- Where supported, convert oldest wait to seconds as maxwait + maxwait_us / 1,000,000. Confirm whether the exporter already combines these fields. Compare with the query assignment deadline. Oldest wait is a snapshot, not a percentile.
- SHOW STATS combines users for each database on one instance. Calculate mean assigned wait from the change in total_wait_time divided by the change in total_server_assignment_count and by 1,000,000 for seconds. Require a positive denominator and an uninterrupted counter generation. Clients still waiting or disconnected before assignment may be absent. See the [Chapter 057 worked example](057-pgbouncer-pooling-modes-sizing-and-transaction-compatibility.md).
- For acquisition p99, aggregate compatible histogram bucket rates by service and upper bound before calculating a quantile. Never average per-instance percentiles. Track failed checkouts separately.

## 6. Prometheus and Grafana design

Use a PostgreSQL exporter and a compatible PgBouncer exporter with read-only credentials. Collect labels for cluster, environment, database, pooler instance and pool; avoid unbounded per-PID/client labels in time-series metrics.

Arrange the dashboard in investigation order. Start with request errors and checkout latency, then show the busiest individual pools, database headroom, long transactions, resource pressure and collection health. Display the sample time on each source. Keep pool users bounded to approved service identities.

### Distinguish a busy fleet from one persistent queue

Suppose user A waits for three minutes, followed by user B for three minutes. An instance total can stay positive for six minutes. A five-minute per-pool alert should stay quiet. Use the fleet sum as a separate panel.

```promql
sum by (environment, cluster, instance) (
  pgbouncer_pools_cl_waiting{job="pgbouncer"}
)
```

The [sample rules](../labs/monitoring/059-alerts.example.yml) retain environment, cluster, instance, database alias and user on the queue alert. A positive result for the same label set at every one-minute evaluation from minute zero through minute five fires at minute five. A zero or missing result resets the pending period. The rule measures sampled queue persistence. Different clients can be waiting at successive evaluations, and short events between samples can be missed.

### Detect missing telemetry

Supply ch059_expected_pool independently of the exporter, one series valued 1 per continuously expected pool. Exclude pools that legitimately disappear when idle. Match the same environment, cluster and instance on the scrape target, inventory and queue gauge. Require one authoritative target per instance. Map database and user labels consistently. Prometheus external labels alone may be absent from local queries.

| Rule | Interpretation |
|---|---|
| PoolQueuePersistent | A pool reports waiting clients for five minutes while its scrape target reports success. |
| PoolTargetUnavailable | An expected instance lacks a successful scrape for three minutes, including after removal from discovery. |
| PoolQueueMetricMissing | A successful target lacks a valid nonnegative gauge for an expected pool for three minutes. |
| PoolInventoryAbsent | No enabled inventory series remains anywhere in the evaluation scope for three minutes. |

The last rule cannot detect partial inventory loss. Compare inventory with deployment records and monitor its refresh age. A successful scrape can still return cached values. Check the exporter's last successful source collection time separately. Staleness markers and lookback affect when a vanished series stops matching. The alert timer starts when the expression first detects the gap. Never turn missing observations into zero. Monitor Prometheus and its notification path independently.

## 7. Alert policy for initial calibration

| Severity | Example trigger | Required action |
|---|---|---|
| Warning | Backend utilization >75% of application budget for 10 min | Check pool growth, direct clients and forecasts |
| Critical | Backend utilization >90% for 5 min plus errors/queue | Triage active incident; preserve admin access |
| Warning | PgBouncer waiting clients persist for 5 min | Inspect long transactions and pool caps |
| Critical | Waiting age exceeds application SLO or acquisition timeouts rise | Apply recovery runbook |
| Warning | Long transactions exceed workload-specific threshold | Identify owners and blockers |
| Critical | Exporter/collector missing during incident | Restore observability; do not treat missing as healthy |

The example file implements queue and telemetry warnings only. Add impact-based alerts against your own service metrics. Tune thresholds using at least several normal peak periods, deployment spikes, maintenance and expected batch jobs. Pair queue alerts with request impact to reduce noise.

## 8. Capacity forecasting

Record daily peak backends, PgBouncer pool counts, replicas, peak active/waiting clients, request concurrency, transaction duration and connection churn. For each destination, sum the effective normal and reserve sizes of every pool that could open simultaneously, then add direct application connections. Compare this with the application budget above. Evaluate shared caps, dormant aliases, failover, canary overlap and rolling restarts. Count each shared pooler once.

In the example, adding two pools of 12 normal and 4 reserve slots consumes the entire 32-slot margin if current demand persists and both fill. A peak observation is only a starting scenario. Recalculate the full configured ceiling and test throughput and latency before scaling.

## 9. Incident response mapping

- **Waiting rises, PostgreSQL CPU low:** inspect locks, long transactions, pool-specific caps and server connection errors.
- **Waiting rises, PostgreSQL CPU high:** reduce concurrency, pause noncritical jobs, optimize slow queries; increasing pool size may worsen overload.
- **App acquisition timeouts, PgBouncer idle:** inspect app connection leaks, thread starvation and local pool limits.
- **Backend slots near limit, PgBouncer not full:** identify direct clients, additional poolers, deployment replicas and stale sessions.
- **Missing metrics:** verify exporter auth, target discovery, scrape errors and label changes before interpreting dashboards.

Use targeted cancellation/termination only after confirming process ownership and transaction impact. Document before/after metrics and rollback.

## 10. Hands-on acceptance lab

The [Chapter 059 lab](../labs/059-postgresql-connection-pool-monitoring-capacity-and-alerting-lab.md) includes SQL baseline collection, PgBouncer administrative snapshots, dashboard design, sample alert rules, synthetic short-lived queue tests and an alert acceptance worksheet.

**Acceptance:** all three layers observable, capacity denominators correct, alerts distinguish sustained from transient pressure, on-call runbooks actionable and missing telemetry detected.

## References

- [Transaction and wall-clock timestamps](https://www.postgresql.org/docs/18/functions-datetime.html)

- [PostgreSQL monitoring statistics](https://www.postgresql.org/docs/18/monitoring-stats.html)
- [PostgreSQL connection settings](https://www.postgresql.org/docs/18/runtime-config-connection.html)
- [PgBouncer usage](https://www.pgbouncer.org/usage.html)
- [PgBouncer configuration](https://www.pgbouncer.org/config.html)
- [Prometheus rule unit testing](https://prometheus.io/docs/prometheus/latest/configuration/unit_testing_rules/)
- [PromQL set operators](https://prometheus.io/docs/prometheus/latest/querying/operators/)
- [PromQL functions](https://prometheus.io/docs/prometheus/latest/querying/functions/)
- [Prometheus staleness](https://prometheus.io/docs/prometheus/latest/querying/basics/)
- [Prometheus alerting rules](https://prometheus.io/docs/prometheus/latest/configuration/alerting_rules/)
- [PostgreSQL 18 · `current_setting`](https://www.postgresql.org/docs/18/functions-admin.html#FUNCTIONS-ADMIN-SET-TABLE)

[Previous · 058](058-postgresql-connection-pool-saturation-timeouts-and-recovery.md) · [Course index](../README.md) · [Lab 059](../labs/059-postgresql-connection-pool-monitoring-capacity-and-alerting-lab.md) · [Next · 060 — PostgreSQL Connection Pooling and Availability Acceptance Project](060-postgresql-connection-pooling-and-availability-acceptance-project.md)
