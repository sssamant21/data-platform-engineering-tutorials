# 36 — Snowflake Query Processing Internals

**Review status:** Canonical editorial, technical and static SQL review; live Snowflake execution deferred.

## Learning objectives and prerequisites

Trace a SQL statement from submission to result, distinguish compilation, warehouse provisioning, overload, blocking and execution, identify inefficient operators, and choose a targeted remediation based on measured latency and cost.

**Prerequisites:** Chapters 01–35, basic SQL and Snowflake RBAC, an approved non-production account and an isolated lab warehouse. Use an authorized read-only monitoring role for production investigation; use a separate role with object creation privileges for synthetic lab data.

The diagrams describe a conceptual model for standard Snowflake tables and warehouses, not a contractual sequence of internal implementation stages. Some operations use metadata, persisted results or serverless resources rather than the selected warehouse.

## Overview

Troubleshooting Snowflake performance requires understanding what happens between submitting SQL and receiving the result.

A slow query is not automatically a warehouse-sizing problem. Delay can originate from query submission, authentication and authorization, parsing, optimization, Cloud Services, warehouse queueing, data scanning, micro-partition pruning, joins, aggregation, sorting, data redistribution, local spilling, remote spilling, external operations, or result production.

A production engineer should therefore avoid starting with "increase the warehouse size." Instead ask:

> Where is the query spending its time?

This chapter builds the mental model required to answer that question.

It covers Snowflake query lifecycle, Cloud Services, query compilation, parsing and validation, optimization, query plans, virtual warehouses, micro-partition scanning, pruning, parallel execution, joins, aggregation, sorting, data redistribution, memory pressure, local and remote spilling, queueing, concurrency, caching, metadata operations, external operations, Query Profile concepts, and production troubleshooting.

---

# Part 1 — Snowflake Query Architecture

## 1. Three Major Architectural Layers

At a high level, Snowflake separates:

```text
Cloud Services
      |
      v
Compute
      |
      v
Storage
```

These layers interact during query execution.

## 2. Cloud Services

Cloud Services performs control-plane and coordination functions such as authentication, authorization, metadata management, query parsing, query optimization, transaction coordination, and infrastructure coordination.

The exact responsibilities and implementation details can evolve, so use current Snowflake documentation for version-specific behavior.

## 3. Compute

Virtual warehouses provide compute resources for executing most SQL workloads.

Examples:

```text
ETL_WH
BI_WH
REPORTING_WH
DATA_SCIENCE_WH
```

## 4. Storage

Snowflake stores table data in its managed storage layer. Compute and storage are separated, allowing warehouses to scale independently from stored data volume.

---

# Part 2 — Query Lifecycle

## 5. Simplified Query Flow

```text
Client
  |
  v
Cloud Services
  |
  +---- Parse
  +---- Validate
  +---- Optimize
  |
  v
Virtual Warehouse
  |
  +---- Scan
  +---- Filter
  +---- Join
  +---- Aggregate
  +---- Sort
  |
  v
Result
```

## 6. Query Submission

A query may arrive through Snowsight, Snowflake CLI, Python Connector, JDBC, ODBC, Snowpark, a BI tool, ETL platform, or application.

Before execution, Snowflake must understand and authorize the request.

---

# Part 3 — Parsing

## 7. SQL Parsing

Snowflake parses SQL to determine its structure.

```sql
SELECT
    customer_id,
    SUM(amount)
FROM sales
WHERE order_date >= '2026-01-01'
GROUP BY customer_id;
```

Snowflake identifies table access, column access, filters, aggregation, and grouping.

## 8. Syntax Errors

Invalid SQL can fail before warehouse execution. This is not a warehouse performance problem.

---

# Part 4 — Validation

## 9. Object Resolution

Snowflake resolves referenced databases, schemas, tables, views, columns, and functions.

## 10. Authorization

Snowflake evaluates whether the current security context has required privileges.

A query may fail because of missing USAGE, SELECT, function privileges, warehouse access, or policy restrictions.

This is different from slow warehouse execution.

---

# Part 5 — Query Compilation

## 11. Compilation Phase

Snowflake prepares the query for execution. Compilation-related work can include parsing, object resolution, security evaluation, metadata lookup, optimization, and plan generation.

## 12. Compilation vs Execution

Conceptually:

```text
Total Query Time
      |
      +---- Compilation
      +---- Queueing
      +---- Execution
      +---- Other coordination
```

This distinction is important during troubleshooting.

---

# Part 6 — Query Optimization

## 13. Cost-Based Optimization

Snowflake's optimizer determines an execution strategy based on available information about the query and data.

Potential decisions include scan strategy, filter placement, join strategy, join order, aggregation strategy, data movement, and partition pruning.

## 14. Declarative SQL

When you write:

```sql
SELECT *
FROM orders
WHERE customer_id = 1001;
```

you describe the desired result rather than the physical execution algorithm. Snowflake determines the execution plan.

## 15. Optimizer Goal

The optimizer attempts to produce an efficient execution strategy. Query design and data layout still matter, and poor SQL can force expensive work.

---

# Part 7 — Execution Plan

## 16. Logical Operations

