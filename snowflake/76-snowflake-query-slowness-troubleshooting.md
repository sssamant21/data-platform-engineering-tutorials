# Chapter 76 — Snowflake Query Slowness Troubleshooting

## 76.1 Locate the delay before changing compute

Start with one affected request and a comparable healthy request. Match each application trace to its Snowflake query IDs. Record UTC times, retry attempts, warehouse and customer impact.

| Evidence | Next step |
| --- | --- |
| No matching query | Check pool acquisition, authentication and request submission in §§76.75–80 |
| Active query | Check status and age in §76.9 |
| Completed query | Compare server timing with the baseline in §§76.12–15 |
| High wait time | Separate overload, provisioning, repair and blocking in §§76.16–24 |
| High execution time | Inspect operators and cardinality in §§76.29–54 |
| Uncertain cause | Use the decision table in §76.90 and the rehearsal in §76.115 |

Use [Chapter 75](75-snowflake-production-administration-runbook.md) to verify the account, role and environment. Replace OPS_DB and angle-bracket placeholders with approved monitoring targets. Read queries can incur credits. Protect identifiers, SQL text, parameters and profiles. Keep experiments in a dedicated nonproduction session. Never replay a production write to measure performance.

## 76.2 Troubleshooting Objectives

For every slow-query incident determine what query is slow, when it
became slow, scope, warehouse, whether the delay is queueing or
execution, recent SQL/data/configuration changes, spilling, pruning,
concurrency, workload overlap, and whether the latency is actually
inside Snowflake.

## 76.3 Standard Workflow

REPORT → VERIFY → IDENTIFY QUERY → CAPTURE BASELINE → BREAK DOWN RUNTIME
→ QUERY PROFILE → ROOT CAUSE → REMEDIATE → VALIDATE → PREVENT.

## 76.4 Define the Problem

Capture application, environment, query ID, warehouse, user, role, start
time, normal runtime, current runtime, frequency, and customer impact.

## 76.5 Patient360 example

A patient search normally returns in four seconds. At 13:20 UTC an application trace takes 45 seconds on PATIENT360_WH. Treat those as end-to-end durations. Sections 76.97–103 follow the same synthetic incident through validation.

## 76.6 Determine Scope

Determine whether the issue affects one query, one application, one
warehouse, multiple warehouses, or the entire account.

## 76.7 Interpret scope as a clue

One slow query family suggests a change in SQL, input distribution or selectivity. Several unrelated families slowing on one warehouse suggest shared demand. A cross-warehouse issue calls for checks of shared services, recent releases, network paths and account health. Confirm the hypothesis with measurements.

## 76.8 Correlate the request

Collect the query ID from the driver, SQL API statement handle or Snowsight. One business request may issue multiple statements or retries. Preserve their ordering and overlap. Use a restricted trace ID for correlation and omit patient identifiers.

## 76.9 Find recent and active statements

For an incident in progress, start with Snowsight or this Information Schema function. The example puts active work first, including statements waiting for compute or another transaction.

```sql
SELECT query_id, warehouse_name, execution_status, start_time,
       CASE WHEN LOWER(execution_status) IN
                 ('running', 'queued', 'blocked', 'resuming_warehouse')
            THEN DATEDIFF('second', start_time, CURRENT_TIMESTAMP())
       END AS active_age_seconds,
       total_elapsed_time AS elapsed_ms, queued_overload_time AS overload_ms,
       query_parameterized_hash
FROM TABLE(OPS_DB.INFORMATION_SCHEMA.QUERY_HISTORY_BY_WAREHOUSE(
    WAREHOUSE_NAME => '<WAREHOUSE_NAME>',
    END_TIME_RANGE_START => DATEADD('hour', -1, CURRENT_TIMESTAMP()),
    RESULT_LIMIT => 10000
))
ORDER BY active_age_seconds DESC NULLS LAST, start_time DESC
LIMIT 100;
```

Omitting END_TIME_RANGE_END includes active statements. Age includes waiting. The function selects up to 10,000 visible rows before outer filters. A missing row can indicate limited access, a busy warehouse or an incorrect time window. Narrow by session or user if necessary. Account Usage query history can lag up to 45 minutes.

## 76.10 Historical Runtime

Compare current runtime against historical executions rather than
judging a single execution.

## 76.11 Query Hash

Where appropriate use `QUERY_HASH` and `QUERY_PARAMETERIZED_HASH` to
group repeated query shapes. `QUERY_HASH` identifies canonicalized text; `QUERY_PARAMETERIZED_HASH` also groups eligible literal variations, not every semantically equivalent query. Compare the corresponding hash versions and control selectivity, warehouse, cache and data changes.

## 76.12 Build a comparable baseline

Use an incident start with an explicit UTC offset. The example groups the preceding seven days of successful SELECT executions by hour, warehouse size and hash version. Use matching time-of-day and workload cohorts. Replace the sample timestamp and both filter values.

