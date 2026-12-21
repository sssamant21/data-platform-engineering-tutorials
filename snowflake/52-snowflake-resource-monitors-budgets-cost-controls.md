# Chapter 52 — Snowflake Resource Monitors, Budgets & Cost Controls

## 52.1 Overview

[Chapter 51](51-snowflake-credit-billing-model.md) explains how to reconcile usage and billing. This chapter shows how to choose a credit control, verify its scope and respond when it fires. A production pipeline approaching quota may need a forecast and escalation. A disposable development warehouse may tolerate automatic suspension.

**Review status** — Editorial, technical and static SQL review completed. Live SQL, trigger behavior and notification delivery remain untested.

**Read-only path.** Inspect existing controls in sections 52.18 and 52.22. Run the reporting queries in sections 52.32–52.36 using a dedicated session, an approved reporting warehouse and a role with access to the relevant views.

**Optional administrator lab.** Sections 52.6–52.7 and 52.19–52.20 create, verify, change and remove isolated sandbox objects. Skip those statements for a read-only review. The lab leaves the test warehouse suspended. Reporting queries can consume credits.

---

## 52.2 Cost Governance Model

| Decision | Suggested owner | Evidence |
|---|---|---|
| Define the monthly allocation | FinOps and workload owner | Forecast, commitments and planned work |
| Decide whether interruption is acceptable | Service owner | User impact, recovery time and replay procedure |
| Configure and verify controls | Snowflake administrator | Privileges, assignments, thresholds and recipients |
| Investigate an unexpected increase | DBRE/SRE and workload team | Metering, query patterns, deployment and retry history |
| Confirm recovery | Service owner and on-call engineer | Successful workload, backlog and credit trend |

Agree on owners and response times before enabling enforcement. Record who may authorize a temporary exception and when it expires.

---

## 52.3 Why Cost Controls Are Necessary

Without cost controls, several operational problems can occur.

For example:

```text
Application retry loop
        ↓
Thousands of queries
        ↓
Warehouse continuously active
        ↓
Credit consumption increases
        ↓
Problem continues unnoticed
        ↓
Unexpected Snowflake bill
```

Another example:

```text
Analyst changes warehouse

MEDIUM
   ↓
4X-LARGE

Runs expensive query
        ↓
Warehouse remains active
        ↓
Large credit spike
```

Cost governance should detect these situations before they become large billing events.

---

## 52.4 Resource Monitors

A resource monitor compares the combined usage of its assigned warehouses against a credit quota for a defined interval. It counts supporting cloud services before the daily billing adjustment. As a result, its usage can exceed billed credits for the same period.

A monitor must be assigned before it tracks usage. It needs triggers to take action. Snowflake-managed serverless compute, storage and data transfer require separate oversight. An action can take effect after additional credits have accrued, and suspending a warehouse cannot stop all cloud services charges.

---

## 52.5 Choose thresholds from response time

Suppose a team has 10,000 credits per interval, a peak consumption rate of 200 credits per hour and a two-hour response target. A warning at 99% leaves only 100 credits, about 30 minutes at that rate. A warning at 90% leaves 1,000 credits, about five hours. Reserve time for detection, notification, investigation and safe shutdown.

The estimate assumes the observed rate continues. Recalculate when cluster count, query concurrency or workload mix changes.

---

## 52.6 Create an isolated notification-only monitor

Use an approved sandbox with an authorized ACCOUNTADMIN operator for monitor creation and assignment. Keep this privilege separate from reporting access. Confirm the account and role, choose unique names for both lab objects and substitute them consistently. Run statements individually. Stop on any name collision or creation failure. Record the objects actually created.

```sql
SELECT CURRENT_ACCOUNT(), CURRENT_ROLE();
SHOW RESOURCE MONITORS;
SHOW WAREHOUSES;
```

Create a suspended warehouse with automatic resume disabled and a monitor with two notification thresholds. Leave the warehouse suspended throughout the lab.

