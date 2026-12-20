# 39 — Clustering & Automatic Clustering

**Review status:** Canonical editorial, technical and static SQL review; live Snowflake execution deferred.

## Learning objectives and prerequisites

Evaluate natural data locality, choose workload-driven clustering expressions, distinguish Clustering Classic and Optima Clustering, estimate and monitor maintenance consumption, and design a controlled rollout and rollback.

**Prerequisites:** Chapters 36–38, SQL, Query Profile and Snowflake RBAC. This chapter concerns standard Snowflake tables; verify edition, feature availability and privileges in the target account. Use an approved non-production environment for changes and an authorized monitoring role for production evidence. All scenario metrics are illustrative unless measured in your environment.

## Overview

Snowflake automatically stores table data in micro-partitions.

As covered in Chapter 38, query performance can improve substantially when Snowflake can prune micro-partitions that cannot contain relevant rows.

However, as large tables evolve through:

```text
INSERT
COPY
Snowpipe
MERGE
UPDATE
DELETE
Backfill
Late-arriving data
```

values used by important query predicates can become distributed across many micro-partitions.

This can reduce pruning effectiveness.

For selected large tables and important workloads, Snowflake supports **clustering keys** and **Automatic Clustering** to improve the physical organization of data.

The key principle is:

> Clustering is not a default setting for every large table.

It should be introduced only when production evidence demonstrates that poor data organization is materially affecting important workloads and the expected performance benefit justifies the additional cost.

A practical decision flow is:

```text
Slow Query
    |
    v
Query Profile
    |
    v
Scan Dominates?
    |
   Yes
    |
    v
Poor Pruning?
    |
   Yes
    |
    v
Recurring Important Predicate?
    |
   Yes
    |
    v
Evaluate Clustering Candidate
    |
    v
Measure Benefit vs Cost
```

This chapter covers clustering fundamentals, clustering keys, natural clustering, micro-partition overlap, clustering depth, clustering information, candidate key selection, single-column clustering, multi-column clustering, expression-based clustering, cardinality, query workload analysis, Automatic Clustering, reclustering, credit consumption, monitoring, troubleshooting, production decision frameworks, incident investigation, and hands-on validation.

---

# Part 1 — Why Clustering Exists

## 1. Pruning Depends on Data Organization

Suppose a table contains:

```text
5 years of events
20 TB
120,000 micro-partitions
```

Most production queries request 1–7 days of data.

If event timestamps are reasonably organized, Snowflake may scan only a small subset of micro-partitions.

## 2. Poor Organization

Imagine every micro-partition contains values spanning nearly the entire five-year period.

```text
MP001 → 2021–2026
MP002 → 2021–2026
MP003 → 2021–2026
MP004 → 2021–2026
...
```

A query requesting one day may need to scan many partitions.

## 3. Better Organization

```text
MP001 → Jan 01–Jan 03
MP002 → Jan 04–Jan 06
MP003 → Jan 07–Jan 09
MP004 → Jan 10–Jan 12
```

Now narrow date predicates can eliminate more partitions.

---

# Part 2 — Natural Clustering

## 4. Data May Already Be Well Organized

Not every table needs an explicit clustering key.

```text
Daily ingestion
     |
     v
Increasing EVENT_DATE
     |
     v
Naturally localized date ranges
```

Date queries may already prune effectively.

## 5. First Rule

Before adding clustering:

> Measure existing pruning.

If pruning is already good, explicit clustering may add cost without meaningful benefit.

---

# Part 3 — What Is a Clustering Key?

## 6. Definition

A clustering key is one or more columns or expressions Snowflake can use as a basis for maintaining data organization.

```text
Large Table
    |
    v
Clustering Key
    |
    v
Improved value locality
    |
    v
Potentially better pruning
```

## 7. Example

```sql
ALTER TABLE events
CLUSTER BY (event_date);
```

This is valid ALTER TABLE syntax for a standard table where the feature is supported. Defining a key normally enables billable Automatic Clustering; it is not simply a metadata-only investigation. Treat this as illustrative, not a command to execute on an existing production table. First inspect existing keys, cost and privileges.

---

# Part 4 — Clustering Does Not Create Traditional Partitions

## 8. Important Distinction

A clustering key does not create traditional user-managed table partitions.

Snowflake still manages micro-partitions automatically.

## 9. Think of It As Organization

```text
Without useful clustering:
Values scattered broadly

With useful clustering:
Related values have stronger locality
```

The objective is better pruning for important access patterns.

---

# Part 5 — Micro-Partition Overlap

## 10. High Overlap

```text
MP1 → customer_id 1–1000
MP2 → customer_id 50–1100
MP3 → customer_id 25–1050
MP4 → customer_id 75–1200
```

The ranges overlap heavily.

A lookup for customer_id = 500 may require many partitions.

## 11. Lower Overlap

```text
MP1 → 1–250
MP2 → 251–500
MP3 → 501–750
MP4 → 751–1000
```

Now a narrow range may touch fewer partitions.

---

# Part 6 — Clustering Depth

## 12. Concept

Clustering depth is a way to reason about overlap among micro-partitions for clustering expressions.

Higher overlap generally means more partitions can contain a particular value range. For a populated standard table, average depth is at least 1; a lower value indicates stronger locality for the chosen expressions. Overlap depth is a diagnostic, not a guarantee of a specific query scan ratio.

## 13. Do Not Use One Magic Number

There is no universal clustering-depth threshold that means good, bad, or recluster immediately.

Interpret clustering information in the context of table size, query patterns, pruning, latency, cost, and data growth.

---

# Part 7 — SYSTEM$CLUSTERING_INFORMATION

## 14. Clustering Information

Snowflake provides system functions for evaluating clustering characteristics.

```sql
SELECT SYSTEM$CLUSTERING_INFORMATION(
    'DATABASE.SCHEMA.TABLE',
    '(EVENT_DATE)'
);
```