A query can contain operations such as:

```text
TableScan
Filter
Join
Aggregate
Sort
Window
Union
Result
```

## 17. Query Profile

After execution, Query Profile provides visibility into how Snowflake executed the query.

This becomes one of the most important tools for performance troubleshooting.

Chapter 37 covers Query Profile in depth. `EXPLAIN` returns a logical plan without executing the statement; it can be compiled without a running warehouse, and estimates of assigned partitions/bytes are not measured runtime statistics. Query Profile is the execution evidence. The optimizer can use runtime strategies that differ from the logical plan.

For example:

```sql
EXPLAIN USING TEXT
SELECT region, SUM(amount)
FROM query_processing_lab.demo.sales
GROUP BY region;
```

Run after the lab table exists.

---

# Part 8 — Virtual Warehouse Execution

## 18. Warehouse Role

The virtual warehouse supplies compute resources for query execution, including scanning, filtering, joining, aggregating, sorting, window functions, and data transformation.

## 19. Warehouse Size

Larger warehouses provide more compute resources:

```text
X-Small
Small
Medium
Large
X-Large
...
```

But larger does not automatically mean proportionally faster for every query.

## 20. Why?

A query may be limited by poor pruning, large intermediate results, data skew, queueing, spilling, expensive joins, Cloud Services work, or external operations.

Warehouse resizing does not solve every problem.

---

# Part 9 — Parallel Processing

## 21. Distributed Execution

Snowflake can divide query work across compute resources.

```text
Query
  |
  +---- Worker
  +---- Worker
  +---- Worker
  +---- Worker
```

This allows large datasets to be processed in parallel.

## 22. Parallelism

Operations that can benefit from parallelism include table scans, aggregations, joins, sorting, and data loading.

The exact execution strategy depends on the query.

---

# Part 10 — Micro-Partitions

## 23. Snowflake Storage Organization

Snowflake automatically organizes table data into micro-partitions. Applications do not manually create these micro-partitions.

## 24. Metadata

For standard tables, a micro-partition represents roughly 50–500 MB of uncompressed columnar data; actual compressed size varies. Metadata includes column value ranges and other statistics, allowing the engine to skip partitions whose ranges cannot satisfy eligible predicates.

For example, if date ranges are disjoint, a filter for October can skip partitions containing only September data. If every partition contains dates from both months, the same selective filter may still scan most partitions. **Row selectivity and partition pruning are not the same.** Column projection also reduces scanning of irrelevant columns. Hybrid tables use a different architecture.

## 25. Why This Matters

If a table contains 10 TB but a query needs only a small date range, efficient pruning can prevent unnecessary scanning of much of the table.

---

# Part 11 — Partition Pruning

## 26. Pruning Concept

```sql
SELECT *
FROM orders
WHERE order_date = '2026-10-01';
```

Conceptually:

```text
All Micro-Partitions
        |
        v
Metadata Evaluation
        |
        +---- Relevant → Scan
        +---- Irrelevant → Skip
```

## 27. Good Pruning

```text
Less data scanned
      |
      v
Less compute work
      |
      v
Potentially faster query
```

## 28. Poor Pruning

Poor pruning can cause more partitions scanned, more bytes scanned, more compute, longer execution, and higher credit consumption.

## 29. Important Principle

Performance optimization is often about reducing unnecessary work, not simply increasing compute.

---

# Part 12 — Filters

## 30. Selective Filters

```sql
SELECT
    customer_id,
    amount
FROM sales
WHERE transaction_date >= '2026-10-01'
  AND transaction_date < '2026-10-02';
```

A selective predicate may allow Snowflake to eliminate irrelevant data. For a timestamp column, prefer a typed half-open interval (start inclusive, end exclusive) with the correct timezone semantics. Avoid unnecessary casts or functions on filtered columns when equivalent direct comparisons are possible; optimizer rewrites are not guaranteed. Verify actual partitions scanned rather than assuming that any particular predicate guarantees pruning.

## 31. Broad Query

```sql
SELECT *
FROM sales;
```

This may require substantially more scanning.

## 32. Avoid Unnecessary Columns

Compare selecting every column with selecting only required columns. Projection can reduce unnecessary work and result/data movement.

---

# Part 13 — Joins

## 33. Join Processing

```sql
SELECT
    o.order_id,
    c.customer_name
FROM orders o
JOIN customers c
    ON o.customer_id = c.customer_id;
```

Snowflake must combine matching rows from both inputs.

## 34. Join Cost

Join performance depends on input size, filter selectivity, join cardinality, data distribution, intermediate result size, and available memory.

## 35. Exploding Joins

An unexpectedly many-to-many join can produce a massive intermediate result even when each input looks manageable. If 10 rows on one side and 20 rows on the other share one key, that key alone produces 200 matching rows. Confirm the intended grain and key uniqueness before joining. Do not remove duplicates blindly: a many-to-many relationship may be correct for the business model.

## 36. Symptoms

Look for large intermediate row counts, long join operators, memory pressure, spilling, and high bytes processed.

---

# Part 14 — Join Filtering

## 37. Filter Early Conceptually

