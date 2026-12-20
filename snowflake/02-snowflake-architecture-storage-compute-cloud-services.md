# 02 — Snowflake Architecture: Storage, Compute & Cloud Services

**Status:** Canonical  
**Part:** 1 — Foundations & Architecture  
**Goal:** Understand how Snowflake processes workloads and how the storage, compute, and cloud services layers affect performance, scalability, isolation, and cost.

## Learning objectives and prerequisites

By the end of this chapter, you should be able to explain **what** Snowflake's three architecture layers do, **how** a query moves through them, **why** warehouse isolation affects concurrency and cost, and **how** to validate a small implementation safely.

**Prerequisites:** Basic SQL and Chapter 01. For the optional lab, use an isolated training account and a least-privilege role with permission to create and use warehouses. Creating or resuming compute can incur charges. All SQL here is **statically reviewed**, not live-executed during this editorial pass.

**Implementation path:** Identify the layer responsible for a workload → create isolated compute → inspect the session and warehouse state → compare query evidence → suspend or clean up lab-owned compute.

## 1. Architecture Overview

```text
                    Users / Applications
                           |
                           v
              +--------------------------+
              |     CLOUD SERVICES       |
              | Authentication           |
              | Authorization            |
              | Metadata                 |
              | Query Parsing            |
              | Query Optimization       |
              | Transaction Management   |
              +------------+-------------+
                           |
                           v
              +--------------------------+
              |         COMPUTE          |
              | Virtual Warehouses       |
              | ETL_WH / REPORTING_WH    |
              | APP_WH / ANALYTICS_WH    |
              +------------+-------------+
                           |
                           v
              +--------------------------+
              |          STORAGE         |
              | Tables                   |
              | Micro-partitions         |
              | Compressed Columnar Data |
              | Persistent Cloud Storage |
              +--------------------------+
```

The key architectural idea is that storage, compute, and cloud services are separate layers managed by Snowflake. **Why this matters:** storing more data does not require permanently running a larger query warehouse; different teams can choose compute suited to their workloads. This separation does not eliminate shared account-level constraints, data access controls, or the need for cost governance.

## 2. Storage Layer

For Snowflake-managed tables, Snowflake reorganizes loaded data into an internally optimized, compressed, columnar format and stores it in cloud storage. Snowflake manages physical organization, storage metadata, and statistics.

Users do not manually manage database files such as:

```text
/data/database01.dbf
/data/table01.dat
/data/index01.idx
```

## 3. Micro-Partitions

Snowflake automatically divides table data into micro-partitions and maintains metadata that can help determine which partitions need to be scanned.

Conceptually:

```text
Logical Table
     |
     v
Micro-partitions
     |
 +---+---+---+---+
 |   |   |   |   |
 MP1 MP2 MP3 MP4 MP5
     |
     v
Cloud Storage
```

Suppose metadata indicates:

```text
MP1  SERVICE_DATE Jan 1–5
MP2  SERVICE_DATE Jan 5–12
MP3  SERVICE_DATE Jan 12–20
MP4  SERVICE_DATE Jan 20–31
```

For:

```sql
SELECT *
FROM CLAIMS
WHERE SERVICE_DATE = '2026-01-06';
```

Snowflake may be able to prune partitions whose metadata proves they cannot contain qualifying rows. **Implementation detail:** micro-partitions are managed automatically, not user-created partitions. Their metadata can enable pruning, but selectivity, data distribution, and the shape of predicates determine how much data is skipped.

```text
MP1    MP2    MP3    MP4
 X      ✓      X      X
```

Micro-partition pruning is a core performance concept and is covered deeply later.

## 4. Compute Layer

Virtual warehouses provide compute for queries and DML.

```text
                   Shared Snowflake Data
                           |
          +----------------+----------------+
          |                |                |
          v                v                v
     INGEST_WH        REPORTING_WH      APP_WH
       MEDIUM             LARGE          SMALL
          |                |                |
       ETL jobs        BI queries      Application
```

Warehouses can access common data while providing independent compute resources. **Operational distinction:** warehouse separation helps isolate CPU/memory and warehouse queues, but it does not create separate copies of tables or bypass access controls. Each warehouse must still be monitored and cost-managed.

## 5. Workload Isolation

A shared warehouse can mix very different workload characteristics:

```text
               SHARED_WH
                   |
      +------------+-------------+
      |            |             |
     ETL        BI/Reports    Application
```

