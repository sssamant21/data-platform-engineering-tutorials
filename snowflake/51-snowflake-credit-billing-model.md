# 51 — Snowflake Credit & Billing Model

## 51.1 Overview

A warehouse dashboard shows a spike. Finance asks how much was billed, while the application team wants to know which job caused it. Each question needs a different measurement.

| Question | Source | Unit |
|---|---|---|
| Which service drove the increase? | ACCOUNT_USAGE.METERING_DAILY_HISTORY | Metered and billed credits |
| Which warehouse ran? | ACCOUNT_USAGE.WAREHOUSE_METERING_HISTORY | Hourly metered credits |
| Which query used compute? | ACCOUNT_USAGE.QUERY_ATTRIBUTION_HISTORY | Attributed credits |
| What was the monetary charge? | ORGANIZATION_USAGE.USAGE_IN_CURRENCY_DAILY | Reported currency |

**Review status** — Technical, editorial and static SQL review completed. Live Snowflake execution remains deferred.

Use a dedicated session with an approved reporting warehouse and read access to the relevant views. Section 51.36 requires separate organization billing access. The warehouse and monitor examples in sections 51.6, 51.8 and 51.23 and the cleanup in section 51.44 are optional sandbox DDL. Skip them for a reporting-only review.

Run this setup once before the reporting queries. It chooses an exclusive UTC midnight at least eight hours in the past to accommodate query attribution delay. To reproduce an incident, replace the second statement with a fixed end date such as `SET report_end = '2026-10-06'::DATE;` within available history.

```sql
ALTER SESSION SET TIMEZONE = 'UTC';
SET report_end = TO_DATE(DATEADD(hour, -8, CURRENT_TIMESTAMP()));
SELECT $report_end AS exclusive_end_date;
```

Compare the same account, service scope and dates throughout. Check source freshness and missing days before using the results. Currency reporting can lag by up to 72 hours.

---

## 51.2 What Is a Snowflake Credit?

A credit measures consumption. The applicable rate depends on the service, pricing arrangement, region and edition. For a single rate, multiply billed credits by the contracted price per credit. For mixed rates, calculate each line separately and sum only amounts in the same currency.

For example, 120 billed credits at a hypothetical USD 3 per credit give a USD 360 compute estimate. Storage, transfer, contract adjustments and other line items require their own reconciliation. Use section 51.36 to check actual reported charges.

---

## 51.3 Major Snowflake Cost Components

| Component | Examples | Investigation |
|---|---|---|
| Warehouse compute | Queries, transformations, bulk COPY | Compare cluster runtime and workload. |
| Serverless services | Snowpipe, serverless tasks, automatic clustering | Rank daily service usage before investigating individual jobs. |
| Cloud services | Authentication, metadata, optimization | Apply the daily adjustment once. |
| Storage | Tables, history, internal stages | Compare daily average bytes and retention. |
| Transfer | Billable cross-region or cross-cloud movement | Check the origin, destination and transfer type. |

Warehouse and query attribution describe overlapping consumption. Adding both to account metering counts the same work multiple times.

---

## 51.4 Virtual Warehouse Credit Consumption

For a fixed-size cluster, estimated compute credits equal the hourly rate multiplied by billable seconds divided by 3,600. Sum the contributions of all clusters and size intervals. Include idle time while running and the applicable minimum charges.

| Gen1 standard size | Credits per cluster-hour |
|---|---:|
| X-Small | 1 |
| Small | 2 |
| Medium | 4 |
| Large | 8 |
| X-Large | 16 |
| 2X-Large | 32 |
| 3X-Large | 64 |
| 4X-Large | 128 |

These examples use Gen1 standard rates. Check the applicable service consumption table for Gen2 and other compute types. Use actual metering when a warehouse resizes during the observation window.

---

## 51.5 Warehouse Billing Duration

Standard warehouse billing has a 60-second minimum each time compute starts, followed by per-second billing. Three independent X-Small Gen1 starts lasting 5, 8 and 10 seconds each incur 180 billable seconds, or 0.05 credits. One continuous 75-second run costs about 0.0208 credits at the same rate.

The example assumes immediate suspension after each stated run. Query duration alone omits idle time before auto-suspend. Long idle gaps can reverse the savings.

---

## 51.6 Auto-Suspend and Auto-Resume

Optional sandbox example. Use a unique name and an authorized warehouse creator. The warehouse starts suspended. A query using it can resume compute and incur charges.