If only a narrow date range is required, express predicates clearly so irrelevant data can be eliminated before expensive downstream work where the optimizer can do so.

## 38. Optimizer Behavior

Snowflake may push predicates and reorganize operations. SQL should still clearly express the smallest required dataset.

---

# Part 15 — Aggregation

## 39. Aggregation Example

```sql
SELECT
    region,
    SUM(amount)
FROM sales
GROUP BY region;
```

Snowflake processes input rows and combines them into groups.

## 40. High Cardinality

Grouping by a high-cardinality identifier can produce vastly more groups than grouping by a small domain such as region.

## 41. Memory Requirements

Large aggregations can require substantial memory. If memory is insufficient, spilling may occur.

---

# Part 16 — Sorting

## 42. ORDER BY

```sql
SELECT *
FROM sales
ORDER BY transaction_timestamp;
```

Sorting large result sets can be expensive.

## 43. Sorting Work

Sorting may require reading input, redistributing data, holding intermediate state, comparing values, and producing ordered output.

## 44. Avoid Unnecessary Sorting

Do not add ORDER BY unless the consumer requires ordered output.

---

# Part 17 — Window Functions

## 45. Example

```sql
SELECT
    customer_id,
    transaction_date,
    ROW_NUMBER() OVER (
        PARTITION BY customer_id
        ORDER BY transaction_date DESC
    ) AS rn
FROM transactions;
```

## 46. Processing Requirements

Window functions can involve partitioning, sorting, intermediate state, and memory. They are powerful but can be expensive on very large datasets.

---

# Part 18 — Data Redistribution

## 47. Distributed Processing

```text
Worker A ----\
Worker B -----+---- Redistribution ----> New Processing Stage
Worker C -----+
Worker D ----/
```

## 48. Why Redistribution Happens

Examples include joins, GROUP BY, DISTINCT, window functions, and sorting.

## 49. Cost

Large data redistribution can increase execution time. Reduce unnecessary input before expensive distributed operations where possible.

---

# Part 19 — Data Skew

## 50. What Is Skew?

A key distribution such as:

```text
A = 1%
B = 1%
C = 1%
UNKNOWN = 97%
```

can create uneven workloads.

## 51. Impact

```text
Worker 1 → Small work
Worker 2 → Small work
Worker 3 → Small work
Worker 4 → Huge work
```

The query can be limited by the slowest portion.

## 52. Troubleshooting

Look for uneven operator timing, unexpectedly large intermediate data, dominant key values, NULL-heavy join keys, and default/sentinel values. Ordinary equality joins do not match NULL to NULL; NULL-safe predicates or replacement of NULL with a sentinel can create different cardinality. These observations are clues, not proof of per-worker skew; inspect key frequencies and the query profile.

---

# Part 20 — Memory

## 53. In-Memory Processing

Snowflake uses warehouse resources to process intermediate query data. Joins, aggregation, and sorting may require significant memory.

## 54. Memory Pressure

If an operation requires more memory than available, Snowflake may spill intermediate data.

---

# Part 21 — Local Spilling

## 55. What Is Local Spill?

When intermediate data cannot remain entirely in memory, some data may be written to local storage associated with compute.

```text
Memory
  |
  | insufficient
  v
Local Storage
```

## 56. Performance Impact

Local storage is slower than memory. Significant local spilling can increase execution time.

---

# Part 22 — Remote Spilling

## 57. What Is Remote Spill?

If processing pressure exceeds available memory/local capacity, intermediate data can spill to remote storage.

```text
Memory
  |
  v
Local Storage
  |
  v
Remote Storage
```

## 58. Performance Impact

Substantial remote spilling is generally slower than in-memory processing and merits investigation. A small nonzero remote spill metric can also occur with Query Acceleration Service enabled for eligible queries; corroborate memory pressure using operator statistics and latency rather than diagnosing every nonzero value as an incident.

## 59. Typical Causes

Possible causes include very large joins, large sorts, high-cardinality aggregations, huge intermediate datasets, insufficient warehouse resources, poor filtering, and join explosion.

---

# Part 23 — Spill Troubleshooting

## 60. Do Not Immediately Resize

If remote spilling occurs, ask whether the query processes too much data, pruning is poor, joins explode, unnecessary sorts occur, filters can reduce input, or the warehouse is genuinely undersized.

## 61. Corrective Actions

Depending on root cause: improve filtering, improve pruning, fix join logic, reduce intermediate data, remove unnecessary sorting, break complex processing into stages, or increase warehouse size when justified.

---

# Part 24 — Queueing

## 62. What Is Queueing?

A query may be ready to execute but wait because warehouse resources are busy.

```text
Queries
  |
  v
Queue
  |
  v
Warehouse
```

## 63. Queueing Is Not the Same as Slow Execution

If queue time is 90 seconds and execution is 10 seconds, the SQL executed quickly even though the user experienced roughly 100 seconds of latency.

## 64. Correct Diagnosis

For overload queueing, the primary issue is concurrent demand relative to capacity, though expensive queries can cause that demand. Distinguish overload from provisioning/resume, repair, and transaction blocking (which has its own metric). Each requires a different response.

---

