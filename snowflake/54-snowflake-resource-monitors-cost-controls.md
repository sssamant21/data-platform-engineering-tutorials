# Chapter 54 — Snowflake Resource Monitor Operations & Incident Response

## 54.1 Overview

**During an incident**, start with sections 54.21–54.22 to confirm scope, then 54.37–54.40 for current activity and historical evidence. Use section 54.58 to restore service and 54.64 for a practice case.

[Chapter 52](52-snowflake-resource-monitors-budgets-cost-controls.md) covers monitor creation, assignment, budgets and sandbox cleanup. This companion teaches DBRE/SRE responders to distinguish a warning from an outage, identify the control blocking work and verify that recovery is safe.

**Review status** — Technical, editorial and static SQL review completed. Live execution, enforcement and notification delivery remain untested.

Use a dedicated session with a database selected, an approved reporting warehouse outside the affected workload and access to the required views. SQL examples inspect metadata and set session variables only. Reporting queries can incur charges. An account-wide block can also affect the reporting warehouse. If queries cannot run, start with SHOW commands, alert evidence and application logs.

## 54.2 Why Cost Controls Are Necessary

Unexpected consumption can result from warehouse resizing, disabled
AUTO_SUSPEND, new workloads, concurrency, multi-cluster scale-out,
duplicate ETL execution, retry loops, ad hoc queries, deployments, and
scheduling changes.

## 54.3 Resource monitor fundamentals

Compare credits used in the monitor’s current interval with the threshold that actually affects service. A 100% notification alone leaves the warehouse available. A suspension threshold below 100% can block work while quota remains. Check the configured actions before estimating time to interruption.

## 54.4 Map the scope of a control

Capture the account, monitor, warehouse assignments, quota, frequency, start, end and triggers. Identify the job owners and all readers sharing each warehouse. A monitor with a NULL level has no active assignment.

## 54.5 Verify the incident context

Use the incident’s account and region. Substitute the affected warehouse’s exact name, preserving case for quoted identifiers. Skip the SELECT if no reporting compute is available.

```sql
ALTER SESSION SET TIMEZONE = 'UTC';
SET target_wh = 'PROD_ETL_WH';
SELECT CURRENT_ACCOUNT(), CURRENT_REGION(), CURRENT_ROLE(),
       CURRENT_DATABASE(), CURRENT_WAREHOUSE(), CURRENT_TIMESTAMP();
```

Record the alert timestamp separately from detection time. The examples use relative windows for a recent incident. For a postmortem, substitute fixed UTC boundaries around the event.

## 54.6 Calculate remaining headroom

For quota Q, threshold P expressed as a percentage and used credits U, the remaining credits before that action are Q × P / 100 − U. Divide a positive remainder by the recent combined credits per hour to estimate time to action. If usage is flat, report an unknown crossing time. If the remainder is zero or negative, check enforcement now.

## 54.7 Resource monitor frequency

DAILY, WEEKLY, MONTHLY and YEARLY reset usage on a schedule. NEVER has no automatic reset. Verify the actual interval before comparing a monitor with a calendar-month report.

## 54.8 Start, reset and end times

FREQUENCY and START_TIMESTAMP are configured together. The start date anchors the reset day, and resets occur at midnight UTC. A monthly interval beginning on the 12th can span two calendar months. END_TIMESTAMP can suspend assigned warehouses even below quota. Include it in the outage timeline.

## 54.9 Resource Monitor Triggers

Primary actions are `NOTIFY`, `SUSPEND`, and `SUSPEND_IMMEDIATE`.

## 54.10 NOTIFY

Verify recipient settings and actual delivery. Resource monitor notifications are disabled by default. A threshold crossing alone does not prove anyone received the message. If the route failed, use the team’s fallback escalation path and record that failure separately.

## 54.11 Multiple Notification Thresholds

Use escalating thresholds such as 70%, 85%, and 95%, while avoiding
unnecessary alert noise.

## 54.12 SUSPEND

For a standard warehouse, SUSPEND blocks new work while running statements finish. Those statements can consume additional credits. Review in-flight work and the next enforcement threshold before estimating the final usage.

