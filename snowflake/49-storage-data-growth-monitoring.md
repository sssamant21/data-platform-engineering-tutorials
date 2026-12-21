# 49 — Storage & Data Growth Monitoring

**Review status** — Editorial, technical and static SQL review completed. Live Snowflake execution remains deferred.

## Learning objectives and prerequisites

Calculate daily account growth, identify the databases and tables driving it, and distinguish retained storage from new ingestion. Use these measurements to forecast cost exposure and decide which owner should investigate.

You need SQL joins, date arithmetic and access to the relevant Snowflake metadata. Sections 5–38 use read-only queries and a session time zone setting. Section 112 creates a monitoring table. Sections 125–144 use a separate sandbox and include destructive cleanup. Run only the examples appropriate to your environment.

## Overview

Snowflake separates compute from storage, but storage still requires active operational monitoring.

A production Snowflake environment continuously changes because of:

- new data ingestion
- table growth
- historical retention
- Time Travel
- Fail-safe
- transient and temporary data
- zero-copy clones
- dropped objects
- deleted or updated rows
- staging files
- replication
- application growth
- development and test activity

Storage monitoring should therefore answer more than:

> How much storage are we using?

A production DBRE/SRE or platform team should be able to answer:

```text
How much storage do we have?
How quickly is it growing?
Which databases are growing?
Which tables are responsible?
Is growth expected?
What changed?
How much is active data?
How much is historical retention?
Are temporary or transient objects contributing?
Are stages accumulating files?
Are clones being interpreted correctly?
Will current growth become a cost or operational problem?
```

The operational model is:

```text
Snowflake Storage
       |
       +---- Database storage
       +---- Table storage
       +---- Active data
       +---- Time Travel
       +---- Fail-safe
       +---- Stages
       +---- Clones
       +---- Replication
       +---- Temporary/transient data
       |
       v
Storage Baseline
       |
       v
Growth Trend
       |
       v
Attribution
       |
       v
Forecast
       |
       v
Capacity + Cost Decision
```

This chapter covers:

- account-level storage
- database-level storage
- table-level storage
- active bytes
- Time Travel bytes
- Fail-safe bytes
- historical storage
- deleted-object considerations
- transient and temporary objects
- zero-copy cloning
- stage storage
- storage growth baselines
- growth rates
- growth anomalies
- top-growing databases
- top-growing tables
- ingestion correlation
- retention analysis
- forecasting
- capacity planning
- dashboards
- alerts
- troubleshooting
- production runbooks
- hands-on monitoring lab

---

# Part 1 — Why Storage Monitoring Matters

## 1. Storage Is Not Static

Production datasets generally grow over time.

For example:

```text
January   20 TB
February  23 TB
March     27 TB
April     33 TB
```

This is not automatically a problem.

The important questions are:

```text
Is the growth expected?
What is causing it?
Is the growth sustainable?
```

---

# Part 2 — Storage Monitoring Dimensions

## 2. Monitor at Multiple Levels

Storage should be observed at:

```text
Account
   |
   +---- Database
   |       |
   |       +---- Schema
   |              |
   |              +---- Table
   |
   +---- Stage
   +---- Historical retention
   +---- Replication-related storage
```

Account-level totals alone are not sufficient for troubleshooting.

---

# Part 3 — Storage Categories

## 3. Understand What You Are Measuring

Depending on the current Snowflake metadata interface, storage may be represented through categories such as:

```text
Active storage
Time Travel storage
Fail-safe storage
Stage storage
```

Exact fields and semantics depend on the Snowflake view being queried.

Always validate current Snowflake documentation before operationalizing storage calculations.

---

# Part 4 — ACCOUNT_USAGE

## 4. Historical Storage Telemetry

Use a dedicated reporting session set to UTC. Choose the source that matches the question. These Account Usage delays can affect the newest observations.

| View | Measurement | Maximum documented delay |
|---|---|---:|
| STORAGE_USAGE | Account daily averages by category | 2 hours |
| DATABASE_STORAGE_USAGE_HISTORY | Daily averages by database ID | 3 hours |
| TABLE_STORAGE_METRICS | Current storage ownership, including retained dropped objects | 90 minutes |
| STAGE_STORAGE_USAGE_HISTORY | Daily average across internal stages | 2 hours |

Use an approved role with read access to the required views. Check the latest available date and the collection job before interpreting an empty result. For repeatable daily reports, run after 03:00 UTC and confirm the previous date is present.

---

# Part 5 — INFORMATION_SCHEMA

## 5. Object-Level Metadata

`INFORMATION_SCHEMA` provides metadata scoped primarily around database objects.

It can help answer questions such as:

```text
What tables exist?
What schemas exist?
How many rows are reported?
What is the reported table size?
What table type is this?
When was it created?
```

Example:

```sql
SELECT
    table_catalog,
    table_schema,
    table_name,
    table_type,
    row_count,
    bytes
FROM my_database.information_schema.tables
WHERE table_schema <> 'INFORMATION_SCHEMA'
ORDER BY bytes DESC NULLS LAST
LIMIT 100;
```

Replace `my_database` with an accessible database. BYTES estimates bytes accessed by a scan. Use TABLE_STORAGE_METRICS to investigate physical storage ownership, especially when clones share data.

---

# Part 6 — Account Storage Usage

## 6. Account-Level Trend

Compare consecutive daily averages. This example measures table bytes including Time Travel, Fail-safe as a separate component, and internal stages. Track hybrid row-store and archive categories separately where applicable. The subtotal below is scoped to three fields and cannot establish the final invoice.

```sql
ALTER SESSION SET TIMEZONE = 'UTC';

WITH daily AS (
    SELECT usage_date, storage_bytes, failsafe_bytes, stage_bytes,
           storage_bytes + failsafe_bytes + stage_bytes AS tracked_bytes
    FROM SNOWFLAKE.ACCOUNT_USAGE.STORAGE_USAGE
    WHERE usage_date >= DATEADD(day, -31, CURRENT_DATE())
      AND usage_date < CURRENT_DATE()
)
SELECT d.usage_date, d.storage_bytes, d.failsafe_bytes, d.stage_bytes,
       d.tracked_bytes, p.tracked_bytes AS previous_bytes,
       d.tracked_bytes - p.tracked_bytes AS growth_bytes,
       ROUND(100 * (d.tracked_bytes - p.tracked_bytes)
             / NULLIF(p.tracked_bytes, 0), 2) AS growth_pct
FROM daily d
LEFT JOIN daily p ON p.usage_date = DATEADD(day, -1, d.usage_date)
WHERE d.usage_date >= DATEADD(day, -30, CURRENT_DATE())
ORDER BY d.usage_date DESC;
```

The date join leaves growth unknown after a gap. A zero baseline permits an absolute change but leaves percentage growth undefined. Check for missing dates separately because an absent current day produces no row. Adding daily averages across dates would measure byte-days. Never add Time Travel again to STORAGE_BYTES.

---

# Part 7 — Why Account-Level Storage Matters

## 7. Detect Global Change

Suppose normal growth is:

```text
+100 GB/day
```

but suddenly becomes:

```text
+3 TB/day
```

The account-level signal tells you something changed.

It does not tell you the root cause.

---

# Part 8 — Storage Growth Rate

## 8. Basic Calculation

Conceptually:

```text
Growth =
Current Storage - Previous Storage
```

Percentage growth:

```text
Growth % =
(Current - Previous)
--------------------
Previous
× 100
```

---

# Part 9 — Daily Growth

## 9. Example

```text
Yesterday = 100 TB
Today     = 102 TB
```

Daily growth:

```text
2 TB/day
```

Daily growth rate:

```text
2%
```

Whether that is healthy depends on workload expectations.

---

# Part 10 — Growth Is More Important Than Size Alone

## 10. Example

Database A:

```text
Size   = 100 TB
Growth = 0.1 TB/day
```

Database B:

```text
Size   = 10 TB
Growth = 2 TB/day
```

Database B deserves greater immediate attention even though it is much smaller.

---

