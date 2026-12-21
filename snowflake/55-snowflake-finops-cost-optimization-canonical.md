# Chapter 55 — Snowflake FinOps & Cost Optimization

## 55.1 Overview

A team reports a 50% increase in credits. Before recommending a resize, determine which services changed, how much useful work they delivered and whether performance or recovery requirements changed. This chapter takes a DBRE/SRE from that question to an evidence-based optimization decision.

**Review status** — Technical, editorial and static SQL review completed. Live Snowflake execution remains deferred.

Use a dedicated session with an approved reporting warehouse and read access to the relevant Account Usage views. Run section 55.5 first. The optional currency query in section 55.10 requires organization billing access. These examples change session settings only. Running reports can consume compute credits.

For background, see [credit billing](51-snowflake-credit-billing-model.md), [cost controls](52-snowflake-resource-monitors-budgets-cost-controls.md), [storage charges](53-snowflake-storage-cost-analysis.md) and [incident response](54-snowflake-resource-monitors-cost-controls.md).

## 55.2 Choose the measurement before comparing costs

| Question | Source | Measure |
|---|---|---|
| Which service changed? | METERING_DAILY_HISTORY | Metered and billed credits |
| Which warehouse changed? | WAREHOUSE_METERING_HISTORY | Compute and cloud services credits |
| Which statements drove compute? | QUERY_ATTRIBUTION_HISTORY | Attributed warehouse and acceleration credits |
| How much was charged? | USAGE_IN_CURRENCY_DAILY | Monetary charges and adjustments |
| Was the work useful? | Application or scheduler records | Successful business outcomes and service levels |

These are overlapping views of consumption. Adding warehouse and query credits to account credits would count the same work multiple times. Review storage, transfer, replication and feature-specific charges when the currency trend diverges from compute.

## 55.3 FinOps Is Not Just Cost Cutting

A workload consuming many credits is not automatically inefficient.

FinOps considers cost, utilization, business value, performance,
reliability, and ownership together.

------------------------------------------------------------------------

## 55.4 The FinOps operating model

| Decision | Evidence | Suggested lead |
|---|---|---|
| Identify a change | Matched reporting windows and service totals | DBRE/SRE |
| Confirm the business reason | Volume, release and schedule changes | Workload owner |
| Select an intervention | Unit cost, correctness, latency and recovery risk | Engineering |
| Verify financial impact | Contract rates, currency and adjustments | FinOps |
| Prevent recurrence | Alert, owner, rollback plan and review date | Platform team |

## 55.5 Start with account-level consumption

This setup uses an exclusive UTC midnight at least eight hours in the past. Daily metering can lag by three hours and query attribution by eight. Check completeness before reporting. For incident analysis, set report_end to the UTC date after the day being investigated.

```sql
ALTER SESSION SET TIMEZONE = 'UTC';
SET report_end = TO_DATE(DATEADD(hour, -8, CURRENT_TIMESTAMP()));

SELECT usage_date, service_type,
       SUM(credits_used) AS metered_credits,
       SUM(credits_adjustment_cloud_services) AS signed_adjustment,
       SUM(credits_billed) AS billed_credits
FROM SNOWFLAKE.ACCOUNT_USAGE.METERING_DAILY_HISTORY
WHERE usage_date >= DATEADD(day, -30, $report_end)
  AND usage_date < $report_end
GROUP BY 1, 2
ORDER BY usage_date DESC, billed_credits DESC;
```

Add the signed cloud services adjustment to metered credits once to reconcile billed credits. Prices can vary by service. Section 55.10 shows how to verify monetary charges.

## 55.6 Monthly credit trend

Use six completed calendar months to avoid a partial current month and the 365-day retention boundary. When using a historical report date, confirm the start of the window is still available.

```sql
SELECT DATE_TRUNC('month', usage_date) AS usage_month, service_type,
       COUNT(DISTINCT usage_date) AS days_with_records,
       SUM(credits_used) AS metered_credits,
       SUM(credits_billed) AS billed_credits
FROM SNOWFLAKE.ACCOUNT_USAGE.METERING_DAILY_HISTORY
WHERE usage_date >= DATEADD(month, -6, DATE_TRUNC('month', $report_end))
  AND usage_date < DATE_TRUNC('month', $report_end)
GROUP BY 1, 2
ORDER BY usage_month, billed_credits DESC;
```

A service can be inactive on some days. Check the account calendar and source freshness before assuming missing rows mean zero usage. Compare daily rates as well as totals when month lengths differ.