## 54.13 SUSPEND_IMMEDIATE

On standard warehouses this action cancels running statements. Inspect partial pipeline progress, committed batches and retry queues before replay. On Adaptive Warehouses both suspension actions disable the warehouse. Check the warehouse type and disabled reasons before choosing a recovery procedure.

## 54.14 Recommended Threshold Pattern

A practical starting model is 70% notify, 85% notify, 95% escalation,
and 100% suspension where operationally safe.

## 54.15 Production vs. Non-Production Controls

Development can use stricter enforcement. Production requires SLA-aware
thresholds, escalation, operational headroom, and careful containment.

## 54.16 Verify the expected assignment

Compare the warehouse’s current resource_monitor field with the approved inventory. Capture the old and intended monitor names before reassignment. Creating a monitor or assigning a warehouse to it requires ACCOUNTADMIN. Leave reporting roles separate. Use section 54.22 to verify any approved assignment after the change.

## 54.17 Shared monitor exposure

If ETL uses 700 credits and BI uses 250 against a shared quota of 1,000, both workloads face the same remaining 50 credits at a 100% suspension threshold. Contact both owners even if only ETL caused the increase.

## 54.18 Dedicated vs. Shared Resource Monitors

Dedicated monitors improve ownership and workload-specific controls.
Shared monitors simplify administration.

## 54.19 Account-level resource monitor

The account monitor and a directly assigned monitor can both apply. Either can interrupt the warehouse. A direct monitor at 40% does not rule out an account-wide suspension. Review both controls before requesting an exception.

## 54.20 Scope and billing differences

Monitors count supporting cloud services before the daily billing adjustment. Snowflake-managed serverless consumption, storage and transfer need separate investigation. Use [Chapter 51](51-snowflake-credit-billing-model.md) to reconcile billed credits. Do not add account and direct monitor usage together.

## 54.21 Inspect resource monitors

```sql
SHOW RESOURCE MONITORS;
```

Use a role with MONITOR or MODIFY on the relevant monitor or an authorized account administrator. Check both direct and account scope. Record the level, used and remaining credits, thresholds, recipients and schedule. If the expected control is absent, verify visibility with the administrator.

For a historical investigation, the following inventory can lag by two hours. It describes the reported configuration and usage, not a change log.

```sql
SELECT name, created, owner, warehouses, credit_quota, used_credits,
       remaining_credits
FROM SNOWFLAKE.ACCOUNT_USAGE.RESOURCE_MONITORS
ORDER BY name;
```

## 54.22 Inspect warehouses

Run section 54.5 first. SHOW WAREHOUSES also works alone if the session cannot run the filtering query.

```sql
SHOW WAREHOUSES
  ->> SELECT "name", "type", "state", "resource_monitor", "size",
             "running", "queued", "started_clusters", "max_cluster_count",
             "auto_suspend", "auto_resume"
      FROM $1 WHERE "name" = $target_wh;
```

Expect one visible warehouse. A suspended state alone cannot distinguish idle auto-suspend from enforcement. Confirm the event reason in section 54.40. A missing row calls for an account, spelling and privilege check.

## 54.23 Control a temporary quota exception

Record the incident ID, binding control, original quota, all trigger actions, current usage, authorized change, approver, expiry, rollback owner and next review time. Calculate the minimum additional headroom needed to finish critical work. Recheck other applicable monitors.

Changing the quota moves every percentage threshold. ALTER RESOURCE MONITOR with TRIGGERS replaces the entire trigger list and can repeat notifications already crossed. Save the full configuration. Verify the effective settings after the change. Restoring the original quota while usage remains above the old threshold can interrupt service again.

## 54.24 Avoid gaps during reassignment

Detaching a monitor can remove protection from a busy warehouse. During an approved migration, verify the replacement’s thresholds, recipients and shared assignments first. Record the previous assignment, apply the change through the authorized administrator and recheck both inventories. Roll back if coverage differs from the approved plan.

## 54.25 Build a daily baseline

