# Chapter 82 — Snowflake Resource Contention & Queueing

## 82.1 Overview

When a dashboard refresh takes 40 seconds, first find out how long the query spent waiting for compute. Scaling the warehouse can add cost while leaving an application connection bottleneck or a blocked transaction untouched.

Start with a request ID and its Snowflake query IDs. Compare application latency with server timings, identify the dominant delay and check whether other workloads experienced it too. For a live incident, use the recent query in 82.6 and the runbook in 82.80. For a read-only practice exercise, use 82.11.

## 82.2 Resource contention

A warehouse can run multiple queries concurrently. If running statements consume the resources needed by the next query, that query may wait for capacity. One large transformation can change how many short requests the warehouse can serve at once, even when incoming request volume stays flat.

## 82.3 Queueing Is Not Execution

```text
Total elapsed:       40 sec
Execution:            5 sec
Queue:               34 sec
```

The SQL did not require 40 seconds of execution. Most of the delay
occurred before execution.

## 82.4 Critical timing signals

| Query history field | What to investigate |
| --- | --- |
| TOTAL_ELAPSED_TIME | Server-side duration for the statement |
| COMPILATION_TIME | Planning and metadata work |
| QUEUED_OVERLOAD_TIME | Demand for compute on a busy warehouse |
| QUEUED_PROVISIONING_TIME | Startup, resume or resize activity |
| QUEUED_REPAIR_TIME | Compute resources under repair |
| TRANSACTION_BLOCKED_TIME | Concurrent DML holding a required resource |
| EXECUTION_TIME | Query profile, scans, joins and spill |

These durations are in milliseconds. This chapter covers conventional virtual warehouses. Specialized warehouses, serverless services and hybrid tables can have different telemetry and scaling behavior.

## 82.5 Timing model

Compare the fields for one query at a time. They are diagnostic signals and need not sum exactly to total elapsed time. Check retries and other phases before assigning a residual to a cause. Measure application connection checkout, network transit and result consumption separately. For parallel requests, trace the slowest dependency before adding durations that overlap.

## 82.6 Query History

```sql
SELECT
    QUERY_ID,
    USER_NAME,
    ROLE_NAME,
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
    START_TIME,
    END_TIME
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE START_TIME >= DATEADD('hour', -2, CURRENT_TIMESTAMP())
ORDER BY START_TIME DESC;
```

ACCOUNT_USAGE.QUERY_HISTORY values for these durations are milliseconds, and records can lag by up to 45 minutes. Use an approved monitoring role, recent Snowsight Query History or an Information Schema table function for initial triage. For example, in an authorized database context:

```sql
SELECT query_id, warehouse_name, execution_status, start_time,
       total_elapsed_time, compilation_time, execution_time,
       queued_overload_time, queued_provisioning_time,
       queued_repair_time, transaction_blocked_time
FROM TABLE(INFORMATION_SCHEMA.QUERY_HISTORY(
    END_TIME_RANGE_START => DATEADD('minute', -30, CURRENT_TIMESTAMP()),
    RESULT_LIMIT => 1000
))
ORDER BY start_time DESC;
```

Omit END_TIME_RANGE_END when investigating running queries as well as completed ones. The function applies its result limit before outer filters; narrow by warehouse or user for busy accounts, and distinguish incomplete records from final timings. Do not expose patient data, credentials or raw sensitive query text. Short hybrid-table queries may be absent from individual query history; use appropriate hybrid-table aggregate telemetry instead.

## 82.7 Queueing Example

```text
TOTAL_ELAPSED_TIME:        52,000 ms
EXECUTION_TIME:             6,000 ms
QUEUED_OVERLOAD_TIME:      45,000 ms
```

Primary direction: warehouse concurrency/resource contention.

## 82.8 Execution Example

```text
TOTAL_ELAPSED_TIME:        52,000 ms
EXECUTION_TIME:            49,000 ms
QUEUED_OVERLOAD_TIME:           0 ms
```

Primary direction: Query Profile, scan, join, aggregation, spill,
pruning, or warehouse execution capacity.

## 82.9 Transaction Example

```text
TOTAL_ELAPSED_TIME:        52,000 ms
EXECUTION_TIME:             3,000 ms
QUEUED_OVERLOAD_TIME:           0 ms
TRANSACTION_BLOCKED_TIME:  48,000 ms
```

Primary direction: transaction blocking, not compute capacity.

## 82.10 Provisioning Example

```text
TOTAL_ELAPSED_TIME:        20,000 ms
EXECUTION_TIME:             4,000 ms
QUEUED_PROVISIONING_TIME:  15,000 ms
```

Investigate warehouse startup, resize, or provisioning behavior.

## 82.11 Practice calculating overload wait

Divide overload milliseconds by elapsed milliseconds and multiply by 100. Keep provisioning, repair and transaction waits separate. Try these synthetic records without reading account history.

```sql
WITH samples AS (
    SELECT 'A' AS sample_id, 52000 AS elapsed_ms, 45000 AS overload_ms, 0 AS provisioning_ms
    UNION ALL SELECT 'B', 20000, 0, 15000
    UNION ALL SELECT 'C', 0, 0, 0
    UNION ALL SELECT 'D', 10000, NULL, 0
    UNION ALL SELECT 'E', 10000, 2000, 3000
)
SELECT sample_id,
       ROUND(100.0 * overload_ms / NULLIF(elapsed_ms, 0), 2) AS overload_pct,
       ROUND(100.0 * provisioning_ms / NULLIF(elapsed_ms, 0), 2) AS provisioning_pct
FROM samples
ORDER BY sample_id;
```

A spent 86.54% of elapsed time queued for overload. B spent 75% provisioning with zero overload. C has an undefined denominator. D has an unknown overload measurement. E spent 20% waiting for capacity and 30% provisioning. Reporting 50% overload would misdirect the investigation.

## 82.12 Queue Percentage SQL

