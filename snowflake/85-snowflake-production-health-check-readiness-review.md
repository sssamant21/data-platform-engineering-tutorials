# Chapter 85 --- Snowflake Production Health Check & Readiness Review

## 85.1 Overview

A production Snowflake environment should not be considered healthy
simply because:

``` text
Queries are running
```

Production readiness requires validation across:

``` text
Availability
Performance
Warehouses
Concurrency
Storage
Data pipelines
Security
RBAC
Monitoring
Cost
Backup / recovery
Disaster recovery
Operational ownership
Incident readiness
```

The objective is:

``` text
Snowflake Environment
        |
        v
Architecture Review
        |
        v
Performance Review
        |
        v
Security Review
        |
        v
Operational Review
        |
        v
Recovery Review
        |
        v
Cost Review
        |
        v
PRODUCTION READY
```

**Primary rule: Production readiness must be demonstrated with evidence,
not assumed from successful deployment.**

## 85.2 Health Check vs Readiness Review

A **health check** evaluates the current environment.

``` text
Is the environment healthy now?
```

A **readiness review** asks:

``` text
Can this environment safely support production?
```

Both are necessary.

Use an approved least-privilege read-only diagnostic role and an approved small monitoring warehouse where SELECT is required. Verify account, region and scope before running statements. Examples below with DAP or LAB names are placeholders for explicitly authorized objects. Do not change settings, resume pipelines, consume streams, replay ingestion, drop objects or initiate failover as part of a routine health check. Recovery and security exercises require a separately approved test plan.

## 85.3 When to Perform a Health Check

Perform health checks:

``` text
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

``` text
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

``` sql
SELECT
    CURRENT_ORGANIZATION_NAME(),
    CURRENT_ACCOUNT_NAME(),
    CURRENT_REGION(),
    CURRENT_USER(),
    CURRENT_ROLE(),
    CURRENT_WAREHOUSE(),
    CURRENT_DATABASE(),
    CURRENT_SCHEMA();
```

Never perform a production review without verifying account and
environment context.

CURRENT_ACCOUNT_NAME returns the human-readable account name; CURRENT_ACCOUNT returns the locator. Compare organization, account name and region against the approved inventory and stop if they do not match. A warehouse/database/schema may be NULL if not selected. Record time zone and timestamp of evidence; do not treat session context alone as proof of correct environment classification.

## 85.6 Environment Inventory

Capture:

``` text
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

``` text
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

## 85.8 Architecture Review

Document the architecture.

Example:

``` text
Source Systems
      |
      v
Cloud Storage
      |
      v
Snowpipe / COPY
      |
      v
L1 / RAW
      |
      v
L2 / CURATED
      |
      v
L3 / CONSUMPTION
      |
      +------> Patient360
      |
      +------> BI
      |
      +------> Data Sharing
```

## 85.9 Architecture Questions

Ask:

``` text
Are workloads clearly separated?
Are ingestion paths documented?
Are transformation dependencies known?
Are consumers known?
Are external dependencies known?
Is failure propagation understood?
```

## 85.10 Warehouse Inventory

``` sql
SHOW WAREHOUSES;
```

Capture for each warehouse:

``` text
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

``` text
PROD_WH
Owner: Unknown
Purpose: Multiple
```

Better:

``` text
PATIENT360_APP_PROD_WH
Owner: Patient360 / Data Platform
Purpose: Patient360 application queries
SLA: P95 < 5 sec
```

## 85.12 Warehouse Naming

Production naming should clearly identify application, environment, and
purpose.

Example:

``` text
PATIENT360_APP_PROD_WH
EMPI_ETL_PROD_WH
BI_PROD_WH
```

## 85.13 Warehouse Right-Sizing

Review whether warehouses are undersized, right-sized, or oversized.

Use measured execution time, queueing, concurrency, SLA, and credits.

## 85.14 Warehouse Queueing

Review:

``` text
QUEUED_OVERLOAD_TIME
QUEUED_PROVISIONING_TIME
```

High queueing requires investigation.

## 85.15 Query Timing Review

``` sql
SELECT
    QUERY_ID,
    USER_NAME,
    ROLE_NAME,
    WAREHOUSE_NAME,
    QUERY_TYPE,
    TOTAL_ELAPSED_TIME,
    COMPILATION_TIME,
    EXECUTION_TIME,
    QUEUED_OVERLOAD_TIME,
    QUEUED_PROVISIONING_TIME,
    TRANSACTION_BLOCKED_TIME,
    START_TIME
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE START_TIME >= DATEADD('day', -7, CURRENT_TIMESTAMP())
ORDER BY TOTAL_ELAPSED_TIME DESC;
```

Durations are milliseconds. ACCOUNT_USAGE QUERY_HISTORY may be delayed by up to 45 minutes. Use recent Snowsight Query History and Information Schema query-history functions for incident-time evidence, subject to visibility and result limits. Look at repair time if relevant and avoid reading or exporting sensitive SQL unnecessarily.

## 85.16 Performance Baselines

Critical workloads should have baselines for P50, P95, and P99 for total
latency, execution, queue, and compilation.

Example of a historical workload baseline (choose representative windows and a query-tag/SLA cohort):

```sql
SELECT warehouse_name, query_tag, COUNT(*) AS samples,
       PERCENTILE_CONT(0.50) WITHIN GROUP (ORDER BY total_elapsed_time) / 1000 AS p50_total_sec,
       PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY total_elapsed_time) / 1000 AS p95_total_sec,
       PERCENTILE_CONT(0.99) WITHIN GROUP (ORDER BY total_elapsed_time) / 1000 AS p99_total_sec,
       PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY execution_time) / 1000 AS p95_exec_sec,
       PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY queued_overload_time) / 1000 AS p95_queue_sec,
       PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY compilation_time) / 1000 AS p95_compile_sec
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE start_time >= DATEADD('day', -7, CURRENT_TIMESTAMP())
  AND warehouse_name IS NOT NULL
GROUP BY 1, 2
ORDER BY p95_total_sec DESC;
```

Include zero-wait queries, monitor failure/timeout rates separately, and correlate with application SLOs. Percentiles without adequate sample sizes are weak evidence.

## 85.17 Slow Query Review

Identify:

``` text
Top slow queries
High execution queries
High compilation queries
High queue queries
Blocked queries
Frequently executed expensive queries
```

## 85.18 Query Profile Review

For critical or expensive queries review:

``` text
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

``` text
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

``` text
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

## 85.22 Shared Warehouse Risk

Flag architecture such as:

``` text
                SHARED_PROD_WH
                      |
       +--------------+--------------+
       |              |              |
       v              v              v
      API            ETL             BI
```

when workloads have different SLAs or create measurable contention.

## 85.23 Multi-Cluster Review

For concurrency-heavy workloads review:

``` text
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

``` text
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

Include dropped objects still accruing retention costs; some catalog names can be NULL. Capture periodic snapshots or use storage history to establish growth. Storage metrics are delayed and do not independently establish invoice amounts. Data retention is a business/data-owner and compliance decision; platform teams implement and verify it.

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

``` text
Rows
Logical size
Growth rate
Retention
Query frequency
Downstream consumers
```

## 85.34 Ingestion Inventory

Document every ingestion path.

``` text
COPY INTO
Snowpipe
Snowpipe Streaming
Connectors
External ETL
Custom applications
```

## 85.35 Ingestion Ownership

Each production ingestion pipeline should have:

``` text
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

``` text
CSV
JSON
Parquet
Avro
ORC
```

Avoid hidden assumptions in ingestion jobs.

## 85.38 COPY Review

Review error handling, validation, duplicate protection, replay
behavior, file sizing, and load history.

Read-only recent load evidence for a known target, using the current authorized database context:

```sql
-- Replace with the approved fully qualified target name.
-- SELECT file_name, last_load_time, status, row_count,
--        row_parsed, error_count
-- FROM TABLE(INFORMATION_SCHEMA.COPY_HISTORY(
--     TABLE_NAME => 'DAP.L1.EMPI',
--     START_TIME => DATEADD('hour', -24, CURRENT_TIMESTAMP())
-- ))
-- ORDER BY last_load_time DESC;
```

This table function covers recent COPY INTO and Snowpipe file load history (up to 14 days), subject to visibility and history limitations on object recreation or truncate. It is not complete Snowpipe Streaming telemetry. Investigate missing or partial loads and reconcile source arrivals; do not replay or use FORCE during a health check.

## 85.39 Snowpipe Review

For Snowpipe validate pipe definition, pipe status, notification path,
storage integration, load history, failure handling, and monitoring.

For file-based Snowpipe, inspect current status under the pipe owner or authorized MONITOR role:

```sql
-- SELECT SYSTEM$PIPE_STATUS('DAP.L1.EMPI_PIPE');
```

Replace the example with the actual fully qualified pipe name. Check JSON execution state, pending files, notification/error evidence and recent successful load history as appropriate to the pipe configuration. A running pipe does not prove fresh data; reconcile source files and target freshness. For Snowpipe Streaming use the corresponding channel/ingestion telemetry rather than assuming a file queue.

## 85.40 Pipeline Freshness

Every critical dataset should have a freshness expectation.

Example:

``` text
DAP.L1.EMPI
Expected freshness: < 5 minutes
```

Use a pipeline control table, source watermark or approved freshness metric, not an unrestricted full scan of a patient table. Distinguish no expected arrivals from stalled ingestion; track event-time lag and processed watermark against actual source and SLA. Missing history, empty input or unknown watermark is not automatic PASS.

## 85.41 Transformation Review

Document dependencies:

``` text
L1
 |
 v
L2
 |
 v
L3
 |
 v
Consumer
```

Do not stop investigation at ingestion when downstream transformations
may be stale.

## 85.42 Task Review

``` sql
SHOW TASKS;
```

Review state, schedule, dependencies, failures, owner, and
warehouse/serverless configuration.

SHOW TASKS shows configured state, not proof of successful execution. Review recent execution outcomes:

```sql
SELECT database_name, schema_name, name, state, scheduled_time,
       completed_time, query_id, error_code
FROM TABLE(INFORMATION_SCHEMA.TASK_HISTORY(
    SCHEDULED_TIME_RANGE_START => DATEADD('hour', -24, CURRENT_TIMESTAMP()),
    SCHEDULED_TIME_RANGE_END => CURRENT_TIMESTAMP(),
    RESULT_LIMIT => 1000
))
ORDER BY scheduled_time DESC;
```

Review failures, skipped and canceled runs as well as successful runs. Scope by task/database/schema when busy, because result limits can hide evidence; task schedules and triggered tasks require different expectations. Do not expose error messages containing sensitive data.

## 85.43 Stream Review

For stream-based pipelines validate consumer, consumption frequency,
failure behavior, recovery process, and staleness risk.

Use SHOW STREAMS in an authorized schema and review STALE and STALE_AFTER alongside the consumer's last successful commit. STALE_AFTER is an estimate, not a recovery guarantee. Do not consume, recreate or advance a stream just to check its health; an offset advances on committed consuming DML. Test recovery separately.

## 85.44 Dynamic Table Review

Where dynamic tables are used, verify target lag, refresh behavior,
dependencies, failures, cost, and freshness against the workload
requirement.

Distinguish configured target lag from observed freshness; refresh cadence, state and source lag can differ. Inspect recent refresh history:

```sql
-- Replace the prefix with the approved database/schema.
-- SELECT name, state, data_timestamp, refresh_start_time,
--        refresh_end_time, query_id
-- FROM TABLE(INFORMATION_SCHEMA.DYNAMIC_TABLE_REFRESH_HISTORY(
--     NAME_PREFIX => 'DAP.L2'
-- ))
-- ORDER BY data_timestamp DESC
-- LIMIT 50;
```

Check last successful data timestamp and upstream dependencies, not merely the last attempt. DOWNSTREAM scheduling has different lag semantics; evaluate against the consuming dataset's actual SLA.

## 85.45 Data Quality

Production readiness requires data validation.

Check:

``` text
Row counts
Null rates
Duplicates
Schema
Business rules
Freshness
Reconciliation
```

Agree rules, tolerances and ownership with Data Engineering and business/data owners, then record aggregate results without PHI. Standard table primary and unique key constraints are generally informational rather than enforced, so explicit duplicate checks and source-to-target reconciliation remain necessary. Assess the pipeline's handling of quality failures and quarantine/replay.

## 85.46 Source-to-Target Reconciliation

For critical pipelines:

``` text
Source count
      |
      v
