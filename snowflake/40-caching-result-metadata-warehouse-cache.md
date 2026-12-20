# 40 — Caching: Result, Metadata & Warehouse Cache

**Review status:** Canonical editorial, technical and static SQL review; live Snowflake execution deferred.

## Learning objectives and prerequisites

Distinguish persisted query results, metadata-driven execution and warehouse-local data caching; design reproducible cold/warm comparisons; diagnose cache-related regressions; and evaluate autosuspend settings with latency and cost evidence.

**Prerequisites:** Chapters 36–39; an approved non-production account, dedicated lab warehouse, authorized monitoring access, and basic SQL. Use only synthetic data in the lab. Examples are illustrative, and warehouse cache discussions primarily describe standard virtual warehouses; verify behavior for other warehouse types and services.

## Overview

Caching is a major reason two executions of what appears to be the same Snowflake workload can have very different runtimes.

A query might take:

```text
First execution  = 45 seconds
Second execution = 2 seconds
```

That does not automatically mean the query was optimized. The second execution may have benefited from cached data or persisted query results.

For DBREs, SREs, administrators, developers, and performance engineers, understanding caching is essential because it affects query latency, warehouse behavior, performance testing, incident analysis, benchmarking, warehouse suspension decisions, workload isolation, query-cost interpretation, and before/after optimization validation.

A useful conceptual model is:

```text
Query
  |
  v
Can Snowflake reuse a persisted result?
  |
  +---- Yes ---> Return reusable result
  |
  +---- No
          |
          v
      Query execution
          |
          +---- Metadata/optimization information
          |
          +---- Warehouse compute
          |
          +---- Warehouse-local cached data where available
          |
          +---- Remote storage where required
```

This chapter focuses on three concepts:

```text
Persisted Query Results
Metadata / Cloud Services Optimization
Warehouse Data Cache
```

These mechanisms solve different problems and should not be treated as one generic "Snowflake cache."

---

# Part 1 — Why Caching Matters

## 1. Repeated Workloads

Analytical systems frequently execute similar or identical queries.

Examples include:

```text
Dashboard refreshes
BI reports
Scheduled analytics
Application queries
Data validation
Operational monitoring
Developer testing
```

Reusing previously available information can reduce repeated work.

## 2. Performance Impact

Caching can reduce data access, warehouse processing, and query execution time.

But the amount of benefit depends on which caching mechanism is involved.

---

# Part 2 — Three Different Concepts

## 3. Do Not Treat All Caching the Same

When someone says:

> Snowflake used cache.

Ask:

> Which cache or reuse mechanism?

The answer materially changes the investigation.

## 4. Conceptual Comparison

| Mechanism | Main Purpose | Typical Scope |
|---|---|---|
| Persisted query results | Reuse eligible previous query results | Query/result reuse |
| Metadata / Cloud Services optimization | Use metadata to plan and optimize work | Snowflake services layer |
| Warehouse data cache | Reuse table data already read by warehouse compute | Running warehouse |

These mechanisms have different lifecycles and behavior. The metadata/Cloud Services category is a conceptual optimization category, not a separately exposed user-managed cache with a tunable size, TTL or flush command.

---

# Part 3 — Persisted Query Results

## 5. Concept

Snowflake can persist query results for eligible queries.

When Snowflake determines that a new query can reuse a valid previous result, it may return that result rather than execute the full workload again.

```text
Query submitted
      |
      v
Eligible reusable result?
      |
   +--+--+
   |     |
  Yes    No
   |     |
   v     v
Return  Execute
result  query
```

## 6. Why This Can Be Very Fast

If Snowflake can reuse a previous result, it may avoid substantial warehouse execution.

That can make repeated queries appear dramatically faster. Reuse can bypass normal warehouse execution, but it is not a promise that client fetch latency, Cloud Services or data transfer is free. Large result sets still take time to fetch.

---

# Part 4 — Example of Result Reuse

## 7. First Execution

```sql
SELECT
    region,
    SUM(amount)
FROM sales
WHERE sale_date >= '2026-10-01'
GROUP BY region;
```

Suppose:

```text
Execution time = 18 seconds
```

## 8. Repeated Execution

The same eligible query is submitted again while the previous result remains reusable.

It may complete much faster.

## 9. Important Interpretation

Do not conclude:

> The warehouse became 20x faster.

The second execution may have avoided most of the original work.

---

# Part 5 — Persisted Results and Performance Testing

## 10. Benchmark Risk

Suppose you test:

```text
Before optimization = 30 sec
After optimization  = 1 sec
```

That appears to be a 30x improvement.

But if the second execution reused a persisted result, the comparison is invalid.

## 11. Production Rule

When benchmarking:

> Determine whether persisted result reuse influenced the measurement.

---

# Part 6 — USE_CACHED_RESULT

## 12. Session Control

Snowflake provides a session parameter commonly used during controlled testing:

```sql
ALTER SESSION SET USE_CACHED_RESULT = FALSE;
```

This can be useful when you need to prevent persisted query-result reuse from distorting a benchmark.

## 13. Restore Normal Behavior

After testing, restore the session's original effective configuration. In a new disposable test session, record the setting before changing it:

```sql
SHOW PARAMETERS LIKE 'USE_CACHED_RESULT' IN SESSION;
```

If the setting was inherited, unset the diagnostic override:

```sql
ALTER SESSION UNSET USE_CACHED_RESULT;
```

If it was explicitly set in that session before the test, restore that explicit TRUE or FALSE value. The safest approach is to close the isolated session after testing rather than altering a shared application session.

---

# Part 7 — What Disabling Cached Results Does Not Mean

## 14. Important Distinction

Setting:

```sql
ALTER SESSION SET USE_CACHED_RESULT = FALSE;
```

does not mean Snowflake now has no caching of any kind.

It addresses persisted query-result reuse.

The warehouse may still have locally cached table data.

---

# Part 8 — Result Reuse Eligibility

## 15. Not Every Repeated Query Is Guaranteed to Reuse Results

Result reuse depends on Snowflake determining that the previous result remains eligible and reusable.

## 16. Why Reuse Can Be Invalidated

Conceptually, result reuse can be affected when:

```text
Underlying data changes
Query semantics change
Relevant configuration changes
Reuse requirements are not satisfied
```

Documented eligibility generally includes exact matching SQL text (including case and aliases), a previous result still available, unchanged contributing data and relevant micro-partitions/settings, and the required role access. Non-reusable functions (such as RANDOM), external functions and hybrid-table queries prevent or restrict reuse as documented. A SELECT requires access to its source tables; a SHOW result requires the matching original role. Reuse is not guaranteed even when these requirements are met.

