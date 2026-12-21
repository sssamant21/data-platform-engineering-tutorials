# Chapter 77 — Snowflake Warehouse & Concurrency Troubleshooting

## 77.1 Choose the right warehouse investigation

This chapter covers standard Snowflake virtual warehouses. Start with an affected request and its query IDs. Verify the warehouse type before using any controls below. Adaptive and interactive warehouses have different behavior.

| Evidence | Investigate | First sections |
| --- | --- | --- |
| Slow only during peak traffic | Overload queueing, workload overlap and retries | 77.11–26, 77.51–58 |
| Slow first request after inactivity | Resume and provisioning | 77.31–34 |
| Slow even in isolation | Execution plan, data volume and spill | [Chapter 76](76-snowflake-query-slowness-troubleshooting.md) |
| Warehouse unavailable | State, grants and monitor actions | 77.60–64 |
| Extra clusters or unexpected credits | Scaling policy, warehouse events and metering | 77.43–48, 77.67–74 |

**Execution boundary.** Replace OPS_DB and angle-bracket placeholders with verified names. Use an authorized monitoring role and separate diagnostic compute where appropriate. Protect query IDs, tags and user details. The ALTER examples are independent lab alternatives. Never run them as a sequence. Use §77.8 to capture the original state before any experiment. Production changes require authorization, a rollback owner, a spend limit and a review time.

## 77.2 Virtual Warehouse

A Snowflake virtual warehouse provides compute for queries, DML, data
loading, ETL/ELT, BI, applications, and administrative operations.
Storage is separate from warehouse compute.

## 77.3 Why This Matters

A database can be healthy while its warehouse is improperly sized or
overloaded.

## 77.4 Warehouse Sizes

Warehouse sizes provide increasing compute capacity: X-SMALL → SMALL →
MEDIUM → LARGE → X-LARGE and above. Larger warehouses consume credits at
higher rates while running.

## 77.5 Scale Up

Scale up means increasing warehouse size, for example MEDIUM → LARGE.

## 77.6 Scale Out

Scale out means adding clusters in a multi-cluster warehouse.

## 77.7 Different Problems

Scale up primarily helps workloads that benefit from more resources per
executing workload. Scale out primarily helps concurrency. Do not treat
them as interchangeable.

## 77.8 Capture a configuration snapshot

```sql
SHOW WAREHOUSES;
```

Match the exact warehouse name. Record UTC time, type, size, state, running and queued statements, started clusters, minimum and maximum clusters, scaling policy, auto-suspend, auto-resume and resource monitor. A configured maximum is a ceiling. STARTED_CLUSTERS shows the current count. Repeat this check after each authorized change.

For standard warehouses, MODIFY permits property changes and OPERATE permits state changes such as suspend and resume. Keep those privileges separate from routine observation. Verify the change path for [Terraform-managed infrastructure](73-snowflake-terraform-infrastructure-as-code.md).

## 77.9 Verify the monitoring session

```sql
SELECT CURRENT_ORGANIZATION_NAME(), CURRENT_ACCOUNT_NAME(),
       CURRENT_REGION(), CURRENT_USER(), CURRENT_ROLE(),
       CURRENT_WAREHOUSE(), CURRENT_TIMESTAMP();
```

Compare with the approved inventory. CURRENT_WAREHOUSE identifies the diagnostic session. Verify the affected query’s actual warehouse independently. Stop if the account, role or target differs from the change record.

## 77.10 Verify Query Warehouse

Use query history to determine the warehouse that actually executed the
affected query.

## 77.11 Inspect current work

Use Snowsight or Information Schema for active incidents. This example includes running statements because it omits END_TIME_RANGE_END.

```sql
SELECT query_id, warehouse_name, cluster_number, execution_status, start_time,
       CASE WHEN LOWER(execution_status) IN
                 ('running', 'queued', 'blocked', 'resuming_warehouse')
            THEN DATEDIFF('second', start_time, CURRENT_TIMESTAMP())
       END AS active_age_s,
       total_elapsed_time, execution_time, queued_overload_time,
       queued_provisioning_time, queued_repair_time, transaction_blocked_time
FROM TABLE(OPS_DB.INFORMATION_SCHEMA.QUERY_HISTORY_BY_WAREHOUSE(
    WAREHOUSE_NAME => '<WAREHOUSE_NAME>',
    END_TIME_RANGE_START => DATEADD('hour', -1, CURRENT_TIMESTAMP()),
    RESULT_LIMIT => 10000
))
ORDER BY active_age_s DESC NULLS LAST, start_time DESC
LIMIT 100;
```

Duration columns are milliseconds except active_age_s, which includes waiting and is expressed in seconds. Completed statements provide the final breakdown. The function limits visible rows before outer filtering. Narrow the interval or investigate by session when busy. Account Usage query history can lag up to 45 minutes.

