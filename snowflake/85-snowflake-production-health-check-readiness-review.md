# Chapter 85 — Snowflake Production Health Check & Readiness Review

## 85.1 Overview

An application can return fast answers from yesterday’s data. A successful query tells you little about ingestion freshness, access controls or recovery. During a health check, trace a critical service from source arrival to consumer response. During a readiness review, require evidence that the service can also withstand failures.

Start with 85.5 to verify the account. Use 85.103 for time-limited triage and 85.95–85.101 for release decisions. All examples are illustrative. This chapter does not certify a production environment.

## 85.2 Health Check vs Readiness Review

A **health check** evaluates the current environment.

```text
Is the environment healthy now?
```

A **readiness review** asks:

```text
Can this environment safely support production?
```

Both are necessary.

Use an approved least-privilege read-only diagnostic role and an approved small monitoring warehouse where SELECT is required. Verify account, region and scope before running statements. Examples below with DAP, LAB or application names are placeholders for explicitly authorized objects. Do not change settings, resume pipelines, consume streams, replay ingestion, drop objects or initiate failover as part of a routine health check. Recovery and security exercises require a separately approved test plan.

## 85.3 When to Perform a Health Check

Perform health checks:

```text
Before production launch
After major architecture changes
After incidents
After warehouse changes
After security changes
After large migrations
Before major business events
Periodically in production
```

## 85.4 Review Domains

Use the following domains:

```text
1. Account and environment
2. Architecture
3. Warehouses
4. Query performance
5. Concurrency
6. Data/storage
7. Ingestion
8. Transformation
9. Security
10. RBAC
11. Authentication
12. Network
13. Monitoring
14. Cost
15. Recovery
16. DR
17. Automation
18. Operations
19. Incident readiness
20. Ownership
```

## 85.5 Establish Environment Context

Start by verifying where you are connected.

```sql
SELECT
    CURRENT_ORGANIZATION_NAME(),
    CURRENT_ACCOUNT_NAME(),
    CURRENT_ACCOUNT(),
    CURRENT_TIMESTAMP(),
    CURRENT_REGION(),
    CURRENT_USER(),
    CURRENT_ROLE(),
    CURRENT_WAREHOUSE(),
    CURRENT_DATABASE(),
    CURRENT_SCHEMA();
SHOW PARAMETERS LIKE 'TIMEZONE' IN SESSION;
```

Never perform a production review without verifying account and
environment context.

CURRENT_ACCOUNT_NAME returns the human-readable account name; CURRENT_ACCOUNT returns the locator. Compare organization, account name and region against the approved inventory and stop if they do not match. A warehouse/database/schema may be NULL if not selected. Record time zone and timestamp of evidence; do not treat session context alone as proof of correct environment classification.

## 85.6 Environment Inventory

Capture:

```text
Organization
Account
Cloud
Region
Environment
Edition
Critical applications
Critical databases
Warehouses
Integrations
Data pipelines
External dependencies
```

## 85.7 Business Context

Document:

```text
Business services
Customer-facing applications
Critical datasets
Peak hours
Maintenance windows
SLA/SLO
RTO
RPO
Compliance requirements
```

Technology readiness must align with business requirements.

## 85.8 Architecture review

Trace one representative batch using a non-sensitive batch identifier. Record where each handoff can fail and how the next owner detects it.

| Handoff | Evidence | Failure to investigate |
| --- | --- | --- |
| Source to cloud storage | Expected delivery manifest and arrival timestamp | Missing or late delivery |
| Storage to raw data (L1) | File load status and accepted rows | Partial load or rejected file |
| Raw to curated data (L2) | Committed batch watermark and reconciliation | Failed task or unconsumed changes |
| Curated to serving data (L3) | Refresh timestamp and quality checks | Stale downstream dependency |
| Serving layer to API, BI or share | Consumer-visible watermark and latency | Cached results or incorrect routing |

## 85.9 Architecture Questions

Ask:

```text
Are workloads clearly separated?
Are ingestion paths documented?
Are transformation dependencies known?
Are consumers known?
Are external dependencies known?
Is failure propagation understood?
```

## 85.10 Warehouse Inventory

```sql
SHOW WAREHOUSES;
```

Capture for each warehouse:

```text
Name
Size
State
Auto suspend
Auto resume
Min clusters
Max clusters
Scaling policy
Owner
Purpose
Workload
SLA
```

Capture warehouse type/generation, actual cluster activity, resource monitor and effective timeout/concurrency settings where applicable. SHOW reflects current role visibility and state, not a historical inventory; use load/events history and a configuration source of truth for trend and ownership. A warehouse without query activity may still consume credits while running.

## 85.11 Warehouse Ownership

Every production warehouse should have an owner.

Bad:

```text
PROD_WH
Owner: Unknown
Purpose: Multiple
```

Better:

```text
PATIENT360_APP_PROD_WH
Owner: Patient360 / Data Platform
Purpose: Patient360 application queries
SLA: P95 < 5 sec
```

## 85.12 Warehouse Naming

Production naming should clearly identify application, environment, and
purpose.

Example:

```text
PATIENT360_APP_PROD_WH
EMPI_ETL_PROD_WH
BI_PROD_WH
```

## 85.13 Warehouse Right-Sizing

Review whether warehouses are undersized, right-sized, or oversized.

Use measured execution time, queueing, concurrency, SLA, and credits.

## 85.14 Warehouse queueing

Compare overload, provisioning and repair waits separately. For active symptoms, use recent telemetry first. With a selected database and an authorized monitoring role, run this read-only statement. It includes driver-generated activity and ongoing queries.

```sql
SELECT query_id, warehouse_name, execution_status, start_time,
       total_elapsed_time, compilation_time, execution_time,
       queued_overload_time, queued_provisioning_time,
       queued_repair_time, transaction_blocked_time
FROM TABLE(INFORMATION_SCHEMA.QUERY_HISTORY(
    END_TIME_RANGE_START => DATEADD('minute', -15, CURRENT_TIMESTAMP()),
    RESULT_LIMIT => 10000,
    INCLUDE_CLIENT_GENERATED_STATEMENT => TRUE
))
ORDER BY start_time DESC;
```

Omitting END_TIME_RANGE_END includes running queries. Their timings can change. Narrow the window if the result reaches the limit, which applies before outer filters. Verify role coverage and check application traces. Some short hybrid-table statements lack individual history rows.

## 85.15 Query Timing Review

```sql
SELECT
    QUERY_ID,
    USER_NAME,
    ROLE_NAME,
    WAREHOUSE_NAME,
    QUERY_TYPE,
    EXECUTION_STATUS,
    TOTAL_ELAPSED_TIME,
    COMPILATION_TIME,
    EXECUTION_TIME,
    QUEUED_OVERLOAD_TIME,
    QUEUED_PROVISIONING_TIME,
    QUEUED_REPAIR_TIME,
    TRANSACTION_BLOCKED_TIME,
    START_TIME
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE START_TIME >= DATEADD('day', -7, CURRENT_TIMESTAMP())
ORDER BY TOTAL_ELAPSED_TIME DESC NULLS LAST
LIMIT 100;
```