The second argument is a quoted parenthesized expression list and is required on a table without a configured key. The result is JSON text; use PARSE_JSON for individual metrics. On a clustered table, omitting the expression reports the configured key. The call does not set or modify a key.

## 15. Why Use It?

It can report total partition count, average depth, average overlap, the clustering version and whether automatic key selection is in use (where available). Classic-specific fields such as constant-partition count and depth histogram can be absent for Optima; NULL does not mean zero.

## 16. Evidence Combination

Do not make a clustering decision from clustering information alone.

Combine it with Query Profile, partitions scanned, partitions total, bytes scanned, query frequency, execution time, and business SLA.

---

# Part 8 — When to Consider Clustering

## 17. Strong Candidate

A strong clustering candidate usually has several of these characteristics:

```text
Large table
Recurring important queries
Poor pruning
Predictable filter patterns
Significant bytes scanned
Customer/SLA impact
```

## 18. Example

Table:

```text
CLAIMS
Size = 30 TB
```

Production queries frequently use:

```sql
WHERE service_date >= ?
  AND service_date < ?
```

Query Profile consistently shows:

```text
Partitions scanned = 85%
Expected data scope = approximately 1%
```

This is worth investigating.

---

# Part 9 — When Not to Cluster

## 19. Small Tables

A small table that already scans quickly may gain little from clustering.

## 20. Full-Table Workloads

If most queries require nearly the entire table:

```sql
SELECT SUM(amount)
FROM transactions;
```

clustering may provide little benefit.

## 21. Rare Queries

Do not spend continuous maintenance credits optimizing a query that runs once per quarter unless its business importance justifies it.

## 22. Already Good Pruning

If:

```text
Partitions total   = 100,000
Partitions scanned = 300
```

for the important workload, clustering may not materially improve it.

---

# Part 10 — Choosing a Clustering Key

## 23. Start with Workload

Do not start with the schema.

Start with actual production predicates.

Ask which queries matter, which columns they filter, which filters are selective, how often they run, and how much they scan.

## 24. Query History Matters

A candidate clustering key should reflect recurring production behavior rather than a one-off query.

---

# Part 11 — Date and Timestamp Keys

## 25. Common Candidate

Large event/fact tables frequently filter by time.

```sql
WHERE event_date >= '2026-10-01'
  AND event_date <  '2026-10-08'
```

An appropriate date or timestamp expression may be a useful clustering candidate.

## 26. But Measure First

If ingestion already keeps date ranges localized, explicit clustering may not be necessary.

---

# Part 12 — High-Cardinality Columns

## 27. Example

```text
TRANSACTION_ID
EVENT_ID
UUID
```

These can have extremely high cardinality.

## 28. Caution

A very high-cardinality column is not automatically a good clustering key.

Consider query pattern, value locality, maintenance cost, and pruning benefit. Highly unique IDs or raw timestamps may be expensive to organize; a coarser order-preserving expression can reduce cardinality when it matches the access pattern. For frequent selective point lookups, also evaluate Search Optimization.

---

# Part 13 — Low-Cardinality Columns

## 29. Example

```text
STATUS = ACTIVE / CLOSED
```

If nearly every micro-partition contains every status value, clustering only on STATUS may provide limited benefit.

## 30. Cardinality Balance

Good clustering design is not simply highest cardinality wins or lowest cardinality wins.

It is workload-driven.

---

# Part 14 — Multi-Column Clustering

## 31. Example

Queries frequently filter by REGION and EVENT_DATE.

A candidate could conceptually be:

```sql
CLUSTER BY (region, event_date)
```

## 32. Order Matters

For multiple clustering expressions, ordering influences organization and pruning. Snowflake generally recommends ordering expressions from lower cardinality to higher cardinality. REGION followed by EVENT_DATE may be useful for queries using both, but date-only queries may favor date alone. Test the recurring workloads. Snowflake generally recommends limiting a key to three or four expressions, not treating that as a requirement to use all four.

## 33. Avoid Excessive Keys

Do not keep adding columns because they appear in predicates.

Every clustering expression increases complexity and may increase maintenance cost.

---

# Part 15 — Expression-Based Clustering

## 34. Expressions

Snowflake can support expressions as clustering keys where appropriate.

For an NTZ timestamp whose stored calendar-day convention is approved, a candidate expression could be:

```sql
-- Illustrative DDL only: test in a separately approved environment.
ALTER TABLE events CLUSTER BY (TO_DATE(event_timestamp));
```

Use an expression consistent with the predicates, stored timezone convention and type. For LTZ/TZ, first validate business-day semantics. A cast or function in a key does not guarantee that every equivalent filter will prune efficiently.

## 35. Why Expressions?

A raw timestamp may have extremely high cardinality.

A coarser expression may better align with common query ranges.

## 36. Validate Current Syntax

Always verify supported clustering expressions and syntax using current Snowflake documentation before production implementation.

---

# Part 16 — Workload Conflict

## 37. Different Access Patterns

Suppose one workload filters by EVENT_DATE while another filters by CUSTOMER_ID.

## 38. One Physical Organization Cannot Optimize Everything

A clustering strategy that helps one access pattern may provide little benefit to another.

Prioritize the workloads with the greatest business importance, frequency, cost, and latency impact.

---

# Part 17 — Clustering and Search Optimization

## 39. Different Problems

```text
Range-oriented filtering
Large analytical tables
Repeated pruning problem
        |
        v
Clustering candidate
```

versus:

```text
Highly selective point lookup
Need to locate very few rows
        |
        v
Search Optimization candidate
```

## 40. Not Mutually Exclusive in Every Architecture

But do not enable multiple optimization features without separately proving their value.

Chapter 41 covers Search Optimization Service.

---

# Part 18 — Automatic Clustering

## 41. Why Automatic Clustering Exists

As data changes, clustering quality can degrade.

Snowflake provides Automatic Clustering to maintain clustering for eligible standard tables when there is expected benefit. It uses Snowflake-managed resources rather than a customer virtual warehouse. Confirm account edition and feature availability.