# Part 11 — Database Storage

## 11. Attribute Growth

Rank changes in average database bytes, including Time Travel, over seven calendar days. Show Fail-safe separately. Run in the UTC session from section 6.

```sql
WITH observations AS (
    SELECT usage_date, database_id, database_name, deleted,
           average_database_bytes, average_failsafe_bytes
    FROM SNOWFLAKE.ACCOUNT_USAGE.DATABASE_STORAGE_USAGE_HISTORY
    WHERE usage_date IN (DATEADD(day, -1, CURRENT_DATE()),
                         DATEADD(day, -8, CURRENT_DATE()))
)
SELECT d.database_id, d.database_name, d.deleted, d.usage_date,
       d.average_database_bytes AS current_bytes,
       p.average_database_bytes AS prior_bytes,
       d.average_database_bytes - p.average_database_bytes AS growth_7d_bytes,
       d.average_failsafe_bytes - p.average_failsafe_bytes AS failsafe_change_bytes
FROM observations d
LEFT JOIN observations p ON p.database_id = d.database_id
    AND p.usage_date = DATEADD(day, -7, d.usage_date)
WHERE d.usage_date = DATEADD(day, -1, CURRENT_DATE())
ORDER BY growth_7d_bytes DESC NULLS LAST;
```

Use IDs so a recreated database cannot inherit the old baseline. Check unmatched current IDs for new databases or missing history. This ranking starts with yesterday’s inventory. Review prior-only IDs separately for dropped databases before reconciling account changes.

---

# Part 12 — Database Growth Trend

## 12. Monitor Over Time

For each important database track:

```text
Current size
1-day change
7-day change
30-day change
Growth %
```

This provides both current state and direction.

---

# Part 13 — Database Growth Example

## 13. Baseline

```text
PROD_APP_DB

Week 1 = 20 TB
Week 2 = 21 TB
Week 3 = 22 TB
Week 4 = 23 TB
```

Expected growth:

```text
~1 TB/week
```

Then:

```text
Week 5 = 35 TB
```

This is an anomaly.

---

# Part 14 — Top Databases by Storage

## 14. Inventory

A useful dashboard should show:

```text
Database       Storage
-------------  -------
PROD_DB        100 TB
ANALYTICS_DB    50 TB
ARCHIVE_DB      40 TB
DEV_DB           8 TB
```

But this is only one view.

---

# Part 15 — Top Databases by Growth

## 15. More Actionable

```text
Database       7-Day Growth
-------------  ------------
DEV_DB         +5 TB
PROD_DB        +3 TB
ANALYTICS_DB   +1 TB
ARCHIVE_DB     +0.1 TB
```

Now `DEV_DB` becomes operationally interesting.

---

# Part 16 — Table-Level Storage

## 16. Find the Actual Objects

Use SNOWFLAKE.ACCOUNT_USAGE.TABLE_STORAGE_METRICS for the current breakdown. ID identifies a table version. CLONE_GROUP_ID identifies its oldest clone ancestor. DELETED distinguishes dropped or replaced versions that can still own storage. Preserve these rows during reconciliation.

RETAINED_FOR_CLONE_BYTES can include data referenced by WORM backups. Confirm the dependency before attributing all retained bytes to development clones. Hybrid tables require separate telemetry. For historical comparisons, start collecting snapshots as described in section 112.

---

# Part 17 — Table Storage Metrics

## 17. Operational Questions

Table-level telemetry should help answer:

```text
Which tables are largest?
Which tables are growing fastest?
How much active data exists?
How much historical storage exists?
Are dropped tables still represented?
What table type is involved?
```

---

# Part 18 — Largest Tables

## 18. Example Pattern

Conceptually:

```sql
SELECT
    table_catalog,
    table_schema,
    table_name,
    active_bytes
FROM SNOWFLAKE.ACCOUNT_USAGE.TABLE_STORAGE_METRICS
WHERE deleted = FALSE AND active_bytes > 0
ORDER BY active_bytes DESC
LIMIT 100;
```

This ranks live objects by active bytes. A large stable table can rank first even when another table accounts for the entire increase.

---

# Part 19 — Convert Bytes to Useful Units

## 19. Human-Readable Storage

For operational reporting:

```text
KiB = bytes / 1024
MiB = bytes / 1024^2
GiB = bytes / 1024^3
TiB = bytes / 1024^4
```

Example:

```sql
SELECT
    table_catalog,
    table_schema,
    table_name,
    active_bytes / POWER(1024, 3) AS active_gib
FROM SNOWFLAKE.ACCOUNT_USAGE.TABLE_STORAGE_METRICS
WHERE deleted = FALSE
ORDER BY active_gib DESC NULLS LAST
LIMIT 100;
```

---

# Part 20 — Active Storage

## 20. Current Table Data

Active storage represents current table data according to the semantics of the selected telemetry interface.

Conceptually:

```text
Current table
     |
     v
Active storage
```

Do not automatically interpret active storage as total billable storage for the object.

---

# Part 21 — Historical Storage

## 21. Data Versions Matter

Snowflake can retain historical data beyond the current active table state.

Conceptually:

```text
Current data
    +
Historical versions
    +
Retention mechanisms
    |
    v
More storage than current logical dataset
```

---

# Part 22 — Time Travel

## 22. Historical Data Retention

Time Travel allows access to historical versions of data within the configured retention period.

Storage monitoring should therefore understand:

```text
Current active data
        +
Time Travel data
```

A workload with frequent updates or deletes may generate substantial historical storage.

---

# Part 23 — UPDATE Workloads

## 23. Storage Effect

Consider a large table receiving frequent updates.

Conceptually:

```text
Original data
     |
     v
UPDATE
     |
     +---- New current version
     |
     +---- Historical version retained
```

Logical row count may remain nearly unchanged while physical storage grows.

---

# Part 24 — DELETE Workloads

## 24. DELETE Does Not Always Mean Immediate Storage Reduction

Conceptually:

```text
DELETE rows
    |
    v
Rows no longer active
    |
    v
Historical retention may continue
```

Therefore:

> A large DELETE should not be expected to produce an immediate one-for-one storage reduction.

---

# Part 25 — TRUNCATE and DROP

## 25. Retention Still Matters

Object removal operations can interact with Snowflake recovery and retention mechanisms.

Do not assume:

```text
DROP TABLE
```

means:

```text
Storage immediately becomes zero
```

Storage monitoring must account for Snowflake's current retention behavior.

---

# Part 26 — Fail-safe

## 26. Recovery Storage

For object types where Fail-safe applies, data can remain in Fail-safe after Time Travel.

Conceptually:

```text
Active
  |
  v
Time Travel
  |
  v
Fail-safe
  |
  v
Eventually released
```

For standard permanent tables, Fail-safe lasts seven days after Time Travel. Snowflake handles recovery on a best-effort basis. Plan routine recovery within the configured Time Travel window. Transient and temporary tables have zero or one day of Time Travel and no Fail-safe. A temporary table’s recovery window also ends when its session closes.

---

# Part 27 — Storage Lifecycle

## 27. Simplified Model

```text
Current Data
     |
     v
Modified/Deleted
     |
     v
Time Travel
     |
     v
Fail-safe
     |
     v
Released
```

This explains why storage may lag behind logical data deletion.

---

# Part 28 — Permanent Tables

## 28. Retention Characteristics

Permanent tables can have storage associated with:

```text
Active data
Time Travel
Fail-safe
```

depending on current Snowflake configuration and behavior.

---

# Part 29 — Transient Tables

## 29. Different Recovery/Storage Characteristics

Transient tables have different data-protection characteristics from permanent tables.

This can affect:

- recovery options
- historical storage
- cost
- lifecycle

Do not choose transient tables solely to reduce storage without understanding the recovery trade-off.

---

# Part 30 — Temporary Tables

## 30. Session-Oriented Objects

Temporary tables are designed for temporary/session-oriented use cases.

Operational teams should still watch for:

```text
Large temporary objects
Long-running sessions
Unexpected temporary-data growth
```

---