L1 count
      |
      v
L2 count
      |
      v
Consumer count
```

Understand expected transformations before interpreting differences.

## 85.47 Schema Drift

Verify detection for:

``` text
New columns
Removed columns
Type changes
JSON structure changes
Required-field changes
```

## 85.48 Authentication Review

Inventory authentication methods:

``` text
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

``` text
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

## 85.54 RBAC Review

Start with:

``` sql
SHOW ROLES;
SHOW USERS;
```

Then review role hierarchy and grants.

Inventory role/user visibility with the approved Security/IAM role, then inspect scoped grants (replace example names):

```sql
-- SHOW GRANTS TO ROLE PATIENT360_APP_ROLE;
-- SHOW GRANTS OF ROLE PATIENT360_APP_ROLE;
-- SHOW FUTURE GRANTS IN SCHEMA DAP.L2;
```

Review direct and inherited grants, active secondary roles, PUBLIC privileges, service-user assignments and grant/ownership authority. Confirm actual intended access with approved positive and negative tests in a safe environment. SHOW results are visibility-dependent; missing rows are not proof absence.

## 85.55 Least Privilege

Users and services should have only required privileges.

Avoid:

``` text
ACCOUNTADMIN for applications
SECURITYADMIN for ETL
Broad ownership for convenience
```

## 85.56 Privilege Chain

For table access validate:

``` text
Warehouse USAGE
Database USAGE
Schema USAGE
Object privilege
```

## 85.57 Future Grants

Verify future grants where automatic access to new objects is required.

A common readiness failure is:

``` text
Existing tables work
New table deployed
Application loses access
```

For the same object type, schema-level future grants override database-level future grants in that schema. Existing objects are not automatically covered by new future grants. Validate both existing and future object access against the approved model.

## 85.58 Managed Access

Where managed access schemas are used, ensure teams understand the
grant-management model.

Managed access schemas centralize object grant decisions with the schema owner or a role with MANAGE GRANTS, rather than the individual object owner. Validate the actual grant authority and do not alter access during review.

## 85.59 Ownership

Review object ownership.

Avoid orphaned or personal ownership for critical production objects.

## 85.60 Network Review

Review where applicable:

``` text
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

``` text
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

``` text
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

``` text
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

``` text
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

``` text
Last successful load
Rows loaded
Files loaded
Failures
Lag
Freshness
Retry count
```

## 85.66 Security Monitoring

Monitor failed logins, unexpected access, privilege changes, role
changes, and authentication changes according to organizational
requirements.

Use historical login results for trend evidence:

```sql
SELECT DATE_TRUNC('hour', event_timestamp) AS hour_start,
       user_name, COUNT(*) AS login_attempts,
       COUNT_IF(is_success = 'NO') AS failed_attempts
FROM SNOWFLAKE.ACCOUNT_USAGE.LOGIN_HISTORY
WHERE event_timestamp >= DATEADD('day', -1, CURRENT_TIMESTAMP())
GROUP BY 1, 2
ORDER BY hour_start DESC, failed_attempts DESC;
```