### Clustering Classic versus Optima Clustering

Snowflake's current documentation describes a rollout starting September 1, 2026: newly clustered tables use Optima Clustering, while already clustered tables continue using Clustering Classic. Verify the version on the actual table instead of inferring it from age alone.

| Aspect | Clustering Classic | Optima Clustering |
|---|---|---|
| Existing or newly clustered tables | Existing Classic tables retain Classic | New clustered tables under the documented rollout |
| Ongoing billing basis | Managed compute consumption | Ingested uncompressed data volume adjusted for overlap |
| Key selection | Explicit key | Explicit or automatic key selection |
| Key metadata | Short text key prefixes | Expanded combined key representation |
| Monitoring | Classic depth/overlap metadata and usage | Version-specific metadata and usage; some Classic fields are absent |

Optima can select a key automatically with ALTER TABLE ... CLUSTER BY AUTO where supported. It analyzes workload benefit and can choose not to apply a key. This is not a reason to enable it on every table: evaluate recurring costs, governance, workload benefit and eligibility first. For Classic tables, changing the explicit key does not automatically migrate the clustering implementation. Moving to automatic key selection requires dropping the existing key first; do not attempt that as an incident workaround.

## 42. Managed Maintenance

Instead of manually rebuilding traditional partitions, Snowflake manages reclustering work.

```text
New / changed data
       |
       v
Clustering quality changes
       |
       v
Automatic Clustering
       |
       v
Micro-partitions reorganized
```

---

# Part 19 — Reclustering

## 43. What Happens?

Reclustering reorganizes data to improve clustering according to the configured clustering key.

This involves rewriting storage.

## 44. Operational Consequence

Reclustering is not free. Classic can rewrite micro-partitions and consume managed compute. Optima ongoing charges depend on ingested data and overlap. Rewrites can retain older storage versions through applicable Time Travel and Fail-safe periods, increasing storage usage temporarily. Measure actual credits and storage rather than assuming that all costs come from a warehouse.

---

# Part 20 — Clustering Cost

## 45. Performance vs Maintenance

Clustering may reduce query compute by improving pruning, but maintaining the layout incurs costs. Distinguish the one-time initial/change cost, steady-state maintenance and incremental storage. For Classic, use the actual Automatic Clustering credit usage rather than a virtual warehouse estimate. For Optima explicitly selected keys, ongoing costs use uncompressed GB ingested × applicable credit rate per GB × overlap factor (0 to 1). An initial key definition/change can incur a one-time charge based on existing data. Automatic key selection under Optima has a different documented charging model: no one-time selection/experimentation charge, with ongoing eligible ingestion billed after a key is chosen and validated. Check current account terms and service consumption rates; do not assume either model is free.

Use the cost estimator where supported for one-time and Classic maintenance estimates. It is a best-effort sample, not a spending cap. Optima maintenance estimates are not currently returned by that function. Warehouse resource monitors cannot stop serverless clustering spend; monitor applicable budgets and usage alerts and define an authorized table-level stop procedure.

```text
Query savings
      -
Clustering maintenance cost
      =
Net value
```

## 46. Bad Optimization

Suppose clustering saves $200/month in query compute but costs $2,000/month in maintenance.

That is probably not a successful optimization unless other business benefits justify it.

---

# Part 21 — Data Churn

## 47. High-Churn Tables

Tables with frequent MERGE, UPDATE, DELETE, late-arriving data, or backfills may require more maintenance to preserve clustering.

## 48. Evaluate Before Enabling

A clustering key that looks excellent on a static test table may be expensive on a production table with constant modifications.

---

# Part 22 — Append-Heavy Tables

## 49. Natural Ordering Can Help

If data arrives mostly in increasing timestamp order, natural organization may remain useful without significant clustering maintenance.

## 50. Measure Natural State First

Do not enable Automatic Clustering merely because the table is large.

---

# Part 23 — Backfills

## 51. Why Backfills Matter

Suppose a table normally receives today's data but suddenly receives three years of historical data.

The new data may affect clustering characteristics.

## 52. Post-Backfill Validation

After large backfills, check Query Profile, pruning, clustering information, and maintenance cost.

---

# Part 24 — Clustering and MERGE

## 53. Incremental Processing

Large MERGE workloads can continuously introduce changes throughout an existing table.

## 54. Production Question

Ask whether the clustering benefit remains greater than the cost of maintaining it under the real MERGE workload.

---

# Part 25 — ALTER TABLE Clustering Operations

## 55. Define a Clustering Key

Conceptually:

```sql
ALTER TABLE database.schema.events
CLUSTER BY (event_date);
```

The statement sets or modifies the explicit key and can initiate billable work. Confirm ownership or required privileges, capture the existing configuration, and obtain change authorization before executing.

## 56. Change a Key

Changing clustering design should be treated as a production performance change. Changing a key can trigger new one-time costs and may degrade other query patterns. Changing an explicit Classic key does not migrate it to Optima. Avoid deprecated manual RECLUSTER commands.

## 57. Remove a Key

If clustering no longer provides sufficient value, evaluate suspension or removal under change control. Choose one approved operation; these are not a sequence to run blindly.

```sql
-- Pause maintenance while retaining the defined key:
ALTER TABLE database.schema.events SUSPEND RECLUSTER;

-- Resume only with approval; accumulated work can incur charges:
ALTER TABLE database.schema.events RESUME RECLUSTER;

-- Remove the key / disable future clustering maintenance:
ALTER TABLE database.schema.events DROP CLUSTERING KEY;
```

Suspension does not undo existing layout changes or refund incurred credits. Removing a key does not restore old physical layout or immediately remove historical storage. If a prior key is restored, it may incur fresh maintenance charges. Capture prior key, version and ON/OFF state first; include runtime and cost rollback criteria.

---

# Part 26 — Production Change Process

## 58. Before Enabling