Persisted results normally expire after 24 hours; eligible reuse resets that interval up to 31 days from original execution. Large-result access tokens can expire earlier (six hours for results over 100 KB). The 31-day maximum is not a data retention policy or a guarantee of result access.

---

# Part 9 — Query Text and Semantics

## 17. Do Not Build Applications Around Assumed Cache Hits

Applications should remain correct whether Snowflake reuses a persisted result or executes the query. Tiny changes in case, aliases or generated SQL can prevent exact reuse even when result semantics are identical. Keep identical text for a result-reuse test, including fixed literals rather than a changing date function.

Result reuse is an optimization, not an application correctness mechanism.

---

# Part 10 — Data Changes

## 18. Correctness Comes First

Suppose:

```text
Query A executes
      |
      v
Data changes
      |
      v
Query A executes again
```

Snowflake must preserve correct query semantics.

Do not assume an old persisted result will be returned after relevant underlying data changes.

---

# Part 11 — Persisted Results Are Not a Materialized View

## 19. Different Concepts

Persisted query results should not be confused with materialized views, dynamic tables, permanent tables, or application caches.

A persisted result is a query optimization mechanism.

### RESULT_SCAN is a separate access path

RESULT_SCAN explicitly reads a previous query's output, within 24 hours, rather than testing whether a newly submitted query is eligible for retrieval optimization. For a synthetic result:

```sql
SELECT 'CACHE_LAB' AS example_value;
SET demo_query_id = (SELECT LAST_QUERY_ID());
SELECT * FROM TABLE(RESULT_SCAN($demo_query_id));
```

RESULT_SCAN is not a durable table or a substitute for source-object access controls. For manually executed queries, the original user can retrieve their own previous results even after switching to another assigned role; the active role's source privileges are not rechecked. Another user, including ACCOUNTADMIN, cannot use RESULT_SCAN for that user's manually executed results. Task-generated results follow task-owner-role access rules. Use separate identities for security validation, not just role changes within the same user, and never copy regulated results or secrets to shared logs.

---

# Part 12 — Warehouse Data Cache

## 20. Concept

A running virtual warehouse can maintain local cached data from previously accessed table data.

```text
Remote Snowflake Storage
         |
         v
Virtual Warehouse
         |
         +---- Local cached data
```

Repeated access to the same data may benefit from this cache.

---

# Part 13 — Cold vs Warm Warehouse

## 21. Cold Execution

A warehouse that has just started may not have useful local data cached for the workload.

```text
Query
  |
  v
Warehouse
  |
  v
Remote storage
```

## 22. Warm Execution

After data has been accessed:

```text
Query
  |
  v
Warehouse
  |
  +---- Local cache hit
  |
  +---- Remote storage for missing data
```

The second execution may therefore be faster even when persisted result reuse is disabled.

---

# Part 14 — Partial Cache Benefit

## 23. Cache Does Not Need to Be All-or-Nothing

A query may read some data from warehouse cache and some from remote storage.

```text
Required data = 1 TB

Warehouse cache = 600 GB
Remote read     = 400 GB
```

The query can still benefit substantially.

---

# Part 15 — Warehouse Suspension

## 24. Why Suspension Matters

Warehouse-local cache is associated with warehouse compute.

When a standard warehouse suspends, its warehouse-local cache is dropped. The underlying table data and eligible persisted results are separate and remain governed by their own lifecycles. A cached-result hit does not necessarily warm warehouse data.

## 25. Operational Tradeoff

Aggressive auto-suspend can reduce idle compute cost.

But frequently suspending a warehouse can reduce opportunities for workloads to benefit from warm warehouse cache.

---

# Part 16 — Cost vs Cache Tradeoff

## 26. Example

Workload:

```text
Dashboard refresh every 3 minutes
```

Warehouse configuration:

```text
AUTO_SUSPEND = 60 seconds
```

Possible behavior:

```text
Dashboard query
Warehouse becomes idle
Warehouse suspends
Next dashboard refresh
Warehouse resumes
Cache is cold again
```

## 27. Do Not Disable Auto-Suspend Blindly

Keeping a warehouse running merely to preserve cache may waste credits.

Evaluate query frequency, latency requirement, warehouse cost, cache benefit, and idle duration. AUTO_SUSPEND is specified in seconds; zero or NULL means automatic suspension is disabled, not immediate suspension. The background suspend check is approximately every 30 seconds, so the configured value is not a precise timer. Each standard warehouse start/resume has a 60-second minimum billing period, followed by per-second billing. Check actual metering, not an assumed exact idle timer.

---

# Part 17 — Warehouse Cache Is Warehouse-Specific

## 28. Separate Warehouses

```text
Warehouse A
    |
    +---- Local cache A

Warehouse B
    |
    +---- Local cache B
```

Do not assume warming one warehouse warms another independent warehouse. Local cache is tied to running compute resources, and different clusters within a multi-cluster warehouse can have different cache state. Resizing and scaling events can also change the resources serving a query. Persisted result reuse is separate and is not restricted to the warehouse that originally executed the query.

---

# Part 18 — Workload Isolation and Cache

## 29. Isolation Has Tradeoffs

Separate warehouses provide useful workload isolation.

```text
ETL_WH
BI_WH
APP_WH
ADHOC_WH
```

Benefits include concurrency isolation, cost attribution, independent scaling, independent suspension, and failure-domain reduction.

But separate warehouses also have independent local cache behavior.

---

# Part 19 — Metadata

## 30. Snowflake Maintains Rich Metadata

Snowflake maintains metadata about storage structures such as micro-partitions.

This metadata is fundamental to optimization.

Examples conceptually include value ranges, partition characteristics, and data organization information.

---

# Part 20 — Metadata and Pruning

## 31. Chapter 38 Connection

Suppose a query asks for:

```sql
WHERE event_date = '2026-10-01';
```

Snowflake can use micro-partition metadata to identify partitions that cannot contain the requested values.

Those partitions can be pruned.

## 32. Important Distinction

This is not the same as reading table data from warehouse cache.

Metadata-driven elimination can prevent data from needing to be scanned in the first place. Some statements, such as eligible unfiltered COUNT(*) on a standard table, can produce a metadata-based result without reading table data. Therefore zero scanned bytes alone is not proof of persisted-result reuse. The same distinction matters when USE_CACHED_RESULT is FALSE: metadata-based execution can still occur.

---

# Part 21 — Cloud Services Layer

## 33. Metadata Processing

Snowflake's Cloud Services layer participates in activities such as authentication, authorization, metadata management, query parsing, optimization, and transaction coordination.

Caching discussions should therefore distinguish between metadata-driven optimization and warehouse-local data caching.

---

# Part 22 — Metadata Can Beat Data Cache