```sql
WITH incident AS (
    SELECT TO_TIMESTAMP_TZ('2026-01-15 13:20:00 +00:00') AS started_at
)
SELECT DATE_TRUNC('hour', h.end_time) AS hour_start,
       h.query_parameterized_hash_version, h.warehouse_size,
       COUNT(*) AS executions,
       PERCENTILE_CONT(0.50) WITHIN GROUP (ORDER BY h.total_elapsed_time) / 1000 AS p50_s,
       PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY h.total_elapsed_time) / 1000 AS p95_s,
       PERCENTILE_CONT(0.99) WITHIN GROUP (ORDER BY h.total_elapsed_time) / 1000 AS p99_s
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY h
CROSS JOIN incident i
WHERE h.end_time >= DATEADD('day', -7, i.started_at)
  AND h.end_time < i.started_at
  AND h.warehouse_name = '<WAREHOUSE_NAME>'
  AND h.query_parameterized_hash = '<verified-hash>'
  AND h.query_type = 'SELECT'
  AND LOWER(h.execution_status) = 'success'
GROUP BY 1, 2, 3
ORDER BY hour_start DESC;
```

Use a UTC reporting session. The first and last hours can be partial, and recent records can still be arriving. Compare complete, matched windows. Confirm the incident hash version from Account Usage once available. Include counts and report failures, cancellations and timeouts separately. For short hybrid-table queries, use AGGREGATE_QUERY_HISTORY and application measurements.

## 76.13 Important Timing Fields

Review `TOTAL_ELAPSED_TIME`, `COMPILATION_TIME`, `EXECUTION_TIME`,
`QUEUED_PROVISIONING_TIME`, `QUEUED_REPAIR_TIME`,
`QUEUED_OVERLOAD_TIME`, and `TRANSACTION_BLOCKED_TIME`.

## 76.14 Inspect one recent query

Use the timing breakdown for a completed statement. If it is still active, collect a second snapshot after completion. For an older incident query SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY by ID instead.

```sql
SELECT query_id, execution_status, warehouse_name, warehouse_size,
       total_elapsed_time, compilation_time, execution_time,
       queued_provisioning_time, queued_repair_time,
       queued_overload_time, transaction_blocked_time,
       ROUND(100.0 * queued_overload_time / NULLIF(total_elapsed_time, 0), 1)
           AS overload_pct
FROM TABLE(OPS_DB.INFORMATION_SCHEMA.QUERY_HISTORY_BY_WAREHOUSE(
    WAREHOUSE_NAME => '<WAREHOUSE_NAME>',
    END_TIME_RANGE_START => DATEADD('hour', -4, CURRENT_TIMESTAMP()),
    RESULT_LIMIT => 10000
))
WHERE query_id = '<verified-query-id>';
```

The duration columns are milliseconds. An undefined percentage or absent result requires investigation. Do not treat it as zero queueing.

## 76.15 Runtime Decomposition

Separate compilation, queueing, transaction blocking, execution, and
other overhead. The largest component usually determines the next
investigation. Do not assume the timing columns add up exactly to end-to-end latency; capture client timings independently. Missing values and overlapping/other phases can affect interpretation.

## 76.16 Queued Overload Time

High `QUEUED_OVERLOAD_TIME` generally indicates insufficient immediately
available execution capacity for the concurrent workload.

## 76.17 Typical Queueing Causes

Concurrency spikes, simultaneous queries, ETL/BI overlap, batch
workloads, insufficient concurrency capacity, and long-running queries.

## 76.18 Queueing Response

Consider query optimization, workload isolation, schedule separation,
multi-cluster strategy, or resizing depending on evidence.

## 76.19 Queued Provisioning Time

High `QUEUED_PROVISIONING_TIME` indicates waiting while compute is
created, resumed, or resized.

## 76.20 Typical Provisioning Scenario

Warehouse suspended → query arrives → warehouse resumes → query waits.

## 76.21 Provisioning Interpretation

A small resume delay can be normal and is not automatically a
performance defect.

## 76.22 Queued Repair Time

Review `QUEUED_REPAIR_TIME`. Unusual elevation across workloads may
require broader warehouse/platform investigation.

## 76.23 Check current locks and transactions

If TRANSACTION_BLOCKED_TIME is high, inspect the affected user’s sessions with authorized access.

```sql
SHOW LOCKS;
SHOW TRANSACTIONS;
```

These commands default to the current user. An empty result does not exclude another user’s transaction or a lock that has already cleared. Coordinate broader investigation with the authorized account administrator. Correlate transaction IDs, waiting resources and application owners before intervention.

## 76.24 Transaction Blocking

Investigate concurrent DML, explicit/long transactions, and conflicting
writes. Inspect the relevant transaction/lock history and owning application before intervention. Do not cancel or abort a blocking transaction without verifying ownership, impact and rollback implications.

## 76.25 High Compilation Time

If compilation is a large portion of total runtime, investigate SQL
complexity.

## 76.26 Compilation Contributors

Complex SQL, many joins, large UNION structures, deeply nested views,
generated SQL, and metadata-heavy operations can contribute.