Durations are milliseconds. ACCOUNT_USAGE QUERY_HISTORY may be delayed by up to 45 minutes. Use recent Snowsight Query History and Information Schema query-history functions for incident-time evidence, subject to visibility and result limits. Look at repair time if relevant and avoid reading or exporting sensitive SQL unnecessarily.

## 85.16 Performance baselines

Replace the exact example tag with an approved workload tag. The following seven-day window ends one hour ago to allow for historical ingestion. Count every observed status, then calculate percentiles only for successful statements with complete timing fields. This keeps measured zero waits and exposes gaps.

```sql
WITH observed AS (
    SELECT warehouse_name, execution_status, total_elapsed_time,
           execution_time, queued_overload_time, compilation_time,
           CASE WHEN UPPER(execution_status) = 'SUCCESS'
                  AND total_elapsed_time IS NOT NULL
                  AND execution_time IS NOT NULL
                  AND queued_overload_time IS NOT NULL
                  AND compilation_time IS NOT NULL THEN 1 ELSE 0 END AS eligible
    FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
    WHERE start_time >= DATEADD('hour', -169, CURRENT_TIMESTAMP())
      AND start_time < DATEADD('hour', -1, CURRENT_TIMESTAMP())
      AND query_tag = 'env=lab;service=patient360;workload=api'
)
SELECT warehouse_name, execution_status, COUNT(*) AS observed_count,
       SUM(eligible) AS measured_count,
       PERCENTILE_CONT(0.50) WITHIN GROUP (ORDER BY CASE WHEN eligible = 1 THEN total_elapsed_time END) AS p50_total_ms,
       PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY CASE WHEN eligible = 1 THEN total_elapsed_time END) AS p95_total_ms,
       PERCENTILE_CONT(0.99) WITHIN GROUP (ORDER BY CASE WHEN eligible = 1 THEN total_elapsed_time END) AS p99_total_ms,
       PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY CASE WHEN eligible = 1 THEN execution_time END) AS p95_exec_ms,
       PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY CASE WHEN eligible = 1 THEN queued_overload_time END) AS p95_queue_ms,
       PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY CASE WHEN eligible = 1 THEN compilation_time END) AS p95_compile_ms
FROM observed
GROUP BY warehouse_name, execution_status
ORDER BY warehouse_name, execution_status;
```

The percentile fields are intentionally NULL for failed or unmeasured groups. Check errors, cancellations and client timeouts separately. Compare equivalent peak windows and adequate sample sizes with the agreed service objective. Missing rows require checking tag adoption, role visibility and telemetry freshness.

## 85.17 Slow Query Review

Identify:

```text
Top slow queries
High execution queries
High compilation queries
High queue queries
Blocked queries
Frequently executed expensive queries
```

## 85.18 Query Profile Review

For critical or expensive queries review:

```text
Table scans
Partition pruning
Join behavior
Data explosion
Aggregation
Sorting
Spilling
Remote spill
```

## 85.19 Query Efficiency

Look for:

```text
SELECT *
Unnecessary scans
Poor filtering
Repeated transformations
Large generated SQL
Excessive nested views
Large joins
Unnecessary sorting
```

## 85.20 Concurrency Review

Determine:

```text
Average concurrency
Peak concurrency
Burst concurrency
Queue duration
Workload overlap
```

Use WAREHOUSE_LOAD_HISTORY to trend average running and queued activity over five-minute intervals; query counts and open sessions are not concurrent execution counts. Capture peak outstanding workload from application metrics as well. Historical load data can lag by three hours.

## 85.21 Workload Isolation Review

Verify whether application, ETL, BI, ad-hoc, and data science workloads
are appropriately isolated.

Warehouse isolation is compute isolation, not a data access/security boundary or isolation from transaction locks on the same tables. Verify role-based warehouse USAGE and object grants independently.

## 85.22 Shared warehouse risk

For an API sharing compute with BI and ETL, compare matched peak windows with and without batch overlap. If overload wait increases while execution remains stable, test rescheduling or isolation using Chapter 84. Record whether all workloads still meet their deadlines.

## 85.23 Multi-Cluster Review

For concurrency-heavy workloads review:

```text
MIN_CLUSTER_COUNT
MAX_CLUSTER_COUNT
SCALING_POLICY
```

and verify configuration against actual concurrency.

Conventional multi-cluster warehouses require Enterprise Edition or higher. Verify the configured maximum versus actual clusters used, and scaling policy only where autoscaling is applicable. Review SLA and cost after sizing changes.

## 85.24 Auto-Suspend Review

Check whether idle warehouses remain running unnecessarily.

Also avoid settings that create excessive resume cycles for
latency-sensitive workloads.

## 85.25 Auto-Resume Review

Ensure workloads that depend on automatic availability are configured
appropriately.

## 85.26 Provisioning Review

If `QUEUED_PROVISIONING_TIME` is significant, review warehouse lifecycle
behavior and workload requirements.

## 85.27 Storage Review

Review:

```text
Database growth
Table growth
Retention
Transient objects
Temporary objects
Clones
Stages
Historical data
```

## 85.28 Storage Trend

Track current storage, monthly growth, and 3-month, 6-month, and
12-month forecasts.

Use storage metrics to distinguish active from retained historical/clone bytes:

```sql
SELECT table_catalog,
       SUM(COALESCE(active_bytes, 0)) AS active_bytes,
       SUM(COALESCE(time_travel_bytes, 0)) AS time_travel_bytes,
       SUM(COALESCE(failsafe_bytes, 0)) AS failsafe_bytes,
       SUM(COALESCE(retained_for_clone_bytes, 0)) AS clone_retained_bytes
FROM SNOWFLAKE.ACCOUNT_USAGE.TABLE_STORAGE_METRICS
GROUP BY table_catalog
ORDER BY active_bytes DESC;
```

Include dropped objects still accruing retention costs; some catalog names can be NULL. Capture periodic snapshots or use storage history to establish growth. Storage metrics can lag up to 90 minutes and do not independently establish invoice amounts. Data retention is a business/data-owner and compliance decision; platform teams implement and verify it.

## 85.29 Retention Review

Verify Time Travel retention is aligned with recovery requirements,
compliance, cost, and object criticality.

Do not apply one retention value blindly everywhere.

For native permanent tables, Standard Edition supports up to one day, and Enterprise or higher supports up to 90 days of Time Travel (configuration can be lower, including zero). Temporary/transient tables have at most one day; temporary tables cannot survive the creating session. Verify the effective DATA_RETENTION_TIME_IN_DAYS and object type; retention is not a substitute for an independent recovery or DR strategy.

## 85.30 Fail-safe Awareness

Understand which objects and editions/features are subject to Snowflake
recovery capabilities and what operational recovery actions are
customer-controlled versus Snowflake-controlled.

Do not treat Fail-safe as a normal user-operated backup mechanism.

Eligible permanent native tables have a nonconfigurable seven-day Fail-safe period after Time Travel. Recovery is performed by Snowflake on a best-effort basis, not a user-operated restore or guaranteed RTO. Temporary and transient tables do not have Fail-safe. Contact support through the documented escalation path for eligible recovery scenarios.

