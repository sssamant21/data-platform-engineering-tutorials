# 43 — Warehouse Sizing & Scaling

**Review status:** Technical content and SQL statically reviewed against Snowflake documentation. Live SQL execution deferred.

## Learning objectives

- Select warehouse size using workload evidence instead of guesswork.
- Distinguish query execution pressure, overload queueing, provisioning delay and transaction blocking.
- Compare latency, throughput and total compute credits under equivalent conditions.
- Apply reversible changes using authorized roles and a dedicated sandbox.

Prerequisites: warehouse fundamentals, Query Profile, Chapters 39–42, appropriate warehouse privileges and approved access to monitoring views. This chapter focuses on standard warehouses with explicit sizes; Snowpark-optimized warehouses have different resource profiles, and Adaptive Warehouses use a different compute-management model.

## Overview

Virtual warehouses provide the compute layer for Snowflake workloads.

Choosing the correct warehouse configuration directly affects:

- query performance
- concurrency
- queueing
- workload isolation
- credit consumption
- cache behavior
- operational stability
- user experience

A common mistake is treating warehouse sizing as:

```text
Query slow
   |
   v
Increase warehouse size
```

That is incomplete.

Before resizing a warehouse, determine **why** the workload is slow.

The problem may be:

```text
Single-query compute pressure
Concurrency
Queueing
Poor SQL
Poor pruning
Join explosion
Spill
Data skew
Cold warehouse/cache
External dependency
Workload mixing
```

Each problem requires a different response.

A better decision process is:

```text
Performance problem
       |
       v
Identify bottleneck
       |
       +---- Single-query compute pressure
       |          |
       |          v
       |      Scale up
       |
       +---- Concurrency / queueing
       |          |
       |          v
       |      Scale out
       |
       +---- Inefficient query
       |          |
       |          v
       |      Optimize query/data
       |
       +---- Eligible burst workload
                  |
                  v
                QAS
```

This chapter covers:

- virtual warehouse architecture
- warehouse sizes
- scaling up
- scaling down
- multi-cluster scaling
- concurrency
- queueing
- auto-suspend
- auto-resume
- warehouse cache
- workload isolation
- sizing methodology
- performance testing
- credit economics
- warehouse utilization
- spill
- Query Profile
- Query History
- production sizing
- troubleshooting
- capacity planning
- change management
- hands-on validation

---

# Part 1 — Virtual Warehouse Fundamentals

## 1. Compute Layer

A Snowflake virtual warehouse provides compute resources for query execution and many data-processing operations.

Conceptually:

```text
Snowflake
   |
   +---- Storage
   |
   +---- Cloud Services
   |
   +---- Virtual Warehouse
             |
             v
          Compute
```

Storage and compute are separated.

This allows compute resources to be independently sized and managed.

---

# Part 2 — Warehouse Isolation

## 2. Independent Compute

Different warehouses can process different workloads independently.

Example:

```text
                    Snowflake Storage
                          |
          +---------------+---------------+
          |               |               |
          v               v               v
       ETL_WH           BI_WH          ADHOC_WH
          |               |               |
          v               v               v
       Pipelines       Dashboards      Analysts
```

This is one of Snowflake's most important workload-management capabilities.

---

# Part 3 — Warehouse Sizes

## 3. Size Classes

Snowflake supports multiple virtual warehouse sizes.

Common sizes include:

```text
X-Small
Small
Medium
Large
X-Large
2X-Large
3X-Large
4X-Large
...
```

Availability of larger sizes can depend on current Snowflake capabilities, region, cloud, account, and release behavior.

Always validate current supported warehouse sizes before production design.

---

# Part 4 — Scaling Pattern

## 4. Relative Compute

Conceptually:

```text
X-Small
   |
   v
Small
   |
   v
Medium
   |
   v
Large
   |
   v
X-Large
```

Each step generally adds compute and increases the running credit rate. For an illustrative standard Gen1 warehouse, the published per-cluster rates are:

| Size | Credits/hour per running cluster |
|---|---:|
| X-Small | 1 |
| Small | 2 |
| Medium | 4 |
| Large | 8 |
| X-Large | 16 |
| 2X-Large | 32 |
| 3X-Large | 64 |
| 4X-Large | 128 |

Do not apply this table to every warehouse type or generation. Check the applicable Snowflake service consumption table, regional availability and contract pricing before preparing a capacity forecast. Gen2 warehouses can have different performance and credit rates; compare generation as a separate test variable.

---

# Part 5 — Credit Scaling

## 5. Cost Relationship

Warehouse credit consumption generally increases as warehouse size increases.

```text
More compute
     |
     v
Higher credit rate
```

Therefore:

> Bigger is not automatically better.

The objective is not to minimize warehouse size.

The objective is to achieve the required SLA at an acceptable total cost.

Warehouse compute consumption depends on size, cluster count and actual running time. There is a 60-second minimum when compute resources are provisioned, followed by per-second metering. Suspension and subsequent resumption incur a new minimum. Upsizing provisions additional resources that incur credits; downsizing may have a transition period while work drains. For a fixed-size cluster without a resize, an illustrative estimate is:

```text
credits = hourly rate × max(60, running seconds) / 3600
```

For multi-cluster workloads, calculate each cluster's running interval separately; do not multiply the maximum cluster count by 24 hours unless all clusters really run continuously. This estimate excludes serverless features, storage and cloud-services adjustments.

---

# Part 6 — Scale Up

## 6. What Scale Up Means

Scaling up means increasing warehouse size.

Example:

```text
MEDIUM
   |
   v
LARGE
```

This provides additional compute resources to the warehouse.

---

# Part 7 — When Scaling Up Can Help

## 7. Compute-Intensive Queries

Scaling up can help workloads dominated by substantial query processing.

Examples may include:

```text
Large scans
Large joins
Large aggregations
Sorting
Window functions
Memory-intensive operations
```

But Query Profile should confirm the bottleneck.

---

# Part 8 — Scaling Up Does Not Fix Everything

## 8. Poor SQL

Suppose a join accidentally produces billions of unnecessary rows.

Increasing warehouse size may process the mistake faster.

It does not fix the mistake.

## 9. Poor Pruning

Suppose a query scans:

```text
95,000 / 100,000 partitions
```

when it should need only a small date range.

Investigate pruning before increasing compute.

## 10. Queueing

If a query spends most of its time queued, a larger warehouse may not be the best concurrency solution.

---

# Part 9 — Scale Down

## 11. Oversized Warehouses

A warehouse may be larger than required.

Example:

```text
XLARGE warehouse

Typical query runtime:
2 seconds

Workload:
light
```