## 34. Better Than Reading Cached Data

Suppose a table contains 100,000 micro-partitions and metadata allows Snowflake to prune 99,500.

Then only 500 need consideration for scanning.

Avoiding the scan entirely is generally more powerful than simply reading unnecessary data faster.

---

# Part 23 — Performance Optimization Order

## 35. Good Optimization Sequence

```text
Reduce unnecessary work
        |
        v
Improve pruning
        |
        v
Reduce bytes scanned
        |
        v
Benefit from caching
        |
        v
Scale compute if still necessary
```

## 36. Bad Optimization Sequence

Avoid:

```text
Slow query
    |
    v
Increase warehouse
    |
    v
Hope cache helps
```

without understanding the underlying workload.

---

# Part 24 — Cache and Query Profile

## 37. Query Profile Evidence

Query Profile and query history should be used to understand what happened during execution.

Useful questions include whether the result was reused, how much data was scanned, how much data came from cache, whether execution occurred, and whether remote storage was accessed.

Open Monitoring → Query History, select the query ID, and use Query Profile. A **Query Result Reuse** single-step profile indicates retrieval optimization; a **Metadata-based Result** operator indicates metadata-only work. When actual scans exist, inspect TableScan metrics including partitions, bytes and local cache fraction. Detailed profiles may be unavailable for older queries, insufficient privileges, redacted contexts or failed executions. Do not infer a cache hit from a missing profile or zero bytes alone.

---

# Part 25 — Percentage Scanned from Cache

## 38. Useful Metric

Snowflake query telemetry can expose information related to the percentage of data scanned from cache.

The ACCOUNT_USAGE.QUERY_HISTORY column PERCENTAGE_SCANNED_FROM_CACHE is a fraction from 0 to 1, so multiply by 100 for display. This measures the share of bytes scanned from local disk cache, not persisted-result hits or percentage of queries served from cache. A NULL value is unavailable; a query with no bytes scanned has no useful cache-fraction denominator.

## 39. Example

Execution 1:

```text
Bytes scanned                 = 500 GB
Percentage scanned from cache = 0%
Runtime                       = 40 sec
```

Execution 2:

```text
Bytes scanned                 = 500 GB
Percentage scanned from cache = 85%
Runtime                       = 12 sec
```

This hypothetical comparison suggests a warehouse-local cache benefit if other conditions match. Keep bytes scanned and data scope comparable, then review the actual operator profile and history. A simple average of percentages across queries is misleading when one query scans kilobytes and another scans terabytes; use a bytes-weighted ratio.

---

# Part 26 — Query History

## 40. Historical Analysis

Query history can help compare execution time, bytes scanned, warehouse, warehouse size, cache-related metrics, queue time, and compilation time.

Chapter 47 covers Query History deeply.

---

# Part 27 — Query ID

## 41. Always Capture Query IDs

For performance investigations, record the slow query ID and fast query ID.

Then compare the two executions.

---

# Part 28 — Same SQL, Different Performance

## 42. Scenario

The same query takes:

```text
09:00 → 50 sec
09:05 → 8 sec
```

Possible reasons include persisted result reuse, warehouse cache, different warehouse state, different concurrency, different data, different query plan, or different pruning.

Do not attribute the difference to caching without evidence.

---

# Part 29 — Different SQL, Same Data

## 43. Warehouse Cache Can Still Help

Two queries do not need to be identical to access overlapping data.

```sql
SELECT SUM(amount)
FROM sales
WHERE sale_date >= '2026-10-01';
```

and:

```sql
SELECT AVG(amount)
FROM sales
WHERE sale_date >= '2026-10-01';
```

They cannot simply be treated as the same persisted query result.

However, both may access overlapping table data and potentially benefit from warehouse-local cache.

---

# Part 30 — Dashboard Workloads

## 44. BI Dashboards

Dashboards frequently issue repeated queries, similar queries, and queries against overlapping date ranges.

Caching can significantly affect observed dashboard performance.

## 45. Benchmark Carefully

Testing a dashboard immediately after several warm-up executions may not represent first-user or cold-start behavior.

---

# Part 31 — ETL Workloads

## 46. Batch Processing

ETL pipelines often scan newly arrived data.

If each run processes a completely new data range, warehouse cache may provide less benefit than for repetitive dashboard workloads.

## 47. Do Not Depend on Cache

Production ETL should meet its SLA without assuming that the required data is already cached.

---

# Part 32 — Application Workloads

## 48. Repetitive Access

Applications may repeatedly query the same reference data.

Warehouse cache or persisted results may help.

But application architecture should not assume a Snowflake cache hit.

---

# Part 33 — Benchmarking Methodology

## 49. Define What You Are Testing

Before benchmarking, decide whether you want to measure cold execution, warm execution, persisted-result behavior, warehouse-cache behavior, or typical production behavior.

These are different tests.

---

# Part 34 — Cold Execution Test

## 50. Goal

Measure performance without persisted-result reuse and without intentionally relying on warm warehouse data.

## 51. Considerations

A rigorous cold-data test requires an isolated standard warehouse with persisted-result reuse disabled and a known newly started/resumed cache state. Do not suspend a shared or production warehouse to clear its cache. Warehouse provisioning delay and data-cache coldness are separate: report server execution, provisioning queue and total client latency separately. Metadata optimizations are still available; do not claim a globally cache-free execution.

---

# Part 35 — Warm Execution Test

## 52. Goal

Measure performance under repeated workload conditions.

This can represent dashboard or application behavior more realistically.

## 53. Run Multiple Iterations

```text
Run 1
Run 2
Run 3
Run 4
Run 5
```

Record each separately.

---

# Part 36 — Avoid Single-Run Benchmarks

## 54. Why?

One execution can be influenced by warehouse startup, cache state, concurrency, queueing, transient workload, or Cloud Services activity.

## 55. Better Method

Collect multiple runs per comparable condition and compare median, range and outliers; use SLA percentiles only with a sufficient representative sample. Test cold vs cold and warm vs warm, randomize/interleave candidate ordering where feasible, and avoid data changes between equivalent comparisons. Include query acceleration, cluster and session settings, and client fetch time when relevant.

---

# Part 37 — Controlled Benchmark Template

## 56. Record

```text
Query:
Query ID:

Warehouse:
Warehouse size:

Warehouse state before test:
AUTO_SUSPEND:

USE_CACHED_RESULT:

Run 1:
Run 2:
Run 3:
Run 4:
Run 5:

Bytes scanned:
Partitions scanned:
Percentage scanned from cache:

Queue time:
Execution time:
Total elapsed time:

Notes:
```

---

# Part 38 — Result Cache Troubleshooting

## 57. Symptom