## 85.31 Clone Review

Identify unnecessary long-lived clones.

Clones are operationally useful but should still have owner, purpose,
lifecycle, and cleanup.

## 85.32 Temporary Object Review

Look for excessive temporary or transient object creation.

Ensure failed pipelines clean up objects appropriately.

Temporary tables end with their session; transient tables persist until dropped. Investigate long-lived sessions and job ownership before cleanup. Never perform blanket pattern-based DROP during the review, and account for temporary objects that shadow permanent objects.

## 85.33 Data Growth Review

For critical tables capture:

```text
Rows
Logical size
Growth rate
Retention
Query frequency
Downstream consumers
```

## 85.34 Ingestion Inventory

Document every ingestion path.

```text
COPY INTO
Snowpipe
Snowpipe Streaming
Connectors
External ETL
Custom applications
```

## 85.35 Ingestion Ownership

Each production ingestion pipeline should have:

```text
Owner
Source
Target
SLA
Monitoring
Retry behavior
Replay procedure
Runbook
```

## 85.36 Stage Review

Review internal stages, external stages, storage integrations, path
conventions, permissions, encryption, and lifecycle.

## 85.37 File Format Review

Verify production file formats are explicitly managed.

Examples:

```text
CSV
JSON
Parquet
Avro
ORC
```

Avoid hidden assumptions in ingestion jobs.

## 85.38 Review file load history

Replace LAB_DB and the target name together. Check the approved delivery manifest against the following aggregate for the past 24 hours. This example keeps file paths and raw errors out of the report.

```sql
SELECT status, COUNT(*) AS history_rows,
       COUNT(row_count) AS rows_with_counts,
       SUM(row_count) AS loaded_rows,
       SUM(row_parsed) AS parsed_rows,
       SUM(error_count) AS reported_errors,
       MAX(last_load_time) AS latest_load_time
FROM TABLE(LAB_DB.INFORMATION_SCHEMA.COPY_HISTORY(
    TABLE_NAME => 'LAB_DB.L1.EMPI',
    START_TIME => DATEADD('hour', -24, CURRENT_TIMESTAMP())
))
GROUP BY status
ORDER BY status;
```

Inspect partial, failed, skipped and in-progress loads individually in the authorized environment. A skipped file may already have loaded. History rows alone cannot prove every expected file arrived exactly once. The function covers up to 14 days of COPY INTO and file-based Snowpipe activity, subject to permissions, truncation and recreation. Use channel telemetry for Snowpipe Streaming. Never replay files or use FORCE during this review.

## 85.39 Snowpipe review

For a file-based pipe, replace the fully qualified example with an authorized object. Inspect the returned status locally because it can contain operational details.

```sql
SELECT SYSTEM$PIPE_STATUS('LAB_DB.L1.EMPI_PIPE');
```

Review the execution state, pending file count, outstanding notifications and recent errors where available. Compare these with the expected delivery manifest, integration health and actual load history. A running pipe with zero pending files can still be missing upstream notifications. For streaming ingestion, verify channel progress and committed offsets using the appropriate connector telemetry.

## 85.40 Test pipeline freshness

Define the measurement before grading the pipeline. For this synthetic example, a continuously updated dataset must have a validated target watermark less than five minutes old. Use an approved control record for the last fully reconciled batch. A single recent row can hide a gap in earlier batches.

```sql
WITH checks AS (
    SELECT 'A' AS sample_id, 1 AS delivery_due, 120 AS age_seconds
    UNION ALL SELECT 'B', 1, 300
    UNION ALL SELECT 'C', 1, NULL
    UNION ALL SELECT 'D', 0, 7200
    UNION ALL SELECT 'E', 1, -30
    UNION ALL SELECT 'F', NULL, 60
)
SELECT sample_id,
       CASE WHEN delivery_due = 0 THEN 'CHECK SCHEDULE'
            WHEN delivery_due IS NULL OR delivery_due <> 1
              OR age_seconds IS NULL OR age_seconds < 0 THEN 'NOT VERIFIED'
            WHEN age_seconds >= 300 THEN 'FAIL'
            ELSE 'PASS' END AS freshness_status
FROM checks
ORDER BY sample_id;
```

A meets the freshness target. B reaches the strict five-minute boundary and fails. C lacks a watermark. For D, verify that no delivery was expected and check the previous due batch before assigning a readiness status. E suggests clock or timestamp problems. F has no confirmed schedule. A freshness pass covers this one check only.

## 85.41 Transformation review

Follow the same batch from raw ingestion through each committed transformation to the consumer. Compare the latest expected source watermark with the last complete watermark at each stage. If L1 is current and L2 is stale, inspect dependencies, task execution and stream consumption before considering another ingestion attempt.

## 85.42 Task review

Replace the database, schema and task names with the approved scope. Use an unqualified task name inside TASK_HISTORY and separate database and schema filters.

```sql
SHOW TASKS IN SCHEMA LAB_DB.L2;

SELECT database_name, schema_name, name, state, scheduled_time,
       completed_time, query_id, error_code
FROM TABLE(LAB_DB.INFORMATION_SCHEMA.TASK_HISTORY(
    SCHEDULED_TIME_RANGE_START => DATEADD('hour', -24, CURRENT_TIMESTAMP()),
    SCHEDULED_TIME_RANGE_END => CURRENT_TIMESTAMP(),
    TASK_NAME => 'EMPI_REFRESH',
    DATABASE_NAME => 'LAB_DB',
    SCHEMA_NAME => 'L2',
    RESULT_LIMIT => 10000
))
ORDER BY scheduled_time DESC;
```

Compare scheduled runs with expected triggers, including any skipped, canceled, failed or still-running executions. A skipped run may reflect an unmet condition. Check the entire graph and committed output watermark. Narrow busy windows if the result limit is reached. Do not expose raw error messages.

## 85.43 Stream Review

For stream-based pipelines validate consumer, consumption frequency,
failure behavior, recovery process, and staleness risk.

Use `SHOW STREAMS IN SCHEMA LAB_DB.L2` with the approved schema substituted and review STALE and STALE_AFTER alongside the consumer's last successful commit. STALE_AFTER is an estimate, not a recovery guarantee. Do not consume, recreate or advance a stream just to check its health; an offset advances on committed consuming DML. Test recovery separately.

## 85.44 Dynamic table review

Target lag is a scheduling objective. Verify delivered freshness for the specific table using its fully qualified name.

```sql
SELECT name, state, data_timestamp, refresh_start_time,
       refresh_end_time, query_id
FROM TABLE(LAB_DB.INFORMATION_SCHEMA.DYNAMIC_TABLE_REFRESH_HISTORY(
    NAME => 'LAB_DB.L2.EMPI_DYNAMIC',
    RESULT_LIMIT => 1000
))
ORDER BY data_timestamp DESC NULLS LAST;
```