## 77.12 What Is Queueing?

A query is queued when it cannot immediately begin required execution
work. The reason matters.

## 77.13 Distinguish the wait categories

| Query history field | Interpretation | Corroborating evidence |
| --- | --- | --- |
| QUEUED_OVERLOAD_TIME | Competing work delayed scheduling | AVG_QUEUED_LOAD and simultaneous demand |
| QUEUED_PROVISIONING_TIME | Waiting for compute creation, resume or resize | Warehouse activity and change records |
| QUEUED_REPAIR_TIME | Waiting for compute repair | Multiple affected queries and service health |
| TRANSACTION_BLOCKED_TIME | Concurrent DML held a required lock | Transaction owner and lock evidence |

Inspect the largest contributors. Several can occur in one request. Follow the [production administration runbook](75-snowflake-production-administration-runbook.md) for intervention controls.

## 77.14 Queued Overload Time

High `QUEUED_OVERLOAD_TIME` usually indicates warehouse workload
contention.

## 77.15 Interpret one delayed statement

A 45-second statement with 38 seconds of overload wait and six seconds of execution spent 84.44% of its elapsed time waiting for capacity. The remaining second requires further evidence. Do not assume timing columns fully explain application latency.

## 77.16 Separate concurrency from contention

Concurrency means overlapping work. Contention occurs when that work competes for a limited resource and delays progress. An increase in concurrent statements can be healthy when throughput rises and latency remains within target.

## 77.17 Common Causes

Traffic spikes, batch overlap, BI refresh, ETL schedules, retry storms,
ad-hoc analytics, excessive application workers, poor workload
isolation, and long-running queries.

## 77.18 Rank historical overload waits

For a retrospective investigation use a verified UTC interval that ended at least 45 minutes ago. The examples in §§77.18–19 use a synthetic 15-minute window and assign statements to the window by completion time.

```sql
SELECT query_id, warehouse_name, cluster_number, execution_status,
       total_elapsed_time, execution_time, queued_overload_time, start_time, end_time
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE warehouse_name = '<WAREHOUSE_NAME>'
  AND end_time >= TO_TIMESTAMP_TZ('2026-01-15 13:20:00 +00:00')
  AND end_time <  TO_TIMESTAMP_TZ('2026-01-15 13:35:00 +00:00')
  AND queued_overload_time > 0
ORDER BY queued_overload_time DESC
LIMIT 50;
```

This ranks outliers. It excludes statements still running and cannot measure the fraction of all statements that queued. Use the complete population in §77.19.

## 77.19 Measure frequency and duration separately

For a single statement, overload share is 100 times overload wait divided by elapsed time. Across a population, distinguish the percentage of statements affected from the share of summed elapsed time spent waiting.

```sql
WITH sample AS (
    SELECT execution_status, total_elapsed_time AS elapsed_ms,
           queued_overload_time AS wait_ms
    FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
    WHERE warehouse_name = '<WAREHOUSE_NAME>'
      AND end_time >= TO_TIMESTAMP_TZ('2026-01-15 13:20:00 +00:00')
      AND end_time <  TO_TIMESTAMP_TZ('2026-01-15 13:35:00 +00:00')
), measured AS (
    SELECT execution_status, elapsed_ms, wait_ms,
           CASE WHEN elapsed_ms > 0 AND wait_ms BETWEEN 0 AND elapsed_ms
                THEN 1 ELSE 0 END AS valid_sample
    FROM sample
)
SELECT execution_status, COUNT(*) AS statements_seen,
       SUM(valid_sample) AS measured_count,
       ROUND(100.0 * SUM(CASE WHEN valid_sample = 1 AND wait_ms > 0
                              THEN 1 ELSE 0 END)
             / NULLIF(SUM(valid_sample), 0), 2) AS queued_statement_pct,
       ROUND(100.0 * SUM(CASE WHEN valid_sample = 1 THEN wait_ms END)
             / NULLIF(SUM(CASE WHEN valid_sample = 1 THEN elapsed_ms END), 0), 2)
             AS overload_time_pct
FROM measured
GROUP BY execution_status;
```

Keep failed and successful statements separate. Investigate missing or inconsistent measurements when measured_count differs from statements_seen. Summed statement time can exceed wall time because requests overlap. Neither percentage represents CPU utilization. Practice the calculation in §77.104.

## 77.20 Warehouse Load History

For immediate diagnosis, inspect recent warehouse load (replace `OPS_DB`):