A repeated query used to return almost instantly but now performs full execution.

## 58. Investigate

Check whether underlying data changed, query text/semantics changed, session/context changed, persisted-result reuse is enabled, and the previous result is still reusable.

Also review re-clustering activity, deterministic functions, query-generation changes, role/access context and expiry. Confirm a Query Result Reuse profile rather than inferring a hit-rate from latency. There is no guarantee that running an equivalent statement always produces the same reuse outcome.

---

# Part 39 — Warehouse Cache Troubleshooting

## 59. Symptom

Queries are fast during sustained activity but slower after idle periods.

## 60. Possible Cause

The warehouse may have suspended and later resumed without the previously useful local cache state.

## 61. Validate

Compare warehouse state, resume time, cache-related scan metrics, bytes scanned, and execution time.

Do not diagnose cache loss from runtime alone.

---

# Part 40 — Auto-Suspend Investigation

## 62. Example

Warehouse:

```text
AUTO_SUSPEND = 60
```

Queries arrive every five minutes.

The warehouse may repeatedly suspend between queries.

## 63. Possible Effects

```text
Frequent resumes
Reduced cache reuse
Potential latency variation
Compute startup overhead
```

## 64. Decision

Do not simply increase auto-suspend.

Measure whether the performance improvement justifies additional idle credits.

---

# Part 41 — FinOps Considerations

## 65. Caching Can Reduce Work

Effective reuse can reduce repeated compute work.

## 66. But Keeping Warehouses Running Costs Money

A warehouse kept active solely to preserve cache can consume credits while idle.

## 67. Optimize Total Cost

Evaluate idle compute cost, resume behavior, query latency, query frequency, cache benefit, and business SLA.

---

# Part 42 — Common Caching Mistakes

## 68. Mistake — Second Run Means Optimization Worked

Wrong.

The second run may simply be warmer.

## 69. Mistake — USE_CACHED_RESULT = FALSE Disables All Cache

Wrong.

It addresses persisted query-result reuse, not every Snowflake caching mechanism.

## 70. Mistake — Warehouse Cache Is Shared Everywhere

Wrong.

Treat local cache as warehouse-specific.

## 71. Mistake — Never Suspend Warehouses

Wrong.

This can waste credits.

## 72. Mistake — Suspend as Aggressively as Possible

Also wrong.

For some frequent latency-sensitive workloads, overly aggressive suspension can create undesirable performance behavior.

## 73. Mistake — Optimize Cache Before Pruning

Wrong.

Avoiding unnecessary scans is usually more important than making unnecessary scans faster.

---

# Part 43 — Production Performance Test

## 74. Scenario

A query optimization is proposed.

Before:

```text
Runtime = 45 sec
```

After:

```text
Runtime = 5 sec
```

## 75. Required Questions

Before declaring success:

```text
Were both executions on the same warehouse?
Was warehouse size the same?
Was persisted-result reuse controlled?
Was cache state comparable?
Were partitions scanned comparable?
Were bytes scanned comparable?
Was concurrency comparable?
```

---

# Part 44 — Before/After Validation

## 76. Weak Evidence

```text
Before = 45 sec
After  = 5 sec
```

This is insufficient.

## 77. Stronger Evidence

```text
Before Query ID:
After Query ID:

Same warehouse:
Same warehouse size:

Persisted result controlled:

Before partitions scanned:
After partitions scanned:

Before bytes scanned:
After bytes scanned:

Before cache percentage:
After cache percentage:

Before execution:
After execution:

Result correctness:
```

---

# Part 45 — Production Incident Runbook

## 78. Cache-Related Performance Regression

1. Capture slow query ID.
2. Capture comparable fast query ID.
3. Confirm SQL/query semantics.
4. Compare warehouse.
5. Compare warehouse size.
6. Check warehouse state.
7. Check recent resume/suspend behavior.
8. Compare bytes scanned.
9. Compare partitions scanned.
10. Compare cache-related scan metrics.
11. Determine whether persisted-result reuse occurred.
12. Check whether underlying data changed.
13. Check concurrency.
14. Check queueing.
15. Compare execution profile.
16. Confirm cache is actually causal.
17. Avoid changing auto-suspend without evidence.
18. Test controlled remediation.
19. Compare cost.
20. Document root cause.

---

# Part 46 — Cache Evidence Template

## 79. Investigation Template

```text
Query:

Slow query ID:
Fast query ID:

Warehouse:
Warehouse size:

Warehouse state:
Last resume:
Last suspend:

USE_CACHED_RESULT:

Slow execution time:
Fast execution time:

Slow bytes scanned:
Fast bytes scanned:

Slow partitions scanned:
Fast partitions scanned:

Slow cache percentage:
Fast cache percentage:

Persisted result reused:

Underlying data changed:

Concurrency difference:

Queueing difference:

Observed cause:

Recommended action:

Cost impact:
```

---

# Part 47 — Production Example: Dashboard

## 80. Scenario

A dashboard is reported as:

```text
Fast during the day
Slow every morning
```

## 81. Investigation

Warehouse:

```text
BI_WH
AUTO_SUSPEND = 300
```

The warehouse is inactive overnight.

## 82. Morning Behavior

First dashboard queries may run against a newly resumed warehouse.

Later queries may benefit from warm local data.

## 83. Recommendation

Do not immediately keep the warehouse running overnight.

Determine morning latency requirement, number of affected users, cost of idle warehouse, potential scheduled warm-up alternatives, and query optimization opportunities. A scheduled warm-up itself incurs credits and only warms the accessed data on the compute used; measure it against the cold-start SLA before adopting it.

Use measured economics.

---

# Part 48 — Production Example: False Optimization

## 84. Scenario

Developer changes:

```sql
SELECT *
FROM events
WHERE event_date = '2026-10-01';
```

to another logically equivalent form.

They report:

```text
Old query = 25 sec
New query = 0.8 sec
```

## 85. Investigation

The new query was executed immediately after another query accessed the same data.

## 86. Conclusion

The performance result cannot be attributed solely to the SQL rewrite.

Run a controlled benchmark.

---

# Part 49 — Production Example: Result Reuse

## 87. Scenario

A BI tool repeatedly issues the same query.

Execution appears nearly instantaneous after the first run.

## 88. Interpretation

Investigate whether persisted query-result reuse is responsible before attributing performance to warehouse size.

---

# Part 50 — Production Example: ETL

## 89. Scenario

A daily pipeline processes yesterday's new data.

Each day uses a different range.

## 90. Interpretation

Warehouse-local cache from yesterday's processing may not materially help today's new range.

Focus optimization on pruning, data layout, query design, warehouse sizing, and pipeline architecture rather than depending on cache.

---