```sql
CREATE WAREHOUSE CH51_ETL_LAB_WH
    WAREHOUSE_SIZE = 'MEDIUM'
    AUTO_SUSPEND = 60
    AUTO_RESUME = TRUE
    INITIALLY_SUSPENDED = TRUE;

SHOW WAREHOUSES;
```

Inspect the warehouse name, size, state, auto_suspend and auto_resume. Snowflake checks inactivity approximately every 30 seconds. The threshold cannot guarantee the exact suspension second.

---

## 51.7 Choosing Auto-Suspend Correctly

Compare the distribution of idle gaps with resume latency, cache warming, workload deadlines and measured compute credits. Try one change during a representative test window. Restore the original setting if latency breaches the service objective or credits per completed job rise.

---

## 51.8 Multi-Cluster Warehouse Billing

Multi-cluster warehouses require Enterprise Edition or higher. This optional sandbox example limits auto-scaling to four clusters.

```sql
CREATE WAREHOUSE CH51_ANALYTICS_LAB_WH
    WAREHOUSE_SIZE = 'LARGE'
    MIN_CLUSTER_COUNT = 1
    MAX_CLUSTER_COUNT = 4
    SCALING_POLICY = 'STANDARD'
    AUTO_SUSPEND = 60
    AUTO_RESUME = TRUE
    INITIALLY_SUSPENDED = TRUE;
```

At the Gen1 Large rate, one cluster running for an hour plus three additional clusters running for 15 minutes each consumes 8 × (1 + 3 × 0.25) = 14 compute credits. Four clusters running the entire hour would consume 32. Confirm actual cluster changes in [Chapter 48](48-warehouse-monitoring.md).

---

## 51.9 Scaling Policy

Snowflake multi-cluster warehouses support scaling policies such as:

```text
STANDARD
ECONOMY
```

`STANDARD` prioritizes reducing query queuing.

`ECONOMY` attempts to conserve credits by keeping additional clusters
running only when enough work exists to justify them.

Selection depends on workload priorities:

```text
Latency-sensitive BI
        ↓
STANDARD

Cost-sensitive workloads
        ↓
Consider ECONOMY
```

Always validate the impact using real workload measurements.

---

## 51.10 Cloud Services Credits

For standard warehouse usage, calculate the allowance once per account per UTC day. The adjustment is the negative of the smaller of actual cloud services credits and 10% of eligible warehouse compute credits. Serverless compute does not increase this allowance.

| Warehouse compute | Cloud services | Adjustment | Billed credits for these components |
|---:|---:|---:|---:|
| 100 | 7 | −7 | 100 |
| 100 | 16 | −10 | 106 |

Unused allowance does not carry forward. The two days total 206 billed credits. Combining the days before applying the allowance would incorrectly produce 203.

```sql
SELECT usage_date, service_type,
       SUM(credits_used_compute) AS compute_credits,
       SUM(credits_used_cloud_services) AS cloud_credits,
       SUM(credits_used) AS metered_credits,
       SUM(credits_adjustment_cloud_services) AS signed_adjustment,
       SUM(credits_billed) AS billed_credits
FROM SNOWFLAKE.ACCOUNT_USAGE.METERING_DAILY_HISTORY
WHERE usage_date >= DATEADD(day, -30, $report_end)
  AND usage_date < $report_end
GROUP BY usage_date, service_type
ORDER BY usage_date DESC, billed_credits DESC;
```

Use the signed adjustment as reported. Adding it to metered credits should reproduce billed credits. Do not subtract a negative adjustment or apply the allowance again per warehouse.

---

## 51.11 Serverless Compute

Some Snowflake capabilities do not require the customer to explicitly
manage a virtual warehouse.

Snowflake manages the compute infrastructure automatically.

Examples can include:

-   Snowpipe
-   Serverless Tasks
-   Automatic Clustering
-   Search Optimization
-   Materialized View Maintenance
-   Query Acceleration

The major operational difference is:

```text
Warehouse compute

You control:
size
suspend
resume
scaling

Serverless compute

Snowflake controls:
compute provisioning
scaling
execution resources
```

Serverless services are convenient, but they must still be monitored for
cost.

---

## 51.12 Warehouse Metering History

Inspect individual hourly records first. Compute can lag by three hours. Cloud services and query-attributed credits can lag by six hours.

```sql
SELECT start_time, end_time, warehouse_id, warehouse_name,
       credits_used_compute, credits_used_cloud_services, credits_used
FROM SNOWFLAKE.ACCOUNT_USAGE.WAREHOUSE_METERING_HISTORY
WHERE start_time >= DATEADD(day, -7, $report_end)
  AND start_time < $report_end
ORDER BY start_time DESC, warehouse_id;
```