LOGIN_HISTORY may lag up to two hours. For current incidents use recent authorized login history and identity-provider/application signals. Restrict user/network evidence. Review security audit history and access history where supported by edition and privileges; never export credentials, sensitive SQL or patient identifiers.

## 85.67 Cost Monitoring

Monitor:

``` text
Credits/day
Credits/warehouse
Credits/workload
Storage growth
Cloud services usage
Budget variance
```

Use billed credits and warehouse metering separately. Example daily cost evidence:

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

## 85.72 Time Travel Readiness

Verify critical recovery scenarios have documented Time Travel
procedures.

Example:

``` text
Accidental DELETE
Accidental UPDATE
Accidental table DROP
```

For a nonproduction exercise, create a uniquely named native permanent sandbox table with supported nonzero retention, seed synthetic rows, record a statement ID before a committed change, and inspect historical rows using SELECT ... BEFORE (STATEMENT => '<actual_query_id>') or a timestamp within retention. Validate a separate recovery clone and compare expected rows/keys before considering restoration. Test UNDROP only on a lab-owned table with an available retention window and no naming collision. Never restore over the original production object or DROP an existing object as a routine check.

## 85.73 Recovery Testing

A recovery procedure that has never been tested is not sufficient
production evidence.

Test recovery safely in nonproduction or controlled scenarios.

Record measured restoration time, recovered watermark, reconciliation counts and validation of permissions/downstream dependencies. Obtain independent sign-off. The test must cover the documented RPO/RTO and distinguish logical corruption recovery from region/account outage. Use a separate approved change for production recovery.

## 85.74 Recovery Objectives

Document RTO and RPO for critical workloads.

## 85.75 DR Architecture

For workloads requiring disaster recovery, document:

``` text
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

``` text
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

## 85.79 RTO Validation

Measure actual detection, decision, failover, application cutover, and
validation time.

Compare with RTO.

## 85.80 RPO Validation

Measure replication lag and validate whether the observed recovery point
meets business requirements.

RPO is maximum acceptable data loss measured in time. Check the latest validated durable recovery point on the secondary versus failure time; a scheduled refresh interval alone is not the actual RPO. Include replication failures, source availability and replay of external ingestion events.

## 85.81 Automation Review

Inventory automation:

``` text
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

``` text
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

``` text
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

``` text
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

``` text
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

``` text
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

## 85.93 Ownership Matrix

  Component              Owner              Backup Owner
  ---------------------- ------------------ -------------------
  Patient360 warehouse   Platform           Patient360
  EMPI pipeline          Data Engineering   Platform
  SSO                    IAM                Security
  Snowpipe               Data Engineering   Platform
  DR                     Platform           Cloud Engineering

## 85.94 Escalation Matrix

Document escalation for Snowflake, application, data engineering, cloud,
network, security, IAM, and vendor support.

## 85.95 Readiness Evidence

Do not mark:

``` text
Monitoring: Complete
```

without evidence.

Better:

``` text
Monitoring: PASS
Evidence: Dashboard + alert test completed 2026-10-01
Owner: Platform SRE
```

Every check should identify scope, time window, expected result, observed result, data source/freshness, evidence reference, owner and reviewer. Example dates here are illustrative only. An unavailable or unexecuted required test must not be marked PASS.

## 85.96 Readiness Status

Use:

``` text
PASS
PASS WITH RISK
FAIL
NOT APPLICABLE
```

Status semantics: PASS = objective evidence satisfies requirement; PASS WITH RISK = defined nonblocking exception approved by the required authority with expiry; FAIL = required acceptance criterion not met; NOT APPLICABLE = documented and approved exclusion. Add NOT VERIFIED/PENDING for missing evidence or testing. Any mandatory unverified check blocks launch until satisfied or formally reclassified by authorized governance; it is not PASS.

