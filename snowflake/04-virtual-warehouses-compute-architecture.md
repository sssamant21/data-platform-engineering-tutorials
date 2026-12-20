# 04 — Virtual Warehouses & Compute Architecture

**Status:** Canonical  
**Part:** 1 — Foundations & Architecture  
**Goal:** Understand virtual warehouses, sizing, lifecycle, concurrency, caching, workload isolation, performance, and cost implications.

A Snowflake virtual warehouse is a cluster of compute resources used to execute queries and DML. Warehouses can be resized, suspended, and resumed independently of persistent table storage.

## Learning objectives and prerequisites

By the end of this chapter, you should be able to explain what virtual warehouses provide, distinguish **scale up** from **scale out**, choose auto-suspend settings, compare warehouse caching with persisted query results, and validate compute changes using operational evidence.

**Prerequisites:** Chapters 01–03, basic Snowflake SQL, and access to an isolated training account. To run the optional lab, use a role with the required `CREATE WAREHOUSE`, `USAGE`, and warehouse-management privileges. Warehouse starts and queries can incur credits. Multi-cluster warehouses require **Enterprise Edition or higher**. The SQL in this chapter is statically reviewed; live execution is deferred.

**Implementation flow:** Inspect identity and existing warehouses → create a uniquely named X-Small lab warehouse → verify its properties → demonstrate lifecycle and optional resizing → restore the baseline → suspend and safely clean up.

## 1. What Is a Virtual Warehouse?

```text
                  Snowflake Storage
                         |
        +----------------+----------------+
        |                |                |
        v                v                v
      ETL_WH       REPORTING_WH         APP_WH
        |                |                |
   Data Loading      Analytics       Application
```

Independent compute is one of Snowflake's core workload-isolation mechanisms.

## 2. Warehouse Sizes

Snowflake provides warehouse sizes from X-Small upward.

```text
X-Small
   |
 Small
   |
 Medium
   |
 Large
   |
 X-Large
   |
2X-Large
   |
...
```

For **first-generation (Gen1) standard warehouses**, each full size step generally doubles both the available compute resources and the credit rate. **Do not assume this table describes every warehouse generation or type**: Gen2 and other warehouse configurations can have different pricing and resource characteristics. Consult the current service consumption table for your account and region.

Example:

```sql
CREATE WAREHOUSE ETL_WH
    WAREHOUSE_SIZE = 'MEDIUM';
```

## 3. Create a Production-Style Warehouse

**Illustrative only — do not execute this generic `ETL_WH` example in a shared account.** The warehouse name might already be used by an application, and a Medium warehouse can incur significant credits if resumed. Use the isolated `TUTORIAL_COMPUTE_WH` lab in Section 22 instead. `CREATE WAREHOUSE` requires appropriate account-level privileges.


```sql
CREATE WAREHOUSE ETL_WH
    WAREHOUSE_SIZE = 'MEDIUM'
    AUTO_SUSPEND = 300
    AUTO_RESUME = TRUE
    INITIALLY_SUSPENDED = TRUE;
```

Inspect and select it:

```sql
SHOW WAREHOUSES LIKE 'ETL_WH';
USE WAREHOUSE ETL_WH;
SELECT CURRENT_WAREHOUSE();
```

## 4. Warehouse Lifecycle

```text
Created
   |
   v
Suspended
   |
   v
Resumed
   |
   v
Running
   |
   v
Suspended
```

The following commands are **administration examples**, not instructions to change a production warehouse. Resuming and resizing can increase costs; confirm ownership and obtain change approval first.

```sql
ALTER WAREHOUSE ETL_WH RESUME;
ALTER WAREHOUSE ETL_WH SUSPEND;

ALTER WAREHOUSE ETL_WH
SET WAREHOUSE_SIZE = 'LARGE';
```

Warehouses can be resized without first suspending them.

## 5. Auto-Suspend

```sql
ALTER WAREHOUSE ETL_WH
SET AUTO_SUSPEND = 300;
```

Conceptually:

```text
No warehouse activity
       |
       v
Wait configured period
       |
       v
Suspend warehouse
```

Auto-suspend is one of the simplest controls for reducing idle warehouse compute.

## 6. Auto-Resume

```sql
ALTER WAREHOUSE ETL_WH
SET AUTO_RESUME = TRUE;
```

```text
Warehouse suspended
       |
       v
Eligible query arrives
       |
       v
Warehouse resumes
       |
       v
Query executes
```

## 7. Do Not Set Auto-Suspend Blindly

An aggressively short suspend interval can create a pattern like:

```text
Query
 |
Warehouse starts
 |
Query completes
 |
Warehouse suspends
 |
Next query
 |
Warehouse starts again
```

This can reduce warehouse-cache reuse and can repeatedly trigger minimum billing on warehouse starts. Choose lifecycle settings according to workload patterns.

Examples:

```text
ETL batch warehouse
-> aggressive suspension may make sense

Interactive BI warehouse
-> balance cache reuse against idle cost

Always-active application
-> different lifecycle requirements
```

## 8. Warehouse Billing

Warehouse compute is billed using Snowflake credits. For standard sizes, the rate approximately doubles at each size step:

```text
X-Small    1x
Small      2x
Medium     4x
Large      8x
X-Large   16x
```

For standard warehouses, usage is generally billed per second with a **60-second minimum each time a warehouse starts**. The size multipliers above illustrate **Gen1 standard** credit rates, not universal pricing for Gen2 or other compute types. Check the current Snowflake service consumption table and your contract for applicable rates.

## 9. Scale Up

```text
MEDIUM
   |
   v
LARGE
```

```sql
ALTER WAREHOUSE ANALYTICS_WH
SET WAREHOUSE_SIZE = 'LARGE';
```

Scale up when evidence shows that an individual workload can benefit from additional compute/memory.

Do not assume:

```text
Slow query = need larger warehouse
```

## 10. Diagnose Before Scaling

```text
Slow Query
   |
   +-- Poor partition pruning
   +-- Huge table scan
   +-- Join explosion
   +-- Memory spilling
   +-- Query queueing
   +-- High concurrency
   +-- Complex SQL
   +-- Warehouse undersized
```

Warehouse resizing addresses only some of these causes.

## 11. Scale Out

Concurrency can produce queueing:

```text
                  REPORTING_WH
                       |
       +---------------+---------------+
       |               |               |
    Query 1         Query 2         Query N
```

Multi-cluster warehouses can add clusters for concurrency:

```text
                REPORTING_WH
                     |
        +------------+------------+
        |            |            |
    Cluster 1    Cluster 2    Cluster 3
```

This is scale out.

## 12. Scale Up vs Scale Out

| Problem | Investigate / Consider |
|---|---|
| Individual query needs more resources | Query profile, then possible scale up |
| Memory spilling | Query design and possible scale up |
| Many concurrent queries | Concurrency and possible scale out |
| Queries queueing | Workload isolation / multi-cluster |
| Poor pruning | Query/data access pattern |
| Bad join | Query correction |
| Idle cost | Lifecycle configuration |

```text
Performance problem
       |
       +-- Query resource problem
       |       |
       |       +--> Scale UP?
       |
       +-- Concurrency problem
               |
               +--> Scale OUT?
```

## 13. Multi-Cluster Warehouse

Example:

```sql
CREATE WAREHOUSE REPORTING_WH
    WAREHOUSE_SIZE = 'MEDIUM'
    MIN_CLUSTER_COUNT = 1
    MAX_CLUSTER_COUNT = 3
    SCALING_POLICY = 'STANDARD'
    AUTO_SUSPEND = 300
    AUTO_RESUME = TRUE
    INITIALLY_SUSPENDED = TRUE;
```

**Enterprise Edition or higher is required.** This is an illustrative configuration, not part of the lab. Each additional running cluster can consume additional compute credits. Snowflake documentation also states that **newly created multi-cluster warehouses enable Query Acceleration Service by default**; check `ENABLE_QUERY_ACCELERATION` and its potential charges when reviewing the configuration. Do not enable multi-cluster or QAS in production without a workload justification, cost controls, and approval.