A smaller warehouse may satisfy the same SLA at lower cost.

## 12. Controlled Downsizing

Test:

```text
XLARGE
  |
  v
LARGE
  |
  v
MEDIUM
```

while monitoring:

```text
P50
P95
P99
Queueing
Spill
Credits
SLA violations
```

---

# Part 10 — Scale Up vs Scale Out

## 13. Critical Difference

```text
Scale Up
   =
Larger warehouse

Scale Out
   =
Additional warehouse clusters
```

They solve different problems.

---

# Part 11 — Single-Query Performance

## 14. Scale-Up Candidate

Suppose:

```text
Concurrent queries = 2

Query runtime = 15 minutes

Queue time = 0
```

Query Profile shows substantial compute work.

This can be a scale-up investigation candidate.

---

# Part 12 — Concurrency

## 15. Scale-Out Candidate

Suppose:

```text
Concurrent queries = 100

Individual query execution = 5 sec

Queue time = 40 sec
```

The queries themselves are reasonably fast.

The problem is workload concurrency.

This is a scale-out investigation candidate.

---

# Part 13 — Queueing

## 16. Query Queue

When warehouse capacity cannot immediately execute additional workload, queries can queue.

Conceptually:

```text
Queries
  |
  v
Warehouse capacity full
  |
  v
Queue
  |
  v
Execution
```

---

# Part 14 — Queue Time vs Execution Time

## 17. Example

```text
Total elapsed       = 60 sec
Queue time          = 50 sec
Execution time      = 10 sec
```

The dominant delay in this simplified example is queueing. Determine which kind:
 
| QUERY_HISTORY field | Interpretation | Investigate |
|---|---|---|
| QUEUED_OVERLOAD_TIME | Waiting for free warehouse capacity | Workload concurrency, isolation, cluster scale-out |
| QUEUED_PROVISIONING_TIME | Waiting for compute creation, resume or resize | Cold start / provisioning behavior |
| QUEUED_REPAIR_TIME | Waiting for repair | Warehouse events and Snowflake support if persistent |
| TRANSACTION_BLOCKED_TIME | Waiting on concurrent DML | Transaction and lock contention |
| COMPILATION_TIME | Preparing executable plan | SQL complexity and metadata |

These fields are milliseconds; total elapsed time includes more than execution and overload queueing. Do not treat all wait time as a concurrency problem.

## 18. Wrong Response

Do not immediately resize or rewrite a 10-second query to solve a 50-second queue. Confirm overload is dominant before evaluating concurrency and capacity. More efficient queries can also free capacity sooner.

---

# Part 15 — Multi-Cluster Warehouses

## 19. Scaling Concurrency

Multi-cluster warehouses are an Enterprise Edition (or higher) feature. They can add clusters of the configured warehouse size to handle concurrent workloads. For Standard Edition, consider separating workloads across independent warehouses.

Conceptually:

```text
                BI Workload
                    |
                    v
              Multi-Cluster WH
              /      |      \
             /       |       \
            v        v        v
        Cluster 1 Cluster 2 Cluster 3
```

This allows additional queries to execute concurrently.

---

# Part 16 — Multi-Cluster Is Not Single-Query Parallelism

## 20. Important Distinction

Adding more clusters does not generally mean one individual query automatically uses all clusters.

Multi-cluster warehouses primarily address concurrency.

Therefore:

```text
One slow query
     !=
Automatically add clusters
```

---

# Part 17 — Scaling Policies

## 21. Multi-Cluster Behavior

Snowflake supports scaling behavior for multi-cluster warehouses.

For auto-scale mode (minimum less than maximum), STANDARD is the default policy and prioritizes responsiveness by starting additional clusters when needed. ECONOMY is more conservative: it may tolerate queueing until there is enough estimated work to keep another cluster busy for approximately six minutes. Equal minimum and maximum above one selects maximized mode, where all configured clusters are started rather than elastically scaled. The scaling policy is relevant to auto-scale mode.

Production design should consider:

```text
Minimum clusters
Maximum clusters
Scaling policy
Concurrency pattern
Cost ceiling
```

---

# Part 18 — Min and Max Clusters

## 22. Concept

A warehouse may conceptually be configured with:

```text
Minimum clusters = 1
Maximum clusters = 5
```

Snowflake can scale cluster count within the configured range according to workload and policy. The minimum is the running-cluster floor when the warehouse is active, not an obligation to run continuously while suspended. Larger maximums depend on size and account limits. An illustrative Medium Gen1 warehouse with 1–5 clusters has an active compute rate of 4–20 credits/hour (excluding QAS).

---

# Part 19 — Cost Implication

## 23. Multiple Running Clusters

Each active cluster consumes compute credits.

Therefore:

```text
More clusters
      |
      v
More concurrency capacity
      +
Potentially more cost
```

Scale-out decisions require both performance and FinOps review.

---

# Part 20 — Warehouse Sizing vs Multi-Cluster

## 24. Decision Matrix

| Problem | Likely Direction |
|---|---|
| One heavy query | Scale up / optimize |
| Many queries queue | Scale out |
| Poor pruning | Fix pruning |
| Selective point lookup | Search Optimization |
| Eligible heavy analytical work | Evaluate QAS |
| Bad join | Fix SQL |
| Repeated expensive transformation | Consider precomputation |

Do not treat this table as an absolute rule.

Use evidence.

---

# Part 21 — Workload Isolation

## 25. Shared Warehouse Problem

Suppose:

```text
ETL
BI
Ad hoc
Data science
Maintenance
```

all use:

```text
SHARED_WH
```

A large ETL job can affect dashboard users.

An analyst can affect production pipelines.

## 26. Better Architecture

Use workload-specific warehouses.

Example:

```text
ETL_WH
BI_WH
ADHOC_WH
DATA_SCIENCE_WH
ADMIN_WH
```

Each warehouse uses independent compute and can access shared Snowflake data only if the executing role has the required data privileges. Warehouse USAGE is not a data access grant. This isolates compute contention, not every shared dependency (for example transaction locks or cloud services).

---

# Part 22 — Why Isolation Matters

## 27. Benefits

Workload isolation improves:

```text
Performance predictability
Cost attribution
Capacity planning
Troubleshooting
SLA management
Security/governance
Change management
```

---

# Part 23 — ETL Warehouse

## 28. ETL Characteristics

ETL workloads may involve:

```text
COPY
MERGE
INSERT
Large transformations
Scheduled batch processing
```

Sizing should consider batch completion SLA and pipeline concurrency.

---

# Part 24 — BI Warehouse