Run this setup once after section 54.5. The exclusive end date is UTC midnight at least six hours ago. Compute metering can lag by three hours and cloud services by six. These completed days provide a baseline for the incident.

```sql
SET report_end = TO_DATE(DATEADD(hour, -6, CURRENT_TIMESTAMP()));

SELECT warehouse_id, TO_DATE(start_time) AS usage_day,
       SUM(credits_used_compute) AS compute_credits,
       SUM(credits_used_cloud_services) AS cloud_credits,
       SUM(credits_used) AS metered_credits
FROM SNOWFLAKE.ACCOUNT_USAGE.WAREHOUSE_METERING_HISTORY
WHERE warehouse_name = $target_wh
  AND start_time >= DATEADD(day, -30, $report_end)
  AND start_time < $report_end
GROUP BY 1, 2
ORDER BY usage_day DESC;
```

Check for missing days and name changes. Separate warehouse IDs if a name was reused. Match weekdays and scheduled backfills before declaring a spike.

## 54.26 Compare six completed calendar months

```sql
SELECT warehouse_id, DATE_TRUNC('month', start_time) AS usage_month,
       COUNT(DISTINCT TO_DATE(start_time)) AS days_with_records,
       SUM(credits_used) AS metered_credits
FROM SNOWFLAKE.ACCOUNT_USAGE.WAREHOUSE_METERING_HISTORY
WHERE warehouse_name = $target_wh
  AND start_time >= DATEADD(month, -6, DATE_TRUNC('month', $report_end))
  AND start_time < DATE_TRUNC('month', $report_end)
GROUP BY 1, 2
ORDER BY usage_month DESC;
```

For a shared or non-calendar monitor, repeat the analysis over its exact interval and include all warehouses assigned during that period. Confirm assignment history from change records. Missing activity can mean either inactivity or incomplete data.

## 54.27 Quota Sizing Model

Initial quota = baseline monthly usage + expected growth + operational
headroom. Adjust the model for workload variability.

## 54.28 Check service capacity separately

A warehouse can have ample quota while queries queue. A lightly loaded warehouse can also be blocked by a shared quota. Compare latency, queued work and available credits separately.

## 54.29 Snowflake Budgets

Budgets provide broader cost monitoring and complement resource
monitors.

## 54.30 Distinguish a budget warning from enforcement

A budget forecast can trigger notifications. A budget limit by itself does not stop compute. Check separately configured custom actions, which can invoke stored procedures that suspend warehouses. Confirm the originating control before changing any quota.

## 54.31 Recommended Combined Model

Use resource monitors for warehouse guardrails, budgets for broader
visibility, and FinOps monitoring for governance and response.

## 54.32 Investigate idle time and automatic resume

Review AUTO_SUSPEND and AUTO_RESUME alongside the current workload. A retry loop can keep a warehouse active indefinitely. Manually suspending a warehouse with auto-resume enabled may only stop it until the next request. Pause the authorized source of duplicate work first.

## 54.33 Preventing Runaway Development Warehouses

Combine small default sizes, AUTO_SUSPEND, resource monitors,
notifications, restricted modification, and controlled multi-cluster
scaling.

## 54.34 Preventing Accidental Warehouse Upsizing

Use RBAC, change management, configuration monitoring, resource
monitors, anomaly alerts, and periodic audits.

## 54.35 RBAC as a Cost Control

Restrict permissions to resize/create warehouses, alter suspension
settings, enable multi-cluster, and modify/remove resource monitors.

## 54.36 Multi-Cluster Cost Guardrails

Review cluster limits, scaling policy, concurrency, queueing, and credit
consumption together.

## 54.37 Identify active and recently failed work

After section 54.5, use the following query in a session with a current database. Omit the end argument so running statements remain eligible. The MONITOR privilege on the warehouse lets responders see other users’ activity there.

```sql
SELECT query_id, start_time, end_time, execution_status,
       total_elapsed_time AS elapsed_ms, error_code,
       IFF(error_message ILIKE '%SQL execution canceled%', TRUE, FALSE) AS canceled
FROM TABLE(INFORMATION_SCHEMA.QUERY_HISTORY_BY_WAREHOUSE(
    WAREHOUSE_NAME => $target_wh,
    END_TIME_RANGE_START => DATEADD(hour, -1, CURRENT_TIMESTAMP()),
    RESULT_LIMIT => 1000
))
ORDER BY start_time DESC
LIMIT 100;
```

