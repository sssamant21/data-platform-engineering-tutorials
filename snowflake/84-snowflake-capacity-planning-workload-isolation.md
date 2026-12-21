# Chapter 84 — Snowflake Capacity Planning & Workload Isolation

## 84.1 Overview

A patient lookup, a batch transformation and a dashboard refresh can share data while requiring different compute capacity. Start by agreeing on acceptable latency, completion deadlines and cost for each workload. Test whether those targets still hold during peak overlap.

Use 84.16 to diagnose delay, 84.32–84.34 to forecast demand and 84.63–84.76 to reconcile performance with cost. Sections 84.89–84.94 walk through an illustrative isolation decision.

## 84.2 Capacity Planning Goals

A production capacity plan should answer:

```text
What workloads exist?
How much compute do they require?
How concurrent are they?
What are their SLAs?
When do they run?
How fast are they growing?
Which workloads can safely share compute?
How much headroom is required?
What does the capacity cost?
```

## 84.3 Snowflake capacity model

For conventional virtual warehouses, start with the arrival pattern and work per request. Measure query fan-out, bytes scanned, pruning, spill, retries and simultaneous requests. Repeat the measurement under the projected mix. Two workloads scanning the same database can require very different compute.

Track serverless Snowpipe, serverless tasks and other managed services separately. Their usage cannot be estimated by assigning them a virtual warehouse size.

## 84.4 Workload Inventory

Start by identifying every significant Snowflake workload.

Example:

```text
Patient360 API
EMPI ETL
Clinical analytics
Finance BI
Ad-hoc analytics
Data science
Snowpipe ingestion
Scheduled exports
Data quality
Maintenance
```

## 84.5 Workload Classification

Classify each workload.

```text
Interactive application
Batch ETL
ELT transformation
BI/dashboard
Ad-hoc analytics
Data science
Ingestion
Operational monitoring
Administration
```

Different workloads have different capacity requirements.

## 84.6 Workload Profile

For each workload capture:

```text
Owner
Environment
Service
Warehouse
Role
Query tag
Query volume
Concurrency
Query duration
Data scanned
Schedule
SLA
Growth rate
Criticality
Cost center
```

Also record warehouse type/generation, active clusters, effective runtime, peak arrival rate (queries per second), read/write mix, retry/error rate, cache characteristics, cost allocation method, dependencies and recovery requirements. Use workload-specific tests, not generic customer size tiers.

## 84.7 SLA First

Capacity planning begins with business requirements.

Example:

```text
Patient360 API
P95 response < 5 sec

EMPI ETL
Complete within 45 min

BI dashboards
P95 < 10 sec
```

Without an SLA, there is no objective definition of sufficient capacity.

## 84.8 Interactive vs Batch

Interactive workload:

```text
User waiting
Low latency required
Unpredictable arrival
Sensitive to queueing
```

Batch workload:

```text
Scheduled
High throughput
Longer latency acceptable
Often resource intensive
```

These workloads should not automatically share the same warehouse.

## 84.9 Shared warehouse risk

When an ETL job starts on the same warehouse as an API, a burst of dashboard queries may leave little capacity for new API requests. Compare the API’s overload wait and execution times with and without that overlap. A simultaneous increase in transaction blocking requires a separate investigation.

## 84.10 Workload isolation

Test routing the API to PATIENT360_APP_PROD_WH while ETL and BI stay on the original warehouse. Measure all three workloads. If ETL and BI still interfere with each other, test a second split. Each additional warehouse introduces a separate lifecycle, cache and potential idle cost.

## 84.11 Benefits of Isolation

Workload isolation provides:

```text
Predictable latency
Reduced noisy-neighbor impact
Independent scaling
Independent suspension
Better cost attribution
Simpler troubleshooting
Smaller incident blast radius
Workload-specific SLAs
```

Warehouse separation isolates compute, not data permissions, transaction locks, shared cloud-services limits or every account-wide dependency. Enforce data access with role grants and approved tenant/environment boundaries. Separate warehouses can still block each other on shared write targets.

## 84.12 Isolation trade-offs

Compare the combined credits of all candidate warehouses with the shared baseline at equivalent successful throughput. Include idle periods, cold starts and retry costs. If staggering one flexible batch resolves the contention while meeting its deadline, include that lower-cost option in the review.

## 84.13 When Sharing Can Be Reasonable

Sharing may be reasonable when workloads:

```text
Have similar SLAs
Have similar usage patterns
Do not create harmful contention
Have predictable concurrency
Have compatible cost ownership
```

Validate with measurements.

## 84.14 When to Separate

Strong candidates for separation include:

```text
Interactive application vs ETL
Production vs development
Critical vs noncritical
BI vs heavy transformation
Ad-hoc vs application
Different business units with independent cost ownership
```

## 84.15 Baseline Before Sizing

Establish:

```text
P50 latency
P95 latency
P99 latency
Execution time
Queue time
Query volume
Peak concurrency
Warehouse credits
Data volume
```

before changing capacity.

## 84.16 Query Timing

Use query history to distinguish execution from queueing.

```sql
SELECT
    QUERY_ID,
    WAREHOUSE_NAME,
    QUERY_TYPE,
    EXECUTION_STATUS,
    TOTAL_ELAPSED_TIME,
    COMPILATION_TIME,
    EXECUTION_TIME,
    QUEUED_OVERLOAD_TIME,
    QUEUED_PROVISIONING_TIME,
    QUEUED_REPAIR_TIME,
    TRANSACTION_BLOCKED_TIME,
    START_TIME
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE START_TIME >= DATEADD('hour', -4, CURRENT_TIMESTAMP())
ORDER BY START_TIME DESC;
```

All timing columns are milliseconds. Historical QUERY_HISTORY can lag up to 45 minutes; use recent Snowsight/Information Schema and application telemetry for active incidents. Capture compilation and repair time if significant, and separate transaction waits from warehouse capacity. Restrict monitoring access and avoid exporting sensitive query text or patient identifiers.

## 84.17 Identify the constraint

If execution time grows while overload wait stays low, compare query profiles, scan volume and spill. If execution stays stable but overload wait grows, inspect concurrent demand. Separate provisioning, repair, compilation and transaction delays before choosing a capacity change.