## 29. BI Characteristics

BI workloads often involve:

```text
Many concurrent queries
Dashboard refreshes
Interactive latency requirements
Morning/peak usage periods
```

Concurrency may matter more than one-query throughput.

---

# Part 25 — Ad Hoc Warehouse

## 30. Analyst Workloads

Ad hoc queries can be unpredictable.

A dedicated warehouse prevents exploratory queries from affecting production BI or ETL.

---

# Part 26 — Auto-Suspend

## 31. Idle Warehouses

Snowflake warehouses consume compute credits while running.

Auto-suspend allows warehouses to suspend after a configured period of inactivity. The setting uses seconds; the background check is approximately every 30 seconds, not an exact timer. Values 0 and NULL disable auto-suspend, potentially causing continuous billing. For multi-cluster warehouses, auto-suspend applies to the whole warehouse after the active cluster count returns to its minimum and becomes idle; individual cluster scaling is a separate mechanism.

```text
No workload
    |
    v
Idle timer
    |
    v
Warehouse suspended
```

---

# Part 27 — Auto-Resume

## 32. New Query

Auto-resume allows a suspended warehouse to resume when new work arrives.

```text
Warehouse suspended
       |
       v
New query
       |
       v
Warehouse resumes
       |
       v
Query executes
```

---

# Part 28 — Auto-Suspend Trade-Off

## 33. Aggressive Suspension

Short auto-suspend periods can reduce idle compute cost.

But they can also increase:

```text
Warehouse restarts
Cold-cache behavior
Startup latency exposure
```

## 34. Long Suspension

Long idle periods can preserve a warm warehouse but may consume credits while little or no useful work occurs.

---

# Part 29 — Choosing Auto-Suspend

## 35. Workload-Based Decision

For intermittent ETL:

```text
Run job
   |
   v
Finish
   |
   v
Suspend
```

A short auto-suspend may be appropriate.

For continuously active BI, frequent suspension may provide little benefit and can hurt cache reuse.

---

# Part 30 — Warehouse Cache

## 36. Local Cache

Running warehouse compute can maintain local cached data.

As covered in Chapter 40:

```text
Warehouse running
      |
      v
Local cache available

Warehouse suspended
      |
      v
Local cache lost
```

---

# Part 31 — Auto-Suspend and Cache Economics

## 37. Important Trade-Off

Suppose a warehouse receives queries every few minutes.

An extremely short auto-suspend setting could repeatedly:

```text
Suspend
Resume
Re-read data
Rebuild cache
```

The lowest idle-compute setting is not always the lowest total-cost configuration.

---

# Part 32 — Auto-Resume Configuration

## 38. Production Principle

Interactive warehouses typically require auto-resume so applications do not depend on manual warehouse startup.

AUTO_RESUME is normally TRUE; setting it to FALSE requires explicit resume before warehouse-dependent statements can run. A metadata-only operation or persisted-result reuse need not trigger warehouse resume. Confirm application timeout and startup expectations before changing the setting.

---

# Part 33 — Warehouse DDL

## 39. Warehouse Creation

Example for an authorized administrator in a sandbox or approved change window. Choose an unused name and verify warehouse creation privileges. This example explicitly disables QAS to keep warehouse-only cost and performance separate from serverless acceleration (see Chapter 42 and the 2026_06 behavior change).

```sql
SHOW WAREHOUSES LIKE 'ANALYTICS_WH';

CREATE WAREHOUSE analytics_wh
    WAREHOUSE_TYPE = STANDARD
    WAREHOUSE_SIZE = 'MEDIUM'
    AUTO_SUSPEND = 300
    AUTO_RESUME = TRUE
    INITIALLY_SUSPENDED = TRUE
    ENABLE_QUERY_ACCELERATION = FALSE;
```

The QAS setting is for an Enterprise-or-higher sandbox. On an edition without QAS, omit that unsupported property and confirm the feature is unavailable. Newly created standard warehouses where QAS is available may otherwise default to enabled. Explicitly select an approved generation when reproducibility requires it. Use an approved warehouse resource monitor, grant USAGE only to authorized workload roles, and record ownership, cost center and SLA.

---

# Part 34 — Resize Warehouse

## 40. Concept

Example:

```sql
ALTER WAREHOUSE analytics_wh
SET WAREHOUSE_SIZE = 'LARGE';
```

Resizing modifies capacity per cluster, not the number of clusters. Already-executing statements are not retroactively accelerated. After additional resources are provisioned, queued and new statements can use them. During downsizing, resources in use remain until their work finishes. Resizing a suspended warehouse changes its next-resume configuration without immediately provisioning compute. Use SHOW WAREHOUSES to verify state and configuration and inspect provisioning events before starting measurements.

---

# Part 35 — Production Resize Safety

## 41. Before Resizing

Capture:

```text
Current size
Query workload
Concurrency
Queueing
P50
P95
P99
Credits/hour
Spill
SLA
```

Do not resize without a baseline. Capture warehouse type, generation, QAS, minimum/maximum clusters, scaling policy and auto-suspend/resume. Check for active ingestion and critical jobs, confirm the approved window, and prepare the exact original-size rollback command.

---

# Part 36 — Benchmarking

## 42. Controlled Test

Compare:

```text
SMALL
MEDIUM
LARGE
```

using the same representative workload.

## 43. Metrics

Measure:

```text
Query runtime
Throughput
Queue time
Spill
Credits
Cost/query
SLA
```

---

# Part 37 — Bigger Warehouse and Runtime

## 44. Runtime Does Not Always Scale Linearly

Do not assume:

```text
2x warehouse cost
      =
2x query speed
```

Some workloads scale well.

Others do not.

---

# Part 38 — Cost per Query

## 45. Example

Suppose:

```text
MEDIUM
Runtime = 8 min
Cost/query = 0.27 credits
```

and:

```text
LARGE
Runtime = 4 min
Cost/query = 0.27 credits
```

The larger warehouse may provide better latency at similar query cost.

These rounded estimates assume Gen1 Medium = 4 credits/hour and Large = 8 credits/hour, one continuously running cluster during an isolated execution, and no idle time, transition cost, other queries or QAS. Both yield 0.2667 credits. Actual attributed and metered credits may differ. Measure rather than assume.

---

# Part 39 — Another Cost Example

## 46. Poor Scaling

Suppose:

```text
MEDIUM
Runtime = 8 min
Cost = 0.27 credits

LARGE
Runtime = 7 min
Cost = 0.47 credits
```

The larger warehouse may provide weak economic value: approximately 12.5% lower runtime but 75% higher estimated compute cost (0.4667 / 0.2667). Decide against the workload SLA and total metered credits, not runtime alone.