```sql
CREATE WAREHOUSE CH52_LAB_WH
  WAREHOUSE_SIZE = 'XSMALL'
  INITIALLY_SUSPENDED = TRUE
  AUTO_RESUME = FALSE
  AUTO_SUSPEND = 60;

CREATE RESOURCE MONITOR CH52_LAB_RM
  WITH CREDIT_QUOTA = 1000
       FREQUENCY = MONTHLY
       START_TIMESTAMP = IMMEDIATELY
  TRIGGERS
       ON 70 PERCENT DO NOTIFY
       ON 90 PERCENT DO NOTIFY;

SHOW RESOURCE MONITORS;
```

Before assignment, expect a NULL level for the new monitor. The quota and percentages are illustrative. No suspension action is configured.

---

## 52.7 Assign and verify the lab monitor

Confirm the warehouse was created in section 52.6 and has no existing warehouse-level monitor. Changing the assignment on an existing warehouse can remove a working control.

```sql
ALTER WAREHOUSE CH52_LAB_WH SET RESOURCE_MONITOR = CH52_LAB_RM;

SHOW WAREHOUSES
  ->> SELECT "name", "state", "resource_monitor", "auto_resume"
      FROM $1 WHERE "name" = 'CH52_LAB_WH';

SHOW RESOURCE MONITORS;
```

Expect one suspended warehouse with automatic resume disabled and CH52_LAB_RM assigned. Check the monitor’s warehouse-level scope, 1,000-credit quota and both notification triggers. This verifies configuration only. Continue to sections 52.19–52.20 for the optional change and cleanup.

---

## 52.8 Multiple Warehouses Under One Monitor

A resource monitor can be used to control a group of warehouses.

Conceptually:

```text
              ETL_RESOURCE_MONITOR
                       |
          +------------+------------+
          |            |            |
       ETL_WH_1     ETL_WH_2     ETL_WH_3
```

The quota represents the monitored credit consumption across the warehouses associated with the monitor.

This can be useful for team-level or workload-level governance.

Example:

```text
DATA_ENGINEERING_MONITOR

    INGESTION_WH
    ETL_WH
    TRANSFORM_WH
```

---

## 52.9 Dedicated vs. Shared Resource Monitors

There are two common designs.

### Dedicated Monitor

```text
ETL_WH
   |
ETL_MONITOR
```

Benefits:

- Clear ownership
- Clear credit limits
- Easier troubleshooting
- Easier workload attribution

### Shared Monitor

```text
        TEAM_MONITOR
             |
      +------+------+
      |             |
   ETL_WH         BI_WH
```

Benefits:

- Team-level budget control
- Simpler administration

Disadvantage:

One warehouse can consume most of the shared quota.

For critical workloads, dedicated monitors often provide better isolation.

---

## 52.10 Resource Monitor Frequencies

Set FREQUENCY and START_TIMESTAMP together. DAILY, WEEKLY, MONTHLY and YEARLY reset the counter at the configured interval. NEVER accumulates usage without an automatic reset.

The start date determines the recurring reset date. Resets occur at midnight UTC. A monthly monitor started immediately on the 12th can reset on the 12th, while a budget follows calendar months. Align reporting dates before comparing the two.

**END_TIMESTAMP can interrupt service.** At the end time, Snowflake suspends assigned standard warehouses even when the quota is unused. Avoid using this field merely to schedule a review reminder.

---

## 52.11 Understanding Trigger Percentages

For the 1,000-credit sandbox monitor, 70% corresponds to 700 credits and 90% to 900 credits. Both thresholds notify. Reaching 1,000 credits does not suspend the warehouse unless a suspension action is explicitly configured.

A monitor supports up to five NOTIFY triggers. Choose distinct thresholds for investigation and escalation. The recipient team must know which response each requires.

---

## 52.12 NOTIFY

NOTIFY lets the warehouse continue running. Configure administrator notification preferences before relying on alerts. For warehouse-level monitors, NOTIFY_USERS can name up to five additional non-administrator users with verified email addresses. A subsequent change to an unverified address can silently break delivery. Account-level monitors require NOTIFY_USERS to be unset.

Record the intended recipient, backup contact and last confirmed delivery. Use an approved test route or prior delivery evidence. Do not manufacture spend to cross a threshold.

---

## 52.13 SUSPEND

On standard warehouses, SUSPEND allows running statements to finish and blocks new work under the exhausted control. A long-running job can still push the total above quota. Check the next reset, account-level controls and expected job completion before promising a recovery time.

---