## 14. Scaling Policies

Multi-cluster warehouses support policies including:

```text
STANDARD
ECONOMY
```

At a high level, STANDARD favors responsiveness to queueing, while ECONOMY favors conserving credits by requiring more sustained workload before additional clusters remain active. Validate exact current behavior in Snowflake documentation.

## 15. Warehouse Cache

```text
Query 1
   |
   v
Warehouse
   |
   +----> Remote Storage
              |
              v
          Local Cache

Query 2
   |
   v
Warehouse
   |
   +----> Local Cache where reusable
```

Repeated workloads can benefit when needed data remains cached.

## 16. Result Cache vs Warehouse Cache

These are different:

```text
Persisted query result
    |
Previously computed query result may be reused
```

versus:

```text
Warehouse cache
    |
Table data cached on warehouse compute
```

A query can sometimes reuse a persisted result without substantial warehouse execution. Warehouse cache instead reduces remote data reads during warehouse execution.

## 17. Workload Isolation

Anti-pattern:

```text
                  PROD_WH
                     |
     +---------------+---------------+
     |               |               |
   ETL jobs      BI reports       Application
```

Better when isolation is required:

```text
                 Shared Snowflake Data
                          |
          +---------------+---------------+
          |               |               |
          v               v               v
       ETL_WH       REPORTING_WH        APP_WH
          |               |               |
      Pipelines       BI users        Application
```

Each can have independent size, scaling, auto-suspend, monitoring, cost attribution, and resource controls.

## 18. Warehouse Monitoring

Inspect configuration:

```sql
SHOW WAREHOUSES;
```

**Access prerequisite:** The `SNOWFLAKE.ACCOUNT_USAGE` views below require appropriate monitoring privileges, commonly through imported privileges on the `SNOWFLAKE` database or an applicable database role. They are not automatically available to every training role.

Historical usage:

```sql
SELECT
    START_TIME,
    END_TIME,
    WAREHOUSE_NAME,
    CREDITS_USED,
    CREDITS_USED_COMPUTE,
    CREDITS_USED_CLOUD_SERVICES
FROM SNOWFLAKE.ACCOUNT_USAGE.WAREHOUSE_METERING_HISTORY
WHERE START_TIME >= DATEADD('day', -7, CURRENT_TIMESTAMP())
ORDER BY START_TIME DESC;
```

**Freshness limitation:** `ACCOUNT_USAGE` has ingestion latency. Recent warehouse credits may not appear immediately, so do not use this query alone for real-time cost or incident decisions. `CREDITS_USED` includes compute and cloud-services credits and should not be added to those component columns again.

## 19. Detect Query Queueing

This `ACCOUNT_USAGE.QUERY_HISTORY` query is a **historical** queueing check, not a live queue-depth monitor. Its ingestion latency means the last-hour filter may miss queries that have just completed. For active incidents, corroborate with Snowsight Query History and warehouse load/queueing metrics available to your role.

```sql
SELECT
    QUERY_ID,
    WAREHOUSE_NAME,
    TOTAL_ELAPSED_TIME,
    EXECUTION_TIME,
    QUEUED_OVERLOAD_TIME,
    QUEUED_PROVISIONING_TIME,
    BYTES_SCANNED
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE START_TIME >= DATEADD('hour', -1, CURRENT_TIMESTAMP())
ORDER BY START_TIME DESC;
```

Useful fields include:

```text
TOTAL_ELAPSED_TIME
EXECUTION_TIME
QUEUED_OVERLOAD_TIME
QUEUED_PROVISIONING_TIME
```

Queueing and execution time should be separated before deciding on remediation.

## 20. Operational Troubleshooting Flow