# Part 31 — Table Type Matters

## 31. Storage Analysis Context

When analyzing storage, always capture:

```text
Table name
Table type
Retention configuration
Workload
```

Otherwise storage comparisons may be misleading.

---

# Part 32 — Zero-Copy Cloning

## 32. Logical Size vs Physical Storage

Snowflake zero-copy cloning does not initially create a full physical duplicate of unchanged underlying data.

Conceptually:

```text
Source Table
     |
     +------ shared existing storage
     |
Clone
```

This is why a clone's logical size should not automatically be interpreted as equivalent new physical storage.

---

# Part 33 — Clone Divergence

## 33. Changes Consume Additional Storage

After cloning:

```text
Source changes
Clone changes
```

can cause storage divergence over time.

Conceptually:

```text
Shared data
   |
   +---- Source-specific changes
   |
   +---- Clone-specific changes
```

Monitor long-lived clones.

---

# Part 34 — Clone Sprawl

## 34. Governance Problem

Example:

```text
PROD
 |
 +---- DEV_CLONE_1
 +---- DEV_CLONE_2
 +---- QA_CLONE
 +---- TEST_CLONE
 +---- OLD_CLONE
```

Even though cloning is storage-efficient initially, unmanaged clones can become operationally difficult and may accumulate additional storage as they diverge.

---

# Part 35 — Clone Inventory

## 35. Recommended Metadata

Track:

```text
Clone
Source
Owner
Created
Purpose
Expected lifetime
Environment
```

Long-lived unexplained clones should be reviewed.

---

# Part 36 — Internal Stage Storage

## 36. Files Also Consume Storage

Snowflake-managed stages can contain files used for:

- loading
- unloading
- intermediate workflows
- development
- backups or extracts

depending on application design.

These files should be monitored.

---

# Part 37 — Stage Growth

## 37. Common Pattern

```text
Pipeline uploads files
      |
      v
COPY INTO table
      |
      v
Files remain in stage
      |
      v
Stage storage grows
```

Successful ingestion does not necessarily mean staged files have been removed.

---

# Part 38 — Stage Storage History

## 38. Historical Monitoring

Measure the account-wide trend for internal stages.

```sql
SELECT usage_date, average_stage_bytes,
       ROUND(average_stage_bytes / POWER(1024, 3), 2) AS stage_gib
FROM SNOWFLAKE.ACCOUNT_USAGE.STAGE_STORAGE_USAGE_HISTORY
WHERE usage_date >= DATEADD(day, -30, CURRENT_DATE())
  AND usage_date < CURRENT_DATE()
ORDER BY usage_date DESC;
```

This view has no stage identifier. To rank individual stages, collect approved file inventories for specific prefixes over time. Limit access to file paths and store aggregate sizes where possible. Verify successful ingestion, replay requirements and owner approval before removing files. The account query already includes internal stage storage.

---

# Part 39 — Stage Lifecycle

## 39. Define Retention

For each internal stage define:

```text
Owner
Purpose
File retention
Cleanup process
Expected volume
```

Without lifecycle management, stages can become long-term storage repositories unintentionally.

---

# Part 40 — External Stages

## 40. Important Distinction

External stages reference storage outside Snowflake.

Examples can include supported cloud object stores.

The underlying cloud storage is not the same as Snowflake-managed internal stage storage.

Monitor the correct platform for the actual storage location.

---

# Part 41 — Data Ingestion and Growth

## 41. Correlate Storage With Ingestion

Suppose:

```text
Normal ingestion = 500 GB/day
Storage growth    = 500 GB/day
```

This may be expected.

But:

```text
Normal ingestion = 500 GB/day
Storage growth    = 4 TB/day
```

requires investigation.

---

# Part 42 — Growth Attribution

## 42. Investigation Model

```text
Storage growth
      |
      v
Which database?
      |
      v
Which schema?
      |
      v
Which table?
      |
      v
Active or historical?
      |
      v
Which workload?
```

---

# Part 43 — Row Growth vs Byte Growth

## 43. Monitor Both

Suppose:

```text
Rows +5%
Bytes +80%
```

Potential causes include:

- wider records
- semi-structured payload growth
- historical versions
- different compression behavior
- large columns
- workload changes

Row count alone is insufficient.

---

# Part 44 — Byte Growth Without Row Growth

## 44. Important Pattern

```text
Rows = stable
Bytes = increasing
```

Investigate:

```text
UPDATE frequency
DELETE frequency
Historical retention
Large VARIANT values
Schema changes
Clone divergence
```

---

# Part 45 — Row Growth Without Large Byte Growth

## 45. Possible

```text
Rows +100%
Bytes +20%
```

Possible explanations include:

- smaller new records
- compression differences
- sparse data
- workload changes

Always compare logical and physical indicators.

---

# Part 46 — Semi-Structured Data

## 46. Monitor Payload Growth

Tables containing:

```text
VARIANT
OBJECT
ARRAY
```

may change storage characteristics as source payloads evolve.

Example:

```text
Average JSON payload
January = 2 KB
June    = 15 KB
```

Row count may look normal while storage accelerates.

---

# Part 47 — Schema Evolution

## 47. Wider Tables

Application changes can introduce:

- new columns
- larger strings
- larger binary values
- additional semi-structured content

Correlate storage growth with schema changes.

---

# Part 48 — Data Retention

## 48. Business Retention Drives Storage

A table may intentionally retain:

```text
30 days
1 year
7 years
indefinitely
```

Storage monitoring should know the business retention requirement.

Otherwise normal retention can be misclassified as abnormal growth.

---

# Part 49 — Retention Drift

## 49. Common Problem

Expected:

```text
Keep 90 days
```

Actual:

```text
No deletion for 2 years
```

Storage monitoring should detect this type of lifecycle drift.

---

# Part 50 — Data Lifecycle Management

## 50. Model

```text
Ingest
  |
  v
Active
  |
  v
Age
  |
  +---- Retain
  +---- Archive
  +---- Delete
```

Every major dataset should have a defined lifecycle.

---

# Part 51 — Growth Baselines

## 51. Establish Normal

For each major database/table baseline:

```text
Current bytes
Daily growth
Weekly growth
Monthly growth
Row growth
Historical-storage ratio
```

---

# Part 52 — Daily Baseline

## 52. Example

```text
Monday     +100 GB
Tuesday    +105 GB
Wednesday  +98 GB
Thursday   +102 GB
Friday     +110 GB
```

A jump to:

```text
+2.5 TB
```

is immediately visible.

---

# Part 53 — Workload-Aware Baselines

## 53. Growth May Be Cyclical

Examples:

```text
Month-end loads
Weekly claims files
Quarterly archives
Annual enrollment
Large scheduled backfills
```

Do not alert on expected batch growth without context.

---

# Part 54 — Growth Anomaly

## 54. Example

Normal:

```text
100 GB/day ± 20 GB
```

Observed:

```text
900 GB/day
```

Investigate before assuming it is a platform issue.

---

# Part 55 — Absolute vs Percentage Growth

## 55. Use Both

Small database:

```text
100 GB → 200 GB
Growth = 100%
```

Large database:

```text
100 TB → 101 TB
Growth = 1%
```

Both grew by different operationally meaningful amounts.

Monitor:

```text
Absolute growth
+
Percentage growth
```

---

# Part 56 — Growth Velocity

## 56. First Derivative

Track:

```text
GB/day
TB/week
```

This tells you how quickly storage is increasing.

---

# Part 57 — Growth Acceleration

## 57. Second-Level Signal

Example:

```text
Week 1 = +1 TB
Week 2 = +2 TB
Week 3 = +4 TB
Week 4 = +8 TB
```

The important issue is not only growth.

Growth itself is accelerating.

---

# Part 58 — Forecasting

## 58. Simple Linear Forecast

Suppose:

```text
Current storage = 100 TB
Growth          = 2 TB/week
```

After 26 weeks:

```text
100 + (2 × 26)
= 152 TB
```

This is a simple baseline forecast.

---

# Part 59 — Forecast Limitations