## 52.14 SUSPEND_IMMEDIATE

SUSPEND_IMMEDIATE cancels running statements on assigned standard warehouses. Check how clients retry, how partial pipeline progress is recorded and whether replay can duplicate records. On Adaptive Warehouses both suspension actions disable the warehouse. Verify the warehouse type before applying a recovery procedure.

---

## 52.15 Worked threshold example

This tabletop exercise describes a separate 500-credit development policy. The notification-only lab remains unchanged.

| Threshold | Credits | Action | Expected response |
|---|---:|---|---|
| 50% | 250 | NOTIFY | Review consumption against remaining days. |
| 75% | 375 | NOTIFY | Identify the owner and workload. |
| 90% | 450 | NOTIFY | Pause optional submissions if approved. |
| 100% | 500 | SUSPEND | Let running statements finish. |
| 110% | 550 | SUSPEND_IMMEDIATE | Cancel remaining work if usage continues rising. |

A query still running at 500 credits can consume the final 50 credits and be canceled. Use this policy only where the service owner accepts interruption and the recovery path has been tested.

---

## 52.16 Production and non-production controls

For a production ETL warehouse, a team might use NOTIFY at 70%, 85% and 95%, with its incident system escalating the final notification to on-call. Severity and routing belong to the response process. A notification alone does not page a responder automatically.

For development, consider the policy in section 52.15 after checking shared dependencies. A shared test environment supporting a release may need the same continuity protections as production.

---

## 52.17 Account-Level Resource Monitor

A warehouse can have one direct resource monitor and also be subject to the account monitor. Either control can block work. A dedicated monitor with credits remaining cannot override an exhausted account monitor.

For example, a warehouse at 40% of its own quota can still be unavailable when the account hits a suspension threshold. Check both levels before attempting a resume. Account-wide enforcement affects unrelated teams, so review the full warehouse inventory and recovery dependencies before enabling it.

---

## 52.18 Inspect controls without changing them

```sql
SHOW RESOURCE MONITORS;
SHOW WAREHOUSES
  ->> SELECT "name", "state", "size", "resource_monitor",
             "auto_suspend", "auto_resume", "max_cluster_count"
      FROM $1 ORDER BY "name";
```

Use ACCOUNTADMIN or a role with MONITOR or MODIFY on the relevant monitor. SHOW results depend on visibility. A blank warehouse-level assignment does not exclude account-level coverage.

Capture the observation time, scope, quota, credits used and remaining, interval, start and end times, trigger actions and recipients. Compare the listed warehouse assignments with the expected inventory. A monitor with NULL level has no assignment.

---

## 52.19 Change and restore a quota

Optional sandbox exercise. Confirm the monitor has only the dedicated lab warehouse attached. Check the starting quota is 1,000 credits. Change it, verify the new value, then restore it.

```sql
ALTER RESOURCE MONITOR CH52_LAB_RM SET CREDIT_QUOTA = 1200;
SHOW RESOURCE MONITORS;

ALTER RESOURCE MONITOR CH52_LAB_RM SET CREDIT_QUOTA = 1000;
SHOW RESOURCE MONITORS;
```

At 1,200 credits the warnings move to 840 and 1,080 credits. Restoring the quota returns them to 700 and 900. Changing a quota can alter enforcement immediately on a busy warehouse.

**TRIGGERS replaces the entire trigger list.** Save the original definition and supply every action that must remain. Reapplying a threshold already crossed can resend a notification. Review current consumption before applying or reverting a policy.

---

## 52.20 Detach and clean up the sandbox

Confirm the account and both creation records. Check that the monitor has no unrelated assignments and the warehouse is still suspended. Skip steps for objects you never created. If ownership or use is uncertain, stop before dropping anything.

```sql
ALTER WAREHOUSE CH52_LAB_WH UNSET RESOURCE_MONITOR;
SHOW WAREHOUSES;
SHOW RESOURCE MONITORS;
```

Confirm the direct assignment is empty and the lab monitor level is NULL. Only then remove the isolated objects.

```sql
DROP RESOURCE MONITOR CH52_LAB_RM;
DROP WAREHOUSE CH52_LAB_WH;
SHOW RESOURCE MONITORS;
SHOW WAREHOUSES;
```