## 84.18 Scale up

Moving from Small to Medium increases compute per cluster. Record warehouse type and generation because rates and performance differ. Test queries submitted after provisioning completes under comparable cache conditions. An already executing query may finish on its original resources.

## 84.19 Scale Up Use Case

Example:

```text
One large transformation
Queue = 0
Execution = 20 min
```

Test whether a larger warehouse materially reduces execution time.

## 84.20 Scale Up Validation

Do not assume doubling warehouse size halves runtime.

Measure:

```text
Runtime before
Runtime after
Credits before
Credits after
SLA improvement
```

## 84.21 Find the break-even runtime

For a continuous, single-cluster Gen1 standard warehouse run, estimated compute credits equal the hourly rate multiplied by billed minutes divided by 60. Assume billed time equals job runtime with no extra idle or resize time.

| Size | Credits/hour | Runtime | Estimated compute credits |
| --- | ---: | ---: | ---: |
| Medium | 4 | 20 min | 1.3333 |
| Large | 8 | 12 min | 1.6000 |
| Large at break-even | 8 | 10 min | 1.3333 |

Large finishes 40% sooner at 20% higher compute consumption. Its break-even runtime is 20 × 4 / 8 = 10 minutes. If the deadline is 15 minutes, only the measured Large run meets it. If both meet the deadline, compare throughput, reliability and total credits. Verify the rate for your actual generation and use metering for the final decision.

## 84.22 Scale out

A conventional multi-cluster warehouse adds independent clusters to serve concurrent queries. A single query normally runs on one cluster. Multi-cluster warehouses require Enterprise Edition or higher. If unavailable, test separate warehouses, staggered schedules or limits on concurrent submissions.

## 84.23 Scale Out Use Case

Example:

```text
100 concurrent dashboard queries
Execution per query normal
Queue time high
```

Additional concurrency capacity may help.

## 84.24 Select the first experiment

| Observation | First experiment | Watch for |
| --- | --- | --- |
| Long execution, little waiting | Tune SQL, then test a larger cluster | Spill, scan volume and credits per completion |
| High overload wait during bursts | Stagger work or test additional clusters | Startup lag and tail latency |
| A shared batch disrupts the API | Route one workload separately | Combined credits and both deadlines |
| High transaction wait | Coordinate writers using Chapter 81 | Lock release and data correctness |
| High provisioning wait | Revisit suspend and resume behavior | Cold latency and idle credits |
| High compilation time | Compare query shapes using Chapter 83 | Template changes and compilation percentiles |

## 84.25 Warehouse size and workload mix

A 2X-Large warehouse can still queue application queries if a large transformation overlaps with ad-hoc reports. Compare the workload mix at the start of the queue with a healthy interval. Identify which work can move or wait before increasing baseline capacity.

## 84.26 Peak Concurrency

Measure the maximum and percentile concurrency during normal business
hours, peak hours, batch windows, month-end, quarter-end, and special
events.

Measure average simultaneous query activity over fixed time intervals, alongside actual peak outstanding requests from application instrumentation. Query arrivals/hour and connection count are not concurrency. Example historical warehouse load:

```sql
SELECT start_time, end_time, warehouse_name,
       avg_running, avg_queued_load, avg_queued_provisioning, avg_blocked
FROM SNOWFLAKE.ACCOUNT_USAGE.WAREHOUSE_LOAD_HISTORY
WHERE start_time >= DATEADD('day', -7, CURRENT_TIMESTAMP())
ORDER BY start_time, warehouse_name;
```

Each row covers five minutes; load is the sum of time spent in a state divided by interval length. It can exceed 1 and is not CPU utilization. The view may be delayed up to three hours. Its maximum AVG_RUNNING is the largest interval average, not instantaneous peak concurrency.

## 84.27 Average Is Dangerous

```text
Average concurrency = 10
Peak concurrency = 120
```

Sizing only for average load can create severe queueing.

## 84.28 Percentile-Based Planning

Use P50, P95, P99, and peak rather than only averages.

For a first-order steady-state estimate, Little's Law gives mean outstanding requests = average arrival rate × average time in the system. Example: 20 requests/sec × 2 sec = 40 average outstanding requests. Use mean values over a stable interval, consistent units and equivalent system boundaries. This is not peak concurrency, active warehouse execution count or a direct cluster-sizing formula.

## 84.29 Query Volume Trend

Track queries/hour, queries/day, and queries/month by workload.

Growth in query count can become a capacity issue even when individual
SQL remains unchanged.

## 84.30 Separate storage growth from compute demand

Use a consistent role and database scope for repeated snapshots. Replace LAB_DB with the approved database. The following read-only example reports GiB for conventional Snowflake tables. Retain dropped objects in this inventory because they can still incur storage charges.

```sql
SELECT CURRENT_TIMESTAMP() AS snapshot_at, table_catalog, table_schema,
       SUM(active_bytes) / 1073741824.0 AS active_gib,
       SUM(time_travel_bytes) / 1073741824.0 AS time_travel_gib,
       SUM(failsafe_bytes) / 1073741824.0 AS failsafe_gib,
       SUM(retained_for_clone_bytes) / 1073741824.0 AS retained_gib
FROM SNOWFLAKE.ACCOUNT_USAGE.TABLE_STORAGE_METRICS
WHERE table_catalog = 'LAB_DB'
GROUP BY table_catalog, table_schema;
```

The view can lag by 90 minutes. Retained bytes can reflect clone or backup references. Review special storage tiers and Iceberg separately. Compare successive snapshots to measure growth, then check bytes scanned, pruning and spill for the same queries. A single snapshot cannot establish a growth rate. Obtain data-owner and compliance approval before changing retention.

## 84.31 Workload Growth

Capacity planning should model current demand and 3-month, 6-month, and
12-month demand for critical systems.

## 84.32 Simple Growth Model

Example:

```text
Current peak concurrency: 50
Monthly growth:            10%
```

Future demand should be modeled before the current configuration reaches
its operational limit.

Illustrative compound forecast: projected peak = current peak × (1 + monthly growth rate)^months. Round up to whole requests.