```sql
SELECT
    QUERY_ID,
    WAREHOUSE_NAME,
    TOTAL_ELAPSED_TIME,
    QUEUED_OVERLOAD_TIME,
    ROUND(
        QUEUED_OVERLOAD_TIME * 100.0 /
        NULLIF(TOTAL_ELAPSED_TIME, 0),
        2
    ) AS QUEUE_PCT
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE START_TIME >= DATEADD('hour', -4, CURRENT_TIMESTAMP())
  AND WAREHOUSE_NAME IS NOT NULL
  AND TOTAL_ELAPSED_TIME > 0
  AND QUEUED_OVERLOAD_TIME IS NOT NULL
ORDER BY QUEUE_PCT DESC;
```

## 82.13 Find Highly Queued Queries

```sql
SELECT
    QUERY_ID,
    USER_NAME,
    WAREHOUSE_NAME,
    QUERY_TYPE,
    TOTAL_ELAPSED_TIME / 1000 AS TOTAL_SECONDS,
    EXECUTION_TIME / 1000 AS EXECUTION_SECONDS,
    QUEUED_OVERLOAD_TIME / 1000 AS QUEUED_SECONDS,
    START_TIME
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE START_TIME >= DATEADD('hour', -4, CURRENT_TIMESTAMP())
  AND QUEUED_OVERLOAD_TIME > 0
ORDER BY QUEUED_OVERLOAD_TIME DESC NULLS LAST;
```

## 82.14 Warehouse State

```sql
SHOW WAREHOUSES;
```

Capture warehouse, state, size, min/max clusters, scaling policy, auto
suspend/resume, and resource monitor where applicable.

SHOW WAREHOUSES reflects current state subject to privileges, not past cluster changes. The configured maximum cluster count is not the actual active count. Use live warehouse monitoring and historical events to establish behavior during the incident.

## 82.15 Why Queries Queue

Common causes:

```text
Too many concurrent queries
Long-running queries
Heavy ETL overlap
BI/dashboard burst
Application burst
Retry storm
Ad-hoc workload
Insufficient warehouse capacity
Single-cluster concurrency limitation
Poor workload isolation
```

## 82.16 Concurrency

Concurrency is not simply query count.

Ten lightweight queries may be harmless. Ten large joins, aggregations,
or data transformations may create significant resource pressure.

MAX_CONCURRENCY_LEVEL (default 8 for standard warehouse clusters) controls statement concurrency per cluster; it is not an exact count of sessions or the throughput capacity of a workload. Reducing it can give heavy queries more resources but increase waiting for other statements. Increasing it may increase resource competition. Test against real workload mix.

## 82.17 Query Mix

Determine:

```text
How many queries?
What query types?
How much data?
How expensive are they?
Which workload generated them?
```

## 82.18 Workload attribution

Use stable application tags to break down historical wait by workload. Replace LAB_WH with the exact warehouse name and adapt the allowlist to the tags used by the application. This report groups unrecognized tags together to avoid exposing arbitrary tag contents.

```sql
WITH observed AS (
    SELECT CASE query_tag
             WHEN 'env=lab;service=patient360;workload=api' THEN 'API'
             WHEN 'env=lab;service=empi;workload=etl' THEN 'ETL'
             ELSE 'other or untagged'
           END AS workload,
           queued_overload_time AS wait_ms
    FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
    WHERE warehouse_name = 'LAB_WH'
      AND start_time >= DATEADD('hour', -4, CURRENT_TIMESTAMP())
      AND queued_overload_time IS NOT NULL
)
SELECT workload, COUNT(*) AS measured_queries,
       SUM(CASE WHEN wait_ms > 0 THEN 1 ELSE 0 END) AS queued_queries,
       ROUND(100.0 * SUM(CASE WHEN wait_ms > 0 THEN 1 ELSE 0 END)
             / NULLIF(COUNT(*), 0), 2) AS pct_queries_queued,
       SUM(wait_ms) / 1000.0 AS overload_seconds
FROM observed
GROUP BY workload
ORDER BY overload_seconds DESC;
```

This percentage measures the share of statements affected. Section 82.11 measures the share of one statement's time. A service with the most wait may be the one suffering from contention. Inspect concurrent running work before identifying a cause.

## 82.19 Query tags

Use a disposable lab session for each workload. Inspect the existing tag, choose one example and run a representative read-only query. The second SET is commented out so it cannot overwrite the first accidentally.

```sql
SHOW PARAMETERS LIKE 'QUERY_TAG' IN SESSION;
ALTER SESSION SET QUERY_TAG = 'env=lab;service=patient360;workload=api';
-- Alternative for a separate session:
-- ALTER SESSION SET QUERY_TAG = 'env=lab;service=empi;workload=etl';
SELECT CURRENT_WAREHOUSE();
```

Close the disposable session afterward. For pooled connections, restore the previous override before reuse or unset QUERY_TAG if it was inherited. Never include patient information, credentials or personal identifiers.

## 82.20 Shared warehouse risk

Suppose an API, an ETL pipeline and a dashboard use SHARED_WH. A dashboard refresh can submit many queries together while ETL is running. API requests arriving during that burst may wait even if their execution plans are unchanged.

## 82.21 Noisy Neighbor

If API queries normally take two seconds but begin queueing when a large
ETL workload starts, the API SQL may be unchanged. The problem can be
shared compute contention.

## 82.22 Workload isolation

| Warehouse | Workload | Measure of success |
| --- | --- | --- |
| APP_WH | Interactive application requests | End-to-end latency and timeout rate |
| ETL_WH | Ingestion and transformations | Batch completion and data freshness |
| BI_WH | Reports and dashboards | Refresh duration and peak queue time |

Separate routing can isolate compute demand. Writers on different warehouses can still compete for locks on the same target.

## 82.23 Why Isolation Matters

Workload isolation improves performance predictability, blast-radius
control, cost attribution, capacity planning, incident diagnosis, and
SLA management.

## 82.24 Isolation Is Not Free

Additional warehouses can increase cost if poorly managed.

Use auto suspend/resume, right sizing, monitoring, resource monitors,
and cost attribution.

Resource monitors are for warehouse-related credits, not serverless or AI service costs. Suspension actions can interrupt workloads; coordinate thresholds and escalation with service owners and FinOps. Budgets can monitor broader supported spending.