## 85.97 Risk Severity

Example:

``` text
Critical
High
Medium
Low
```

based on customer impact, likelihood, recovery difficulty, security
impact, and data risk.

## 85.98 Readiness Register

  Domain        Check                Status           Risk     Owner      Due Date
  ------------- -------------------- ---------------- -------- ---------- ----------
  Performance   P95 baseline         PASS             Low      SRE        Complete
  DR            Failover test        FAIL             High     Platform   TBD
  Security      Key rotation         PASS             Low      IAM        Complete
  Monitoring    Pipeline freshness   PASS WITH RISK   Medium   DE         TBD

## 85.99 Production Blockers

Examples that may justify blocking production launch:

``` text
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

Mandatory regulatory, security, data integrity, recovery and contractual requirements cannot be waived by a tutorial or by unilateral SRE sign-off. Treat mandatory untested DR or recovery as FAIL/NOT VERIFIED with launch blocked, unless the governing requirements are formally revised through the appropriate authority. Escalate critical gaps, specify the remediation and retest.

## 85.100 Exceptions

If a known risk is accepted, document:

``` text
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

## 85.101 Patient360 Readiness Example

Architecture:

``` text
Application
    |
    v
PATIENT360_APP_PROD_WH
    |
    v
DAP.L2.EMPI
```

Review finds:

``` text
P95 latency: PASS
Queueing: PASS
Warehouse isolation: PASS
Query tagging: PASS
Monitoring: PASS
Key rotation: PASS
Recovery: PASS
DR test: FAIL
```

Overall, if DR testing is required:

``` text
FAIL — PRODUCTION LAUNCH BLOCKED
```

Complete and pass the required DR exercise before release. If DR is genuinely outside the approved scope, document that decision through the business, Security/Compliance and platform authorities; then reassess the remaining criteria. A missing mandatory test is not a nonblocking exception.

## 85.102 EMPI Pipeline Readiness Example

``` text
Source
  |
  v
S3
  |
  v
Snowpipe
  |
  v
DAP.L1.EMPI
  |
  v
Transformation
  |
  v
DAP.L2.EMPI
```

Validate source arrival, stage visibility, pipe status, load history, L1
freshness, L2 freshness, data quality, retry, replay, monitoring, and
ownership.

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

This is a rapid check, not a complete readiness certification.