## 76.27 Compilation vs Execution

A larger warehouse does not automatically solve compilation bottlenecks.

## 76.28 High Execution Time

If `EXECUTION_TIME` dominates, inspect Query Profile.

## 76.29 Identify an expensive operator

For supported completed queries from the last 14 days, use a role with MONITOR or OPERATE on the execution warehouse. Start with counts and timing to avoid exporting raw operator attributes.

```sql
SELECT step_id, operator_id, operator_type,
       operator_statistics:input_rows::NUMBER AS input_rows,
       operator_statistics:output_rows::NUMBER AS output_rows,
       execution_time_breakdown
FROM TABLE(GET_QUERY_OPERATOR_STATS('<verified-query-id>'))
ORDER BY step_id, operator_id;
```

Locate the operator in Snowsight Query Profile using its step and operator ID. Compare actual inputs, output and spill with a healthy execution. Missing statistics can be inapplicable. Inspect individual join inputs in the graph. Timing percentages should not be summed across parallel operators to estimate wall time.

## 76.30 Large Table Scan

Investigate bytes scanned, partitions scanned/total, rows scanned, and
rows returned.

## 76.31 Scan Warning Example

```text
Rows scanned: 2,000,000,000
Rows returned: 10
```

For a selective query this deserves pruning/filter investigation.

## 76.32 Micro-Partition Pruning

Snowflake uses micro-partition metadata to avoid scanning partitions
that cannot contain required data.

## 76.33 Measure partitions scanned

For one scan operator, 2,000 of 100,000 partitions scanned means 2% scanned and 98% eliminated. Verify that the predicate and result actually require a small subset.

## 76.34 Recognize a scan regression

Scanning 95,000 of 100,000 partitions means 95% scanned. A broad analytical report may need that coverage. A narrow lookup with the same result volume deserves investigation. Compare the same table and filter range before treating this as a regression.

## 76.35 Poor Pruning Causes

Nonselective filters, changed distribution/access patterns, poor
clustering for the workload, transformations around filter columns, or
predicates unable to eliminate enough partitions.

## 76.36 Use a bounded, typed filter

For a synthetic table with a DATE column, use a half-open range. The upper boundary excludes the first day of the next month.

```sql
SELECT event_id, status
FROM <LAB_DB>.<LAB_SCHEMA>.<EVENT_TABLE>
WHERE service_date >= DATE '2026-10-01'
  AND service_date < DATE '2026-11-01'
  AND status = 'ACTIVE';
```

For timestamp columns define the business time zone and use matching typed boundaries. Compare result correctness and scan operators before crediting a rewrite with better pruning.

## 76.37 Avoid Unnecessary Data

Avoid `SELECT *` when only a few columns are required.

## 76.38 SELECT \* Impact

Unnecessary columns can increase processing, transfer, and client
memory.

## 76.39 LIMIT Is Not Universal Optimization

`LIMIT 10` does not guarantee expensive scans, joins, sorting, or
aggregation can be avoided.

## 76.40 Join Investigation

Review join type, input/output rows, keys, duplicates, and data
explosion.

## 76.41 Estimate join output before executing a large join

A join of 10 million left rows and 5 million right rows produces 900 million rows. That is 90 times the larger input. Determine whether the expected output grain permits multiple matches on both sides before modifying the query.

## 76.42 Common Cause

Many-to-many joins caused by non-unique keys can dramatically increase
intermediate rows.

## 76.43 Validate join cardinality

For an inner equality join, a key with two left rows and three right rows produces six pairs. This synthetic query estimates matches from grouped counts without materializing every pair.

```sql
WITH left_events AS (
    SELECT 101 AS event_id UNION ALL SELECT 101 UNION ALL SELECT 102
), right_events AS (
    SELECT 101 AS event_id UNION ALL SELECT 101 UNION ALL SELECT 101
    UNION ALL SELECT 102
), l AS (
    SELECT event_id, COUNT(*) AS left_n FROM left_events GROUP BY event_id
), r AS (
    SELECT event_id, COUNT(*) AS right_n FROM right_events GROUP BY event_id
)
SELECT l.event_id, l.left_n, r.right_n, l.left_n * r.right_n AS expected_pairs
FROM l JOIN r ON l.event_id = r.event_id
ORDER BY l.event_id;
```

Expect six pairs for 101 and one for 102. If only one row per event is valid, investigate the missing key or version rule. Group by the entire join key in real workloads. Ordinary equality excludes NULL matches. Outer joins, null-safe equality and extra predicates require different accounting. Verify uniqueness in the data because standard-table primary and unique constraints do not enforce it.

## 76.44 Expensive Aggregation

Review GROUP BY cardinality, DISTINCT, COUNT(DISTINCT), intermediate
datasets, and spilling.

## 76.45 DISTINCT as a Symptom

Do not use DISTINCT merely to hide duplicates caused by an incorrect
join.

## 76.46 Sort Operations

Large ORDER BY, window, and ranking operations can require substantial
compute and memory.

## 76.47 Window Functions