# Part 25 — Concurrency

## 65. Concurrent Workloads

A warehouse may simultaneously receive dashboards, ETL, ad hoc analytics, data science, exports, and scheduled jobs.

## 66. Resource Competition

Even efficient queries can create contention when many execute simultaneously.

## 67. Workload Isolation

```text
ETL_WH
BI_WH
ADHOC_WH
DATA_SCIENCE_WH
```

Separating workload classes can reduce interference.

---

# Part 26 — Multi-Cluster Warehouses

## 68. Scaling Concurrency

Multi-cluster warehouses (Enterprise Edition or higher) can add clusters to handle concurrent workloads according to configuration. They primarily address concurrency rather than making a single query inherently faster.

## 69. Important Distinction

```text
Scale Up
    |
    v
More resources per cluster

Scale Out
    |
    v
More clusters for concurrency
```

---

# Part 27 — Warehouse Startup

## 70. Suspended Warehouse

If a warehouse is suspended, Snowflake may need to resume it before query execution.

## 71. User Experience

Startup/resume delay may contribute to perceived latency. Do not confuse warehouse startup with SQL execution time.

---

# Part 28 — Result Cache

## 72. Persisted Query Results

Snowflake can reuse persisted query results when requirements for result reuse are satisfied.

```text
Same Eligible Query
       |
       v
Existing Result
       |
       v
Return Without Recomputing
```

## 73. Why This Matters

A repeated query may return very quickly because it reused a previous result. That does not prove the underlying query is efficient.

## 74. Benchmarking

When testing performance, understand whether result reuse affected the measurement. Chapter 40 covers caching in detail.

---

# Part 29 — Warehouse Cache

## 75. Local Data Cache

Running warehouses can retain data locally to accelerate subsequent access. This differs from persisted query-result reuse.

## 76. Warehouse Suspension

Suspending a warehouse removes its data cache; permanent table data remains intact. After resume, the first scans may be slower. Balance the credit cost of idle compute against warm-cache benefits. Do not suspend a shared warehouse simply to benchmark cold-cache performance.

---

# Part 30 — Metadata

## 77. Metadata-Driven Optimization

Snowflake maintains metadata that helps with micro-partition pruning, statistics, object management, and optimization.

## 78. Metadata Matters

Efficient query processing is not simply reading every row. Metadata can help avoid unnecessary work.

---

# Part 31 — Cloud Services Work

## 79. Not Everything Runs on the Warehouse

Some lifecycle activities occur in Cloud Services, including parsing, optimization, metadata operations, security checks, and coordination.

## 80. Why This Matters

A warehouse resize may have limited effect when most delay is outside warehouse execution.

---

# Part 32 — Complex SQL Compilation

## 81. Compilation Can Matter

Very complex SQL may involve many nested views, large numbers of joins, large UNION trees, complex generated SQL, and extensive metadata dependencies.

## 82. BI-Generated SQL

BI tools can generate very large SQL statements. Investigate both compilation time and execution time before changing warehouse size.

---

# Part 33 — External Operations

## 83. External Dependencies

Some workloads interact with services or data outside normal Snowflake-managed table processing, such as external functions, external tables, external access, and remote services.

## 84. Latency

External dependency latency can contribute to query duration. A larger warehouse may not fix a slow external API.

---

# Part 34 — Query Timing Model

## 85. User-Perceived Time

Conceptually, end-to-end client latency includes submission, service-side processing and result transfer/fetch. Use `TOTAL_ELAPSED_TIME` for Snowflake's recorded statement duration (milliseconds), not as a substitute for client-observed latency. Compilation, execution, queueing and blocked time identify major contributors. External operations can already be reflected in execution time; do not sum overlapping measurements or presume an exact arithmetic identity.

## 86. Example A

```text
Compilation = 0.5 s
Queueing    = 0 s
Execution   = 45 s
```

Investigate execution.

## 87. Example B

```text
Compilation = 1 s
Queueing    = 120 s
Execution   = 8 s
```

Investigate concurrency/capacity.

## 88. Example C

```text
Compilation = 30 s
Queueing    = 0 s
Execution   = 3 s
```

Investigate compilation complexity and metadata-related factors.

---

# Part 35 — Query History

## 89. First Operational Tool

During an incident, query history helps answer which queries are slow, who submitted them, which warehouse ran them, when they started, how long they ran, whether they queued, how much data they scanned, and whether they spilled.

## 90. Query ID

Always capture the query ID. It is the key identifier for deeper investigation.

---

# Part 36 — Query Profile

## 91. Query Profile Purpose

Query Profile helps answer where execution time went, which operator was expensive, whether scanning was excessive, pruning was poor, joins exploded, spilling occurred, or data was redistributed.

## 92. Operator-Level Thinking

Do not stop at "query took five minutes." Ask which operator consumed the time.

Chapter 37 goes deeply into this workflow.

---

# Part 37 — Production Troubleshooting Method

## 93. Step 1 — Confirm Scope

Determine whether the issue affects one query, one user, one application, one warehouse, one workload, or the entire account.

## 94. Step 2 — Capture Query ID

Do this before changing anything.