Capture table size, query patterns, query IDs, partitions scanned, bytes scanned, execution time, warehouse size, current clustering information, and current query cost.

## 59. After Enabling

Capture the same metrics.

## 60. Compare

| Metric | Before | After |
|---|---:|---:|
| Partitions scanned | | |
| Bytes scanned | | |
| Query runtime | | |
| Query credits | | |
| Clustering credits | 0 | |
| Total cost | | |

---

# Part 27 — Do Not Compare Only Runtime

## 61. Example

Before:

```text
Runtime = 60 sec
Cost    = $100/day
```

After:

```text
Runtime             = 25 sec
Query cost          = $50/day
Clustering cost     = $300/day
```

Runtime improved. Economics became worse.

## 62. Production Decision

Evaluate latency, SLA, concurrency, credits, and business value.

---

# Part 28 — Monitoring Automatic Clustering

## 63. What to Monitor

Track clustering activity, credits consumed, table growth, query pruning, and query runtime.

## 64. Why?

Clustering cost can change as data volume increases, data churn increases, backfills occur, or workload changes.

---

# Part 29 — Automatic Clustering History

## 65. Account-Level Monitoring

Snowflake exposes usage/history information that can be used to understand Automatic Clustering activity and associated consumption.

Use SNOWFLAKE.ACCOUNT_USAGE.AUTOMATIC_CLUSTERING_HISTORY for historical consumption, including CREDITS_USED, TABLE_ID, table identity, NUM_BYTES_RECLUSTERED, NUM_ROWS_RECLUSTERED and VERSION (CLASSIC or OPTIMA). Reclustered row/byte totals represent work, not necessarily distinct rows or net table growth. Account Usage may lag by three hours; use approved Snowsight cost management and Information Schema history for recent evidence, and recognize that billing visibility is delayed.

## 66. Questions to Answer

```text
Which tables consume clustering credits?
How much?
Is consumption increasing?
Are queries benefiting?
```

---

# Part 30 — Query Benefit Analysis

## 67. Clustering Must Improve Real Queries

After clustering, compare representative production queries.

## 68. Evidence

```text
Before:
Partitions scanned = 75,000
Bytes scanned      = 6 TB
Execution          = 90 sec

After:
Partitions scanned = 2,000
Bytes scanned      = 180 GB
Execution          = 14 sec
```

This hypothetical comparison suggests meaningful improvement, assuming equivalent results, comparable warehouse/cache/concurrency conditions and data scope. It is not a live measurement or a cost-benefit conclusion by itself.

---

# Part 31 — Clustering Benefit Can Change

## 69. Workloads Evolve

A clustering key chosen one year ago may no longer match current queries.

## 70. Periodic Review

Review clustering for unused tables, changed predicates, new application patterns, changed data distribution, and high maintenance cost.

---

# Part 32 — Common Clustering Mistakes

## 71. Cluster Every Large Table

Wrong. Table size alone is not enough evidence.

## 72. Cluster on Every Filter Column

Wrong. This increases complexity and may increase cost.

## 73. Use High Cardinality Without Analysis

Wrong. Cardinality alone does not determine suitability.

## 74. Ignore Natural Clustering

Wrong. The table may already prune efficiently.

## 75. Ignore Maintenance Cost

Wrong. Query performance is only one side of the equation.

## 76. Resize Warehouse First

If poor pruning causes unnecessary multi-terabyte scans, warehouse resizing may only make inefficient scanning faster.

---

# Part 33 — Troubleshooting Poor Clustering

## 77. Symptom

A previously fast date-range query becomes slower.

## 78. Investigation

Capture current query ID, historical query ID, partitions scanned, bytes scanned, execution time, table growth, recent backfills, recent MERGE volume, and clustering information.

## 79. Possible Root Causes

```text
Data growth
Changed ingestion pattern
Historical backfill
Late-arriving data
High DML churn
Changed query predicate
Clustering key mismatch
```

---

# Part 34 — Troubleshooting High Clustering Cost

## 80. Symptom

Automatic Clustering credit consumption increases substantially.

## 81. Investigate

Ask which table is responsible, what changed, whether ingestion or MERGE volume increased, whether there was a backfill, whether the clustering key changed, and whether queries are still benefiting.

## 82. Cost Without Benefit

If clustering maintenance is expensive while Query Profile shows little performance improvement, reevaluate the clustering strategy.

---

# Part 35 — Production Decision Framework

## 83. Question 1

Is the table large enough that scan reduction matters?

If no, do not cluster yet.

## 84. Question 2

Are important queries suffering from poor pruning?

If no, do not cluster.

## 85. Question 3

Do important queries repeatedly filter on predictable columns or expressions?

If no, clustering may not be appropriate.

## 86. Question 4

Can a candidate key materially improve locality?

If uncertain, test first.

## 87. Question 5

Does measured benefit justify maintenance cost?

If no, remove or redesign.

---

# Part 36 — Production Clustering Runbook

## 88. Candidate Evaluation

1. Identify slow/high-cost query pattern.
2. Capture representative query IDs.
3. Confirm scan dominates.
4. Confirm poor pruning.
5. Record table size.
6. Record partition count.
7. Record partitions scanned.
8. Record bytes scanned.
9. Record query runtime.
10. Record warehouse size.
11. Identify recurring predicates.
12. Review natural clustering.
13. Review clustering information.
14. Identify candidate expression.
15. Estimate workload importance.
16. Establish cost baseline.
17. Test in controlled environment.
18. Validate result correctness.
19. Apply clustering change.
20. Allow maintenance to progress as appropriate.
21. Re-run representative workload.
22. Capture new query IDs.
23. Compare pruning.
24. Compare bytes scanned.
25. Compare runtime.
26. Measure clustering credits.
27. Compare total cost.
28. Monitor data churn.
29. Monitor workload changes.
30. Document decision.

---

# Part 37 — Incident Runbook

## 89. Query Regression on Clustered Table

