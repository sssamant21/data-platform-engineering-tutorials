# Chapter 75 — Snowflake Production Administration Runbook

## 75.1 Start with the affected service

Use this runbook for on-call triage, planned changes and shift handoff. Start with §75.5 in the same session you intend to use. Record UTC timestamps, customer impact and the incident owner.

| Symptom | First evidence | Decision |
| --- | --- | --- |
| Slow requests | §§75.16, 23 and 82 | Separate queueing, locks and execution before resizing |
| Connection failures | §§75.47–50 | Check identity and network scope before rotating credentials |
| Missing data | §§75.52–60 | Find the last complete batch before replay |
| Unexpected credits | §§75.30–33 | Identify the service and billing window before changing a quota |
| Accidental data change | §§75.61–65 and 112 | Stop the cause and preserve legitimate writes |
| Regional outage | §§75.66–68 and 113 | Escalate to the incident commander and use the DR runbook |

**Execution boundary.** The examples use illustrative names. Replace angle-bracket placeholders with independently verified identifiers. Use scoped monitoring access and an approved operations warehouse. Read queries can consume credits. Keep incident evidence in restricted storage. Sections 75.17, 20 and 62–64 contain separate state-changing actions. Never run this chapter as a script. Rehearse in an isolated sandbox using synthetic data. Production interventions require impact assessment and authorized change or emergency approval.

## 75.2 Core Responsibilities

Production administration normally includes account administration,
warehouse administration, database/schema administration, RBAC,
authentication, security, performance, cost management, storage
management, data loading, monitoring, backup/recovery, replication/DR,
change management, and incident response.

## 75.3 Assign the decision

| Decision | Responsible team | Evidence to retain |
| --- | --- | --- |
| Coordinate response and escalation | Incident commander | Impact, decision time and next update |
| Diagnose queries and warehouse capacity | DBRE/SRE | Query IDs, timing breakdown and baseline |
| Reconcile missing batches | Data Engineering | Source manifest, offsets and duplicate checks |
| Confirm business recovery | Application and business owners | Successful workflow and freshness checks |
| Review privileges or suspicious access | Security and identity owners | Restricted audit record and access decision |
| Change cost controls | Platform and FinOps owners | Approved budget, expiry and rollback |

Map these example responsibilities to the local on-call roster before an incident.

## 75.4 First Rule

Before executing a production change, verify account, region, user,
role, warehouse, database, and schema.

## 75.5 Context Verification

```sql
SELECT
    CURRENT_ORGANIZATION_NAME(),
    CURRENT_ACCOUNT_NAME(),
    CURRENT_REGION(),
    CURRENT_USER(),
    CURRENT_ROLE(),
    CURRENT_SECONDARY_ROLES(),
    CURRENT_WAREHOUSE(),
    CURRENT_DATABASE(),
    CURRENT_SCHEMA();
```

## 75.6 Stop Condition

If the returned environment is not the expected environment: **STOP**. Verify the primary and any enabled secondary roles, the fully qualified target, its ownership and dependencies. An unset warehouse/database/schema may legitimately return NULL for metadata operations; do not proceed until the context required by the intended operation is confirmed.

## 75.7 Built-In Roles

Snowflake provides system-defined roles including ACCOUNTADMIN, SECURITYADMIN, USERADMIN, SYSADMIN, and PUBLIC. Other
system roles can exist for specialized administrative capabilities.

## 75.8 ACCOUNTADMIN

`ACCOUNTADMIN` is highly privileged. Do not use it as the default
operational role.

## 75.9 Least Privilege

Routine administration should use purpose-specific roles such as
`SNOWFLAKE_DBA_ROLE`, `SNOWFLAKE_SECURITY_ROLE`,
`SNOWFLAKE_FINOPS_ROLE`, `SNOWFLAKE_MONITORING_ROLE`, and
`SNOWFLAKE_PIPELINE_ADMIN_ROLE`.

## 75.10 Separation of Duties

Separate security/identity, DBRE warehouse/performance operations,
FinOps governance, and data-engineering pipeline ownership where
appropriate.

## 75.11 Daily Production Checklist

Review service health, failed queries, long-running queries, query
queueing, warehouse utilization/failures, credit consumption,
resource-monitor alerts, data-load/Snowpipe/task failures,
authentication/access anomalies, replication status, and critical data
freshness.

## 75.12 External Service Health