## 55.7 Warehouse cost attribution

```sql
SELECT warehouse_id, warehouse_name,
       SUM(credits_used_compute) AS compute_credits,
       SUM(credits_used_cloud_services) AS cloud_credits,
       SUM(credits_used) AS metered_credits
FROM SNOWFLAKE.ACCOUNT_USAGE.WAREHOUSE_METERING_HISTORY
WHERE start_time >= DATEADD(day, -30, $report_end)
  AND start_time < $report_end
GROUP BY 1, 2
ORDER BY compute_credits DESC;
```

Keep the warehouse ID when following renames or recreations. Compute can lag by three hours and cloud services by six. This report includes metered cloud services before the account-level daily adjustment.

## 55.8 Cost Attribution Requires Ownership

Every production warehouse should ideally have environment, application,
team, owner, workload type, cost center, and criticality metadata.

Example naming:

```text
PROD_ETL_PATIENT360_WH
PROD_BI_FINANCE_WH
DEV_DS_EXPERIMENT_WH
```

------------------------------------------------------------------------

## 55.9 Object tags and query tags

Use object tags for durable dimensions such as environment, cost center and owner. Use a session QUERY_TAG to identify the application or job using shared compute. Restore the prior value before a pooled connection is reused. Exclude personal information, tokens and sensitive literals.

Keep a dated owner mapping and an explicit unallocated category. A name or tag recorded today may differ from ownership during the billing period.

## 55.10 Showback and chargeback

Showback reports consumption to the responsible teams. Chargeback assigns monetary amounts using an agreed allocation policy. Agree on idle time, shared costs, untagged work and adjustments before issuing charges.

For example, a warehouse consumes 100 compute credits. Team A has 60 attributed credits, Team B has 30 and 10 are idle. If the policy allocates idle time proportionally, A receives 60 + 10 × 60/90 = 66.67 credits and B receives 33.33. If idle cost stays with the platform, the split is 60, 30 and 10. Report the policy with the numbers.

**Optional billing check.** Replace the account locator and region. If switching accounts, repeat the session setup. Keep currencies and adjustment lines separate.

```sql
SELECT DATE_TRUNC('month', usage_date) AS usage_month,
       currency, billing_type, rating_type, service_type, is_adjustment,
       SUM(usage_in_currency) AS amount
FROM SNOWFLAKE.ORGANIZATION_USAGE.USAGE_IN_CURRENCY_DAILY
WHERE account_locator = '<ACCOUNT_LOCATOR>'
  AND region = '<REGION>'
  AND usage_date >= DATEADD(month, -3, DATE_TRUNC('month', $report_end))
  AND usage_date < DATE_TRUNC('month', $report_end)
GROUP BY 1, 2, 3, 4, 5, 6
ORDER BY 1, 2, 3, 4, 5, 6;
```

The view can lag by 72 hours. Figures can change until month close. Reconcile the reviewed amount to the statement before chargeback. If reseller terms restrict access, use the authorized billing statement.

## 55.11 Daily warehouse baseline

Compare the latest completed day with the four preceding matching weekdays. The query uses warehouse IDs and counts actual baseline observations.

```sql
WITH daily AS (
    SELECT warehouse_id, TO_DATE(start_time) AS usage_day,
           SUM(credits_used_compute) AS compute_credits
    FROM SNOWFLAKE.ACCOUNT_USAGE.WAREHOUSE_METERING_HISTORY
    WHERE start_time >= DATEADD(day, -29, $report_end)
      AND start_time < $report_end
    GROUP BY 1, 2
), comparison AS (
    SELECT warehouse_id,
           MAX(IFF(usage_day = DATEADD(day, -1, $report_end),
                   compute_credits, NULL)) AS observed,
           AVG(IFF(usage_day < DATEADD(day, -1, $report_end),
                   compute_credits, NULL)) AS baseline,
           COUNT(IFF(usage_day < DATEADD(day, -1, $report_end),
                     compute_credits, NULL)) AS baseline_days
    FROM daily
    WHERE DAYOFWEEKISO(usage_day) = DAYOFWEEKISO(DATEADD(day, -1, $report_end))
    GROUP BY warehouse_id
)
SELECT warehouse_id, observed, baseline, baseline_days,
       observed - baseline AS change_credits,
       ROUND(100 * (observed - baseline) / NULLIF(baseline, 0), 2) AS change_pct,
       CASE WHEN observed IS NULL THEN 'CHECK ACTIVITY'
            WHEN baseline_days < 4 OR baseline = 0 THEN 'REVIEW BASELINE'
            WHEN observed >= baseline * 1.5 AND observed - baseline >= 25
              THEN 'INVESTIGATE'
            ELSE 'WITHIN RULE' END AS review_status
FROM comparison
ORDER BY change_credits DESC NULLS LAST;
```