Each row covers a metering interval. Missing rows require a freshness and activity check. This source excludes the daily cloud services adjustment.

---

## 51.13 Credits by Warehouse

```sql
SELECT warehouse_id, warehouse_name,
       SUM(credits_used_compute) AS compute_credits,
       SUM(credits_used_cloud_services) AS cloud_credits,
       SUM(credits_used) AS metered_credits
FROM SNOWFLAKE.ACCOUNT_USAGE.WAREHOUSE_METERING_HISTORY
WHERE start_time >= DATEADD(day, -30, $report_end)
  AND start_time < $report_end
GROUP BY warehouse_id, warehouse_name
ORDER BY metered_credits DESC;
```

Keep IDs to distinguish recreated warehouses. A rename may split the same ID across multiple labels. Consolidate by ID for comparisons over time.

---

## 51.14 Daily Credit Consumption

```sql
SELECT TO_DATE(start_time) AS usage_day,
       SUM(credits_used_compute) AS compute_credits,
       SUM(credits_used) AS metered_credits
FROM SNOWFLAKE.ACCOUNT_USAGE.WAREHOUSE_METERING_HISTORY
WHERE start_time >= DATEADD(day, -30, $report_end)
  AND start_time < $report_end
GROUP BY 1
ORDER BY 1;
```

Compare weekdays with comparable weekdays. A movement from 127 to 390 metered credits is an increase of 263 credits, approximately 207%. Check release schedules and planned backfills before escalating.

---

## 51.15 Hourly Credit Analysis

```sql
SELECT DATE_TRUNC('hour', start_time) AS usage_hour, warehouse_id,
       SUM(credits_used_compute) AS compute_credits
FROM SNOWFLAKE.ACCOUNT_USAGE.WAREHOUSE_METERING_HISTORY
WHERE start_time >= DATEADD(day, -7, $report_end)
  AND start_time < $report_end
GROUP BY 1, 2
ORDER BY 1 DESC, compute_credits DESC;
```

Use this to reconstruct an incident after metering arrives. For live symptoms, start with application telemetry and current warehouse activity.

---

## 51.16 Top Credit-Consuming Warehouses

```sql
SELECT warehouse_id, SUM(credits_used_compute) AS compute_credits
FROM SNOWFLAKE.ACCOUNT_USAGE.WAREHOUSE_METERING_HISTORY
WHERE start_time >= DATEADD(day, -30, $report_end)
  AND start_time < $report_end
GROUP BY warehouse_id
ORDER BY compute_credits DESC
LIMIT 10;
```

This ranks compute only. The largest consumer may have steady usage. Use section 51.36 to isolate changes.

---

## 51.17 Query-Level Cost Investigation

Rank by attributed credits. Join to Query History for elapsed time, overload queueing and scan volume. Avoid exporting SQL text or sensitive literals.

```sql
SELECT a.query_id, a.warehouse_id, a.warehouse_name, a.start_time,
       a.credits_attributed_compute AS warehouse_credits,
       COALESCE(a.credits_used_query_acceleration, 0) AS acceleration_credits,
       a.credits_attributed_compute
         + COALESCE(a.credits_used_query_acceleration, 0) AS query_credits,
       q.total_elapsed_time AS elapsed_ms,
       q.queued_overload_time AS overload_ms, q.bytes_scanned
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_ATTRIBUTION_HISTORY a
LEFT JOIN SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY q
  ON q.query_id = a.query_id
 AND q.start_time >= DATEADD(day, -1, $report_end)
 AND q.start_time < $report_end
WHERE a.start_time >= DATEADD(day, -1, $report_end)
  AND a.start_time < $report_end
ORDER BY query_credits DESC
LIMIT 50;
```

Attribution can lag by eight hours and excludes idle time. Adaptive Warehouse jobs use QUERY_METERING_HISTORY instead. A query crossing midnight belongs to its start day here, while warehouse metering splits consumption by hour. Compare only the warehouse portion against warehouse compute. Query Acceleration is a separate service.

---

## 51.18 Warehouse Utilization vs. Query Workload

High warehouse credit consumption does not necessarily mean the
warehouse is incorrectly sized.

Investigate:

```text
Warehouse runtime
       ↓
Query volume
       ↓
Query duration
       ↓
Queueing
       ↓
Data scanned
       ↓
Concurrency
```

Optimization should focus on **cost per useful workload**, not simply
the lowest possible credit consumption.

---

## 51.19 Storage Billing