Review ROW_NUMBER, RANK, DENSE_RANK, LAG, LEAD, partition sizes, and
ordering.

## 76.48 Spilling

Intermediate data may spill when operations cannot remain entirely in
warehouse memory.

## 76.49 Spill Metrics

Review `BYTES_SPILLED_TO_LOCAL_STORAGE` and
`BYTES_SPILLED_TO_REMOTE_STORAGE`.

## 76.50 Local Spill

Significant local spill can indicate memory pressure or large
intermediate operations.

## 76.51 Remote Spill

Remote spilling is generally more expensive and is an important
performance warning. A small nonzero remote-spill metric alone is not proof of memory pressure: eligible queries can write a small amount to remote storage when Query Acceleration Service is enabled. Correlate meaningful spill volumes with operator details and latency.

## 76.52 Compare spill on two completed executions

```sql
SELECT query_id, warehouse_name, warehouse_size, total_elapsed_time,
       bytes_scanned, partitions_scanned, partitions_total,
       bytes_spilled_to_local_storage, bytes_spilled_to_remote_storage
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE query_id IN ('<healthy-query-id>', '<slow-query-id>');
```

Check that both IDs returned. For database-wide scans, query-level partition totals can combine multiple tables. Use the profile for per-table comparisons. Wait for reporting latency before concluding that a query has no spill.

## 76.53 Spill Causes

Large joins, aggregations, sorts, windows, intermediate results, or
insufficient memory for the workload.

## 76.54 Spill Remediation

Optimize SQL, reduce intermediate data, filter earlier, fix join
cardinality, pre-aggregate, or scale when justified.

## 76.55 Bytes Scanned

Compare bytes scanned, rows returned, and historical scan volume.

## 76.56 Data Growth

Unchanged SQL can slow as data grows substantially.

## 76.57 Data Change Questions

Check row-count growth, distribution, clustering, retention, and
selectivity changes.

## 76.58 Clustering Is Workload-Specific

Do not add clustering keys to every large table. Evaluate repeated
selective access patterns.

## 76.59 Clustering Tradeoff

Potential benefit is better pruning; potential cost is additional
maintenance/credits. Evaluate clustering for selective patterns and test the benefit against ongoing automatic clustering compute and storage churn. Do not enable it during an incident without approved cost and impact review.

## 76.60 Search Optimization Service

For appropriate selective lookup workloads, Search Optimization Service
may help. Evaluate benefit and cost, edition/feature availability, supported predicates and ongoing maintenance. It is not a general replacement for correcting joins or broad scans.

## 76.61 Query Acceleration Service

For eligible workloads, evaluate Query Acceleration Service based on
eligibility, performance, and cost. QAS uses additional serverless compute for eligible parts of queries; it is not a guaranteed fix for arbitrary SQL or queueing. Verify eligibility and measured end-to-end benefit.

## 76.62 Materialization

For repeated expensive transformations consider precomputed tables,
dynamic tables, materialized views, or aggregated tables where
appropriate.

## 76.63 Result Cache

Persisted query results can be reused when conditions permit.

## 76.64 Cache Can Distort Testing

A query may appear very fast because cached results were reused.

## 76.65 Control persisted result reuse

Use a fresh, disposable benchmark session on authorized test compute. Capture the effective parameter values and their source levels before changing the session.

```sql
SHOW PARAMETERS LIKE 'USE_CACHED_RESULT' IN SESSION;
SHOW PARAMETERS LIKE 'QUERY_TAG' IN SESSION;
```

Verify the exact keys in the output because underscores in LIKE are wildcards. In that same dedicated session, disable persisted result reuse for the comparison.

```sql
ALTER SESSION SET USE_CACHED_RESULT = FALSE;
```

Run the approved read-only benchmark, then close the disposable session even if a test fails. If a reusable session is unavoidable, restore prior explicit session values. Use ALTER SESSION UNSET only for previously inherited parameters. Verify restoration before releasing a connection. This setting leaves warehouse-local caching in effect.

## 76.66 Warehouse-Local Cache

Repeated queries on an active warehouse can behave differently after
suspension/resume. Warehouse suspension discards the local data cache. Do not suspend a shared production warehouse just to create a cold-cache benchmark; use approved isolated test compute.

## 76.67 Run a controlled comparison

1. Freeze the input snapshot and parameter set. Define the output contract, latency target and credit budget in advance.
2. Keep role, warehouse, concurrency, session parameters and cache conditions comparable. Record warm-up runs separately.
3. Alternate baseline and candidate executions. Capture query IDs, client duration, queueing, execution, scan volume and spill for every attempt.
4. Verify keys, duplicates, nulls and values before comparing speed. Include failures and report sample size.
5. Repeat under representative concurrency. Reject a faster candidate that changes results, breaches cost limits or shifts latency to another workload.

## 76.68 Bigger Is Not Always the First Fix

Scaling does not fix bad joins, unnecessary processing, poor isolation,
bad filters, transaction blocking, or application latency.

## 76.69 Resize Test