## 82.25 Scale up or scale out

| Intervention | Candidate symptom | Test |
| --- | --- | --- |
| Scale up by increasing cluster size | Execution dominates and the profile shows resource pressure | Compare execution and credits for the same workload |
| Scale out by adding clusters | Overload wait rises with concurrency while execution stays stable | Compare queue percentiles, throughput and credits under the same arrival pattern |
| Stagger or isolate work | A predictable batch overlaps interactive demand | Compare both workloads against their service targets |

## 82.26 When Scale Up Helps

Scale up when execution itself is constrained by available compute.

Example:

```text
Execution time high
Queue low
Query benefits from more compute
```

Resize a standard warehouse only after testing whether the query benefits; new resources are intended for subsequent or queued queries, not to automatically accelerate a query already executing. Examine pruning, spills and query design before adding compute.

## 82.27 When Scale Out Helps

Scale out can help when many concurrent queries cause high queueing
while individual execution remains acceptable, for workloads where
multi-cluster scaling is appropriate.

## 82.28 Wrong Scale-Up Example

```text
Query runtime: 45 sec
Execution:       4 sec
Queue:          40 sec
```

Moving from Small to Medium may not be the best first response to a
concurrency problem.

## 82.29 Wrong Scale-Out Example

```text
One query
Execution: 300 sec
Queue:        0 sec
```

Adding clusters does not inherently make that single query faster.

## 82.30 Multi-cluster warehouses

Conventional multi-cluster warehouses require Enterprise Edition or higher. Additional clusters serve more concurrent requests. A single query normally runs on one cluster. Verify the warehouse type and edition before planning a scale-out test.

## 82.31 Min and Max Clusters

Example:

```text
MIN_CLUSTER_COUNT = 1
MAX_CLUSTER_COUNT = 4
```

The minimum controls baseline cluster availability; the maximum limits
scale-out.

MIN_CLUSTER_COUNT is a floor while the warehouse runs, not a guarantee that clusters stay up while the warehouse is suspended. Equal min/max runs in maximized mode; different values allow autoscaling. More active clusters increase credit consumption.

## 82.32 Scaling Policy

Evaluate scaling policy together with SLA, concurrency, queue tolerance,
cost, and workload pattern.

## 82.33 Standard vs Economy

Snowflake supports scaling-policy choices intended to balance
responsiveness and credit usage.

For latency-sensitive production applications, evaluate the policy
against actual queue-time and cost requirements rather than selecting
solely on cost.

For standard multi-cluster autoscaling, STANDARD (default) prioritizes prompt capacity additions to reduce waiting; ECONOMY permits more queueing to conserve credits and starts an extra cluster when Snowflake estimates enough work to keep it busy for at least six minutes. The policy is relevant in auto-scale mode, not maximized mode. Interactive warehouses support STANDARD only. Neither policy guarantees zero queue time.

## 82.34 Auto-Suspend

Auto-suspend reduces idle warehouse cost, but an excessively aggressive
value can create frequent suspend/resume cycles.

Each warehouse start/resume has a 60-second minimum compute charge, with per-second billing afterward. Suspending also loses the warehouse's local cache; repeated cold starts can hurt latency. Test both SLA and cost rather than categorically setting very short suspend times.

## 82.35 Auto-Resume

Auto-resume allows workloads to restart a suspended warehouse
automatically when configured.

Provisioning delay can still contribute to query latency.

## 82.36 Provisioning vs Overload

Do not confuse `QUEUED_PROVISIONING_TIME` with `QUEUED_OVERLOAD_TIME`.

They indicate different operational conditions.

## 82.37 Provisioning Direction

If provisioning time is high, investigate warehouse suspension/resume,
resize, cluster provisioning, and recent warehouse changes.

## 82.38 Overload Direction

If overload queueing is high, investigate concurrent workload, query
volume, heavy queries, shared warehouses, retry storms, multi-cluster
behavior, and capacity.

## 82.39 Repair Queueing

If repair-related queue time is significant, treat it as a distinct
signal and investigate the warehouse/platform condition rather than
assuming normal concurrency pressure.

QUEUED_REPAIR_TIME reflects waiting for warehouse compute repair. Capture query IDs, warehouse events and service status; escalate persistent platform-related symptoms through the approved support process.

## 82.40 Warehouse Load History

Snowflake warehouse load history can help analyze warehouse load and
queueing trends over time.

Use the relevant Information Schema or Account Usage interfaces
supported in the environment.

For historical load (five-minute intervals):

```sql
SELECT start_time, end_time, warehouse_name,
       avg_running, avg_queued_load, avg_queued_provisioning, avg_blocked
FROM SNOWFLAKE.ACCOUNT_USAGE.WAREHOUSE_LOAD_HISTORY
WHERE start_time >= DATEADD('hour', -24, CURRENT_TIMESTAMP())
ORDER BY start_time, warehouse_name;
```

Load is the sum of query time spent in a given state during the interval divided by interval duration. It represents average simultaneous activity, can exceed 1, and is not CPU utilization or a count of query starts. ACCOUNT_USAGE load history can lag up to three hours. Use Snowsight or the Information Schema WAREHOUSE_LOAD_HISTORY table function, where authorized, for more recent load evidence.

## 82.41 Historical Analysis

Compare incident window, previous hour, previous day, same weekday, and
normal peak window.

## 82.42 Baseline example

| Same weekday and time window | P95 overload wait | P95 execution | Peak outstanding application requests |
| --- | ---: | ---: | ---: |
| Baseline | 0.5 s | 3 s | 20 |
| Incident | 28 s | 4 s | 85 |

The increase in wait warrants investigating concurrency. Outstanding requests include clients waiting for a connection. Compare with AVG_RUNNING and AVG_QUEUED_LOAD before assuming they all reached the warehouse. For example, 600 queued query-seconds within a 300-second bucket produce an average queued load of 2.

## 82.43 Burst vs Sustained Contention

Burst:

```text
09:00-09:03 high queue
09:04 normal
```

Sustained:

```text
09:00-10:30 high queue
```