Storage is billed separately from warehouse compute.

Storage consumption can include:

-   Active table data
-   Time Travel data
-   Fail-safe data
-   Stage storage
-   Other supported storage categories

A warehouse being suspended does not eliminate storage charges.

```text
Warehouse suspended
        ≠
Zero Snowflake cost
```

---

## 51.20 Time Travel and Storage Cost

Time Travel retains historical table data for recovery and historical
querying.

Higher retention periods can increase storage consumption.

Check table configuration:

```sql
SHOW TABLES;
```

Avoid unnecessarily long retention periods for transient or easily
reproducible datasets.

---

## 51.21 Transient and Temporary Data

For workloads where long-term recovery capabilities are unnecessary,
consider appropriate Snowflake object types such as:

```text
TRANSIENT
TEMPORARY
```

These can reduce some historical storage overhead.

However, they also change recovery characteristics.

Never change table type or retention policy solely for cost savings
without understanding the recovery implications.

---

## 51.22 Data Transfer Costs

Data movement can also contribute to cost.

Examples include:

-   Cross-region replication
-   Cross-cloud data movement
-   Data egress
-   Replication and failover architectures

When investigating Snowflake cost increases, do not assume the entire
increase came from warehouses.

---

## 51.23 Resource Monitors

Resource monitors track assigned warehouse usage, including supporting cloud services before the daily adjustment. Snowflake-managed serverless services such as Snowpipe fall outside their control. An account monitor and an individual warehouse monitor can both affect the same warehouse.

**Optional administrator exercise.** Creation and warehouse assignment require ACCOUNTADMIN. Keep reporting roles read-only. Use only a new, dedicated lab warehouse from section 51.6. Verify its identity and confirm that it has no existing monitor. The sample quota is illustrative. Use a unique monitor name and validate notification recipients first.

```sql
CREATE RESOURCE MONITOR CH51_LAB_MONITOR
  WITH CREDIT_QUOTA = 1000
       FREQUENCY = MONTHLY
       START_TIMESTAMP = IMMEDIATELY
  TRIGGERS
       ON 75 PERCENT DO NOTIFY
       ON 90 PERCENT DO NOTIFY;

ALTER WAREHOUSE CH51_ETL_LAB_WH
  SET RESOURCE_MONITOR = CH51_LAB_MONITOR;

SHOW RESOURCE MONITORS;
SHOW WAREHOUSES;
```

Confirm the assignment, next reset and thresholds. With an immediate start the reset day depends on the start date. Do not generate spend to test notifications. Use the cleanup guidance in section 51.44.

---

## 51.24 Resource Monitor Actions

| Action | Effect on a standard warehouse |
|---|---|
| NOTIFY | Sends a threshold notification to configured recipients and leaves compute running. |
| SUSPEND | Lets running statements finish before suspending compute. |
| SUSPEND_IMMEDIATE | Cancels running statements and suspends compute. |

Thresholds can be exceeded before enforcement. A monitor is an operational control with possible overrun. Before enabling suspension, identify dependent jobs, the on-call owner, a safe retry plan and the authorized recovery procedure. A manual resume can remain blocked by an exhausted monitor. Check both account and warehouse quotas before attempting recovery. Adaptive Warehouses use disable semantics for both suspension actions.

---

## 51.25 Snowflake Budgets

A budget forecasts monthly compute credits for an account or a supported group of objects, including eligible serverless workloads. Configure the credit limit, recipients and escalation path. The budget limit alone sends alerts and does not stop consumption.

The default refresh can take up to 6.5 hours. A one-hour refresh tier is available at additional cost. Pair forecast warnings with a monitored warehouse control where interruption is acceptable. Track storage and transfer charges separately in currency.

---

## 51.26 Cost Allocation Using Tags

Large organizations should avoid treating the Snowflake bill as one
undifferentiated account-level number.

Useful allocation dimensions include:

-   Application
-   Environment
-   Team
-   Department
-   Cost center
-   Workload
-   Data product

Example:

```text
ENVIRONMENT = PROD
APPLICATION = PATIENT360
COST_CENTER = DATA_PLATFORM
```

Combined with usage and billing information, tags can help build
chargeback or showback models.

---

## 51.27 Recommended Warehouse Separation

Avoid running unrelated workloads through one giant warehouse.

Consider workload isolation:

```text
ETL_WH
BI_WH
ADHOC_WH
DATA_SCIENCE_WH
INGESTION_WH
```

Benefits include:

-   Better workload isolation
-   Clearer cost attribution
-   Independent scaling
-   Independent resource monitors
-   Simpler troubleshooting