Capture before → obtain authorization → resize approved test/production compute as applicable → compare new executions under comparable conditions → measure runtime and cost → decide → restore if unnecessary. Standard warehouse resizing affects new queries, not already-running ones. Preserve availability and reconcile Terraform-managed configuration.

## 76.70 Concurrent Workload

A query may be fast alone and slow during peak concurrency.

## 76.71 Check Timing

Compare slow executions with concurrent query count, queueing, batch
schedules, BI usage, and ETL jobs. Recent warehouse load for the last hour (replace authorized database/warehouse; omit the latest minute because it can be inaccurate):

```sql
SELECT START_TIME, END_TIME, AVG_RUNNING, AVG_QUEUED_LOAD,
       AVG_QUEUED_PROVISIONING, AVG_BLOCKED
FROM TABLE(OPS_DB.INFORMATION_SCHEMA.WAREHOUSE_LOAD_HISTORY(
    DATE_RANGE_START => DATEADD('hour', -1, CURRENT_TIMESTAMP()),
    DATE_RANGE_END => DATEADD('minute', -1, CURRENT_TIMESTAMP()),
    WAREHOUSE_NAME => '<WAREHOUSE_NAME>'
))
ORDER BY START_TIME;
```

This interval returns five-second buckets. Ten seconds of aggregate execution across concurrent queries in a five-second bucket gives AVG_RUNNING = 2. These are average query-load ratios, not CPU utilization percentages, and may exceed 1. For historical trends use `ACCOUNT_USAGE.WAREHOUSE_LOAD_HISTORY` (up to three hours of latency).

## 76.72 Shared Warehouse Problem

Application, ETL, BI, and ad-hoc workloads sharing one warehouse can
contend.

## 76.73 Workload Isolation

Where justified use separate warehouses such as `PATIENT360_APP_WH`,
`PATIENT360_ETL_WH`, and `PATIENT360_BI_WH`.

## 76.74 Multi-Cluster Warehouses

Multi-cluster warehouses can help concurrency-heavy workloads but do not
automatically fix one poor query. Standard multi-cluster warehouses require Enterprise Edition or higher; review scaling policy, min/max clusters and credit consumption. Distinguish scale-out for concurrency from scale-up for per-query compute.

## 76.75 Compare the same request across layers

A 35-second API request containing one two-second SQL statement leaves 33 seconds outside that statement’s reported interval if the timings are nested. Check trace spans before assigning the difference to a particular component. For parallel statements, inspect the critical path instead of summing overlapping durations.

## 76.76 Application Investigation

Check connection pools, network, serialization, gateways, retries,
application processing, and downstream dependencies.

## 76.77 Large Result Set

Fast SQL can feel slow if millions of rows must be transferred and
processed.

## 76.78 Result Questions

Determine returned rows/bytes, whether all are required, and whether
aggregation can occur in Snowflake.

## 76.79 Client Bottleneck

Measure server-side runtime separately from end-to-end latency.

## 76.80 Network Investigation

Consider client location, region, private connectivity, proxy, firewall,
DNS, packet loss, and network path.

## 76.81 Query Tagging

```sql
ALTER SESSION SET QUERY_TAG =
'service=patient360,env=dev,operation=patient-search';
```

Use a non-sensitive tag; never embed patient identifiers, credentials or raw parameters. Set per workload/session and reset or restore the tag before returning pooled connections.

## 76.82 Compare Good vs Bad Execution

Compare runtime, warehouse/size, queueing, compilation, execution, bytes
scanned, spill, rows, time, and concurrency.

## 76.83 Queueing example

| Metric | Healthy | Slow |
| --- | ---: | ---: |
| Snowflake elapsed | 4 s | 42 s |
| Overload queue | 0 s | 35 s |
| Execution | 3.5 s | 5 s |
| Remote spill | 0 B | 0 B |

Overload waiting accounts for 83.3% of the slow statement. Inspect concurrent workloads in §76.71.

## 76.84 Execution regression example

| Metric | Healthy | Slow |
| --- | ---: | ---: |
| Snowflake elapsed | 5 s | 55 s |
| Overload queue | 0 s | 0 s |
| Execution | 4 s | 54 s |
| Remote spill | 0 GB | 30 GB |

Inspect the spilling operator and its inputs. Verify any change in join output, sort width or data distribution.

## 76.85 Scan regression example

| Metric | Healthy | Slow |
| --- | ---: | ---: |
| Partitions scanned | 2,000 | 95,000 |
| Total partitions | 100,000 | 100,000 |
| Rows returned | 100 | 110 |

Scan count rose 47.5 times while returned rows increased 10%. Confirm comparable predicates and inspect the affected scan operator. These measurements alone cannot establish table growth.

## 76.86 Slowest historical statements

Sections 76.86–89 use a four-hour completion window ending one hour ago to allow for Account Usage latency. Use §76.9 for current activity. These rankings highlight individual statements, not service percentiles.