# Part 51 — Cache and Warehouse Sizing

## 91. Do Not Confuse Cache Benefit with Compute Requirement

A warm query may perform well on a warehouse even though its cold execution is much slower.

## 92. SLA Design

If an SLA must hold after warehouse resume, test the resumed/cold behavior.

Do not size exclusively from warm benchmarks.

Chapter 43 covers warehouse sizing deeply.

---

# Part 52 — Cache and Multi-Cluster Warehouses

## 93. Concurrency Architecture

Multi-cluster warehouses are primarily used to address concurrency.

Different clusters should not be assumed to have identical local cache state.

## 94. Testing

When evaluating a multi-cluster workload, consider that requests may not always execute against compute with the same warm-cache history.

Chapter 44 covers multi-cluster warehouses and concurrency.

---

# Part 53 — Cache and Clustering

## 95. Different Optimizations

Clustering improves physical organization and pruning.

Warehouse cache accelerates access to previously read data.

## 96. Do Not Use Cache to Hide Poor Clustering

If:

```text
Cold query = 90 sec
Warm query = 15 sec
```

but the query unnecessarily scans several terabytes, investigate pruning rather than accepting the warm result.

---

# Part 54 — Cache and Search Optimization

## 97. Different Purpose

Search Optimization can improve selected lookup/access patterns.

Cache improves repeated access.

Do not treat them as substitutes.

---

# Part 55 — Cache and Materialized Views

## 98. Different Purpose

Materialized views maintain precomputed results for supported query patterns.

Persisted query results reuse previous eligible query results.

Warehouse cache stores locally useful data for compute.

These are separate mechanisms.

---

# Part 56 — Cache-Aware SRE Monitoring

## 99. Monitor Patterns, Not Just Average Runtime

Averages can hide cold-start latency, warm-cache latency, queueing, and result reuse.

## 100. Example

Average:

```text
10 sec
```

Actual:

```text
Cold executions = 40 sec
Warm executions = 5 sec
```

For a customer-facing SLA, the cold behavior may be more important than the average.

---

# Part 57 — Hands-On Lab

## 101. Lab Objective

Observe differences between persisted result reuse, warehouse-local cache effects, and cold/warm execution.

Use an approved non-production account, dedicated budget-approved warehouse, appropriate lab creation role and fictional data only. Begin in a new disposable SQL session and record original effective settings before changing them:

```sql
SELECT CURRENT_ACCOUNT_NAME(), CURRENT_ROLE(), CURRENT_WAREHOUSE();
SHOW DATABASES LIKE 'CACHE_LAB';
SHOW PARAMETERS LIKE 'USE_CACHED_RESULT' IN SESSION;
ALTER SESSION SET STATEMENT_TIMEOUT_IN_SECONDS = 300;
ALTER SESSION SET QUERY_TAG = 'SNOWFLAKE_CH40_LAB';
```

Stop if CACHE_LAB already exists. Do not replace existing databases. The default lab uses two million synthetic rows. Never use a shared warehouse for a deliberate suspend/resume test.

## 102. Create Database

```sql
CREATE DATABASE cache_lab;
```

## 103. Create Schema

```sql
CREATE SCHEMA cache_lab.demo;
```

## 104. Create Table

```sql
CREATE TABLE cache_lab.demo.sales (
    sale_id NUMBER,
    customer_id NUMBER,
    sale_date DATE,
    region STRING,
    amount NUMBER(12,2)
);
```

## 105. Generate Synthetic Data

```sql
INSERT INTO cache_lab.demo.sales
SELECT
    row_num,
    MOD(row_num, 100000),
    DATEADD(day, -MOD(row_num, 365), DATE '2026-10-01'),
    CASE MOD(row_num, 4)
        WHEN 0 THEN 'EAST'
        WHEN 1 THEN 'WEST'
        WHEN 2 THEN 'SOUTH'
        ELSE 'NORTH'
    END,
    MOD(row_num, 100000) / 100.0
FROM (
    SELECT ROW_NUMBER() OVER (ORDER BY SEQ4()) - 1 AS row_num
    FROM TABLE(GENERATOR(ROWCOUNT => 2000000))
);
```

All data is synthetic. The same generated `row_num` is reused across columns to keep the sample distribution consistent. The two-million-row load consumes warehouse credits; use a smaller approved dataset if needed. Data generation may warm the selected warehouse, so the first baseline is not assumed cold.

## 106. Baseline Query

Record the original setting at the start of the lab as in section 101. Explicitly enable result reuse for the first experiment:

```sql
ALTER SESSION SET USE_CACHED_RESULT = TRUE;
```

For a clean comparison, use the same role, warehouse, session settings, and SQL text; avoid concurrent writes to the lab table. A warm warehouse can affect timing even when persisted result reuse is disabled.

```sql
SELECT
    region,
    COUNT(*) AS transactions,
    SUM(amount) AS total_amount
FROM cache_lab.demo.sales
WHERE sale_date >= DATE '2026-07-04'
  AND sale_date < DATE '2026-10-02'
GROUP BY region;
```

Record query ID, execution time, bytes scanned, partitions scanned, and cache-related scan metrics. This is a fixed 90-day range. At the default scale, expect 493,200 matching source rows summed over four regions. Record each region's count and sum as a correctness baseline.

## 107. Repeat Immediately

Execute the exact same SQL text again, without changing data, role, session context or aliases. Use the profile to confirm whether retrieval optimization occurred. Capture both IDs independently, including from the client interface if another SQL statement would change LAST_QUERY_ID.

Record the same metrics.

## 108. Compare

Ask whether execution was dramatically faster, whether a persisted result was reused, and whether the warehouse executed the scan again.

## 109. Disable Persisted Result Reuse

```sql
ALTER SESSION SET USE_CACHED_RESULT = FALSE;
```

## 110. Execute Again

Run:

```sql
SELECT
    region,
    COUNT(*) AS transactions,
    SUM(amount) AS total_amount
FROM cache_lab.demo.sales
WHERE sale_date >= DATE '2026-07-04'
  AND sale_date < DATE '2026-10-02'
GROUP BY region;
```

Now inspect warehouse execution behavior.

## 111. Repeat with Result Reuse Disabled

Run the same query several times.

| Run | Query ID | Runtime | Bytes Scanned | Cache % |
|---|---|---:|---:|---:|
| 1 | | | | |
| 2 | | | | |
| 3 | | | | |

This helps demonstrate warehouse-local cache effects separately from persisted result reuse. Record query ID, scan fraction and execution/startup timing for each run. If measurements show no difference, report that outcome rather than assuming the second execution was warmer.

## 112. Different Query, Similar Data