The function limits results before the outer ordering. On a busy warehouse check other time slices and use SHOW WAREHOUSES to validate current activity. Capture query IDs for restricted investigation. Avoid forwarding SQL text or raw error messages. Check scheduler logs for requests rejected before execution.

## 54.38 Locate the metered spike

Compare hourly activity across the affected group. The query shows visible warehouses, so match IDs to the assignment inventory before calculating a shared rate.

```sql
SELECT warehouse_id, warehouse_name, start_time, end_time,
       credits_used_compute, credits_used_cloud_services, credits_used
FROM SNOWFLAKE.ACCOUNT_USAGE.WAREHOUSE_METERING_HISTORY
WHERE start_time >= DATEADD(hour, -48, DATE_TRUNC('hour', CURRENT_TIMESTAMP()))
  AND start_time < DATE_TRUNC('hour', CURRENT_TIMESTAMP())
ORDER BY start_time DESC, credits_used DESC;
```

Recent hours may be incomplete. For a live estimate, take two timestamped monitor observations within the same reset interval and divide the change in consumed credits by elapsed hours. Recheck for delayed updates. Do not infer that spend stopped from a flat sample.

## 54.39 Find expensive and repeated query patterns

Use this after attribution arrives, which can take eight hours. Select the incident day by setting report_end in section 54.25 to the following UTC date. Filter to the correct warehouse ID if a name was reused.

```sql
SELECT warehouse_id, query_parameterized_hash,
       COUNT(*) AS attributed_executions,
       SUM(credits_attributed_compute) AS compute_credits,
       AVG(credits_attributed_compute) AS credits_per_execution
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_ATTRIBUTION_HISTORY
WHERE warehouse_name = $target_wh
  AND start_time >= DATEADD(day, -1, $report_end)
  AND start_time < $report_end
GROUP BY 1, 2
ORDER BY compute_credits DESC
LIMIT 50;
```

Compare with an equivalent healthy day. More executions with similar unit cost suggest a frequency change. Higher credits per execution warrant a query profile review. Confirm retry behavior with run IDs. Attribution excludes warehouse idle time. Adaptive Warehouse jobs use QUERY_METERING_HISTORY.

## 54.40 Confirm the reason for suspension

```sql
SELECT timestamp AS event_time, warehouse_id, event_name,
       event_reason, event_state, cluster_number, size, cluster_count, query_id
FROM SNOWFLAKE.ACCOUNT_USAGE.WAREHOUSE_EVENTS_HISTORY
WHERE warehouse_name = $target_wh
  AND timestamp >= DATEADD(hour, -48, CURRENT_TIMESTAMP())
ORDER BY timestamp DESC
LIMIT 200;
```

Look for RESOURCE_MONITOR_SUSPEND in EVENT_REASON. Match the event time with the monitor notification and assignment history to identify which control acted. A STARTED event alone does not establish completion. Check subsequent events and current state. Size and cluster count can be populated on WAREHOUSE_CONSISTENT events.

If history is delayed, retain the operator’s observation, query IDs and alert timestamps. Check deployment records for changes to quota, auto-suspend, scaling, warehouse size and job cadence. A missing event is inconclusive.

## 54.41 Resource Monitor Incident Example

If a development monitor reaches 90% because a warehouse changed from
SMALL to 2X-LARGE and AUTO_SUSPEND was disabled, correct the
configuration and governance rather than simply increasing the quota.

## 54.42 Production incident runbook

| Phase | Responder action | Evidence to retain |
|---|---|---|
| Confirm impact | Check customer errors, pipeline deadlines and backlog. | Incident start, affected service and next deadline |
| Identify scope | Inspect both monitor levels and all assigned warehouses. | Quota, usage, reset date, end time and trigger actions |
| Diagnose | Match active queries, warehouse events and scheduler changes. | Query IDs, event reason and job run IDs |
| Contain | Stop duplicate submissions at the source with the owner. | Change record and before/after arrival rates |
| Recover | Follow section 54.58 and replay only incomplete work. | Successful checkpoint and reconciliation results |
| Close | Recheck spend after telemetry arrives and retire exceptions safely. | Baseline, actual consumption, action owner and due date |

