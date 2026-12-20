# 41 — Search Optimization Service

**Review status:** Canonical editorial, technical and static SQL review; live Snowflake execution deferred.

## Learning objectives and prerequisites

Identify selective lookup candidates, choose supported search methods, distinguish search access paths from secondary indexes, estimate and monitor cost, and prove workload benefit using controlled execution evidence.

**Prerequisites:** Chapters 36–40, standard table SQL, Query Profile and RBAC. Search Optimization Service requires Enterprise Edition or higher. Verify account feature availability, supported table types and privileges before DDL. Use authorized monitoring access for production investigation and a dedicated non-production lab warehouse for fictional data. Scenario metrics are illustrative.

## Overview

Snowflake's Search Optimization Service is designed to improve the performance of selected query patterns by maintaining additional search access structures for configured tables and columns.

It is particularly useful when a query needs to locate a relatively small number of rows in a large table.

A common example is:

```sql
SELECT *
FROM claims
WHERE claim_id = 'CLAIM-EXAMPLE-1001';
```

Suppose `CLAIMS` contains billions of rows and many terabytes of data.

Without an appropriate optimization, Snowflake may need to examine a significant amount of table data to find a very small result set.

Search Optimization can provide an alternative access path for supported predicates.

The important principle is:

> Search Optimization is workload-specific. It should be enabled because measured production queries justify it—not simply because a table is large.

A practical decision flow is:

```text
Slow Query
    |
    v
Query Profile / Query History
    |
    v
Large table scan?
    |
   Yes
    |
    v
Highly selective predicate?
    |
   Yes
    |
    v
Supported search pattern?
    |
   Yes
    |
    v
Evaluate Search Optimization
    |
    v
Measure performance + cost
```

This chapter covers Search Optimization fundamentals, search access paths, selective point lookups, equality predicates, IN predicates, supported search methods, column-level configuration, Search Optimization vs clustering, caching, materialized views and warehouse resizing, cost, storage overhead, maintenance overhead, monitoring, Query Profile validation, production decision frameworks, troubleshooting, incident investigation, and hands-on validation.

---

# Part 1 — The Problem Search Optimization Solves

## 1. Large Table, Tiny Result

Consider:

```text
Table size = 25 TB
Rows       = billions
```

A production application runs:

```sql
SELECT
    claim_id,
    patient_id,
    provider_id,
    service_date,
    status
FROM claims
WHERE claim_id = 'CLAIM-EXAMPLE-1001';
```

Expected result:

```text
1 row
```

But without an efficient access path, a large amount of table data may still need consideration.

## 2. Selectivity

This is a highly selective query.

```text
Billions of rows
      |
      v
Predicate
      |
      v
1 matching row
```

This is fundamentally different from an analytical query intentionally processing billions of rows.

---

# Part 2 — Search Optimization Concept

## 3. Additional Search Access Structures

Search Optimization maintains a search access path mapping potentially matching values to the micro-partitions containing them. This allows Snowflake to avoid scanning irrelevant partitions for eligible predicates. It still reads the base table; it is not a warehouse cache or uniqueness constraint.

```text
Large Table
     |
     +------------------+
     |                  |
     v                  v
Micro-partitions    Search Access Path
     |                  |
     +--------+---------+
              |
              v
            Query
```

The optimizer can determine whether the search access path is useful for a particular query.

## 4. You Do Not Manually Choose an Index

Search Optimization should not be treated exactly like a traditional row-store B-tree index. The optimizer selects the access path based on expected cost and selectivity, rather than an application forcing an index.

### Current distinction: search optimization indexes and secondary indexes

Snowflake documents generally available secondary indexes on standard tables (October 26, 2026). These are maintained and billed under Search Optimization Service; they are separate from the search access path configured with ADD SEARCH OPTIMIZATION and distinct from hybrid-table indexes.

| Feature | Typical use | Base-table access |
|---|---|---|
| Search optimization index | Supported selective equality, text, semi-structured and geospatial predicates | Prunes potentially irrelevant micro-partitions |
| Secondary index on standard table | Selective equality/range and eligible deterministic expressions | Can serve covered results directly from key and included expressions |
| Clustering key | Organizes base-table data for range/equality pruning | Reads the organized base table |

Secondary-index keys have an order; optional included expressions can cover a query. The optimizer chooses at most one secondary index per table scan and might decide against using any. Independently evaluate benefit and cost instead of enabling overlapping mechanisms. This lab explores the traditional search access path, not secondary-index creation.

You configure Search Optimization on a table or supported columns/search methods.

Snowflake's optimizer determines whether the maintained access path is useful.

---

# Part 3 — Search Optimization Is Not a Primary Key Index

## 5. Primary Keys

A Snowflake primary-key declaration should not automatically be interpreted as a traditional row-store index.

```sql
CREATE TABLE claims (
    claim_id STRING PRIMARY KEY,
    service_date DATE,
    amount NUMBER(12,2)
);
```

on a standard table does not mean Snowflake created a traditional B-tree index for `claim_id`. Standard table primary and unique keys generally are not enforced; hybrid tables enforce primary keys and have a different index architecture.

## 6. Why This Matters

Teams migrating from PostgreSQL, Oracle, SQL Server, or MySQL may incorrectly assume:

```text
PRIMARY KEY
    =
Indexed lookup
```

Do not carry that assumption into Snowflake performance design.

---

# Part 4 — Strong Search Optimization Candidates

## 7. Point Lookup

```sql
SELECT *
FROM claims
WHERE claim_id = 'CLAIM-EXAMPLE-1001';
```

If `CLAIM_ID` is highly selective and the table is very large, this can be a strong candidate.

## 8. Highly Selective Business Identifier

Examples:

```text
CLAIM_ID
ORDER_ID
TRANSACTION_ID
EVENT_ID
MEMBER_ID
REQUEST_ID
TRACE_ID
```

These are candidate columns only when production workloads actually search them selectively.

---

# Part 5 — Equality Predicates

## 9. Common Pattern

A common candidate pattern is:

```sql
WHERE order_id = 'ORDER-EXAMPLE-5001'
```

or:

```sql
WHERE customer_id = 10001
```

The expected benefit is greatest when the predicate eliminates most of the table.

---

# Part 6 — IN Predicates

## 10. Multiple Lookup Values

Applications may issue:

```sql
SELECT *
FROM claims
WHERE claim_id IN (
    'CLAIM-EXAMPLE-1001',
    'CLAIM-EXAMPLE-1002',
    'CLAIM-EXAMPLE-1003'
);
```

Search Optimization may help supported selective search patterns such as these.