## 55.12 Detect warehouse cost spikes

Check new or retired warehouses, missing history and planned business events before routing an alert. A warehouse absent throughout the comparison window needs a separate inventory check. Month-end processing and holidays may need a different baseline.

## 55.13 Test the anomaly rule

The sample requires at least 50% growth and 25 additional credits. Tune both thresholds to the workload.

| Prior observations | Baseline | Observed | Expected result |
|---:|---:|---:|---|
| 4 | 100 | 150 | INVESTIGATE |
| 4 | 10 | 20 | WITHIN RULE |
| 3 | 100 | 180 | REVIEW BASELINE |
| 4 | 0 | 60 | REVIEW BASELINE |
| 4 | 100 | Missing | CHECK ACTIVITY |

## 55.14 Investigate the queries behind the spike

Substitute the warehouse ID from section 55.11. Rank by attributed compute. The join adds elapsed time and scan volume without disclosing raw SQL.

```sql
SET target_wh_id = 12345;

SELECT a.query_id, a.query_parameterized_hash,
       a.credits_attributed_compute AS compute_credits,
       COALESCE(a.credits_used_query_acceleration, 0) AS acceleration_credits,
       q.execution_status, q.total_elapsed_time AS elapsed_ms,
       q.queued_overload_time AS overload_ms, q.bytes_scanned
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_ATTRIBUTION_HISTORY a
LEFT JOIN SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY q
  ON q.query_id = a.query_id
 AND q.start_time >= DATEADD(day, -1, $report_end)
 AND q.start_time < $report_end
WHERE a.warehouse_id = $target_wh_id
  AND a.start_time >= DATEADD(day, -1, $report_end)
  AND a.start_time < $report_end
ORDER BY compute_credits DESC
LIMIT 100;
```

For frequent small queries, aggregate the full interval by parameterized hash before applying a limit. Compare execution count and credits per execution with a matched day. Confirm duplicate retries using scheduler run IDs.

## 55.15 Where attribution differs from billing

Concurrent queries share warehouse resources. Multiplying each elapsed time by the full warehouse rate double-counts overlapping work and can include queue time. Query attribution excludes idle compute. Query Acceleration is tracked separately. Adaptive Warehouse jobs use QUERY_METERING_HISTORY.

Query History can lag by 45 minutes. Treat missing joined details as unknown. A statement spanning midnight is selected by start time here, whereas warehouse metering reports hourly intervals. Keep any unexplained difference visible until reconciled.

## 55.16 Estimate idle compute

```sql
WITH usage_by_wh AS (
    SELECT warehouse_id, SUM(credits_used_compute) AS compute_credits,
           CASE WHEN COUNT(credits_attributed_compute_queries) = COUNT(*)
                THEN SUM(credits_used_compute) - SUM(credits_attributed_compute_queries)
           END AS idle_credits
    FROM SNOWFLAKE.ACCOUNT_USAGE.WAREHOUSE_METERING_HISTORY
    WHERE start_time >= DATEADD(day, -7, $report_end)
      AND start_time < $report_end
    GROUP BY warehouse_id
)
SELECT warehouse_id, compute_credits, idle_credits,
       ROUND(100 * idle_credits / NULLIF(compute_credits, 0), 2) AS idle_pct
FROM usage_by_wh
ORDER BY idle_credits DESC NULLS LAST;
```

The estimate remains NULL when a returned hour lacks attribution, including Adaptive Warehouses. Check for missing hours separately. A warm warehouse can protect latency. Prioritize large absolute idle consumption where faster suspension is compatible with service objectives.

## 55.17 Inspect auto-suspend

```sql
SHOW WAREHOUSES
  ->> SELECT "name", "state", "size", "auto_suspend", "auto_resume",
             "min_cluster_count", "max_cluster_count", "scaling_policy"
      FROM $1 ORDER BY "name";
```

Compare settings with idle gaps, latency and the schedule. Inventory visibility depends on the current role. Test an approved change on one representative workload and record the prior configuration for rollback.

## 55.18 Evaluate auto-resume