During an incident:

1. Capture slow query ID.
2. Identify table.
3. Confirm scan is dominant.
4. Compare historical query.
5. Compare partitions scanned.
6. Compare bytes scanned.
7. Check table growth.
8. Check recent ingestion.
9. Check backfills.
10. Check MERGE/UPDATE activity.
11. Check clustering configuration.
12. Review clustering information.
13. Check Automatic Clustering activity.
14. Check clustering cost.
15. Verify query predicate did not change.
16. Determine whether clustering degradation is actually causal.
17. Avoid emergency clustering changes without evidence.
18. Apply controlled remediation.
19. Validate before/after metrics.
20. Document findings.

---

# Part 38 — Evidence Template

## 90. Clustering Investigation

```text
Table:

Table size:
Row count:

Current clustering key:

Critical query ID:
Historical query ID:

Warehouse:
Warehouse size:

Predicate:

Partitions total:
Partitions scanned:

Bytes scanned:

Execution time:

Clustering information:

Recent growth:
Recent backfill:
Recent MERGE:
Recent UPDATE/DELETE:

Automatic Clustering consumption:

Observed issue:

Candidate clustering change:

Expected benefit:

Measured benefit:

Maintenance cost:

Recommendation:
```

---

# Part 39 — Production Example: Claims Table

## 91. Scenario

Table:

```text
PD_CLAIMS
Size = 25 TB
```

Common query:

```sql
SELECT
    provider_id,
    COUNT(*)
FROM pd_claims
WHERE service_date >= '2026-09-01'
  AND service_date <  '2026-10-01'
GROUP BY provider_id;
```

## 92. Current Profile

```text
Partitions total   = 160,000
Partitions scanned = 145,000
Bytes scanned      = 18 TB
Execution          = 140 sec
```

## 93. Candidate

Because the workload repeatedly filters by SERVICE_DATE, investigate whether date-oriented clustering would materially improve pruning.

Do not enable it solely from this single query.

Review broader workload frequency and cost first.

---

# Part 40 — Production Example: Point Lookup

## 94. Scenario

```sql
SELECT *
FROM pd_claims
WHERE claim_id = 'CLAIM-EXAMPLE-1001';
```

The query returns one row but scans most of a 25 TB table.

## 95. Decision

Do not automatically cluster on CLAIM_ID.

If the primary workload is highly selective point lookup, evaluate Search Optimization Service in Chapter 41.

---

# Part 41 — Production Example: Multiple Predicates

## 96. Scenario

Queries commonly use:

```sql
WHERE region = 'EAST'
  AND service_date >= '2026-10-01'
  AND service_date <  '2026-10-08'
```

## 97. Candidate Evaluation

Possible clustering designs could include SERVICE_DATE, REGION + SERVICE_DATE, or a date-oriented expression.

The correct choice depends on actual production workload and measured behavior.

---

# Part 42 — Hands-On Lab

## 98. Lab Objective

Create a synthetic table, measure pruning, define a candidate clustering key, and compare behavior.

Use an approved non-production account, dedicated lab warehouse, appropriate lab role and fictional data. In a new disposable session:

```sql
SELECT CURRENT_ACCOUNT_NAME(), CURRENT_ROLE(), CURRENT_WAREHOUSE();
SHOW DATABASES LIKE 'CLUSTERING_LAB';
ALTER SESSION SET STATEMENT_TIMEOUT_IN_SECONDS = 300;
ALTER SESSION SET USE_CACHED_RESULT = FALSE;
ALTER SESSION SET QUERY_TAG = 'SNOWFLAKE_CH39_LAB';
```

Stop if the database already exists. The baseline is two million synthetic rows; increase only under a separate budget approval if too few partitions are produced. The clustering step is **optional and billable**: require an approved cost estimate, feature availability, required privileges, an owner for monitoring and an authorized stop condition. Warehouse timeouts/resource monitors do not cap serverless costs.

## 99. Create Database

```sql
CREATE DATABASE clustering_lab;
```

## 100. Create Schema

```sql
CREATE SCHEMA clustering_lab.demo;
```

## 101. Create Table

```sql
CREATE TABLE
clustering_lab.demo.events (
    event_id NUMBER,
    customer_id NUMBER,
    event_date DATE,
    region STRING,
    amount NUMBER(12,2)
);
```

## 102. Load Synthetic Data

```sql
INSERT INTO clustering_lab.demo.events
SELECT
    row_num,
    MOD(row_num, 100000),
    DATEADD(day, -MOD(row_num, 730), DATE '2026-10-01'),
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

All generated data is synthetic. A single gap-free `row_num` drives every generated column, making the data distribution consistent across repeated runs. The two-million-row load has interleaved dates, but actual physical layout depends on Snowflake. Record actual partition totals. A smaller table may show no material benefit; do not increase the lab size without a budget limit.

## 103. Baseline Query

```sql
SELECT
    region,
    COUNT(*),
    SUM(amount)
FROM clustering_lab.demo.events
WHERE event_date >= DATE '2026-09-25'
  AND event_date < DATE '2026-10-02'