Equality and IN are documented lookup candidates with EQUALITY configured for supported datatypes. Large IN lists may be nonselective; the optimizer can choose an ordinary scan.

---

# Part 7 — Selectivity Matters

## 11. Highly Selective

Suppose:

```text
Table rows     = 5,000,000,000
Matching rows  = 1
```

This is highly selective.

## 12. Low Selectivity

Suppose:

```text
Table rows     = 5,000,000,000
STATUS='ACTIVE'
Matching rows  = 3,500,000,000
```

Even if the predicate is supported syntactically, it is unlikely to behave like a selective point lookup.

## 13. Core Principle

Search Optimization is most compelling when:

```text
Large search space
       +
Small result set
       +
Repeated important workload
```

---

# Part 8 — Search Optimization Configuration

## 14. Table-Level Concept

A Search Optimization configuration is associated with a table.

Snowflake supports configuration that can target appropriate search methods and columns.

To add or remove table-level Search Optimization, use an approved role with OWNERSHIP on the table and ADD SEARCH OPTIMIZATION on the containing schema plus parent access. Applications need ordinary SELECT and parent access to benefit. Standard and transient tables and other documented types are supported; external, hybrid and temporary tables are not supported by this service. Verify target account availability.

## 15. Broad Configuration

Conceptually, Search Optimization can be enabled on a table.

A common form historically used is:

```sql
ALTER TABLE database.schema.table_name
ADD SEARCH OPTIMIZATION;
```

Without ON, this enables equality optimization for supported scalar columns, excluding semi-structured and GEOGRAPHY types. A broad configuration can be expensive. Repeated ADD ... ON statements add to existing configuration, not replace it. Prefer a targeted method.

---

# Part 9 — Column-Level Optimization

## 16. Prefer Targeted Design

Do not automatically optimize every column.

If the important workload is:

```sql
WHERE claim_id = ?
```

then investigate a targeted Search Optimization design for `CLAIM_ID`.

## 17. Why Targeting Matters

Broader Search Optimization can increase storage, maintenance, cost, and operational footprint.

Optimize what the workload actually needs.

---

# Part 10 — Search Methods

## 18. Search Optimization Can Support Different Access Patterns

Current Snowflake Search Optimization supports multiple search methods and predicate categories.

The exact supported methods evolve over time.

Examples can include search behavior for:

```text
Equality
Substring/string search
Geospatial predicates
Selected semi-structured patterns
```

Do not assume every predicate is supported.

Verify the current Search Optimization documentation.

---

# Part 11 — Equality Search

## 19. Equality-Oriented Access

A common design pattern is optimizing highly selective equality predicates.

Conceptually:

```text
EQUALITY(CLAIM_ID)
```

Targeted configuration for an approved standard table:

```sql
-- Illustrative billable DDL; do not run against production without approval.
ALTER TABLE database.schema.claims
ADD SEARCH OPTIMIZATION ON EQUALITY(claim_id);
```

Verify existing configuration, account eligibility, and the cost estimate before enabling it.

---

# Part 12 — Multiple Columns

## 20. Different Lookup Patterns

Suppose an application frequently searches by:

```text
CLAIM_ID
MEMBER_ID
PROVIDER_ID
```

Do not immediately optimize all three.

Measure each workload.

## 21. Candidate Matrix

| Column | Query Frequency | Selectivity | Current Latency | Business Importance |
|---|---:|---:|---:|---|
| CLAIM_ID | High | Very high | High | Critical |
| MEMBER_ID | High | Medium | Medium | High |
| PROVIDER_ID | Low | Low | Low | Medium |

`CLAIM_ID` may be the strongest initial candidate.

---

# Part 13 — Search Optimization vs Micro-Partition Pruning

## 22. Pruning

Micro-partition pruning works by eliminating partitions that cannot contain relevant values.

```text
100,000 partitions
       |
       v
Metadata pruning
       |
       v
2,000 partitions scanned
```

## 23. Search Optimization

Search Optimization can provide more direct access for supported highly selective predicates.

```text
Huge table
   |
   v
Search access path
   |
   v
Small matching data set
```

---

# Part 14 — Search Optimization vs Clustering

## 24. Clustering

Clustering is often valuable when queries repeatedly filter large tables using range-oriented or predictable predicates.

```sql
WHERE service_date >= '2026-10-01'
  AND service_date <  '2026-10-08'
```

## 25. Search Optimization

Search Optimization is often more compelling for highly selective lookup patterns such as:

```sql
WHERE claim_id = 'CLAIM-EXAMPLE-1001'
```

## 26. Decision Pattern

```text
Range scan / pruning problem
        |
        v
Evaluate clustering

Highly selective lookup
        |
        v
Evaluate Search Optimization
```

This is a decision aid, not an absolute rule.

---

# Part 15 — Search Optimization vs Warehouse Resizing

## 27. Bigger Compute Is Not Always the Right Fix

Suppose a query scans several terabytes to return one row.

Changing a MEDIUM warehouse to an XLARGE warehouse may make the scan faster.

But it does not necessarily eliminate the unnecessary work.

## 28. Better Question

Ask:

> Why are we scanning so much data to find one row?

If the workload is a supported highly selective lookup, Search Optimization may be a more appropriate candidate.

---

# Part 16 — Search Optimization vs Cache

## 29. Cache Helps Repeated Access

Warehouse cache can make repeated access faster.

But when a warehouse suspends, local cache benefit may be lost.

## 30. Search Optimization Is a Different Mechanism

Search Optimization is maintained as part of the table's optimization structures.

Do not use warm-cache performance as evidence that Search Optimization is unnecessary.

Compare controlled workloads.

---

# Part 17 — Search Optimization vs Persisted Results

## 31. Persisted Result Reuse

An identical eligible query may reuse a previous result.

That can make a repeated point lookup appear nearly instantaneous.

## 32. Application Reality

Applications often search different identifiers:

```text
claim_id = A
claim_id = B
claim_id = C
```

Each request is different.

Persisted query-result reuse may therefore not solve the underlying lookup problem.

---

# Part 18 — Search Optimization vs Materialized Views

## 33. Materialized View

A materialized view maintains precomputed query results for supported query patterns.

## 34. Search Optimization

Search Optimization maintains access information intended to accelerate supported search predicates.

These solve different problems.

---

# Part 19 — Search Optimization vs Dynamic Tables

## 35. Dynamic Tables

Dynamic tables declaratively maintain transformed datasets.

They are not substitutes for Search Optimization.

---

# Part 20 — Search Optimization Cost Model

## 36. Search Optimization Is Not Free

Search Optimization can introduce:

```text
Storage cost
Maintenance cost
Serverless compute consumption
```

There is an initial build cost plus recurring update/maintenance and access-path storage costs. Costs vary with distinct values, configured columns, methods, and DML volume. Maintenance uses Snowflake-managed resources; warehouse resource monitors cannot cap this spend. Monitor applicable budget alerts and define an authorized stop procedure. Use SYSTEM$ESTIMATE_SEARCH_OPTIMIZATION_COSTS for the exact candidate; its sampling-based estimate may differ materially from incurred cost.

## 37. Production Equation

```text
Recurring query cost savings
       -
Search Optimization maintenance and storage cost
       =
Net recurring savings

Assess one-time build cost and SLA/business benefit separately.
```

---

# Part 21 — Storage Overhead

## 38. Additional Structures Require Storage

Search access paths require additional storage.

The amount depends on factors such as table size, configured columns, data distribution, search methods, and data changes.

## 39. Do Not Assume a Fixed Percentage

Avoid rules such as:

> Search Optimization always adds X% storage.

Measure the actual table and configuration.

---

# Part 22 — Maintenance Cost

## 40. Data Changes Require Maintenance

When table data changes, Search Optimization structures may require maintenance.

Examples include:

```text
COPY
Snowpipe
Snowpipe Streaming
INSERT
MERGE
UPDATE
DELETE
```

## 41. High-Churn Tables

A high-ingestion or high-DML table can have different Search Optimization economics than a relatively static lookup table.

---

# Part 23 — Initial Build

## 42. Enabling Search Optimization Is Not Instantaneous

On a large existing table, Snowflake may need time and resources to build the required search access structures.

Do not assume:

```text
ALTER TABLE ...
ADD SEARCH OPTIMIZATION
```

means optimization is immediately complete.

## 43. Change Planning

For large production tables, plan initial build, maintenance, cost monitoring, performance validation, and rollback/reversal.

---

# Part 24 — Monitoring Build Progress

## 44. Search Optimization Status

Snowflake exposes metadata that can help evaluate Search Optimization configuration and progress.

Use SHOW TABLES fields SEARCH_OPTIMIZATION, SEARCH_OPTIMIZATION_PROGRESS and SEARCH_OPTIMIZATION_BYTES. DESCRIBE SEARCH OPTIMIZATION ON table lists expression ID, method, target, datatype and active flag. Wait for complete progress before benchmarking; enabled is not equivalent to ready.

---

# Part 25 — Search Optimization History

## 45. Account Monitoring

Snowflake exposes account-level usage information related to Search Optimization.

This can help answer:

```text
Which tables consume Search Optimization resources?
How much?
Is consumption increasing?
```

Use SNOWFLAKE.ACCOUNT_USAGE.SEARCH_OPTIMIZATION_HISTORY. The 2026 behavior-change bundle introduced INDEX_ID, INDEX_NAME, INDEX_TYPE, BASE_TABLE_ID and BASE_TABLE_NAME replacing TABLE_ID and TABLE_NAME. Check which schema the target account exposes. On the newer schema identify the specific index and base table, and distinguish search optimization indexes from secondary indexes. Billing data may lag three hours.

---

# Part 26 — Query Profile Validation

## 46. Never Assume It Is Being Used

After enabling Search Optimization, validate actual production queries. In Snowsight Query History, select a query and inspect Query Profile for the Search Optimization Access node. GET_QUERY_OPERATOR_STATS exposes search_optimization partition metrics when available. A missing metric is not proof of failure: check readiness, predicate configuration and profile availability.

Do not assume:

```text
Feature enabled
      =
Every query uses it
```

## 47. Why the Optimizer May Not Use It

Possible reasons include:

```text
Predicate is not selective
Unsupported predicate
Search method not configured
Different expression
Data type mismatch
Optimizer determines normal scan is cheaper
Optimization structure not fully available
```

Validate with current Query Profile behavior.

---

# Part 27 — Query History Validation

## 48. Before/After Query IDs

Capture:

```text
Before query ID
After query ID
```

Compare equivalent executions.

## 49. Metrics

Record:

```text
Execution time
Bytes scanned
Partitions scanned
Warehouse
Warehouse size
Rows returned
Cache behavior
```

---

# Part 28 — Control Cached Results

## 50. Benchmark Correctly

During controlled testing:

```sql
ALTER SESSION SET USE_CACHED_RESULT = FALSE;
```

can help prevent persisted query-result reuse from invalidating the comparison.

## 51. Remember Chapter 40

This does not disable warehouse-local cache.

Account for warehouse state when designing the benchmark.

---

# Part 29 — Strong Before/After Test

## 52. Before

```text
Query ID:
Warehouse:
Warehouse size:
Execution:
Bytes scanned:
Partitions scanned:
Rows returned:
```

## 53. After

Record exactly the same metrics.

## 54. Cost

Also record:

```text
Search Optimization storage
Search Optimization maintenance credits
Query compute change
```

---

# Part 30 — Example: Claims Lookup

## 55. Workload

```text
PD_CLAIMS
Size = 25 TB
Rows = billions
```

Query:

```sql
SELECT
    claim_id,
    member_id,
    provider_id,
    service_date,
    status
FROM pd_claims
WHERE claim_id = 'CLAIM-EXAMPLE-1001';
```

## 56. Baseline

Suppose:

```text
Execution       = 18 sec
Bytes scanned   = 9 TB
Rows returned   = 1
```

This is a strong investigation candidate.

## 57. Next Step

Validate whether `CLAIM_ID` equality is a supported Search Optimization pattern in the current Snowflake release and whether the workload frequency/business importance justifies the cost.

---

# Part 31 — Example: Low-Selectivity Status

## 58. Query

```sql
SELECT COUNT(*)
FROM claims
WHERE status = 'ACTIVE';
```

Suppose ACTIVE represents 70% of the table.

## 59. Interpretation

This is not a highly selective lookup.

Do not assume Search Optimization will provide the same benefit as for a unique claim ID.

---

# Part 32 — Example: Date Range

## 60. Query

```sql
SELECT SUM(amount)
FROM claims
WHERE service_date >= '2026-10-01'
  AND service_date <  '2026-10-08';
```

## 61. Investigation

Start with micro-partition pruning, natural clustering, and explicit clustering if justified rather than automatically choosing Search Optimization.

---

# Part 33 — Example: Multi-Tenant Application

## 62. Query

```sql
SELECT *
FROM application_events
WHERE tenant_id = 1001
  AND request_id = 'REQ-EXAMPLE-5001';
```

If `REQUEST_ID` is highly selective within a massive event table, this can be worth investigating.

---