Auto-resume allows submitted queries to restart a suspended standard warehouse. Frequent polling can therefore trigger repeated starts. Each standard warehouse start carries a 60-second minimum. Check client retries and health checks before shortening auto-suspend.

## 55.19 Do Not Optimize Auto-Suspend in Isolation

Aggressive suspension can cause frequent suspend/resume cycles. Evaluate
query arrival patterns, SLA, warehouse cache usefulness, cost, and
latency tolerance together.

------------------------------------------------------------------------

## 55.20 Warehouse Right-Sizing

Smaller does not automatically mean cheaper.

Evaluate warehouse size together with runtime and SLA.

------------------------------------------------------------------------

## 55.21 Right-sizing test

Run the same input and concurrency mix under comparable cache conditions. Count successful, reconciled outputs. Include idle time and retries in the measured warehouse window. The example assumes 100 successful batches and a 12-minute P95 objective.

| Candidate | Compute credits | Credits per batch | P95 duration | Decision |
|---|---:|---:|---:|---|
| Existing | 120 | 1.20 | 10 min | Baseline |
| Smaller | 110 | 1.10 | 15 min | Reject on latency |
| Tuned query | 96 | 0.96 | 9 min | Verify output and retry rate |

The tuned query uses 20% fewer compute credits for equal output. Check other service charges before reporting monetary savings. Roll back if correctness, service levels or recovery requirements fail.

## 55.22 Oversized Warehouses

Possible indicators include very short queries, low workload volume, low
concurrency, large warehouse size, high credit consumption, and no
measurable SLA benefit.

Test changes before production rollout.

------------------------------------------------------------------------

## 55.23 Undersized Warehouses

Indicators can include long runtimes, queueing, spilling, SLA failures,
retries, and extended ETL windows.

An undersized warehouse can also waste money.

------------------------------------------------------------------------

## 55.24 Concurrency Cost

Monitor queued workload, cluster count, concurrency, and credit
consumption together.

------------------------------------------------------------------------

## 55.25 Multi-Cluster Warehouse FinOps

Additional clusters may be justified when they provide useful
throughput.

The FinOps question is whether scale-out delivered business value
relative to its consumption.

------------------------------------------------------------------------

## 55.26 Scaling Policy

Review queueing, cluster startup frequency, active duration, workloads
triggering scale-out, predictability, and opportunities for workload
isolation.

------------------------------------------------------------------------

## 55.27 Workload Isolation

Separate ETL, BI, ad hoc, data science, and administration where
appropriate.

Benefits include cost attribution, independent sizing, independent
auto-suspend, independent controls, reduced interference, and clearer
ownership.

------------------------------------------------------------------------

## 55.28 Development vs. Production

Development commonly supports stricter cost controls.

Production should remain SLA-driven with controlled scaling, ownership,
alerts, and change management.

Do not sacrifice production availability merely to enforce a low credit
ceiling.

------------------------------------------------------------------------

## 55.29 Serverless Consumption

Snowflake cost can include serverless and managed services in addition
to warehouses.

Review account metering by service type instead of assuming warehouses represent all compute consumption. Resource monitors are not a hard cap for serverless features, storage, or all account charges. Use budgets, usage alerts, service-specific telemetry, and owner accountability alongside warehouse monitors.

------------------------------------------------------------------------

## 55.30 Find major service consumers

Compare two equal seven-day windows. The query includes all reported services so the team can separate warehouse from serverless changes.

```sql
WITH periods AS (
    SELECT service_type,
           SUM(IFF(usage_date < DATEADD(day, -7, $report_end),
                   credits_billed, 0)) AS prior_credits,
           SUM(IFF(usage_date >= DATEADD(day, -7, $report_end),
                   credits_billed, 0)) AS recent_credits
    FROM SNOWFLAKE.ACCOUNT_USAGE.METERING_DAILY_HISTORY
    WHERE usage_date >= DATEADD(day, -14, $report_end)
      AND usage_date < $report_end
    GROUP BY service_type
)
SELECT service_type, prior_credits, recent_credits,
       recent_credits - prior_credits AS change_credits
FROM periods
ORDER BY change_credits DESC;
```

Check for missing dates before interpreting an absent service as zero. Investigate the largest positive changes with the service owner. A large stable service may contribute little to this week’s increase.

## 55.31 Automatic Clustering Cost

Evaluate whether clustering materially improves pruning and whether the
workload benefit justifies maintenance consumption.

Do not enable clustering automatically for every large table.

------------------------------------------------------------------------

## 55.32 Search Optimization Cost