A production design may isolate them:

```text
ETL          -> ETL_WH
Reporting    -> REPORTING_WH
Application  -> APP_WH
```

This can improve workload isolation, monitoring, and cost attribution. **When to use it:** separate workloads with different latency, scheduling, or cost ownership needs. **When not to:** a tiny, infrequent workload may not justify additional warehouse management overhead.

## 6. Warehouse Scaling

Resize:

```sql
ALTER WAREHOUSE ANALYTICS_WH
SET WAREHOUSE_SIZE = 'LARGE';
```

Scale down:

```sql
ALTER WAREHOUSE ANALYTICS_WH
SET WAREHOUSE_SIZE = 'MEDIUM';
```

A larger warehouse is not automatically the correct solution for every slow query. Poor pruning, inefficient joins, queueing, spilling, or other bottlenecks may be the real cause.

## 7. Scale Up vs Scale Out

**Scale up** means increasing warehouse size:

```text
SMALL -> MEDIUM -> LARGE
```

It can help individual workloads that benefit from additional compute/memory.

**Scale out** means using multiple clusters in a multi-cluster warehouse:

```text
              REPORTING_WH
                    |
          +---------+---------+
          |         |         |
       Cluster 1 Cluster 2 Cluster 3
```

Multi-cluster warehouses primarily address concurrency. They do not guarantee that one slow query becomes faster. Availability and behavior depend on Snowflake edition and warehouse configuration; validate entitlement and cost before enabling additional clusters.

```text
Slow individual query
        |
        v
Investigate query + possible scale-up

Many queries waiting
        |
        v
Investigate concurrency + possible scale-out
```

## 8. Warehouse Lifecycle

**Illustrative administration example — not part of the hands-on lab below.** `ETL_WH` is a generic warehouse name that may already be in use. Do not run these commands in a shared or production account without confirming ownership and obtaining change approval. `MEDIUM` compute and an explicit `RESUME` can incur charges. For the runnable, isolated exercise, use the `TUTORIAL_*` warehouses in Section 17 instead.

Create:

```sql
CREATE WAREHOUSE ETL_WH
    WAREHOUSE_SIZE = 'MEDIUM'
    AUTO_SUSPEND = 60
    AUTO_RESUME = TRUE
    INITIALLY_SUSPENDED = TRUE;
```

Resume:

```sql
ALTER WAREHOUSE ETL_WH RESUME;
```

Suspend:

```sql
ALTER WAREHOUSE ETL_WH SUSPEND;
```

Inspect:

```sql
SHOW WAREHOUSES;
```

Warehouse lifecycle configuration affects both compute consumption and cache behavior. A suspended warehouse does not consume warehouse compute credits while suspended, but storage and other applicable Snowflake services may still incur charges.

## 9. Warehouse Cache

Compute nodes can cache table data locally while the warehouse remains available.

```text
First query:
Warehouse -> remote storage -> local warehouse cache

Later query:
Warehouse -> local warehouse cache where reusable
```

Aggressive suspension can reduce idle cost but can also reduce warehouse cache reuse. Treat this as a workload-specific tradeoff.

## 10. Cloud Services Layer

Cloud services coordinate activities including authentication, authorization, metadata management, query parsing/optimization, and transaction coordination. Some metadata-oriented statements can be served without the same warehouse execution path as a data-scanning query; the diagram below is a simplified model rather than a universal execution sequence.

Simplified flow:

```text
SELECT ...
    |
    v
Cloud Services
    |
    +-- Authenticate
    +-- Authorize
    +-- Parse SQL
    +-- Resolve objects
    +-- Optimize query
    |
    v
Virtual Warehouse
    |
    +-- Execute plan
    +-- Scan required data
    |
    v
Result
```

## 11. Cloud Services Are Not the Warehouse

A query can involve:

```text
Cloud Services
     +
Warehouse Compute
     +
Storage Access
```

Not every performance problem is a warehouse sizing problem. Compilation/optimization complexity and metadata-heavy activity can also matter.

## 12. Query Execution Lifecycle

For:

```sql
SELECT
    CUSTOMER_ID,
    SUM(AMOUNT)
FROM SALES
WHERE SALE_DATE >= '2026-01-01'
GROUP BY CUSTOMER_ID;
```

A simplified lifecycle is:

```text
Client
  |
  v
Cloud Services
  +-- Authentication
  +-- Authorization
  +-- Parsing
  +-- Metadata lookup
  +-- Optimization
  |
  v
Execution Plan
  |
  v
Virtual Warehouse
  +-- Determine required partitions
  +-- Reuse cached data where possible
  +-- Read remaining data
  +-- Filter
  +-- Aggregate
  |
  v
Result
```

## 13. Architecture-Based Troubleshooting

```text
                 SNOWFLAKE SLOW
                       |
        +--------------+--------------+
        |              |              |
      STORAGE        COMPUTE      CLOUD SERVICES
        |              |              |
   Poor pruning     Queueing       Compilation
   Large scans      Spilling       Metadata
   Clustering       Undersized     Optimization
   Data layout      Concurrency    High-frequency DDL
```

For compute, investigate queueing, spilling, warehouse size, concurrency, cache behavior, and query characteristics before changing capacity.

## 14. Do Not Automatically Resize

Before:

```sql
ALTER WAREHOUSE PROD_WH
SET WAREHOUSE_SIZE = 'XLARGE';
```

ask:

```text
90-second query
       |
       +-- 40 sec queueing?
       +-- billions of rows scanned?
       +-- poor pruning?
       +-- spilling?
       +-- join explosion?
       +-- compilation overhead?
       +-- warehouse contention?
```

Scale only after identifying the bottleneck.

## 15. Cost Relationship

```text
Snowflake Cost
     |
     +-- Storage
     +-- Virtual Warehouse Compute
     +-- Serverless Compute
     +-- Cloud Services
     +-- Other applicable services
```

Architecture knowledge is therefore necessary for FinOps.

## 16. Production Design Example

```text
                   SNOWFLAKE DATA
                         |
       +-----------------+-----------------+
       |                 |                 |
       v                 v                 v
    ETL_WH          REPORTING_WH         APP_WH
    MEDIUM              LARGE             SMALL
       |                 |                 |
   Pipelines         Dashboards        Application
```

Each workload can have its own size, lifecycle settings, scaling behavior, monitoring, resource controls, and cost attribution.

## 17. Hands-On Lab

**Prerequisites:** Use an isolated training account and a role authorized to create warehouses. The three warehouse names below are reserved for this chapter; verify they do not already exist before running the setup. Creating or resuming warehouses can incur compute charges. These exercises demonstrate workload isolation, not actual concurrent performance benchmarking.


```sql
CREATE WAREHOUSE TUTORIAL_ETL_WH
    WAREHOUSE_SIZE = 'XSMALL'
    AUTO_SUSPEND = 60
    AUTO_RESUME = TRUE
    INITIALLY_SUSPENDED = TRUE;

CREATE WAREHOUSE TUTORIAL_REPORTING_WH
    WAREHOUSE_SIZE = 'XSMALL'
    AUTO_SUSPEND = 60
    AUTO_RESUME = TRUE
    INITIALLY_SUSPENDED = TRUE;

CREATE WAREHOUSE TUTORIAL_APP_WH
    WAREHOUSE_SIZE = 'XSMALL'
    AUTO_SUSPEND = 60
    AUTO_RESUME = TRUE
    INITIALLY_SUSPENDED = TRUE;
```

Inspect and switch compute:

```sql
SHOW WAREHOUSES;

USE WAREHOUSE TUTORIAL_ETL_WH;
SELECT CURRENT_USER(), CURRENT_ROLE(), CURRENT_WAREHOUSE();

USE WAREHOUSE TUTORIAL_REPORTING_WH;
SELECT CURRENT_WAREHOUSE();
```

This demonstrates:

```text
Same Data
Different Compute
```

## 18. Cleanup

**Safety:** Verify that each warehouse was created by this lab and is not used by another learner or application. Do not drop shared warehouses. Run cleanup only after the exercise is complete.

```sql
DROP WAREHOUSE IF EXISTS TUTORIAL_ETL_WH;
DROP WAREHOUSE IF EXISTS TUTORIAL_REPORTING_WH;
DROP WAREHOUSE IF EXISTS TUTORIAL_APP_WH;
```

## Worked example: why a filtered query can be faster

Suppose a claims table contains years of service dates. A report needs only one day. Snowflake uses micro-partition metadata to decide which partitions *might* contain matching dates. If partitions have useful date ranges, it can avoid reading irrelevant data; this is **pruning**. Pruning is not guaranteed merely because a `WHERE` clause exists—data distribution and predicate shape matter.