| Horizon | Calculation | Forecast peak |
|---|---|---:|
| Now | 50 | 50 |
| 3 months | 50 × 1.10^3 | 67 |
| 6 months | 50 × 1.10^6 | 89 |
| 12 months | 50 × 1.10^12 | 157 |

This is a scenario, not a prediction or a linear warehouse sizing rule. Model low/base/high growth, changes in data size and query mix, seasonality, SLA changes and forecast error. Re-run load tests at future demand points.

## 84.33 Headroom

Do not operate critical production workloads continuously at maximum
observed capacity.

Headroom protects against:

```text
Traffic spikes
Batch overlap
Unexpected queries
Business growth
Retry storms
Failover conditions
Deployment events
```

## 84.34 Calculate required headroom

Define sustainable capacity as the highest tested concurrency that meets latency, throughput, correctness, error and cost targets for the agreed duration and mix. If the tested ceiling is 100 requests and demand is 80, the unused share is 20% of capacity.

For the forecast in 84.32, round projected requests up first. Divide that whole-request forecast by the usable fraction of capacity and round up again. Try this read-only exercise.

```sql
WITH horizons AS (
    SELECT 0 AS months_ahead
    UNION ALL SELECT 3
    UNION ALL SELECT 6
    UNION ALL SELECT 12
), forecast AS (
    SELECT months_ahead,
           CEIL(50 * POWER(1.10, months_ahead)) AS peak_requests,
           0.20 AS reserve_fraction
    FROM horizons
)
SELECT months_ahead, peak_requests,
       CASE WHEN reserve_fraction >= 0 AND reserve_fraction < 1
            THEN CEIL(peak_requests / NULLIF(1.0 - reserve_fraction, 0))
       END AS required_test_capacity
FROM forecast
ORDER BY months_ahead;
```

| Months ahead | Forecast peak requests | Required capacity for 20% reserve |
| ---: | ---: | ---: |
| 0 | 50 | 63 |
| 3 | 67 | 84 |
| 6 | 89 | 112 |
| 12 | 157 | 197 |

At six months, multiplying 89 by 1.2 and rounding up gives 107. That leaves only 18/107, or 16.8%, unused. Test 112 concurrent requests to demonstrate the requested reserve. These are workload test targets. They do not specify cluster counts or CPU utilization.

## 84.35 Burst Capacity

Interactive workloads often experience bursts.

```text
Normal concurrency: 15
Short burst:        80
```

Design for the SLA during realistic bursts.

## 84.36 Sustained Growth

If concurrency grows:

```text
20, 30, 50 and finally 70 concurrent requests
```

over several months, temporary scaling is not a long-term capacity
strategy.

Review architecture.

## 84.37 Scheduling

Bad:

```text
01:00 EMPI ETL
01:00 Claims ETL
01:00 BI refresh
01:00 Data quality
01:00 Export
```

## 84.38 Schedule Staggering

Better where dependencies allow:

```text
01:00 EMPI ETL
01:15 Claims ETL
01:30 Data quality
01:45 BI refresh
02:00 Export
```

## 84.39 Dependency-Aware Scheduling

Do not stagger blindly.

Respect data dependencies, SLA deadlines, downstream consumers, and
recovery windows.

## 84.40 Query tagging

In a fresh disposable lab session, select one stable tag for the workload. Run a representative read-only query before removing the override.

```sql
SHOW PARAMETERS LIKE 'QUERY_TAG' IN SESSION;
ALTER SESSION SET QUERY_TAG = 'env=lab;service=patient360;workload=api';
-- Alternative in a separate ETL session:
-- ALTER SESSION SET QUERY_TAG = 'env=lab;service=empi;workload=etl';
SELECT CURRENT_WAREHOUSE();
ALTER SESSION UNSET QUERY_TAG;
```

The context query verifies routing and may use no warehouse compute. Close the test session on failure. Restore any previous explicit tag before reusing pooled connections. Never include patient data, credentials or request payloads. Tags support attribution. Warehouse grants and connection settings control routing.

## 84.41 Service Accounts

Use workload-specific identities.

```text
SVC_PATIENT360
SVC_EMPI_ETL
SVC_BI
SVC_DATA_QUALITY
```

This improves security, attribution, monitoring, and troubleshooting.

## 84.42 Warehouse Ownership

Every warehouse should have owner, purpose, workloads, SLA, size,
scaling model, cost center, resource monitor, and runbook.

## 84.43 Warehouse Naming

Good:

```text
PATIENT360_APP_PROD_WH
EMPI_ETL_PROD_WH
BI_PROD_WH
```

Avoid:

```text
WH1
WH_NEW
TEMP_WH
```

for long-lived production resources.

## 84.44 Warehouse Lifecycle

Capacity planning includes `AUTO_SUSPEND` and `AUTO_RESUME`, not only
size.

## 84.45 Auto-Suspend

Set auto-suspend according to workload behavior.

Too long creates idle credits. Too short can create frequent resume
cycles and potential startup latency.

A warehouse start/resume incurs a 60-second minimum compute charge, then per-second billing. Suspension also discards warehouse-local cache. Test warm and cold query latency, billed idle time and resume frequency before selecting the timeout.

## 84.46 Auto-Resume

For workloads requiring automatic availability, configure auto-resume
appropriately and measure resume/provisioning impact against SLA.

## 84.47 Provisioning Time

Monitor:

```text
QUEUED_PROVISIONING_TIME
```

If it becomes material, warehouse lifecycle configuration may need
review.

## 84.48 Inspect multi-cluster configuration

Replace LAB_WH with the authorized warehouse name. Inspect the exact target row because underscores in a LIKE pattern can match other characters.

```sql
SHOW WAREHOUSES LIKE 'LAB_WH';
SHOW PARAMETERS LIKE 'MAX_CONCURRENCY_LEVEL' IN WAREHOUSE LAB_WH;
SHOW PARAMETERS LIKE 'STATEMENT_QUEUED_TIMEOUT_IN_SECONDS' IN WAREHOUSE LAB_WH;
```

Record size, started clusters, minimum and maximum clusters, scaling policy, auto-suspend and auto-resume. Use warehouse events in Chapter 82 for historical changes. The configured maximum alone cannot establish how many clusters actually served a burst.