Verify both names are absent. Dropping an active enforcing monitor can release a suspension. For a production replacement, record the old assignment, verify the new coverage and retain a rollback plan.

---

## 52.21 Snowflake Budgets

A budget tracks compute spending in credits over a calendar month. The account budget covers account credit usage. Custom budgets track supported resources chosen individually or through tags. Track currency charges for storage and transfer separately.

When the forecast exceeds the limit, configured recipients can receive a warning. A spending limit alone does not suspend compute. An administrator can separately configure custom actions that call stored procedures, including procedures that suspend warehouses. Review those procedures, their execution privileges and their effect on other teams.

When activating an account budget mid-month, Snowflake backfills usage from the start of the month. For a new custom budget, tag-based additions receive month-to-date backfill while individually added objects do not. Reconcile the first month with metering.

---

## 52.22 Verify budget coverage and refresh time

For an activated account budget, use a role with an appropriate account budget application role. These calls inspect settings without modifying them.

```sql
CALL SNOWFLAKE.LOCAL.ACCOUNT_ROOT_BUDGET!GET_SPENDING_LIMIT();
CALL SNOWFLAKE.LOCAL.ACCOUNT_ROOT_BUDGET!GET_REFRESH_TIER();
```

A spending limit of −1 means no limit is set. TIER_6H allows up to 6.5 hours between refreshes. TIER_1H refreshes hourly and costs more to operate. Neither interval can reliably detect a runaway workload within minutes.

For an existing custom budget, replace the example identifier with its fully qualified name. Use a budget instance role with USAGE on its database and schema.

```sql
CALL FINOPS_DB.CONTROLS.ETL_BUDGET!GET_SPENDING_LIMIT();
CALL FINOPS_DB.CONTROLS.ETL_BUDGET!GET_BUDGET_SCOPE();
```

Inspect the returned resources, tag values and matching operator. UNION matches any specified tag pair. INTERSECTION requires all pairs. The response lists rules and directly linked objects, so compare tag membership and automatically included resources separately. Check recipients, muted notifications and configured actions in the budget settings.

---

## 52.23 Resource Monitor and Budget Comparison

| Decision | Resource monitor | Budget |
|---|---|---|
| What is measured? | Assigned warehouse consumption and supporting cloud services | Account or supported custom compute scope |
| When is action taken? | Configured usage thresholds or end time | Forecast notifications and separately configured actions |
| Which interval applies? | Configured reset schedule | Calendar month |
| Can compute be interrupted? | Built-in suspension actions | Only through separately configured automation |
| Where is serverless activity visible? | Snowflake-managed serverless features excluded | Account budget or supported custom resources |

Treat the two as overlapping views of consumption. Adding their totals would double-count shared warehouse activity.

---

## 52.24 Recommended Combined Model

```text
                    Snowflake Account
                           |
                         Budget
                           |
                 Account Cost Visibility
                           |
             +-------------+-------------+
             |                           |
        Production                  Development
             |                           |
      Resource Monitor             Resource Monitor
             |                           |
       Notifications              Notifications
             |                           |
     Human escalation          Automatic suspension
```

This balances cost governance with workload reliability.

---

## 52.25 Cost Ownership

Every warehouse should have an identifiable owner.

Recommended metadata:

```text
Warehouse
Application
Environment
Team
Cost center
Owner
Business criticality
```

Example:

```text
Warehouse: PROD_ETL_WH
Application: DATA_PLATFORM
Environment: PROD
Team: DATA_ENGINEERING
Cost Center: CC-1042
Criticality: HIGH
```

Without ownership, alerts frequently become:

```text
Cost increased
      ↓
Nobody knows who owns the workload
```

---

## 52.26 Using Tags for Cost Governance

Snowflake tags can help associate resources with ownership metadata.

Conceptually:

```text
COST_CENTER = DATA_PLATFORM
ENVIRONMENT = PROD
APPLICATION = ANALYTICS
OWNER = DATA_ENGINEERING
```

Cost attribution can then be designed around these organizational dimensions.

A strong tagging standard should be established before the Snowflake environment becomes large.

---

## 52.27 Warehouse Naming Standards

Warehouse names should communicate purpose.

Good examples:

```text
PROD_ETL_WH
PROD_BI_WH
PROD_INGESTION_WH
DEV_ANALYTICS_WH
QA_ETL_WH
```

Poor examples:

```text
WH1
WH2
BIG_WH
TEST123
TEMP_WH
```

Clear naming makes incident and cost investigations much easier.

---

## 52.28 Preventing Runaway Warehouses

Common runaway scenarios include:

```text
Application retry loops
Bad deployment
Infinite job retry
Unexpected concurrency
Large Cartesian join
Warehouse resized accidentally
Dashboard refresh storm
Uncontrolled analyst query
```

Controls should include:

```text
AUTO_SUSPEND
Resource Monitor
Budget
Query monitoring
Workload isolation
RBAC
Alerting
```

No single control is sufficient.

---

## 52.29 Prevent accidental warehouse upsizing

A Gen1 standard Medium warehouse uses 4 credits per cluster-hour. A 4X-Large uses 128. At equal runtime and cluster count that is a 32-fold increase. A size change may also shorten execution, so measure credits per successful job.

Review which roles have MODIFY or OWNERSHIP. Grant consumers USAGE for query execution when appropriate. Compare the approved size, cluster limit and suspension policy against SHOW WAREHOUSES before changing configuration. Record the prior values and the service-level criteria for rollback.

---

## 52.30 Multi-Cluster Cost Controls

Multi-cluster warehouses require additional attention.

Example:

```text
Warehouse Size = LARGE
MAX_CLUSTER_COUNT = 10
```

During heavy concurrency:

```text
1 cluster
   ↓
2
   ↓
4
   ↓
8
   ↓
10
```

Credit consumption can rise quickly.

Monitor:

```text
MIN_CLUSTER_COUNT
MAX_CLUSTER_COUNT
SCALING_POLICY
Queueing
Cluster utilization
Credits consumed
```

Do not configure large maximum cluster counts without workload evidence.

---

## 52.31 Serverless Cost Governance

Serverless workloads should also have ownership.

Track features such as:

```text
Snowpipe
Automatic Clustering
Search Optimization
Materialized Views
Serverless Tasks
Query Acceleration
```

Questions to ask:

```text
Who enabled the feature?
Which application benefits?
What is normal daily consumption?
What is the expected monthly cost?
What alert threshold exists?
```

Serverless does not mean free.

It means Snowflake manages the compute.

---

## 52.32 Detect cost anomalies by service

Use the same session for sections 52.32–52.36. The end date is an exclusive UTC midnight at least eight hours in the past. This leaves time for delayed query attribution. For an older incident, set the end date to the UTC day after the incident. Check that all expected dates are present before comparing periods.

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
GROUP BY usage_date, service_type
ORDER BY usage_date DESC, billed_credits DESC;
```

A rise in automatic clustering from 15 to 180 credits per day is a twelvefold increase. Inspect the owning tables and recent ingestion changes. Suspending an unrelated warehouse would leave this serverless activity untouched. Daily metering can lag by three hours. For active incidents, inspect current warehouse state and job telemetry first.

---

## 52.33 Warehouse cost investigation

```sql
SELECT warehouse_id, warehouse_name,
       SUM(credits_used_compute) AS compute_credits,
       SUM(credits_used_cloud_services) AS cloud_credits,
       SUM(credits_used) AS metered_credits
FROM SNOWFLAKE.ACCOUNT_USAGE.WAREHOUSE_METERING_HISTORY
WHERE start_time >= DATEADD(day, -7, $report_end)
  AND start_time < $report_end