## 54.43 Emergency containment

If one pipeline is looping, first pause its duplicate scheduler or throttle retries through the authorized operator. Confirm unaffected consumers can still work. A warehouse-wide action also affects unrelated users.

For an approved emergency suspension, record running jobs, transaction boundaries, retry behavior and the restart owner. A manual suspension does not reset the monitor counter. Check auto-resume before relying on suspension for containment. If a job was canceled, reconcile committed output before restarting it.

## 54.44 Before Suspending Production

Assess customer impact, ETL/pipeline dependencies, recovery
implications, SLA impact, and running work.

## 54.45 Alert Escalation Model

Map thresholds to ownership: informational review, SRE/DBRE warning,
high-urgency escalation, and environment-specific enforcement.

## 54.46 Production Guardrail Strategy

Combine AUTO_SUSPEND, RBAC, resource monitors, cost alerts, SRE/DBRE
ownership, and incident runbooks.

## 54.47 Non-Production Guardrail Strategy

Use small defaults, AUTO_SUSPEND/AUTO_RESUME, strict quotas, restricted
resizing, anomaly alerts, and cleanup.

## 54.48 Recommended Governance Matrix

Development and test can use stronger automatic enforcement. Production
and critical production should use SLA-aware enforcement and escalation.

## 54.49 Cost-Control Ownership

Every monitor needs an owner, technical owner, business owner, and
escalation path.

## 54.50 Monitor Naming Standard

Use predictable names such as `RM_PROD_ETL`, `RM_PROD_BI`,
`RM_DEV_ANALYTICS`, and `RM_TEAM_FINANCE`.

## 54.51 Document Every Monitor

Document scope, owner, warehouses, quota, frequency, thresholds,
expected consumption, escalation, enforcement behavior, and business
justification.

## 54.52 Monthly Resource Monitor Review

Review quota, actual usage, peak usage, threshold events, assignments,
ownership, workload changes, growth trends, enforcement behavior, and
budget alignment.

## 54.53 Weekly SRE/DBRE Review

Review alerts, warehouses approaching quota, unexpected growth, size
changes, auto-suspend, multi-cluster settings, new/unmonitored
warehouses, failed/retried workloads, and anomalies.

## 54.54 Find warehouses without a direct assignment

```sql
SHOW WAREHOUSES
  ->> SELECT "name", "state", "size", "auto_suspend", "resource_monitor"
      FROM $1
      WHERE "resource_monitor" IS NULL
      ORDER BY "name";
```

Review the result against account coverage and approved exceptions. The list represents warehouses visible to the active role. An empty result cannot certify account-wide compliance unless inventory coverage is known.

## 54.55 Resource Monitor Drift

Monitor for removed monitors, changed quotas/triggers, reassignment,
unmonitored warehouses, and incorrect environment assignments.

## 54.56 Infrastructure as Code

Where supported, manage cost-control configuration through IaC for
versioning, peer review, auditability, repeatability, consistency, and
drift detection.

## 54.57 Practice without forcing an outage

Use the [Chapter 52 sandbox](52-snowflake-resource-monitors-budgets-cost-controls.md) for configuration checks. For incident practice, walk through these cases without generating credit usage to cross a threshold.

| Observation | Expected response |
|---|---|
| Direct usage at 95%, only NOTIFY configured | Confirm receipt and forecast exhaustion. No automatic suspension follows from this action. |
| Direct usage at 40%, account suspension threshold reached | Escalate to the account owner. Changing the direct quota cannot clear this block. |
| Low usage, end time just passed | Confirm schedule and authorized renewal before restarting. |
| Running statement canceled during enforcement | Inspect durable checkpoints and avoid replaying committed work. |
| Warehouse suspended, event history unavailable | Verify live state and notifications. Keep the cause unconfirmed. |