Inspect the most recent successful DATA_TIMESTAMP and any later failures. That timestamp describes the source snapshot evaluated for a refresh. REFRESH_END_TIME measures when processing finished. A fresh snapshot of a stale upstream table can still violate the business SLA. For DOWNSTREAM scheduling, check the consuming table and its refresh requirements.

## 85.45 Data Quality

Production readiness requires data validation.

Check:

```text
Row counts
Null rates
Duplicates
Schema
Business rules
Freshness
Reconciliation
```

Agree rules, tolerances and ownership with Data Engineering and business/data owners, then record aggregate results without PHI. Standard table primary and unique key constraints are generally informational rather than enforced, so explicit duplicate checks and source-to-target reconciliation remain necessary. Assess the pipeline's handling of quality failures and quarantine/replay.

## 85.46 Source-to-target reconciliation

Use one closed batch and a common cutoff. Suppose the source delivers 10,000 records, L1 accepts 9,980 and 20 enter quarantine. If L2 removes 80 duplicate records under an approved rule, expect 9,900 curated records. Verify the rejected and duplicate keys in the restricted environment. Matching arithmetic alone cannot establish that the right records arrived. Confirm quarantine tolerance and downstream eligibility with the data owner.

## 85.47 Schema Drift

Verify detection for:

```text
New columns
Removed columns
Type changes
JSON structure changes
Required-field changes
```

## 85.48 Authentication Review

Inventory authentication methods:

```text
SSO
Key pair
OAuth
Password
Workload identity
```

Use methods appropriate to human and service access.

For humans, validate strong authentication and MFA according to Snowflake's current rollout/account policies. For noninteractive applications use TYPE=SERVICE and an approved strong method (such as workload identity federation, OAuth or key-pair authentication); password-only legacy service identities require remediation, not a new production standard. Review the Strong Authentication Hub and current account policy for exceptions. Never disable MFA or weaken authentication as a readiness workaround.

## 85.49 Service Accounts

Every service account should have:

```text
Owner
Application
Authentication method
Secret/key location
Rotation procedure
Role
Warehouse
Environment
```

Record secret references and rotation ownership, not the secret material itself. Confirm lifecycle, access revocation, auditability, workload-specific role and least privilege.

## 85.50 Shared Credentials

Flag shared service identities where attribution or security is
weakened.

Prefer workload-specific identities.

## 85.51 Key Rotation

For key-pair authentication document rotation schedule, overlap
strategy, secret update, validation, and rollback.

Do not discover the process during an outage.

For key-pair rotation test the staged public-key overlap and replacement private key in a controlled client, remove the old key after cutover and keep private key material out of SQL, logs and reports. Do not rotate keys during a read-only check.

## 85.52 OAuth Review

Validate integration, issuer, audience, role mapping, token lifecycle,
rotation, and monitoring.

## 85.53 SSO Review

Validate identity provider, user mapping, MFA requirements, certificate
lifecycle, and break-glass access.

## 85.54 RBAC review

With an approved security reviewer, replace the example role and object names and inspect the application’s effective access.

```sql
SHOW GRANTS TO ROLE PATIENT360_APP_ROLE;
SHOW GRANTS OF ROLE PATIENT360_APP_ROLE;
SHOW FUTURE GRANTS IN DATABASE LAB_DB;
SHOW FUTURE GRANTS IN SCHEMA LAB_DB.L2;
```

TO ROLE shows privileges and roles granted to the role. OF ROLE identifies recipients of that role. Trace inherited grants, secondary roles, direct user grants, PUBLIC and ownership separately. Verify coverage before interpreting missing results. In an approved test environment, demonstrate both an allowed read and denial of an out-of-scope read. Do not change grants during the review.

## 85.55 Least Privilege

Users and services should have only required privileges.

Avoid:

```text
ACCOUNTADMIN for applications
SECURITYADMIN for ETL
Broad ownership for convenience
```

## 85.56 Privilege chain

For a conventional table SELECT, verify warehouse USAGE, database USAGE, schema USAGE and SELECT on the table through the intended access path. Confirm policy behavior with a synthetic fixture, including masking and row filtering where applicable. Record the effective identity and role without exporting protected results.

## 85.57 Future grants

An application may still read existing tables but fail on the next deployment. Compare database and schema future grants for the same object type. Schema-level future grants take precedence in that schema. Review existing grants separately because future grants do not backfill existing objects.

## 85.58 Managed Access

Where managed access schemas are used, ensure teams understand the
grant-management model.

Managed access schemas centralize object grant decisions with the schema owner or a role with MANAGE GRANTS, rather than the individual object owner. Validate the actual grant authority and do not alter access during review.

## 85.59 Ownership

Review object ownership.

Avoid orphaned or personal ownership for critical production objects.

## 85.60 Network Review

Review where applicable:

```text
Network policies
Private connectivity
Firewall rules
Proxy
DNS
Cloud networking
Allowed source ranges
```

Review effective account/user/integration network policies and referenced network rules, as applicable. Test allowed and denied connectivity from approved sources without modifying production policy, and confirm a tested break-glass path. Verify encryption in transit from client configuration and connection evidence; do not infer network isolation from warehouse separation.

## 85.61 Dependency Review

Snowflake production may depend on:

```text
Cloud storage
Identity provider
Secret manager
Notification service
ETL platform
Kubernetes
Application network
```

These dependencies belong in readiness reviews.

## 85.62 Monitoring Coverage

Production monitoring should include:

```text
Query latency
Query failures
Warehouse queueing
Warehouse state
Pipeline freshness
Task failures
Snowpipe health
Authentication failures
Storage growth
Credit consumption
Application latency
```

Capture source, freshness, owner, threshold, notification route and tested response for every critical signal. Account Usage is delayed; fast paging should rely on appropriately recent service/application telemetry. Monitor absence of data separately from a healthy zero metric.

## 85.63 Query Performance Monitoring

Monitor by workload:

```text
P50
P95
P99
Execution
Queue
Compilation
Blocked time
```

## 85.64 Warehouse Monitoring

Monitor:

```text
State
Size
Cluster count
Running queries
Queued queries
Provisioning
Credits
```

## 85.65 Pipeline Monitoring

Monitor:

```text
Last successful load
Rows loaded
Files loaded
Failures
Lag
Freshness
Retry count
```

## 85.66 Security monitoring

Review unexpected access, grant changes and authentication failures. This historical example restricts the population to LOGIN events and reports unknown outcomes separately. Use authorized identity-level details only for follow-up.

```sql
SELECT DATE_TRUNC('hour', event_timestamp) AS hour_start,
       COUNT(*) AS login_events,
       SUM(CASE WHEN is_success = 'NO' THEN 1 ELSE 0 END) AS failed_events,
       SUM(CASE WHEN is_success = 'YES' THEN 1 ELSE 0 END) AS successful_events,
       SUM(CASE WHEN is_success IN ('YES', 'NO') THEN 0 ELSE 1 END) AS unknown_events
FROM SNOWFLAKE.ACCOUNT_USAGE.LOGIN_HISTORY
WHERE event_type = 'LOGIN'
  AND event_timestamp >= DATEADD('hour', -27, DATE_TRUNC('hour', CURRENT_TIMESTAMP()))
  AND event_timestamp < DATEADD('hour', -3, DATE_TRUNC('hour', CURRENT_TIMESTAMP()))
GROUP BY 1
ORDER BY hour_start DESC;
```