```sql
SELECT START_TIME, END_TIME, AVG_RUNNING, AVG_QUEUED_LOAD,
       AVG_QUEUED_PROVISIONING, AVG_BLOCKED
FROM TABLE(OPS_DB.INFORMATION_SCHEMA.WAREHOUSE_LOAD_HISTORY(
    DATE_RANGE_START => DATEADD('hour', -1, CURRENT_TIMESTAMP()),
    DATE_RANGE_END => DATEADD('minute', -1, CURRENT_TIMESTAMP()),
    WAREHOUSE_NAME => '<WAREHOUSE_NAME>'
))
ORDER BY START_TIME;
```

Omit the newest minute for accuracy. These figures are average query-state load ratios, not CPU percentages (values can exceed 1). For longer trends use `SNOWFLAKE.ACCOUNT_USAGE.WAREHOUSE_LOAD_HISTORY` (5-minute intervals; up to 3 hours of latency).

## 77.21 Align warehouse and application evidence

The recent function returns five-second buckets for ranges under eight hours and five-minute buckets for longer ranges. If concurrent queries spend 12 seconds collectively waiting in one five-second bucket, AVG_QUEUED_LOAD is 2.4. It does not identify the number of distinct queries.

Align UTC bucket boundaries with application request volume, retries, scheduled jobs and cluster activity. Compare several adjacent buckets with an equivalent healthy window. A current SHOW snapshot cannot reconstruct a past peak.

## 77.22 Burst vs Sustained Load

Determine whether load is a short burst or sustained saturation.

## 77.23 Short Burst

A sudden burst of hundreds of queries within seconds should trigger
application concurrency and burst analysis.

## 77.24 Sustained Load

Continuous overload may require capacity, workload isolation,
scheduling, or query optimization.

## 77.25 Long Queries Consume Capacity

A few expensive queries can occupy resources long enough to cause other
queries to queue.

## 77.26 Find statements overlapping the incident

Use interval overlap to include long statements that started before the slowdown and continued into it. Run after the affected statements have completed and history has arrived. Use §77.11 for unfinished work.

```sql
WITH bounds AS (
    SELECT TO_TIMESTAMP_TZ('2026-01-15 13:20:00 +00:00') AS window_start,
           TO_TIMESTAMP_TZ('2026-01-15 13:35:00 +00:00') AS window_end
)
SELECT h.query_id, h.cluster_number, h.query_type, h.start_time, h.end_time,
       h.execution_time, h.queued_overload_time,
       DATEDIFF('millisecond', GREATEST(h.start_time, b.window_start),
                LEAST(h.end_time, b.window_end)) AS overlap_ms
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY h
CROSS JOIN bounds b
WHERE h.warehouse_name = '<WAREHOUSE_NAME>'
  AND h.start_time < b.window_end AND h.end_time > b.window_start
  AND h.end_time > h.start_time
ORDER BY overlap_ms DESC, h.execution_time DESC
LIMIT 50;
```

Overlap includes queueing and compilation. The execution and overload columns describe the whole statement. A long overlap identifies a candidate for investigation. Check execution profiles and load before attributing contention.

## 77.27 Shared Warehouse

Application API, ETL, BI, data science, and ad-hoc workloads sharing one
warehouse can become unpredictable at peak load.

## 77.28 Isolation Model

Where justified use separate warehouses such as `PATIENT360_APP_WH`,
`PATIENT360_ETL_WH`, `PATIENT360_BI_WH`, and `PATIENT360_ADHOC_WH`.

## 77.29 Isolation Benefits

Workload isolation improves predictability, SLA protection,
troubleshooting, cost attribution, capacity planning, and blast-radius
control.

## 77.30 Isolation Tradeoff

More warehouses increase operational complexity and can increase cost if
poorly configured.

## 77.31 Auto-Suspend

```sql
ALTER WAREHOUSE <LAB_WAREHOUSE> SET AUTO_SUSPEND = 60;
```

The 60-second inactivity setting is an example, not a universal standard. Verify arrival patterns, cache warmth, latency SLO and cost before changing it; 0 or NULL disables auto-suspend. Avoid disabling suspension as routine incident mitigation.

## 77.32 Test automatic resume

Check whether the application should be allowed to start compute on demand. In an approved lab, enable automatic resume only if the workload and budget require it.

```sql
ALTER WAREHOUSE <LAB_WAREHOUSE> SET AUTO_RESUME = TRUE;
```

Verify the setting with §77.8 and measure first-request latency. Restore the captured value when testing ends.

## 77.33 Resume Latency

A suspended warehouse must resume before processing new workload and can
create `QUEUED_PROVISIONING_TIME`.

## 77.34 Auto-Suspend Tradeoff

Aggressive suspension can reduce idle runtime but increases cold-cache/resume risk. For standard warehouses, compute is billed per second with a 60-second minimum per start/resume; repetitive short cycles may undermine savings. Suspension drops the local warehouse data cache. Tune to actual idle gaps and latency SLO.

## 77.35 Warehouse Resize

```sql
ALTER WAREHOUSE <LAB_WAREHOUSE> SET WAREHOUSE_SIZE = 'LARGE';
```