## 95. Step 3 — Separate Queueing from Execution

If queueing dominates, investigate concurrency. If execution dominates, investigate the query plan.

## 96. Step 4 — Check Data Scanned

Ask how many bytes and partitions were scanned and how selective the filters are.

## 97. Step 5 — Check Pruning

Poor pruning can cause massive unnecessary scans.

## 98. Step 6 — Check Joins

Look for join explosion, many-to-many behavior, large build/probe inputs, and skew.

## 99. Step 7 — Check Spill

Look for local and remote spill. Remote spill deserves particular attention.

## 100. Step 8 — Check Sorting and Aggregation

Large sorts and high-cardinality aggregation can consume substantial resources.

## 101. Step 9 — Check Warehouse

Only after understanding the query should you decide whether resize, multi-cluster, or workload isolation is appropriate.

---

# Part 38 — Common Mistakes

## 102. Mistake — Resize First

```text
Query slow
   |
   v
Find bottleneck
   |
   v
Fix correct layer
```

## 103. Mistake — Assume More Compute Fixes Poor SQL

More compute can accelerate some work. It does not make an incorrect many-to-many join correct.

## 104. Mistake — Ignore Queue Time

A 10-second query can appear to be a two-minute query if it waits in a queue.

## 105. Mistake — Benchmark Cached Results

A query returning instantly from persisted result reuse is not a valid measurement of underlying scan performance.

## 106. Mistake — Ignore Data Growth

A query that was fast at 100 GB may behave differently at 10 TB. Monitor workload evolution.

---

# Part 39 — Performance Decision Tree

## 107. Decision Flow

```text
Query Slow?
    |
    v
Queued?
 |       |
Yes      No
 |       |
 v       v
Concurrency   Execution
              |
              v
        Excessive Scan?
          |       |
         Yes      No
          |       |
          v       v
       Pruning   Join/Sort/Aggregate
                    |
                    v
                  Spill?
                  |   |
                 Yes  No
                  |   |
                  v   v
             Memory / Query
             Design / Size
```

---

# Part 40 — Hands-On Lab

## 108. Lab Objective

Create a dataset and observe how filtering, aggregation, joins, and sorting change query behavior.

Use an approved non-production environment, with fictional data only. Select a dedicated, budget-approved lab warehouse and an appropriate lab-creation role before running the following. Set a bounded statement timeout in a new disposable session and disable persisted result reuse for comparisons:

```sql
SELECT CURRENT_ACCOUNT_NAME(), CURRENT_ROLE(), CURRENT_WAREHOUSE();
SHOW DATABASES LIKE 'QUERY_PROCESSING_LAB';
ALTER SESSION SET STATEMENT_TIMEOUT_IN_SECONDS = 300;
ALTER SESSION SET USE_CACHED_RESULT = FALSE;
ALTER SESSION SET QUERY_TAG = 'SNOWFLAKE_CH36_LAB';
```

Stop if the lab database name already exists. Do not run this in a production session or use an administrative role by default. The examples create about one million synthetic fact rows, which still consume compute and storage.

## 109. Create Database

```sql
CREATE DATABASE query_processing_lab;
```

## 110. Create Schema

```sql
CREATE SCHEMA
query_processing_lab.demo;
```

## 111. Create Sales Table

```sql
CREATE TABLE
query_processing_lab.demo.sales (
    transaction_id NUMBER,
    customer_id NUMBER,
    region STRING,
    transaction_date DATE,
    amount NUMBER(12,2)
);
```

## 112. Generate Sample Data

```sql
INSERT INTO query_processing_lab.demo.sales
SELECT
    row_num,
    MOD(row_num, 100000),
    CASE MOD(row_num, 4)
        WHEN 0 THEN 'EAST'
        WHEN 1 THEN 'WEST'
        WHEN 2 THEN 'SOUTH'
        ELSE 'NORTH'
    END,
    DATEADD(day, -MOD(row_num, 365), DATE '2026-10-01'),
    MOD(row_num, 10000) / 100.0
FROM (
    SELECT ROW_NUMBER() OVER (ORDER BY SEQ4()) - 1 AS row_num
    FROM TABLE(GENERATOR(ROWCOUNT => 1000000))
);
```

The data is synthetic. A single generated `row_num` is reused across columns so customer, region, date, and amount are derived consistently from the same row. `ROW_NUMBER()` provides a gap-free sequence for this lab, unlike relying on repeated `SEQ4()` expressions for independent columns.

## 113. Baseline Query

```sql
SELECT SUM(amount) AS total_amount
FROM query_processing_lab.demo.sales;
```

This scans the relevant amount column without fetching one million rows. Compare these same-column aggregations to isolate the effect of the date filter. The deterministic synthetic data is interleaved by date, so a selective predicate may still touch many partitions.

## 114. Selective Query

```sql
SELECT SUM(amount) AS total_amount
FROM query_processing_lab.demo.sales
WHERE transaction_date = DATE '2026-10-01';
```

Compare the Query Profile with the broader query.

## 115. Aggregation Query

```sql
SELECT
    region,
    COUNT(*) AS transaction_count,
    SUM(amount) AS total_amount
FROM query_processing_lab.demo.sales
GROUP BY region;
```