These require different capacity responses.

## 82.44 Burst Workload

Examples include dashboard refresh, application traffic spike,
top-of-hour batch, and scheduled reports.

Multi-cluster or schedule staggering may help.

## 82.45 Sustained Workload

Examples include business growth, a new application, larger dataset, new
ETL pipeline, or permanent query-volume increase.

This may require architecture or capacity changes.

## 82.46 Top-of-Hour Problem

```text
01:00 ETL
01:00 Dashboard refresh
01:00 Data quality
01:00 Reporting
01:00 Export
```

## 82.47 Schedule Staggering

Where business requirements permit:

```text
01:00 ETL
01:10 Data quality
01:20 Reporting
01:30 Export
```

## 82.48 Retry Storms

Application retries can transform temporary queueing into severe
queueing.

## 82.49 Retry amplification

If 100 requests time out and all retry once while every original statement remains active, there can be 200 outstanding statements for 100 logical requests. Compare distinct request IDs, attempt counts and Snowflake query IDs to measure amplification.

## 82.50 Retry Controls

Use bounded retries, exponential backoff, jitter, concurrency limits,
circuit breaking where appropriate, and idempotency.

A client timeout does not establish whether Snowflake stopped or committed the statement. Reconcile the original query and transaction outcome before retrying writes. Inspect warehouse/session settings using read-only commands:

```sql
SHOW PARAMETERS LIKE 'STATEMENT_QUEUED_TIMEOUT_IN_SECONDS' IN SESSION;
SHOW PARAMETERS LIKE 'STATEMENT_TIMEOUT_IN_SECONDS' IN SESSION;
-- Use the authorized target warehouse name in place of the example.
-- SHOW PARAMETERS LIKE 'MAX_CONCURRENCY_LEVEL' IN WAREHOUSE LAB_WH;
-- SHOW PARAMETERS LIKE 'STATEMENT_QUEUED_TIMEOUT_IN_SECONDS' IN WAREHOUSE LAB_WH;
```

A queued timeout cancels a statement that exceeds its warehouse wait allowance; it does not add capacity. When both applicable session and warehouse queue timeouts are set, the lowest nonzero value applies. Coordinate with client budgets and retry behavior; test changes before rollout.

## 82.51 Application connection pools

Twenty pods with a maximum of 25 connections each can open 500 sessions. Idle sessions do not imply 500 queries are running. Track pool checkout delay, in-flight requests, active Snowflake queries and pending retries separately.

## 82.52 Kubernetes Autoscaling

If an application scales from five pods to twenty and each pod opens the
same connection pool, potential downstream concurrency can increase
fourfold.

Coordinate application autoscaling with downstream capacity.

## 82.53 Connection Pool Standard

Document minimum connections, maximum connections, application replicas,
maximum possible sessions, and expected concurrent queries.

## 82.54 BI Tools

BI tools can create dashboard fan-out, auto refresh, multiple widgets,
multiple users, and repeated queries.

## 82.55 Dashboard example

If 100 users each refresh 15 widgets, one query per widget would generate 1,500 submissions per refresh cycle. Shared caching or bundled requests can reduce this count. Check actual submission timestamps to see whether those requests arrive together.

## 82.56 ETL Contention

ETL commonly performs COPY, MERGE, INSERT SELECT, CTAS, large
aggregations, and large joins.

These workloads may compete with interactive applications when sharing a
warehouse.

## 82.57 Ad-Hoc Queries

Analysts can unintentionally create expensive workloads against a
production warehouse.

Prefer workload-specific warehouse and role design where appropriate.

## 82.58 Warehouse Ownership

Every production warehouse should have:

```text
Owner
Purpose
Workloads
SLA
Expected concurrency
Expected size
Scaling model
Cost center
Resource monitor
Runbook
```

## 82.59 Do Not Resize Blindly

Before resizing, capture queue time, execution time, concurrency,
warehouse size, cluster count, query volume, and cost.

After resizing, capture the same measurements.

## 82.60 Controlled resize test

1. Use synthetic data and an isolated nonproduction warehouse. Record its settings, a test deadline, a credit budget and stop conditions. Assign someone to monitor the run and restore settings. A resource monitor can react after a threshold is crossed.
2. Run a baseline with fixed query mix, data volume, arrival rate and concurrency. Record cache state, successful completions, errors and P95/P99 overload and execution times.
3. Change one setting. Wait for provisioning to finish and repeat under comparable cache conditions. Measure cold starts separately. Stop on unexpected spend, failure or interference with other workloads.
4. Restore the original settings and verify them. Compare completed work, latency and credits using aligned metering windows. Reject a change that merely shifts delays to another service.

## 82.61 Temporary Incident Resize

Document old size, new size, time changed, reason, owner, validation,
and rollback condition.

Obtain change approval and coordinate with workload owners and FinOps before scaling. For a move to another warehouse, verify USAGE permission, route future requests or scheduled jobs through the new warehouse, and drain or safely complete existing work. Running statements cannot be transparently migrated; do not cancel them without the Chapter 81 safety checks.

## 82.62 Do Not Forget to Revert

Temporary emergency scaling can quietly become permanent cost.

Track temporary production changes.

## 82.63 Cost and performance

Compare configurations at the same completed workload volume and service target. Include failures, retries and idle compute. A low credit total can be misleading if fewer requests finished or the batch missed its deadline.

## 82.64 Queue SLA

Example:

```text
Patient360 API:
P95 queue < 1 sec

ETL:
P95 queue < 30 sec
```

The acceptable queue time differs by workload.

## 82.65 Application latency budget

For a synthetic three-second request budget, reserve 0.4 seconds for connection checkout and routing, 0.5 for queueing, 1.6 for compilation and execution, and 0.5 for fetching and rendering. Verify the complete request with traces. Adding independently measured P95 values does not yield the P95 of the whole request.

## 82.66 Warehouse-Level Metrics

Track query count, concurrency, queue time, execution time, warehouse
credits, cluster count, warehouse uptime, and failed queries.

Measure warehouse credits using hourly metering rather than deriving dollars directly from query execution or queue seconds.