```text
Slow workload
     |
     v
Are queries queued?
     |
 +---+---+
 |       |
YES      NO
 |       |
 v       v
Check    Check Query Profile
concurrency       |
                  +-- Scan volume
                  +-- Pruning
                  +-- Join explosion
                  +-- Spill
                  +-- Execution operators
```

If queueing dominates:

```text
Queueing
   |
   +-- Too much concurrency?
   +-- Workloads sharing warehouse?
   +-- Warehouse provisioning/resizing?
   +-- Multi-cluster appropriate?
```

If execution dominates:

```text
Execution
   |
   +-- Poor pruning?
   +-- Large scans?
   +-- Spill?
   +-- Bad joins?
   +-- Warehouse too small?
```

## 21. Production Example

```text
                     SNOWFLAKE DATA
                           |
       +-------------------+-------------------+
       |                   |                   |
       v                   v                   v
    INGEST_WH         ANALYTICS_WH          APP_WH
     MEDIUM               LARGE              SMALL
       |                   |                   |
     Batch             BI / Ad Hoc          API/App
```

There is no universal warehouse size.

```text
Workload
   +
Concurrency
   +
Latency requirement
   +
Memory requirement
   +
Cost objective
   =
Sizing decision
```

## 22. Hands-On Lab

### Why this implementation matters

A virtual warehouse supplies compute to execute SQL; creating or switching warehouses does not duplicate persistent tables. This lab demonstrates how to manage compute independently from storage and how to confirm the active warehouse. It does **not** prove that a larger warehouse is faster or that multi-cluster concurrency improves performance.

**Before starting, inspect your session and any name conflict:**

```sql
SELECT CURRENT_ACCOUNT_NAME(), CURRENT_USER(), CURRENT_ROLE(), CURRENT_WAREHOUSE();
SHOW WAREHOUSES LIKE 'TUTORIAL_COMPUTE_WH';
```

If the warehouse already exists and is not exclusively yours, stop and choose a different lab name. Do not resize or drop it.


**Prerequisites:** Use a dedicated training account and a role with warehouse creation/alteration privileges. This chapter uses `TUTORIAL_COMPUTE_WH` to avoid colliding with Chapter 01's `TUTORIAL_WH`. Verify that the name is unused before setup. The temporary resize from XSMALL to SMALL is for demonstration and may change compute cost; the lab returns the warehouse to XSMALL before suspending it.


```sql
CREATE WAREHOUSE TUTORIAL_COMPUTE_WH
    WAREHOUSE_SIZE = 'XSMALL'
    AUTO_SUSPEND = 60
    AUTO_RESUME = TRUE
    INITIALLY_SUSPENDED = TRUE;

SHOW WAREHOUSES LIKE 'TUTORIAL_COMPUTE_WH';

USE WAREHOUSE TUTORIAL_COMPUTE_WH;

SELECT
    CURRENT_WAREHOUSE(),
    CURRENT_DATABASE(),
    CURRENT_SCHEMA();

ALTER WAREHOUSE TUTORIAL_COMPUTE_WH
SET WAREHOUSE_SIZE = 'SMALL';

SHOW WAREHOUSES LIKE 'TUTORIAL_COMPUTE_WH';

ALTER WAREHOUSE TUTORIAL_COMPUTE_WH
SET WAREHOUSE_SIZE = 'XSMALL';

ALTER WAREHOUSE TUTORIAL_COMPUTE_WH SUSPEND;
```

## 23. Validation, troubleshooting, and cleanup

### Expected lab evidence

After the `USE WAREHOUSE` statement, `CURRENT_WAREHOUSE()` should return `TUTORIAL_COMPUTE_WH`. `SHOW WAREHOUSES LIKE 'TUTORIAL_COMPUTE_WH'` should show the configured size and suspension settings; after resizing to `SMALL`, confirm the size changed, then verify it returns to `XSMALL` before cleanup.

For a production workload, collect baseline and after-change evidence rather than relying on a successful `ALTER WAREHOUSE` statement. Compare query execution time, queued time, spill, scanned partitions, concurrency, and credits over representative periods.

### Troubleshooting