## 84.49 Minimum Clusters

A larger minimum can reduce some scale-out responsiveness concerns but
increases baseline compute consumption.

Choose based on workload requirements.

The configured minimum applies while the warehouse is started, not while suspended. If MIN_CLUSTER_COUNT equals MAX_CLUSTER_COUNT, the warehouse uses maximized mode. Otherwise it uses auto-scale mode. Extra baseline clusters consume credits even if they are idle.

## 84.50 Maximum Clusters

Maximum cluster count limits concurrency scale-out and cost exposure.

Do not choose it arbitrarily.

## 84.51 Scaling Policy

Choose scaling behavior based on latency tolerance, concurrency pattern,
SLA, and cost tolerance.

Validate with actual workload tests.

For standard multi-cluster warehouses in auto-scale mode, STANDARD (default) prioritizes queue responsiveness; ECONOMY can tolerate waiting to avoid starting clusters without enough estimated work. Scaling policy does not apply in maximized mode. Test provisioning lag and the maximum cluster ceiling rather than assuming guaranteed zero queueing.

## 84.52 Application connection pools

Twenty-five pods with up to 20 connections each can open 500 connections. Measure active checkouts, requests waiting for a connection and statements submitted per request before estimating downstream concurrency.

## 84.53 Sessions Are Not Queries

A connection/session does not necessarily mean a running query.

Still, application pool configuration influences potential concurrency.

## 84.54 Kubernetes autoscaling

At 20 connections per pod, scaling from five to 50 pods raises the pool ceiling from 100 to 1,000. Check startup discovery volume, rolling deployment overlap and the global submission limit before increasing replicas.

## 84.55 Autoscaling Coordination

Application teams and data platform teams should jointly define:

```text
Max application replicas
Connection pool limits
Request concurrency
Snowflake concurrency expectations
Retry policy
```

## 84.56 Retry Capacity

Retries consume capacity.

Capacity planning must consider failure behavior, not only healthy-state
traffic.

## 84.57 Retry storm model

If 100 requests time out and each retries once, the application submits 200 attempts. Up to 200 may overlap if every original statement remains active. Compare attempts with distinct logical requests to separate load growth from retry amplification.

## 84.58 Retry Standards

Use bounded retries, exponential backoff, jitter, timeout budgets,
circuit breaking where appropriate, and idempotency.

A timeout might occur while an original request is still queued or running, and its outcome can be unknown. Reconcile query/transaction status before retrying writes; make retries idempotent and cap concurrent submissions. Review MAX_CONCURRENCY_LEVEL and STATEMENT_QUEUED_TIMEOUT_IN_SECONDS in context: lowering the concurrency limit may improve heavy query execution but increase queueing, while a queue timeout cancels waiting statements rather than adding capacity.

## 84.59 BI capacity

If every widget submits a query, 100 users refreshing 20 widgets generate 2,000 submissions per cycle. Measure actual fan-out, refresh timing, cache reuse and client parallelism. Submissions spread across a minute place a different demand on the warehouse than a synchronized refresh.

## 84.60 BI Refresh Schedules

Coordinate dashboard refresh, extract refresh, semantic model refresh,
and scheduled reports with other production workloads.

## 84.61 ETL Capacity

For ETL measure rows processed, bytes processed, execution time,
warehouse size, credits, schedule, and concurrency.

## 84.62 ETL Throughput

Useful metrics include rows processed/minute or GB processed/minute
depending on the workload.

Define throughput from successfully completed work, not raw submitted queries. Use input and output volume with explicit units and reconcile retries, duplicate rows, failed batches and validation time. Compare equivalent source and target data sets.

## 84.63 Attribute query compute to workloads

Use an authorized reporting session set to UTC for 84.63 and 84.74–84.77. These reports cover seven complete days, excluding today and yesterday to allow for ingestion. For reproducible comparisons, replace both boundaries with the same fixed UTC timestamps across reports. Adapt the tag allowlist to your environment.

```sql
SELECT warehouse_id, warehouse_name,
       CASE query_tag
         WHEN 'env=lab;service=patient360;workload=api' THEN 'API'
         WHEN 'env=lab;service=empi;workload=etl' THEN 'ETL'
         ELSE 'other or untagged'
       END AS workload,
       COUNT(*) AS attributed_query_count,
       SUM(credits_attributed_compute) AS query_compute_credits,
       SUM(COALESCE(credits_used_query_acceleration, 0)) AS acceleration_credits
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_ATTRIBUTION_HISTORY
WHERE start_time >= DATEADD('day', -8, CURRENT_DATE())
  AND start_time < DATEADD('day', -1, CURRENT_DATE())
GROUP BY 1, 2, 3
ORDER BY query_compute_credits DESC NULLS LAST;
```

Attribution can lag eight hours and some queries are omitted. Snowflake allocates compute per cluster in one-minute intervals. Gaps between statements in the same minute can be attributed to queries. A cluster can also accrue idle credits while another cluster is busy.

Use 84.76 for total warehouse compute. Never add attributed compute to that total. Keep query acceleration separate and count it once across service reports. Agree with FinOps on idle allocation. Query start boundaries and hourly metering can split long-running work differently, so investigate discrepancies before assigning them to a team.

## 84.64 Performance per Credit

A larger warehouse can cost more per unit time but finish work faster.

Evaluate total credits, runtime, SLA, and throughput together.

For a simple monthly estimate, add each cluster's billed running hours multiplied by that cluster's size/generation hourly credit rate (rather than MAX_CLUSTER_COUNT × all hours by default). Example: Gen1 Medium, 1 cluster at 4 credits/hour, 8 billed hours/day for 30 days = 960 compute credits. An additional Medium cluster active 2 billed hours/day adds 240 credits, totaling 1,200 credits. With an illustrative contractual rate of $3/credit, compute alone is $3,600. This is a hypothetical budget, not a quote. Add billing minimums where not reflected in billed hours, cloud services after adjustment, serverless, storage, data transfer and applicable charges separately. Compare measured credits per successful business unit, not only per query.

## 84.65 Resource Monitors

Use resource monitors where appropriate to control warehouse credit
consumption.

Capacity planning without cost controls is incomplete.