```sql
SELECT start_time, warehouse_name, credits_used_compute,
       credits_used_cloud_services, credits_used
FROM SNOWFLAKE.ACCOUNT_USAGE.WAREHOUSE_METERING_HISTORY
WHERE start_time >= DATEADD('day', -7, CURRENT_TIMESTAMP())
ORDER BY start_time, warehouse_name;
```

Hourly metering can lag by three hours and cloud-services usage by six hours. It includes warehouse idle compute. Reported cloud-services credits may differ from net billable credits after adjustments. Reconcile to billing data for charged cost; compare equivalent workload volumes and complete metering windows.

## 82.67 Workload-Level Metrics

Track service, query tag, user, role, query type, latency, queue,
execution, and errors.

Warehouse averages can hide one affected workload.

## 82.68 P50/P95/P99

Do not rely only on averages.

```text
Average = 3 sec
P95 = 18 sec
P99 = 45 sec
```

Users may still experience severe latency.

## 82.69 Queue-time distribution

This report groups successful queries by warehouse over a four-hour window ending one hour ago. The delay allows for Account Usage ingestion. Keep failures and cancellations visible in a separate report to avoid overlooking requests that timed out. Compare the same workload and status mix across windows.

```sql
SELECT warehouse_name, COUNT(*) AS measured_queries,
       SUM(CASE WHEN queued_overload_time > 0 THEN 1 ELSE 0 END) AS queued_queries,
       PERCENTILE_CONT(0.50) WITHIN GROUP (ORDER BY queued_overload_time) / 1000.0 AS p50_queue_sec,
       PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY queued_overload_time) / 1000.0 AS p95_queue_sec,
       PERCENTILE_CONT(0.99) WITHIN GROUP (ORDER BY queued_overload_time) / 1000.0 AS p99_queue_sec,
       PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY execution_time) / 1000.0 AS p95_execution_sec
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE start_time >= DATEADD('hour', -5, CURRENT_TIMESTAMP())
  AND start_time < DATEADD('hour', -1, CURRENT_TIMESTAMP())
  AND warehouse_name IS NOT NULL
  AND execution_status = 'SUCCESS'
  AND queued_overload_time IS NOT NULL
  AND execution_time IS NOT NULL
GROUP BY warehouse_name
ORDER BY p95_queue_sec DESC;
```

Zero waits belong in the distribution. Four waits of 0, 0, 0 and 10 seconds yield one queued query and an interpolated P95 of 8.5 seconds. Filtering to positive waits would yield 10 seconds. Four measured zero waits yield zero queued queries. A missing warehouse row means there were no qualifying observations. Check sample size and telemetry coverage before interpreting it.

## 82.70 Execution and failure checks

Use the same time bounds to check the population excluded from the latency report. A rise in failures can make successful requests appear faster. Check missing timing counts separately because they may overlap with failures.

```sql
SELECT warehouse_name, execution_status, COUNT(*) AS observed_queries,
       SUM(CASE WHEN queued_overload_time IS NULL OR execution_time IS NULL
                THEN 1 ELSE 0 END) AS missing_timings
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE start_time >= DATEADD('hour', -5, CURRENT_TIMESTAMP())
  AND start_time < DATEADD('hour', -1, CURRENT_TIMESTAMP())
  AND warehouse_name IS NOT NULL
GROUP BY warehouse_name, execution_status
ORDER BY warehouse_name, execution_status;
```

For repeatable incident comparisons, substitute identical fixed start and end timestamps with explicit time zone offsets in both queries. Investigate cancellations using authorized query details and client logs.

## 82.71 Patient360 Scenario

Normal:

```text
Application latency:       3 sec
Snowflake execution:       2 sec
Queue:                    <1 sec
```

At 10:00:

```text
Application latency:      38 sec
Snowflake execution:       3 sec
Queue:                    33 sec
```

## 82.72 Investigation

At 10:00 a large EMPI ETL and BI refresh start while API traffic remains
normal.

All three use `SHARED_PROD_WH`.

## 82.73 Test the contention hypothesis

In this synthetic example, overload wait accounts for 33 of the 38 seconds. The ETL and BI schedules identify possible contributors. Check their actual query times, warehouse load, retry volume and cluster events. If queueing falls after rescheduling one workload while API demand and execution remain stable, that supports the contention hypothesis. Record simultaneous changes that could explain the improvement.

## 82.74 Immediate Mitigation

Depending on business priority, pause noncritical ETL, move the ETL
workload, or provide temporary concurrency capacity.

Validate queue and application latency.

## 82.75 Permanent Remediation

Example:

```text
PATIENT360_APP_WH
EMPI_ETL_WH
BI_WH
```

plus capacity baselines and queue alerts.

## 82.76 Scenario — Retry storm

A request waits eight seconds for capacity and needs another four seconds to execute. The client times out at ten seconds and retries immediately. Queue time then rises to 30 seconds and outstanding attempts triple. Trace attempts by request ID, reduce duplicate submissions and address the initial queue before increasing retry limits.

## 82.77 Scenario — Provisioning Delay

```text
Total:          12 sec
Execution:       2 sec
Provisioning:    9 sec
Overload:        0 sec
```

Investigate warehouse resume/provisioning behavior rather than
concurrency overload.

## 82.78 Scenario — Slow SQL

```text
Total:          180 sec
Execution:      176 sec
Overload:         0 sec
```

Do not solve this primarily with multi-cluster scale-out. Investigate
query execution.

## 82.79 Scenario — Transaction Blocking

```text
Total:           70 sec
Execution:        2 sec
Queue:            0 sec
Blocked:         67 sec
```

Use Chapter 81.

## 82.80 First 10-Minute Runbook

1.  Capture query IDs.
2.  Capture application impact.
3.  Check total elapsed time.
4.  Check execution time.
5.  Check queued overload.
6.  Check queued provisioning.
7.  Check transaction blocked time.
8.  Identify warehouse.
9.  Check warehouse state.
10. Check concurrent workload.
11. Identify workload owners.
12. Check recent traffic/batch changes.
13. Check retry behavior.
14. Establish hypothesis.
15. Apply minimum safe mitigation.