GROUP BY warehouse_id, warehouse_name
ORDER BY metered_credits DESC;
```

Compute can lag by three hours and cloud services by six hours. Use warehouse IDs to distinguish recreated objects. Compare the monitor’s actual interval and assigned group with the query period. This seven-day ranking alone cannot verify a monthly counter.

---

## 52.34 Daily warehouse baseline

Compare one completed day against the preceding 30 days, excluding that day from the baseline. The following query measures **daily compute** using days with reported metering. It preserves zero values in returned records and leaves missing days unfilled.

```sql
WITH daily AS (
    SELECT warehouse_id, TO_DATE(start_time) AS usage_day,
           SUM(credits_used_compute) AS compute_credits
    FROM SNOWFLAKE.ACCOUNT_USAGE.WAREHOUSE_METERING_HISTORY
    WHERE start_time >= DATEADD(day, -31, $report_end)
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
    GROUP BY warehouse_id
)
SELECT warehouse_id, observed, baseline, baseline_days,
       observed - baseline AS change_credits,
       ROUND(100 * (observed - baseline) / NULLIF(baseline, 0), 2) AS change_pct,
       CASE WHEN observed IS NULL THEN 'CHECK ACTIVITY'
            WHEN baseline_days < 14 OR baseline = 0 THEN 'REVIEW BASELINE'
            WHEN observed > 1.5 * baseline AND observed - baseline >= 25
                THEN 'INVESTIGATE'
            ELSE 'WITHIN RULE' END AS review_status
FROM comparison
ORDER BY change_credits DESC NULLS LAST;
```

Fourteen prior days and 25 credits are illustrative thresholds. For a weekly batch, compare like weekdays or equivalent runs. A warehouse absent throughout the window needs a separate inventory check.

---

## 52.35 Test the anomaly rule

| Prior days | Baseline | Observed | Expected result |
|---:|---:|---:|---|
| 30 | 100 | 180 | INVESTIGATE, up 80% and 80 credits |
| 30 | 100 | 150 | WITHIN RULE, exactly 1.5 times baseline |
| 30 | 10 | 20 | WITHIN RULE, only 10 additional credits |
| 5 | 100 | 180 | REVIEW BASELINE, insufficient history |
| 30 | 0 | 50 | REVIEW BASELINE, undefined percentage |
| 30 | 100 | missing | CHECK ACTIVITY, verify source and schedule |

Route new workloads to their owner even when a percentage cannot be calculated. Check planned backfills before paging.

---

## 52.36 Identify the query patterns driving cost

Use the warehouse ID from section 52.33. Replace the sample number. This query groups repeated executions without copying raw SQL into operational reports.

```sql
SET target_wh_id = 12345;

SELECT warehouse_id, query_parameterized_hash,
       COUNT(*) AS attributed_executions,
       SUM(credits_attributed_compute) AS warehouse_credits,
       SUM(COALESCE(credits_used_query_acceleration, 0)) AS acceleration_credits,
       AVG(credits_attributed_compute) AS mean_compute_per_execution
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_ATTRIBUTION_HISTORY
WHERE warehouse_id = $target_wh_id
  AND start_time >= DATEADD(day, -1, $report_end)
  AND start_time < $report_end
GROUP BY 1, 2
ORDER BY warehouse_credits DESC
LIMIT 50;
```

Compare with a matched day. More executions at stable unit cost suggest retries or a schedule change. Higher unit cost warrants a query profile review. Investigate missing fingerprints individually. Attribution excludes idle compute and can lag by eight hours. Query Acceleration is a separate service. For Adaptive Warehouses use QUERY_METERING_HISTORY. See section 51.28 for the idle compute estimate.

---

## 52.37 Resource monitor incident

A shared monitor shows 9,100 of 10,000 credits used. At 150 credits per hour, the remaining 900 credits represent about six hours to a 100% threshold. If the next reset is ten hours away, another 1,500 credits would be needed at that rate. The projected shortfall is 600 credits.

Verify the actual suspension threshold, active warehouses, next reset and account monitor. If the 100% trigger only notifies, the forecast describes financial exposure. If it suspends, identify jobs at risk and the latest safe intervention time. Recheck the rate after pausing optional submissions.

---

## 52.38 Production Cost-Control Runbook

When a cost alert fires:

```text
STEP 1
Confirm alert and time window

STEP 2
Check account-level metering

STEP 3
Identify service type

STEP 4
Identify warehouse/serverless feature

STEP 5
Compare against baseline

STEP 6
Check configuration changes

STEP 7
Inspect workload/query history

STEP 8
Identify owner

STEP 9
Determine expected vs abnormal usage

STEP 10
Contain runaway consumption if required

STEP 11
Optimize workload

STEP 12
Review quota/budget

STEP 13
Document root cause