---

## 51.28 Estimate Idle Compute

Compare compute with the portion attributed to queries over identical metering intervals. A missing attribution value leaves the estimate unknown. Adaptive Warehouses have NULL attribution in this view.

```sql
SELECT warehouse_id,
       SUM(credits_used_compute) AS compute_credits,
       COUNT(*) - COUNT(credits_attributed_compute_queries) AS missing_hours,
       CASE WHEN COUNT(credits_attributed_compute_queries) = COUNT(*)
            THEN SUM(credits_used_compute) - SUM(credits_attributed_compute_queries)
       END AS estimated_idle_credits
FROM SNOWFLAKE.ACCOUNT_USAGE.WAREHOUSE_METERING_HISTORY
WHERE start_time >= DATEADD(day, -7, $report_end)
  AND start_time < $report_end
GROUP BY warehouse_id
ORDER BY estimated_idle_credits DESC NULLS LAST;
```

The count only covers returned rows. Check for missing intervals before acting. If compute was 80 credits and attribution was 62, investigate the 18-credit difference. Check idle gaps, minimum billing periods and the latency cost of a cold start. Some idle capacity may protect an interactive service objective.

---

## 51.29 Detecting Credit Spikes

A practical operational workflow:

```text
Snowflake bill/credit alert
          ↓
Check account-level consumption
          ↓
Identify service type
          ↓
Identify warehouse/serverless feature
          ↓
Determine spike window
          ↓
Correlate with query/workload history
          ↓
Identify user/application/job
          ↓
Determine expected vs abnormal usage
          ↓
Optimize or apply guardrail
```

Do not immediately resize or suspend warehouses before identifying the
workload.

---

## 51.30 Troubleshooting Unexpected Credit Consumption

Compare two adjacent seven-day periods. Summing across service types too early can hide an increase in one category behind a decrease in another.

```sql
WITH daily AS (
    SELECT usage_date, service_type, SUM(credits_billed) AS billed
    FROM SNOWFLAKE.ACCOUNT_USAGE.METERING_DAILY_HISTORY
    WHERE usage_date >= DATEADD(day, -14, $report_end)
      AND usage_date < $report_end
    GROUP BY 1, 2
), periods AS (
    SELECT service_type,
           SUM(IFF(usage_date < DATEADD(day, -7, $report_end), billed, 0)) AS prior_7d,
           SUM(IFF(usage_date >= DATEADD(day, -7, $report_end), billed, 0)) AS recent_7d
    FROM daily
    GROUP BY service_type
)
SELECT service_type, prior_7d, recent_7d, recent_7d - prior_7d AS change_credits,
       ROUND(100 * (recent_7d - prior_7d) / NULLIF(prior_7d, 0), 2) AS change_pct
FROM periods
ORDER BY change_credits DESC;
```

This assumes a service absent from a complete period had no consumption. Rule out delayed or missing data first. A new service has no meaningful percentage baseline. For warehouse compute, continue with section 51.36. For serverless charges, use the relevant feature history.

---

## 51.31 Incident Example

Daily warehouse compute rises from 150 to 650 credits. ANALYTICS_WH rises from 60 to 520 on the same basis. Its 460-credit increase explains 92% of the 500-credit change. Verify the remaining 40 credits separately.

Use query attribution to find repeated high-cost work. Correlate the query pattern with dashboard refresh logs and deployment times. Confirm that reducing refresh frequency still meets the reporting freshness requirement.

---

## 51.32 Common Causes of Unexpected Snowflake Cost

1.  Warehouse left running.
2.  Warehouse accidentally resized upward.
3.  Multi-cluster warehouse scaling aggressively.
4.  Large or inefficient queries.
5.  Repeated queries from an application.
6.  ETL job retry loops.
7.  Unexpected Snowpipe volume.
8.  Serverless task growth.
9.  Automatic clustering activity.
10. Search Optimization consumption.
11. Materialized view maintenance.
12. Query Acceleration Service.
13. Increased storage retention.
14. Cross-region or cross-cloud data movement.
15. Development workloads running on production-sized warehouses.

---

## 51.33 Cost Optimization Strategy

A good Snowflake optimization strategy should follow:

```text
Measure
   ↓
Attribute
   ↓
Understand
   ↓
Optimize
   ↓
Guardrail
   ↓
Monitor
```

Avoid immediately making every warehouse smaller simply because cost
increased.

Smaller warehouses can increase query duration and may not reduce total
credit consumption.

---

## 51.34 Warehouse Right-Sizing