## 59. Growth Is Rarely Perfectly Linear

Forecasts should account for:

- seasonality
- planned migrations
- new customers
- retention changes
- backfills
- archive projects
- product launches

Use simple linear forecasts as one signal, not unquestioned truth.

---

# Part 60 — Days to Threshold

## 60. Useful Capacity Metric

If an internal operational threshold exists:

```text
Threshold = 200 TB
Current   = 150 TB
Growth    = 1 TB/day
```

Then:

```text
Days remaining ≈ 50
```

Use zero days when the threshold is already reached. With flat or declining growth below the threshold, report no crossing under this model. Reforecast after a retention change or planned migration.

---

# Part 61 — Snowflake Is Elastic, But Planning Still Matters

## 61. Important

Snowflake-managed storage reduces traditional disk-capacity administration.

You are not generally managing individual storage volumes as you would on a conventional database server.

However, growth still affects:

- cost
- governance
- data lifecycle
- replication
- operational complexity
- retention
- compliance
- workload design

Elastic storage does not eliminate storage management.

---

# Part 62 — Storage and Performance

## 62. Size Alone Does Not Mean Slow

A very large Snowflake table is not automatically slow simply because it is large.

Performance depends on factors such as:

- pruning
- query design
- clustering
- warehouse resources
- search optimization
- data distribution
- workload characteristics

Do not use storage size alone as a performance diagnosis.

---

# Part 63 — Growth Can Affect Performance

## 63. Indirect Effect

If a query previously scanned:

```text
100 GB
```

and now scans:

```text
2 TB
```

because data grew and filters did not improve, query runtime and compute consumption may increase.

Correlate:

```text
Storage growth
+
Bytes scanned
+
Execution time
+
Credits
```

---

# Part 64 — Storage and Micro-Partitions

## 64. Physical Organization

Snowflake stores table data using micro-partitions.

As tables grow, the number and organization of micro-partitions change.

[Chapter 38](38-micro-partitions-pruning.md) covers micro-partitions and pruning in depth.

For storage monitoring, the important point is:

> More data does not automatically require manual partition management, but growth should be correlated with pruning efficiency.

---

# Part 65 — Storage and Clustering

## 65. Large Tables

Large tables with workload-specific access patterns may benefit from clustering analysis.

Do not add clustering merely because a table is large.

Use evidence from:

- pruning
- Query Profile
- workload patterns
- clustering metrics
- cost

[Chapter 39](39-clustering-automatic-clustering.md) covers clustering.

---

# Part 66 — Replication

## 66. Cross-Region / Cross-Account Considerations

Replication and disaster-recovery architectures can create additional storage and transfer implications.

Storage monitoring should distinguish:

```text
Primary data
Replica data
Replication-related usage
```

Later chapters cover replication and DR in depth.

---

# Part 67 — Development Environments

## 67. Common Growth Source

Development environments can accumulate:

- copied tables
- clones
- temporary datasets
- test results
- abandoned databases
- staged files

Production may be well governed while development grows uncontrolled.

---

# Part 68 — Non-Production Governance

## 68. Recommended Controls

Track:

```text
Owner
Created date
Last expected use
Expiration
Purpose
```

for large non-production datasets.

---

# Part 69 — Orphaned Objects

## 69. Definition

An orphaned object may have:

```text
No known owner
No active workload
No documented purpose
Significant storage
```

These objects should be reviewed, not automatically deleted.

---

# Part 70 — Never Delete Based Only on Usage Heuristics

## 70. Safety Principle

Absence of recent queries does not prove that data is unnecessary.

A dataset may be:

- regulatory
- disaster-recovery related
- monthly
- quarterly
- audit-only
- retained for compliance

Require ownership and business validation before deletion.

---

# Part 71 — Storage Ownership

## 71. Assign Accountability

For major databases:

```text
Database:
Environment:
Business owner:
Technical owner:
Retention:
Expected growth:
Data classification:
DR requirement:
```

---

# Part 72 — Storage Dashboard

## 72. Account Overview

A production dashboard should include:

```text
Total storage
Daily growth
7-day growth
30-day growth
Active storage
Historical storage
Stage storage
```

Use only metrics supported by the current telemetry interfaces.

---

# Part 73 — Database Dashboard

## 73. Recommended

For each database:

```text
Current size
Daily change
Weekly change
Monthly change
Growth %
```

---

# Part 74 — Table Dashboard

## 74. Recommended

Display:

```text
Largest tables
Fastest-growing tables
Highest historical storage
Largest row growth
Largest byte growth
```

---

# Part 75 — Stage Dashboard

## 75. Recommended

Display:

```text
Internal stage storage
Growth
Owner
Purpose
Retention
```

where current Snowflake metadata supports the required attribution.

---

# Part 76 — Retention Dashboard

## 76. Recommended

Track datasets where:

```text
Configured retention
Business retention
Observed storage behavior
```

appear inconsistent.

---

# Part 77 — Growth Dashboard

## 77. Trend

Useful time windows:

```text
24 hours
7 days
30 days
90 days
12 months
```

Different windows reveal different patterns.

---

# Part 78 — Top Growth Dashboard

## 78. Prioritize

```text
Top 10 databases by 7-day growth
Top 20 tables by 7-day growth
Top internal stages by growth from separate file inventories
```

This makes investigation faster.

---

# Part 79 — Storage Alerting

## 79. Alert on Actionable Conditions

Potential alerts include:

```text
Unexpected daily growth
Growth > baseline
Historical-storage anomaly
Stage-storage anomaly
Non-production growth anomaly
Forecast threshold approaching
```

Thresholds should reflect organizational expectations.

---

# Part 80 — Static Growth Alert

## 80. Example

```text
Database growth > 2 TB/day
```

This is simple but may create false positives for expected batch loads.

---

# Part 81 — Baseline Alert

## 81. Better Context

Example:

```text
Current daily growth > 3× normal daily growth
```

This adapts better to different databases.

---

# Part 82 — Percentage Alert

## 82. Useful for Smaller Objects

Example:

```text
Table grew > 50% in 24 hours
```

Combine percentage and absolute thresholds to reduce noise.

---

# Part 83 — Combined Alert

## 83. Example

```text
Growth > 500 GB
AND
Growth > 50%
```

This avoids alerting on tiny tables that double from 1 MB to 2 MB.

---

# Part 84 — Forecast Alert

## 84. Example

```text
Projected storage cost threshold within 30 days
```

or an internal governance threshold.

Snowflake storage elasticity means this is often a cost/governance alert rather than a traditional disk-full alert.

---

# Part 85 — Storage Cost Correlation

## 85. Important

Storage growth should ultimately be correlated with cost.

Conceptually:

```text
Storage bytes
     |
     v
Storage consumption
     |
     v
Billing impact
```

Detailed storage-cost analysis is covered in [Chapter 53](53-snowflake-storage-cost-analysis.md).

---

# Part 86 — Incident: Unexpected Storage Growth

## 86. First Response

Capture:

```text
Account
Region
Environment
Start time
Baseline
Current storage
Growth amount
Growth rate
```

---

# Part 87 — Step 1: Confirm the Signal

## 87. Validate

Check whether:

```text
Telemetry is current
Units are correct
Time window is correct
Timezone is correct
```

Do not start remediation from an unvalidated graph.

---

# Part 88 — Step 2: Identify Database

## 88. Compare

Find:

```text
Top database by absolute growth
Top database by percentage growth
```

---

# Part 89 — Step 3: Identify Table

## 89. Drill Down

Within the database identify:

```text
Largest tables
Fastest-growing tables
Tables with historical-storage growth
```

---

# Part 90 — Step 4: Check Workload

## 90. Correlate

Investigate:

```text
COPY activity
Snowpipe
Snowpipe Streaming
INSERT
MERGE
UPDATE
DELETE
Backfill
Migration
Clone creation
```

---

# Part 91 — Step 5: Check Retention

## 91. Ask

```text
Was retention changed?
Did update/delete volume increase?
Was a cleanup job disabled?
```

---