Observe aggregation operators.

## 116. High-Cardinality Aggregation

```sql
SELECT
    customer_id,
    SUM(amount)
FROM query_processing_lab.demo.sales
GROUP BY customer_id;
```

Compare it with grouping by only four regions.

## 117. Sorting Query

```sql
EXPLAIN USING TEXT
SELECT transaction_id, customer_id, amount
FROM query_processing_lab.demo.sales
ORDER BY amount DESC, transaction_id;
```

Inspect the planned sort without delivering a million-row result. If an actual full-sort execution is necessary, run it only with an approved synthetic workload and explicit resource budget; the following limited query is the default runtime exercise.

## 118. Limited Sorting Query

```sql
SELECT
    transaction_id,
    customer_id,
    amount
FROM query_processing_lab.demo.sales
ORDER BY amount DESC, transaction_id
LIMIT 100;
```

Inspect the executed profile for top-K optimization where applicable; do not treat EXPLAIN estimates from the preceding example as measured runtime. The secondary unique key makes ties deterministic.

## 119. Create Customer Table

```sql
CREATE TABLE
query_processing_lab.demo.customer (
    customer_id NUMBER,
    customer_segment STRING
);
```

## 120. Populate Customers

```sql
INSERT INTO query_processing_lab.demo.customer
SELECT
    row_num,
    CASE MOD(row_num, 3)
        WHEN 0 THEN 'STANDARD'
        WHEN 1 THEN 'PREMIUM'
        ELSE 'ENTERPRISE'
    END
FROM (
    SELECT ROW_NUMBER() OVER (ORDER BY SEQ4()) - 1 AS row_num
    FROM TABLE(GENERATOR(ROWCOUNT => 100000))
);
```

## 121. Join Query

```sql
SELECT
    c.customer_segment,
    COUNT(*) AS transaction_count,
    SUM(s.amount) AS total_amount
FROM query_processing_lab.demo.sales s
JOIN query_processing_lab.demo.customer c
    ON s.customer_id = c.customer_id
GROUP BY c.customer_segment;
```

Observe scan, join, aggregation, and data movement. Validate join correctness first:

```sql
SELECT COUNT(*) AS joined_rows
FROM query_processing_lab.demo.sales s
JOIN query_processing_lab.demo.customer c
  ON s.customer_id = c.customer_id;

SELECT COUNT(*) AS customer_rows,
       COUNT(DISTINCT customer_id) AS unique_keys
FROM query_processing_lab.demo.customer;
```

Expected: 1,000,000 joined rows, and 100,000 customer rows with 100,000 unique customer keys. These expectations follow from the generated ranges; verify them at runtime.

## 122. Query IDs

After each query, capture its query ID directly from Snowsight or your driver. In an interactive SQL session, immediately save the last statement's ID before running another command:

```sql
SET target_query_id = (SELECT LAST_QUERY_ID());
SELECT step_id, operator_id, operator_type, operator_statistics,
       execution_time_breakdown
FROM TABLE(GET_QUERY_OPERATOR_STATS($target_query_id));
```

Run the SET immediately after the target completed query (not another diagnostic). The operator function supports completed executions from the preceding 14 days and requires appropriate warehouse monitoring or operation privileges. Save a separate ID for each test.

| Test | Query ID | Duration | Observation |
|---|---|---:|---|
| Selective scan | ... | ... | ... |
| Region aggregate | ... | ... | ... |
| Customer aggregate | ... | ... | ... |
| Limited sort | ... | ... | ... |
| Join | ... | ... | ... |

## 123. Compare Query Profiles

For each query ask:

- What operators exist?
- Which operator took the most time?
- How much data was scanned?
- How many partitions were scanned?
- Was data redistributed?
- Was there spill?

## 124. Cache Awareness

Keep `USE_CACHED_RESULT = FALSE` while comparing execution plans and runtime. This disables persisted result reuse, not the warehouse's local data cache. Record warm/cache context and repeat runs with consistent input.

For a separate cache demonstration, set `USE_CACHED_RESULT = TRUE` and run the identical deterministic aggregate twice using unchanged data and session context. Result reuse is conditional, not guaranteed. Persisted results normally expire after 24 hours; reuse can extend retention subject to Snowflake limits. Do not compare the cached result's duration to an uncached query as a SQL optimization.

## 125. Cleanup

```sql
-- Destructive: only if verified exclusively lab-owned.
DROP DATABASE query_processing_lab;
ALTER SESSION UNSET USE_CACHED_RESULT;
ALTER SESSION UNSET STATEMENT_TIMEOUT_IN_SECONDS;
ALTER SESSION UNSET QUERY_TAG;
```

Run the Operational SQL session-history example below before cleanup. Review ownership, confirm no external dependencies, retain query IDs and evidence, and clean up only the database created for this exercise. Use a new disposable session so unsetting parameters does not overwrite established application settings. Never suspend or resize a shared warehouse for cleanup.

---

# Part 41 — Production Query Investigation Checklist

## 126. Identification

- Query ID
- User
- Role
- Warehouse
- Application
- Start time
- End time
- Query type