## 77.36 Resize Is an Operational Change

Before resizing capture current size, latency, queueing, concurrency, spill, credits, and business impact. Resizing affects new queries; it does not accelerate already-running queries. Test one change at a time, set an expiry for temporary capacity, restore the previous settings if objectives are not met and reconcile IaC.

## 77.37 When Scale-Up May Help

Execution-heavy queries, large joins/aggregations/sorts, significant
spill, and ETL processing may benefit.

## 77.38 When Scale-Up May Not Solve Root Cause

Poor SQL, join explosions, bad filters, transaction blocking,
application/network latency, and extreme concurrency need different
remedies.

## 77.39 Run a controlled capacity test

1. Fix the data snapshot, query mix, arrival rate, client worker limit and cache conditions. Define p95 latency, error rate, freshness and credit limits before testing.
2. Run the baseline, then change one setting on isolated compute. Wait for provisioning to finish.
3. Repeat matched traffic windows. Measure successful requests per minute, overload share, provisioning wait, execution time, errors and application p95.
4. Restore the captured configuration on expiry or if any safety threshold is breached. Verify the final state and downstream workloads.
5. Compare credits per successful business request after metering arrives. Include idle time and work moved to other warehouses.

## 77.40 Estimate incremental credits

Assume an illustrative rate of four credits per cluster-hour for a standard Gen1 Medium warehouse. One cluster for an hour plus two extra clusters for 15 minutes each consumes 4 × (1 + 0.25 + 0.25) = 6 compute credits. Four clusters permitted by policy do not imply four clusters ran. Account for minimum billing intervals and actual rate schedules. Convert credits to currency using the applicable contract.

## 77.41 Multi-Cluster Purpose

Multi-cluster warehouses are designed to help handle concurrency.

## 77.42 Architecture

Incoming queries can be distributed across additional warehouse clusters
as capacity expands.

## 77.43 Minimum and Maximum Clusters

Configure minimum and maximum cluster counts according to supported
account features and workload requirements. Standard multi-cluster warehouses require Enterprise Edition or higher. `MIN_CLUSTER_COUNT < MAX_CLUSTER_COUNT` selects auto-scale mode; equal values select maximized mode (with both 1, a single cluster). Min must not exceed max, and supported maximum depends on warehouse size.

## 77.44 Example

```sql
ALTER WAREHOUSE <LAB_WAREHOUSE>
SET MIN_CLUSTER_COUNT = 1
    MAX_CLUSTER_COUNT = 4
    SCALING_POLICY = 'STANDARD';
```

Validate production configuration against current Snowflake
feature/edition support. This permits up to four clusters, not four guaranteed always running. Capture prior min/max and policy, verify cost guardrails, and obtain approval before increasing the limit.

## 77.45 Scaling Policy

`SCALING_POLICY` supports `STANDARD` and `ECONOMY` for auto-scale multi-cluster warehouses. It does not choose clustering behavior for fixed maximized mode or single-cluster warehouses.

## 77.46 Standard scaling policy

Standard favors reducing queueing. Snowflake can start additional clusters when queries queue or available capacity appears insufficient. For the §77.44 configuration, clusters start one at a time up to the configured maximum. A brief burst may finish before new capacity becomes available.

## 77.47 Economy scaling policy

Economy starts another cluster when Snowflake estimates enough demand to keep it busy for at least six minutes. This is a workload estimate. It does not impose a fixed six-minute wait. Compare peak queueing and credit savings against service objectives.

## 77.48 Select Based on SLA

Latency-sensitive workloads may justify more aggressive scaling;
lower-priority workloads may justify conservative policies.

## 77.49 Multi-Cluster Is Not Query Optimization

If one query is slow while running alone, adding clusters does not
automatically make it fast.

## 77.50 Concurrency vs Single-Query Performance

If a query is slow alone, investigate execution and warehouse size. If
fast alone but slow under load, investigate concurrency and queueing.

## 77.51 Application Retry Storm

Retries can multiply request volume and make contention significantly
worse.

## 77.52 Retry Storm Symptoms

Request count, query count, queueing, credits, and application latency
can spike together.

## 77.53 Retry Response

Control retry count, exponential backoff, jitter, timeouts, and worker concurrency. Distinguish client timeouts from actual SQL cancellation; never blindly retry ambiguous writes. Coordinate with the workload owner and monitor error rate as well as latency.

## 77.54 Connection Pool Behavior

A large application connection pool can permit excessive simultaneous
query submission.

## 77.55 Inspect warehouse and session limits

Check the warehouse parameters using a verified identifier. Run the session checks through the affected application connection when authorized. The diagnostic session can have different overrides.