---

# Part 40 — Query Profile and Warehouse Size

## 47. Evidence

Use Query Profile to understand whether a larger warehouse could help.

Look for:

```text
Large processing operators
Spill
Heavy aggregation
Sort
Join
Data redistribution
```

---

# Part 41 — Spill

## 48. Memory Pressure

Query execution can spill intermediate data when available memory is insufficient.

Conceptually:

```text
Operator
   |
   v
Memory pressure
   |
   +---- Local spill
   |
   +---- Remote spill
```

Remote spill can be particularly expensive. Small remote-spill values can also occur when QAS is enabled even without actual acceleration; examine material spill and operator-level evidence rather than treating every nonzero value as a memory incident.

---

# Part 42 — Scaling for Spill

## 49. Larger Warehouse

A larger warehouse can provide more resources and may reduce spill for appropriate workloads.

But first check whether spill is caused by:

```text
Bad join
Row explosion
Skew
Unnecessary sort
Poor query design
```

Do not solve a logical problem with compute.

---

# Part 43 — Warehouse Utilization

## 50. Underutilization

Signs can include:

```text
Low workload
Little queueing
Short queries
High idle time
Large warehouse
```

This can indicate downsizing or auto-suspend opportunity.

---

# Part 44 — Overutilization

## 51. Signs

Potential indicators include:

```text
Persistent queueing
SLA degradation
High concurrency
Long batch completion
Repeated spill
```

But determine whether the cause is warehouse capacity or inefficient queries.

---

# Part 45 — Query History Analysis

## 52. Group by Warehouse

Use an authorized monitoring role and separate monitoring warehouse. Query-history latency can be up to 45 minutes; use Snowsight or Information Schema query history for recent incident evidence with the documented access restrictions.

```sql
SELECT warehouse_id, warehouse_name, warehouse_size,
       COUNT(*) AS successful_queries,
       APPROX_PERCENTILE(total_elapsed_time, 0.50)/1000 AS p50_s,
       APPROX_PERCENTILE(total_elapsed_time, 0.95)/1000 AS p95_s,
       APPROX_PERCENTILE(total_elapsed_time, 0.99)/1000 AS p99_s,
       APPROX_PERCENTILE(execution_time, 0.95)/1000 AS execution_p95_s,
       APPROX_PERCENTILE(queued_overload_time, 0.95)/1000 AS overload_p95_s,
       APPROX_PERCENTILE(queued_provisioning_time, 0.95)/1000 AS provisioning_p95_s,
       SUM(COALESCE(bytes_spilled_to_local_storage, 0)) AS local_spill_bytes,
       SUM(COALESCE(bytes_spilled_to_remote_storage, 0)) AS remote_spill_bytes
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE start_time >= DATEADD(day, -7, CURRENT_TIMESTAMP())
  AND warehouse_id IS NOT NULL
  AND execution_status = 'success'
GROUP BY warehouse_id, warehouse_name, warehouse_size
ORDER BY p95_s DESC;
```

Group representative workload families by query tag or parameterized query hash before making sizing decisions. A warehouse-wide percentile mixes statements with different SLAs; report failures and cancellations separately rather than silently excluding them from service-health evaluation.

---

# Part 46 — Time-of-Day Analysis

## 53. Peak Periods

A warehouse may perform well most of the day but queue during:

```text
08:00–10:00
```

because dashboards, pipelines, and users overlap.

Do not size only from daily averages. Use five-minute warehouse load intervals to distinguish workload-related queues from provisioning and blocking:

```sql
SELECT start_time, warehouse_name, avg_running,
       avg_queued_load, avg_queued_provisioning, avg_blocked
FROM SNOWFLAKE.ACCOUNT_USAGE.WAREHOUSE_LOAD_HISTORY
WHERE warehouse_name = 'BI_WH'
  AND start_time >= DATEADD(day, -7, CURRENT_TIMESTAMP())
ORDER BY start_time;
```

Replace BI_WH with the approved warehouse. These values are time-weighted average numbers of queries in a state, not CPU utilization percentages, peak concurrent sessions or query counts. The Account Usage view may lag by three hours. For incident analysis, correlate with query IDs and warehouse provisioning events; choose a consistent timezone for peak windows.

---

# Part 47 — Percentiles

## 54. Average Is Not Enough

Track:

```text
P50
P95
P99
```

Averages can hide severe tail latency.

---

# Part 48 — Throughput

## 55. Batch Workloads

For ETL, the important metric may be:

```text
Rows/hour
Files/hour
Jobs/hour
Pipeline completion time
```

rather than individual query latency.

---

# Part 49 — BI Workloads

## 56. User Experience

For BI:

```text
Dashboard P95
Queue time
Concurrent users
SLA violations
```

may matter more.

---

# Part 50 — Warehouse Cost Attribution

## 57. Separate Workloads

Dedicated warehouses allow clearer attribution:

```text
ETL_WH     -> ingestion cost
BI_WH      -> dashboard cost
ADHOC_WH   -> analyst cost
```

This improves FinOps. Measure total metered compute and idle compute separately; the following uses completed days and excludes incomplete attribution rows from the idle calculation.

```sql
SELECT warehouse_id, warehouse_name,
       SUM(credits_used_compute) AS total_compute_credits,
       CASE WHEN COUNT(credits_attributed_compute_queries) = COUNT(*)
            THEN SUM(credits_attributed_compute_queries) END AS query_compute_credits,
       CASE WHEN COUNT(credits_attributed_compute_queries) = COUNT(*)
            THEN SUM(credits_used_compute) -
                 SUM(credits_attributed_compute_queries) END AS idle_compute_credits
FROM SNOWFLAKE.ACCOUNT_USAGE.WAREHOUSE_METERING_HISTORY
WHERE start_time >= DATEADD(day, -7, CURRENT_DATE())
  AND end_time <= CURRENT_DATE()
GROUP BY warehouse_id, warehouse_name
ORDER BY total_compute_credits DESC;
```

Allow up to six hours for the attributed-compute field to populate; do not turn missing attribution into zero idle or query cost. Adaptive Warehouses do not populate this field. Cloud-services credits and their billing adjustment are separate. QAS charges are also separate (Chapter 42). Do not add attributed query credits to metered warehouse compute again.

---

# Part 51 — Warehouse Naming

## 58. Production Convention

Example:

```text
PROD_ETL_WH
PROD_BI_WH
PROD_ADHOC_WH
STAGE_ETL_WH
DEV_ANALYTICS_WH
```