Evaluate query frequency, latency, selectivity, SLA, maintenance cost,
and storage overhead.

Use Search Optimization where measurable workload benefit justifies its
cost.

------------------------------------------------------------------------

## 55.33 Query Acceleration Cost

Evaluate which queries benefit, additional consumption, SLA improvement,
and whether query optimization could address the problem first.

------------------------------------------------------------------------

## 55.34 Snowpipe cost optimization

For file-based Snowpipe ingestion, calculate credits from billable gigabytes and the applicable rate. CSV, JSON and XML use uncompressed size. Avro, ORC and Parquet use size in storage. For example, 80 GB of compressed CSV expanding to 400 GB plus 50 GB of Parquet represents 450 billable GB.

File count and cadence can affect processing latency. Consolidating files without changing billable volume does not itself reduce the per-GB ingestion charge. Check replayed inputs and separately billed services. Evaluate Snowpipe Streaming under its own pricing rules.

## 55.35 Dynamic table FinOps

Compare refresh warehouse credits, cloud services checks and materialized storage. Review target lag against actual downstream freshness, refresh mode, changed rows and dependency chains. A tighter target can increase scheduling and refresh work even if the business gains no useful freshness. Verify downstream delivery times after changing the refresh policy.

## 55.36 Storage FinOps

Include active storage, Time Travel, Fail-safe, clone-retained storage,
internal stages, high-churn tables, retention, and table types.

Storage optimization must remain recovery-aware.

------------------------------------------------------------------------

## 55.37 Cost of Data Duplication

Unmanaged physical copies can create unnecessary storage and governance
complexity.

Use Snowflake lifecycle features appropriately instead of creating
unmanaged backup/test copies.

------------------------------------------------------------------------

## 55.38 Temporary Environment Lifecycle

Temporary development, QA, incident, migration, and testing environments
should have owners and expiration policies.

Temporary resources without lifecycle management become permanent cost.

------------------------------------------------------------------------

## 55.39 Failed Queries and Retries

Monitor failure count, retry count, scheduler behavior, application
backoff, and duplicate execution.

Cost optimization includes eliminating useless work.

------------------------------------------------------------------------

## 55.40 Duplicate Workloads

Common examples include duplicate schedulers, old pipelines left
enabled, manual plus scheduled jobs, retry duplication, and redundant
dashboard queries.

Before tuning SQL, confirm the work needs to happen at all.

------------------------------------------------------------------------

## 55.41 Query Optimization Is FinOps

Review partition pruning, join strategy, filters, data model, repeated
scans, intermediate results, and query profiles.

Performance optimization often reduces compute consumption.

------------------------------------------------------------------------

## 55.42 Result Cache and Repeated Queries

Include repeated-query behavior in workload analysis. Do not design
solely around cache behavior.

------------------------------------------------------------------------

## 55.43 Cost Anomaly Investigation Runbook

```text
STEP 1  Confirm the increase
STEP 2  Determine service type
STEP 3  Determine time window
STEP 4  Identify warehouse/service
STEP 5  Identify workload owner
STEP 6  Compare with baseline
STEP 7  Check recent deployments
STEP 8  Check warehouse resizing
STEP 9  Check multi-cluster scaling
STEP 10 Check query volume
STEP 11 Check long-running queries
STEP 12 Check failed/retried queries
STEP 13 Check serverless consumption
STEP 14 Check storage growth
STEP 15 Check temporary resources
STEP 16 Determine expected vs abnormal
STEP 17 Contain if necessary
STEP 18 Correct root cause
STEP 19 Verify consumption returns to baseline
STEP 20 Add preventive control
```

------------------------------------------------------------------------

## 55.44 Emergency cost containment

Confirm whether the increase is expected, which users depend on the workload and whether the backlog can be replayed. For an accidental retry storm, pause the duplicate submission source through the authorized owner. Auto-resume can undo a manual warehouse suspension when another request arrives.

If interruption is necessary, record approval, running work, replay checkpoints and the rollback owner. Follow Chapter 54 for monitor checks and recovery. Verify successful outputs, backlog clearance and the post-change rate before closing the incident.

## 55.45 Recent Change Investigation

Whenever cost suddenly changes, ask what changed.

Review deployments, warehouse configuration, schedules, users,
applications, pipelines, dashboards, clustering, search optimization,
dynamic tables, Snowpipe, retention, data volume, and multi-cluster
configuration.

------------------------------------------------------------------------

## 55.46 Cost Baselines