Record delivery and recovery as unverified until tested in an authorized environment.

## 54.58 Recovery after monitor enforcement

1. Identify the binding control, including any account-level threshold or expired schedule. Confirm the original workload fault has been contained.
2. If the deadline permits, wait for the scheduled reset and verify the counter. For NEVER or an expired schedule, arrange an authorized change. A manual resume cannot override a current block.
3. If an exception is required, have the authorized operator apply the smallest justified change. Record the original settings, approval, expiry and rollback owner. Confirm all blocking conditions have cleared.
4. For a standard warehouse, check whether auto-resume is enabled. If manual startup is necessary, the operator can use `RESUME IF SUSPENDED` after confirming authorization. For Adaptive Warehouses check whether the disabled state cleared and inspect any remaining reasons.
5. Run a low-cost, owner-approved check that actually uses the target warehouse. Verify the warehouse and execution in query history. A constant expression or cached result alone is weak evidence.
6. Resume one checkpointed job. Confirm expected counts, no duplicate output and acceptable latency before releasing the backlog in batches.
7. Verify the service objective, data freshness and consumption rate. Recalculate headroom before restoring the original quota. If rollback would immediately block service, escalate before the exception expires.

## 54.59 What Not to Do

Do not blindly increase quotas, hard-stop critical production, assume
monitors cover every charge, configure arbitrary quotas, remove controls
to silence alerts, ignore serverless consumption, or operate alerts
without ownership.

## 54.60 Common Resource Monitor Mistakes

Common failures include arbitrary quotas, premature hard stops, alerts
without action, shared monitors without ownership, ignoring
non-warehouse consumption, and increasing quotas instead of fixing
waste.

## 54.61 Recommended Production Standards

Every production warehouse should have ownership, reviewed auto-suspend,
an appropriate resource-monitor strategy, documented thresholds and
escalation, baseline-based quotas, restricted resizing, governed
changes, periodic audits, and separate serverless monitoring.

## 54.62 SRE/DBRE Cost-Control Checklist

Validate monitor existence, assignment, quota, frequency, schedule,
thresholds, SLA impact, ownership, escalation, auto-suspend/resume,
warehouse size, multi-cluster configuration, RBAC, baselines, anomaly
alerts, serverless monitoring, budgets, drift, and runbook testing.

## 54.63 Operational decision tree

| Finding | Next step |
|---|---|
| Warning with healthy service | Compare time to enforcement with the next reset and response time. |
| Service blocked with quota remaining | Check the account monitor, lower suspension thresholds and end time. |
| Warehouse running but clients failing | Inspect query failures, permissions, queueing and application dependencies. |
| Quota consumed faster than expected | Compare schedule, retries, size, cluster count and idle runtime. |
| Service restored but credits still rising rapidly | Keep the incident open and look for duplicate submissions or backlog replay. |

## 54.64 Production scenario and answer key

Assume a 30-day interval, a 3,500-credit shared quota, a 100% suspension trigger and historical full-period use of 2,500 credits. At the end of day 18, usage is 85% of quota. Comparable periods normally reach 55% of quota by this point.

| Measure | Calculation | Result |
|---|---|---:|
| Observed consumption | 3,500 × 0.85 | 2,975 credits |
| Expected at day 18 | 3,500 × 0.55 | 1,925 credits |
| Excess over expected | 2,975 − 1,925 | 1,050 credits |
| Remaining to suspension | 3,500 − 2,975 | 525 credits |
| Time left at a recent 175 credits/day | 525 ÷ 175 | 3 days |
| Projected total at that rate | 2,975 + 12 × 175 | 5,075 credits |

There are twelve days until reset. Without intervention the threshold could be reached around day 21. To stay within the remaining quota, the group would need to average at most 43.75 credits per day. Actual enforcement timing depends on the changing consumption rate and monitor evaluation.

Suppose the ETL schedule changed from daily to hourly. Confirm that change with scheduler records and query counts. If accidental, restore the intended cadence through change control and measure the new rate. If intentional, confirm the freshness requirement and forecast with the owner. In either case, recheck whether 525 credits can cover the remaining critical work.