Use recent/live telemetry and application metrics first; do not wait for delayed ACCOUNT_USAGE data during active impact. Include compilation and repair time if material.

## 82.81 Queueing Incident Runbook

1.  Confirm high queue time.
2.  Identify affected warehouse.
3.  Determine incident window.
4.  Count concurrent workload.
5.  Identify top workloads.
6.  Identify long-running queries.
7.  Check query tags.
8.  Check application traffic.
9.  Check ETL schedules.
10. Check BI workload.
11. Check retry storm.
12. Check warehouse configuration.
13. Check multi-cluster behavior.
14. Determine temporary mitigation.
15. Validate queue reduction.
16. Validate application SLA.
17. Review cost.
18. Implement permanent remediation.

## 82.82 Provisioning Delay Runbook

1.  Confirm `QUEUED_PROVISIONING_TIME`.
2.  Check warehouse state.
3.  Check auto-suspend.
4.  Check auto-resume.
5.  Check resize events.
6.  Check cluster provisioning.
7.  Compare frequency.
8.  Determine whether behavior violates SLA.
9.  Tune configuration if justified.
10. Validate cost impact.

Correlate resize/resume and cluster events after historical data becomes available:

```sql
SELECT timestamp, warehouse_name, cluster_number,
       event_name, event_reason, event_state, size, cluster_count
FROM SNOWFLAKE.ACCOUNT_USAGE.WAREHOUSE_EVENTS_HISTORY
WHERE timestamp >= DATEADD('hour', -24, CURRENT_TIMESTAMP())
ORDER BY timestamp DESC;
```

Use event state and reason to interpret intermediate events. SIZE and CLUSTER_COUNT are populated on WAREHOUSE_CONSISTENT events. A null value on another event does not mean zero clusters.

## 82.83 Shared Warehouse Runbook

1.  Identify all workloads.
2.  Identify owners.
3.  Measure query volume by workload.
4.  Measure queue by workload.
5.  Identify overlap windows.
6.  Determine SLA differences.
7.  Determine cost attribution.
8.  Isolate latency-sensitive workloads.
9.  Validate performance.
10. Validate cost.

## 82.84 Retry Storm Runbook

1.  Confirm initial latency increase.
2.  Confirm timeout threshold.
3.  Confirm retry count.
4.  Confirm outstanding concurrency growth.
5.  Stop or reduce amplification.
6.  Use bounded retry/backoff.
7.  Restore underlying capacity.
8.  Validate duplicate safety.
9.  Monitor recovery.
10. Fix retry policy.

## 82.85 Capacity Runbook

1.  Establish baseline.
2.  Measure peak concurrency.
3.  Measure P95/P99 queue.
4.  Measure P95/P99 execution.
5.  Identify workload mix.
6.  Identify growth trend.
7.  Test warehouse sizing.
8.  Test multi-cluster behavior if appropriate.
9.  Measure credits.
10. Select configuration meeting SLA/cost goals.
11. Document limits.
12. Monitor.

## 82.86 Evidence Package

Capture incident start/end, query IDs, warehouse, warehouse size,
cluster configuration, queue time, execution time, provisioning time,
transaction blocked time, concurrency, query volume, query tags,
application traffic, retry count, batch schedules, credit consumption,
mitigation, and before/after metrics.

## 82.87 RCA Template

```text
Incident:
Environment:
Application:
Warehouse:
Incident start:
Incident end:
Normal latency:
Incident latency:
P50 queue:
P95 queue:
P99 queue:
Execution time:
Provisioning time:
Transaction blocked time:
Normal concurrency:
Incident concurrency:
Workloads sharing warehouse:
Recent changes:
Retry behavior:
Root cause:
Contributing factors:
Immediate mitigation:
Permanent remediation:
Cost impact:
Monitoring improvement:
Owner:
Due date:
```

## 82.88 Preventive Controls

Use workload isolation, query tagging, dedicated warehouse ownership,
capacity baselines, queue alerts, concurrency monitoring, schedule
staggering, bounded retries, backoff/jitter, connection-pool limits,
cost monitoring, and resource monitors.

## 82.89 Alert Design

Useful:

```text
PATIENT360_APP_WH P95 queued overload exceeds
the agreed production threshold for 10 minutes.
```

Weak:

```text
Warehouse slow.
```

The ten-minute example is a real-time alert objective, not achievable reliably using delayed ACCOUNT_USAGE alone. Use recent query telemetry and application monitoring for fast alerts; use Account Usage for trends, investigations and capacity reviews. Set minimum sample counts, treat missing data as unknown, and tune thresholds by workload.

## 82.90 Capacity Headroom

Maintain reasonable operational headroom for traffic spikes, batch
overlap, failover, unexpected query volume, and business growth.

## 82.91 Capacity Reviews

Review capacity after major application launches, traffic growth, new
pipelines, new BI workloads, large data growth, warehouse architecture
changes, and performance incidents.

## 82.92 Query Governance

Use dedicated roles, dedicated warehouses, query tags, ownership,
monitoring, and cost attribution.

## 82.93 Cost Attribution

If multiple teams share a warehouse, cost attribution becomes difficult.

Isolation can improve both operational and FinOps accountability.

## 82.94 Warehouse Naming

Good:

```text
PATIENT360_APP_PROD_WH
EMPI_ETL_PROD_WH
FINANCE_BI_PROD_WH
```

Less useful:

```text
WH1
WH2
NEW_WH
```

## 82.95 Production Standards

For each warehouse document purpose, owner, environment, workloads,
size, scaling policy, min/max clusters, auto suspend/resume, resource
monitor, SLA, expected concurrency, cost center, and runbook.

## 82.96 Monitoring Dashboard

Recommended dashboard sections:

```text
Warehouse state
Query volume
Concurrent queries
Queue time
Execution time
Provisioning time
Transaction blocking
P50/P95/P99
Warehouse credits
Cluster count
Application latency
Retry rate
```

## 82.97 Top Queued Warehouses