Resource monitors apply to virtual warehouse-related credit use and do not cover every serverless or AI service. Use budgets and service-specific metering where applicable. Configure notification ownership and escalation; resource monitors are not a precise real-time hard spending cap.

## 84.66 Resource Monitor Caution

For critical production workloads, understand the impact of actions that
can suspend compute.

A cost-control action should not unexpectedly become a production
outage.

Understand NOTIFY, SUSPEND and SUSPEND_IMMEDIATE before configuring actions: suspension can prevent new work, and immediate suspension can cancel running statements. Evaluate impact to critical SLA, recovery and transaction integrity; agree thresholds with owners and FinOps. Do not suspend production compute automatically solely because a forecast exceeds budget.

## 84.67 Development Isolation

Separate DEV, TEST, STAGING, and PROD appropriately.

Development experiments should not compete with critical production
workloads.

Compute isolation alone does not separate sensitive production data from development users. Enforce environment-specific roles, least privilege, masking and approved nonproduction data policies. Restrict warehouse USAGE so workloads cannot silently fall back to the critical production warehouse.

## 84.68 Ad-Hoc Isolation

Ad-hoc analytics can be unpredictable.

A dedicated warehouse provides blast-radius control, independent
scaling, independent cost, and simpler governance.

## 84.69 Data Science Isolation

Data science workloads may generate large scans, experimental SQL,
long-running transformations, and unpredictable concurrency.

Consider separate compute.

## 84.70 Production API Isolation

Latency-sensitive production APIs are strong candidates for dedicated
compute.

The objective is predictable application latency.

## 84.71 Batch Isolation

Heavy batch workloads should generally not interfere with
latency-sensitive applications when isolation is practical.

## 84.72 Example environment matrix

| Workload | Environment | Warehouse | Service target |
| --- | --- | --- | --- |
| Patient360 API | Production | PATIENT360_APP_PROD_WH | P95 response under 5 s |
| EMPI ETL | Production | EMPI_ETL_PROD_WH | Complete within 45 min |
| BI | Production | BI_PROD_WH | P95 refresh under 10 s |
| Ad hoc | Production | ANALYST_PROD_WH | Best effort |

Verify the active warehouse from a new connection and check actual query history after routing changes. Confirm that the identity cannot use unintended warehouses.

## 84.73 Capacity Dashboard

Recommended dashboard:

```text
Warehouse state
Warehouse size
Cluster count
Query volume
Concurrent queries
P50/P95/P99 total latency
P50/P95/P99 execution
P50/P95/P99 queue
Provisioning time
Transaction blocking
Credits
Application latency
Retry rate
```

Include an explicit telemetry freshness indicator and separate time windows for recent incident signals versus historical cost/capacity dashboards. Missing data is unknown, not zero.

## 84.74 Hourly volume and outcomes

Use the reporting window from 84.63. Group by warehouse ID and name to distinguish recreated or renamed resources. These counts measure statement starts. A business request may produce several statements.

```sql
SELECT DATE_TRUNC('hour', start_time) AS hour_start,
       warehouse_id, warehouse_name, execution_status, COUNT(*) AS query_count
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE start_time >= DATEADD('day', -8, CURRENT_DATE())
  AND start_time < DATEADD('day', -1, CURRENT_DATE())
  AND warehouse_id IS NOT NULL
GROUP BY 1, 2, 3, 4
ORDER BY hour_start, warehouse_id, execution_status;
```

Review failures and cancellations alongside latency. Report statements without warehouse IDs separately. Missing hourly rows can reflect inactivity or incomplete telemetry.

## 84.75 Hourly overload wait

Keep measured zero waits in the denominator. Report missing timings separately by comparing observed and measured counts.

```sql
SELECT DATE_TRUNC('hour', start_time) AS hour_start,
       warehouse_id, warehouse_name,
       COUNT(*) AS observed_queries,
       COUNT(queued_overload_time) AS measured_queries,
       SUM(CASE WHEN queued_overload_time > 0 THEN 1
                WHEN queued_overload_time = 0 THEN 0 END) AS queued_queries,
       ROUND(100.0 * SUM(CASE WHEN queued_overload_time > 0 THEN 1
                             WHEN queued_overload_time = 0 THEN 0 END)
             / NULLIF(COUNT(queued_overload_time), 0), 2) AS pct_queries_queued,
       SUM(queued_overload_time) / 1000.0 AS queued_seconds
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE start_time >= DATEADD('day', -8, CURRENT_DATE())
  AND start_time < DATEADD('day', -1, CURRENT_DATE())
  AND warehouse_id IS NOT NULL
GROUP BY 1, 2, 3
ORDER BY hour_start, warehouse_id;
```

Three measured waits of 0, 0 and 6,000 ms plus one missing observation produce 33.33% queued and six summed seconds. All-missing timings produce an unknown percentage. Overlapping waits can exceed one hour in aggregate. Each statement is assigned to its start hour. Use 84.26 for interval-level load.

## 84.76 Compare latency and metered credits

For the API example, select successful statements with all three timings measured. Use the exact tag for the workload being tested. Check 84.74 for failures and compare with client traces for end-to-end latency.

```sql
SELECT warehouse_id, warehouse_name, COUNT(*) AS samples,
       SUM(execution_time) / 1000.0 AS execution_seconds,
       PERCENTILE_CONT(0.50) WITHIN GROUP (ORDER BY total_elapsed_time) / 1000.0 AS p50_total_sec,
       PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY total_elapsed_time) / 1000.0 AS p95_total_sec,
       PERCENTILE_CONT(0.99) WITHIN GROUP (ORDER BY total_elapsed_time) / 1000.0 AS p99_total_sec,
       PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY execution_time) / 1000.0 AS p95_exec_sec,
       PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY queued_overload_time) / 1000.0 AS p95_queue_sec
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE start_time >= DATEADD('day', -8, CURRENT_DATE())
  AND start_time < DATEADD('day', -1, CURRENT_DATE())
  AND warehouse_id IS NOT NULL
  AND query_tag = 'env=lab;service=patient360;workload=api'
  AND UPPER(execution_status) = 'SUCCESS'
  AND total_elapsed_time IS NOT NULL
  AND execution_time IS NOT NULL
  AND queued_overload_time IS NOT NULL
GROUP BY 1, 2
ORDER BY p95_queue_sec DESC;
```