# Part 34 — Semi-Structured Data

## 63. VARIANT Workloads

Applications may search attributes stored inside semi-structured data.

```sql
SELECT *
FROM events
WHERE payload:request_id::STRING = 'REQ-EXAMPLE-5001';
```

For supported semi-structured equality and substring patterns, explicitly configure a field path:

```sql
-- Illustrative billable DDL; PAYLOAD is assumed to be VARIANT.
ALTER TABLE events ADD SEARCH OPTIMIZATION
ON EQUALITY(payload:request_id);
```

The path, case, cast and constant type must match supported semantics. A whole-table ADD without ON does not enable semi-structured data. Distinguish missing fields, JSON null and SQL NULL.

---

# Part 35 — String Search

## 64. Search Patterns

Some workloads search text using patterns rather than simple equality.

Search Optimization supports selected string-search capabilities in current Snowflake releases.

Eligible LIKE/ILIKE and supported regular expressions may benefit from ON SUBSTRING, typically using a searchable literal of at least five characters:

```sql
-- Illustrative billable DDL.
ALTER TABLE events ADD SEARCH OPTIMIZATION ON SUBSTRING(message);
SELECT event_id FROM events WHERE message LIKE '%TIMEOUT%';
```

'%ERR%' lacks a long enough literal for the documented substring access path. FULL_TEXT with SEARCH and appropriate analyzer configuration is a separate method.

---

# Part 36 — Geospatial Search

## 65. Geospatial Workloads

Search Optimization can support selected geospatial predicates.

This can be valuable for location-oriented analytical workloads where supported.

Use GEO for supported GEOGRAPHY columns, not GEOMETRY. For ST_DWITHIN, supply a GEOGRAPHY column, constant geography and nonnegative constant distance in meters:

```sql
-- Illustrative billable DDL.
ALTER TABLE locations ADD SEARCH OPTIMIZATION ON GEO(location);
SELECT location_id FROM locations
WHERE ST_DWITHIN(location, ST_MAKEPOINT(0, 0), 1000);
```

Verify selectivity and supported function arguments.

---

# Part 37 — Search Optimization and Data Type

## 66. Data Type Matters

Optimization behavior can depend on the data type and configured search method.

Do not configure Search Optimization based only on column name.

---

# Part 38 — Search Optimization and Expressions

## 67. Query Expression Matters

Suppose Search Optimization is designed around `CLAIM_ID` but the application queries:

```sql
WHERE UPPER(claim_id) = 'CLAIM-EXAMPLE-1001'
```

Do not assume the same access path will automatically apply.

Validate supported expressions and Query Profile evidence.

---

# Part 39 — Application Query Consistency

## 68. Query Patterns Matter

Applications should avoid unnecessary transformations of lookup columns when those transformations interfere with efficient access.

---

# Part 40 — Data Type Mismatch

## 69. Example

Column:

```text
CUSTOMER_ID NUMBER
```

Application behavior introduces unnecessary conversion.

Type conversions can change optimization behavior.

Casts on constants may be eligible; casting the table column often prevents the conventional search access path from applying, with documented exceptions for fixed-point-to-string and semi-structured casts. Keep predicates type-consistent and preserve invalid-value and NULL semantics.

---

# Part 41 — Search Optimization and Joins

## 70. Join Workloads

Search Optimization capabilities can apply to selected join scenarios in current Snowflake functionality.

Do not assume all joins are accelerated.

For supported equality joins, target the join column on the probe side (typically the larger fact table) when the build side has few distinct lookup values after filtering. The optimizer can choose a regular scan when that set is large. Textual left/right join order does not prove actual build/probe roles.

```sql
-- Illustrative billable DDL only.
ALTER TABLE sales ADD SEARCH OPTIMIZATION ON EQUALITY(product_id);
SELECT s.sale_id, s.amount
FROM sales s JOIN products p ON s.product_id = p.product_id
WHERE p.category = 'SPECIALTY';
```

Confirm the selected dimension keys are few, inspect the profile, and validate the join grain. This does not repair a many-to-many join.

---

# Part 42 — Query Frequency

## 71. One Slow Query Is Not Enough

Suppose:

```text
Query frequency = once/month
Runtime         = 30 sec
```

Search Optimization maintenance may not be justified.

## 72. High-Frequency Workload

Suppose:

```text
Query frequency = 5 million/day
Runtime         = 2 sec
SLA             = 500 ms
```

Even a relatively small per-query improvement can have substantial business value.

---

# Part 43 — Business Criticality

## 73. Cost Is Not the Only Metric

A lookup used during customer login, clinical workflow, payment authorization, fraud detection, or operational incident response may justify optimization even if direct compute savings alone do not.

---

# Part 44 — Candidate Scoring

## 74. Example Scorecard

| Factor | Low | Medium | High |
|---|---|---|---|
| Table size | | | |
| Query frequency | | | |
| Predicate selectivity | | | |
| Current scan cost | | | |
| SLA impact | | | |
| Business criticality | | | |
| Maintenance cost | | | |

Use this to prioritize candidate workloads.

---

# Part 45 — Production Decision Framework

## 75. Question 1

Is the table large enough that lookup cost matters?

If no, do not optimize yet.

## 76. Question 2

Is the query highly selective?

If no, investigate another optimization.

## 77. Question 3

Is the predicate/search method supported?

If no, Search Optimization is not the current solution.

## 78. Question 4

Is the workload frequent or business-critical?

If no, cost may not be justified.

## 79. Question 5

Does controlled testing demonstrate meaningful improvement?

If no, do not deploy broadly.

## 80. Question 6

Does benefit justify maintenance and storage cost?

If no, remove or redesign.

---

# Part 46 — Production Change Process

## 81. Before Enabling

Capture:

```text
Table
Table size
Row count
Data growth rate
DML rate

Query pattern
Query frequency
Query IDs

Predicate
Selectivity

Execution time
Bytes scanned
Partitions scanned

Warehouse
Warehouse size

Business SLA
```

## 82. Configuration Design

Document:

```text
Search method
Target columns
Expected benefit
Expected maintenance
Expected storage
Owner
Rollback plan
```

## 83. After Enabling

Capture:

```text
Build status
Search Optimization cost
Storage impact
Query latency
Bytes scanned
Query compute
```

---

# Part 47 — Common Mistakes

## 84. Enable It on Every Large Table

Wrong.

Large table size alone is insufficient.

## 85. Optimize Every Column

Wrong.

Target real workload patterns.

## 86. Ignore Selectivity

Wrong.

A predicate matching most of the table is very different from a unique lookup.

## 87. Ignore Cost

Wrong.