Compare equivalent runs on Gen1 standard warehouses under the same cache conditions. Assume one cluster, no other workload and immediate suspension at completion.

| Size | Runtime | Credits per hour | Compute credits |
|---|---:|---:|---:|
| Medium | 20 min | 4 | 1.333 |
| Large | 10 min | 8 | 1.333 |
| Large | 15 min | 8 | 2.000 |

The ten-minute run halves latency at equal compute. The fifteen-minute run costs 50% more than Medium. Repeat with a representative workload and measure actual metering, queue time, spill, throughput and successful outputs before recommending a change.

---

## 51.35 Separate Production and Ad Hoc Compute

Recommended separation:

```text
PROD_ETL_WH
PROD_BI_WH
ADHOC_WH
DEV_WH
```

Then assign appropriate:

-   Warehouse sizes
-   Auto-suspend settings
-   Resource monitors
-   Roles
-   Budgets

This improves both reliability and cost governance. Warehouse-level credit metrics do not automatically identify individual application or team ownership; maintain an explicit warehouse-to-owner mapping and account for shared workloads.

---

## 51.36 Production Monitoring Queries

### Which warehouse changed most?

Compare the last day in the report with the same weekday one week earlier. Use full outer matching to retain newly active and previously active warehouse IDs.

```sql
WITH daily AS (
    SELECT TO_DATE(start_time) AS usage_day, warehouse_id,
           SUM(credits_used_compute) AS compute_credits
    FROM SNOWFLAKE.ACCOUNT_USAGE.WAREHOUSE_METERING_HISTORY
    WHERE start_time >= DATEADD(day, -8, $report_end)
      AND start_time < $report_end
    GROUP BY 1, 2
), recent_day AS (
    SELECT * FROM daily WHERE usage_day = DATEADD(day, -1, $report_end)
), prior_day AS (
    SELECT * FROM daily WHERE usage_day = DATEADD(day, -8, $report_end)
)
SELECT COALESCE(c.warehouse_id, p.warehouse_id) AS warehouse_id,
       p.compute_credits AS baseline_credits, c.compute_credits AS recent_credits,
       COALESCE(c.compute_credits, 0) - COALESCE(p.compute_credits, 0) AS change_credits
FROM recent_day c FULL OUTER JOIN prior_day p ON c.warehouse_id = p.warehouse_id
ORDER BY change_credits DESC;
```

Inspect NULL endpoints before treating them as zero. Check warehouse creation, retirement and metering freshness.

### Do the credit totals reconcile?

```sql
SELECT usage_date,
       SUM(credits_used) AS metered,
       SUM(credits_adjustment_cloud_services) AS adjustment,
       SUM(credits_billed) AS billed,
       SUM(credits_used) + SUM(credits_adjustment_cloud_services)
         - SUM(credits_billed) AS difference
FROM SNOWFLAKE.ACCOUNT_USAGE.METERING_DAILY_HISTORY
WHERE usage_date >= DATEADD(day, -7, $report_end) AND usage_date < $report_end
GROUP BY usage_date
ORDER BY usage_date;
```

Expect zero difference for complete records. Check missing dates, null inputs, adjustments and source freshness before escalating a discrepancy. This tests the credit arithmetic only.

### What was charged in currency?

Use an authorized billing role in an account with access to this organization view. Set the same report end date there. Choose the reviewed account by locator and region. The placeholders below must be replaced. Reseller customers may need a separate billing statement.

```sql
SELECT usage_date, currency, billing_type, rating_type, service_type,
       is_adjustment, SUM(usage_in_currency) AS amount
FROM SNOWFLAKE.ORGANIZATION_USAGE.USAGE_IN_CURRENCY_DAILY
WHERE account_locator = '<ACCOUNT_LOCATOR>'
  AND region = '<REGION>'
  AND usage_date >= DATEADD(day, -30, $report_end)
  AND usage_date < $report_end
GROUP BY 1, 2, 3, 4, 5, 6
ORDER BY usage_date DESC, currency, amount DESC;
```

Keep currencies separate. Check for month-end credits and adjustments. Figures can change until month close. Reconcile against the billing statement with FinOps before publishing chargeback figures.

---

## 51.37 Recommended FinOps Dashboard

A production Snowflake cost dashboard should include at least the following. Label each metric as **metered credits**, **adjusted/billed credits**, or **estimated currency cost**; do not combine them without explaining the conversion and adjustment basis:

-   Total credits/day
-   Credits by warehouse
-   Credits by service type
-   Credits by environment
-   Credits by application/team
-   Warehouse runtime
-   Warehouse size
-   Multi-cluster utilization
-   Top expensive workloads
-   Serverless consumption
-   Storage growth
-   Daily/weekly/monthly trend
-   Budget utilization
-   Anomaly alerts

Recommended trend windows:

```text
24 hours
7 days
30 days
90 days
```

---

## 51.38 Cost Alerting

Useful alerts include:

-   Daily credits above expected baseline
-   Warehouse credits above threshold
-   Credit growth above historical baseline
-   Unexpected serverless usage
-   Storage growth anomaly
-   Multi-cluster scaling anomaly
-   Resource monitor approaching quota

Avoid relying only on monthly invoices.

By the time the invoice arrives, the expensive workload may have been
running for weeks.

---

## 51.39 SRE/DBRE Investigation Checklist

When Snowflake cost unexpectedly increases:

```text
[ ] Confirm time window
[ ] Compare current usage with historical baseline
[ ] Check METERING_DAILY_HISTORY
[ ] Identify service type responsible
[ ] Check WAREHOUSE_METERING_HISTORY
[ ] Identify top warehouse
[ ] Check warehouse size changes
[ ] Check warehouse runtime
[ ] Check AUTO_SUSPEND
[ ] Check multi-cluster activity
[ ] Correlate with QUERY_HISTORY
[ ] Identify users/applications/jobs
[ ] Check retry loops
[ ] Check ingestion volume
[ ] Check serverless services
[ ] Check automatic clustering
[ ] Check Search Optimization
[ ] Check materialized view maintenance
[ ] Check storage growth
[ ] Check replication/data transfer
[ ] Confirm whether increase was expected
[ ] Implement optimization
[ ] Add preventive guardrails
```

---

## 51.40 Production Best Practices

1.  Enable sensible `AUTO_SUSPEND`.
2.  Use `AUTO_RESUME` where appropriate.
3.  Separate workloads by warehouse.
4.  Avoid oversized warehouses without evidence.
5.  Monitor credits daily.
6.  Track both warehouse and serverless consumption.
7.  Use resource monitors where appropriate.
8.  Use budgets for broader cost governance.
9.  Establish cost ownership.
10. Tag resources for attribution.
11. Baseline normal credit consumption.
12. Alert on anomalies.
13. Review multi-cluster scaling.
14. Investigate inefficient queries before simply increasing compute.
15. Regularly review unused or unnecessary services.
16. Include Snowflake cost review in operational capacity planning.

---

## 51.41 Production Scenario

Compare two complete days of warehouse compute.

| Warehouse | Baseline | Incident | Change |
|---|---:|---:|---:|
| INGESTION_WH | 40 | 42 | +2 |
| ETL_WH | 90 | 95 | +5 |
| BI_WH | 60 | 310 | +250 |
| ADHOC_WH | 20 | 22 | +2 |
| **Total credits** | **210** | **469** | **+259** |

BI_WH accounts for 250 / 259, or 96.5% of the increase. Set the exclusive end date to the day after the incident. Group by warehouse ID and query fingerprint to find frequently repeated work without exposing raw SQL.

```sql
SELECT warehouse_id, query_parameterized_hash,
       COUNT(*) AS attributed_executions,
       SUM(credits_attributed_compute) AS compute_credits,
       AVG(credits_attributed_compute) AS mean_credits_per_execution
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_ATTRIBUTION_HISTORY
WHERE warehouse_name = 'BI_WH'
  AND start_time >= DATEADD(day, -1, $report_end)
  AND start_time < $report_end
GROUP BY 1, 2
ORDER BY compute_credits DESC
LIMIT 20;
```

Repeat for the baseline day. A rise in executions with stable credits per execution points toward refresh frequency or retries. Higher cost per execution warrants checking pruning, data growth and the query profile. Verify the proposed fix against both dashboard freshness and credits per successful refresh.

---

## 51.42 Operational Decision Tree

| Finding | Next action |
|---|---|
| Monetary cost rose while billed credits stayed flat | Review effective rates, billing adjustments, storage and transfer. |
| Warehouse compute rose | Compare cluster runtime, size changes and idle credits. |
| Query attribution rose | Separate execution frequency from credits per execution. |
| Serverless credits rose | Inspect feature activity, job retries and input volume. |
| Cloud services rose | Compare actual usage and eligible daily warehouse compute. |
| Data is incomplete | Mark the report provisional and recheck after the relevant delay. |

---

## 51.43 Key Takeaways