Summed execution seconds can overlap. Use the hourly meter below for whole-warehouse compute, including idle time. Estimate idle compute only when every returned row has both measurements.

```sql
SELECT DATE_TRUNC('day', start_time) AS usage_day,
       warehouse_id, warehouse_name, COUNT(*) AS meter_rows,
       SUM(credits_used_compute) AS compute_credits,
       CASE WHEN COUNT(credits_used_compute) = COUNT(*)
              AND COUNT(credits_attributed_compute_queries) = COUNT(*)
            THEN SUM(credits_used_compute) - SUM(credits_attributed_compute_queries)
       END AS estimated_idle_credits,
       SUM(credits_used_cloud_services) AS gross_cs_credits
FROM SNOWFLAKE.ACCOUNT_USAGE.WAREHOUSE_METERING_HISTORY
WHERE start_time >= DATEADD('day', -8, CURRENT_DATE())
  AND start_time < DATEADD('day', -1, CURRENT_DATE())
GROUP BY 1, 2, 3
ORDER BY usage_day, warehouse_id;
```

Compute data can lag three hours. Cloud-services and query-attribution columns in this meter can lag six hours. The completeness check cannot detect entirely missing rows. Reconcile gross cloud services with daily adjustments in Chapter 83. For shared compute, the warehouse total covers every workload, including those excluded from the API query.

## 84.77 Identify workload owners

Restrict user and role output to authorized reviewers. Compare wait and execution for the same measured rows. Include the observed count so incomplete coverage is visible.

```sql
SELECT user_name, role_name, warehouse_id, warehouse_name, query_type,
       COUNT(*) AS observed_queries,
       COUNT(CASE WHEN execution_time IS NOT NULL
                   AND queued_overload_time IS NOT NULL THEN 1 END) AS measured_queries,
       SUM(CASE WHEN queued_overload_time IS NOT NULL THEN execution_time END) / 1000.0 AS execution_seconds,
       SUM(CASE WHEN execution_time IS NOT NULL THEN queued_overload_time END) / 1000.0 AS queue_seconds
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE start_time >= DATEADD('day', -8, CURRENT_DATE())
  AND start_time < DATEADD('day', -1, CURRENT_DATE())
  AND warehouse_id IS NOT NULL
GROUP BY 1, 2, 3, 4, 5
ORDER BY execution_seconds DESC NULLS LAST;
```

A high wait total identifies an affected workload. Confirm what else was running at the time before attributing contention.

## 84.78 Peak Windows

Identify peak query volume, peak queue time, peak execution demand, peak
business traffic, and peak batch overlap.

Do not plan from daily averages.

## 84.79 Seasonal Capacity

Account for month-end, quarter-end, year-end, open enrollment, business
campaigns, large migrations, and backfills where relevant.

## 84.80 Backfill Capacity

Large historical backfills can overwhelm normal production capacity.

Use a dedicated warehouse, controlled concurrency, defined schedule,
cost limit, and progress monitoring.

## 84.81 Migration Capacity

During migrations, temporary capacity may be needed.

Document expected data volume, ingestion rate, transformation rate,
duration, warehouse size, credits, and rollback.

## 84.82 Incident Capacity

Emergency scaling should be controlled.

Capture why, old configuration, new configuration, start time, owner,
expected effect, and rollback condition.

Obtain approved change authorization, define explicit maximum capacity and cost exposure, and record a rollback owner/time. Monitor changes against live SLA/error signals; reconcile delayed credits after the test. Do not assume a running query can be transparently moved to another warehouse.

## 84.83 Temporary Capacity

Temporary scaling should have an explicit expiration or review.

Avoid permanent cost drift.

## 84.84 Capacity Testing

Test with representative data volume, query mix, concurrency,
application behavior, batch overlap, and retry behavior.

Use an authorized dedicated nonproduction warehouse with synthetic or approved de-identified data and a finite workload. Cap concurrency, duration and credits; abort on safety guardrails. Establish warm/cold cache policy, reproduce realistic traffic bursts and validate correctness, retries and errors. Never run uncontrolled load generation against production.

## 84.85 Single-Query Tests Are Insufficient

A query may perform well alone but poorly under production concurrency.

Load tests must represent actual workload interaction.

## 84.86 Production-Like Testing

A useful test includes API traffic, ETL, BI, metadata activity, and
concurrent users in realistic proportions.

## 84.87 Controlled experiments

Run the same bounded workload against the baseline, then change one variable at a time. Test cluster size, cluster count and routing separately. Repeat each trial with equivalent data, cache state and arrival patterns. Restore the starting configuration between trials and stop if the agreed error, latency or spend limit is crossed.

## 84.88 Acceptance Criteria

Before a capacity change define target latency, target queue, target
throughput, and maximum acceptable credits.

Define minimum duration/sample size, throughput, error rate, queue latency, end-to-end latency, data correctness and credit per successful unit. Identify the owner of the sign-off and rollback trigger. Verify scale-out behavior with actual cluster activity.

## 84.89 Example acceptance criteria

For this synthetic API test, require P95 application response below five seconds, P95 Snowflake statement time below three seconds and P95 overload wait below 500 milliseconds. Measure each distribution independently. Record the planned sample size, duration, successful request rate, maximum error rate and credit budget before starting. Reject any result with incorrect data or an unmet batch deadline.

## 84.90 Patient360 scenario

Patient360, EMPI ETL and BI share SHARED_PROD_WH. In this hypothetical incident, P95 API response rises from three to 35 seconds during ETL. One affected statement spends 30 seconds waiting for overloaded compute and three seconds executing. Check whether the same pattern holds across the affected requests.

## 84.91 Test the contention hypothesis

Compare matched peak windows with and without ETL. Check overload wait, execution, provisioning, blocking, incoming API traffic and retries. If wait rises during overlap and falls when ETL is rescheduled under comparable demand, the evidence supports shared compute contention.

## 84.92 Candidate architecture

Use the production matrix in 84.72 as a candidate. First test moving only the API to dedicated compute. Compare that result with staggering ETL. Add a separate BI warehouse only if the remaining workloads miss their targets or require independent ownership.