After pruning, a virtual warehouse performs the scan, filtering, joins, and aggregation. The cloud services layer coordinates compilation and metadata. Consequently, a slow report can reflect inefficient SQL or data layout rather than insufficient warehouse size.

**How to verify:** Open Query Profile for a representative query and compare partitions scanned versus total partitions, bytes scanned, elapsed time, queueing, and spilling. Compare repeated executions carefully: persisted result reuse and warehouse caching can change timings.

**Production decision:** Improve selective predicates and join logic first. Consider a larger warehouse for resource-bound queries and multi-cluster compute for sustained concurrency, subject to edition and cost controls.

## Guided implementation: observe the architecture

The following exercise is deliberately small. It does **not** benchmark concurrency or prove that one warehouse size is better than another.

**Step 1 — Confirm the session before creating anything.**

```sql
SELECT CURRENT_ACCOUNT_NAME(), CURRENT_USER(), CURRENT_ROLE(), CURRENT_WAREHOUSE();
SHOW WAREHOUSES;
```

**Why:** Confirm the training account, authorized role, and absence of naming conflicts. If any `TUTORIAL_*` warehouse already belongs to another user or process, choose different names rather than replacing it.

**Step 2 — Create three independent X-Small warehouses** using the isolated lab statements in Section 17. Each warehouse provides a separate compute pool but no separate copy of the underlying data.

**Step 3 — Select compute and inspect the active context.**

```sql
USE WAREHOUSE TUTORIAL_ETL_WH;
SELECT CURRENT_WAREHOUSE() AS ACTIVE_WAREHOUSE;

USE WAREHOUSE TUTORIAL_REPORTING_WH;
SELECT CURRENT_WAREHOUSE() AS ACTIVE_WAREHOUSE;
```

**Expected result:** The first statement returns `TUTORIAL_ETL_WH` and the second returns `TUTORIAL_REPORTING_WH`. This verifies session selection, **not** that two workloads ran concurrently.

**Step 4 — Inspect warehouse configuration.**

```sql
SHOW WAREHOUSES;
```

Review warehouse size, state, and auto-suspend configuration for the three lab objects. A warehouse can be created suspended and later resume when a query needs compute.

**Step 5 — Diagnose a real slow query without guessing.**

In Snowsight Query History, open an authorized representative query and inspect its Query Profile. Record total duration, queueing, partitions scanned versus total, bytes scanned, and spilling. Compare runs with similar inputs and cache conditions. A large partition scan suggests different work from long queueing; only resize after identifying the dominant bottleneck.

**Step 6 — Clean up** using Section 18, after confirming that these are your own lab warehouses. Never drop an existing application warehouse merely because its name resembles a tutorial object.

## Production implementation checklist

- **Identity and privileges:** Use dedicated workload roles and grant only required warehouse `USAGE` and object access.
- **Cost:** Select appropriate warehouse size, auto-suspend, and monitoring. Multiple active warehouses can increase consumption; multi-cluster scale-out adds potential compute cost.
- **Performance:** Diagnose partition pruning, queueing, spill, compilation, and query shape independently before changing size or cluster count.
- **Isolation:** Separate ingestion, reporting, and latency-sensitive application compute when justified by workload evidence.
- **Observability:** Use Query Profile and authorized recent query history for active incidents; treat delayed account usage views as historical evidence.
- **Change management:** Test changes in non-production, record before/after latency and credit use, and define a rollback to the previous warehouse configuration.

## Validation and review status

| Gate | Status |
|---|---|
| Concept and architecture explanation | Documentation reviewed |
| Implementation examples and expected behavior | Statically reviewed |
| Live Snowflake SQL execution | Deferred |
| Workload-specific performance and cost benchmark | Not performed |
| Production change approval | Not implied |

## Production Takeaways

- Storage and compute are separated.
- Virtual warehouses provide independent compute and enable workload isolation.
- Micro-partition pruning is central to scan efficiency.
- Scale up and scale out solve different problems.
- A slow query does not automatically mean the warehouse is too small.
- Architecture, performance, and cost are tightly connected.

## Technical references

- Key concepts: https://docs.snowflake.com/en/user-guide/intro-key-concepts
- Virtual warehouses: https://docs.snowflake.com/en/user-guide/warehouses
- Query performance: https://docs.snowflake.com/en/user-guide/performance-query-warehouse
- Storage optimization: https://docs.snowflake.com/en/user-guide/performance-query-storage