Search Optimization consumes resources.

## 88. Resize Warehouse Instead

Potentially wrong.

A bigger warehouse may simply scan unnecessary data faster.

## 89. Assume Feature Enabled Means Query Uses It

Wrong.

Validate actual query behavior.

## 90. Benchmark Using Cached Results

Wrong.

Persisted query-result reuse can completely invalidate the comparison.

---

# Part 48 — Troubleshooting: No Performance Improvement

## 91. Symptom

Search Optimization is enabled but the query remains slow.

## 92. Investigate

Check:

```text
Is the predicate supported?
Is the correct column configured?
Is the predicate selective?
Is the search structure available?
Did the SQL expression change?
Are data types aligned?
Is Query Profile showing a different bottleneck?
Is queueing actually the problem?
Is a join or sort dominating?
```

---

# Part 49 — Troubleshooting: High Cost

## 93. Symptom

Search Optimization consumption increases significantly.

## 94. Investigate

Check:

```text
Which table?
Which search methods?
Which columns?
Table growth?
Ingestion growth?
MERGE growth?
UPDATE/DELETE growth?
Recent backfill?
Workload still active?
Queries still benefiting?
```

---

# Part 50 — Troubleshooting: Build Taking Time

## 95. Symptom

Search Optimization was enabled on a very large table but expected performance benefit is not yet visible.

## 96. Investigation

Determine whether the optimization structures are still being built or maintained.

Do not declare failure until build state is understood.

---

# Part 51 — Troubleshooting: Query Changed

## 97. Scenario

Original application query:

```sql
WHERE claim_id = ?
```

New release:

```sql
WHERE UPPER(claim_id) = ?
```

Performance regresses.

## 98. Investigation

Compare Query Profile and determine whether the new expression still qualifies for the configured optimization.

---

# Part 52 — Production Incident Runbook

## 99. Lookup Performance Incident

1. Capture slow query ID.
2. Capture historical fast query ID.
3. Confirm table.
4. Confirm query predicate.
5. Confirm rows returned.
6. Measure selectivity.
7. Compare SQL expressions.
8. Compare data types.
9. Compare warehouse.
10. Compare warehouse size.
11. Check queueing.
12. Compare bytes scanned.
13. Compare partitions scanned.
14. Review Query Profile.
15. Check Search Optimization configuration.
16. Check optimization build/status.
17. Check recent table growth.
18. Check ingestion/DML changes.
19. Check recent application deployment.
20. Check cache differences.
21. Determine whether Search Optimization is actually causal.
22. Apply controlled remediation.
23. Validate before/after query IDs.
24. Review cost.
25. Document root cause.

---

# Part 53 — Evidence Template

## 100. Search Optimization Investigation

```text
Table:

Table size:
Row count:
Daily growth:

Query:
Query ID:

Predicate:
Rows returned:
Estimated selectivity:

Warehouse:
Warehouse size:

Execution time:
Bytes scanned:
Partitions scanned:

Search Optimization enabled:
Search method:
Columns:

Optimization status:

Recent DML:
Recent backfill:

Search Optimization cost:
Storage overhead:

Observed problem:

Root cause:

Recommended action:

Measured improvement:

Cost impact:
```

---

# Part 54 — Hands-On Lab

## 101. Lab Objective

Compare a selective lookup before and after Search Optimization.

Use an approved non-production account and dedicated budget-controlled warehouse. Search Optimization enablement is optional and separately billable. Confirm edition, permissions, cost estimate, monitoring owner and stop condition.

In a new disposable session:

```sql
SELECT CURRENT_ACCOUNT_NAME(), CURRENT_ROLE(), CURRENT_WAREHOUSE();
SHOW DATABASES LIKE 'SEARCH_OPTIMIZATION_LAB';
SHOW PARAMETERS LIKE 'USE_CACHED_RESULT' IN SESSION;
ALTER SESSION SET STATEMENT_TIMEOUT_IN_SECONDS = 300;
ALTER SESSION SET USE_CACHED_RESULT = FALSE;
ALTER SESSION SET QUERY_TAG = 'SNOWFLAKE_CH41_LAB';
```

Stop if the lab database name already exists. Warehouse monitors and statement timeouts do not cap serverless maintenance.

## 102. Create Database

```sql
CREATE DATABASE search_optimization_lab;
```

## 103. Create Schema

```sql
CREATE SCHEMA search_optimization_lab.demo;
```

## 104. Create Table

```sql
CREATE TABLE
search_optimization_lab.demo.events (
    event_id NUMBER,
    request_id STRING,
    customer_id NUMBER,
    event_date DATE,
    event_type STRING,
    amount NUMBER(12,2)
);
```

## 105. Generate Synthetic Data

```sql
INSERT INTO search_optimization_lab.demo.events
SELECT
    row_num,
    'REQ-' || LPAD(row_num::STRING, 12, '0'),
    MOD(row_num, 100000),
    DATEADD(day, -MOD(row_num, 365), DATE '2026-10-01'),
    CASE MOD(row_num, 4)
        WHEN 0 THEN 'CREATE'
        WHEN 1 THEN 'UPDATE'
        WHEN 2 THEN 'READ'
        ELSE 'DELETE'
    END,
    MOD(row_num, 100000) / 100.0
FROM (
    SELECT ROW_NUMBER() OVER (ORDER BY SEQ4()) - 1 AS row_num
    FROM TABLE(GENERATOR(ROWCOUNT => 2000000))
)
ORDER BY HASH(row_num);
```

All data is synthetic. The same gap-free `row_num` is used for `EVENT_ID` and `REQUEST_ID`, so the example request IDs are guaranteed to exist. The two-million-row hash-ordered load aims to distribute IDs across micro-partitions. Actual placement is controlled by Snowflake and not guaranteed. The load and sort consume credits. At smaller scales choose IDs inside the generated range; if baseline pruning is already good, document it rather than manufacturing an improvement.

## 106. Disable Persisted Result Reuse

Record the original session setting before changing it:

```sql
SHOW PARAMETERS LIKE 'USE_CACHED_RESULT' IN SESSION;
```

```sql
ALTER SESSION SET USE_CACHED_RESULT = FALSE;
```

## 107. Baseline Lookup

Choose an existing synthetic `REQUEST_ID`.

```sql
SELECT event_id, request_id, customer_id, event_date, event_type, amount
FROM search_optimization_lab.demo.events
WHERE request_id = 'REQ-000000500000';
```

Capture query ID, execution time, bytes scanned, partitions scanned, and rows returned. Expect one matching row with EVENT_ID 500000. Save the selected values and run tests 114–116 as baseline workloads before enabling the feature.