```sql
SHOW PARAMETERS LIKE 'MAX_CONCURRENCY_LEVEL' IN WAREHOUSE <WAREHOUSE_NAME>;
SHOW PARAMETERS LIKE 'STATEMENT_QUEUED_TIMEOUT_IN_SECONDS' IN WAREHOUSE <WAREHOUSE_NAME>;
SHOW PARAMETERS LIKE 'STATEMENT_TIMEOUT_IN_SECONDS' IN WAREHOUSE <WAREHOUSE_NAME>;
```

```sql
SHOW PARAMETERS LIKE 'STATEMENT_QUEUED_TIMEOUT_IN_SECONDS' IN SESSION;
SHOW PARAMETERS LIKE 'STATEMENT_TIMEOUT_IN_SECONDS' IN SESSION;
```

Match the exact key because LIKE treats underscores as wildcards. Record the effective value and source level.

- MAX_CONCURRENCY_LEVEL affects scheduling per cluster. Small statements may use fractional capacity. Lowering it can improve individual execution while increasing queueing.
- Compare each timeout independently across the session hierarchy and warehouse. The lowest nonzero limit applies when both are set. For example, a 20-second session queue limit and a 60-second warehouse queue limit give a 20-second effective limit.
- The total statement timeout includes queueing. A client connection or read timeout can expire first. Check server status before replay.
- For tasks, USER_TASK_TIMEOUT_MS takes precedence over the queue timeout. The lower nonzero limit applies between task timeout and total statement timeout after converting milliseconds and seconds to the same unit.

## 77.56 ETL Concurrency

Large numbers of simultaneous ETL statements can create warehouse
contention.

## 77.57 Batch Scheduling

Avoid launching every workload at exactly the same time when business
requirements allow staggering.

## 77.58 BI Dashboard Burst

One dashboard can generate many simultaneous SQL statements. Many users
refreshing dashboards can create substantial concurrency.

## 77.59 Protect Critical Applications

Avoid uncontrolled ad-hoc analytics competing with latency-sensitive
application queries when SLA protection matters.

## 77.60 Resource Monitor

A resource monitor can affect warehouse availability when
thresholds/actions are reached. Warehouse resource monitors are not a universal serverless or AI-spend cap. Monitor budget/usage separately; check the trigger action and reset time rather than automatically raising a quota.

## 77.61 Resource Monitor Troubleshooting

```sql
SHOW RESOURCE MONITORS;
```

## 77.62 Warehouse State Check

```sql
SHOW WAREHOUSES;
```

## 77.63 Resume only after checking the cause

**Lab alternative.** Confirm that the warehouse should run, the monitor allows it and the workload owner expects the spend. A quota suspension requires review of the governing monitor first.

```sql
ALTER WAREHOUSE <LAB_WAREHOUSE> RESUME IF SUSPENDED;
```

Check STARTED state, provisioning and an approved application read. Record whether new submissions still queue. Do not follow this with §77.64 as an automatic cleanup step.

## 77.64 Suspend only after coordinating submissions

**Separate lab alternative.** Obtain approval, drain new requests and check running statements and automatic resume. A new submission can restart an auto-resuming warehouse.

```sql
ALTER WAREHOUSE <LAB_WAREHOUSE> SUSPEND;
```

Running work can finish while resources quiesce. Verify the final state and check dependent jobs. Suspension discards the local data cache. Use query-specific procedures for any separate cancellation decision.

## 77.65 Concurrency Can Increase Cost

Higher concurrency can cause longer runtime, larger warehouses,
additional clusters, and more retries.

## 77.66 Cost Spike Decision Tree

Investigate warehouse → size changes → runtime → concurrency → extra
clusters → retry storms.

## 77.67 Reconcile warehouse metering

Use UTC and compare seven days of complete hourly buckets. The upper bound leaves six hours for cloud services reporting.

```sql
WITH cutoff AS (
    SELECT DATE_TRUNC('hour', DATEADD('hour', -6, CURRENT_TIMESTAMP())) AS until_hour
)
SELECT h.start_time, h.end_time, h.warehouse_id, h.warehouse_name,
       h.credits_used_compute, h.credits_used_cloud_services
FROM SNOWFLAKE.ACCOUNT_USAGE.WAREHOUSE_METERING_HISTORY h
CROSS JOIN cutoff c
WHERE h.warehouse_name = '<WAREHOUSE_NAME>'
  AND h.start_time >= DATEADD('day', -7, c.until_hour)
  AND h.start_time < c.until_hour
ORDER BY h.start_time;
```

Compute usage can lag three hours and cloud services usage six hours. Confirm the warehouse ID if a name was reused. Compare equal traffic windows, reconcile against daily billed usage after adjustments and report any missing intervals. Use warehouse events for cluster changes.

## 77.68 Warehouse Baseline

Maintain normal query volume, concurrency, queue time, execution time,
warehouse runtime, credits, and cluster count.