Establish baselines at account, service, warehouse, application,
environment, and team levels.

Thresholds should be workload-specific.

------------------------------------------------------------------------

## 55.47 Define a useful denominator

For a pipeline, use the count of distinct business batches delivered correctly by the deadline. Deduplicate retries by batch ID. Include failed attempts and idle time in the cost numerator. Align both measurements to the same workload, interval and account.

For a dedicated warehouse, divide its compute credits by successful batches. For a shared warehouse, use the agreed allocation from section 55.10. Report a zero denominator as undefined and investigate the delivery failure.

## 55.48 Measure unit economics

The following exercise uses synthetic data. Replace the fixture with reconciled warehouse totals and successful batch counts for a real assessment.

```sql
WITH deliveries AS (
    SELECT column1 AS period_label, column2 AS compute_credits,
           column3 AS successful_batches
    FROM VALUES ('baseline', 120, 100), ('current', 144, 150), ('outage', 12, 0)
)
SELECT period_label, compute_credits, successful_batches,
       ROUND(compute_credits / NULLIF(successful_batches, 0), 3) AS credits_per_batch
FROM deliveries
ORDER BY period_label;
```

Expect 1.20, 0.96 and NULL. Total compute rises 20% while volume rises 50%. Credits per batch fall 20%. At baseline efficiency, 150 batches would have consumed 180 credits. The 36-credit difference is estimated avoided consumption. Actual consumption increased by 24 credits.

## 55.49 Forecasting

Forecasting should consider current consumption, workload growth, data
growth, user growth, new workloads, seasonality, retention, new
features, migrations, and DR expansion.

------------------------------------------------------------------------

## 55.50 Forecast scenario

Assume a 20,000-credit monthly baseline. A new project adds 3,000 credits independently of growth in existing workloads.

| Scenario | Existing workload growth | Monthly credits |
|---|---:|---:|
| Low | 10% | 25,000 |
| Expected | 20% | 27,000 |
| High | 30% | 29,000 |

The expected case is 20,000 × 1.20 + 3,000 = 27,000. Check that the new project is absent from the historical baseline. Forecast storage and transfer separately, then apply the correct prices by service. Track actuals against the forecast and explain variance by volume, unit efficiency and rate changes.

## 55.51 Optimization Backlog

Maintain an optimization backlog with estimated savings, risk, effort,
and priority.

Prioritize high-saving, low-risk, low-effort opportunities first.

------------------------------------------------------------------------

## 55.52 Validate an optimization

Record the owner, input volume, service levels, candidate change and rollback threshold before testing. Compare equivalent windows and include all affected services. Verify row counts, reconciliation totals and successful deliveries.

For example, if warehouse compute falls by 40 credits but acceleration grows by 15 credits, the net change across those two components is a 25-credit reduction. Verify actual charges at the applicable rates before claiming financial savings. Avoid counting the acceleration credits twice.

## 55.53 Do Not Move Cost Somewhere Else

Reducing one component can increase another.

Always measure workload-level and account-level outcomes after
optimization.

------------------------------------------------------------------------

## 55.54 Cost vs. Reliability

Replication, recovery protection, workload isolation, production
capacity, and retention can intentionally purchase reliability.

Do not automatically classify these costs as waste.

------------------------------------------------------------------------

## 55.55 Cost vs. Performance

The optimization target is the lowest sustainable cost that meets
required service levels.

------------------------------------------------------------------------

## 55.56 FinOps KPI Dashboard

Recommended KPIs include total credits, credits by
service/warehouse/environment/application/team, storage TB, cost
variance, forecast, idle warehouse percentage, failed workload cost,
anomalies, savings, and optimization backlog.

------------------------------------------------------------------------

## 55.57 Executive Dashboard vs. Engineering Dashboard

Executive dashboards emphasize spend, forecast, budget variance,
allocation, savings, and anomalies.

Engineering dashboards emphasize credits, runtime, queueing, query
volume, serverless usage, storage growth, failures, scaling events, and
expensive workloads.

------------------------------------------------------------------------

## 55.58 Weekly FinOps Review

```text
[ ] Account credit trend
[ ] Top warehouse consumers
[ ] Cost anomalies
[ ] Serverless consumption
[ ] Warehouse configuration changes
[ ] Failed/retried workloads
[ ] Storage anomalies
[ ] Temporary environments
[ ] Resource-monitor events
[ ] Optimization backlog
```

------------------------------------------------------------------------

## 55.59 Monthly FinOps Review