## 108. Repeat Baseline

Run several controlled baseline executions.

Do not rely on one measurement.

## 109. Inspect Query Profile

Determine whether the workload performs substantial scanning relative to the one-row result.

## 110. Evaluate Search Optimization Configuration

First estimate the candidate using the authorized role:

```sql
SELECT SYSTEM$ESTIMATE_SEARCH_OPTIMIZATION_COSTS(
    'SEARCH_OPTIMIZATION_LAB.DEMO.EVENTS',
    'EQUALITY(REQUEST_ID)'
);
```

Review build, storage and maintenance estimates and units; estimates are best-effort and can differ substantially from actual charges. The following optional billable DDL requires documented approval, feature eligibility, permissions and budget:

```sql
ALTER TABLE search_optimization_lab.demo.events
ADD SEARCH OPTIMIZATION ON EQUALITY(request_id);
```

Search Optimization maintenance and storage are billable. Allow time for the search access path to build; enabling the feature does not guarantee an immediate speedup or that every query will use it.

## 111. Wait for Build Readiness

Inspect status and configuration:

```sql
SHOW TABLES LIKE 'EVENTS' IN SCHEMA SEARCH_OPTIMIZATION_LAB.DEMO;
DESCRIBE SEARCH OPTIMIZATION ON search_optimization_lab.demo.events;
```

Wait until SHOW TABLES reports full progress and the configured target is active. Do not poll in a tight loop. If budget/time limits are approached, stop under the approved removal procedure. If enablement was skipped, record post-change tests as not run.

## 112. Re-Run Lookup

Execute the same lookup under comparable conditions, only after the optional build is ready. Capture a new query ID and verify the returned row matches the baseline. If enablement was skipped, mark the post-change test pending.

## 113. Compare

| Metric | Before | After |
|---|---:|---:|
| Execution time | | |
| Bytes scanned | | |
| Partitions scanned | | |
| Rows returned | | |
| Query compute | | |

## 114. Test Different Request IDs

Do not test only the same literal repeatedly.

```sql
SELECT *
FROM search_optimization_lab.demo.events
WHERE request_id = 'REQ-000000700000';
```

Expect one row with EVENT_ID 700000. Repeat a representative set of distinct request IDs with persisted results disabled before and after; do not compare only a warm literal.

## 115. Low-Selectivity Test

```sql
SELECT COUNT(*)
FROM search_optimization_lab.demo.events
WHERE event_type = 'READ';
```

Expect 500,000 matching source rows at the default size; the aggregate returns one row. EVENT_TYPE was not configured, so do not expect EQUALITY(REQUEST_ID) to accelerate it.

## 116. Date-Range Test

```sql
SELECT SUM(amount)
FROM search_optimization_lab.demo.events
WHERE event_date >= DATE '2026-09-02'
  AND event_date < DATE '2026-10-02';
```

Observe that a range-oriented analytical workload has different characteristics from a unique lookup.

## 117. Restore Session

Complete all operational diagnostics below before restoring settings. In the disposable session, unset diagnostic overrides:

```sql
ALTER SESSION UNSET USE_CACHED_RESULT;
ALTER SESSION UNSET STATEMENT_TIMEOUT_IN_SECONDS;
ALTER SESSION UNSET QUERY_TAG;
```

If the original session had explicit overrides, restore those exact values instead. Close the disposable session afterward.

## 118. Cleanup

Complete all diagnostics below, preserve query IDs, config, table identity and available usage evidence. If optimization was enabled, remove the lab-only configuration under the approved stop procedure. Verify exclusive lab ownership and no external dependencies:

```sql
-- Destructive: only for the database created by this lab.
DROP DATABASE search_optimization_lab;
```

---

# Part 55 — Lab Results Template

## 119. Results

| Test | Query ID | Runtime | Bytes Scanned | Partitions Scanned | Rows |
|---|---|---:|---:|---:|---:|
| Selective lookup before | | | | | |
| Selective lookup after | | | | | |
| Different selective ID | | | | | |
| Low-selectivity predicate | | | | | |
| Date range | | | | | |

---

# Part 56 — Production Monitoring Checklist

## 120. Workload

- Query frequency
- Query latency
- Query IDs
- Predicate patterns
- Selectivity
- Rows returned
- SLA

## 121. Table

- Table size
- Row growth
- Ingestion rate
- MERGE rate
- UPDATE/DELETE activity
- Backfills

## 122. Search Optimization

- Enabled tables
- Search methods
- Target columns
- Build/status
- Maintenance consumption
- Storage impact

## 123. Performance

- Bytes scanned
- Partitions scanned
- Execution time
- Query compute
- Query Profile

## 124. FinOps

- Search Optimization credits
- Storage cost
- Query compute savings
- SLA value
- Net operational value

---

# Part 57 — Periodic Review

## 125. Optimization Can Become Stale

Applications change.

A column optimized today may no longer be queried six months later.

## 126. Review Questions

Ask periodically:

```text
Are these lookup queries still running?
Are they still business-critical?
Are the same columns used?
Is Search Optimization still improving them?
What does maintenance cost now?
```

## 127. Remove Unnecessary Optimization

Record existing configuration and approval before removal. For the lab's specific method:

```sql
-- Only if this exact lab configuration was enabled.
ALTER TABLE search_optimization_lab.demo.events
DROP SEARCH OPTIMIZATION ON EQUALITY(request_id);
```

For approved full removal, ALTER TABLE ... DROP SEARCH OPTIMIZATION removes the table-level property; targeted ON removal avoids disturbing other methods. Re-enabling can incur a new initial build cost; removal does not refund accrued charges. Separate secondary indexes have their own lifecycle commands.

Do not pay indefinitely for unused optimization.

---

# Part 58 — Change Management

## 128. Treat It as a Production Change

Document:

```text
Reason
Table
Search method
Columns
Baseline query IDs
Baseline performance
Expected improvement
Expected cost
Build monitoring
Validation queries
Rollback/reversal plan
Owner
```

---

# Part 59 — DBRE/SRE Decision Example

## 129. Weak Recommendation

> The table is 30 TB. Enable Search Optimization.

This lacks evidence.

## 130. Strong Recommendation

> The customer-facing claim lookup executes approximately 1.8 million times per day and returns one row by `CLAIM_ID`. Representative executions scan a large portion of the 30-TB table and have a P95 latency above the application SLA. We should test equality-oriented Search Optimization for `CLAIM_ID`, compare controlled before/after query IDs, and measure Search Optimization maintenance/storage cost against latency and query-compute savings before production rollout.

This is evidence-driven.

---