```sql
SELECT
    WAREHOUSE_NAME,
    COUNT(*) AS QUEUED_QUERY_COUNT,
    SUM(QUEUED_OVERLOAD_TIME) / 1000 AS QUEUED_SECONDS
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE START_TIME >= DATEADD('hour', -4, CURRENT_TIMESTAMP())
  AND WAREHOUSE_NAME IS NOT NULL
  AND QUEUED_OVERLOAD_TIME > 0
GROUP BY WAREHOUSE_NAME
ORDER BY QUEUED_SECONDS DESC;
```

## 82.98 Top Queued Users

```sql
SELECT
    USER_NAME,
    COUNT(*) AS QUEUED_QUERY_COUNT,
    SUM(QUEUED_OVERLOAD_TIME) / 1000 AS QUEUED_SECONDS
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE START_TIME >= DATEADD('hour', -4, CURRENT_TIMESTAMP())
  AND WAREHOUSE_NAME IS NOT NULL
  AND QUEUED_OVERLOAD_TIME > 0
GROUP BY USER_NAME
ORDER BY QUEUED_SECONDS DESC;
```

## 82.99 Top Queued Query Types

```sql
SELECT
    QUERY_TYPE,
    COUNT(*) AS QUEUED_QUERY_COUNT,
    SUM(QUEUED_OVERLOAD_TIME) / 1000 AS QUEUED_SECONDS
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE START_TIME >= DATEADD('hour', -4, CURRENT_TIMESTAMP())
  AND WAREHOUSE_NAME IS NOT NULL
  AND QUEUED_OVERLOAD_TIME > 0
GROUP BY QUERY_TYPE
ORDER BY QUEUED_SECONDS DESC;
```

## 82.100 Hourly Queue Trend

```sql
SELECT
    DATE_TRUNC('hour', START_TIME) AS HOUR,
    WAREHOUSE_NAME,
    COUNT(*) AS QUERY_COUNT,
    SUM(QUEUED_OVERLOAD_TIME) / 1000 AS QUEUED_SECONDS
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE START_TIME >= DATEADD('day', -1, CURRENT_TIMESTAMP())
  AND WAREHOUSE_NAME IS NOT NULL
  AND QUEUED_OVERLOAD_TIME IS NOT NULL
GROUP BY
    DATE_TRUNC('hour', START_TIME),
    WAREHOUSE_NAME
ORDER BY HOUR, WAREHOUSE_NAME;
```

Hourly query counts and summed queue seconds are attributed to query start time, not apportioned across actual wait intervals. They can exceed an hour because requests wait concurrently. Use WAREHOUSE_LOAD_HISTORY for interval-level load.

## 82.101 Queue vs Execution

```sql
SELECT
    WAREHOUSE_NAME,
    SUM(QUEUED_OVERLOAD_TIME) / 1000 AS QUEUE_SECONDS,
    SUM(EXECUTION_TIME) / 1000 AS EXECUTION_SECONDS
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE START_TIME >= DATEADD('hour', -4, CURRENT_TIMESTAMP())
  AND WAREHOUSE_NAME IS NOT NULL
  AND QUEUED_OVERLOAD_TIME IS NOT NULL
  AND EXECUTION_TIME IS NOT NULL
GROUP BY WAREHOUSE_NAME
ORDER BY QUEUE_SECONDS DESC;
```

Use this as one signal, not as a complete performance diagnosis.

Summed query durations can exceed wall-clock duration and are not warehouse utilization, billing time or average concurrency. Track zero-wait queries and latency distributions separately.

## 82.102 Incident communication

Example after confirming the mitigation and measuring recovery in the synthetic Patient360 scenario.

> Patient360 requests took 38 seconds during the incident, including 33 seconds waiting for warehouse capacity. ETL and dashboard refreshes overlapped on the shared warehouse. We routed new ETL jobs to a separate warehouse and allowed running statements to finish. Queue times and application latency are falling. We’re checking the ETL completion deadline and the cost of the change.

## 82.103 Common Mistakes

Avoid calling every delay slow SQL, looking only at total elapsed time,
ignoring queue/provisioning/transaction metrics, resizing without
evidence, scaling up for pure concurrency, scaling out for one slow
query, assuming multi-cluster fixes bad SQL, sharing every workload on
one warehouse, ignoring retry storms, connection pools, Kubernetes
autoscaling, top-of-hour batch collisions, BI fan-out, P95/P99, workload
attribution, cost validation, or leaving emergency scaling permanently.

## 82.104 SRE/DBRE Checklist

- [ ] Customer impact captured
- [ ] Query IDs captured
- [ ] Warehouse identified
- [ ] Total elapsed checked
- [ ] Execution time checked
- [ ] Queued overload checked
- [ ] Queued provisioning checked
- [ ] Repair queue checked where relevant
- [ ] Transaction blocked time checked
- [ ] Queue percentage calculated
- [ ] Warehouse state/size checked
- [ ] Cluster configuration checked
- [ ] Concurrent workload identified
- [ ] Query tags reviewed
- [ ] ETL/BI overlap reviewed
- [ ] Application traffic/retries reviewed
- [ ] Connection pool/autoscaling reviewed
- [ ] Baseline comparison completed
- [ ] Scale-up vs scale-out decision evidence based
- [ ] Temporary changes documented
- [ ] Application SLA validated
- [ ] Cost impact validated
- [ ] Permanent remediation assigned
- [ ] Monitoring updated

## 82.105 Decision guide

| Dominant signal | First step | What to verify after mitigation |
| --- | --- | --- |
| Overload | Identify running workloads, retries and cluster limits | P95 wait, throughput and cost per completed workload |
| Provisioning | Align the first slow requests with resume and resize events | Cold-start latency and idle credits |
| Repair | Capture affected query IDs and escalate persistent symptoms | Repair waits and application errors subside |
| Blocking | Trace the waiting transaction and lock holder using Chapter 81 | Data reconciles and writes recover |
| Execution | Compare query profiles for similar input sizes | Execution improves without shifting the delay to another workload |
| Compilation | Review metadata activity and changes in query shape | Compilation time returns to baseline |
| Client-only delay | Trace pool checkout, retries and result retrieval | End-to-end request latency recovers |