STEP 14
Add preventive control
```

---

## 52.39 Emergency containment and recovery

1. Confirm the account, scope, affected pipelines, critical deadlines and authorized incident lead. Record the original configuration.
2. Pause the offending scheduler or retry source first where authorized. A manually suspended warehouse with AUTO_RESUME enabled can restart on the next request.
3. For a quota block, inspect both account and warehouse monitors, end times and reset dates. A manual resume cannot override an active block. If service cannot wait for reset, obtain the authorized exception and change only the binding control. Record expiry and rollback ownership.
4. Confirm the warehouse can accept work. Run a small approved service check, then restore submissions gradually. Check for partial writes before replaying failed batches.
5. Verify backlog, error rate, freshness and credits per successful run. Before removing an exception, compare current usage to the restored threshold to avoid immediately blocking the service again.

---

## 52.40 Production guardrail strategy

For continuous production services, pair budget forecasts and early warehouse warnings with named responders. Use [Chapter 50](50-alerts-notifications-observability.md) to verify detection, delivery and acknowledgment. Review account-level actions even if the direct monitor only notifies.

For interruptible development work, define when to stop new submissions and which running queries may be canceled. Keep emergency reporting access independent of the affected warehouse where feasible.

---

## 52.41 Recommended Governance Matrix

| Environment | Warning | Critical | Automatic Suspend |
|---|---:|---:|---|
| Sandbox | 70% | 90% | Yes |
| Development | 70% | 90% | Yes |
| QA | 75% | 90% | Optional |
| Staging | 75% | 90% | Carefully |
| Production | 70% | 90% | Usually human-controlled |

This is a starting framework, not a universal rule.

Business requirements should determine final policy.

---

## 52.42 Monthly Cost Review

At least monthly, review:

```text
Total credits
Credits by warehouse
Credits by service
Storage growth
Serverless usage
Top workloads
Unused warehouses
Warehouse sizing
Auto-suspend settings
Multi-cluster configuration
Resource monitor status
Budget status
Cost anomalies
Ownership metadata
```

FinOps should be an operational process, not only an accounting exercise.

---

## 52.43 Weekly SRE/DBRE Review

A shorter weekly review can focus on:

```text
[ ] Top 10 warehouses by credits
[ ] Week-over-week credit growth
[ ] Serverless anomalies
[ ] Resource monitor thresholds
[ ] Budget alerts
[ ] Warehouse configuration changes
[ ] Unexpected large warehouses
[ ] Multi-cluster growth
[ ] Long-running expensive workloads
```

This can prevent monthly billing surprises.

---

## 52.44 Common Mistakes

### Mistake 1
Using resource monitors but nobody watches notifications.

### Mistake 2
Setting automatic suspension on critical production workloads without impact analysis.

### Mistake 3
Increasing quotas whenever thresholds are reached.

### Mistake 4
Monitoring warehouses while ignoring serverless consumption.

### Mistake 5
Using one warehouse for every workload.

### Mistake 6
Allowing too many users to resize warehouses.

### Mistake 7
No workload ownership.

### Mistake 8
No cost baseline.

### Mistake 9
No environment-specific policy.

### Mistake 10
Treating FinOps as only a finance-team responsibility.

---

## 52.45 Recommended Production Standards

Every production Snowflake deployment should define:

```text
Warehouse owner
Application owner
Cost center
Environment
Business criticality
Expected daily credits
Expected monthly credits
Warning threshold
Critical threshold
Escalation path
Resource monitor policy
Budget policy
```

This turns cost governance into an operational discipline.

---

## 52.46 SRE/DBRE Cost-Control Checklist

```text
[ ] AUTO_SUSPEND configured
[ ] AUTO_RESUME reviewed
[ ] Warehouse sizes justified
[ ] Multi-cluster limits reviewed
[ ] Resource monitors configured where appropriate
[ ] Notification thresholds configured
[ ] Suspension behavior documented
[ ] Production impact reviewed
[ ] Budgets configured where appropriate
[ ] Serverless services monitored
[ ] ACCOUNT_USAGE access and data freshness verified
[ ] Cost baselines established
[ ] Daily anomaly detection implemented
[ ] Warehouse ownership documented
[ ] Cost center tagging established
[ ] RBAC restricts warehouse changes
[ ] Escalation procedures documented
[ ] Monthly FinOps review scheduled
```

---

## 52.47 Operational Decision Tree

```text
Cost Alert
    |
    v