Use a consistent organizational naming standard.

---

# Part 52 — Warehouse Ownership

## 59. Every Warehouse Needs an Owner

Track:

```text
Technical owner
Business owner
Purpose
Environment
SLA
Cost center
Sizing policy
```

Avoid orphaned warehouses.

---

# Part 53 — Resource Monitors

## 60. Cost Guardrails

Warehouse credit usage can be controlled and monitored with Snowflake cost-governance capabilities such as resource monitors where appropriate.

Chapter 54 covers Resource Monitors & Cost Controls in detail. Warehouse resource monitors can alert or suspend warehouse compute depending on trigger configuration and privileges. They do not cover QAS serverless compute and are not exact real-time monetary caps. Use budgets and monitored escalation for serverless consumption. Suspension can affect SLAs; SUSPEND_IMMEDIATE may terminate work. Agree on action thresholds with the workload owner and FinOps.

---

# Part 54 — Sizing Methodology

## 61. Step 1 — Classify Workload

Identify:

```text
ETL
BI
Ad hoc
Data science
Administration
Application
```

## 62. Step 2 — Define SLA

Example:

```text
Dashboard P95 < 5 sec
ETL completes < 60 min
Application lookup P95 < 1 sec
```

## 63. Step 3 — Capture Baseline

Measure:

```text
Warehouse size
Query count
Concurrency
Queueing
Runtime
Spill
Credits
```

## 64. Step 4 — Identify Bottleneck

Determine:

```text
Compute?
Concurrency?
Query design?
Pruning?
Memory?
External dependency?
```

## 65. Step 5 — Test Alternatives

Possible actions:

```text
Optimize SQL
Improve pruning
Scale up
Scale out
Workload isolation
Search Optimization
QAS
Precomputation
```

## 66. Step 6 — Compare Economics

Measure:

```text
Performance
Credits
Cost/query
Cost/job
Cost/day
SLA
```

## 67. Step 7 — Productionize

Document:

```text
Chosen size
Cluster configuration
Auto-suspend
Auto-resume
QAS settings
Owner
SLA
Cost expectation
Rollback
```

---

# Part 55 — Sizing Matrix

## 68. Example

| Workload | Current Problem | Likely Investigation |
|---|---|---|
| ETL | Single batch too slow | Scale up / optimize |
| BI | Queueing at peak | Scale out |
| Lookup | Huge scan for 1 row | Search Optimization |
| Analytics | Eligible heavy query | QAS |
| Dashboard | Repeated aggregation | Precompute |
| Shared workload | Cross-impact | Isolate warehouses |

---

# Part 56 — Production Resize Runbook

## 69. Before Change

Capture:

```text
Warehouse:
Current size:
Target size:

Current cluster count:
Current auto-suspend:

P50:
P95:
P99:

Queue time:
Spill:

Credits/day:

Reason:
Expected improvement:
Rollback condition:
```

## 70. Execute Change

Use approved Snowflake DDL. Example only: a recorded Medium standard warehouse moving to Large.

```sql
SHOW WAREHOUSES LIKE 'ANALYTICS_WH';
ALTER WAREHOUSE analytics_wh SET WAREHOUSE_SIZE = 'LARGE';
SHOW WAREHOUSES LIKE 'ANALYTICS_WH';
```

The role must be authorized to modify the warehouse (for example MODIFY or OWNERSHIP). Check that provisioning has completed and measure new statements, not queries that began before the change. Avoid changing unrelated settings at the same time.

## 71. Validate

Compare:

```text
Runtime
Queueing
Spill
Throughput
Credits
SLA
```

## 72. Roll Back

If the expected benefit does not materialize or cost exceeds approved limits, restore the previous configuration. For the preceding Medium-to-Large example:

```sql
ALTER WAREHOUSE analytics_wh SET WAREHOUSE_SIZE = 'MEDIUM';
SHOW WAREHOUSES LIKE 'ANALYTICS_WH';
```

Use the actual saved original size, not this value blindly. Confirm new statements meet SLA and review the metering evidence after its latency window.

---

# Part 57 — Scale-Out Runbook

## 73. Before Multi-Cluster Change

Confirm:

```text
Queueing is real
Concurrency is high
Queries themselves are reasonably efficient
Single-query performance is acceptable
```

Then establish:

```text
Minimum clusters
Maximum clusters
Scaling policy
Cost ceiling
```

For an approved Enterprise warehouse with a saved 1/1 baseline, an illustrative auto-scale change is:

```sql
SHOW WAREHOUSES LIKE 'BI_WH';
ALTER WAREHOUSE bi_wh SET
    MIN_CLUSTER_COUNT = 1
    MAX_CLUSTER_COUNT = 2
    SCALING_POLICY = 'STANDARD';
SHOW WAREHOUSES LIKE 'BI_WH';
```

Keep size and QAS unchanged. Measure overload queueing, p95 latency and credits during representative peak traffic. If rollback is required, restore the recorded min/max and policy together (e.g., 1/1 and STANDARD if that was the prior configuration); excess clusters may drain rather than disappear immediately. Chapter 44 describes concurrency scaling further.

---

# Part 58 — Troubleshooting: Warehouse Slow

## 74. Investigation

Check:

```text
Warehouse state
Warehouse size
Query queue
Concurrency
Query Profile
Spill
Pruning
Join behavior
Cache state
QAS
Recent configuration changes
```

---

# Part 59 — Troubleshooting: Queueing

## 75. Questions

```text
How many concurrent queries?
Which workload?
When did queueing begin?
Is this peak-period only?
Did workload increase?
Did warehouse size change?
Are multiple workloads sharing the warehouse?
```

---

# Part 60 — Troubleshooting: Cost Spike

## 76. Investigate

Check:

```text
Warehouse resized?
More clusters active?
Auto-suspend changed?
Warehouse left running?
Query volume increased?
New workload?
Backfill?
QAS enabled?
```

---

# Part 61 — Troubleshooting: Resize Did Not Help

## 77. Scenario

Warehouse changed:

```text
MEDIUM -> XLARGE
```

but query remains slow.

Investigate:

```text
Poor pruning
Join explosion
External latency
Serialization
Data skew
SQL logic
Unsupported scaling characteristics
```

Do not continue increasing size blindly.

---

# Part 62 — Troubleshooting: Cold Warehouse

## 78. Scenario

First dashboard query after idle period is slower.

Potential contributors include:

```text
Warehouse resume
Cold warehouse cache
Data access
```

Compare warm and cold behavior.

---

# Part 63 — Troubleshooting: ETL Affecting BI

## 79. Scenario