```text
[ ] Actual vs. forecast
[ ] Actual vs. budget
[ ] Cost by application
[ ] Cost by environment
[ ] Cost by team
[ ] Cost by service
[ ] Storage growth
[ ] Unit economics
[ ] Top optimization opportunities
[ ] Savings delivered
[ ] Upcoming projects
[ ] Capacity forecast
```

------------------------------------------------------------------------

## 55.60 FinOps Roles

SRE/DBRE/Platform teams typically handle monitoring, baselines, anomaly
detection, configuration, optimization, and incident response.

Data Engineering owns pipeline efficiency, data lifecycle, query design,
and ingestion efficiency.

Application teams own workload behavior, frequency, requirements, and
application context.

Finance/FinOps supports budgets, forecasts, allocation,
showback/chargeback, and financial reporting.

Cost management is shared responsibility.

------------------------------------------------------------------------

## 55.61 Production Governance Standards

```text
Every warehouse has an owner.
Every production warehouse has auto-suspend reviewed.
Every workload has an environment classification.
Large consumers have cost attribution.
Temporary resources have expiration.
Cost anomalies generate alerts.
Warehouse resizing follows change management.
Serverless features have measurable business justification.
Storage retention follows recovery requirements.
Monthly cost forecasts are maintained.
Optimizations have before/after measurements.
```

------------------------------------------------------------------------

## 55.62 Common FinOps Mistakes

1.  Focusing only on warehouse size.
2.  Assuming every expensive workload is wasteful.
3.  Ignoring serverless consumption.
4.  Ignoring storage.
5.  No workload ownership.
6.  No cost baseline.
7.  No anomaly alerts.
8.  Aggressively suspending production without considering SLA.
9.  Reducing recovery retention solely for cost.
10. Leaving temporary environments indefinitely.
11. Ignoring failed queries and retries.
12. Optimizing components without measuring total cost.
13. No before/after validation.
14. Treating FinOps as an annual cleanup.

------------------------------------------------------------------------

## 55.63 SRE/DBRE FinOps Checklist

```text
[ ] Account credit baseline established
[ ] Service-level consumption monitored
[ ] Warehouse consumption monitored
[ ] Storage consumption monitored
[ ] Serverless consumption monitored
[ ] Warehouse ownership documented
[ ] Cost-center attribution available
[ ] Environment classification available
[ ] Auto-suspend reviewed
[ ] Auto-resume reviewed
[ ] Warehouse sizing reviewed
[ ] Multi-cluster configuration reviewed
[ ] Failed/retried workloads monitored
[ ] Temporary environments tracked
[ ] Clone lifecycle governed
[ ] Cost anomalies alerted
[ ] Resource monitors configured where appropriate
[ ] Budgets/financial controls reviewed
[ ] Monthly forecast maintained
[ ] Optimization backlog maintained
[ ] Savings measured
[ ] SLA impact validated after optimization
```

------------------------------------------------------------------------

## 55.64 FinOps decision guide

| Observation | First investigation |
|---|---|
| Charges rise while billed credits stay flat | Check price mix, contract adjustments, storage and transfer. |
| Credits rise but credits per batch fall | Verify business volume and revise the forecast. |
| Compute rises while executions stay flat | Check idle intervals, resizing, scanned bytes and spill. |
| Executions rise without new business output | Review retries, schedules and duplicate refreshes. |
| Serverless credits rise | Identify the service, owner and change in input or refresh volume. |
| Reported savings coincide with missed deadlines | Revert or redesign the change and remeasure. |

## 55.65 Production FinOps scenario

A matched account **metered compute** report rises from 18,000 to 27,000 credits. The development warehouse DEV_ANALYTICS_WH increases from 800 to 4,500 compute credits over the same periods. Exclude cloud services adjustments and currency from this comparison.

| Scope | Prior | Current | Change |
|---|---:|---:|---:|
| Development warehouse | 800 | 4,500 | +3,700 |
| Remaining compute | 17,200 | 22,500 | +5,300 |
| Account compute | 18,000 | 27,000 | +9,000 |

Account compute grew 50%. The development warehouse explains 41.1% of that increase. Keep the remaining 5,300 credits open for investigation. For this comparison use SUM(credits_used_compute) in the daily metering report and compare with warehouse compute over identical dates.

A release introduced experiments, resized the warehouse from Medium to 2X-Large and disabled auto-suspend. Use section 55.16 to separate idle compute from query growth. Confirm whether the larger size improves successful throughput. Test a suitable idle threshold and an alternative size independently.