The report covers 24 complete hours with a buffer for the view’s two-hour ingestion delay. An absent hour has no visible observations. An hour with unknown outcomes needs investigation even if the failed count is zero. Use current identity-provider and application signals for urgent incidents.

## 85.67 Cost Monitoring

Monitor:

```text
Credits/day
Credits/warehouse
Credits/workload
Storage growth
Cloud services usage
Budget variance
```

Use a reporting session already set to UTC. Review the last 30 completed dates, allowing up to three hours for metering ingestion.

```sql
SELECT usage_date, service_type, credits_used_compute,
       credits_used_cloud_services, credits_adjustment_cloud_services,
       credits_billed
FROM SNOWFLAKE.ACCOUNT_USAGE.METERING_DAILY_HISTORY
WHERE usage_date >= DATEADD('day', -30, CURRENT_DATE())
  AND usage_date < CURRENT_DATE()
ORDER BY usage_date DESC, service_type;
```

Historical metering may be delayed; reconcile warehouse compute, cloud-services adjustments, serverless, storage and other charges to approved billing records. Credits are not a currency amount without the applicable contract rate.

## 85.68 Resource Monitors

Review resource monitors where used.

Verify thresholds, notifications, actions, and owners.

Resource monitors cover warehouse-related spend, not all serverless services. Review budgets/service-level spending separately. Coordinate NOTIFY, SUSPEND and SUSPEND_IMMEDIATE with production owners because immediate suspension can cancel work. Do not change thresholds to test alerts in production.

## 85.69 Cost Guardrail Risk

A resource monitor action that suspends a critical warehouse can create
customer impact.

Ensure cost controls align with production criticality.

## 85.70 Cost Baseline

Document normal daily, weekly, monthly, and peak credits, plus storage
growth.

## 85.71 Cost Anomaly Detection

Alert on unexpected deviations from baseline rather than relying only on
monthly review.

## 85.72 Time Travel readiness

During a routine review, inspect the last recovery exercise and verify retention. The following read-only query belongs to a separate, authorized sandbox drill.

1. Use an isolated permanent native table with nonzero retention and synthetic rows. Save the initial key set and counts. Ensure there are no concurrent writers.
2. In the approved drill, perform one committed autocommit DELETE of a known synthetic row. Record **the DELETE statement’s own query ID** from history. Verify that the current table reflects the deletion.
3. Replace the placeholder with that exact ID and use the same table. Compare historical counts and keys with the saved baseline.

```sql
SELECT COUNT(*) AS rows_before_delete
FROM LAB_DB.RECOVERY.DEMO_TABLE
BEFORE (STATEMENT => '<delete_query_id>');
```

BEFORE refers to the instant before the identified statement completed. Other changes committed during its execution can be included. The query ID must be from the last 14 days and the requested state must still be within retention. A preceding SELECT could point to the wrong version.

Demonstrate restoration into an isolated recovery object and validate permissions and downstream reads. Test UNDROP separately on a lab-owned object with no name collision. A historical SELECT alone does not demonstrate service restoration.

## 85.73 Recovery Testing

A recovery procedure that has never been tested is not sufficient
production evidence.

Test recovery safely in nonproduction or controlled scenarios.

Record measured restoration time, recovered watermark, reconciliation counts and validation of permissions/downstream dependencies. Obtain independent sign-off. The test must cover the documented RPO/RTO and distinguish logical corruption recovery from region/account outage. Use a separate approved change for production recovery.

## 85.74 Recovery objectives

The recovery time objective (RTO) sets the maximum tolerable time to restore service. The recovery point objective (RPO) sets the acceptable loss of recent data measured in time. Agree on the failure timestamp, the watermark representing complete recovered data and the business check that defines restored service.

## 85.75 DR Architecture

For workloads requiring disaster recovery, document:

```text
Primary account/region
Secondary account/region
Replication
Failover groups
Dependencies
DNS/application cutover
Authentication dependencies
Validation
Failback
```

Database/share replication is supported across editions, while replication of additional account objects and failover/failback via failover groups requires Business Critical Edition or higher. Validate edition, region support, replication object coverage, dependencies, roles, external credentials and networking. Replication is not an independent immutable backup and may propagate unwanted changes.

## 85.76 Replication Review

Verify required objects and account capabilities are included in the
chosen replication architecture.

Do not assume everything is replicated automatically.

Use SHOW REPLICATION GROUPS or SHOW FAILOVER GROUPS where configured and authorized; verify last successful refresh and target account status using the applicable monitoring history. Compare actual target data watermarks and external-object dependencies, not just the configured refresh schedule.

## 85.77 Failover Review

Document:

```text
Who can initiate failover?
When?
How?
How is application traffic redirected?
How is data validated?
How is failback performed?
```

Failover/failback are operational changes, not health-check commands. Require incident/change authority, approved destination, write fencing to avoid dual writers, readiness of auth/networking, explicit cutover plan, validation and reconciliation. Demonstrate actual reconnect behavior and manage DNS/client cache as applicable.

## 85.78 DR Testing

Test DR periodically.

A configuration existing on paper is not enough.

## 85.79 Measure recovery time and data loss

Suppose service failed at 10:00 UTC and the consumer passed validation at 10:42 UTC. The latest complete recovered watermark is 09:52 UTC. The observed interruption is 42 minutes and the recovery gap is eight minutes. Against a 60-minute RTO and five-minute RPO, recovery speed passes and data loss fails. Record both findings. Include detection, approval, cutover, reconnection and validation in the service timeline.

## 85.80 RPO Validation

Measure replication lag and validate whether the observed recovery point
meets business requirements.

RPO is maximum acceptable data loss measured in time. Check the latest validated durable recovery point on the secondary versus failure time; a scheduled refresh interval alone is not the actual RPO. Include replication failures, source availability and replay of external ingestion events.

## 85.81 Automation Review

Inventory automation:

```text
Terraform
CI/CD
Snowflake CLI
Python
REST APIs
Custom scripts
```

## 85.82 Infrastructure as Code

Critical configuration should be managed consistently where practical.

Examples:

```text
Warehouses
Roles
Grants
Integrations
Resource monitors
Databases
Schemas
```

## 85.83 Drift Detection

Production readiness includes identifying configuration drift between
expected state and actual state.

## 85.84 CI/CD Review

Validate approval, testing, rollback, secrets, environment separation,
deployment identity, and auditability.

## 85.85 Change Management

Production changes should capture:

```text
Change
Reason
Owner
Start time
Expected impact
Validation
Rollback
```

## 85.86 Emergency Changes

Emergency changes still require evidence and post-change cleanup.

Temporary fixes should not silently become permanent architecture.

## 85.87 Incident Readiness

Verify runbooks exist for:

```text
Query slowness
Warehouse queueing
Transaction blocking
Snowpipe failure
Missing data
Authentication failure
Authorization failure
Cost spike
Accidental DELETE/DROP
Regional outage
```