```text
ETL job starts
      |
      v
Dashboard latency rises
```

If both use the same warehouse, investigate workload contention.

A strong solution may be workload isolation rather than simply increasing warehouse size.

---

# Part 64 — Capacity Planning

## 80. Growth Dimensions

Plan for:

```text
Data growth
Query growth
User growth
Concurrency growth
Pipeline growth
Peak-period growth
```

## 81. Trend, Not Snapshot

Do not size a warehouse based on one day's metrics.

Track trends.

Example:

```text
Month 1 P95 concurrency = 20
Month 2 P95 concurrency = 30
Month 3 P95 concurrency = 45
```

This signals capacity pressure.

---

# Part 65 — Headroom

## 82. Production Capacity

Running constantly at the edge of capacity leaves little room for:

```text
Traffic spikes
Backfills
Incident recovery
Late jobs
Unexpected dashboards
```

Maintain appropriate operational headroom without excessive permanent overprovisioning.

---

# Part 66 — Scheduled Workload Management

## 83. Avoid Peak Collisions

Suppose:

```text
08:00 BI dashboards
08:00 ETL batch
08:00 data science refresh
```

Even isolated workloads can create cost and downstream pressure.

Scheduling can be part of capacity management.

---

# Part 67 — Performance vs Cost

## 84. Three Outcomes

### Outcome A

```text
Faster
Cheaper
```

Ideal.

### Outcome B

```text
Faster
Same cost
```

Often attractive.

### Outcome C

```text
Faster
More expensive
```

Requires business justification.

---

# Part 68 — Cost Efficiency

## 85. Useful Metrics

Track:

```text
Credits/query
Credits/job
Credits/dashboard refresh
Credits/TB processed
Credits/day
```

Choose metrics appropriate to the workload.

---

# Part 69 — Production Warehouse Review

## 86. Monthly Review

For each warehouse:

```text
Purpose
Owner
Size
Cluster configuration
Auto-suspend
Auto-resume
QAS
Query volume
Queueing
P95
Credits
SLA
```

---

# Part 70 — Unused Warehouses

## 87. Governance

Identify warehouses with:

```text
No recent queries
Very low utilization
No clear owner
```

Review whether they should still exist.

Do not leave unnecessary compute configurations unmanaged.

---

# Part 71 — Change Management

## 88. Warehouse Changes Are Production Changes

Track changes to:

```text
Size
Auto-suspend
Auto-resume
Cluster count
Scaling policy
QAS
Resource monitor
```

These can affect both performance and cost.

---

# Part 72 — Incident Runbook

## 89. Warehouse Performance Incident

1. Identify affected warehouse.
2. Identify affected workload.
3. Determine incident start time.
4. Capture representative slow query IDs.
5. Capture historical fast query IDs.
6. Check warehouse state.
7. Check warehouse size.
8. Check recent resize history.
9. Check concurrency.
10. Check queueing.
11. Check cluster count.
12. Check auto-suspend/resume behavior.
13. Review Query Profile.
14. Check spill.
15. Check pruning.
16. Check joins.
17. Check workload isolation.
18. Check QAS configuration.
19. Check query volume change.
20. Check data growth.
21. Check recent deployments.
22. Determine root cause.
23. Apply targeted remediation.
24. Validate performance.
25. Validate cost.
26. Document findings.

---

# Part 73 — Evidence Template

## 90. Warehouse Investigation

```text
Warehouse:
Environment:

Purpose:
Owner:

Warehouse size:
Cluster configuration:

Auto-suspend:
Auto-resume:

QAS:

Incident start:

Query IDs:

Concurrency:
Queue time:

P50:
P95:
P99:

Spill:

Credits/hour:
Credits/day:

Recent changes:

Observed bottleneck:

Root cause:

Action:

Performance result:

Cost result:
```

---

# Part 74 — Hands-On Lab

## 91. Objective and preflight

Compare sizes on a dedicated standard warehouse, with the same analytical workload, dataset and generation. Use a disposable non-production session. Approve a maximum size, runtime, row count, number of executions and credit budget. Confirm the role can create a warehouse and database and has appropriate grants.

```sql
SELECT CURRENT_ACCOUNT(), CURRENT_ROLE(), CURRENT_WAREHOUSE(),
       CURRENT_DATABASE(), CURRENT_SCHEMA();
SHOW DATABASES LIKE 'WAREHOUSE_SIZING_LAB';
SHOW WAREHOUSES LIKE 'WAREHOUSE_SIZING_LAB_WH';
```

Stop if a lab name exists or its availability is uncertain. Use unique approved names throughout. Do not replace or reuse an existing object. Stop on setup errors. This example uses Enterprise-or-higher for explicit QAS configuration; on an edition without QAS omit its property and verify the feature is unavailable.

```sql
CREATE WAREHOUSE warehouse_sizing_lab_wh
  WAREHOUSE_TYPE = STANDARD
  WAREHOUSE_SIZE = 'XSMALL'
  AUTO_SUSPEND = 60
  AUTO_RESUME = TRUE
  INITIALLY_SUSPENDED = TRUE
  ENABLE_QUERY_ACCELERATION = FALSE
  STATEMENT_TIMEOUT_IN_SECONDS = 300;

USE WAREHOUSE warehouse_sizing_lab_wh;
```

Check warehouse type, generation, size and QAS state before loading data. The explicit QAS-off setting prevents modern defaults from confounding the benchmark. The statement timeout limits individual execution time; it is not a credit cap.

## 92. Create Database

```sql
CREATE DATABASE warehouse_sizing_lab;
```

## 93. Create Schema

```sql
CREATE SCHEMA warehouse_sizing_lab.demo;
```

## 94. Create Table

```sql
CREATE TABLE warehouse_sizing_lab.demo.sales (
    transaction_id NUMBER,
    customer_id NUMBER,
    product_id NUMBER,
    transaction_date DATE,
    region STRING,
    amount NUMBER(12,2)
);
```

## 95. Generate Synthetic Data

```sql
INSERT INTO warehouse_sizing_lab.demo.sales
SELECT n,
       MOD(n, 1000000),
       MOD(n, 100000),
       DATEADD(day, -MOD(n, 730), DATE '2026-12-01'),
       CASE MOD(n, 5)
           WHEN 0 THEN 'EAST'
           WHEN 1 THEN 'WEST'
           WHEN 2 THEN 'NORTH'
           WHEN 3 THEN 'SOUTH'
           ELSE 'CENTRAL'
       END,
       MOD(n, 1000000) / 100.0
FROM (
    SELECT ROW_NUMBER() OVER (ORDER BY SEQ4()) AS n
    FROM TABLE(GENERATOR(ROWCOUNT => 2000000))
);
```