## 54.65 Resource Monitor Maturity Model

Maturity progresses from no controls → visibility → guardrails →
governed controls → automated IaC, drift detection, anomaly detection,
policy validation, and FinOps integration.

The goal is to move from:

```text
Why did Snowflake consume so many credits?
```

to:

```text
We detected abnormal consumption early,
identified the owner,
contained the issue,
and prevented recurrence.
```

## 54.66 Key Takeaways

1.  Resource monitors provide Snowflake warehouse credit guardrails.
2.  Resource monitors use credit quotas and threshold triggers.
3.  `NOTIFY` is appropriate for early warning.
4.  `SUSPEND` provides stronger enforcement.
5.  `SUSPEND_IMMEDIATE` requires careful operational consideration.
6.  Production and non-production require different enforcement
    policies.
7.  Quotas should be based on historical consumption and expected
    growth.
8.  Shared monitors simplify administration but can complicate
    ownership.
9.  Dedicated monitors improve workload-specific control.
10. Resource monitors do not control every Snowflake charge.
11. Serverless consumption must also be monitored.
12. Budgets complement resource monitors.
13. AUTO_SUSPEND remains an independent cost control.
14. RBAC is part of cost governance.
15. Multi-cluster configuration must be included in control design.
16. Cost alerts require ownership and operational response.
17. Investigate before increasing quotas.
18. Resource-monitor configuration should be governed and audited.
19. Infrastructure as code can improve consistency and drift control.
20. Cost controls must protect financial objectives and production
    reliability.

## 54.67 Chapter Completion Checklist

After completing this chapter, you should be able to:

-   Explain Snowflake resource monitors and credit quotas.
-   Configure resource-monitor frequencies and triggers.
-   Create and assign resource monitors.
-   Explain `NOTIFY`, `SUSPEND`, and `SUSPEND_IMMEDIATE`.
-   Design shared and dedicated monitor strategies.
-   Understand resource-monitor scope limitations.
-   Inspect and safely modify monitors.
-   Establish consumption baselines and quotas.
-   Explain the relationship between budgets and resource monitors.
-   Combine auto-suspend and resource monitors.
-   Design development and production guardrails.
-   Incorporate RBAC into cost governance.
-   Investigate resource-monitor alerts.
-   Identify and contain runaway consumption.
-   Design escalation and ownership.
-   Detect configuration drift.
-   Incorporate cost controls into IaC.
-   Test resource-monitor behavior.
-   Recover safely from quota enforcement.
-   Apply the SRE/DBRE cost-control runbook.

### Snowflake documentation

- [Monitor schedules and actions](https://docs.snowflake.com/en/sql-reference/sql/create-resource-monitor)
- [Modify a resource monitor](https://docs.snowflake.com/en/sql-reference/sql/alter-resource-monitor)
- [Inspect resource monitors](https://docs.snowflake.com/en/sql-reference/sql/show-resource-monitors)
- [Warehouse operations](https://docs.snowflake.com/en/sql-reference/sql/alter-warehouse)
- [Warehouse state and configuration](https://docs.snowflake.com/en/sql-reference/sql/show-warehouses)
- [Hourly warehouse metering](https://docs.snowflake.com/en/sql-reference/account-usage/warehouse_metering_history)
- [Query attribution](https://docs.snowflake.com/en/sql-reference/account-usage/query_attribution_history)
- [Warehouse events and suspension reasons](https://docs.snowflake.com/en/sql-reference/account-usage/warehouse_events_history)
- [Recent query history](https://docs.snowflake.com/en/sql-reference/functions/query_history)
- [Resource monitor administration](https://docs.snowflake.com/en/user-guide/resource-monitors)
- [Budget notifications and custom actions](https://docs.snowflake.com/en/user-guide/budgets)
- [Resource monitor inventory](https://docs.snowflake.com/en/sql-reference/account-usage/resource_monitors)

Next up is [Chapter 55 — Snowflake FinOps & Cost Optimization](55-snowflake-finops-cost-optimization-canonical.md).