This is triage with read-only checks, not a guarantee that all sixteen checks can finish in 30 minutes. Review official Snowflake regional service status (https://status.snowflake.com/), then use recent telemetry for active symptoms and delayed historical views for follow-up. Record unknown/unauthorized checks explicitly and assign owners.

## 85.104 Deep Health Check

A deep review should cover:

``` text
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
30. Test recovery.
31. Review DR.
32. Test DR where required.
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

Release gate: business/service owner confirms SLA and criticality; Data Engineering and data owner confirm reconciliation and freshness; DBRE/SRE confirms operational evidence and recovery/capacity; Security/IAM/Compliance confirms applicable controls; FinOps validates budget; change authority approves launch. A required check that is FAIL or NOT VERIFIED blocks launch. Record evidence and approved nonblocking exceptions; no self-certification by a single engineer.

## 85.106 Health Check Report Template

``` text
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

``` text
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

-   [ ] Account verified
-   [ ] Region verified
-   [ ] Environment verified
-   [ ] Business services documented
-   [ ] SLA/SLO documented
-   [ ] RTO documented
-   [ ] RPO documented

### Architecture

-   [ ] Architecture documented
-   [ ] Data flow documented
-   [ ] Dependencies documented
-   [ ] Workloads inventoried
-   [ ] Owners identified

### Warehouses

-   [ ] Warehouses inventoried
-   [ ] Purpose documented
-   [ ] Owner documented
-   [ ] Size reviewed
-   [ ] Auto-suspend reviewed
-   [ ] Auto-resume reviewed
-   [ ] Multi-cluster configuration reviewed
-   [ ] Resource monitors reviewed

### Performance

-   [ ] P50 baseline
-   [ ] P95 baseline
-   [ ] P99 baseline
-   [ ] Slow queries reviewed
-   [ ] Compilation reviewed
-   [ ] Execution reviewed
-   [ ] Queueing reviewed
-   [ ] Blocking reviewed
-   [ ] Query profiles reviewed

### Capacity

-   [ ] Peak concurrency measured
-   [ ] Workload isolation reviewed
-   [ ] Growth forecast created
-   [ ] Headroom defined
-   [ ] Connection pools reviewed
-   [ ] Retry behavior reviewed

### Data

-   [ ] Storage growth reviewed
-   [ ] Retention reviewed
-   [ ] Clones reviewed
-   [ ] Temporary objects reviewed
-   [ ] Data-quality checks implemented
-   [ ] Schema drift handled

### Ingestion

-   [ ] Pipelines inventoried
-   [ ] Pipeline owners documented
-   [ ] Snowpipe monitored
-   [ ] Load failures monitored
-   [ ] Freshness monitored
-   [ ] Replay documented
-   [ ] Retry documented

### Security

-   [ ] Authentication methods reviewed
-   [ ] Service accounts inventoried
-   [ ] Shared accounts reviewed
-   [ ] Key rotation documented
-   [ ] OAuth reviewed
-   [ ] SSO reviewed
-   [ ] Network controls reviewed

### RBAC

-   [ ] Roles reviewed
-   [ ] Least privilege validated
-   [ ] Role hierarchy documented
-   [ ] Ownership reviewed
-   [ ] Future grants reviewed
-   [ ] Managed access reviewed

### Monitoring

-   [ ] Query monitoring
-   [ ] Warehouse monitoring
-   [ ] Pipeline monitoring
-   [ ] Authentication monitoring
-   [ ] Cost monitoring
-   [ ] Application monitoring
-   [ ] Alerts tested

### Recovery

-   [ ] Time Travel procedures documented
-   [ ] Recovery tested
-   [ ] DELETE recovery tested
-   [ ] DROP recovery tested
-   [ ] Recovery owner documented

### DR

-   [ ] DR architecture documented
-   [ ] Replication reviewed
-   [ ] Failover documented
-   [ ] Failback documented
-   [ ] DR test completed
-   [ ] RTO validated
-   [ ] RPO validated

### Operations

-   [ ] IaC reviewed
-   [ ] Drift detection reviewed
-   [ ] CI/CD reviewed
-   [ ] Change process documented
-   [ ] Rollback documented
-   [ ] Incident runbooks available
-   [ ] Break-glass documented
-   [ ] Escalation documented

### Governance

-   [ ] Risks documented
-   [ ] Owners assigned
-   [ ] Due dates assigned
-   [ ] Exceptions approved
-   [ ] Follow-up review scheduled

## 85.109 Readiness Decision Tree

``` text
START READINESS REVIEW
          |
          v
BUSINESS REQUIREMENTS DEFINED?
          |
      +---+---+
      |       |
     No      Yes
      |       |
      v       v
   DEFINE   ARCHITECTURE
   SLA/RTO      |
   /RPO         v
            PERFORMANCE
                |
                v
            CAPACITY
                |
                v
             DATA
                |
                v
            SECURITY
                |
                v
              RBAC
                |
                v
           MONITORING
                |
                v
              COST
                |
                v
            RECOVERY
                |
                v
               DR
                |
                v
          OPERATIONS
                |
                v
        MANDATORY FAILURE OR UNKNOWN?
             /     \
           Yes      No
            |        |
            v        v
          FAIL    RISKS?
                   /   \
                 Yes    No
                  |      |
                  v      v
             PASS WITH  PASS
                RISK
```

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

**Chapter 85 --- Documentation validation complete; live SQL, recovery and DR testing pending. This is not a certification of any production environment.**

### Official references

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