# Part 92 — Step 6: Check Stages

## 92. Ask

```text
Are internal stage files accumulating?
Did ingestion cleanup stop?
Did unload volume increase?
```

---

# Part 93 — Step 7: Check Non-Production

## 93. Ask

```text
Were large clones created?
Were test datasets copied?
Was a development backfill started?
```

---

# Part 94 — Step 8: Validate Business Change

## 94. Important

Storage growth may be legitimate.

Examples:

```text
New customer onboarded
Historical migration
Retention requirement increased
New source added
Planned backfill
```

Not every anomaly requires deletion.

---

# Part 95 — Step 9: Estimate Future Impact

## 95. Forecast

Determine:

```text
Current growth/day
Expected duration
Projected 30-day growth
Projected 90-day growth
```

---

# Part 96 — Step 10: Remediate Safely

## 96. Possible Actions

Depending on root cause:

```text
Stop accidental duplicate ingestion
Fix retention job
Clean approved stage files
Remove approved obsolete test objects
Correct application behavior
Adjust lifecycle
Complete planned migration
```

Never delete production data merely to make a storage graph decrease.

---

# Part 97 — Duplicate Ingestion

## 97. Common Root Cause

```text
Pipeline retry
     |
     v
Same dataset loaded again
     |
     v
Row count ↑
Storage ↑
```

Validate ingestion idempotency.

---

# Part 98 — MERGE/UPDATE Churn

## 98. Pattern

```text
Row count stable
Storage ↑
Update volume ↑
```

Investigate historical retention generated by frequent changes.

---

# Part 99 — Cleanup Failure

## 99. Pattern

```text
Retention job fails
      |
      v
Old data remains
      |
      v
Storage growth accelerates
```

Monitor lifecycle jobs as part of storage operations.

---

# Part 100 — Stage Cleanup Failure

## 100. Pattern

```text
Files uploaded
     |
     v
Loaded successfully
     |
     v
Cleanup fails
     |
     v
Stage storage ↑
```

---

# Part 101 — Clone Growth

## 101. Pattern

```text
Clone created
    |
    v
Heavy modifications
    |
    v
Clone diverges
    |
    v
Additional storage ↑
```

---

# Part 102 — Storage Evidence Template

## 102. Capture

```text
Incident:
Environment:
Account:
Region:

Start:
End:
Timezone:

Total storage baseline:
Total storage current:

Daily growth baseline:
Daily growth current:

Top database:
Database growth:

Top schema:
Top table:
Table type:

Active bytes:
Historical bytes:
Time Travel contribution:
Fail-safe contribution:

Row growth:
Byte growth:

Stage growth:
Clone activity:

Recent ingestion:
Recent backfill:
Recent migration:
Recent retention change:
Recent schema change:

Expected business change:

Projected 30-day growth:
Projected 90-day growth:

Root cause:
Mitigation:
Validation:
Permanent remediation:
Owner:
```

Only populate fields that are supported by current telemetry.

---

# Part 103 — Storage Decision Tree

## 103. Decision

```text
Storage increased
      |
      v
Expected?
 /          \
Yes          No
 |            |
 v            v
Track      Which database?
cost          |
              v
          Which table?
              |
              v
       Active or historical?
          /          \
      Active        Historical
        |              |
        v              v
   Ingestion/      Retention/
   row growth      update/delete
```

---

# Part 104 — Stage Decision Tree

## 104. Decision

```text
Stage storage ↑
      |
      v
Expected files?
 /          \
Yes          No
 |            |
 v            v
Retention   Pipeline/
review      cleanup issue
```

---

# Part 105 — Row/Byte Decision Tree

## 105. Decision

```text
Bytes ↑
  |
  v
Rows ↑?
 /    \
Yes    No
 |      |
 v      v
Ingest  Historical versions?
growth      |
         /     \
       Yes      No
        |        |
        v        v
    Retention   Wider data/
    churn       clone/stage
```

---

# Part 106 — Daily Storage Review

## 106. Review

For important production environments:

```text
□ Total storage
□ Daily growth
□ Growth anomaly
□ Largest database changes
□ Largest table changes
□ Stage anomaly
```

---

# Part 107 — Weekly Storage Review

## 107. Review

```text
□ 7-day database growth
□ 7-day table growth
□ Historical storage trend
□ Retention behavior
□ Clone inventory
□ Non-production growth
```

---

# Part 108 — Monthly Storage Review

## 108. Review

```text
□ 30/90-day growth
□ Forecast
□ Storage cost trend
□ Retention policy
□ Ownership
□ Orphaned objects
□ Stage lifecycle
□ Capacity plan
```

---

# Part 109 — Storage SLO / Operational Objectives

## 109. Examples

Organizations may define objectives such as:

```text
100% of large databases have owners
100% of major datasets have retention policies
Storage growth anomalies investigated within N hours
Large non-production datasets reviewed monthly
```

Use objectives appropriate to the organization.

---

# Part 110 — Monitoring Data Quality

## 110. Validate Telemetry

Storage dashboards should detect:

```text
Missing dates
Duplicate snapshots
Unit errors
Stale telemetry
Permission failures
```

A flat storage graph may mean a broken pipeline.

---

# Part 111 — Snapshotting Metadata

## 111. Why

If a particular operational metric is not retained long enough for organizational requirements, teams may periodically snapshot approved metadata into monitoring tables.

Conceptually:

```text
Snowflake metadata
      |
      v
Scheduled snapshot
      |
      v
Monitoring history
```

Do this only where necessary and govern the copied metadata.

---

# Part 112 — Snapshot Table Example

## 112. Daily table snapshots

Use an approved monitoring database with an existing MONITORING schema. Run the DDL once. Collect once per UTC day at a consistent hour with one writer. The merge preserves the first observation on a same-day retry. The example tracks active bytes for live tables in one account.

```sql
CREATE TABLE monitoring.storage_snapshot (
    snapshot_date DATE, captured_at TIMESTAMP_LTZ, table_id NUMBER,
    database_name STRING, schema_name STRING, table_name STRING,
    active_bytes NUMBER
);

MERGE INTO monitoring.storage_snapshot t
USING (
    SELECT CURRENT_DATE() AS snapshot_date, CURRENT_TIMESTAMP() AS captured_at,
           id AS table_id, table_catalog, table_schema, table_name, active_bytes
    FROM SNOWFLAKE.ACCOUNT_USAGE.TABLE_STORAGE_METRICS
    WHERE deleted = FALSE
) s
ON t.snapshot_date = s.snapshot_date AND t.table_id = s.table_id
WHEN NOT MATCHED THEN INSERT
    (snapshot_date, captured_at, table_id, database_name, schema_name, table_name, active_bytes)
VALUES
    (s.snapshot_date, s.captured_at, s.table_id, s.table_catalog, s.table_schema,
     s.table_name, s.active_bytes);
```

After eight daily collections, compare the two endpoints. Confirm both runs succeeded before ranking the results.

```sql
SELECT d.database_name, d.schema_name, d.table_name, d.table_id,
       d.active_bytes, d.active_bytes - p.active_bytes AS change_7d_bytes
FROM monitoring.storage_snapshot d
LEFT JOIN monitoring.storage_snapshot p
  ON p.table_id = d.table_id AND p.snapshot_date = DATEADD(day, -7, d.snapshot_date)
WHERE d.snapshot_date = CURRENT_DATE()
ORDER BY change_7d_bytes DESC NULLS LAST
LIMIT 20;
```

Review missing baselines separately, since new tables can explain most of a spike. Capture dropped versions and retention categories separately for cost investigations. A snapshot records the time of collection and can reflect delayed source data.

---

# Part 113 — Metadata Query Efficiency

## 113. Bound Queries

Avoid repeatedly scanning unnecessary metadata history.

Use:

```text
Time filters
Object filters
Selected columns
Aggregation
```

rather than unrestricted queries.

---

# Part 114 — Timezone Handling

## 114. Standardize

For shared operational reporting, use an agreed timezone—often UTC.

Example:

```text
Incident start: 2026-10-05 14:00 UTC
```

Avoid ambiguous timestamps.

---

# Part 115 — Units

## 115. Standardize

Choose consistent units.

For example:

```text
Dashboard = TB
Table reports = GB
Raw telemetry = bytes
```

Always label the unit.

---

# Part 116 — Decimal vs Binary Units

## 116. Be Explicit

Depending on reporting standards:

```text
1 GB = 1,000,000,000 bytes
```

or:

```text
1 GiB = 1,073,741,824 bytes
```

Do not silently mix them.

Label bytes divided by `POWER(1024,3)` as GiB.

---

# Part 117 — Production Storage Dashboard Layout

## 117. Recommended Layout

```text
------------------------------------------------
Snowflake Storage Overview
------------------------------------------------
Total Storage
Daily Growth
7-Day Growth
30-Day Growth
------------------------------------------------
Storage by Database
------------------------------------------------
Largest Tables
Fastest-Growing Tables
------------------------------------------------
Active vs Historical Storage
------------------------------------------------
Stage Storage
------------------------------------------------
Growth Forecast
------------------------------------------------
Alerts / Anomalies
------------------------------------------------
```

---

# Part 118 — Capacity Planning

## 118. Inputs

Use:

```text
Current storage
Historical growth
Expected business growth
Retention
Planned migrations
Replication
Non-production requirements
```

---

# Part 119 — Forecast Scenario

## 119. Example

Current:

```text
100 TB
```

Organic growth:

```text
2 TB/month
```

New source:

```text
+20 TB initial
+1 TB/month
```

12-month estimate:

```text
100
+ 20
+ (2 × 12)
+ (1 × 12)

= 156 TB
```

Then model storage cost separately.

---

# Part 120 — Scenario Planning

## 120. Use Multiple Forecasts

Create:

```text
Low-growth scenario
Expected-growth scenario
High-growth scenario
```

This is more useful than one exact-looking forecast.

---

# Part 121 — Retention Scenario

## 121. Example

Compare:

```text
90-day business retention
vs
365-day business retention
```

Estimate storage implications before changing policy.

Do not reduce retention solely for cost if compliance or recovery requirements require it.

---

# Part 122 — Migration Planning

## 122. Storage Spike

Large migrations can temporarily create:

```text
Old dataset
+
New dataset
+
Validation copies
+
Historical versions
```

Plan for temporary storage growth.

---

# Part 123 — Rebuild/Reprocessing

## 123. Similar Effect

A large table rebuild can temporarily increase storage.

Conceptually:

```text
Old table
+
New table
+
Retention
```

Monitor temporary growth during migration windows.

---

# Part 124 — Post-Migration Validation

## 124. Check

After migration:

```text
□ New dataset correct
□ Old dataset retirement approved
□ Retention understood
□ Stage files reviewed
□ Temporary objects removed
□ Clones reviewed
```

---

# Part 125 — Hands-On Lab

## 125. Objective

Build a controlled dataset and practice storage monitoring.

Use a fresh sandbox session with an approved small warehouse and auto-suspend enabled. Compute and retained storage can incur charges. Run statements individually in order. Stop on errors or unexpected row counts. Avoid retrying an insert until you have checked whether it committed.

```sql
SELECT CURRENT_ACCOUNT(), CURRENT_ROLE(), CURRENT_WAREHOUSE(), CURRENT_DATABASE();
```

---

# Part 126 — Create Lab Database

## 126. Database

Choose a unique database name and replace every occurrence of storage_monitor_lab, including uppercase string filters. Record the successful creation query ID and owner. `CREATE OR REPLACE DATABASE` would destroy an existing database and must not be used for this lab. Verify the database name and permissions before running:

```sql
CREATE DATABASE storage_monitor_lab;
```

---

# Part 127 — Create Schema

## 127. Schema

```sql
CREATE SCHEMA storage_monitor_lab.demo;
```

---

# Part 128 — Create Permanent Table

## 128. Table

```sql
CREATE TABLE storage_monitor_lab.demo.events (
    event_id NUMBER,
    customer_id NUMBER,
    event_date DATE,
    event_type STRING,
    payload VARIANT
);
```

---

# Part 129 — Load Synthetic Data

## 129. Data

```sql
INSERT INTO storage_monitor_lab.demo.events
SELECT
    seq,
    MOD(seq, 100000),
    DATEADD(day, -MOD(seq, 365), DATE '2026-10-01'),
    CASE MOD(seq, 4)
        WHEN 0 THEN 'READ'
        WHEN 1 THEN 'WRITE'
        WHEN 2 THEN 'UPDATE'
        ELSE 'DELETE'
    END,
    OBJECT_CONSTRUCT(
        'synthetic', TRUE,
        'sequence', seq,
        'category', MOD(seq, 100)
    )
FROM (
    SELECT ROW_NUMBER() OVER (ORDER BY SEQ4()) - 1 AS seq
    FROM TABLE(GENERATOR(ROWCOUNT => 1000000))
);
```

All data is synthetic.

Run this check after each load. Expect 1,000,000 rows initially and 1,500,000 after section 131. Each ID must be unique.

```sql
SELECT COUNT(*) AS total_rows, COUNT(DISTINCT event_id) AS unique_ids
FROM storage_monitor_lab.demo.events;
```

---

# Part 130 — Inspect INFORMATION_SCHEMA

## 130. Query

```sql
SELECT
    table_catalog,
    table_schema,
    table_name,
    table_type,
    row_count,
    bytes
FROM storage_monitor_lab.information_schema.tables
WHERE table_schema = 'DEMO';
```

Record:

```text
Rows
Bytes
Table type
```

---

# Part 131 — Increase Table Size

## 131. Additional Synthetic Data

```sql
INSERT INTO storage_monitor_lab.demo.events
SELECT
    1000000 + seq,
    MOD(seq, 100000),
    DATEADD(day, -MOD(seq, 365), DATE '2026-10-01'),
    'GROWTH_TEST',
    OBJECT_CONSTRUCT(
        'synthetic', TRUE,
        'batch', 'growth-test',
        'sequence', seq
    )
FROM (
    SELECT ROW_NUMBER() OVER (ORDER BY SEQ4()) - 1 AS seq
    FROM TABLE(GENERATOR(ROWCOUNT => 500000))
);
```

---

# Part 132 — Recheck Storage

## 132. Compare

Run the metadata query again.

Record:

| Metric | Before | After |
|---|---:|---:|
| Rows | | |
| Bytes | | |
| Growth bytes | | |
| Growth % | | |

Rows increase by 50%. Record the observed byte change independently because the growth batch has a different payload and compression can vary. Metadata can lag.

---

# Part 133 — Create Transient Table

## 133. Table

```sql
CREATE TRANSIENT TABLE storage_monitor_lab.demo.transient_events
AS
SELECT *
FROM storage_monitor_lab.demo.events;
```

Compare its metadata with the permanent table.

---

# Part 134 — Create Temporary Table

## 134. Table

```sql
CREATE TEMPORARY TABLE storage_monitor_lab.demo.temp_events
AS
SELECT *
FROM storage_monitor_lab.demo.events
LIMIT 100000;
```

Review the table type and lifecycle.

---

# Part 135 — Clone Exercise

## 135. Clone

```sql
CREATE TABLE storage_monitor_lab.demo.events_clone
CLONE storage_monitor_lab.demo.events;
```

Observe the clone metadata.

Do not assume its logical size equals immediate additional physical storage.

---

# Part 136 — Modify Clone

## 136. Divergence

```sql
INSERT INTO storage_monitor_lab.demo.events_clone
SELECT
    2000000 + seq,
    MOD(seq, 100000),
    DATE '2026-10-01',
    'CLONE_ONLY',
    OBJECT_CONSTRUCT(
        'synthetic', TRUE,
        'source', 'clone'
    )
FROM (
    SELECT ROW_NUMBER() OVER (ORDER BY SEQ4()) - 1 AS seq
    FROM TABLE(GENERATOR(ROWCOUNT => 100000))
);
```