- **Insufficient privileges:** Check the active role and warehouse ownership/management grants; do not switch to `ACCOUNTADMIN` as a routine workaround.
- **Warehouse does not resume:** Check `AUTO_RESUME`, suspension state, permissions, and resource monitor restrictions.
- **Queries remain slow after resize:** Examine query profile, join expansion, pruning, spilling, and compilation; a larger warehouse cannot correct an inefficient query.
- **Costs increase unexpectedly:** Check repeated resume cycles, running clusters, warehouse generation, Query Acceleration Service, and account usage metering.

### Cleanup

**Safety:** Drop only the warehouse created for this chapter after verifying it is not used by another learner or application. If setup failed because the name already existed, do not run this cleanup against the pre-existing warehouse.

```sql
DROP WAREHOUSE IF EXISTS TUTORIAL_COMPUTE_WH;
```

## Worked example: diagnose a slow dashboard

A dashboard query takes 90 seconds. Before resizing its warehouse, separate **queue time** from **execution time**. If 60 seconds were spent queued, the main issue may be competing queries, provisioning, or concurrency. If execution consumed nearly all 90 seconds, inspect the Query Profile for large scans, poor pruning, join multiplication, and local or remote spilling.

**Scale up** means increasing compute resources per warehouse cluster; it may help memory- or compute-intensive individual queries. **Scale out** means adding clusters to a multi-cluster warehouse; it primarily helps concurrent workloads. Neither fixes an incorrect join or unnecessarily broad scan.

**Expected behavior:** Auto-resume starts a suspended warehouse when eligible work arrives, while auto-suspend stops idle compute after the configured interval. Frequent suspend/resume cycles can affect cache reuse and introduce startup delay. Evaluate cost and latency together.

**Production connection:** Tag queries, monitor warehouse metering and queueing trends, use resource monitors where appropriate, and obtain change approval before resizing shared production compute.

## Production implementation checklist

- **Access control:** Use dedicated warehouse roles and least privilege. Separate data-object grants from warehouse compute privileges.
- **Sizing:** Measure representative queries before and after resizing; do not infer optimal sizing from warehouse size alone.
- **Concurrency:** Use workload isolation or Enterprise Edition multi-cluster warehouses when queueing evidence supports it.
- **Billing:** Consider the per-start minimum, auto-suspend trade-offs, additional clusters, QAS, and the applicable warehouse generation.
- **Operations:** Monitor queueing, spilling, credits, warehouse state, and application latency. Document rollback to the prior size and settings.
- **Change safety:** Obtain approval before altering shared warehouses; run examples only in a dedicated lab.

## Review and execution status

- **Concepts and references:** Reviewed and expanded using current official Snowflake documentation.
- **SQL:** Static editorial review; no live execution in this pass.
- **Performance claims:** Illustrative only; no benchmark or account-specific cost measurement performed.
- **Production certification:** Requires environment-specific validation and change approval.

## Production Takeaways

- Separate workloads where isolation matters.
- Use auto-suspend and auto-resume deliberately.
- Do not resize simply because a query is slow.
- Scale up primarily for per-query resource requirements.
- Scale out when concurrency is the bottleneck.
- Check queueing, pruning, spilling, joins, and Query Profile before changing compute.
- Monitor credit usage alongside performance.

## Technical references

- Warehouse overview, Gen1/Gen2 distinctions, and billing: https://docs.snowflake.com/en/user-guide/warehouses-overview
- Warehouse considerations: https://docs.snowflake.com/en/user-guide/warehouses-considerations
- Multi-cluster warehouses, Enterprise Edition, and Query Acceleration Service defaults: https://docs.snowflake.com/en/user-guide/warehouses-multicluster
- Compute cost: https://docs.snowflake.com/en/user-guide/cost-understanding-compute
- Query history: https://docs.snowflake.com/en/sql-reference/account-usage/query_history
- Warehouse metering history: https://docs.snowflake.com/en/sql-reference/account-usage/warehouse_metering_history