GROUP BY region;
```

Capture query ID, execution time, partitions total, partitions scanned, and bytes scanned. Expect 19,180 matching fact rows summed across the four regions at the default scale. Save per-region counts and totals for correctness comparison. Record the baseline point and multi-predicate queries (sections 109–110) before changing the key as well.

## 104. Check Candidate Clustering Information

```sql
SELECT SYSTEM$CLUSTERING_INFORMATION(
    'CLUSTERING_LAB.DEMO.EVENTS',
    '(EVENT_DATE)'
);
```

Review the JSON fields as documented. This is a diagnostic only; do not define a key if initial locality already meets requirements.

```sql
SELECT SYSTEM$ESTIMATE_AUTOMATIC_CLUSTERING_COSTS(
    'CLUSTERING_LAB.DEMO.EVENTS', '(EVENT_DATE)'
);
```

Run the estimate only with approved privileges and budget. It uses sampling and may consume resources. Inspect warnings, units and available one-time and maintenance estimates. If the estimate is unavailable or uncertain, do not proceed without conservative explicit approval.

## 105. Define Clustering Key

Optional billable step: execute only after the approvals in section 98 and capture of the pre-change baseline. Otherwise continue with read-only analysis and cleanup.

```sql
ALTER TABLE clustering_lab.demo.events
CLUSTER BY (event_date);
```

Setting a clustering key can trigger billable Automatic Clustering maintenance. Confirm the feature, permissions, expected benefit, and credit budget before running this lab. Do not apply clustering to a production table solely on the basis of this example.

## 106. Observe Maintenance

Do not assume the physical organization changes instantaneously.

Inspect status and metadata after the approved change:

```sql
SHOW TABLES LIKE 'EVENTS' IN SCHEMA CLUSTERING_LAB.DEMO;
SELECT SYSTEM$CLUSTERING_INFORMATION('CLUSTERING_LAB.DEMO.EVENTS');
```

Automatic Clustering may not start immediately or may decide no work is useful. The ON status means the service is enabled, not that work is complete. Check version, depth, usage history and actual query performance. If the approved time or budget threshold is approached, stop the experiment via the authorized suspension procedure; delayed usage records are not a real-time spending cap.

## 107. Re-Run Query

Run the exact same fixed-range baseline again after the table has reached a suitable observed state, without changing data, role, warehouse or session settings. If the service performs no work or statistics do not change, record that rather than claiming improvement.

Capture a new query ID.

## 108. Compare

| Metric | Before | After |
|---|---:|---:|
| Partitions total | | |
| Partitions scanned | | |
| Bytes scanned | | |
| Execution time | | |
| Query credits | | |
| Clustering credits | | |

## 109. Point-Lookup Test

```sql
SELECT COUNT(*), SUM(amount)
FROM clustering_lab.demo.events
WHERE customer_id = 1001;
```

Expect 20 matching fact rows at the default size. Determine whether EVENT_DATE clustering helps this different access pattern.

It may not.

This demonstrates that clustering is workload-specific.

## 110. Multi-Predicate Test

```sql
SELECT COUNT(*), SUM(amount)
FROM clustering_lab.demo.events
WHERE region = 'EAST'
  AND event_date >= DATE '2026-09-25'
  AND event_date < DATE '2026-10-02';
```

Compare its behavior with the date-only workload. The synthetic date and region are correlated through row_num, so do not assume independent selectivity. Expect 5,480 EAST matching rows at the default size. Compare before/after totals and actual profile.

## 111. Cleanup

**Only after the diagnostics below and approved experiment are complete.**

```sql
-- If clustering was enabled, first execute the approved suspension separately:
-- ALTER TABLE clustering_lab.demo.events SUSPEND RECLUSTER;

-- Destructive; execute only after confirming exclusive lab ownership.
DROP DATABASE clustering_lab;
ALTER SESSION UNSET USE_CACHED_RESULT;
ALTER SESSION UNSET STATEMENT_TIMEOUT_IN_SECONDS;
ALTER SESSION UNSET QUERY_TAG;
```

Complete diagnostics below first and preserve the baseline, post-change query IDs and table identity. Verify no external dependencies and only lab-created objects. If maintenance was enabled, execute the commented SUSPEND statement separately before cleanup under the approved stop procedure. Usage history may arrive after teardown; capture late usage for billing reconciliation. No cleanup command can reverse already accrued charges.

---

# Part 43 — Monitoring Checklist

## 112. Table

- Table size
- Row growth
- Data ingestion rate
- MERGE rate
- UPDATE/DELETE activity
- Backfills

## 113. Clustering

- Current clustering key
- Clustering information
- Automatic Clustering activity
- Clustering credits

## 114. Queries

- Critical query patterns
- Partitions scanned
- Bytes scanned
- Runtime
- Query credits
- SLA

## 115. Economics

- Query savings
- Clustering cost
- Total cost
- Business value

---

# Part 44 — Change Management

## 116. Treat Clustering as a Production Change

Document:

```text
Reason
Affected table
Current query evidence
Current cost
Candidate key
Expected improvement
Rollback/reversal strategy
Validation queries
Monitoring window
Owner
```

## 117. Avoid Emergency Guessing

Do not introduce a clustering key during a production incident merely because a query is slow.

First establish that poor pruning and data organization are the dominant cause.

---

# Part 45 — Periodic Review

## 118. Clustering Is Not Set-and-Forget

Review periodically.

Ask:

```text
Are the same queries still important?
Are predicates the same?
Is clustering still improving pruning?
What does clustering cost now?
```

## 119. Remove Unnecessary Optimization

An optimization feature that no longer provides value becomes operational and financial debt.

---

# Part 46 — DBRE/SRE Principles

## 120. Evidence Before Clustering

Never recommend:

> This table is 20 TB, so we should cluster it.

Recommend:

> The three highest-frequency SLA queries scan 80–95% of the table's micro-partitions despite selecting seven days of data. SERVICE_DATE is common across these workloads, so we should test date-oriented clustering and measure query savings against Automatic Clustering cost.

## 121. Performance and FinOps Are Connected

Clustering decisions should satisfy both performance engineering and cost engineering.

## 122. Measure the Entire System

A successful clustering implementation should improve the workload without creating disproportionate maintenance cost.

---

## Operational SQL — evidence, cost and rollback

### 1. Inventory and candidate analysis (read-only)

Use the lab table or substitute an approved, fully qualified standard table name. The SHOW result reports the current clustering expression and automatic clustering status when visible to the role.

```sql
SHOW TABLES LIKE 'EVENTS' IN SCHEMA CLUSTERING_LAB.DEMO;