```sql
SELECT
    region,
    AVG(amount) AS average_amount
FROM cache_lab.demo.sales
WHERE sale_date >= DATE '2026-07-04'
  AND sale_date < DATE '2026-10-02'
GROUP BY region;
```

This accesses the same relevant data columns but computes a different result. Keep USE_CACHED_RESULT = FALSE here, so direct result reuse is disabled. Compare cache measures; do not compare AVG and SUM runtime as an equivalent-SQL optimization.

Compare its cache-related metrics.

## 113. Narrower Range

```sql
SELECT
    region,
    SUM(amount)
FROM cache_lab.demo.sales
WHERE sale_date >= DATE '2026-09-25'
  AND sale_date < DATE '2026-10-02'
GROUP BY region;
```

Compare pruning and cache effects.

## 114. Restore Session

Complete all optional cold/warm tests and diagnostic SQL below before restoring settings. In this disposable lab session, unset the diagnostic overrides to return to inherited account/user settings:

```sql
ALTER SESSION UNSET USE_CACHED_RESULT;
ALTER SESSION UNSET STATEMENT_TIMEOUT_IN_SECONDS;
ALTER SESSION UNSET QUERY_TAG;
```

If an explicit override existed previously, restore that recorded value instead. Close the disposable session at the end; do not alter an application session.

## 115. Cleanup

**Only after optional experiments and diagnostics below are complete.**

```sql
-- Destructive: execute only after confirming exclusive lab ownership.
DROP DATABASE cache_lab;
```

Only clean up after all optional experiments and evidence capture. Verify there are no external dependencies and the database contains only lab-created synthetic objects. If the optional experiment created a separate warehouse, remove it using the explicit lab-only cleanup below; do not drop a pre-existing warehouse.

---

# Part 58 — Lab Results Template

## 116. Record Results

| Test | Query ID | Result Reuse | Runtime | Bytes Scanned | Cache % |
|---|---|---|---:|---:|---:|
| First execution | | | | | |
| Immediate repeat | | | | | |
| Cached result disabled #1 | | No | | | |
| Cached result disabled #2 | | No | | | |
| Different SQL / same range | | Disabled | | | |
| Optional cold scan | | No | | | |
| Optional warm scan | | No | | | |

---

# Part 59 — Production Checklist

## 117. Performance Testing

- Query IDs captured
- Same warehouse used
- Same warehouse size used
- Persisted-result behavior controlled
- Warehouse state recorded
- Cache metrics recorded
- Partitions scanned recorded
- Bytes scanned recorded
- Multiple executions tested
- Result correctness validated

## 118. Auto-Suspend Review

- Query frequency understood
- Idle intervals measured
- Resume frequency measured
- Cold latency measured
- Warm latency measured
- Idle credit cost understood
- SLA requirement documented

## 119. Incident Investigation

- Slow and fast query IDs compared
- Result reuse checked
- Warehouse cache behavior checked
- Warehouse resume/suspend checked
- Query Profile compared
- Queueing checked
- Data changes checked
- Pruning checked
- Cost impact reviewed

---

# Part 60 — Operational Principles

## 120. Never Benchmark Blindly

Before saying:

> Query performance improved by 90%.

Know whether you compared cold vs cold, warm vs warm, cached result vs execution, or different warehouse states.

## 121. Cache Is an Optimization, Not a Guarantee

Production systems should remain correct and operational even when a persisted result cannot be reused, warehouse cache is cold, or the warehouse has just resumed.

## 122. Optimize the Root Cause

Preferred order:

```text
Correct query
      |
      v
Good pruning
      |
      v
Reasonable bytes scanned
      |
      v
Appropriate warehouse
      |
      v
Cache benefit
```

Do not reverse this order.

## 123. Measure Cost and Performance Together

A caching strategy is successful when it supports the required SLA at an acceptable total cost.

---

## Optional lab extension — isolated cold and warm warehouse test

This experiment creates one additional standard warehouse and incurs compute charges. Run only with a separately authorized lab budget and role able to create, use, monitor and drop the warehouse. Check the exact name first:

```sql
SHOW WAREHOUSES LIKE 'CACHE_LAB_COLD_WH';
```

If it already exists, stop. Do not alter or drop another team's warehouse. Create a single-cluster standard X-Small warehouse in a suspended state, with automatic suspend enabled:

```sql
CREATE WAREHOUSE CACHE_LAB_COLD_WH
    WAREHOUSE_TYPE = 'STANDARD'
    WAREHOUSE_SIZE = 'XSMALL'
    AUTO_SUSPEND = 60
    AUTO_RESUME = TRUE
    INITIALLY_SUSPENDED = TRUE;

USE WAREHOUSE CACHE_LAB_COLD_WH;
ALTER SESSION SET USE_CACHED_RESULT = FALSE;
```

Confirm its suspended/starting state in SHOW WAREHOUSES. Do not run another table-scanning query on this warehouse before the cold test. Configuration and creation alone may change warehouse state, so verify it independently of assumptions.

```sql
SELECT region, COUNT(*) AS transactions, SUM(amount) AS total_amount
FROM cache_lab.demo.sales
WHERE sale_date >= DATE '2026-07-04'
  AND sale_date < DATE '2026-10-02'
GROUP BY region;

SET cold_query_id = (SELECT LAST_QUERY_ID());

SELECT region, COUNT(*) AS transactions, SUM(amount) AS total_amount
FROM cache_lab.demo.sales
WHERE sale_date >= DATE '2026-07-04'
  AND sale_date < DATE '2026-10-02'
GROUP BY region;

SET warm_query_id = (SELECT LAST_QUERY_ID());
```

Execute the second scan promptly before autosuspend. Both queries must return the same results (493,200 matching source rows at the default generator scale). Check that the first query actually ran on fresh compute and that the second ran while the warehouse remained active. A small dataset may yield little measurable difference. Separate provisioning latency from execution and independently inspect the scan cache fractions.

If repeating cold trials is approved, do so only on the warehouse created exclusively for this exercise:

```sql
ALTER WAREHOUSE CACHE_LAB_COLD_WH SUSPEND;
SHOW WAREHOUSES LIKE 'CACHE_LAB_COLD_WH';
```

Wait until suspension completes, then rerun the first scan to auto-resume. A resume can incur a new minimum billing period. Do not execute repeated start/stop cycles without authorization. Preserve evidence for each query ID. When finished, if this experiment created the warehouse, verify exclusive ownership, no other users/queries and remove it:

```sql
-- Execute only against the warehouse created by this exact lab.
DROP WAREHOUSE CACHE_LAB_COLD_WH;
```

Return to the original approved warehouse if another lab diagnostic requires compute, and complete database cleanup after the rest of the diagnostics. Never drop a shared warehouse.