## 127. Timing

- Total elapsed time
- Compilation time
- Queue time
- Execution time
- External dependency time where relevant

## 128. Scan

- Bytes scanned
- Partitions scanned
- Partitions total
- Filter selectivity
- Pruning effectiveness

## 129. Operators

- Table scans
- Joins
- Aggregations
- Sorts
- Window functions
- Data redistribution

## 130. Resource Pressure

- Local spill
- Remote spill
- Concurrency
- Warehouse load
- Warehouse size

## 131. Caching

- Result reuse considered
- Warehouse cache considered
- Warehouse recently resumed

---

# Part 42 — Production Incident Runbook

## 132. Query Slowness Incident

1. Capture incident start time.
2. Identify affected application/users.
3. Capture representative query IDs.
4. Identify warehouse.
5. Determine queue time.
6. Determine execution time.
7. Determine compilation time.
8. Review warehouse load.
9. Review Query Profile.
10. Identify dominant operator.
11. Check partitions scanned.
12. Check pruning.
13. Check bytes scanned.
14. Check joins.
15. Check aggregation.
16. Check sorting.
17. Check data redistribution.
18. Check local spill.
19. Check remote spill.
20. Check concurrency.
21. Check cache effects.
22. Check external dependencies.
23. Compare with known-good executions.
24. Identify recent changes.
25. Apply targeted remediation.
26. Validate performance.
27. Monitor recurrence.
28. Document root cause.

---

# Part 43 — Root-Cause Examples

## 133. Example — Poor Pruning

Symptoms: large table, large partitions scanned, small expected result, and high bytes scanned.

Investigate filters, data distribution, clustering, and query predicates.

## 134. Example — Queueing

If execution is 8 seconds but queue time is 90 seconds, investigate concurrency, workload isolation, multi-cluster configuration, scheduling, and warehouse capacity.

## 135. Example — Remote Spill

Large joins, large intermediate results, remote spill, and long execution suggest investigation of join design, filtering, intermediate result reduction, and warehouse sizing.

## 136. Example — Result Cache Confusion

If run 1 takes 60 seconds and run 2 is near-instant, do not immediately claim performance is fixed. Investigate persisted query-result reuse.

---

# Part 44 — Operational Principles

## 137. Measure Before Changing

Capture evidence before resizing a warehouse, changing clustering, rewriting SQL, or changing workload routing.

## 138. Change One Major Variable at a Time

This makes it easier to determine what actually improved performance.

## 139. Compare Like for Like

Consider same SQL, data volume, warehouse, concurrency, cache state where practical, and parameter values.

## 140. Optimize the Largest Bottleneck

If queueing accounts for most user latency, rewriting a scan operator may not materially improve the experience. Focus on the dominant contributor.

---

## Operational SQL — read-only diagnosis

### Step 1: Inspect recent queries

For immediate investigation, use Snowsight Query History or the Information Schema table function in a database you can access. The function has a seven-day history window and applies visibility privileges and its result limit before outer filtering. This session-local example avoids retrieving sensitive SQL text:

```sql
SELECT query_id, query_tag, warehouse_name, execution_status,
       total_elapsed_time, compilation_time, execution_time,
       queued_provisioning_time, queued_repair_time,
       queued_overload_time, transaction_blocked_time,
       bytes_scanned
FROM TABLE(QUERY_PROCESSING_LAB.INFORMATION_SCHEMA.QUERY_HISTORY_BY_SESSION(
    RESULT_LIMIT => 100
))
WHERE query_tag = 'SNOWFLAKE_CH36_LAB'
ORDER BY start_time DESC;
```

Execute before lab cleanup. The Information Schema history function exposes fewer fields than Account Usage; use the operator function or Snowsight Query Profile for immediate detailed pruning and spill evidence.

### Step 2: Investigate a production query by ID

With the approved monitoring role and access to the shared SNOWFLAKE database, replace the placeholder with an actual incident query ID:

```sql
SET incident_query_id = 'REPLACE_WITH_QUERY_ID';

SELECT query_id, warehouse_name, warehouse_size, start_time,
       execution_status, total_elapsed_time, compilation_time,
       execution_time, queued_overload_time, queued_provisioning_time,
       queued_repair_time, transaction_blocked_time,
       bytes_scanned, partitions_scanned, partitions_total,
       ROUND(100.0 * partitions_scanned / NULLIF(partitions_total, 0), 2)
         AS partitions_scanned_pct,
       ROUND(100.0 * percentage_scanned_from_cache, 2) AS warehouse_cache_pct,
       bytes_spilled_to_local_storage, bytes_spilled_to_remote_storage
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE query_id = $incident_query_id
  AND start_time >= DATEADD(day, -1, CURRENT_TIMESTAMP());
```

A NULL partition ratio means no applicable nonzero denominator. For multi-table queries the ratio aggregates the partitions of all tables in the query; use individual scan operators to identify the problematic input. Adjust the time filter for the incident. Account Usage history can lag by up to 45 minutes; a missing record does not prove the query never ran. Use the recent-history surface for immediate response. Avoid collecting full SQL text, literal values or query tags containing credentials or regulated data into shared incident records.