1.  Snowflake compute consumption is measured in credits.
2.  Credit price depends on the account's commercial arrangement.
3.  Warehouse size determines credit burn rate.
4.  Warehouse runtime determines how long that rate applies.
5.  Auto-suspend is one of the simplest cost controls.
6.  Multi-cluster warehouses can multiply compute consumption.
7.  Serverless services consume resources independently of user-managed
    warehouses.
8.  Storage and data transfer are separate cost dimensions.
9.  `ACCOUNT_USAGE` views are essential for cost investigations.
10. Cost should be attributed to workloads, applications, and teams.
11. Resource monitors and budgets provide important guardrails.
12. A credit spike should be traced from account → service → warehouse →
    query → user/application/job.
13. Smaller warehouses do not automatically mean lower total cost.
14. Optimize cost per useful workload rather than simply minimizing
    compute size.
15. Snowflake cost management should be treated as an ongoing SRE/DBRE
    operational responsibility.

---

## 51.44 Chapter Completion Checklist

After completing this chapter, you should be able to:

-   Explain Snowflake credits.
-   Explain warehouse compute billing.
-   Understand warehouse size and credit relationships.
-   Explain auto-suspend/resume cost implications.
-   Understand multi-cluster warehouse billing.
-   Distinguish warehouse and serverless compute.
-   Understand Cloud Services consumption.
-   Separate compute, storage, and transfer costs.
-   Query warehouse credit history.
-   Analyze daily and hourly credit consumption.
-   Identify expensive warehouses.
-   Correlate credit spikes with query history.
-   Use resource monitors as guardrails.
-   Understand the role of Snowflake Budgets.
-   Design workload-level cost attribution.
-   Troubleshoot unexpected credit consumption.
-   Establish production Snowflake FinOps monitoring.

### Read-only practice

Use the two days in section 51.10 and the warehouse totals in section 51.41. Calculate the billed credits, identify the largest contributor and explain which source would confirm the monetary charge. Check your work against 206 billed credits, BI_WH at 96.5% of the warehouse increase and USAGE_IN_CURRENCY_DAILY. The examples describe separate datasets.

### Optional sandbox cleanup

In a separate administrator session, confirm the account, object names and creation records. Check that no other workload uses the warehouses and that the monitor has no other assignments. Skip any statement for an object you did not create. If ownership or dependencies are uncertain, leave the object in place for review.

```sql
ALTER WAREHOUSE CH51_ETL_LAB_WH UNSET RESOURCE_MONITOR;
DROP RESOURCE MONITOR CH51_LAB_MONITOR;
DROP WAREHOUSE CH51_ANALYTICS_LAB_WH;
DROP WAREHOUSE CH51_ETL_LAB_WH;
```

Only run the first two statements if you completed the monitor exercise. Verify removal with SHOW WAREHOUSES and SHOW RESOURCE MONITORS. Close the reporting session to discard the temporary session settings.

### Snowflake documentation

- [Daily metering and billed credits](https://docs.snowflake.com/en/sql-reference/account-usage/metering_daily_history)
- [Warehouse metering](https://docs.snowflake.com/en/sql-reference/account-usage/warehouse_metering_history)
- [Query attribution](https://docs.snowflake.com/en/sql-reference/account-usage/query_attribution_history)
- [Usage in currency](https://docs.snowflake.com/en/sql-reference/organization-usage/usage_in_currency_daily)
- [CREATE WAREHOUSE](https://docs.snowflake.com/en/sql-reference/sql/create-warehouse)
- [Hourly service metering](https://docs.snowflake.com/en/sql-reference/account-usage/metering_history)
- [Compute costs and cloud services adjustment](https://docs.snowflake.com/en/user-guide/cost-understanding-compute)
- [Warehouse sizes and billing](https://docs.snowflake.com/en/user-guide/warehouses-overview)
- [Multi-cluster warehouses](https://docs.snowflake.com/en/user-guide/warehouses-multicluster)
- [Resource monitor scope](https://docs.snowflake.com/en/user-guide/resource-monitors)
- [Budgets](https://docs.snowflake.com/en/user-guide/budgets)
- [Cost attribution](https://docs.snowflake.com/en/user-guide/cost-attributing)
- [CREATE RESOURCE MONITOR](https://docs.snowflake.com/en/sql-reference/sql/create-resource-monitor)
- [Query history](https://docs.snowflake.com/en/sql-reference/account-usage/query_history)

Next up is [Chapter 52 — Snowflake Resource Monitors, Budgets & Cost Controls](52-snowflake-resource-monitors-budgets-cost-controls.md).