## 84.93 Validation

After isolation measure API P95/P99, queue, execution, ETL runtime, BI
runtime, and total credits.

Do not declare success from latency alone.

For a real migration, grant only required warehouse USAGE, update future application connections or job configuration, drain/complete in-flight work safely, and monitor downstream data consistency. Retain the original configuration as rollback until business acceptance. The scenario is hypothetical, not evidence of a real production change.

## 84.94 Cost Outcome

Isolation may increase warehouse runtime but can reduce
overprovisioning, incident frequency, retry amplification, and
unpredictable scaling.

Evaluate total operational cost.

## 84.95 Capacity Review Runbook

1.  Inventory workloads.
2.  Identify workload owners.
3.  Capture SLAs.
4.  Map warehouses.
5.  Capture warehouse configuration.
6.  Capture query volume.
7.  Capture concurrency.
8.  Capture P50/P95/P99 latency.
9.  Capture execution time.
10. Capture queue time.
11. Capture provisioning time.
12. Capture credits.
13. Identify peak windows.
14. Identify workload overlap.
15. Identify growth.
16. Identify noisy neighbors.
17. Review isolation.
18. Review scaling model.
19. Review lifecycle settings.
20. Review retry behavior.
21. Review application connection pools.
22. Review cost controls.
23. Model future demand.
24. Define remediation.
25. Validate changes.

## 84.96 Workload Isolation Runbook

1.  Identify affected workload.
2.  Identify shared warehouse.
3.  List other workloads.
4.  Compare SLAs.
5.  Compare schedules.
6.  Measure contention.
7.  Identify cost owners.
8.  Create isolation hypothesis.
9.  Test separate compute.
10. Compare performance.
11. Compare cost.
12. Validate application SLA.
13. Document ownership.
14. Monitor.

## 84.97 Warehouse Sizing Runbook

1.  Establish baseline.
2.  Identify execution-bound workload.
3.  Capture warehouse size.
4.  Capture runtime.
5.  Capture credits.
6.  Resize in controlled test.
7.  Repeat workload.
8.  Compare runtime.
9.  Compare credits.
10. Compare SLA.
11. Choose best cost/performance point.
12. Document result.

## 84.98 Concurrency Capacity Runbook

1.  Confirm overload queueing.
2.  Measure peak concurrency.
3.  Identify workload mix.
4.  Identify burst vs sustained load.
5.  Review multi-cluster configuration.
6.  Review workload isolation.
7.  Review retry behavior.
8.  Test concurrency capacity.
9.  Validate queue reduction.
10. Validate cost.
11. Establish alerting.
12. Document limit.

## 84.99 Growth Planning Runbook

1.  Capture current query volume.
2.  Capture current data volume.
3.  Capture current concurrency.
4.  Calculate growth trend.
5.  Identify seasonal events.
6.  Forecast 3 months.
7.  Forecast 6 months.
8.  Forecast 12 months.
9.  Model capacity requirements.
10. Model cost.
11. Define trigger thresholds.
12. Review quarterly.

## 84.100 Define a review trigger

Example policy for one service. Select 20 comparable peak intervals of 15 minutes each. Require at least 100 measured statements per interval and verify data freshness. Open a review when at least four intervals have a P95 overload wait above one second. Flag insufficient coverage separately.

Also review capacity if peak requests reach 80% of the sustainable ceiling for the tested workload mix. Both triggers start an investigation. Use live application telemetry for urgent alerts and delayed history for recurring reviews.

## 84.101 Capacity Readiness Review

Before a major launch verify expected users, expected QPS, expected
concurrency, connection pools, retry behavior, warehouse sizing,
multi-cluster configuration, workload isolation, cost budget,
monitoring, alerts, and rollback.

## 84.102 Evidence Package

Capture warehouse configuration, workload inventory, SLA, query volume,
concurrency, P50/P95/P99, queue, execution, provisioning, data growth,
query growth, credits, peak windows, application replicas, connection
pools, retry configuration, BI fan-out, batch schedule, and growth
forecast.

## 84.103 Capacity Planning Template

```text
Workload:
Owner:
Environment:
Business criticality:

Warehouse:
Current size:
Min clusters:
Max clusters:
Scaling policy:
Auto suspend:
Auto resume:

P50 latency:
P95 latency:
P99 latency:

P95 execution:
P95 queue:
P95 provisioning:

Average query volume:
Peak query volume:
Average concurrency:
Peak concurrency:

Current data volume:
Monthly data growth:
Monthly query growth:

Application replicas:
Connection pool max:
Retry policy:

SLA:
Headroom target:

Current credits/day:
Projected credits/day:

3-month forecast:
6-month forecast:
12-month forecast:

Recommended architecture:

Recommended size:
Recommended isolation:
Recommended scaling model:

Trigger for next review:

Owner:
Review date:
```

## 84.104 Common Mistakes

Avoid:

```text
Sizing from averages only
Ignoring peak concurrency
Ignoring P95/P99
Treating warehouse size as the entire capacity strategy
Sharing all workloads
Mixing API and ETL without measurement
Scaling up for queueing
Scaling out for one slow query
Ignoring SQL efficiency
Ignoring transaction blocking
Ignoring provisioning
Ignoring connection pools
Ignoring Kubernetes autoscaling
Ignoring retries
Ignoring BI fan-out
Ignoring batch overlap
Ignoring data growth
Ignoring query growth
No headroom
No cost analysis
No workload owner
No warehouse owner
No query tags
No capacity baseline
No growth forecast
No acceptance criteria
No rollback plan
Leaving temporary scaling permanently
```

## 84.105 SRE/DBRE Checklist