## 77.69 Know Your Peak

Capacity decisions should consider peak windows and batch periods, not
only daily averages.

## 77.70 Average Can Hide Saturation

Low daily average utilization can still contain short severe queueing
windows.

## 77.71 Tag by Workload

Use query tags such as `service=patient360-api`, `pipeline=empi-load`,
and `dashboard=clinical-operations`.

## 77.72 Query Tag Benefit

Tags help identify which workload consumed warehouse capacity during an
incident.

## 77.73 Attribute workload safely

In a restricted session, associate affected query IDs with approved service tags, role and submitting identity. Count attempts per business request to identify retries. Validate tags against scheduler logs because tags can be missing, stale or reused. Share aggregate findings without raw identifiers.

## 77.74 Recent Changes

Check resize, auto-suspend, multi-cluster settings, scaling policy,
resource monitor, and workload movement. For historical configuration and cluster events:

```sql
SELECT TIMESTAMP, WAREHOUSE_NAME, CLUSTER_NUMBER, EVENT_NAME,
       EVENT_REASON, EVENT_STATE, SIZE, CLUSTER_COUNT
FROM SNOWFLAKE.ACCOUNT_USAGE.WAREHOUSE_EVENTS_HISTORY
WHERE WAREHOUSE_NAME = '<WAREHOUSE_NAME>'
  AND TIMESTAMP >= DATEADD('day', -1, CURRENT_TIMESTAMP())
ORDER BY TIMESTAMP DESC;
```

SIZE and CLUSTER_COUNT are populated for WAREHOUSE_CONSISTENT events. A NULL on another event does not indicate zero capacity. The events view can lag up to three hours. For immediate diagnosis, combine with current SHOW WAREHOUSES and approved change records rather than assuming no historical rows means no change.

## 77.75 Performance vs Cost

The target is required SLA plus acceptable cost.

## 77.76 Capacity Planning Inputs

Use query growth, concurrency growth, data growth, application growth,
batch growth, BI adoption, peak workload, and credit trends.

## 77.77 Forecast

Forecast future peak concurrency before queueing becomes an incident.

## 77.78 First 10 Minutes

1.  Confirm customer impact.
2.  Record incident start.
3.  Identify warehouse/state/size.
4.  Capture queueing, provisioning, and execution time.
5.  Identify concurrent workloads.
6.  Check recent warehouse changes and use recent/live diagnostics, not delayed Account Usage alone.
7.  Check resource monitor.
8.  Check retry/request volume.

## 77.79 Warehouse Queueing Runbook

1.  Identify warehouse and incident window.
2.  Capture affected query IDs.
3.  Measure queued overload and execution time.
4.  Check warehouse size/state/load history.
5.  Identify concurrent and long-running queries.
6.  Review tags, users, roles, ETL, BI, application traffic, and
    retries.
7.  Check recent configuration changes.
8.  Determine burst versus sustained load.
9.  Evaluate optimization, isolation, staggering, multi-cluster, and
    scale-up.
10. Apply minimum authorized remediation, define rollback threshold and temporary-change expiry.
11. Validate queue reduction/application latency.
12. Measure credit impact.
13. Monitor, document root cause, and add preventive action.

## 77.80 Provisioning Delay Runbook

Check state, provisioning time, auto-suspend/resume, arrival pattern,
SLA, and cost of keeping compute active longer. Adjust only when
justified.

## 77.81 Multi-Cluster Runbook

Confirm concurrency is the problem and single-query performance is
acceptable; capture baseline queueing/concurrency/cost; review feature
support, min/max clusters, and policy; apply controlled configuration;
measure queueing, cluster expansion, latency, and credits; tune and document. Revert prior min/max and policy if latency/cost outcomes fail; ensure scheduled peak tests and IaC reconciliation.

## 77.82 Resize Runbook

Capture size/runtime/queueing/spill/credits; resize one step where
appropriate; rerun representative workload; compare execution, queueing,
spill, and credits; retain or revert based on evidence.

## 77.83 Retry Storm Runbook

Identify request spike; compare requests to queries; inspect timeouts,
retries, workers, and queueing; bound retries and add backoff/jitter;
validate stable traffic and latency.

## 77.84 Workload Isolation Runbook

Identify shared workloads; classify SLA/volume/concurrency/cost;
identify interference; design warehouse separation, sizes, auto-suspend,
monitors, and tags; test grants, task/BI/application connection routing and rollback to prior warehouse; migrate deliberately; validate freshness, latency and total credits; document ownership.

## 77.85 Patient360 concurrency exercise

This synthetic follow-up to [Chapter 76](76-snowflake-query-slowness-troubleshooting.md) uses the same affected request. PATIENT360_WH is a Medium standard warehouse shared by the patient API, ETL and BI. Separate the single trace from the service distribution.