Assign the remaining increase by service and owner. Validate both account totals and unit costs after rollout. Document any approved growth, then revise forecasts and alert thresholds.

## 55.66 FinOps Maturity Model

### Level 1 --- Reactive

Invoice arrives, cost surprise occurs, investigation begins.

### Level 2 --- Visible

Dashboards, cost trends, and warehouse attribution exist.

### Level 3 --- Controlled

Ownership, resource monitors, budgets, alerts, and standards exist.

### Level 4 --- Optimized

Continuous optimization, unit economics, automated anomaly detection,
and workload right-sizing exist.

### Level 5 --- Predictive

Forecasting, capacity planning, automated governance, business-value
attribution, and proactive optimization exist.

The goal is to move from:

```text
Why did our Snowflake bill increase?
```

to:

```text
We know where consumption is growing,
why it is growing,
who owns it,
and whether it is delivering value.
```

------------------------------------------------------------------------

## 55.67 Key Takeaways

1.  Snowflake FinOps is broader than reducing warehouse size.
2.  Start with account-level consumption and progressively attribute
    cost.
3.  Cost ownership is essential.
4.  Tags and naming standards improve attribution.
5.  Establish baselines before declaring consumption abnormal.
6.  Auto-suspend is a fundamental warehouse cost control.
7.  Smaller warehouses are not automatically cheaper.
8.  Multi-cluster scaling should be evaluated against concurrency value.
9.  Workload isolation improves operations and attribution.
10. Serverless services must be included in FinOps.
11. Storage is part of the FinOps model.
12. Review failed and repeated work for avoidable retries and duplicate outputs.
13. Query optimization can reduce compute consumption.
14. Temporary resources require lifecycle governance.
15. Unit economics can be more meaningful than absolute cost.
16. Forecasting should incorporate business and data growth.
17. Optimize low-risk/high-value opportunities first.
18. Measure before and after every optimization.
19. Never optimize cost at the expense of required reliability or
    recovery.
20. FinOps is a continuous engineering and financial operating process.

------------------------------------------------------------------------

## 55.68 Chapter Completion Checklist

After completing this chapter, you should be able to:

-   Explain the Snowflake FinOps operating model.
-   Identify major Snowflake cost domains.
-   Analyze account-level credit trends.
-   Identify top warehouse consumers.
-   Establish warehouse cost baselines.
-   Investigate cost anomalies.
-   Attribute workloads to owners.
-   Design tagging and naming standards.
-   Explain showback and chargeback.
-   Identify idle warehouse waste.
-   Configure and evaluate auto-suspend.
-   Perform warehouse right-sizing analysis.
-   Evaluate multi-cluster cost behavior.
-   Design workload isolation.
-   Analyze serverless consumption.
-   Include storage in FinOps analysis.
-   Identify failed/retried workload waste.
-   Detect duplicate processing.
-   Build unit-economics metrics.
-   Forecast future consumption.
-   Maintain an optimization backlog.
-   Validate optimization savings.
-   Build weekly and monthly FinOps reviews.
-   Define SRE/DBRE FinOps governance.
-   Respond systematically to Snowflake cost anomalies.

### Snowflake documentation

- [Daily metering](https://docs.snowflake.com/en/sql-reference/account-usage/metering_daily_history)
- [Warehouse metering](https://docs.snowflake.com/en/sql-reference/account-usage/warehouse_metering_history)
- [Query attribution](https://docs.snowflake.com/en/sql-reference/account-usage/query_attribution_history)
- [Usage in currency](https://docs.snowflake.com/en/sql-reference/organization-usage/usage_in_currency_daily)
- [Warehouse settings](https://docs.snowflake.com/en/sql-reference/sql/show-warehouses)
- [Query history](https://docs.snowflake.com/en/sql-reference/account-usage/query_history)
- [Cost allocation](https://docs.snowflake.com/en/user-guide/cost-attributing)
- [Warehouse billing](https://docs.snowflake.com/en/user-guide/warehouses-overview)
- [Snowpipe costs](https://docs.snowflake.com/en/user-guide/data-load-snowpipe-billing)
- [Dynamic table costs](https://docs.snowflake.com/en/user-guide/dynamic-tables-cost)
- [Storage costs](https://docs.snowflake.com/en/user-guide/cost-understanding-data-storage)

Next up is [Chapter 56 — Snowflake Time Travel](56-snowflake-time-travel.md).