Account consumption increased?
    |
    +--- No ---> Validate alert/baseline
    |
   Yes
    |
    v
Which service?
    |
 +--+----------------+
 |                   |
Warehouse         Serverless
 |                   |
 v                   v
Which WH?        Which feature?
 |
 v
Expected increase?
 |
 +--- Yes ---> Validate budget/capacity
 |
 No
 |
 v
Configuration changed?
 |
 +--- Yes ---> Review/rollback
 |
 No
 |
 v
Workload changed?
 |
 +--- Yes ---> Identify owner
 |
 v
Contain if necessary
 |
 v
Optimize
 |
 v
Update guardrail
```

---

## 52.48 Key Takeaways

1. Resource monitors provide warehouse credit guardrails.
2. Budgets provide broader Snowflake cost-governance capabilities.
3. `NOTIFY` is less disruptive than suspension actions.
4. Automatic suspension can affect application availability.
5. Production and development should not necessarily use identical enforcement policies.
6. Resource-monitor quotas should not be increased without investigating consumption.
7. Multi-cluster warehouses require explicit cost controls.
8. Serverless services must be monitored separately from warehouse compute.
9. RBAC is part of FinOps because warehouse resizing changes credit consumption.
10. Every warehouse should have an owner.
11. Every major workload should have a cost baseline.
12. Cost anomalies should be investigated like operational incidents.
13. FinOps should combine visibility, ownership, alerting, guardrails, and operational response.
14. Cost controls should reduce financial risk without creating unnecessary production outages.

---

## 52.49 Chapter Completion Checklist

After completing this chapter, you should be able to:

- Explain Snowflake resource monitors.
- Create a resource monitor.
- Configure credit quotas.
- Configure notification thresholds.
- Understand `SUSPEND` and `SUSPEND_IMMEDIATE`.
- Associate monitors with warehouses.
- Design shared and dedicated monitor strategies.
- Explain Snowflake Budgets.
- Distinguish budgets from resource monitors.
- Establish workload ownership.
- Use tags for cost governance.
- Design production and non-production policies.
- Detect abnormal credit consumption.
- Investigate cost alerts.
- Contain runaway warehouse consumption.
- Protect production availability while controlling cost.
- Build an SRE/DBRE Snowflake FinOps operating model.

### Snowflake documentation

- [Create a resource monitor](https://docs.snowflake.com/en/sql-reference/sql/create-resource-monitor)
- [Change monitor settings and triggers](https://docs.snowflake.com/en/sql-reference/sql/alter-resource-monitor)
- [Inspect monitor assignments](https://docs.snowflake.com/en/sql-reference/sql/show-resource-monitors)
- [Warehouse privileges and settings](https://docs.snowflake.com/en/sql-reference/sql/alter-warehouse)
- [Inspect warehouse configuration](https://docs.snowflake.com/en/sql-reference/sql/show-warehouses)
- [Budget spending limit](https://docs.snowflake.com/en/sql-reference/classes/budget/methods/get_spending_limit)
- [Custom budget scope](https://docs.snowflake.com/en/sql-reference/classes/budget/methods/get_budget_scope)
- [Resource monitor administration](https://docs.snowflake.com/en/user-guide/resource-monitors)
- [Budget forecasts and actions](https://docs.snowflake.com/en/user-guide/budgets)
- [Daily metering](https://docs.snowflake.com/en/sql-reference/account-usage/metering_daily_history)
- [Warehouse metering](https://docs.snowflake.com/en/sql-reference/account-usage/warehouse_metering_history)
- [Query attribution](https://docs.snowflake.com/en/sql-reference/account-usage/query_attribution_history)
- [Drop a resource monitor](https://docs.snowflake.com/en/sql-reference/sql/drop-resource-monitor)
- [Create a warehouse](https://docs.snowflake.com/en/sql-reference/sql/create-warehouse)
- [Drop a warehouse](https://docs.snowflake.com/en/sql-reference/sql/drop-warehouse)
- [Budget refresh tier](https://docs.snowflake.com/en/sql-reference/classes/budget/methods/get_refresh_tier)

Next up is [Chapter 53 — Snowflake Storage Cost Analysis](53-snowflake-storage-cost-analysis.md).