## 77.86 Define a matched baseline

Use a healthy 15-minute interval with comparable API traffic, warehouse size and workload mix. For this exercise assume API p95 was 5 seconds across 1,000 successful calls. One representative request took 4 seconds end to end, including 3.5 seconds in Snowflake with zero overload wait.

## 77.87 Measure the incident

In the synthetic 13:20–13:35 UTC window, API p95 rises to 38 seconds across 1,000 successful calls. The following trace is one slow request.

| Metric | Observed |
| --- | ---: |
| End-to-end request | 45 s |
| Snowflake elapsed | 43 s |
| Overload wait | 37 s |
| Execution | 5 s |

The trace spent 86.0% of its Snowflake elapsed time waiting for capacity. Do not divide this trace’s wait by the population p95. Report failed calls separately.

## 77.88 Test the workload hypothesis

Use §77.26 to identify ETL and BI overlap. Align five-second load buckets with application arrivals, retry counts, cluster starts and scheduler logs. Check a comparable interval without ETL. Review whether a concurrent BI refresh, a retry burst or fewer active clusters could explain the queue.

## 77.89 Separate findings from hypotheses

The trace confirms overload waiting. ETL contention remains a hypothesis until attribution and a controlled comparison support it. Record confidence and competing explanations in the incident review.

## 77.90 Choose a reversible mitigation

With approval from Data Engineering, stagger the next noncritical batch while maintaining its freshness deadline. Keep warehouse size and application worker limits fixed during the comparison. If freshness is threatened, restore the schedule and reassess capacity with the incident commander.

## 77.91 Decide whether to isolate workloads

Compare API p95, failures, queue frequency, throughput, ETL freshness and total credits over repeated matched peaks. If interference persists and isolation meets the cost and service targets, test separate application and ETL warehouses under §77.84. Keep a rollback route for both workloads.

## 77.92 Warehouse incident review

| Record | Evidence |
| --- | --- |
| Impact | Service, UTC interval, affected requests, errors and SLO |
| Configuration | Warehouse ID, size, state, active clusters, min/max, policy and monitor |
| Comparison | Request counts, API p95, execution, queue frequency and overload share |
| Concurrent activity | Workload intervals, retries, provisioning and recent changes |
| Finding | Confirmed bottleneck, competing hypotheses and remaining uncertainty |
| Change | Approval, reversible action, owner and expiry |
| Validation | Latency, errors, freshness, throughput, total credits and follow-up date |

## 77.93 Monitor Queueing

Alert on sustained queueing rather than waiting for application
complaints.

## 77.94 Monitor Concurrency

Understand normal and peak query concurrency.

## 77.95 Monitor Cost

Capacity changes should be visible in FinOps monitoring.

## 77.96 Tag Workloads

Use non-sensitive query tags so workload attribution is easier; history may be delayed. Set or reset tags at workload/session boundaries and never include patient identifiers, secrets or raw SQL parameters.

## 77.97 Control Application Concurrency

Avoid unlimited workers sending queries simultaneously.

## 77.98 Stagger Batch Workloads

Avoid unnecessary schedule collisions.

## 77.99 Isolate Critical Workloads

Protect latency-sensitive applications from large ETL and ad-hoc
workloads where justified.

## 77.100 Review Warehouse Configuration

Periodically review size, auto-suspend/resume, min/max clusters, scaling
policy, resource monitor, owner, and workload.

## 77.101 Common Mistakes

Avoid immediate resizing, assuming larger is always better, using
multi-cluster for one bad query, ignoring
queue/provisioning/overlap/retry metrics, unlimited application
concurrency, simultaneous batches, uncontrolled workload mixing,
disabling auto-suspend without cost review, ignoring resource monitors,
scaling without before/after metrics or cost measurement, changing SQL
and warehouse size simultaneously, using only daily averages, ignoring
peak windows, missing query tags/ownership, and failing to forecast
capacity.

## 77.102 Recommended Standards

Baseline every critical warehouse; monitor
queueing/concurrency/runtime/credits; track peak windows; tag workloads;
control application concurrency; configure auto-suspend/resume
appropriately; isolate workloads where justified; use multi-cluster for
concurrency; scale up for appropriate execution workloads; measure
performance and cost before/after; document ownership; review capacity
regularly.

## 77.103 Warehouse Troubleshooting Checklist

-   [ ] Customer impact and incident window confirmed
-   [ ] Warehouse/state/size captured
-   [ ] Auto-suspend/resume captured
-   [ ] Resource monitor checked
-   [ ] Queued overload/provisioning/execution measured
-   [ ] Concurrent and long-running workload identified
-   [ ] Tags/users/roles reviewed
-   [ ] ETL/BI/application traffic reviewed
-   [ ] Retry behavior reviewed
-   [ ] Burst versus sustained determined
-   [ ] Recent configuration changes reviewed
-   [ ] Multi-cluster configuration reviewed
-   [ ] Workload isolation considered
-   [ ] Scale-up and scale-out considered
-   [ ] Before/after performance measured
-   [ ] Cost impact measured
-   [ ] Root cause established
-   [ ] Preventive action documented