When a broad issue is suspected, check official Snowflake service
status at [status.snowflake.com](https://status.snowflake.com/). Check the affected cloud/region and application-side symptoms; absence of a reported outage does not rule out a localized issue.

## 75.13 Check connectivity and service health

```sql
SELECT CURRENT_TIMESTAMP() AS observed_at;
```

This only proves the session can return a simple result. Follow with an approved, bounded read through the application identity and normal network path. Check the expected result and response time. Verify the last complete data checkpoint separately.

## 75.14 Review historical query activity

```sql
SELECT query_id, warehouse_name, query_type, execution_status,
       total_elapsed_time, start_time, end_time, error_code
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE start_time >= DATEADD('hour', -5, CURRENT_TIMESTAMP())
  AND end_time < DATEADD('hour', -1, CURRENT_TIMESTAMP())
ORDER BY start_time DESC
LIMIT 100;
```

This sample excludes the most recent hour because Account Usage query history can lag up to 45 minutes. Durations are milliseconds. Investigate current symptoms in Snowsight and §75.16. Missing rows can reflect visibility, delayed ingestion or query sampling. Keep raw SQL and errors out of shared reports.

## 75.15 Classify recent failed statements

```sql
SELECT query_id, warehouse_name, start_time, error_code,
       CASE WHEN error_message ILIKE '%SQL execution canceled%' THEN 'CANCELED'
            WHEN LOWER(execution_status) = 'failed_with_incident' THEN 'INCIDENT'
            ELSE 'ERROR' END AS outcome
FROM TABLE(OPS_DB.INFORMATION_SCHEMA.QUERY_HISTORY(
    END_TIME_RANGE_START => DATEADD('hour', -1, CURRENT_TIMESTAMP()),
    END_TIME_RANGE_END => CURRENT_TIMESTAMP(),
    RESULT_LIMIT => 10000
))
WHERE LOWER(execution_status) IN ('failed_with_error', 'failed_with_incident')
   OR error_message ILIKE '%SQL execution canceled%'
ORDER BY start_time DESC
LIMIT 100;
```

Replace OPS_DB with an authorized database throughout. The Information Schema function uses different failure labels from the Account Usage view, which reports fail or incident. Identify cancellations from the message. Keep them separate when computing error rates and investigate the canceling workflow.

## 75.16 Separate historical duration from active query age

```sql
SELECT
    QUERY_ID,
    WAREHOUSE_NAME,
    QUERY_TYPE,
    TOTAL_ELAPSED_TIME,
    START_TIME
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE START_TIME >= DATEADD('hour', -4, CURRENT_TIMESTAMP())
ORDER BY TOTAL_ELAPSED_TIME DESC
LIMIT 20;
```

The first query ranks historical executions by elapsed time. For immediate triage, use a database you are authorized to access (replace `OPS_DB`):

```sql
SELECT QUERY_ID, WAREHOUSE_NAME, EXECUTION_STATUS,
       START_TIME, DATEDIFF('second', START_TIME, CURRENT_TIMESTAMP()) AS AGE_SECONDS
FROM TABLE(OPS_DB.INFORMATION_SCHEMA.QUERY_HISTORY(
    END_TIME_RANGE_START => DATEADD('hour', -4, CURRENT_TIMESTAMP()),
    RESULT_LIMIT => 10000
))
WHERE LOWER(EXECUTION_STATUS) IN ('running', 'queued', 'blocked', 'resuming_warehouse')
ORDER BY AGE_SECONDS DESC;
```

The function includes active queries when `END_TIME_RANGE_END` is omitted and returns at most 10,000 rows before filtering; narrow high-volume investigations by warehouse/user and confirm visibility in Snowsight. Age includes queue time; it is not execution-only runtime.

## 75.17 Cancel one verified query only

**Authorized action.** Complete §75.18 first. Recheck the exact query ID and status immediately before intervention. If the query has already finished, stop.

```sql
SELECT SYSTEM$CANCEL_QUERY('<verified-query-id>');
```

Record the response and confirm terminal status in query history. Check the application retry queue and transaction outcome before allowing a replay.

## 75.18 Do Not Cancel Blindly

Determine query owner, workload, business impact, transaction/pipeline impact, and reason for high runtime before cancellation. Canceling another user's query requires authorized privileges (such as OPERATE or OWNERSHIP on its warehouse, where applicable); task queries have task-specific privileges. Verify query terminal status and any transaction/data effects; cancellation does not undo already committed writes. Never use warehouse-wide abort as a routine substitute.

## 75.19 Warehouse Inventory

```sql
SHOW WAREHOUSES;
```

Review size, state, auto-suspend/resume, cluster configuration, and
resource monitor.

## 75.20 Choose a standard warehouse action

**Authorized resume.** Check the resource monitor, available budget, workload owner and existing state. For a verified standard warehouse that should be running, use this action alone.

```sql
ALTER WAREHOUSE <WAREHOUSE_NAME> RESUME IF SUSPENDED;
```

**Separate suspension procedure.** Coordinate writers and stop new submissions first. Confirm a maintenance window and check auto-resume. A new query can restart an auto-resuming warehouse.

```sql
ALTER WAREHOUSE <WAREHOUSE_NAME> SUSPEND;
```

Repeat §75.19 and test the intended service state. In-flight statements can finish as resources quiesce. Suspension does not cancel them. Adaptive warehouses use separate enable and disable controls.

## 75.21 Auto-Suspend

Production warehouses should normally have an appropriate auto-suspend
policy unless the workload explicitly requires otherwise.

## 75.22 Auto-Resume

Enable auto-resume where workloads require automatic availability.

## 75.23 Break down query time

Use recent completed queries to compare the same workload before and during the incident. Replace the warehouse string with the exact approved name.

```sql
SELECT query_id, start_time, total_elapsed_time, compilation_time,
       queued_overload_time, queued_provisioning_time, queued_repair_time,
       transaction_blocked_time, execution_time, bytes_scanned
FROM TABLE(OPS_DB.INFORMATION_SCHEMA.QUERY_HISTORY_BY_WAREHOUSE(
    WAREHOUSE_NAME => '<WAREHOUSE_NAME>',
    END_TIME_RANGE_START => DATEADD('hour', -1, CURRENT_TIMESTAMP()),
    END_TIME_RANGE_END => CURRENT_TIMESTAMP(),
    RESULT_LIMIT => 10000
))
ORDER BY total_elapsed_time DESC
LIMIT 20;
```

Times are milliseconds. The slowest 20 rows are diagnostic samples. Use §75.95 for distribution metrics. Investigate overload alongside concurrency, provisioning alongside resume or resize events, and transaction blocking alongside competing DML. Inspect scans and spills in the query profile before altering capacity.

## 75.24 Queueing Does Not Automatically Mean Resize

Possible causes include burst concurrency, poor SQL, large scans, ETL
overlap, BI overlap, and insufficient capacity. Determine cause first.

## 75.25 Scale Up

Scale up when a verified standard-warehouse workload benefits from more compute per query. Resizing does not accelerate already-running statements; compare representative new executions against baseline with cache/concurrency differences considered.

## 75.26 Scale Out

For concurrency-heavy workloads, multi-cluster warehouse configuration
may be appropriate where supported and justified (multi-cluster standard warehouses require Enterprise Edition or higher). Scaling out primarily addresses concurrent demand, not a single expensive query.

## 75.27 Cost Review

Every scale operation should consider expected duration, credit impact,
auto-suspend, business priority, and rollback size.

## 75.28 Temporary Scale-Up Runbook

1.  Identify warehouse and workload.
2.  Capture current size and queueing.
3.  Confirm business impact.
4.  Obtain approval if required.
5.  Resize warehouse.
6.  Monitor workload and confirm improvement.
7.  Restore original size when no longer required.
8.  Validate queueing and record cost/change evidence.

## 75.29 Daily Cost Monitoring

Review credit consumption by warehouse, service, application,
environment, and team.

## 75.30 Compare seven complete UTC days of warehouse usage

Use a reporting session already set to UTC. This conservative window leaves the most recent complete day out so late metering records can arrive.

```sql
SELECT TO_DATE(start_time) AS usage_day, warehouse_id, warehouse_name,
       SUM(credits_used_compute) AS compute_credits,
       SUM(credits_used_cloud_services) AS cloud_services_credits
FROM SNOWFLAKE.ACCOUNT_USAGE.WAREHOUSE_METERING_HISTORY
WHERE start_time >= DATEADD('day', -8, CURRENT_DATE())
  AND start_time < DATEADD('day', -1, CURRENT_DATE())
GROUP BY TO_DATE(start_time), warehouse_id, warehouse_name
ORDER BY usage_day DESC, compute_credits DESC;
```

Compute usage may lag three hours and cloud services usage six hours. Compare the same days and workload volumes. Reconcile billed credits separately with METERING_DAILY_HISTORY after cloud services adjustments. Review serverless usage separately.

## 75.31 Cost Spike Investigation

Check warehouse size/runtime, concurrency, retries, new workloads,
inefficient queries, auto-suspend changes, and multi-cluster expansion.

## 75.32 Resource Monitor Review

```sql
SHOW RESOURCE MONITORS;
```

## 75.33 Resource Monitor Incident

Identify monitor → review credits → identify workload → obtain approval
→ adjust/restore service if appropriate → investigate root cause. Do not
simply increase the limit. Check quota, reset schedule, assigned warehouses and suspend/notify triggers. A suspend-immediate action may interrupt work; obtain authorization before raising a quota or changing a monitor. Resource monitors cover warehouse usage, not all serverless or AI spend; monitor those using budgets/usage views.

## 75.34 Identify retained table storage

```sql
SELECT id, table_catalog, table_schema, table_name, table_dropped,
       active_bytes, time_travel_bytes, failsafe_bytes, retained_for_clone_bytes
FROM SNOWFLAKE.ACCOUNT_USAGE.TABLE_STORAGE_METRICS
WHERE table_catalog = '<DATABASE_NAME>'
ORDER BY COALESCE(active_bytes, 0) + COALESCE(time_travel_bytes, 0)
       + COALESCE(failsafe_bytes, 0) + COALESCE(retained_for_clone_bytes, 0) DESC
LIMIT 25;
```

Allow up to 90 minutes of latency. Use the object ID to distinguish dropped and recreated tables. Retained bytes can reflect clones or WORM backups. Review stage storage separately. A single snapshot ranks objects by footprint. Compare dated snapshots to measure growth.

## 75.35 Storage Growth

Unexpected growth can result from large ingestion, high churn, long
retention, clones, unused tables, staging files, and duplication.

## 75.36 Show Databases

```sql
SHOW DATABASES;
```

## 75.37 Inspect schemas

```sql
SHOW SCHEMAS IN DATABASE <DATABASE_NAME>;
```

## 75.38 Object Ownership

Production objects should have clearly understood ownership. Avoid
unmanaged objects owned by personal roles.

## 75.39 Role Inventory

```sql
SHOW ROLES;
```

## 75.40 Inspect grants in both directions

```sql
SHOW GRANTS TO ROLE <ACCOUNT_ROLE>;
SHOW GRANTS OF ROLE <ACCOUNT_ROLE>;
```

The first command shows grants received by the role. The second identifies recipients of the role. Follow inherited grants and check the application’s active roles before concluding it has effective access.

## 75.41 Role Review

Review unused/overprivileged roles, direct user grants, ownership,
service-account roles, and hierarchy.

## 75.42 User Inventory

```sql
SHOW USERS;
```

## 75.43 Production User Review

Check disabled/inactive users, service users, authentication methods,
default roles/warehouses, and ownership.

## 75.44 Shared Accounts

Avoid shared human accounts. Human operators should have attributable
identities.

## 75.45 Service Identity Standard

Each service identity should have owner, application, environment,
purpose, role, authentication, rotation, and review/expiration
processes.

## 75.46 No Personal Ownership

Production applications should not depend on a personal engineer's
Snowflake account.

## 75.47 Investigate login failures

The historical view can lag up to two hours. Use it to establish patterns without exporting client IPs or raw authentication messages.

```sql
SELECT DATE_TRUNC('hour', event_timestamp) AS event_hour,
       reported_client_type, error_code, COUNT(*) AS failed_attempts
FROM SNOWFLAKE.ACCOUNT_USAGE.LOGIN_HISTORY
WHERE event_timestamp >= DATEADD('hour', -26, CURRENT_TIMESTAMP())
  AND event_timestamp < DATEADD('hour', -2, CURRENT_TIMESTAMP())
  AND is_success = 'NO'
GROUP BY DATE_TRUNC('hour', event_timestamp), reported_client_type, error_code
ORDER BY event_hour DESC, failed_attempts DESC
LIMIT 100;
```

For immediate triage correlate application logs with recent visible failures.

```sql
SELECT event_timestamp, reported_client_type, error_code
FROM TABLE(OPS_DB.INFORMATION_SCHEMA.LOGIN_HISTORY(
    TIME_RANGE_START => DATEADD('hour', -1, CURRENT_TIMESTAMP()),
    RESULT_LIMIT => 10000
))
WHERE is_success = 'NO'
ORDER BY event_timestamp DESC
LIMIT 100;
```

The function limits events before the outer filter. Narrow the window on busy accounts. With approved access, inspect the affected identity in restricted tooling. Unknown users and missing permissions can limit attribution.

## 75.48 Failed Login Spike

Investigate expired credentials, rotated keys, OAuth issues, network
policy, service-account configuration, unauthorized attempts, and client
misconfiguration.

## 75.49 Network Controls

Understand network policies, private connectivity, firewall rules, DNS,
and proxy configuration.

## 75.50 Network Change

Treat network-policy changes as production changes because incorrect
changes can block applications. Preserve an independently tested administrative access path and approved rollback; validate from affected workloads before closing the change.

## 75.51 Load Monitoring

Monitor COPY failures, rejected records, stage availability, file
formats, permissions, schema mismatches, and duplicate loading.

## 75.52 Check file load history

For bulk COPY and file-based Snowpipe, inspect the target database’s Information Schema. This function covers up to 14 days. The six-hour sample omits file paths that may contain sensitive identifiers.

```sql
SELECT last_load_time, status, row_parsed, row_count, error_count
FROM TABLE(<DATABASE_NAME>.INFORMATION_SCHEMA.COPY_HISTORY(
    TABLE_NAME => '<DATABASE_NAME>.<SCHEMA_NAME>.<TABLE_NAME>',
    START_TIME => DATEADD('hour', -6, CURRENT_TIMESTAMP())
))
ORDER BY last_load_time DESC
LIMIT 100;
```

Reconcile expected files against the source manifest in restricted tooling. Missing history can indicate that a load never began. Check stage notifications and failed COPY statements before replay. For Snowpipe Streaming use channel and offset telemetry instead.

## 75.53 Inspect Snowpipe status

```sql
WITH pipe_health AS (
    SELECT PARSE_JSON(SYSTEM$PIPE_STATUS('<DATABASE_NAME>.<SCHEMA_NAME>.<PIPE_NAME>')) AS info
)
SELECT info:executionState::STRING AS pipe_state,
       info:pendingFileCount::NUMBER AS pending_files,
       info:lastIngestedTimestamp::STRING AS last_ingestion
FROM pipe_health;
```

Compare successive samples with expected arrivals. A running pipe with zero pending files can still have missing upstream notifications. A missing field is unknown. Check event delivery and load history before changing pipe state.

## 75.54 Prove batch completeness

For each critical feed record the expected batch ID, scheduled cutoff, source count, distinct keys, target count and last verified application read. Use the last contiguous reconciled batch as the recovery point. A recent maximum timestamp can hide gaps. See §75.125 for a rehearsal.

## 75.55 Task Inventory

```sql
SHOW TASKS IN ACCOUNT;
```

## 75.56 Inspect individual task executions

Use a simple task name with separate database and schema arguments. The end bound excludes future schedules.

```sql
SELECT name, scheduled_time, completed_time, state, query_id, error_code
FROM TABLE(OPS_DB.INFORMATION_SCHEMA.TASK_HISTORY(
    SCHEDULED_TIME_RANGE_START => DATEADD('hour', -6, CURRENT_TIMESTAMP()),
    SCHEDULED_TIME_RANGE_END => CURRENT_TIMESTAMP(),
    DATABASE_NAME => '<DATABASE_NAME>',
    SCHEMA_NAME => '<SCHEMA_NAME>',
    TASK_NAME => '<TASK_NAME>',
    RESULT_LIMIT => 1000
))
ORDER BY scheduled_time DESC
LIMIT 30;
```

Check missed schedules, skipped conditions, predecessor state and owner-role privileges. For a failed run follow the query ID when available. Before replay identify previous committed outputs and affected downstream tasks.

## 75.57 Stream Monitoring

Streams used for CDC should be monitored for operational health and
consumption behavior.

## 75.58 Check stream staleness

```sql
SHOW STREAMS IN SCHEMA <DATABASE_NAME>.<SCHEMA_NAME>;
```

Inspect STALE and STALE_AFTER alongside the last confirmed consumer commit. A SELECT alone does not advance a stream offset. Escalate before the consumption window closes. If a stream is stale, preserve the last known checkpoint and reconcile the gap with the source owner before rebuilding it. A new stream alone cannot prove historical changes were delivered.

## 75.59 Check dynamic table refreshes

```sql
SELECT qualified_name, state, state_code, data_timestamp,
       refresh_start_time, refresh_end_time, query_id
FROM TABLE(<DATABASE_NAME>.INFORMATION_SCHEMA.DYNAMIC_TABLE_REFRESH_HISTORY(
    NAME => '<DATABASE_NAME>.<SCHEMA_NAME>.<DYNAMIC_TABLE_NAME>',
    RESULT_LIMIT => 100
))
ORDER BY refresh_start_time DESC
LIMIT 20;
```

Use a monitoring role with appropriate visibility. Inspect upstream failures before retrying downstream tables. Compare DATA_TIMESTAMP for the last successful refresh to the freshness requirement. Verify source completeness separately. A skipped refresh alone does not prove an outage.

## 75.60 Infrastructure Healthy Does Not Mean Data Healthy

Monitor row counts, freshness, null rates, duplicates, business rules,
and pipeline completeness.

## 75.61 Recovery Readiness

Know actual object retention, edition and table type before an incident. Retention can be zero; temporary/transient tables lack Fail-safe. Recovery testing must verify historical data really exists, not just a configured policy.

## 75.62 Accidental DELETE

Stop additional writes if necessary, record incident time, identify
table/query, assess Time Travel, create recovery clone/table, validate,
and restore safely. If the unwanted DML is in an uncommitted transaction, coordinate rollback in the owning session. For committed DML, use a restricted recovery clone at the correct historical point (standard table example):

```sql
-- Substitute the verified harmful statement's query ID and unique lab name.
CREATE TABLE <RECOVERY_DB>.<INCIDENT_SCHEMA>.<UNIQUE_RECOVERY_TABLE>
  CLONE <SOURCE_DB>.<SOURCE_SCHEMA>.<SOURCE_TABLE>
  BEFORE (STATEMENT => '<verified-query-id>');
```

The query ID must be from the last 14 days and the historical data must still be retained. For older statements within retention use a verified timestamp with explicit time zone. `BEFORE (STATEMENT => ...)` refers to the point before statement completion, not necessarily its start; concurrent committed changes may be included. Preserve legitimate subsequent changes, reconcile by business key and validate before merging or switching data. Do not overwrite the current production table blindly.

## 75.63 Accidental DROP

Where retention permits:

```sql
-- Substitute the verified dropped table, after checking SHOW TABLES HISTORY.
UNDROP TABLE <SOURCE_DB>.<SOURCE_SCHEMA>.<SOURCE_TABLE>;
```

By name, UNDROP restores the most recently dropped version. If multiple versions exist, consult the documented table ID procedure before selecting a version. Validate recoverability, privileges, retention and the exact dropped version before production use. If a replacement table with that name exists, UNDROP by name cannot restore over it. Coordinate an approved rename of the current table (preserve new writes and dependencies), then recover and reconcile. Never DROP the replacement just to make the name available.

## 75.64 Zero-Copy Clone

```sql
-- Current-state clone, NOT a pre-incident historical restore.
CREATE TABLE <RECOVERY_DB>.<INCIDENT_SCHEMA>.<UNIQUE_SNAPSHOT_TABLE>
  CLONE <SOURCE_DB>.<SOURCE_SCHEMA>.<SOURCE_TABLE>;
```

Use a restricted recovery schema, validate access/grants/policies and maintain an approved expiry. Clones initially share storage but can incur storage charges when data diverges or retained partitions remain referenced. A current-state clone does not recover previously deleted rows.

## 75.65 Fail-safe Is Not an Operational Backup

Use Time Travel, cloning, replication, and documented recovery
procedures appropriately. Fail-safe is a Snowflake-assisted last-resort service for eligible permanent-table data, not self-service backup or a guaranteed operational RTO. Escalate to Snowflake Support when appropriate.

## 75.66 Verify the recovery point

On the secondary, check refresh history, group membership, failed refreshes and the latest consistent business checkpoint across feeds. Measure exposure from that verified checkpoint to the interruption. Refresh completion time alone cannot establish recoverable data. Mark missing evidence unverified. For suspected corruption, preserve a clean secondary before further synchronization.

## 75.67 Failover Readiness

Verify primary/secondary, schedule, included objects, last refresh,
failover, and failback procedures.

## 75.68 DR Checklist

Confirm RPO/RTO, secondary availability, replication health,
role/integration behavior, secrets, network/routing readiness,
failover/failback testing, and current runbooks.

## 75.69 Production Change Principles

Every significant change should have purpose, owner, scope, risk,
precheck, implementation, validation, rollback, and monitoring.

## 75.70 Change Workflow

REQUEST → REVIEW → PRECHECK → CHANGE → VALIDATE → MONITOR or ROLLBACK.

## 75.71 Mandatory Precheck

Run the context query and capture relevant current configuration before
change.

## 75.72 Rollback Must Be Defined First

Do not begin a high-risk production change before defining rollback.

## 75.73 Rollback Examples

Restore warehouse size/parameter/grants, revert Terraform, UNDROP,
restore via Time Travel, switch logical routing, or fail back depending on the change. These are recovery actions, not universal transactional rollbacks: DDL auto-commits, reverted IaC is a new plan, and failback requires preventing simultaneous writes and reconciling replication.

## 75.74 Reconcile infrastructure changes

For managed objects follow [Chapter 73](73-snowflake-terraform-infrastructure-as-code.md). After emergency intervention compare the refreshed plan to the intended service configuration. Stop automated apply until incident leadership confirms whether the temporary setting should remain.

## 75.75 Emergency Manual Change

Make the minimum manual change → stabilize → update Terraform →
reconcile drift.

## 75.76 Automation Requirements

Automation should include dedicated identity, least privilege,
environment validation, idempotency, retries, timeouts, logging,
monitoring, and rollback.

## 75.77 Monitoring Architecture

Monitor queries, warehouses, costs, pipelines, security, and DR through
central observability and actionable alerts.

## 75.78 Useful Alerts

Examples: query-failure spikes, latency, queueing, credit spikes,
resource-monitor thresholds, pipeline/task/Snowpipe failures,
authentication spikes, replication lag, and freshness breaches.

## 75.79 Avoid Alert Noise

Page only for actionable operational conditions according to service
objectives.

## 75.80 Incident Severity

Use organizational severity definitions; conceptually SEV1 critical
outage through lower-severity operational issues.

## 75.81 First five minutes

1. Record the earliest confirmed service impact in UTC. Assign an incident commander and a technical lead.
2. Identify the affected tenant, region, workload and recent changes. Verify context in §75.5 and check the service status page.
3. Capture a failing request, query ID if available and a comparable healthy request. Identify whether execution began.
4. Route the incident using §75.1. Pause unsafe retries or destructive jobs under incident authority.
5. Communicate confirmed impact, unknowns, mitigation owner and next update time. Escalate immediately if the recovery budget is at risk.

## 75.82 Diagnose slowness before changing capacity

| Observation | Next check | Avoid |
| --- | --- | --- |
| High client latency with no matching query | Connection pool, DNS, network, authentication and submission logs | Assuming a warehouse bottleneck |
| High overload time | Concurrent workloads, burst schedules and available clusters | Resizing on one outlier |
| High provisioning time | Resume, resize and cluster startup history | Treating startup as sustained overload |
| High blocked time | Identify competing transactions and owners | Canceling a writer without assessing commit state |
| High execution time | Profile scans, pruning, skew, joins and spill | Comparing cached and uncached runs as equivalent |

Continue with [Chapter 76](76-snowflake-query-slowness-troubleshooting.md) for query-level investigation.

## 75.83 Query Slowness First Checks

Capture query ID, execution/compilation/queueing time, warehouse,
bytes/partitions scanned, spilling, query profile, and concurrency.

## 75.84 Warehouse Incident First Checks

Check warehouse state/size, queueing, concurrency, multi-cluster
behavior, resource monitors, recent resize, and workload spikes.

## 75.85 Data Loading Incident First Checks

Check stage, file, format, COPY history, pipe, permissions, schema,
rejected rows, and notifications.

## 75.86 Authentication Incident First Checks

Check user/service identity, role, authentication method, token/key,
login history, network policy, and privileges.

## 75.87 Capture Before Changing

Capture query IDs, metrics/screenshots, warehouse configuration, errors,
history, pipeline status, timestamps, and recent changes where
practical.

## 75.88 Why Capture Evidence?

Remediation can remove evidence needed for RCA.

## 75.89 Health Domains

Cover account, security, RBAC, warehouses, queries, pipelines, storage,
cost, recovery, replication, monitoring, and automation.

## 75.90 Weekly Checklist

Review performance/utilization/queueing/credit/storage trends, task/pipe
failures, authentication failures, role/user/service-account changes,
replication lag, incident actions, and operational risks.

## 75.91 Monthly Checklist

Review cost, warehouse sizing/unused warehouses, roles/users/service
identities, storage/retention, resource monitors, security policies, DR
readiness, runbooks, Terraform/provider changes, and capacity forecasts.

## 75.92 Quarterly Checklist

Perform access, DR, failover, capacity, FinOps, security, automation,
runbook, incident-trend, and recovery reviews/tests.

## 75.93 Capacity Is Workload-Specific

Review query volume, concurrency, warehouse runtime, queueing,
data/ingestion/user/application growth.

## 75.94 Do Not Size from CPU Thinking

Evaluate Snowflake workload behavior and query performance rather than
mapping directly to fixed-server CPU sizing.

## 75.95 Build a comparable historical baseline

This example covers successful SELECT statements in a fixed 24-hour window ending one hour ago. Group by query family and hash version so unrelated requests are not mixed.

```sql
SELECT warehouse_name, query_parameterized_hash_version,
       query_parameterized_hash, COUNT(*) AS executions,
       PERCENTILE_CONT(0.50) WITHIN GROUP (ORDER BY total_elapsed_time) AS p50_ms,
       PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY total_elapsed_time) AS p95_ms,
       PERCENTILE_CONT(0.99) WITHIN GROUP (ORDER BY total_elapsed_time) AS p99_ms,
       PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY queued_overload_time) AS p95_queue_ms
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE warehouse_name = '<WAREHOUSE_NAME>'
  AND end_time >= DATEADD('hour', -25, CURRENT_TIMESTAMP())
  AND end_time < DATEADD('hour', -1, CURRENT_TIMESTAMP())
  AND query_type = 'SELECT'
  AND LOWER(execution_status) = 'success'
  AND query_parameterized_hash IS NOT NULL
GROUP BY warehouse_name, query_parameterized_hash_version, query_parameterized_hash
ORDER BY executions DESC
LIMIT 50;
```

Compare similar traffic windows and sample sizes. Report failures and cancellations separately to avoid hiding timeouts. Do not subtract independent percentiles to infer execution time. Use application telemetry for end-to-end latency and AGGREGATE_QUERY_HISTORY for short hybrid-table workloads.

## 75.96 Why Baselines Matter

Without a baseline, claims such as "Snowflake is slow" are difficult to
evaluate objectively.

## 75.97 Security Checklist

Review MFA/SSO standards, service authentication, least privilege,
shared accounts, network controls, sensitive data, logging, high-risk
roles, secret rotation, and access reviews.

## 75.98 FinOps Checklist

Review auto-suspend/resume, warehouse sizing, multi-cluster
justification, resource monitors, unused warehouses, credit spikes,
inefficient queries, tags, and ownership.

## 75.99 Every Production Resource Needs an Owner

Track warehouse/database/pipeline/service-account owners, cost center,
application, and environment.

## 75.100 Orphaned Resources

Investigate and assign, migrate, disable, or remove resources through
controlled change management.

## 75.101 Production Inventory

Maintain account, region, critical databases, warehouses, pipelines,
integrations, service identities, roles, replication, DR targets,
owners, and runbooks.

## 75.102 Planned Change Window

Ensure approval, stakeholder notification, dependency identification,
recovery verification, prechecks, rollback, monitoring, engineer
assignment, and validation.

## 75.103 Start-of-Shift Runbook

1.  Check outstanding incidents and service health.
2.  Review overnight alerts.
3.  Review failed/long-running queries and queueing.
4.  Review warehouses, credits, and resource-monitor events.
5.  Review pipelines, Snowpipe, tasks, authentication failures,
    freshness, and replication.
6.  Review scheduled changes and unresolved risks.

## 75.104 Production Change Runbook

1.  Confirm ticket, owner, window, and stakeholders.
2.  Confirm account, region, role, and warehouse.
3.  Capture configuration/metrics.
4.  Confirm recovery/rollback.
5.  Execute precheck and change.
6.  Capture output and validate.
7.  Monitor application/Snowflake against baseline.
8.  Roll back if validation fails.
9.  Confirm final configuration.
10. Update/communicate/monitor/close.

## 75.105 Emergency Production Change

Confirm severity/owner/minimum change/current
state/context/authorization → execute minimum change →
validate/monitor/record → stabilize → reconcile IaC → restore temporary
settings → RCA/prevention.

## 75.106 Production Access Runbook

Identify requester/business requirement/environment/objects/privileges →
prefer existing role → avoid direct grants → least privilege → approval
→ grant/validate/record → review or expiration where appropriate.

## 75.107 Warehouse Resize Runbook

Identify problem → baseline → queueing/profile/concurrency → determine
resize suitability → capture size/cost → approve → resize →
monitor/compare → restore if temporary → document.

## 75.108 Cost Spike Runbook

Determine spike window/service/warehouse/size/runtime → inspect
resize/multi-cluster/query volume/retries/long SQL/auto-suspend →
identify owner → stop unnecessary work if approved → remediate →
validate normalization → document/prevent.

## 75.109 Failed Query Runbook

Capture query ID/timestamp/user/role/warehouse/error/SQLSTATE/message →
inspect recent changes/object/grants/schema/types/warehouse → reproduce
safely → remediate → validate → document.

## 75.110 Authentication Failure Runbook

Identify identity/time → inspect login
history/authentication/credential/network policy/account/client/rotation
→ correct → validate → monitor → document.

## 75.111 Recover a failed pipeline

1. Identify the last complete batch, source manifest, missing keys and committed downstream effects.
2. Pause competing replay workers and diagnose the failed stage using §§75.52–59.
3. Agree on an idempotent replay range with Data Engineering. Stop if the prior commit outcome is unresolved.
4. Replay only the approved range. Reconcile distinct keys, values, totals and freshness through the application.
5. Resume scheduled processing once, monitor the next batch and record any residual gaps.

## 75.112 Recovery Runbook

Stop damaging workload → record time/query/object/operation → determine
Time Travel/transaction state → create recovery copy/clone → compare
data → restore affected data → validate counts/application →
resume/monitor → RCA.

## 75.113 Verify DR readiness

Use [Chapter 70](70-snowflake-disaster-recovery-runbook-testing.md) for failover and failback. Record approved RPO and RTO, evidence of the secondary checkpoint, access and network tests, fencing status and most recent exercise results. Escalate unknown write authority. Never promote solely because a monitoring probe failed.

## 75.114 Shift Handoff

Include incident status, customer impact, timeline, queries/warehouses,
changes, current metrics, risks, next actions, and owners.

## 75.115 Root Cause Analysis

Distinguish trigger, root cause, contributing factors, impact,
detection, mitigation, recovery, and prevention.

## 75.116 Evidence-Based RCA

Do not state that Snowflake caused an issue without evidence. Use query
history, warehouse metrics, application telemetry, logs, and timestamps to establish causality. Normalize to a common timezone (prefer UTC) and note each telemetry source's ingestion delay; distinguish observed evidence from hypotheses.

## 75.117 Automation Candidates

Automate safe repetitive checks such as daily health, cost anomalies,
long/failed queries, warehouse validation, role/access review,
replication lag, freshness, and resource-monitor checks.

## 75.118 Do Not Automate Unsafe Remediation Blindly

Do not automatically cancel every long query, resize every queued
warehouse, increase every resource monitor, retry every failed DML, or
grant privileges without context and guardrails.

## 75.119 Recommended Dashboard

Include query latency/failures, queueing, warehouse utilization/runtime,
credits, storage, pipeline/freshness status, login failures, replication
lag, and open incidents.

## 75.120 New Workload Checklist

Verify owner, database/schema, RBAC/service identity/authentication,
warehouse/sizing/auto-suspend/cost controls, network, data
classification, pipeline, baseline, monitoring/alerts, recovery/DR,
runbook, and support ownership.

## 75.121 Resource Decommission Runbook

Identify resource/owner/usage/dependencies/retention → confirm no
dependency → approve → capture configuration and recovery evidence → disable/observe → remove access/resource → update Terraform/monitoring/inventory → document. Obtain data-owner/business approval for retention/disposal and Security/Compliance clearance as needed; account for delayed usage telemetry, dependencies, shares, tasks, grants and legal holds before deletion.

## 75.122 Common Production Mistakes

Avoid routine ACCOUNTADMIN, changes without context verification, direct
user grants, shared accounts, missing auto-suspend, uncontrolled
resizing, ignored queueing/task/freshness issues, blind
cancellation/retries, weak cost ownership, missing resource
monitors/baselines/recovery/DR tests/rollback, unmanaged IaC drift, poor
evidence/timelines/RCA, missing ownership, and uncontrolled
decommissioning.

## 75.123 Recommended Standards

Use least privilege, dedicated administrative/service roles, explicit
context verification, change management, prechecks/rollback,
query/warehouse/cost/pipeline/security/freshness/replication monitoring,
recovery/DR testing, baselines, ownership, IaC, evidence-based
incidents, current runbooks, and recurring access/FinOps/capacity
reviews.

## 75.124 SRE/DBRE Production Administration Checklist

-   [ ] Production context verified
-   [ ] Least privilege enforced
-   [ ] High-risk roles controlled
-   [ ] Service identities owned
-   [ ] Warehouses/queueing monitored
-   [ ] Auto-suspend reviewed
-   [ ] Query failures/latency monitored
-   [ ] Cost/resource monitors reviewed
-   [ ] Storage growth monitored
-   [ ] Pipelines/tasks/freshness monitored
-   [ ] Authentication/RBAC reviewed
-   [ ] Recovery tested
-   [ ] Replication/DR monitored and tested
-   [ ] Performance baseline maintained
-   [ ] Capacity reviewed
-   [ ] Terraform drift controlled
-   [ ] Changes/rollback documented
-   [ ] Incident runbooks/RCA evidence current
-   [ ] Ownership/decommissioning controlled

## 75.125 Rehearse a misleading batch count

The source and target both have three rows. Decide whether the pipeline may resume. This read-only exercise uses synthetic identifiers and needs no application tables.

```sql
WITH expected AS (
    SELECT 101 AS event_id, 1250 AS cents
    UNION ALL SELECT 102, 750
    UNION ALL SELECT 103, 500
), observed AS (
    SELECT 101 AS event_id, 1250 AS cents
    UNION ALL SELECT 102, 750
    UNION ALL SELECT 102, 750
), target_counts AS (
    SELECT event_id, COUNT(*) AS copies, SUM(cents) AS total_cents
    FROM observed
    GROUP BY event_id
)
SELECT COALESCE(e.event_id, t.event_id) AS event_id,
       CASE WHEN e.event_id IS NULL THEN 'UNEXPECTED'
            WHEN t.event_id IS NULL THEN 'MISSING'
            WHEN t.copies > 1 THEN 'DUPLICATE'
            WHEN t.total_cents IS NULL OR t.total_cents <> e.cents THEN 'VALUE_MISMATCH'
            ELSE 'MATCH' END AS outcome
FROM expected e
FULL OUTER JOIN target_counts t ON t.event_id = e.event_id
ORDER BY 1;
```

Expect 101 MATCH, 102 DUPLICATE and 103 MISSING. Hold the replay until the owner confirms the prior writes and corrects both discrepancies. Replace only the last observed row with (103, 500) and repeat. Expect three matches and a target total of 2,500 cents. The fixture assumes unique non-null source keys. In production verify those assumptions and reconcile every required field.

## 75.126 Daily

Service health, query failures/long queries, queueing, warehouses,
credits, pipelines, authentication, freshness, and replication.

## 75.127 Weekly

Performance trends, warehouse utilization, cost trends, storage growth,
task/pipe failures, access changes, and operational risks.

## 75.128 Monthly

FinOps, warehouse sizing, unused resources, inactive users, service
identities, retention, resource monitors, security, capacity, and
runbooks.

## 75.129 Quarterly

Access review, DR/recovery tests, capacity/security/FinOps reviews,
incident trends, and runbook reviews.

## 75.130 Production Administration Principles

1.  Verify environment before production administration.
2.  Do not use ACCOUNTADMIN for routine work.
3.  Apply least privilege and separation of duties.
4.  Monitor failures, latency, queueing, cost, pipelines, freshness,
    authentication, and replication.
5.  Establish performance baselines.
6.  Do not resize, cancel, retry, or raise limits blindly.
7.  Every production resource/service identity needs ownership.
8.  Capture evidence before remediation.
9.  Infrastructure health and data health are different.
10. Define rollback before high-risk changes.
11. Reconcile emergency manual changes with IaC.
12. Know Time Travel retention before incidents.
13. Fail-safe is not routine backup.
14. Monitor replication and test DR/recovery.
15. Automate safe repetitive checks with guardrails.
16. Validate and monitor production changes.
17. Maintain incident timelines and evidence-based RCA.
18. Review capacity, security, and FinOps regularly.
19. Keep operational runbooks current.

## 75.131 Chapter completion checklist

- [ ] Route a slow request using live evidence and delayed history appropriately.
- [ ] Explain when to investigate blocking, provisioning or overload.
- [ ] Identify a missing batch despite matching aggregate row counts.
- [ ] Distinguish a recovery clone from a current snapshot and a regional failover.
- [ ] Record validation criteria, rollback owner and next handoff action.
- [ ] Track live checks and recovery drills separately from this reading exercise.

## Official references

- [Query History view](https://docs.snowflake.com/en/sql-reference/account-usage/query_history) and [Information Schema query history](https://docs.snowflake.com/en/sql-reference/functions/query_history)
- [Cancel query](https://docs.snowflake.com/en/sql-reference/functions/system_cancel_query) and [ALTER WAREHOUSE](https://docs.snowflake.com/en/sql-reference/sql/alter-warehouse)
- [Warehouse metering](https://docs.snowflake.com/en/sql-reference/account-usage/warehouse_metering_history) and [resource monitors](https://docs.snowflake.com/en/user-guide/resource-monitors)
- [Login History](https://docs.snowflake.com/en/sql-reference/account-usage/login_history) and [Information Schema login history](https://docs.snowflake.com/en/sql-reference/functions/login_history)
- [Time Travel AT/BEFORE](https://docs.snowflake.com/en/sql-reference/constructs/at-before), [CREATE CLONE](https://docs.snowflake.com/en/sql-reference/sql/create-clone), [DROP TABLE and recovery](https://docs.snowflake.com/en/sql-reference/sql/drop-table)
- [COPY history](https://docs.snowflake.com/en/sql-reference/functions/copy_history)
- [Task history](https://docs.snowflake.com/en/sql-reference/functions/task_history)
- [Pipe status](https://docs.snowflake.com/en/sql-reference/functions/system_pipe_status)
- [Dynamic table refresh history](https://docs.snowflake.com/en/sql-reference/functions/dynamic_table_refresh_history)
- [Stream status](https://docs.snowflake.com/en/sql-reference/sql/show-streams)
- [UNDROP TABLE](https://docs.snowflake.com/en/sql-reference/sql/undrop-table)
- [Secondary roles](https://docs.snowflake.com/en/sql-reference/functions/current_secondary_roles)
- [Table storage metrics](https://docs.snowflake.com/en/sql-reference/account-usage/table_storage_metrics)
- [Grant inspection](https://docs.snowflake.com/en/sql-reference/sql/show-grants)
- [Percentiles](https://docs.snowflake.com/en/sql-reference/functions/percentile_cont)

[Previous — REST APIs and automation](74-snowflake-rest-apis-automation.md) · [Next — Query slowness troubleshooting](76-snowflake-query-slowness-troubleshooting.md)