```sql
SELECT QUERY_ID, WAREHOUSE_NAME, QUERY_TYPE,
       TOTAL_ELAPSED_TIME, EXECUTION_TIME,
       QUEUED_OVERLOAD_TIME, START_TIME
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE END_TIME >= DATEADD('hour', -5, CURRENT_TIMESTAMP())
  AND END_TIME < DATEADD('hour', -1, CURRENT_TIMESTAMP())
  AND WAREHOUSE_NAME = '<WAREHOUSE_NAME>'
ORDER BY TOTAL_ELAPSED_TIME DESC NULLS LAST
LIMIT 50;
```

## 76.87 Highest overload wait

```sql
SELECT QUERY_ID, WAREHOUSE_NAME, TOTAL_ELAPSED_TIME,
       QUEUED_OVERLOAD_TIME, QUEUED_PROVISIONING_TIME, START_TIME
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE END_TIME >= DATEADD('hour', -5, CURRENT_TIMESTAMP())
  AND END_TIME < DATEADD('hour', -1, CURRENT_TIMESTAMP())
  AND WAREHOUSE_NAME = '<WAREHOUSE_NAME>'
ORDER BY QUEUED_OVERLOAD_TIME DESC NULLS LAST
LIMIT 50;
```

## 76.88 Highest Compilation

```sql
SELECT QUERY_ID, WAREHOUSE_NAME, TOTAL_ELAPSED_TIME,
       COMPILATION_TIME, START_TIME
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE END_TIME >= DATEADD('hour', -5, CURRENT_TIMESTAMP())
  AND END_TIME < DATEADD('hour', -1, CURRENT_TIMESTAMP())
  AND WAREHOUSE_NAME = '<WAREHOUSE_NAME>'
ORDER BY COMPILATION_TIME DESC NULLS LAST
LIMIT 50;
```

## 76.89 Highest Remote Spill

```sql
SELECT QUERY_ID, WAREHOUSE_NAME, TOTAL_ELAPSED_TIME,
       BYTES_SPILLED_TO_LOCAL_STORAGE,
       BYTES_SPILLED_TO_REMOTE_STORAGE, START_TIME
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE END_TIME >= DATEADD('hour', -5, CURRENT_TIMESTAMP())
  AND END_TIME < DATEADD('hour', -1, CURRENT_TIMESTAMP())
  AND WAREHOUSE_NAME = '<WAREHOUSE_NAME>'
  AND COALESCE(BYTES_SPILLED_TO_REMOTE_STORAGE, 0) > 0
ORDER BY BYTES_SPILLED_TO_REMOTE_STORAGE DESC NULLS LAST
LIMIT 50;
```

## 76.90 Choose the next investigation

| Dominant symptom | Verify first | Next decision |
| --- | --- | --- |
| Overload queue | Simultaneous demand and warehouse load | Isolate or reschedule competing work |
| Provisioning wait | Resume and resize events | Revisit suspend policy and startup tolerance |
| Repair wait | Multiple affected workloads and platform status | Escalate persistent infrastructure symptoms |
| Transaction blocking | Owner, locks and open DML | Coordinate safe resolution with the transaction owner |
| Compilation | Generated SQL and nested views | Simplify and retest compilation separately |
| Large scan | Selectivity and partitions per table | Verify typed filter boundaries and pruning |
| Join expansion | Key multiplicity and intended output grain | Correct predicates or input data |
| Remote spill | Operator inputs and QAS eligibility | Reduce intermediate work, then test memory capacity |
| Client latency | Pool, network, fetch, serialization and retries | Trace the longest application span |

## 76.91 Query Slowness Runbook

1.  Confirm customer impact and incident start.
2.  Identify application/environment/query ID.
3.  Capture SQL safely, user, role, warehouse, size, start/end.
4.  Capture total, compilation, execution, queueing, provisioning,
    blocking, and spill.
5.  Open Query Profile and identify expensive operators.
6.  Check partitions/bytes/rows scanned and produced.
7.  Check join cardinality, aggregation, sorting, concurrency, and
    overlap.
8.  Compare historical executions.
9.  Check SQL, data, warehouse, and application changes.
10. Determine root cause.
11. Apply minimum remediation.
12. Re-run safely and compare baseline.
13. Monitor and document.

## 76.92 High Queue Time Runbook

Capture warehouse/query IDs and queue time; identify concurrent
workloads, batches, BI/ad-hoc, and long queries; inspect
warehouse/multi-cluster config; optimize/isolate/reschedule; scale only
when justified; validate queue reduction and cost.

## 76.93 High Spill Runbook

Capture query/profile/spilling operator/local/remote spill; inspect
joins, aggregations, sorts, windows, intermediate rows, columns, and
filters; optimize; test larger warehouse only when justified; compare
runtime/spill/cost.

## 76.94 Excessive Scan Runbook

Capture query/table/size/partitions; review filters, selectivity, access
pattern, history, growth, and distribution; evaluate clustering or
Search Optimization only when justified; retest and compare.

## 76.95 Join Explosion Runbook