WITH candidate AS (
    SELECT PARSE_JSON(SYSTEM$CLUSTERING_INFORMATION(
        'CLUSTERING_LAB.DEMO.EVENTS', '(EVENT_DATE)')) AS info
)
SELECT info:cluster_by_keys::STRING AS candidate_key,
       info:version::STRING AS clustering_version,
       info:is_cluster_by_auto::BOOLEAN AS auto_key_selection,
       info:total_partition_count::NUMBER AS partition_count,
       info:average_overlaps::FLOAT AS avg_overlaps,
       info:average_depth::FLOAT AS avg_depth,
       info:partition_depth_histogram AS depth_histogram,
       info:clustering_errors AS errors
FROM candidate;
```

Compare one candidate at a time, for example (EVENT_DATE) versus (REGION, EVENT_DATE), using the same table and approved workload. Interpret unavailable metadata fields as NULL, not zero. Check configured-key metadata separately (omit the expression only when the table has a defined key).

### 2. Monitor actual clustering credits by table and version

The following Account Usage query is read-only and requires authorized access to the shared SNOWFLAKE database. Adjust the time window to the approved change period. For cross-system accounting, use an agreed timezone consistently.

```sql
SELECT DATE_TRUNC('DAY', start_time) AS usage_day,
       database_name, schema_name, table_name, table_id, version,
       SUM(credits_used) AS clustering_credits,
       SUM(num_bytes_reclustered) AS bytes_reclustered,
       SUM(num_rows_reclustered) AS rows_reclustered
FROM SNOWFLAKE.ACCOUNT_USAGE.AUTOMATIC_CLUSTERING_HISTORY
WHERE start_time >= DATEADD(day, -14, CURRENT_TIMESTAMP())
GROUP BY 1, 2, 3, 4, 5, 6
ORDER BY usage_day DESC, clustering_credits DESC;
```

For a particular rollout, restrict by database, schema, table and stable table ID as appropriate; names can be reused. Retain the table ID when available for post-cleanup attribution. A table with no returned records may not have been reclustered, or records may not yet be visible. The view can lag by up to three hours; repeated rows/bytes count work, not unique data. Interpret Optima credits according to its billing model, not as elapsed serverless compute time.

For recent lab history before cleanup:

```sql
SELECT start_time, end_time, table_name, credits_used,
       num_bytes_reclustered, num_rows_reclustered
FROM TABLE(CLUSTERING_LAB.INFORMATION_SCHEMA.AUTOMATIC_CLUSTERING_HISTORY(
    DATE_RANGE_START => DATEADD(hour, -12, CURRENT_TIMESTAMP()),
    TABLE_NAME => 'CLUSTERING_LAB.DEMO.EVENTS'
))
ORDER BY start_time DESC;
```

Neither history interface is a real-time hard budget cap. Monitor relevant platform budget alerts and change status, and stop before the approved maximum if charges are uncertain.

### 3. Measure query benefit and attributed credits

Use captured baseline and post-change IDs, not matching raw SQL text. This example compares one pair; a rollout requires a representative cohort across workload patterns.

```sql
SET before_id = 'REPLACE_WITH_BASELINE_QUERY_ID';
SET after_id = 'REPLACE_WITH_POST_CHANGE_QUERY_ID';

SELECT CASE WHEN q.query_id = $before_id THEN 'BEFORE'
            ELSE 'AFTER' END AS phase,
       q.query_id, q.warehouse_name, q.warehouse_size,
       q.execution_time, q.total_elapsed_time, q.bytes_scanned,
       q.partitions_scanned, q.partitions_total,
       ROUND(100.0 * q.partitions_scanned / NULLIF(q.partitions_total, 0), 2)
           AS scanned_pct,
       ROUND(100.0 * q.percentage_scanned_from_cache, 2) AS warehouse_cache_pct,
       a.credits_attributed_compute, a.credits_used_query_acceleration
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY q
LEFT JOIN SNOWFLAKE.ACCOUNT_USAGE.QUERY_ATTRIBUTION_HISTORY a
    ON q.query_id = a.query_id
WHERE q.query_id IN ($before_id, $after_id)
  AND q.start_time >= DATEADD(day, -30, CURRENT_TIMESTAMP())
ORDER BY q.start_time;
```

Query History can lag 45 minutes; Query Attribution History can lag eight hours and may not contain every short query. A NULL attribution record means unknown/unavailable, not zero cost. Attributed warehouse compute excludes idle time; acceleration credits are separate. Do not add per-query attributed warehouse credits to full warehouse metering credits, because this double counts compute. For immediate pruning evidence, use Snowsight Query Profile or the completed-query GET_QUERY_OPERATOR_STATS method in Chapter 37.

Reconcile against warehouse-level consumption in comparable observation windows:

```sql
-- Replace BI_WH with the approved workload warehouse.
SELECT DATE_TRUNC('DAY', start_time) AS usage_day,
       warehouse_name,
       SUM(credits_used_compute) AS warehouse_compute_credits,
       SUM(credits_used_cloud_services) AS reported_cloud_services_credits
FROM SNOWFLAKE.ACCOUNT_USAGE.WAREHOUSE_METERING_HISTORY
WHERE warehouse_name = 'BI_WH'
  AND start_time >= DATEADD(day, -14, CURRENT_TIMESTAMP())