# Part 60 — Optimization Selection Framework

## 131. Poor Date-Range Pruning

Consider natural clustering, clustering key, and Automatic Clustering.

## 132. Highly Selective Lookup

Consider Search Optimization.

## 133. Repeated Identical Query

Investigate persisted result reuse.

## 134. Repeated Access to Same Data

Investigate warehouse cache.

## 135. Heavy Repeated Aggregation

Depending on the workload, evaluate materialized views, dynamic tables, or pre-aggregation architecture.

## 136. Concurrency Problem

Evaluate multi-cluster warehouse and workload isolation.

## 137. Compute-Bound Single Query

Evaluate warehouse sizing, Query Acceleration Service, and query design.

The important lesson is:

> Choose the optimization that matches the bottleneck.

---

## Operational SQL — configuration, benefit and cost

### 1. Inspect readiness and storage (read-only)

Run the following against the lab table before cleanup, or substitute an authorized qualified table/schema:

```sql
SHOW TABLES LIKE 'EVENTS' IN SCHEMA SEARCH_OPTIMIZATION_LAB.DEMO;

SELECT "name", "search_optimization",
       "search_optimization_progress", "search_optimization_bytes"
FROM TABLE(RESULT_SCAN(LAST_QUERY_ID()));

DESCRIBE SEARCH OPTIMIZATION ON search_optimization_lab.demo.events;
```

Run RESULT_SCAN immediately after SHOW in the same session. SHOW output identifiers are lowercase; double-quote the column names. If the optimization has not been configured, DESCRIBE may not produce a configuration; do not infer readiness from a missing row. Progress and bytes are not billing estimates. Check actual configuration, target, build state and access permissions.

### 2. Inspect query operator evidence

Replace the placeholder with a completed query ID:

```sql
SET target_query_id = 'REPLACE_WITH_QUERY_ID';

SELECT step_id, operator_id, operator_type,
       operator_statistics:io:bytes_scanned::NUMBER AS bytes_scanned,
       operator_statistics:pruning:partitions_scanned::NUMBER AS partitions_scanned,
       operator_statistics:pruning:partitions_total::NUMBER AS partitions_total,
       operator_statistics:search_optimization:partitions_pruned_by_search_optimization::NUMBER
           AS search_pruned_partitions
FROM TABLE(GET_QUERY_OPERATOR_STATS($target_query_id))
ORDER BY step_id, operator_id;
```

This function requires appropriate warehouse MONITOR or OPERATE privileges and a completed query in the previous 14 days. NULL fields are unavailable/not applicable, not zero. Check the Search Optimization Access node in Snowsight as corroborating evidence; combined Optima/search pruning metrics may also appear. Operator and query-level bytes use different measurement boundaries, so compare consistently.

### 3. Compare captured before/after query IDs

The following uses authorized Account Usage access; replace placeholders with actual representative executions:

```sql
SET before_id = 'REPLACE_WITH_BASELINE_QUERY_ID';
SET after_id = 'REPLACE_WITH_POST_CHANGE_QUERY_ID';

SELECT CASE WHEN q.query_id = $before_id THEN 'BEFORE' ELSE 'AFTER' END AS phase,
       q.query_id, q.start_time, q.warehouse_name, q.warehouse_size,
       q.total_elapsed_time, q.execution_time, q.queued_overload_time,
       q.bytes_scanned, q.partitions_scanned, q.partitions_total,
       ROUND(100.0 * q.percentage_scanned_from_cache, 2) AS warehouse_cache_pct,
       a.credits_attributed_compute, a.credits_used_query_acceleration
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY q
LEFT JOIN SNOWFLAKE.ACCOUNT_USAGE.QUERY_ATTRIBUTION_HISTORY a
    ON q.query_id = a.query_id
WHERE q.query_id IN ($before_id, $after_id)
  AND q.start_time >= DATEADD(day, -30, CURRENT_TIMESTAMP())
ORDER BY q.start_time;
```

Query History can lag 45 minutes; Query Attribution History can lag eight hours and omit some short queries. Missing credits are not zero. Query-attributed warehouse compute excludes idle time; compare workload metering separately. Do not add attributed compute to full warehouse compute, because that double counts it. This query does not fetch customer data or raw SQL text.

### 4. Monitor maintenance credits — choose the correct history schema

First inspect available columns using an authorized role:

```sql
DESCRIBE VIEW SNOWFLAKE.ACCOUNT_USAGE.SEARCH_OPTIMIZATION_HISTORY;
```

For accounts with the 2026 behavior-change bundle and modern index-aware fields:

```sql
SELECT DATE_TRUNC('DAY', start_time) AS usage_day,
       database_name, schema_name, base_table_id, base_table_name,
       index_id, index_name, index_type,
       SUM(credits_used) AS search_credits
FROM SNOWFLAKE.ACCOUNT_USAGE.SEARCH_OPTIMIZATION_HISTORY
WHERE start_time >= DATEADD(day, -14, CURRENT_TIMESTAMP())
GROUP BY 1, 2, 3, 4, 5, 6, 7, 8
ORDER BY usage_day DESC, search_credits DESC;
```

Use INDEX_TYPE to distinguish Search Optimization Index and Secondary Index. BASE_TABLE_ID identifies the base table and INDEX_ID the particular maintained structure.

For accounts still exposing legacy columns, use this alternative, not both:

```sql
SELECT DATE_TRUNC('DAY', start_time) AS usage_day,
       database_name, schema_name, table_id, table_name,
       SUM(credits_used) AS search_credits
FROM SNOWFLAKE.ACCOUNT_USAGE.SEARCH_OPTIMIZATION_HISTORY
WHERE start_time >= DATEADD(day, -14, CURRENT_TIMESTAMP())
GROUP BY 1, 2, 3, 4, 5
ORDER BY usage_day DESC, search_credits DESC;
```

Legacy TABLE_ID identified the search optimization instance rather than necessarily the underlying base table. Do not join it blindly to the table inventory. Filter by approved database/schema and appropriate identity for the rollout, and reconcile delayed usage after cleanup (up to three hours). Neither history nor a warehouse resource monitor is a real-time serverless spend cap.

### 5. Cost and change-control gate

Evaluate recurring query savings, initial build, ongoing maintenance, additional storage, and SLA benefit separately. For example, if an equivalent workload costs 100 credits/day before and 75 afterwards, with 12 credits/day maintenance and storage equivalent to 3 credits/day, the illustrative recurring saving is 10 credits/day. If the one-time build cost is 60 credits, simple payback is six days assuming constant workload and rates. In production use contracted currency rates and actual metering, and do not double count query attribution. A negative financial payback can still justify an SLA-critical change only with explicit stakeholder and budget approval.