Expect 1,600,000 clone rows and 1,500,000 source rows. The next two statements modify only the permanent source. Verify the account and database name again before proceeding.

---

# Part 137 — UPDATE Exercise

## 137. Historical Change

Update a bounded synthetic subset:

```sql
UPDATE storage_monitor_lab.demo.events
SET event_type = 'UPDATED'
WHERE event_id < 100000;
```

Expect 100,000 updated rows and no change to the total count.

Do not expect immediate historical-storage telemetry changes in every interface.

---

# Part 138 — DELETE Exercise

## 138. Delete

```sql
DELETE FROM storage_monitor_lab.demo.events
WHERE event_id < 50000;
```

Expect 50,000 deleted rows. Check that only the source lost rows and that the clone preserved its original values.

```sql
SELECT 'source' AS object_label, COUNT(*) AS total_rows,
       SUM(IFF(event_type = 'UPDATED', 1, 0)) AS updated_rows
FROM storage_monitor_lab.demo.events
UNION ALL
SELECT 'clone', COUNT(*), SUM(IFF(event_type = 'UPDATED', 1, 0))
FROM storage_monitor_lab.demo.events_clone;
```

| Object | Total rows | Updated rows |
|---|---:|---:|
| Source | 1,450,000 | 50,000 |
| Clone | 1,600,000 | 0 |

Compare:

```text
Logical row count
Active storage
Historical storage
```

as telemetry becomes available.

---

# Part 139 — Account Usage Exercise

## 139. Table Storage Metrics

Use the following query to inspect active, Time Travel, Fail-safe, and clone-retained storage. `ACCOUNT_USAGE` is delayed, and permissions are required to access this view:

```sql
SELECT
    table_catalog,
    table_schema,
    table_name,
    id, clone_group_id, deleted, is_transient,
    active_bytes,
    time_travel_bytes,
    failsafe_bytes,
    retained_for_clone_bytes
FROM SNOWFLAKE.ACCOUNT_USAGE.TABLE_STORAGE_METRICS
WHERE table_catalog = 'STORAGE_MONITOR_LAB'
  AND table_schema = 'DEMO'
ORDER BY table_name;
```

These categories are not interchangeable with logical row counts, and the metric view may lag behind changes.

Capture:

```text
Table
Table type from section 130
Active bytes
Time Travel, Fail-safe and retained bytes separately
Deleted flag and clone group ID
```

Account Usage latency may mean you need to wait before the objects appear.

---

# Part 140 — Database Storage Exercise

## 140. Inspect

Check the UTC daily history after it has populated. A short lab may be hard to see in a daily average. Record missing observations as pending and recheck later without leaving the warehouse running.

```sql
SELECT usage_date, database_id, deleted, average_database_bytes, average_failsafe_bytes
FROM SNOWFLAKE.ACCOUNT_USAGE.DATABASE_STORAGE_USAGE_HISTORY
WHERE database_name = 'STORAGE_MONITOR_LAB'
  AND usage_date >= DATEADD(day, -7, CURRENT_DATE())
ORDER BY usage_date DESC, database_id;
```

---

# Part 141 — Growth Calculation

## 141. Calculate

For two observations:

```text
Previous bytes
Current bytes
Absolute growth
Growth %
```

Use:

```text
Growth = Current - Previous
```

and:

```text
Growth % = Growth / Previous × 100
```

Handle zero or null previous values safely.

---

# Part 142 — Forecast Exercise

## 142. Assume

Suppose the observed production-equivalent growth rate were:

```text
500 GB/day
```

Calculate:

```text
30-day growth
90-day growth
365-day growth
```

At a constant rate, the increases are 15 TB, 45 TB and 182.5 TB in decimal units. Explain how lifecycle changes or a one-time backfill could alter that forecast.

---

# Part 143 — Stage Exercise

## 143. Optional

If permitted, create a dedicated internal lab stage and upload only harmless synthetic test files through your approved workflow.

Observe the current stage-storage telemetry.

Clean up all files afterward.

Do not upload sensitive or production data for this exercise.

---

# Part 144 — Cleanup

## 144. Drop Lab Database

Close the lab session. From a separate sandbox session, verify the account, owner, database name and creation record. Inspect the contents for unrelated objects. Drop only the dedicated database created in section 126. Skip this step if creation failed or ownership is uncertain. The command removes every schema and object in that database.

```sql
DROP DATABASE IF EXISTS storage_monitor_lab;
```

The temporary table ends with its session according to Snowflake semantics.

If you created a separate stage or other objects outside the database, clean those up explicitly.

Remember:

> Metadata and historical storage may not disappear immediately after object deletion because Snowflake retention and telemetry behavior can differ from logical object state.

---

# Part 145 — Lab Findings Template

## 145. Record

```text
Permanent table rows:
Permanent table bytes:

After growth rows:
After growth bytes:

Transient table:
Temporary table:

Clone logical size:
Clone physical interpretation:

After UPDATE:
After DELETE:

Account Usage visibility delay:

Observed active storage:
Observed historical storage:

Forecast growth:

Key findings:
```

---

# Part 146 — Production Storage Checklist

## 146. Account

```text
□ Total storage monitored
□ Daily growth monitored
□ 7-day growth monitored
□ 30-day growth monitored
□ Growth anomalies alerted
```

## 147. Database

```text
□ Largest databases known
□ Fastest-growing databases known
□ Owners assigned
□ Retention documented
```

## 148. Table

```text
□ Largest tables known
□ Fastest-growing tables known
□ Table types understood
□ Active storage monitored
□ Historical storage monitored where applicable
```

## 149. Lifecycle

```text
□ Retention policies documented
□ Cleanup jobs monitored
□ Old datasets reviewed
□ Deletion requires owner approval
```

## 150. Stages

```text
□ Internal stages monitored
□ Owners known
□ Cleanup defined
□ Retention defined
```

## 151. Clones

```text
□ Clone inventory maintained
□ Owners known
□ Purpose documented
□ Long-lived clones reviewed
```

## 152. Capacity

```text
□ Growth forecast exists
□ Planned migrations included
□ Business growth included
□ Replication considered
□ Cost impact reviewed
```

---

# Part 147 — Storage Growth Runbook

## 153. Trigger

Storage growth exceeds baseline.

## 154. Confirm

```text
Validate telemetry
Validate units
Validate time window
```

## 155. Attribute

```text
Account
  |
  v
Database
  |
  v
Schema
  |
  v
Table
```

## 156. Classify

```text
Active growth?
Historical growth?
Stage growth?
Clone-related?
```

## 157. Correlate

```text
Ingestion
Updates
Deletes
Backfill
Migration
Retention
Clone
Stage
```

## 158. Validate Business Context

Determine whether growth is expected.

## 159. Forecast

Estimate future impact.

## 160. Remediate

Apply only an approved root-cause-specific action.

## 161. Verify

Confirm growth returns to expected behavior.

## 162. Document

Record:

```text
Root cause
Impact
Mitigation
Permanent fix
Owner
```

---

# Part 148 — Common Mistakes

## 163. Looking Only at Total Storage

Total storage does not identify the source of growth.

## 164. Looking Only at Largest Tables

The largest table may be stable while a smaller table is growing rapidly.

## 165. Looking Only at Row Count

Byte growth can occur without significant row growth.

## 166. Assuming DELETE Immediately Frees Storage

Historical retention can delay physical storage reduction.

## 167. Treating Clone Logical Size as Full New Physical Storage

Zero-copy cloning requires more careful interpretation.

## 168. Ignoring Internal Stages

Stage files can accumulate independently of table data.

## 169. Deleting Data Based on a Dashboard Alone

Storage reduction requires ownership, retention, compliance, and recovery review.

## 170. Ignoring Non-Production

Development and test environments can create substantial unmanaged growth.

## 171. Ignoring Telemetry Delay

Metadata interfaces do not all update in real time.

## 172. Mixing Units

Bytes, GB, GiB, TB, and TiB must be clearly labeled.

---

# Part 149 — Operational Principles

## 173. Principle 1