All data is synthetic. Begin with the bounded two-million-row example; a small workload may not show measurable scale-up benefit. Only increase volume after budget approval. Keep the dataset unchanged across tests.

## 96. Prepare the Benchmark Session

```sql
SHOW WAREHOUSES LIKE 'WAREHOUSE_SIZING_LAB_WH';
SHOW PARAMETERS LIKE 'USE_CACHED_RESULT' IN SESSION;
ALTER SESSION SET USE_CACHED_RESULT = FALSE;
ALTER SESSION SET QUERY_TAG = 'WAREHOUSE_SIZING_A';
```

Confirm the role is using the dedicated warehouse. Disabling persisted results does not disable warehouse-local data caching. Choose the same cache regime for each size: e.g., one separately recorded cold run, then the same number of warm runs. Never suspend a shared warehouse for benchmarking.

## 97. Test Query

```sql
SELECT region,
       product_id,
       COUNT(*) AS transaction_count,
       SUM(amount) AS total_amount,
       AVG(amount) AS average_amount
FROM warehouse_sizing_lab.demo.sales
WHERE transaction_date >= DATE '2025-12-02'
  AND transaction_date < DATE '2026-12-02'
GROUP BY region, product_id
ORDER BY total_amount DESC, region, product_id;
```

Record output equality (row count and aggregates) across sizes. The fixed date and deterministic tie-breaker help make results comparable.

## 98. Test Size A

Run the approved workload at XSMALL several times. Immediately capture each query ID:

```sql
SELECT LAST_QUERY_ID() AS benchmark_query_id;
```

Record elapsed and execution time, overload and provisioning waits, bytes/partitions scanned, spills, percentage scanned from cache, result equality, and actual size. Record cold and warm runs separately.

## 99. Test Size B

Run on the same dedicated warehouse after resizing to SMALL.

```sql
ALTER WAREHOUSE warehouse_sizing_lab_wh SET WAREHOUSE_SIZE = 'SMALL';
SHOW WAREHOUSES LIKE 'WAREHOUSE_SIZING_LAB_WH';
ALTER SESSION SET QUERY_TAG = 'WAREHOUSE_SIZING_B';
```

Ensure provisioning is complete and workload conditions match size A. Repeat the exact SQL with the same number of cold/warm executions. Capture query IDs immediately.

## 100. Test Size C

Only if the approved budget warrants it, repeat at MEDIUM; verify provisioning and use query tag WAREHOUSE_SIZING_C. Stop if the approved cost or run-time limit is reached. Repeating size A at the end can help detect order-related effects.

## 101. Compare

| Metric | Size A | Size B | Size C |
|---|---:|---:|---:|
| Successful test executions | | | |
| Median / P95 elapsed seconds | | | |
| Overload / provisioning wait | | | |
| Local / remote spill bytes | | | |
| Percentage scanned from cache | | | |
| Attributed compute credits/query | | | |
| Result equality | | | |

Use actual query IDs, not all session statements, when measuring performance. Small samples are illustrative; a production P95 requires more representative executions.

## 102. Calculate Improvement

After allowing for Account Usage latency, use the saved IDs and attribution:

```sql
SELECT q.query_id, q.warehouse_size, q.query_tag,
       q.total_elapsed_time/1000 AS elapsed_seconds,
       q.execution_time/1000 AS execution_seconds,
       q.queued_overload_time/1000 AS overload_seconds,
       q.queued_provisioning_time/1000 AS provisioning_seconds,
       q.percentage_scanned_from_cache * 100 AS cache_scan_pct,
       q.bytes_spilled_to_local_storage,
       q.bytes_spilled_to_remote_storage,
       a.credits_attributed_compute,
       a.credits_used_query_acceleration
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY q
LEFT JOIN SNOWFLAKE.ACCOUNT_USAGE.QUERY_ATTRIBUTION_HISTORY a
  ON q.query_id = a.query_id
WHERE q.query_id IN ('<size_a_query_id>', '<size_b_query_id>')
ORDER BY q.start_time;
```

Replace placeholders with captured IDs. Query attribution can lag up to eight hours and omits some short queries; missing values are pending/unavailable, not zero cost. Reconcile metered warehouse credits including idle and resume effects separately over comparable benchmark windows; exclude data-load/setup time from query-level comparisons. Calculate improvement as (baseline − test) / baseline × 100, using equivalent metrics and a nonzero baseline. Compare cost per successful query and SLA result.

## 103. Concurrency Test

Optional separate test: use a fixed, small number of approved independent sandbox sessions, all using the dedicated warehouse and the same role/workload, with result-cache settings applied per session. Hold concurrency constant when comparing sizes. Measure throughput, elapsed time, overload and provisioning queues separately. Do not run open-ended load or target production.

## 104. Auto-Suspend Test

On the isolated warehouse, confirm 60-second auto-suspend and auto-resume. Stop submitting statements and inspect state without running warehouse-dependent polling on the test warehouse. After suspension, execute one approved query and record provisioning time and first-query latency; repeat once while warm. The 60-second minimum billing and cold cache influence the economics.

## 105. Restore Session

Stop workload submissions. Switch back to the original approved warehouse and database/schema if needed, and close the disposable session to discard its query tag and result-cache overrides. Capture query IDs and evidence before cleanup. If retained, suspend the verified lab warehouse once no work is running and restore its approved configuration.

## 106. Cleanup

Confirm that both exact objects were created exclusively by this run, that no other workload uses them and that the lab data can be discarded. Only then execute:

```sql
DROP DATABASE warehouse_sizing_lab;
DROP WAREHOUSE warehouse_sizing_lab_wh;
```

If setup failed partway through, drop only objects successfully created by this run. Never drop pre-existing or shared objects. Retain query IDs for later attribution and metering analysis.

---

# Part 75 — Lab Results

## 107. Results Template

| Warehouse | Runtime | Spill | Queue | Credits | Cost/Query |
|---|---:|---:|---:|---:|---:|
| Size A | | | | | |
| Size B | | | | | |
| Size C | | | | | |

---

# Part 76 — Production Sizing Checklist

## 108. Performance

```text
□ P50
□ P95
□ P99
□ Queue time
□ Spill
□ Throughput
□ SLA
```

## 109. Workload

```text
□ Query volume
□ Concurrency
□ Peak periods
□ Batch windows
□ Workload type
□ Growth trend
```

## 110. Cost

```text
□ Credits/hour
□ Credits/day
□ Cost/query
□ Cost/job
□ Idle compute
□ Multi-cluster cost
□ QAS cost
```