| Finding | Evidence | Response |
|---|---|---|
| Access path still building | Progress incomplete | Wait within approved budget/time; stop if the limit is approached |
| Ready but not used | Unsupported expression, broad result or optimizer choice | Review method, datatype and predicate; do not resize blindly |
| High maintenance credits | DML spikes, backfill, broad configuration | Inspect cost by index/table; narrow configuration under change control |
| Search benefit but poor end-user latency | Queue or client fetch dominates | Address the actual bottleneck |
| No measurable net benefit | Same or worse scan/latency under comparable conditions | Remove only the newly approved method if rollback criteria are met |

Capture the prior configuration, expression IDs, baseline query cohort, owner, expected build cost, time limit, steady-state maintenance and storage budget, and fallback strategy. Test comparable query IDs with fixed data, warehouse, session settings, cache conditions, and representative literal values, not just a single warm execution. Validate exact returned identifiers, business totals and row multiplicity. Validate policy enforcement separately: an accelerator never replaces RBAC, masking, or row access policies. Monitor latency percentiles with sufficient samples, maintenance consumption and actual workload compute across comparable operating periods.

**Execution status:** Static SQL/documentation review only. No Snowflake SQL, data generation, cost estimator, billable optimization, secondary-index creation or cleanup was executed. Expected synthetic counts are calculated; actual access-path selection, progress, performance and costs remain to be verified at runtime.

## Official Snowflake references

- [Search Optimization Service](https://docs.snowflake.com/en/user-guide/search-optimization-service)
- [Supported queries and limitations](https://docs.snowflake.com/en/user-guide/search-optimization/queries-that-benefit)
- [Enabling and disabling search optimization](https://docs.snowflake.com/en/user-guide/search-optimization/enabling)
- [Point lookup queries](https://docs.snowflake.com/en/user-guide/search-optimization/point-lookup-queries)
- [Join queries](https://docs.snowflake.com/en/user-guide/search-optimization/join-queries)
- [Semi-structured queries](https://docs.snowflake.com/en/user-guide/search-optimization/semi-structured-queries)
- [Substring queries](https://docs.snowflake.com/en/user-guide/search-optimization/substring-queries)
- [Geospatial queries](https://docs.snowflake.com/en/user-guide/search-optimization/geospatial-queries)
- [Secondary indexes on standard tables](https://docs.snowflake.com/en/user-guide/search-optimization/secondary-indexes)
- [Cost estimation and management](https://docs.snowflake.com/en/user-guide/search-optimization/cost-estimation)
- [SYSTEM$ESTIMATE_SEARCH_OPTIMIZATION_COSTS](https://docs.snowflake.com/en/sql-reference/functions/system_estimate_search_optimization_costs)
- [SHOW TABLES](https://docs.snowflake.com/en/sql-reference/sql/show-tables)
- [SEARCH_OPTIMIZATION_HISTORY](https://docs.snowflake.com/en/sql-reference/account-usage/search_optimization_history)
- [2026 history schema change](https://docs.snowflake.com/en/release-notes/bcr-bundles/2026_06/bcr-2384)
- [GET_QUERY_OPERATOR_STATS](https://docs.snowflake.com/en/sql-reference/functions/get_query_operator_stats)
- [QUERY_ATTRIBUTION_HISTORY](https://docs.snowflake.com/en/sql-reference/account-usage/query_attribution_history)

---

# Acceptance Criteria

The chapter is complete when you can:

- explain the purpose of Search Optimization Service
- distinguish it from traditional row-store indexes
- explain why primary keys do not imply traditional indexing
- identify highly selective point-lookups
- understand equality-search candidates
- understand IN-style lookup candidates conceptually
- explain why selectivity matters
- understand table-level Search Optimization concepts
- prefer targeted optimization where appropriate
- understand search methods conceptually
- evaluate multiple candidate columns
- distinguish Search Optimization from micro-partition pruning
- distinguish Search Optimization from clustering
- distinguish Search Optimization from warehouse resizing
- distinguish Search Optimization from caching
- distinguish Search Optimization from persisted results
- distinguish Search Optimization from materialized views
- distinguish Search Optimization from dynamic tables
- understand storage overhead
- understand maintenance cost
- understand initial build behavior
- monitor build/status
- investigate account-level usage
- validate optimizer behavior using Query Profile
- perform controlled before/after testing
- control persisted-result reuse during testing
- account for warehouse cache
- evaluate query compute and Search Optimization cost together
- analyze highly selective identifiers
- recognize low-selectivity workloads
- recognize range-oriented workloads
- evaluate multi-tenant lookups
- understand semi-structured Search Optimization concepts
- understand string-search concepts
- understand geospatial-search concepts
- consider data types
- consider query expressions
- avoid unnecessary lookup transformations
- recognize type-mismatch risks
- understand supported join optimization conceptually
- incorporate query frequency
- incorporate business criticality
- score candidate workloads
- use a production decision framework
- manage Search Optimization as a production change
- avoid common Search Optimization mistakes
- troubleshoot missing performance improvement
- troubleshoot high maintenance cost
- troubleshoot build readiness
- investigate application-query changes
- execute the production incident runbook
- capture evidence consistently
- perform the hands-on lab
- compare selective and non-selective predicates
- monitor performance and FinOps together
- periodically review existing optimization
- remove unnecessary optimization
- choose the appropriate Snowflake optimization for the actual bottleneck

---

## Key Takeaways

Search Optimization Service is not a feature to enable simply because a table is large.

A strong candidate looks more like:

```text
Large table
    +
Highly selective predicate
    +
Small result set
    +
Frequent or critical workload
    +
Supported search pattern
```

Start with evidence:

```text
Slow lookup
    |
    v
Capture Query ID
    |
    v
Check Query Profile
    |
    v
Confirm excessive scan
    |
    v
Measure selectivity
    |
    v
Confirm supported search pattern
    |
    v
Test Search Optimization
```

Then validate economics:

```text
Recurring query cost savings
       -
Maintenance cost
       -
Incremental storage cost
       =
Net recurring savings

Evaluate initial build cost and SLA benefit separately.
```

Do not use a larger warehouse to hide an inefficient point lookup without first understanding why the query scans so much data.

Do not enable Search Optimization across every column.

Do not assume the optimizer will use it merely because it is enabled.

Do not benchmark it using uncontrolled cached-result tests.

Instead:

> Target Search Optimization at proven, selective, important access patterns and verify the improvement with real query evidence.

The next chapter is **Chapter 42 — Query Acceleration Service**.