GROUP BY 1, 2
ORDER BY usage_day;
```

The warehouse-level view includes idle compute; reported cloud services credits are not necessarily the final billed figure after adjustments. Compare identical day/time boundaries, query mix, throughput and data volumes. A workload credit estimate must not be represented as an invoice.

### 4. Worked economics example (illustrative)

Assume equivalent daily workloads and credit rates, one-time initial cost of 120 credits, and the following ongoing costs:

| Cost component | Before (credits/day) | After (credits/day) |
|---|---:|---:|
| Warehouse compute | 100 | 70 |
| Automatic Clustering | 0 | 12 |
| Other incremental charge equivalents | 0 | 3 |
| Comparable total | 100 | 85 |

Net recurring saving: 15 credits/day. If this persists, the 120-credit initial cost is recovered in approximately eight days. This example assumes the same credit-equivalent basis; in practice translate service consumption and storage into currency using contracted rates, add initial build costs, and include acceleration and other changed services without double counting.

If daily savings are negative, a cost-driven rollout has no payback. A latency-driven rollout might still be justified by a documented SLA benefit and explicit budget approval. For Optima, model ingestion volume and overlap bounds separately from Classic maintenance charges.

### 5. Rollout and containment gates

| Gate | Evidence required | Decision |
|---|---|---|
| Candidate | Repeated important queries, scan is dominant, poor pruning measured | Compare minimal candidate expressions |
| Budget | Estimate and uncertainty, version-specific pricing, explicit stop threshold and owner | Approve pilot only |
| Validation | Same business results, comparable cache/warehouse/data, multiple representative executions | No rollout on a single improvement |
| Maintenance | Observe representative DML/backfills and completed usage windows | Compare recurring credits plus storage |
| Regression | SLA, unrelated workload, or cost exceeds approved bound | Suspend maintenance under the approved runbook; evaluate key restoration/removal |
| Approval | Data owner, application performance owner, DBRE/SRE and FinOps as appropriate | Controlled rollout and periodic review |

Do not drop an existing production key merely to try AUTO; the next-generation engine can require a distinct migration approach and the old physical layout cannot be restored by undoing DDL. Record explicit key, version, maintenance state, owner and change ID before any change. New clones of clustered tables start with Automatic Clustering suspended even when the source had it enabled; do not assume cloned behavior matches production. Run pilots only on eligible lab or approved staging objects.

**Execution status:** Static documentation and SQL review only. No Snowflake SQL, estimator, lab data, clustering operation or cost-producing service was executed. Synthetic result counts are calculated expectations; actual pruning, version, maintenance behavior and credits remain unverified in the target account.

## Official Snowflake references

- [Clustering keys and clustered tables](https://docs.snowflake.com/en/user-guide/tables-clustering-keys)
- [Automatic Clustering, Optima and billing](https://docs.snowflake.com/en/user-guide/tables-auto-reclustering)
- [ALTER TABLE](https://docs.snowflake.com/en/sql-reference/sql/alter-table)
- [SYSTEM$CLUSTERING_INFORMATION](https://docs.snowflake.com/en/sql-reference/functions/system_clustering_information)
- [SYSTEM$ESTIMATE_AUTOMATIC_CLUSTERING_COSTS](https://docs.snowflake.com/en/sql-reference/functions/system_estimate_automatic_clustering_costs)
- [AUTOMATIC_CLUSTERING_HISTORY — Account Usage](https://docs.snowflake.com/en/sql-reference/account-usage/automatic_clustering_history)
- [AUTOMATIC_CLUSTERING_HISTORY — Information Schema](https://docs.snowflake.com/en/sql-reference/functions/automatic_clustering_history)
- [QUERY_HISTORY](https://docs.snowflake.com/en/sql-reference/account-usage/query_history)
- [QUERY_ATTRIBUTION_HISTORY](https://docs.snowflake.com/en/sql-reference/account-usage/query_attribution_history)
- [WAREHOUSE_METERING_HISTORY](https://docs.snowflake.com/en/sql-reference/account-usage/warehouse_metering_history)
- [Resource monitors](https://docs.snowflake.com/en/user-guide/resource-monitors)

---

# Acceptance Criteria

The chapter is complete when you can:

- explain why clustering exists
- distinguish natural clustering from explicit clustering
- explain clustering keys
- explain that clustering does not create traditional partitions
- understand micro-partition overlap
- understand clustering depth
- use clustering information for investigation
- avoid universal clustering-depth thresholds
- identify strong clustering candidates
- identify tables that should not be clustered
- choose candidates from production workload patterns
- evaluate date/timestamp clustering
- understand high-cardinality considerations
- understand low-cardinality considerations
- evaluate multi-column clustering
- understand clustering-expression considerations
- recognize conflicting workload patterns
- distinguish clustering from Search Optimization
- explain Automatic Clustering
- explain reclustering conceptually
- understand clustering maintenance cost
- evaluate data churn
- evaluate append-heavy tables
- evaluate backfill impact
- evaluate MERGE impact
- manage clustering as a production change
- establish before/after baselines
- compare pruning improvements
- compare query runtime
- measure clustering cost
- calculate net operational value
- monitor Automatic Clustering
- investigate high clustering consumption
- identify stale clustering strategies
- avoid common clustering mistakes
- troubleshoot poor clustering
- troubleshoot high clustering cost
- execute a production clustering decision framework
- execute the clustering runbook
- execute a clustered-table incident investigation
- capture clustering evidence
- perform a hands-on clustering lab
- evaluate clustering against different query patterns
- monitor clustering over time
- integrate performance and FinOps decisions

---

## Key Takeaways

Clustering is not required simply because a Snowflake table is large.

Start with evidence:

```text
Slow / Expensive Query
        |
        v
Query Profile
        |
        v
Scan Dominates
        |
        v
Poor Pruning
        |
        v
Recurring Important Predicate
        |
        v
Candidate Clustering Key
```

Then evaluate economics:

```text
Recurring query cost savings
             -
Recurring clustering and incremental storage costs
             =
Net recurring cost savings

Evaluate one-time build cost, payback and SLA benefit separately.
```

A good clustering decision is supported by measurements such as partitions scanned, bytes scanned, execution time, query frequency, query credits, clustering credits, and SLA impact.

Do not cluster every large table, every filter column, every high-cardinality key, or every slow query.

Instead:

> Cluster only when an important recurring workload has a demonstrated pruning problem and the measured benefit justifies the maintenance cost.

After implementation, continue monitoring.

Data distribution changes.

Workloads change.

Costs change.

The best clustering strategy today may not be the best clustering strategy next year.

The next chapter is **Chapter 40 — Caching: Result, Metadata & Warehouse Cache**.