Monitor storage as a trend, not just a current number.

## 174. Principle 2

Track absolute and percentage growth.

## 175. Principle 3

Monitor databases and tables separately.

## 176. Principle 4

Largest does not mean fastest-growing.

## 177. Principle 5

Correlate rows with bytes.

## 178. Principle 6

Understand active and historical storage.

## 179. Principle 7

Understand Time Travel before interpreting deletion.

## 180. Principle 8

Understand Fail-safe applicability.

## 181. Principle 9

Include table type in analysis.

## 182. Principle 10

Interpret zero-copy clones correctly.

## 183. Principle 11

Monitor internal stage storage.

## 184. Principle 12

Correlate growth with ingestion.

## 185. Principle 13

Correlate growth with UPDATE and DELETE activity.

## 186. Principle 14

Track retention requirements.

## 187. Principle 15

Review non-production growth.

## 188. Principle 16

Never delete based solely on a usage heuristic.

## 189. Principle 17

Forecast future growth.

## 190. Principle 18

Include business changes in forecasts.

## 191. Principle 19

Validate telemetry freshness.

## 192. Principle 20

Correlate storage growth with cost.

---

# Part 150 — DBRE/SRE Storage Monitoring Flow

## 193. Production Flow

```text
Account storage
      |
      v
Growth trend
      |
      v
Database attribution
      |
      v
Table attribution
      |
      v
Active vs historical
      |
      v
Row vs byte growth
      |
      v
Ingestion / update / delete
      |
      v
Stage / clone / retention
      |
      v
Business validation
      |
      v
Forecast
      |
      v
Capacity + cost decision
```

---

## Snowflake documentation

- [Account storage usage](https://docs.snowflake.com/en/sql-reference/account-usage/storage_usage)
- [Database storage history](https://docs.snowflake.com/en/sql-reference/account-usage/database_storage_usage_history)
- [Table storage metrics](https://docs.snowflake.com/en/sql-reference/account-usage/table_storage_metrics)
- [Internal stage history](https://docs.snowflake.com/en/sql-reference/account-usage/stage_storage_usage_history)
- [Information Schema tables](https://docs.snowflake.com/en/sql-reference/info-schema/tables)
- [Time Travel and Fail-safe storage costs](https://docs.snowflake.com/en/user-guide/data-cdp-storage-costs)
- [Temporary and transient tables](https://docs.snowflake.com/en/user-guide/tables-temp-transient)
- [Fail-safe recovery](https://docs.snowflake.com/en/user-guide/data-failsafe)

# Acceptance Criteria

The chapter is complete when you can:

- explain why Snowflake storage requires operational monitoring
- identify major storage-monitoring dimensions
- distinguish account, database, table, and stage storage
- use ACCOUNT_USAGE for historical storage analysis
- use INFORMATION_SCHEMA for object metadata
- inspect account-level storage
- calculate storage growth
- calculate growth percentage
- calculate daily growth
- explain why growth rate matters more than size alone in some investigations
- monitor database-level storage
- establish database growth trends
- identify storage anomalies
- identify largest databases
- identify fastest-growing databases
- use table-level storage telemetry
- identify largest tables
- convert bytes into operational units
- understand active storage
- understand historical storage
- explain Time Travel storage implications
- explain UPDATE-related historical growth
- explain DELETE-related retention
- explain why DROP does not always immediately eliminate storage
- understand Fail-safe conceptually
- explain the storage lifecycle
- distinguish permanent, transient, and temporary table storage considerations
- include table type in storage analysis
- explain zero-copy cloning
- explain clone divergence
- identify clone sprawl
- maintain clone inventory
- monitor internal stages
- identify stage accumulation
- use stage-storage telemetry
- define stage lifecycle
- distinguish internal and external stage storage
- correlate ingestion and storage growth
- perform storage-growth attribution
- compare row growth and byte growth
- diagnose byte growth without row growth
- understand semi-structured payload growth
- correlate schema evolution with storage
- understand business retention
- identify retention drift
- apply data lifecycle management
- establish growth baselines
- create workload-aware baselines
- identify growth anomalies
- compare absolute and percentage growth
- calculate growth velocity
- identify growth acceleration
- create simple forecasts
- understand forecast limitations
- estimate days to an internal threshold
- explain why Snowflake elasticity does not eliminate storage management
- distinguish storage size from performance
- correlate storage growth with query performance
- understand micro-partition relevance
- understand clustering relevance
- account for replication-related storage
- monitor development environments
- govern non-production data
- identify orphaned objects
- explain why usage heuristics are insufficient for deletion
- assign storage ownership
- design account storage dashboards
- design database dashboards
- design table dashboards
- design stage dashboards
- design retention dashboards
- design growth dashboards
- identify top-growing objects
- define storage alerts
- use static growth thresholds
- use baseline-based alerts
- use percentage alerts
- combine absolute and percentage thresholds
- create forecast alerts
- correlate storage with cost
- investigate unexpected storage growth
- validate storage signals
- drill from account to database to table
- correlate growth with workloads
- check retention
- check stages
- check non-production
- validate business changes
- forecast incident impact
- remediate storage issues safely
- identify duplicate ingestion
- identify update/delete churn
- identify cleanup failures
- identify stage-cleanup failures
- identify clone divergence
- capture incident evidence
- use storage decision trees
- perform daily storage reviews
- perform weekly storage reviews
- perform monthly storage reviews
- define storage operational objectives
- validate monitoring data quality
- snapshot metadata when justified
- query metadata efficiently
- standardize timezone handling
- standardize storage units
- distinguish decimal and binary units
- design a production storage dashboard
- perform capacity planning
- create storage scenarios
- model retention changes
- plan migration storage spikes
- understand rebuild storage effects
- perform post-migration cleanup review
- complete the storage monitoring lab
- compare permanent, transient, and temporary objects
- test zero-copy cloning
- observe clone divergence
- observe update/delete behavior
- inspect table storage metrics
- inspect database storage history
- calculate growth
- forecast future storage
- clean up lab objects safely
- use the production storage checklist
- execute the storage-growth runbook
- avoid common storage-monitoring mistakes
- follow the DBRE/SRE storage monitoring flow

---

## Key Takeaways

Snowflake storage monitoring should begin with a simple question:

```text
How much storage do we have?
```

but it must quickly progress to:

```text
Why is it changing?
```

The core investigation model is:

```text
Account
   |
   v
Database
   |
   v
Schema
   |
   v
Table
   |
   v
Storage category
   |
   v
Workload
```

For growth:

```text
Current size
    +
Growth velocity
    +
Growth acceleration
    |
    v
Future impact
```

For table analysis:

```text
Rows
 +
Bytes
 +
Table type
 +
Historical storage
 +
Workload
 |
 v
Storage explanation
```

For deletion:

```text
Logical deletion
      ≠
Immediate physical storage release
```

because retention mechanisms must be considered.

For clones:

```text
Logical clone size
      ≠
Immediate full physical copy
```

because Snowflake uses zero-copy cloning.

For stages:

```text
Successful load
      ≠
Stage automatically empty
```

unless the workflow explicitly manages file lifecycle appropriately.

For capacity:

```text
Historical growth
      +
Business growth
      +
Retention
      +
Migrations
      +
Replication
      |
      v
Storage forecast
```

The most important operational principle is:

> Do not treat storage growth as a number to reduce. First determine what data grew, why it grew, whether the growth is expected, what retention and recovery requirements apply, and what the future impact will be.

A production storage monitoring system should answer:

```text
What is our current storage?
What is our growth rate?
Which database is growing?
Which table is growing?
Are rows or bytes driving the change?
Is the growth active or historical?
Did ingestion increase?
Did UPDATE/DELETE churn increase?
Are stages accumulating?
Are clones diverging?
Is retention behaving as intended?
Is the growth expected?
What will storage look like in 30, 90, and 365 days?
What is the cost implication?
Who owns the data?
```

The next chapter is **[Chapter 50](50-alerts-notifications-observability.md) — Alerts, Notifications & Observability**.