## 85.88 Incident Roles

Define:

```text
Incident commander
Snowflake investigator
Application owner
Pipeline owner
Security
Cloud/network
Communications
```

before incidents occur.

## 85.89 Evidence Collection

During incidents capture query IDs, warehouse, user, role, query tag,
timing breakdown, pipeline state, authentication events, recent changes,
and application metrics.

## 85.90 Production Support Access

Support engineers should have sufficient read-only diagnostic access
without requiring broad administrative privileges for routine
investigations.

## 85.91 Break-Glass Access

Document:

```text
When break-glass is allowed
Who approves
How access is obtained
How actions are audited
How access is removed
```

## 85.92 Documentation Review

Required documentation should include architecture, data flow, warehouse
inventory, RBAC, authentication, pipeline inventory, monitoring,
recovery, DR, incident runbooks, ownership, and escalation.

## 85.93 Example ownership matrix

| Component | Primary owner | Backup owner | Evidence |
| --- | --- | --- | --- |
| Patient360 warehouse | Platform | Patient360 team | Capacity baseline and routing |
| EMPI pipeline | Data Engineering | Platform | Watermarks and reconciliation |
| SSO | IAM | Security | Authentication and recovery test |
| Snowpipe | Data Engineering | Platform | File delivery reconciliation |
| Disaster recovery | Platform | Cloud Engineering | Timed failover and failback exercise |

Replace these illustrative teams with named on-call groups and verify escalation coverage.

## 85.94 Escalation Matrix

Document escalation for Snowflake, application, data engineering, cloud,
network, security, IAM, and vendor support.

## 85.95 Readiness Evidence

Do not mark:

```text
Monitoring: Complete
```

without evidence.

Better:

```text
Monitoring: PASS
Evidence: Dashboard + alert test completed 2026-10-01
Owner: Platform SRE
```

Every check should identify scope, time window, expected result, observed result, data source/freshness, evidence reference, owner and reviewer. Example dates here are illustrative only. An unavailable or unexecuted required test must not be marked PASS.

## 85.96 Readiness status

| Status | Evidence required | Decision |
| --- | --- | --- |
| PASS | Current evidence meets the agreed criterion | Check satisfied |
| FAIL | A measured result violates the criterion | Block if mandatory, remediate and retest |
| NOT VERIFIED | Evidence is missing, stale, inaccessible or inconclusive | Block if mandatory and assign verification |
| PASS WITH RISK | Permitted nonblocking exception with current approval, owner, expiry and compensating controls | Track to closure |
| NOT APPLICABLE | Approved scope exclusion with rationale | Exclude only from the approved scope |

Use the expected control inventory as the starting point. A missing register row is unverified. Reopen expired exceptions. Never turn a mandatory failure into a pass by averaging scores.

## 85.97 Risk Severity

Example:

```text
Critical
High
Medium
Low
```

based on customer impact, likelihood, recovery difficulty, security
impact, and data risk.

## 85.98 Example readiness register

Illustrative evidence only. Replace the labels with actual restricted evidence references, dates and reviewers.

| Domain | Acceptance criterion | Observed evidence | Status | Owner and next action |
| --- | --- | --- | --- | --- |
| Performance | P95 response under 5 s | Peak test measured 3.2 s | PASS | SRE retains test report |
| DR | RPO at most 5 min | Drill measured 8 min | FAIL | Platform corrects replication and retests before launch |
| Security | Demonstrated key rotation | Exercise record unavailable | NOT VERIFIED | IAM supplies evidence before launch |
| Reporting | Optional cost dashboard | Daily manual report verified, exception approved through review day 14 | PASS WITH RISK | FinOps automates by day 10 and retests |

The release remains blocked. The dashboard exception covers only the optional report. Record actual calendar deadlines, approval IDs and evidence expiry in a live register.

## 85.99 Production Blockers

Examples that may justify blocking production launch:

```text
No critical pipeline monitoring
No tested recovery path
Unknown production owner
Critical security gap
No rollback plan
Unacceptable performance
Uncontrolled warehouse queueing
No authentication recovery
DR required but untested
```

Severity depends on business requirements.

Mandatory regulatory, security, data integrity, recovery and contractual requirements cannot be waived by a tutorial or by unilateral SRE sign-off. Treat mandatory untested DR or recovery as NOT VERIFIED with launch blocked, unless the governing requirements are formally revised through the appropriate authority. Escalate critical gaps, specify the remediation and retest.

## 85.100 Exceptions

If a known risk is accepted, document:

```text
Risk
Impact
Reason
Compensating control
Approver
Expiration
Remediation date
```

Risk acceptance should not mean risk disappearance.

For permitted exceptions only, record residual risk tier, reason, scope, compensating control and evidence, business/data owner, Security/Compliance as appropriate, change authority, expiration date and retest trigger. Do not use exceptions to bypass mandatory controls.

## 85.101 Patient360 readiness example

The application reads curated EMPI data through a dedicated warehouse. Performance, routing, key rotation and monitoring have current evidence. A required failover exercise has never run. Record DR as NOT VERIFIED and block launch. If the exercise runs and misses the RPO, change DR to FAIL. After remediation, require a successful retest and review the other controls again before requesting release approval.

## 85.102 EMPI pipeline readiness example

A source manifest lists four deliveries to S3. Snowpipe reports RUNNING and no pending files, but only three expected deliveries appear in L1. Inspect the missing object’s arrival, notification path and load outcome. Verify the corresponding L2 and consumer watermark. If the delivery deadline passed and the missing batch is confirmed, record FAIL. If permissions prevent checking the manifest, record NOT VERIFIED. Neither result authorizes replay.

## 85.103 First 30-Minute Health Check

For a rapid production review:

1.  Verify account and region.
2.  Check service health.
3.  Review warehouses.
4.  Review failed queries.
5.  Review slow queries.
6.  Review queueing.
7.  Review blocked time.
8.  Review critical pipeline freshness.
9.  Review failed tasks.
10. Review Snowpipe status.
11. Review authentication failures.
12. Review recent privilege changes.
13. Review credits.
14. Review recent deployments.
15. Confirm monitoring.
16. Confirm incident ownership.