Identify join; capture left/right/output rows; review keys, uniqueness,
duplicates, predicates, and expected cardinality; fix SQL/data; rerun
and compare.

## 76.96 Application Slowness Runbook

If Snowflake runtime is normal, compare end-to-end latency and check
connection acquisition, network, result size, fetch, serialization,
application processing, retries, and downstream calls.

## 76.97 Patient360 case study

This synthetic example follows the request in §76.5. The normal end-to-end duration is four seconds. A request at 13:20 UTC takes 45 seconds. The trace contains one SQL attempt.

## 76.98 Compare matched traces

| Measurement | Healthy request | Affected request |
| --- | ---: | ---: |
| API elapsed | 4 s | 45 s |
| Snowflake elapsed | 3.5 s | 43 s |
| Overload queue | 0 s | 37 s |
| Execution | 3 s | 5 s |
| Remote spill | 0 B | 0 B |

Use §76.115 to reproduce the calculations. Keep application and SQL measurements separate.

## 76.99 Interpret the delay

Overload waiting accounts for 86.0% of the affected statement’s 43 seconds. Execution also rose by two seconds. The application trace includes two seconds outside the statement. Investigate warehouse demand first and revisit execution if it remains elevated after the queue clears.

## 76.100 Test the contention hypothesis

The API, ETL and analytics jobs share a warehouse. Align their actual running intervals with the queue spike. Verify that unrelated application queries also waited, check cluster counts and compare a similar peak period without the batch. A shared warehouse alone does not establish causation.

## 76.101 State the finding with its limits

Confirmed for this trace — 37 seconds of overload waiting. The competing workload remains unidentified. Attribute the delay to a specific batch only if the timing, workload comparison and subsequent mitigation support that conclusion.

## 76.102 Immediate Mitigation

Coordinate noncritical workload rescheduling/stopping with its owner; inspect data freshness and transaction impact. Temporarily scale or adjust multi-cluster capacity only when authorized, with a cost limit, rollback configuration, validation and expiry.

## 76.103 Validate mitigation and prevention

Compare API p95, overload wait, execution time, failure rate and credits across matched windows after mitigation. Confirm the ETL freshness target is still met. If the queue persists, recheck the hypothesis. For recurring interference, evaluate scheduling or dedicated compute using [Chapter 77](77-snowflake-warehouse-concurrency-troubleshooting.md).

## 76.104 Record the incident review

| Field | Evidence to capture |
| --- | --- |
| Impact | Service, environment, affected requests and UTC timeline |
| Correlation | Restricted trace ID, query IDs, warehouse size and cluster count |
| Comparison | Sample count, matched baseline, client and server percentiles |
| Diagnosis | Wait categories, compilation, operators, scan and spill changes |
| Confidence | Confirmed observations, hypotheses, alternatives and missing evidence |
| Intervention | Authorization, owner, exact change, expiry and reversal steps |
| Recovery | Application health, data correctness, downstream freshness and cost |
| Follow-up | Preventive control, accountable owner and review date |

## 76.105 Performance Baselines

Maintain P50/P95/P99 for critical workloads.

## 76.106 Queueing Baseline

Monitor queueing trends before customers report slowness.

## 76.107 Spill Monitoring

Identify queries repeatedly spilling to remote storage.

## 76.108 Query Regression

Monitor critical query runtime over time.

## 76.109 Workload Isolation

Prevent unrelated workloads from competing unnecessarily.

## 76.110 Query Tagging

Tag critical applications for easy workload attribution.

## 76.111 Cost and Performance Together

Evaluate runtime improvements together with credit impact. For classic warehouse queries, compare attributed query compute and acceleration credits after the reporting delay:

```sql
SELECT QUERY_ID, WAREHOUSE_NAME, CREDITS_ATTRIBUTED_COMPUTE,
       COALESCE(CREDITS_USED_QUERY_ACCELERATION, 0) AS QAS_CREDITS
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_ATTRIBUTION_HISTORY
WHERE QUERY_ID IN ('<baseline-query-id>', '<candidate-query-id>');
```

Allow up to eight hours for attribution and recognize it excludes warehouse idle-time charges and other services. Very short queries around 100 ms or less can be absent. Missing rows do not imply zero cost. Adaptive Warehouse per-query usage uses `QUERY_METERING_HISTORY`. Reconcile overall warehouse usage via metering, including idle/runtime changes and clustering or other serverless costs.

## 76.112 Common Mistakes

Avoid resizing before diagnosis, vague slowness claims, missing query
IDs/baselines, ignoring
queue/compilation/blocking/profile/spill/pruning/join issues, hiding bad
joins with DISTINCT, assuming LIMIT makes queries cheap, ignoring data
growth/concurrency/application/network, testing only cached results,
changing multiple variables simultaneously, and missing
before/after/cost/RCA evidence.

## 76.113 Recommended Standards

Capture query ID; measure before changing; separate queueing from
execution; use Query Profile; compare good and bad executions; track
P50/P95/P99; monitor queueing/spill/growth; review pruning/cardinality;
isolate workloads; use query tags; measure application latency
separately; test resizing scientifically; measure cost; document
evidence; create preventive alerts.