## 111. Configuration

```text
□ Warehouse size
□ Auto-suspend
□ Auto-resume
□ Min clusters
□ Max clusters
□ Scaling policy
□ QAS
□ Resource monitor
```

---

# Part 77 — Decision Tree

## 112. Warehouse Performance Decision

```text
Slow workload
     |
     v
Queueing high?
   /     \
 Yes      No
 |         |
 v         v
Concurrency   Query execution slow?
problem           /       \
 |              Yes        No
 v               |          |
Scale out /      v          v
isolate       Profile      Check external/
              query        application factors
                |
                v
        Poor pruning?
          /      \
        Yes       No
        |          |
        v          v
      Fix       Compute/memory
    pruning      pressure?
                  /   \
                Yes    No
                |       |
                v       v
            Scale up   Other
            / QAS      root cause
```

---

# Part 78 — Operational Principles

## 113. Principle 1

Do not resize before identifying the bottleneck.

## 114. Principle 2

Scale up for appropriate single-query resource pressure.

## 115. Principle 3

Scale out for appropriate concurrency pressure.

## 116. Principle 4

Do not use compute to hide bad SQL.

## 117. Principle 5

Separate workloads when they have different SLAs or operational behavior.

## 118. Principle 6

Treat auto-suspend as both a cost and cache decision.

## 119. Principle 7

Measure percentiles, not just averages.

## 120. Principle 8

Evaluate performance and credits together.

## 121. Principle 9

Maintain production headroom.

## 122. Principle 10

Review warehouse sizing continuously as workloads evolve.

---

# Official Snowflake references

- [Warehouse overview](https://docs.snowflake.com/en/user-guide/warehouses-overview)
- [Warehouse considerations and billing](https://docs.snowflake.com/en/user-guide/warehouses-considerations)
- [Working with warehouses](https://docs.snowflake.com/en/user-guide/warehouses-tasks)
- [Multi-cluster warehouses](https://docs.snowflake.com/en/user-guide/warehouses-multicluster)
- [CREATE WAREHOUSE](https://docs.snowflake.com/en/sql-reference/sql/create-warehouse)
- [ALTER WAREHOUSE](https://docs.snowflake.com/en/sql-reference/sql/alter-warehouse)
- [Monitoring warehouse load](https://docs.snowflake.com/en/user-guide/warehouses-load-monitoring)
- [QUERY_HISTORY](https://docs.snowflake.com/en/sql-reference/account-usage/query_history)
- [WAREHOUSE_LOAD_HISTORY](https://docs.snowflake.com/en/sql-reference/account-usage/warehouse_load_history)
- [WAREHOUSE_METERING_HISTORY](https://docs.snowflake.com/en/sql-reference/account-usage/warehouse_metering_history)
- [QUERY_ATTRIBUTION_HISTORY](https://docs.snowflake.com/en/sql-reference/account-usage/query_attribution_history)
- [Resource monitors](https://docs.snowflake.com/en/user-guide/resource-monitors)
- [2026_06 QAS defaults](https://docs.snowflake.com/en/release-notes/bcr-bundles/2026_06/bcr-2373)

# Acceptance Criteria

The chapter is complete when you can:

- explain the purpose of virtual warehouses
- explain compute/storage separation
- explain warehouse isolation
- understand warehouse size classes
- understand relative compute and credit scaling
- explain scale up
- explain scale down
- identify scale-up candidates
- identify oversized warehouses
- distinguish scale up from scale out
- distinguish single-query performance from concurrency
- recognize queueing
- separate queue time from execution time
- explain multi-cluster warehouses
- understand that multi-cluster primarily addresses concurrency
- understand min/max cluster concepts
- understand scaling-policy concepts
- evaluate multi-cluster cost
- use a sizing decision matrix
- design workload isolation
- size ETL warehouses
- size BI warehouses
- isolate ad hoc workloads
- explain auto-suspend
- explain auto-resume
- understand auto-suspend trade-offs
- understand warehouse cache implications
- configure warehouse settings conceptually
- resize warehouses safely
- capture a performance baseline
- benchmark multiple sizes
- understand non-linear query scaling
- calculate cost per query
- use Query Profile during sizing
- understand local and remote spill
- investigate spill before resizing
- recognize underutilization
- recognize overutilization
- analyze Query History by warehouse
- analyze time-of-day demand
- use P50/P95/P99
- measure throughput
- evaluate BI user experience
- attribute warehouse cost
- use consistent naming
- assign warehouse ownership
- understand the role of resource monitors
- execute a structured sizing methodology
- use a sizing matrix
- execute a resize runbook
- execute a scale-out runbook
- troubleshoot slow warehouses
- troubleshoot queueing
- troubleshoot cost spikes
- troubleshoot ineffective resizing
- troubleshoot cold-warehouse behavior
- diagnose ETL/BI contention
- perform capacity planning
- maintain appropriate headroom
- manage scheduled workload collisions
- evaluate performance versus cost
- track cost-efficiency metrics
- conduct monthly warehouse reviews
- identify unused warehouses
- manage warehouse changes
- execute a warehouse performance incident runbook
- capture investigation evidence
- perform the hands-on sizing lab
- compare warehouse sizes
- evaluate concurrency safely
- evaluate auto-suspend behavior
- use a production sizing checklist
- use the warehouse decision tree

---

## Key Takeaways

Warehouse sizing should begin with the bottleneck, not the warehouse-size dropdown.

Use this mental model:

```text
One expensive query
       |
       v
Optimize + evaluate scale up

Many queries queue
       |
       v
Evaluate scale out

Workloads interfere
       |
       v
Isolate warehouses

Highly selective lookup
       |
       v
Search Optimization

Eligible heavy analytical work
       |
       v
Query Acceleration Service

Poor pruning / bad SQL
       |
       v
Fix the underlying work
```

Remember:

```text
Scale Up
   =
More resources per warehouse cluster

Scale Out
   =
More clusters for concurrency
```

And always evaluate:

```text
Performance
    +
SLA
    +
Throughput
    -
Credits
    =
Operational value
```

A larger warehouse is successful only when the additional compute creates enough performance or business value to justify its cost.

A smaller warehouse is successful only when it continues to meet the required SLA.

The production goal is therefore not:

> Use the smallest warehouse.

Nor is it:

> Use the largest warehouse for maximum performance.

The goal is:

> Use the warehouse architecture and capacity that meets the workload's SLA with predictable performance and acceptable cost.

The next chapter is **Chapter 44 — Multi-Cluster Warehouses & Concurrency**.