For mixed signals, preserve a timeline and retest after each approved change.

## 82.106 Quick Reference

Use SHOW for current warehouse state and 82.6 for recent queries. The Account Usage reports below can lag. Rankings in 82.97–82.99 describe who experienced wait and cannot identify which workload consumed the capacity.

```sql
SHOW WAREHOUSES;

SELECT
    QUERY_ID,
    USER_NAME,
    WAREHOUSE_NAME,
    QUERY_TYPE,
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
ORDER BY QUEUED_OVERLOAD_TIME DESC NULLS LAST;

SELECT
    QUERY_ID,
    WAREHOUSE_NAME,
    ROUND(
        QUEUED_OVERLOAD_TIME * 100.0 /
        NULLIF(TOTAL_ELAPSED_TIME, 0),
        2
    ) AS QUEUE_PCT
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE START_TIME >= DATEADD('hour', -4, CURRENT_TIMESTAMP())
  AND WAREHOUSE_NAME IS NOT NULL
  AND TOTAL_ELAPSED_TIME > 0
  AND QUEUED_OVERLOAD_TIME IS NOT NULL
ORDER BY QUEUE_PCT DESC;

SELECT
    WAREHOUSE_NAME,
    COUNT(*) AS QUERY_COUNT,
    SUM(QUEUED_OVERLOAD_TIME) / 1000 AS QUEUED_SECONDS
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE START_TIME >= DATEADD('hour', -4, CURRENT_TIMESTAMP())
  AND WAREHOUSE_NAME IS NOT NULL
  AND QUEUED_OVERLOAD_TIME IS NOT NULL
GROUP BY WAREHOUSE_NAME
ORDER BY QUEUED_SECONDS DESC;
```

## 82.107 Key Principles

1.  Total elapsed time is not execution time.
2.  Always break query duration into components.
3.  Queueing and slow SQL are different problems.
4.  Transaction blocking and queueing are different problems.
5.  Provisioning delay and overload queueing are different.
6.  High overload queue time points toward concurrency pressure.
7.  High execution time points toward query execution.
8.  High blocked time points toward transactions.
9.  Identify the affected warehouse.
10. Identify every workload sharing that warehouse.
11. Query count alone does not measure workload cost.
12. Understand workload mix.
13. Use query tags.
14. Use dedicated service identities.
15. Workload isolation improves predictability.
16. Workload isolation improves blast-radius control.
17. Workload isolation improves cost attribution.
18. Scale up and scale out solve different problems.
19. Larger warehouses do not automatically solve concurrency.
20. Additional clusters do not automatically accelerate one query.
21. Evaluate multi-cluster configuration against workload needs.
22. Monitor auto-suspend/resume behavior.
23. Investigate provisioning delay separately.
24. Compare incident metrics with baseline.
25. Distinguish burst from sustained contention.
26. Stagger workloads when appropriate.
27. Control retry amplification.
28. Use bounded retries.
29. Use backoff and jitter.
30. Monitor application connection pools.
31. Consider application autoscaling impact.
32. Understand BI query fan-out.
33. Protect latency-sensitive workloads from heavy ETL.
34. Track P50/P95/P99.
35. Monitor queue and execution separately.
36. Maintain capacity headroom.
37. Validate performance and cost after scaling.
38. Revert temporary emergency changes when appropriate.
39. Assign warehouse ownership.
40. Capacity planning is an ongoing production responsibility.

## 82.108 Chapter Completion Checklist

After completing this chapter, you should be able to:

-   Explain Snowflake resource contention.
-   Distinguish queueing from execution.
-   Interpret overload, provisioning, repair, and transaction-blocked
    timing.
-   Calculate queue percentage.
-   Identify highly queued workloads.
-   Troubleshoot warehouse concurrency.
-   Identify noisy-neighbor workloads.
-   Design workload isolation.
-   Explain scale-up vs scale-out.
-   Understand multi-cluster warehouse use cases.
-   Investigate auto-suspend/resume and provisioning latency.
-   Distinguish burst from sustained contention.
-   Identify top-of-hour workload collisions.
-   Troubleshoot retry storms.
-   Evaluate connection-pool concurrency.
-   Evaluate Kubernetes autoscaling impact.
-   Investigate BI dashboard fan-out.
-   Build warehouse/workload baselines.
-   Monitor P50/P95/P99 queue and execution.
-   Execute queueing, provisioning, shared-warehouse, retry-storm, and
    capacity runbooks.
-   Create evidence-based incident communications.
-   Produce a resource-contention RCA.
-   Build production warehouse monitoring.
-   Balance performance, SLA, and Snowflake cost.

## Official references

- [Query history view](https://docs.snowflake.com/en/sql-reference/account-usage/query_history)
- [Query history table functions](https://docs.snowflake.com/en/sql-reference/functions/query_history)
- [Warehouse load history](https://docs.snowflake.com/en/sql-reference/account-usage/warehouse_load_history)
- [Warehouse events history](https://docs.snowflake.com/en/sql-reference/account-usage/warehouse_events_history)
- [Warehouse metering history](https://docs.snowflake.com/en/sql-reference/account-usage/warehouse_metering_history)
- [Warehouse considerations](https://docs.snowflake.com/en/user-guide/warehouses-considerations)
- [Multi-cluster warehouses](https://docs.snowflake.com/en/user-guide/warehouses-multicluster)
- [Concurrency controls](https://docs.snowflake.com/en/user-guide/performance-query-warehouse-max-concurrency)
- [Parameters](https://docs.snowflake.com/en/sql-reference/parameters)
- [Compute costs](https://docs.snowflake.com/en/user-guide/cost-understanding-compute)
- [Resource monitors](https://docs.snowflake.com/en/user-guide/resource-monitors)
- [Continuous percentiles](https://docs.snowflake.com/en/sql-reference/functions/percentile_cont)

[Previous — Locks, transactions and concurrency](81-snowflake-locks-transactions-concurrency.md) · [Next — Metadata and cloud services performance](83-snowflake-metadata-cloud-services-performance.md)