## 76.114 Query Slowness Checklist

-   [ ] Customer impact confirmed
-   [ ] Incident window recorded
-   [ ] Query ID captured
-   [ ] Warehouse and size captured
-   [ ] Historical baseline captured
-   [ ] Total/compilation/execution measured
-   [ ] Queueing/provisioning/blocking measured
-   [ ] Local/remote spill measured
-   [ ] Query Profile reviewed
-   [ ] Partitions/bytes scanned reviewed
-   [ ] Join cardinality/aggregation/sorting reviewed
-   [ ] Concurrency/workload overlap reviewed
-   [ ] Data growth/SQL/warehouse changes reviewed
-   [ ] Application/network/client latency considered
-   [ ] Root cause established
-   [ ] Remediation validated
-   [ ] Cost impact measured
-   [ ] Preventive action documented

## 76.115 Rehearse timing analysis

Run this read-only synthetic exercise. The inputs use milliseconds. Calculate overload share against server elapsed time. Calculate time outside the statement only for a single nested SQL attempt.

```sql
WITH samples AS (
    SELECT 'healthy' AS sample_name, 4000 AS api_ms, 3500 AS server_ms,
           0 AS overload_ms
    UNION ALL SELECT 'affected', 45000, 43000, 37000
    UNION ALL SELECT 'missing', 5000, NULL, 100
    UNION ALL SELECT 'zero', 200, 0, 0
    UNION ALL SELECT 'inconsistent', 1000, 2000, 500
)
SELECT sample_name,
       CASE WHEN server_ms > 0 AND overload_ms BETWEEN 0 AND server_ms
            THEN ROUND(100.0 * overload_ms / NULLIF(server_ms, 0), 1)
       END AS overload_pct,
       CASE WHEN server_ms > 0 AND api_ms >= server_ms
            THEN api_ms - server_ms
       END AS outside_statement_ms
FROM samples
ORDER BY sample_name;
```

| Sample | Overload % | Outside statement (ms) |
| --- | ---: | ---: |
| affected | 86.0 | 2,000 |
| healthy | 0.0 | 500 |
| inconsistent | 25.0 | NULL |
| missing | NULL | NULL |
| zero | NULL | NULL |

The inconsistent sample still has a valid server-side ratio. Its client duration is shorter than the statement, so verify clock alignment and trace correlation before attributing the difference.

## 76.116 Decide whether to close the incident

Close after confirming that the business workflow meets its target under representative traffic, dependent jobs remain healthy and temporary changes have an owner and expiry. Keep cost verification open until metering arrives. Record unresolved causes as hypotheses.

## 76.117 Chapter completion checklist

- [ ] Locate the affected request and distinguish live activity from delayed history.
- [ ] Calculate overload share and identify inconsistent client timestamps.
- [ ] Predict the join multiplicity in §76.43 before running the example.
- [ ] Separate a measured bottleneck from an unverified root cause.
- [ ] Design a controlled comparison with correctness, latency and cost criteria.

## Official references

- [Account Usage query history](https://docs.snowflake.com/en/sql-reference/account-usage/query_history) and [recent query history functions](https://docs.snowflake.com/en/sql-reference/functions/query_history)
- [Query hash](https://docs.snowflake.com/en/user-guide/query-hash) and [operator statistics](https://docs.snowflake.com/en/sql-reference/functions/get_query_operator_stats)
- [Warehouse load history](https://docs.snowflake.com/en/sql-reference/functions/warehouse_load_history) and [memory/spill troubleshooting](https://docs.snowflake.com/en/user-guide/performance-query-warehouse-memory)
- [Query attribution history](https://docs.snowflake.com/en/sql-reference/account-usage/query_attribution_history)
- [Warehouse considerations](https://docs.snowflake.com/en/user-guide/warehouses-considerations)
- [Adaptive warehouse metering](https://docs.snowflake.com/en/sql-reference/account-usage/query_metering_history)
- [Historical warehouse load](https://docs.snowflake.com/en/sql-reference/account-usage/warehouse_load_history)
- [Persisted results](https://docs.snowflake.com/en/user-guide/querying-persisted-results)
- [Current locks](https://docs.snowflake.com/en/sql-reference/sql/show-locks)
- [Open transactions](https://docs.snowflake.com/en/sql-reference/sql/show-transactions)
- [Session parameter inspection](https://docs.snowflake.com/en/sql-reference/sql/show-parameters)
- [Aggregate query history](https://docs.snowflake.com/en/sql-reference/account-usage/aggregate_query_history)
- [Continuous percentiles](https://docs.snowflake.com/en/sql-reference/functions/percentile_cont)

For a condensed incident workflow, see [Query Performance Optimization DBRE/SRE Runbook](runbooks/query-performance-optimization.md).

[Previous — Production administration](75-snowflake-production-administration-runbook.md) · [Next — Warehouse concurrency](77-snowflake-warehouse-concurrency-troubleshooting.md)