Prioritize customer impact and treat 30 minutes as a triage window. Carry incomplete checks forward as NOT VERIFIED. Review [Snowflake regional service status](https://status.snowflake.com/), then use recent telemetry for active symptoms and delayed historical views for follow-up. Record unknown/unauthorized checks explicitly and assign owners.

## 85.104 Deep Health Check

A deep review should cover:

```text
Architecture
Performance
Concurrency
Capacity
Storage
Ingestion
Transformation
Data quality
Authentication
Authorization
Networking
Monitoring
Cost
Recovery
DR
Automation
Change management
Incident readiness
Documentation
Ownership
```

## 85.105 Production Readiness Runbook

1.  Define scope.
2.  Identify business services.
3.  Capture SLA/SLO.
4.  Capture RTO/RPO.
5.  Verify account/region.
6.  Inventory databases.
7.  Inventory warehouses.
8.  Inventory pipelines.
9.  Inventory integrations.
10. Inventory service accounts.
11. Review architecture.
12. Review workload isolation.
13. Review warehouse sizing.
14. Review concurrency.
15. Review performance baseline.
16. Review query efficiency.
17. Review storage growth.
18. Review retention.
19. Review ingestion.
20. Review transformations.
21. Review data quality.
22. Review authentication.
23. Review RBAC.
24. Review network controls.
25. Review monitoring.
26. Review alerts.
27. Review cost.
28. Review resource monitors.
29. Review recovery.
30. Verify the approved recovery exercise and schedule any missing test separately.
31. Review DR.
32. Verify required DR exercise results and schedule missing tests separately.
33. Review automation.
34. Review IaC.
35. Review CI/CD.
36. Review change management.
37. Review incident runbooks.
38. Review support access.
39. Review documentation.
40. Review ownership.
41. Record risks.
42. Assign remediation.
43. Obtain approval.
44. Schedule follow-up.

The business owner confirms service targets and criticality. Data Engineering and the data owner confirm reconciliation and freshness. DBRE/SRE reviews operational evidence, recovery and capacity. Security, IAM and Compliance verify applicable controls. FinOps validates the budget. The change authority reviews the launch decision. A required check that is FAIL or NOT VERIFIED blocks launch. Record evidence and approved nonblocking exceptions; no self-certification by a single engineer.

## 85.106 Health Check Report Template

```text
SNOWFLAKE PRODUCTION HEALTH CHECK

Environment:
Account:
Region:
Date:
Reviewer:

Executive status:
PASS / PASS WITH RISK / FAIL / NOT VERIFIED

Business services:

Critical databases:

Critical warehouses:

Critical pipelines:

PERFORMANCE
Status:
Findings:
Risks:
Actions:

CONCURRENCY
Status:
Findings:
Risks:
Actions:

CAPACITY
Status:
Findings:
Risks:
Actions:

STORAGE
Status:
Findings:
Risks:
Actions:

INGESTION
Status:
Findings:
Risks:
Actions:

DATA QUALITY
Status:
Findings:
Risks:
Actions:

SECURITY
Status:
Findings:
Risks:
Actions:

RBAC
Status:
Findings:
Risks:
Actions:

MONITORING
Status:
Findings:
Risks:
Actions:

COST
Status:
Findings:
Risks:
Actions:

RECOVERY
Status:
Findings:
Risks:
Actions:

DISASTER RECOVERY
Status:
Findings:
Risks:
Actions:

AUTOMATION
Status:
Findings:
Risks:
Actions:

INCIDENT READINESS
Status:
Findings:
Risks:
Actions:

DOCUMENTATION
Status:
Findings:
Risks:
Actions:

OWNERSHIP
Status:
Findings:
Risks:
Actions:

Production blockers:

Accepted risks:

Required remediation:

Owners:

Due dates:

Next review:
```

## 85.107 Common Mistakes

Avoid:

```text
Calling the environment healthy because queries work
No business SLA
No RTO/RPO
Unknown warehouse ownership
Shared warehouse without contention analysis
No P95/P99 baseline
No queue monitoring
No pipeline freshness monitoring
No authentication monitoring
Shared service accounts
No key rotation process
Overprivileged application roles
No future-grant strategy
No data-quality validation
No schema-drift handling
No storage-growth monitoring
No cost baseline
No resource-monitor impact review
No recovery testing
Treating Fail-safe as normal backup
No DR testing
Assuming replication includes everything
No IaC/drift review
No rollback process
No incident runbooks
No break-glass process
No escalation matrix
No evidence behind readiness status
Accepting risk without owner/date
No follow-up review
```

## 85.108 SRE/DBRE Readiness Checklist

### Environment

- [ ] Account verified
- [ ] Region verified
- [ ] Environment verified
- [ ] Business services documented
- [ ] SLA/SLO documented
- [ ] RTO documented
- [ ] RPO documented

### Architecture

- [ ] Architecture documented
- [ ] Data flow documented
- [ ] Dependencies documented
- [ ] Workloads inventoried
- [ ] Owners identified

### Warehouses

- [ ] Warehouses inventoried
- [ ] Purpose documented
- [ ] Owner documented
- [ ] Size reviewed
- [ ] Auto-suspend reviewed
- [ ] Auto-resume reviewed
- [ ] Multi-cluster configuration reviewed
- [ ] Resource monitors reviewed

### Performance

- [ ] P50 baseline
- [ ] P95 baseline
- [ ] P99 baseline
- [ ] Slow queries reviewed
- [ ] Compilation reviewed
- [ ] Execution reviewed
- [ ] Queueing reviewed
- [ ] Blocking reviewed
- [ ] Query profiles reviewed

### Capacity

- [ ] Peak concurrency measured
- [ ] Workload isolation reviewed
- [ ] Growth forecast created
- [ ] Headroom defined
- [ ] Connection pools reviewed
- [ ] Retry behavior reviewed

### Data

- [ ] Storage growth reviewed
- [ ] Retention reviewed
- [ ] Clones reviewed
- [ ] Temporary objects reviewed
- [ ] Data-quality checks implemented
- [ ] Schema drift handled

### Ingestion

- [ ] Pipelines inventoried
- [ ] Pipeline owners documented
- [ ] Snowpipe monitored
- [ ] Load failures monitored
- [ ] Freshness monitored
- [ ] Replay documented
- [ ] Retry documented

### Security

- [ ] Authentication methods reviewed
- [ ] Service accounts inventoried
- [ ] Shared accounts reviewed
- [ ] Key rotation documented
- [ ] OAuth reviewed
- [ ] SSO reviewed
- [ ] Network controls reviewed

### RBAC

- [ ] Roles reviewed
- [ ] Least privilege validated
- [ ] Role hierarchy documented
- [ ] Ownership reviewed
- [ ] Future grants reviewed
- [ ] Managed access reviewed

### Monitoring

- [ ] Query monitoring
- [ ] Warehouse monitoring
- [ ] Pipeline monitoring
- [ ] Authentication monitoring
- [ ] Cost monitoring
- [ ] Application monitoring
- [ ] Alerts tested

### Recovery

- [ ] Time Travel procedures documented
- [ ] Recovery tested
- [ ] DELETE recovery tested
- [ ] DROP recovery tested
- [ ] Recovery owner documented

### DR

- [ ] DR architecture documented
- [ ] Replication reviewed
- [ ] Failover documented
- [ ] Failback documented
- [ ] DR test completed
- [ ] RTO validated
- [ ] RPO validated

### Operations

- [ ] IaC reviewed
- [ ] Drift detection reviewed
- [ ] CI/CD reviewed
- [ ] Change process documented
- [ ] Rollback documented
- [ ] Incident runbooks available
- [ ] Break-glass documented
- [ ] Escalation documented

### Governance

- [ ] Risks documented
- [ ] Owners assigned
- [ ] Due dates assigned
- [ ] Exceptions approved
- [ ] Follow-up review scheduled

## 85.109 Readiness decision exercise

Start with the approved list of mandatory checks and join the latest reviewed result for each. This synthetic example assumes one current result per check. It deliberately leaves out a required DR record. The gate must retain that row.

```sql
WITH required_checks AS (
    SELECT 'performance' AS check_id
    UNION ALL SELECT 'recovery'
    UNION ALL SELECT 'dr'
), evidence AS (
    SELECT 'performance' AS check_id, 'PASS' AS result_code
    UNION ALL SELECT 'recovery', 'PASS'
), assessed AS (
    SELECT r.check_id, e.result_code
    FROM required_checks AS r
    LEFT JOIN evidence AS e ON e.check_id = r.check_id
)
SELECT COUNT(*) AS required_count,
       COUNT(CASE WHEN result_code = 'PASS' THEN 1 END) AS passed_count,
       CASE
         WHEN COUNT(*) = 0 THEN 'BLOCK: VERIFY SCOPE'
         WHEN COUNT(CASE WHEN result_code = 'FAIL' THEN 1 END) > 0
           THEN 'BLOCK: FAILED'
         WHEN COUNT(CASE WHEN result_code = 'PASS' THEN 1 END) < COUNT(*)
           THEN 'BLOCK: NOT VERIFIED'
         ELSE 'REVIEW EXCEPTIONS AND APPROVALS'
       END AS next_action
FROM assessed;
```

Expect three required checks, two passes and a blocked decision. Add a DR failure and rerun, then replace it with a verified pass. Even a complete set of passes only advances the review to exception and approval checks.

In a real register, reject duplicate or conflicting results, verify evidence age and scope, and review every outstanding exception before sign-off. Keep optional checks and formally approved exclusions separate from the mandatory population. This exercise cannot authorize a deployment.

## 85.110 Key Principles

1.  Successful queries do not prove production readiness.
2.  Health and readiness are different assessments.
3.  Start with business requirements.
4.  Document SLA/SLO.
5.  Document RTO/RPO.
6.  Verify account and region before review.
7.  Maintain an architecture inventory.
8.  Every production warehouse needs ownership.
9.  Every production pipeline needs ownership.
10. Use measured warehouse sizing.
11. Monitor queueing.
12. Establish P50/P95/P99 baselines.
13. Review query profiles.
14. Review workload isolation.
15. Measure peak concurrency.
16. Forecast growth.
17. Monitor storage growth.
18. Align retention with recovery needs.
19. Do not treat Fail-safe as normal backup.
20. Manage clone lifecycle.
21. Monitor ingestion freshness.
22. Monitor transformation freshness.
23. Validate data quality.
24. Detect schema drift.
25. Use appropriate authentication for humans and services.
26. Rotate credentials and keys safely.
27. Apply least privilege.
28. Validate the complete privilege chain.
29. Plan grants for new objects.
30. Review external dependencies.
31. Monitor critical production signals.
32. Establish cost baselines.
33. Understand resource-monitor operational impact.
34. Test recovery.
35. Test DR.
36. Validate RTO and RPO.
37. Manage critical configuration consistently.
38. Detect configuration drift.
39. Require rollback for production changes.
40. Maintain incident runbooks.
41. Define break-glass access.
42. Maintain escalation paths.
43. Require evidence for readiness status.
44. Track risks with owners and dates.
45. Document accepted risks.
46. Treat temporary exceptions as temporary.
47. Review readiness after major changes.
48. Review readiness after incidents.
49. Schedule periodic production health checks.
50. Production readiness is a continuous operational discipline.

## 85.111 Chapter Completion Checklist

After completing this chapter, you should be able to:

-   Perform a Snowflake production health check.
-   Conduct a production readiness review.
-   Establish account and environment context.
-   Inventory critical Snowflake architecture.
-   Review warehouse configuration and ownership.
-   Evaluate query performance baselines.
-   Review concurrency and workload isolation.
-   Assess Snowflake capacity readiness.
-   Review storage and retention.
-   Review ingestion and Snowpipe readiness.
-   Review transformation pipelines.
-   Validate data quality and freshness.
-   Review authentication and service identities.
-   Review RBAC and least privilege.
-   Review network and external dependencies.
-   Assess monitoring and alert coverage.
-   Review cost controls and resource monitors.
-   Validate Time Travel recovery readiness.
-   Review disaster-recovery architecture.
-   Validate RTO and RPO.
-   Review automation, IaC, and CI/CD.
-   Assess configuration drift.
-   Review change and rollback processes.
-   Assess incident readiness.
-   Validate break-glass access.
-   Build ownership and escalation matrices.
-   Produce a readiness risk register.
-   Classify findings as PASS, PASS WITH RISK, FAIL, NOT VERIFIED, or NOT APPLICABLE.
-   Identify production blockers.
-   Document accepted risks.
-   Produce a complete Snowflake production health-check report.

## Official references

- [Session context functions](https://docs.snowflake.com/en/sql-reference/functions-context)
- [Query history](https://docs.snowflake.com/en/sql-reference/account-usage/query_history)
- [Warehouse load history](https://docs.snowflake.com/en/sql-reference/account-usage/warehouse_load_history)
- [Table storage metrics](https://docs.snowflake.com/en/sql-reference/account-usage/table_storage_metrics)
- [COPY_HISTORY](https://docs.snowflake.com/en/sql-reference/functions/copy_history)
- [SYSTEM$PIPE_STATUS](https://docs.snowflake.com/en/sql-reference/functions/system_pipe_status)
- [TASK_HISTORY](https://docs.snowflake.com/en/sql-reference/functions/task_history)
- [Stream management](https://docs.snowflake.com/en/user-guide/streams-manage)
- [Dynamic table monitoring](https://docs.snowflake.com/en/user-guide/dynamic-tables/monitoring)
- [Authentication overview](https://docs.snowflake.com/en/user-guide/security-authentication-overview)
- [Strong Authentication Hub](https://docs.snowflake.com/en/user-guide/strong-authentication-hub)
- [Configure access control](https://docs.snowflake.com/en/user-guide/security-access-control-configure)
- [Login history](https://docs.snowflake.com/en/sql-reference/account-usage/login_history)
- [Metering daily history](https://docs.snowflake.com/en/sql-reference/account-usage/metering_daily_history)
- [Time Travel and Fail-safe](https://docs.snowflake.com/en/user-guide/data-availability)
- [Temporary and transient tables](https://docs.snowflake.com/en/user-guide/tables-temp-transient)
- [Account replication and failover](https://docs.snowflake.com/en/user-guide/account-replication-intro)
- [Failover and failback](https://docs.snowflake.com/en/user-guide/account-replication-failover-failback)
- [Resource monitors](https://docs.snowflake.com/en/user-guide/resource-monitors)
- [Recent query history](https://docs.snowflake.com/en/sql-reference/functions/query_history)
- [Dynamic table refresh history](https://docs.snowflake.com/en/sql-reference/functions/dynamic_table_refresh_history)
- [Time Travel statement boundaries](https://docs.snowflake.com/en/sql-reference/constructs/at-before)

[Previous — Capacity planning and workload isolation](84-snowflake-capacity-planning-workload-isolation.md) · [Next — Batch ingestion production project](86-snowflake-batch-ingestion-production-project.md)