## 77.104 Rehearse the queue measurements

This read-only fixture has five completed statements, one missing measurement and one zero-duration observation. Use the same eligibility rules as §77.19.

```sql
WITH sample AS (
    SELECT 1000 AS elapsed_ms, 0 AS wait_ms
    UNION ALL SELECT 1000, 0
    UNION ALL SELECT 8000, 6000
    UNION ALL SELECT 500, NULL
    UNION ALL SELECT 0, 0
), measured AS (
    SELECT elapsed_ms, wait_ms,
           CASE WHEN elapsed_ms > 0 AND wait_ms BETWEEN 0 AND elapsed_ms
                THEN 1 ELSE 0 END AS valid_sample
    FROM sample
)
SELECT COUNT(*) AS statements_seen, SUM(valid_sample) AS measured_count,
       ROUND(100.0 * SUM(CASE WHEN valid_sample = 1 AND wait_ms > 0
                              THEN 1 ELSE 0 END)
             / NULLIF(SUM(valid_sample), 0), 2) AS queued_statement_pct,
       ROUND(100.0 * SUM(CASE WHEN valid_sample = 1 THEN wait_ms END)
             / NULLIF(SUM(CASE WHEN valid_sample = 1 THEN elapsed_ms END), 0), 2)
             AS overload_time_pct
FROM measured;
```

Expect five observations and three valid measurements. One of three waited, so queue frequency is 33.33%. Overload consumed 6,000 of 10,000 measured milliseconds, so overload time share is 60%. Replace 6,000 with zero to get two zero percentages. With no valid rows both percentages should be NULL.

## 77.105 Choose the next action

| Observation | Next check |
| --- | --- |
| Lots of short waits | Submission bursts, pool sizes and retry behavior |
| A few extreme waits | Long overlapping work and query profiles |
| High provisioning after idle periods | Resume events and auto-suspend policy |
| High blocking with little overload | Conflicting transactions and lock owners |
| Slow when isolated | Query plan, pruning, spill and warehouse sizing |
| Sustained overload at the cluster ceiling | Workload isolation and costed capacity test |
| Normal server times, slow application | Pool acquisition, network, fetch and client processing |

## 77.106 Chapter completion checklist

- [ ] Distinguish statement-level wait, workload queue frequency and average warehouse load.
- [ ] Explain why an overlapping job is only a candidate cause.
- [ ] Identify the effective timeout in the application session.
- [ ] Reproduce the results in §77.104 and estimate incremental cluster credits.
- [ ] Record connected diagnostics, load tests and rollback verification separately.

## Official references

- [Query History](https://docs.snowflake.com/en/sql-reference/account-usage/query_history) and [recent query-history functions](https://docs.snowflake.com/en/sql-reference/functions/query_history)
- [Warehouse load history function](https://docs.snowflake.com/en/sql-reference/functions/warehouse_load_history) and [historical load view](https://docs.snowflake.com/en/sql-reference/account-usage/warehouse_load_history)
- [ALTER WAREHOUSE](https://docs.snowflake.com/en/sql-reference/sql/alter-warehouse), [SHOW PARAMETERS](https://docs.snowflake.com/en/sql-reference/sql/show-parameters) and [parameter reference](https://docs.snowflake.com/en/sql-reference/parameters)
- [Multi-cluster warehouses](https://docs.snowflake.com/en/user-guide/warehouses-multicluster) and [warehouse sizing and credit rates](https://docs.snowflake.com/en/user-guide/performance-query-warehouse-size)
- [Warehouse considerations](https://docs.snowflake.com/en/user-guide/warehouses-considerations), [warehouse metering](https://docs.snowflake.com/en/sql-reference/account-usage/warehouse_metering_history) and [warehouse events](https://docs.snowflake.com/en/sql-reference/account-usage/warehouse_events_history)
- [Warehouse inventory](https://docs.snowflake.com/en/sql-reference/sql/show-warehouses)
- [Resource monitors](https://docs.snowflake.com/en/user-guide/resource-monitors)
- [Warehouse billing and operation](https://docs.snowflake.com/en/user-guide/warehouses-overview)
- [Concurrency limits](https://docs.snowflake.com/en/user-guide/performance-query-warehouse-max-concurrency)

[Previous — Query slowness](76-snowflake-query-slowness-troubleshooting.md) · [Next — Data loading and Snowpipe](78-snowflake-data-loading-snowpipe-troubleshooting.md)