### Step 3: Map the evidence to a response

| Dominant signal | Evidence to confirm | Targeted response |
|---|---|---|
| Compilation | High compilation time across equivalent executions | Review generated SQL and nested views; escalate persistent abnormal compilation |
| Overload queue | High queued_overload_time and warehouse contention | Isolate workload or adjust approved cluster capacity |
| Provisioning queue | High queued_provisioning_time | Review resume patterns, startup and autosuspend trade-offs |
| Repair queue | High queued_repair_time and repeated impact | Assess service status and escalate through support |
| Transaction blocking | High transaction_blocked_time | Investigate concurrent DML and transaction ownership |
| Scan/pruning | Scan bytes and partition ratio high relative to needed rows | Inspect predicates, projection, data distribution and storage optimization economics |
| Join explosion | Operator output far exceeds expected grain | Repair join cardinality and verify results |
| Spill | Substantial local/remote spill plus long operator time | Reduce intermediate data; test an approved larger warehouse or smaller batches |
| Client latency | Server duration low but application latency high | Review fetch size, network and client-side processing |

A high scanned ratio is not inherently a problem for a required full-table aggregation; a low ratio can still represent many bytes on a huge table. Operator costs differ across execution environments. Compare the same metrics from the same source.

### Acceptance gate for performance changes

Capture a representative cohort of executions and record warehouse configuration, workload concurrency, query ID, exact SQL version, data snapshot/range, cache context, elapsed and execution time, queue components, scanned bytes and spill. Validate result counts and business totals; use comparable percentile measurements when there are enough samples. Assess warehouse credits over a comparable workload window (including idle and scaling overhead), not merely elapsed time or scanned bytes. Require an agreed SLA improvement, no correctness regression and an approved cost impact before rolling out a change. If the experiment fails, restore the prior SQL or warehouse routing/configuration under change control.

**Execution status:** Static SQL and documentation review only. No Snowflake statements, warehouse resize, lab creation, data generation or cleanup were executed. Lab observations and expected counts remain to be confirmed in the live environment.

## Official Snowflake references

- [EXPLAIN](https://docs.snowflake.com/en/sql-reference/sql/explain)
- [GET_QUERY_OPERATOR_STATS](https://docs.snowflake.com/en/sql-reference/functions/get_query_operator_stats)
- [QUERY_HISTORY — Account Usage](https://docs.snowflake.com/en/sql-reference/account-usage/query_history)
- [Information Schema history functions](https://docs.snowflake.com/en/sql-reference/functions/query_history)
- [Micro-partitions and data clustering](https://docs.snowflake.com/en/user-guide/tables-clustering-micropartitions)
- [Persisted query results](https://docs.snowflake.com/en/user-guide/querying-persisted-results)
- [Warehouse cache](https://docs.snowflake.com/en/user-guide/performance-query-warehouse-cache)
- [Memory and spilling](https://docs.snowflake.com/en/user-guide/performance-query-warehouse-memory)
- [Multi-cluster warehouses](https://docs.snowflake.com/en/user-guide/warehouses-multicluster)

---

# Acceptance Criteria

The chapter is complete when you can:

- explain the Snowflake query lifecycle
- distinguish Cloud Services, compute, and storage
- explain parsing and validation
- explain query compilation and optimization
- describe execution plans and virtual warehouse execution
- explain distributed parallel processing
- explain micro-partitions and partition pruning
- identify poor pruning and filter selectivity
- explain join processing and identify join explosion
- understand aggregation, sorting, and window-function costs
- explain data redistribution and recognize data skew
- explain memory pressure, local spill, and remote spill
- distinguish queueing from execution
- understand concurrency
- distinguish scale-up from scale-out
- understand warehouse startup effects
- distinguish result cache from warehouse cache
- understand metadata-driven optimization
- recognize Cloud Services work
- investigate complex compilation
- identify external dependency latency
- break down total query time
- use Query History and capture query IDs
- understand Query Profile's purpose
- follow a production troubleshooting workflow
- avoid resize-first troubleshooting
- benchmark without misleading cache effects
- compare representative executions
- perform a query-slowness incident investigation

---

## Key Takeaways

Snowflake query performance is not simply SQL → Warehouse.

A better mental model is:

```text
SQL
 |
 v
Cloud Services
 |
 +---- Parse
 +---- Validate
 +---- Optimize
 |
 v
Queue
 |
 v
Virtual Warehouse
 |
 +---- Scan
 +---- Prune
 +---- Filter
 +---- Join
 +---- Aggregate
 +---- Sort
 +---- Redistribute
 |
 +---- Memory
 |       |
 |       v
 |   Local Spill
 |       |
 |       v
 |   Remote Spill
 |
 v
Result
```

When a query is slow, first determine whether the delay is compilation, queueing, execution, or an external dependency.

If execution is slow, determine whether the dominant problem is scan, pruning, join, aggregation, sort, redistribution, or spill.

Do not automatically resize the warehouse.

The most useful performance question is:

> Where did the time and work go?

That question leads directly into the next chapter.

The next chapter is **Chapter 37 — Query Profile Deep Dive**.