## Production read-only diagnostics

### 1. Compare the known slow and fast executions

Capture the actual query IDs and substitute these placeholders. Use the approved monitoring role with access to the SNOWFLAKE database. This example excludes query text and result contents.

```sql
SET slow_id = 'REPLACE_WITH_SLOW_QUERY_ID';
SET fast_id = 'REPLACE_WITH_FAST_QUERY_ID';

SELECT query_id, start_time, warehouse_name, warehouse_size, cluster_number,
       total_elapsed_time, compilation_time, execution_time,
       queued_overload_time, queued_provisioning_time, queued_repair_time,
       bytes_scanned, partitions_scanned, partitions_total,
       CASE WHEN bytes_scanned > 0 THEN
           ROUND(100.0 * percentage_scanned_from_cache, 2)
       END AS warehouse_cache_pct,
       bytes_read_from_result, bytes_written_to_result
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE query_id IN ($slow_id, $fast_id)
  AND start_time >= DATEADD(day, -14, CURRENT_TIMESTAMP())
ORDER BY start_time;
```

Times are milliseconds. A cache fraction derived from zero scan bytes is not applicable. Result bytes describe interactions with result objects; they are not a definitive hit flag. Use the Query Profile's Query Result Reuse operator to confirm persisted reuse when available. Data access and retention differ across history surfaces. Account Usage Query History can lag 45 minutes; during active incidents use Snowsight and supported Information Schema timing fields. A missing record does not mean a query did not run.

### 2. Inspect scan-level cache fractions

```sql
SET target_query_id = 'REPLACE_WITH_COMPLETED_QUERY_ID';

SELECT step_id, operator_id, operator_type,
       operator_attributes:table_name::STRING AS table_name,
       operator_statistics:io:bytes_scanned::NUMBER AS bytes_scanned,
       ROUND(100.0 *
           operator_statistics:io:percentage_scanned_from_cache::FLOAT, 2)
           AS warehouse_cache_pct,
       operator_statistics:pruning:partitions_scanned::NUMBER AS partitions_scanned,
       operator_statistics:pruning:partitions_total::NUMBER AS partitions_total
FROM TABLE(GET_QUERY_OPERATOR_STATS($target_query_id))
WHERE operator_type = 'TableScan'
ORDER BY bytes_scanned DESC NULLS LAST;
```

Requires relevant MONITOR or OPERATE warehouse privileges and a completed execution in the preceding 14 days. Metrics may be unavailable. A missing TableScan can indicate a different execution plan, metadata-only result or persisted result reuse; confirm with the profile, not absence alone. Per-operator and query-level byte accounting can differ.

### 3. Measure a bytes-weighted warehouse cache metric

```sql
SELECT warehouse_name,
       COUNT(*) AS measured_scan_queries,
       SUM(bytes_scanned) AS measured_scan_bytes,
       ROUND(100.0 *
           SUM(bytes_scanned * percentage_scanned_from_cache) /
           NULLIF(SUM(bytes_scanned), 0), 2) AS weighted_cache_pct
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE start_time >= DATEADD(day, -7, CURRENT_TIMESTAMP())
  AND execution_status = 'success'
  AND bytes_scanned > 0
  AND percentage_scanned_from_cache IS NOT NULL
  AND warehouse_name IS NOT NULL
GROUP BY warehouse_name
ORDER BY measured_scan_bytes DESC;
```

The denominator only contains scans with reported cache metrics. It is a bytes-weighted fraction for that observed cohort, not a result-cache hit rate or fraction of queries hitting the cache. Compare workloads with similar data scopes and query mix. Exclude zero-byte scans and unavailable fractions; report coverage limitations.

### 4. Correlate warehouse lifecycle with latency

```sql
-- Replace BI_WH with the warehouse from the incident.
SELECT e.timestamp AS event_time, e.warehouse_name,
       e.event_name, e.event_state, e.event_reason,
       e.cluster_number
FROM SNOWFLAKE.ACCOUNT_USAGE.WAREHOUSE_EVENTS_HISTORY e
WHERE e.warehouse_name = 'BI_WH'
  AND e.timestamp >= DATEADD(day, -7, CURRENT_TIMESTAMP())
  AND e.event_name IN (
      'RESUME_WAREHOUSE', 'SUSPEND_WAREHOUSE',
      'WAREHOUSE_CONSISTENT', 'RESUME_CLUSTER', 'SUSPEND_CLUSTER'
  )
ORDER BY event_time;
```

One lifecycle operation can produce multiple related events. STARTED does not necessarily mean resources are fully provisioned or suspended; look for consistency/completion evidence. Correlate warehouse and cluster IDs with query start and provisioning queue. Events History can lag three hours.

### 5. Measure compute consumption over comparable windows

```sql
SELECT DATE_TRUNC('DAY', start_time) AS usage_day,
       warehouse_name,
       SUM(credits_used_compute) AS compute_credits
FROM SNOWFLAKE.ACCOUNT_USAGE.WAREHOUSE_METERING_HISTORY
WHERE start_time >= DATEADD(day, -14, CURRENT_TIMESTAMP())
  AND warehouse_name = 'BI_WH'
GROUP BY 1, 2
ORDER BY usage_day;
```

Use the approved incident warehouse name and matching weekday/time windows; the view can lag three hours for compute. This is compute consumption including idle time, not a final invoice. Consider other changed services and cloud-services billing adjustments separately. Do not double count query-attributed compute and warehouse metering.

## Autosuspend decision example

Assume one standard warehouse rated at 1 credit/hour runs a ten-second dashboard scan every three minutes (20 executions in an hour). For a simplified comparison:

| Strategy | Illustrative billed running time in steady state | Illustrative compute credits/hour |
|---|---:|---:|
| Suspend 60 seconds after each scan | 20 × (10 + 60) = 1,400 s | 0.39 |
| Stay active between scans | 3,600 s | 1.00 |

The first strategy saves roughly 0.61 credits/hour under these assumptions, but its repeated cold starts may cause latency variation. Actual billing depends on startup, suspension check cadence, concurrency, warehouse type and minimum billing periods. A warm query may execute faster and change the calculation. Model the actual workload and verify metering and customer SLA, not just the example.

Snowflake publishes workload-oriented autosuspend starting points, but these are not universal production settings. A longer timeout only helps when a useful next query arrives before suspension; otherwise it buys idle time without preserving cache for the next query. Do not disable autosuspend solely to improve a benchmark.

### Change-controlled configuration

Inspect the current warehouse before recommending any setting:

```sql
SHOW WAREHOUSES LIKE 'BI_WH';
```

For an approved change, after capturing the prior value, an authorized role may test a different setting. Example only:

```sql
-- Illustrative approved change, not a command to execute during an incident.
ALTER WAREHOUSE BI_WH SET AUTO_SUSPEND = 600;
```

600 is ten minutes, not a recommended setting for every warehouse. Restore the actual recorded previous value if the change fails the agreed SLA/cost gate. Obtain the correct warehouse modification privilege and approval before DDL. Do not unexpectedly disable automatic resume, suspend shared warehouses or change account-wide USE_CACHED_RESULT settings.

### Production decision matrix

| Evidence | Interpretation | Targeted action |
|---|---|---|
| Query Result Reuse profile | Previous result eligible | Report retrieval latency separately from executed workload |
| Metadata-based Result profile | Metadata-only operation | Do not attribute zero bytes to warehouse-local cache |
| Same scan bytes, larger local cache share | Potential warm-data benefit | Verify comparable execution and cache states |
| High provisioning queue shortly after resume | Warehouse startup effect | Review arrival gaps and approved autosuspend policy |
| High overload queue with normal scans | Concurrency pressure | Investigate isolation/scaling rather than cache |
| High scan bytes even when warm | Excessive required or unnecessary scanning | Investigate pruning and projection |
| Warm-up improves latency but increases idle spend | Cost/SLA trade-off | Compare representative workloads and approved credit budgets |

**Validation gate:** Capture representative query IDs, plan, cache/reuse state, cluster, warehouse configuration, data snapshot, result counts and business totals. Compare like-for-like cold and warm cohorts separately. Evaluate p50/p95 and SLA breaches when there is enough data, plus total workload credits. Restore prior settings if cost or correctness regresses or SLA benefit does not justify the change.

**Execution status:** Static SQL/documentation review only. No Snowflake SQL, lab object creation, warehouse create/suspend/drop, cache benchmark or metering query was executed. Expected synthetic counts are calculated; actual runtime and cache behavior remain unverified.

## Official Snowflake references

- [Using persisted query results](https://docs.snowflake.com/en/user-guide/querying-persisted-results)
- [RESULT_SCAN](https://docs.snowflake.com/en/sql-reference/functions/result_scan)
- [Security access control best practices](https://docs.snowflake.com/en/user-guide/security-access-control-considerations)
- [Parameters — USE_CACHED_RESULT](https://docs.snowflake.com/en/sql-reference/parameters#use-cached-result)
- [Optimizing warehouse cache](https://docs.snowflake.com/en/user-guide/performance-query-warehouse-cache)
- [Warehouse considerations](https://docs.snowflake.com/en/user-guide/warehouses-considerations)
- [CREATE WAREHOUSE](https://docs.snowflake.com/en/sql-reference/sql/create-warehouse)
- [ALTER WAREHOUSE](https://docs.snowflake.com/en/sql-reference/sql/alter-warehouse)
- [Query History and Query Profile](https://docs.snowflake.com/en/user-guide/ui-snowsight-activity)
- [QUERY_HISTORY](https://docs.snowflake.com/en/sql-reference/account-usage/query_history)
- [GET_QUERY_OPERATOR_STATS](https://docs.snowflake.com/en/sql-reference/functions/get_query_operator_stats)
- [WAREHOUSE_EVENTS_HISTORY](https://docs.snowflake.com/en/sql-reference/account-usage/warehouse_events_history)
- [WAREHOUSE_METERING_HISTORY](https://docs.snowflake.com/en/sql-reference/account-usage/warehouse_metering_history)

---

# Acceptance Criteria

The chapter is complete when you can:

- distinguish Snowflake caching mechanisms
- explain persisted query-result reuse
- explain why repeated queries can appear dramatically faster
- understand result-reuse eligibility conceptually
- use `USE_CACHED_RESULT` during controlled testing
- understand that disabling persisted results does not disable warehouse cache
- distinguish persisted results from materialized views
- explain warehouse-local data caching
- distinguish cold and warm warehouse behavior
- understand partial cache benefit
- explain why warehouse suspension matters
- evaluate auto-suspend/cache tradeoffs
- understand warehouse-specific cache behavior
- understand workload-isolation implications
- explain metadata-driven optimization
- distinguish metadata pruning from data caching
- understand Cloud Services' role conceptually
- prioritize pruning over cache dependency
- analyze cache-related Query Profile/query-history evidence
- interpret percentage-scanned-from-cache concepts
- capture query IDs
- investigate same-SQL/different-runtime scenarios
- understand overlapping-data queries
- evaluate dashboard caching behavior
- evaluate ETL caching behavior
- evaluate application caching behavior
- design cold and warm benchmarks
- avoid single-run performance conclusions
- build a controlled benchmark
- troubleshoot result-reuse changes
- troubleshoot warehouse-cache changes
- investigate auto-suspend effects
- evaluate FinOps tradeoffs
- avoid common caching mistakes
- validate before/after optimization fairly
- execute a cache-related incident runbook
- capture cache evidence consistently
- evaluate dashboard cold-start behavior
- identify false optimization results
- understand cache implications for warehouse sizing
- understand cache implications for multi-cluster warehouses
- distinguish caching from clustering
- distinguish caching from Search Optimization
- distinguish caching from materialized views
- monitor cold and warm latency separately
- perform the hands-on cache lab
- restore diagnostic session settings after testing
- integrate caching analysis with performance and cost engineering

---

## Key Takeaways

Snowflake does not have one single generic cache.

For production analysis, distinguish:

```text
Persisted Query Results
        |
        +---- Reuses eligible previous query result

Warehouse Data Cache
        |
        +---- Reuses table data available to warehouse compute

Metadata / Cloud Services
        |
        +---- Helps optimize work and eliminate unnecessary scanning
```

When the same query suddenly becomes much faster, do not immediately conclude that SQL optimization or warehouse resizing solved the problem.

Investigate result reuse, warehouse cache, warehouse state, pruning, bytes scanned, concurrency, and queueing.

For controlled testing:

```sql
ALTER SESSION SET USE_CACHED_RESULT = FALSE;
```

can help prevent persisted query-result reuse from distorting the test, but it does **not** disable every caching mechanism.

A strong performance test compares equivalent conditions:

```text
Same warehouse
Same warehouse size
Known cache/result-reuse state
Comparable concurrency
Same business result
Multiple executions
```

Finally, do not use cache to hide inefficient scanning.

The preferred strategy is:

```text
Eliminate unnecessary work
        |
        v
Improve pruning
        |
        v
Reduce data scanned
        |
        v
Size compute correctly
        |
        v
Allow caching to provide additional benefit
```

Caching should improve an already sound workload design—not compensate for an inefficient one.

The next chapter is **Chapter 41 — Search Optimization Service**.