- [ ] Workloads inventoried
- [ ] Owners identified
- [ ] SLAs documented
- [ ] Warehouses mapped
- [ ] Query tags established
- [ ] Service accounts identified
- [ ] Query volume measured
- [ ] Peak concurrency measured
- [ ] P50/P95/P99 measured
- [ ] Execution measured
- [ ] Queue measured
- [ ] Provisioning measured
- [ ] Credits measured
- [ ] Data growth measured
- [ ] Query growth measured
- [ ] Peak windows identified
- [ ] Batch overlap reviewed
- [ ] BI fan-out reviewed
- [ ] Application connection pools reviewed
- [ ] Kubernetes autoscaling reviewed
- [ ] Retry behavior reviewed
- [ ] Workload isolation reviewed
- [ ] Scale-up requirement reviewed
- [ ] Scale-out requirement reviewed
- [ ] Multi-cluster configuration reviewed
- [ ] Auto-suspend/resume reviewed
- [ ] Resource monitors reviewed
- [ ] Headroom defined
- [ ] Seasonal events modeled
- [ ] 3/6/12-month forecast created
- [ ] Acceptance criteria defined
- [ ] Cost impact reviewed
- [ ] Monitoring configured
- [ ] Capacity review schedule established

## 84.106 Capacity decision guide

| Question | Action |
| --- | --- |
| Is the workload missing a target? | Identify the affected period, sample size and customer impact. |
| Where did the time go? | Use 84.24 to select a test based on the dominant delay. |
| Is the problem brief or sustained? | Replay the relevant burst or steady demand with the same mix. |
| Can scheduling solve the overlap? | Validate dependencies and batch deadlines before splitting compute. |
| Which configuration meets requirements? | Compare correct completions, tail latency, errors and combined credits. |
| How long will it remain adequate? | Forecast peak demand, test the reserve and set the next review trigger. |

## 84.107 Key Principles

1.  Capacity planning starts with workload requirements.
2.  Define SLAs before sizing.
3.  Inventory every important workload.
4.  Classify workloads by behavior.
5.  Interactive and batch workloads have different needs.
6.  Workload isolation reduces noisy-neighbor impact.
7.  Isolation improves troubleshooting.
8.  Isolation improves cost attribution.
9.  Sharing compute should be an intentional decision.
10. Baseline before changing capacity.
11. Measure execution separately from queueing.
12. Scale up and scale out solve different problems.
13. Do not scale up blindly for concurrency.
14. Do not scale out blindly for slow SQL.
15. Warehouse size alone is not capacity architecture.
16. Measure peak concurrency.
17. Do not size from averages only.
18. Use P50/P95/P99.
19. Monitor query-volume growth.
20. Monitor data growth.
21. Forecast future demand.
22. Maintain workload-specific headroom.
23. Design for realistic bursts.
24. Treat sustained growth as an architecture signal.
25. Schedule batch workloads intentionally.
26. Stagger jobs where dependencies allow.
27. Use query tags.
28. Use dedicated service identities.
29. Assign warehouse ownership.
30. Use descriptive warehouse names.
31. Tune auto-suspend/resume to workload behavior.
32. Monitor provisioning delay.
33. Configure multi-cluster warehouses based on measured concurrency.
34. Include connection pools in capacity planning.
35. Include application autoscaling.
36. Include retry amplification.
37. Include BI fan-out.
38. Measure performance per credit.
39. Use resource monitors carefully.
40. Isolate development and ad-hoc workloads appropriately.
41. Test production-like concurrency.
42. Define acceptance criteria before changes.
43. Measure performance and cost after changes.
44. Track temporary capacity changes.
45. Create 3/6/12-month forecasts.
46. Establish proactive capacity triggers.
47. Review capacity before major launches.
48. Review capacity after incidents.
49. Revisit capacity as workloads evolve.
50. Capacity planning is continuous SRE/DBRE work.

## 84.108 Chapter Completion Checklist

After completing this chapter, you should be able to:

-   Build a Snowflake workload inventory.
-   Classify workloads by operational behavior.
-   Define workload-specific SLAs.
-   Design workload isolation.
-   Decide when warehouses can safely be shared.
-   Establish performance baselines.
-   Distinguish execution-bound from concurrency-bound workloads.
-   Explain scale-up vs scale-out.
-   Test warehouse sizing.
-   Design multi-cluster capacity.
-   Measure peak concurrency.
-   Use percentile-based capacity planning.
-   Model query and data growth.
-   Define operational headroom.
-   Design burst and sustained-load capacity.
-   Stagger batch workloads safely.
-   Attribute capacity using query tags and service identities.
-   Define warehouse ownership standards.
-   Tune warehouse lifecycle settings.
-   Include application connection pools and Kubernetes autoscaling in
    capacity planning.
-   Account for retry amplification.
-   Model BI and ETL capacity.
-   Evaluate performance per credit.
-   Design development, ad-hoc, data-science, API, and batch isolation.
-   Build a production capacity dashboard.
-   Plan backfill and migration capacity.
-   Execute capacity-review, isolation, sizing, concurrency, and
    growth-planning runbooks.
-   Define proactive capacity triggers.
-   Perform launch-readiness capacity reviews.
-   Create a 3/6/12-month Snowflake capacity forecast.
-   Balance SLA, performance, growth, resilience, and cost.

## Official references

- [Warehouse sizing and Gen1 compute rates](https://docs.snowflake.com/en/user-guide/performance-query-warehouse-size)
- [Warehouse considerations](https://docs.snowflake.com/en/user-guide/warehouses-considerations)
- [Multi-cluster warehouses](https://docs.snowflake.com/en/user-guide/warehouses-multicluster)
- [Warehouse load history](https://docs.snowflake.com/en/sql-reference/account-usage/warehouse_load_history)
- [Query history](https://docs.snowflake.com/en/sql-reference/account-usage/query_history)
- [Warehouse metering history](https://docs.snowflake.com/en/sql-reference/account-usage/warehouse_metering_history)
- [Query attribution history](https://docs.snowflake.com/en/sql-reference/account-usage/query_attribution_history)
- [Table storage metrics](https://docs.snowflake.com/en/sql-reference/account-usage/table_storage_metrics)
- [Compute cost](https://docs.snowflake.com/en/user-guide/cost-understanding-compute)
- [Resource monitors](https://docs.snowflake.com/en/user-guide/resource-monitors)
- [Warehouse cost controls](https://docs.snowflake.com/en/user-guide/cost-controlling-controls)

[Previous — Metadata and cloud services performance](83-snowflake-metadata-cloud-services-performance.md) · [Next — Production health check and readiness review](85-snowflake-production-health-check-readiness-review.md)
