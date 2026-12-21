# Chapter 83 — Snowflake Metadata & Cloud Services Performance

## 83.1 Overview

A dashboard slows down after a release. Did the generated SQL take longer to compile, did the warehouse queue the request, or did the client spend time discovering schemas before submitting the query? Capture a request trace and its query IDs before choosing a mitigation.

Start with 83.5 for live triage. Use 83.22 to investigate repeated metadata calls, 83.38 to compare query families and 83.49 to reconcile daily credits.

## 83.2 Snowflake architecture

| Layer | Responsibilities | Evidence to collect |
| --- | --- | --- |
| Client and identity provider | Connection pooling, authentication flow and result consumption | Request spans, connection timing and login events |
| Cloud services | Authentication, access checks, metadata management, optimization and coordination | Compilation time, statement patterns and service health |
| Virtual warehouse | Compute for query execution | Queue timings, execution time and query profile |
| Storage | Persisted table data | Scan volume and partition pruning in the profile |

Cloud services coordinates work across layers. A SHOW command can run without an active warehouse. Querying Information Schema views needs a warehouse. A reusable persisted result may avoid re-execution. Customers can resize a conventional virtual warehouse but cannot directly resize cloud services.

## 83.3 Read the timing breakdown

A statement takes 30 seconds, including 27 seconds of compilation, two seconds of execution and no overload wait. Compilation accounts for 90% of elapsed time. Compare its query shape and dependencies with a healthy run. Leave the remaining second unattributed until there is evidence for it.

## 83.4 Query lifecycle

Authentication usually happens when a session opens. For a submitted statement, Snowflake resolves object references and access, compiles the plan and, when needed, schedules execution on compute. The client then retrieves results. Persisted result reuse and metadata-only commands can follow shorter paths.

These steps are a guide for investigation. Reported timing fields may leave part of elapsed time unexplained. DNS, TLS negotiation and application fetch time are outside COMPILATION_TIME.

## 83.5 Start With Query History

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
    START_TIME,
    END_TIME
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE START_TIME >= DATEADD('hour', -2, CURRENT_TIMESTAMP())
ORDER BY START_TIME DESC;
```

The timing fields are milliseconds. ACCOUNT_USAGE.QUERY_HISTORY can be delayed by up to 45 minutes; for active incidents use authorized Snowsight Query History or recent Information Schema query-history functions:

```sql
SELECT query_id, session_id, query_type, is_client_generated_statement,
       warehouse_name, execution_status,
       start_time, total_elapsed_time, compilation_time, execution_time,
       queued_overload_time, queued_provisioning_time, queued_repair_time,
       transaction_blocked_time
FROM TABLE(INFORMATION_SCHEMA.QUERY_HISTORY(
    END_TIME_RANGE_START => DATEADD('minute', -30, CURRENT_TIMESTAMP()),
    RESULT_LIMIT => 10000,
    INCLUDE_CLIENT_GENERATED_STATEMENT => TRUE
))
ORDER BY start_time DESC;
```

Use an authorized database context and monitoring role. The function excludes client-generated statements by default. Include them to investigate driver activity. The flag alone does not identify a metadata request. Account Usage includes both kinds of statements. Omit END_TIME_RANGE_END to include ongoing work. Timings can change until completion. The result limit applies before outer filters, so a full 10,000 rows may indicate incomplete coverage. Use warehouse/user-specific functions or narrower windows on busy accounts. Some short hybrid-table queries are not recorded individually; use appropriate aggregate telemetry. See Chapter 82 for warehouse queue diagnosis.

## 83.6 Compilation Time

A useful signal is:

```text
COMPILATION_TIME
```

Compilation includes work performed before normal warehouse execution.

COMPILATION_TIME is a duration, not a direct cloud-services CPU metric, an authentication measurement or a breakdown of individual optimizer steps. High compilation time is a diagnostic signal; inspect workload changes and scope before attributing the delay to Snowflake platform capacity.

## 83.7 Example

```text
TOTAL_ELAPSED_TIME:      42,000 ms
COMPILATION_TIME:        35,000 ms
EXECUTION_TIME:           5,000 ms
QUEUED_OVERLOAD_TIME:         0 ms
```

The warehouse is not where most of the time is being spent.

## 83.8 Practice interpreting compilation percentage

Divide compilation time by elapsed time in the same units. Use this read-only exercise to see why a percentage alone can mislead.

```sql
WITH samples AS (
    SELECT 'A' AS sample_id, 42000 AS elapsed_ms, 35000 AS compile_ms
    UNION ALL SELECT 'B', 10, 9
    UNION ALL SELECT 'C', 0, 0
    UNION ALL SELECT 'D', 1000, NULL
    UNION ALL SELECT 'E', 2000, 0
)
SELECT sample_id, compile_ms,
       ROUND(100.0 * compile_ms / NULLIF(elapsed_ms, 0), 2) AS compile_pct
FROM samples
ORDER BY sample_id;
```

A spends 83.33% compiling and B spends 90%. A contributes 35 seconds per request, while B contributes nine milliseconds. Check statement frequency before prioritizing either. C has no usable denominator, D lacks a measurement and E has a measured zero.

## 83.9 Compilation Percentage SQL

```sql
SELECT
    QUERY_ID,
    WAREHOUSE_NAME,
    TOTAL_ELAPSED_TIME,
    COMPILATION_TIME,
    EXECUTION_TIME,
    ROUND(
        COMPILATION_TIME * 100.0 /
        NULLIF(TOTAL_ELAPSED_TIME, 0),
        2
    ) AS COMPILATION_PCT
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE START_TIME >= DATEADD('hour', -4, CURRENT_TIMESTAMP())
ORDER BY COMPILATION_PCT DESC NULLS LAST;
```

Use NULLIF to avoid division by zero; report missing times as unknown. A high percentage for a millisecond-scale statement may be harmless. Prioritize absolute delay, affected volume and SLA impact rather than ratio alone.

## 83.10 Find High Compilation Queries

```sql
SELECT
    QUERY_ID,
    USER_NAME,
    ROLE_NAME,
    WAREHOUSE_NAME,
    QUERY_TYPE,
    TOTAL_ELAPSED_TIME / 1000 AS TOTAL_SECONDS,
    COMPILATION_TIME / 1000 AS COMPILATION_SECONDS,
    EXECUTION_TIME / 1000 AS EXECUTION_SECONDS,
    START_TIME
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE START_TIME >= DATEADD('hour', -4, CURRENT_TIMESTAMP())
  AND COMPILATION_TIME > 0
ORDER BY COMPILATION_TIME DESC NULLS LAST;
```

## 83.11 Compilation Is Not Automatically a Platform Incident

High compilation time for one query can result from query complexity.

Ask:

```text
One query?
One workload?
Many unrelated queries?
One account?
One time window?
```

## 83.12 Complex SQL

Compilation can become more expensive with highly complex SQL.

Examples:

```text
Many joins
Deeply nested subqueries
Large UNION trees
Complex views
Nested views
Large generated SQL
Many expressions
Large numbers of referenced objects
```

## 83.13 Generated SQL

A BI tool may generate a separate join and repeated predicates for every selected dimension. Compare the number of joins, expressions and referenced objects before and after a release. Reproduce with a sanitized template and change one generator option at a time.

## 83.14 View expansion

A short SELECT against a reporting view can depend on several nested views and many base tables. Trace the dependency chain under an authorized role. Check when each definition changed and whether the same expensive branch appears repeatedly. Verify row counts, key uniqueness and security policies before accepting a rewrite.

## 83.15 Avoid Excessive View Nesting

Views are useful abstractions, but uncontrolled layering can make SQL
difficult to compile, understand, troubleshoot, optimize, and govern.

## 83.16 Metadata Operations

Metadata-heavy operations may include:

```text
SHOW commands
DESCRIBE commands
Information Schema queries
Account Usage queries
Object discovery
Catalog crawling
Schema introspection
```

These should not automatically be treated as warehouse execution
problems.

SHOW and DESCRIBE generally retrieve metadata without a running warehouse. SELECT statements against Information Schema and Account Usage views require a warehouse. They can create both compilation/cloud-services work and compute consumption; assess the timing evidence for each workload rather than labeling all metadata queries as cloud-services-only.

## 83.17 Metadata Crawlers

Common sources:

```text
BI tools
ETL tools
Data catalogs
Governance platforms
ORMs
Monitoring agents
Custom inventory scripts
```

Some repeatedly scan Snowflake metadata.

## 83.18 Metadata bursts

If 100 new workers each open five sessions and issue 12 discovery statements per session, startup alone produces 6,000 statements. Compare requests per new session with the baseline. A rising session count and a rising number of discovery calls per session suggest different remedies.

## 83.19 Application startup

Trace a cold connection and a reused connection separately. A client may enumerate databases, schemas and tables before describing selected columns. Count calls per connection and per request. Repeated discovery on a warm connection warrants checking driver settings and application code.

## 83.20 Connection Pooling Helps

Instead of repeatedly creating connections and rediscovering metadata,
use appropriate connection pooling and application-side caching where
safe.

Cache only metadata appropriate for the identity and role, with bounded freshness and invalidation on schema/privilege changes. Do not cache authorization decisions across roles. Reusing sessions requires safe transaction and session-state reset; avoid sharing one active transaction across concurrent workers.

## 83.21 ORM Behavior

Some frameworks automatically inspect tables, columns, types,
constraints, and schemas during startup or request handling.

Understand what your client libraries actually execute.

## 83.22 Identify metadata activity

Start with an exact, owner-approved tag. Then classify possible untagged activity using statement type and text. Replace the example tag with the one used by your catalog. This historical report avoids displaying raw SQL and arbitrary tag values.

```sql
WITH candidates AS (
    SELECT DATE_TRUNC('hour', start_time) AS hour_start,
           session_id, is_client_generated_statement, compilation_time,
           CASE
             WHEN query_tag = 'env=lab;service=metadata-catalog;operation=inventory'
               THEN 'tagged inventory'
             WHEN query_type IN ('SHOW', 'DESCRIBE')
               OR query_text ILIKE 'SHOW %' OR query_text ILIKE 'DESC %'
               OR query_text ILIKE 'DESCRIBE %' THEN 'discovery candidate'
             WHEN query_text ILIKE '%INFORMATION_SCHEMA%'
               OR query_text ILIKE '%ACCOUNT_USAGE%' THEN 'view candidate'
           END AS activity
    FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
    WHERE start_time >= DATEADD('hour', -25, DATE_TRUNC('hour', CURRENT_TIMESTAMP()))
      AND start_time < DATEADD('hour', -1, DATE_TRUNC('hour', CURRENT_TIMESTAMP()))
)
SELECT hour_start, activity, is_client_generated_statement,
       COUNT(*) AS statements_seen, COUNT(DISTINCT session_id) AS sessions_seen,
       COUNT(compilation_time) AS measured_statements,
       SUM(compilation_time) / 1000.0 AS compilation_seconds
FROM candidates
WHERE activity IS NOT NULL
GROUP BY hour_start, activity, is_client_generated_statement
ORDER BY hour_start DESC, statements_seen DESC;
```

The first matching rule assigns each statement to one group. An inventory tag describes intent and can include setup statements. Text matches can include comments, monitoring queries or this report itself. Leading whitespace and alternative syntax can hide discovery calls. Confirm a sample of query IDs with the owner. If SQL inspection is restricted, remove the text conditions and use authorized tags and types only.

## 83.23 Query-Type Analysis

Sections 83.23–83.25 use a one-hour period ending one hour ago to allow for delayed ingestion. For an ongoing incident use 83.5.

```sql
SELECT
    QUERY_TYPE,
    COUNT(*) AS QUERY_COUNT,
    SUM(TOTAL_ELAPSED_TIME) / 1000 AS TOTAL_SECONDS
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE START_TIME >= DATEADD('hour', -2, CURRENT_TIMESTAMP())
  AND START_TIME < DATEADD('hour', -1, CURRENT_TIMESTAMP())
GROUP BY QUERY_TYPE
ORDER BY QUERY_COUNT DESC;
```

## 83.24 User-Level Analysis

```sql
SELECT
    USER_NAME,
    COUNT(*) AS QUERY_COUNT,
    SUM(COMPILATION_TIME) / 1000 AS COMPILATION_SECONDS
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE START_TIME >= DATEADD('hour', -2, CURRENT_TIMESTAMP())
  AND START_TIME < DATEADD('hour', -1, CURRENT_TIMESTAMP())
GROUP BY USER_NAME
ORDER BY COMPILATION_SECONDS DESC NULLS LAST;
```

Summed per-query compilation seconds describe workload-wide duration accumulated across concurrent statements; they are not wall-clock seconds, cloud-services CPU seconds or credits.

## 83.25 Role-Level Analysis

```sql
SELECT
    ROLE_NAME,
    COUNT(*) AS QUERY_COUNT,
    SUM(COMPILATION_TIME) / 1000 AS COMPILATION_SECONDS
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE START_TIME >= DATEADD('hour', -2, CURRENT_TIMESTAMP())
  AND START_TIME < DATEADD('hour', -1, CURRENT_TIMESTAMP())
GROUP BY ROLE_NAME
ORDER BY COMPILATION_SECONDS DESC NULLS LAST;
```

## 83.26 Workload Attribution

Use user, role, application, query tag, client, and query type to
identify who is generating metadata-heavy activity.

For historical connection activity, use SESSIONS (not query count) and examine the client distribution:

```sql
SELECT user_name, client_application_id, client_application_version,
       COUNT(*) AS new_sessions
FROM SNOWFLAKE.ACCOUNT_USAGE.SESSIONS
WHERE created_on >= DATEADD('day', -1, CURRENT_TIMESTAMP())
GROUP BY 1, 2, 3
ORDER BY new_sessions DESC;
```

Correlate query history SESSION_ID to session metadata where available. SESSIONS may lag up to three hours and does not include SQL API transient sessions; this measures session creation, not currently connected users or concurrent calls. Combine it with client pool metrics and login telemetry.

## 83.27 Query tags

In a fresh disposable sandbox session, inspect the inherited tag and label a single scoped discovery request. Replace LAB_DB and LAB_SCHEMA with authorized identifiers. Run only after checking the scope.

```sql
SHOW PARAMETERS LIKE 'QUERY_TAG' IN SESSION;
ALTER SESSION SET QUERY_TAG = 'env=lab;service=metadata-catalog;operation=inventory';
SHOW TABLES IN SCHEMA LAB_DB.LAB_SCHEMA LIMIT 20;
ALTER SESSION UNSET QUERY_TAG;
```

Close the disposable session on any error. In a pooled session, restore any prior explicit tag before returning the connection. Use stable workload labels and keep personal data, credentials and request payloads out of tags.

## 83.28 Metadata Inventory Jobs

Do not run full-account metadata scans unnecessarily frequently.

```text
Every minute:
Scan every database
Scan every schema
Scan every table
Scan every column
```

This may provide little operational value while creating avoidable
overhead.

## 83.29 Incremental Metadata Collection

Where supported by the use case, prefer incremental discovery, cached
metadata, scoped discovery, and reasonable refresh intervals over
repeated full-account scans.

Incremental discovery must reconcile deletions, renamed objects and changed privileges as well as additions. Schedule periodic full reconciliation at a safe cadence, not uncontrolled polling. A cache must not expose objects to identities that lack current access.

## 83.30 Information Schema

Information Schema is useful for metadata inspection.

Broad, repeated queries across large object inventories should be
designed carefully.

Information Schema is database-scoped and role-filtered; broad requests may fail if filters are not selective enough. Use an approved monitoring warehouse and authorized sandbox database:

```sql
-- Replace LAB_DB and LAB_SCHEMA with your approved scope.
-- SELECT table_catalog, table_schema, table_name, table_type
-- FROM LAB_DB.INFORMATION_SCHEMA.TABLES
-- WHERE table_catalog = 'LAB_DB' AND table_schema = 'LAB_SCHEMA';
```

Use exact identifier case where appropriate. Do not infer an object is absent just because the monitoring role cannot see it. Unlike SHOW, a SELECT against these views needs a warehouse.

## 83.31 Account Usage

Account Usage provides historical operational data useful for query
analysis, login analysis, cost, warehouses, access, tasks, pipes, and
loads.

Remember that historical views may have documented latency. Do not
assume every Account Usage view is real-time.

Account Usage generally provides broader historical coverage and includes some dropped objects, but its views have different freshness and privileges. QUERY_HISTORY can lag 45 minutes, SESSIONS up to three hours and LOGIN_HISTORY up to two hours. Use scoped metadata interfaces for immediate verification rather than waiting for historical population.

## 83.32 Choose an incident data source

| Question | First source | Limitation |
| --- | --- | --- |
| What just ran, including driver statements? | Recent query history in 83.5 | Role visibility and result limits |
| Can this role see a particular object? | Scoped SHOW or Information Schema | A different role can see a different inventory |
| Did connection creation increase? | Application pool and driver metrics | Confirm later with SESSIONS |
| Did a deployment change compilation time? | Query history by workload and query family | Check for a new hash and delayed history |
| What credits were billed? | Daily metering | Allow for UTC day boundaries and ingestion delay |

## 83.33 Scope SHOW commands

Start with a known prefix in an authorized lab schema. Replace the identifiers before running.

```sql
SHOW TABLES LIKE 'DEMO%' IN SCHEMA LAB_DB.LAB_SCHEMA LIMIT 20;
```

A limited result is a sample. For larger inventories, use supported pagination or selective Information Schema filters. Avoid repeated account-wide scans and protect sensitive user and role inventories.

## 83.34 Describe a specific object

Use the qualified name returned by discovery. These examples assume approved sandbox objects exist. Run only the relevant command.

```sql
DESC TABLE LAB_DB.LAB_SCHEMA.DEMO_TABLE;
DESC PIPE LAB_DB.LAB_SCHEMA.DEMO_PIPE;
```

Treat column names, defaults and pipe definitions as sensitive metadata. Record only the minimum evidence needed for the incident.

## 83.35 Compilation Baseline

Establish normal compilation time by workload.

```text
Patient360 API
P95 compilation: 150 ms

BI workload
P95 compilation: 800 ms

Complex ETL
P95 compilation: 2 sec
```

A single universal threshold is rarely appropriate.

## 83.36 Compilation Regression

```text
Normal P95 compilation:   200 ms
Incident P95:               8 sec
Execution unchanged
```

This requires a different investigation than warehouse contention.

## 83.37 Compare Query Shape

Ask whether SQL text, number of joins, views, generated SQL size, object
count, or predicates changed.

## 83.38 Compare query families across windows

QUERY_HASH groups canonicalized SQL. QUERY_PARAMETERIZED_HASH also groups certain literal variations. Compare matching hash versions within a stable workload, role, database, schema and warehouse. A hash cannot establish that two plans or results are equivalent.

This example compares two adjacent one-hour windows, leaving the latest hour out for ingestion. Replace the application tag with an approved value. Use fixed UTC boundaries around a known deployment for a reproducible review.

```sql
WITH measured AS (
    SELECT CASE WHEN start_time < DATEADD('hour', -2, CURRENT_TIMESTAMP())
                THEN 'before' ELSE 'after' END AS period_label,
           query_parameterized_hash, query_parameterized_hash_version,
           role_name, database_name, schema_name, warehouse_name,
           compilation_time, execution_time
    FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
    WHERE start_time >= DATEADD('hour', -3, CURRENT_TIMESTAMP())
      AND start_time < DATEADD('hour', -1, CURRENT_TIMESTAMP())
      AND query_tag = 'env=lab;service=patient360;workload=api'
      AND UPPER(execution_status) = 'SUCCESS'
      AND query_parameterized_hash IS NOT NULL
      AND query_parameterized_hash_version IS NOT NULL
      AND compilation_time IS NOT NULL AND execution_time IS NOT NULL
)
SELECT query_parameterized_hash, query_parameterized_hash_version,
       role_name, database_name, schema_name, warehouse_name, period_label,
       COUNT(*) AS samples,
       PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY compilation_time) AS p95_compile_ms,
       PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY execution_time) AS p95_execution_ms
FROM measured
GROUP BY 1, 2, 3, 4, 5, 6, 7
ORDER BY 1, 2, 3, 4, 5, 6, period_label DESC;
```

Check sample sizes and failures separately. A rewrite may produce a new hash, leaving a family in only one window. Match old and new templates through the deployment record and service tag. Missing rows cannot establish a zero latency.

## 83.39 Compare Same Workload

Do not compare a simple SELECT with a large ETL transformation.

Compare equivalent workload patterns.

## 83.40 DDL and Metadata

Frequent object creation and deletion can produce large metadata churn.

Examples:

```text
CREATE TABLE
DROP TABLE
CREATE VIEW
DROP VIEW
CREATE TEMP TABLE
DROP TEMP TABLE
```

## 83.41 Temporary Object Explosion

Some pipelines create very large numbers of temporary/transient working
objects.

```text
JOB_001_TEMP_1
JOB_001_TEMP_2
...
JOB_500_TEMP_20
```

Review whether the object-creation pattern is necessary.

Large temporary-table populations have a documented potential to degrade Information Schema TABLES and COLUMNS queries. Temporary tables persist only in the creating session (and can incur storage charges while present), whereas transient tables persist beyond sessions until dropped. Long-lived pooled sessions therefore require especially careful cleanup.

## 83.42 Object Lifecycle

Production pipelines should clean up temporary working objects when they
are no longer required.

Drop only verified, job-owned objects after their final use, and close unneeded sessions. Avoid blind name-pattern deletion: a temporary table can shadow a permanent table in the same schema and session. Keep lifecycle ownership, fully qualified names, safe recovery and retention requirements explicit.

## 83.43 Schema Explosion

Avoid uncontrolled patterns such as:

```text
One schema per request
One table per event
One table per tiny partition
```

unless there is a strong architectural reason.

## 83.44 Object Count Matters Operationally

Very large numbers of objects can increase operational complexity for
discovery, governance, RBAC, cataloging, deployment, and
troubleshooting.

## 83.45 RBAC Complexity

Highly complex role hierarchies and privilege models can also increase
operational difficulty.

Keep access models intentional and documented.

## 83.46 Access Checks

Cloud services participate in access control.

If the application fails before query execution due to authorization,
increasing warehouse size has no value.

## 83.47 Authentication and session creation

Use client and identity-provider traces for urgent login issues. For retrospective analysis, compare authentication outcomes with the session creation trend in 83.26. This report groups events without exposing identities, IP addresses or raw error messages.

```sql
SELECT DATE_TRUNC('hour', event_timestamp) AS hour_start,
       event_type, is_success, COUNT(*) AS events_seen
FROM SNOWFLAKE.ACCOUNT_USAGE.LOGIN_HISTORY
WHERE event_timestamp >= DATEADD('hour', -27, CURRENT_TIMESTAMP())
  AND event_timestamp < DATEADD('hour', -3, CURRENT_TIMESTAMP())
GROUP BY 1, 2, 3
ORDER BY hour_start DESC, events_seen DESC;
```

Event counts do not measure login duration. A successful login can support many statements. Inspect retries, token refresh, pool churn and network timing separately. Never record credentials, tokens or private keys.

## 83.48 Separate latency from consumption

A slow compilation is a duration measurement. Cloud-services credits are a consumption measurement. A burst of short metadata statements can increase credits while individual requests remain fast. Investigate both dimensions using the same time window.

## 83.49 Reconcile daily cloud-services credits

Snowflake calculates the usual cloud-services adjustment daily in UTC. Eligible warehouse compute contributes to the 10% calculation. Serverless compute does not. For example, 100 eligible warehouse credits and 12 gross cloud-services credits give an adjustment of −10 and 2 net cloud-services credits. With only 6 gross credits the adjustment would be −6, leaving zero.

Use the recorded adjustment for reconciliation. In a dedicated reporting session set to UTC, query the prior 30 completed dates. Daily metering can lag by up to three hours, so recheck the latest day after ingestion.

```sql
SELECT usage_date, service_type,
       credits_used_compute, credits_used_cloud_services,
       credits_adjustment_cloud_services,
       credits_used_cloud_services + credits_adjustment_cloud_services AS net_cs_credits,
       credits_billed
FROM SNOWFLAKE.ACCOUNT_USAGE.METERING_DAILY_HISTORY
WHERE usage_date >= DATEADD('day', -30, CURRENT_DATE())
  AND usage_date < CURRENT_DATE()
ORDER BY usage_date DESC, service_type;
```

The adjustment is signed. Add it once. CREDITS_BILLED already includes it. Keep service types separate and use approved billing records to reconcile currency charges.

For workload investigation, rank gross observed query credits using the same UTC date boundaries. Restrict user-level output to authorized reviewers.

```sql
SELECT query_type, user_name, COUNT(*) AS statement_count,
       COUNT(credits_used_cloud_services) AS measured_statements,
       SUM(credits_used_cloud_services) AS observed_cs_credits
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE start_time >= DATEADD('day', -30, CURRENT_DATE())
  AND start_time < CURRENT_DATE()
GROUP BY query_type, user_name
ORDER BY observed_cs_credits DESC NULLS LAST;
```

Statements here are grouped by start time and may cross midnight. Query history does not capture every cloud-services operation or allocate the daily adjustment to individual statements.

## 83.50 Do Not Optimize Only for Billing

Even where cloud-services usage does not produce a direct incremental
charge under a particular billing threshold/model, inefficient metadata
behavior can still create operational problems.

## 83.51 Service Health

If many unrelated workloads simultaneously show unusual cloud-services
behavior, check Snowflake service health for the account/region.

Do not assume every widespread issue is caused by customer SQL.

Check the [Snowflake service status page](https://status.snowflake.com/) for the relevant cloud/region, and use approved support channels if symptoms persist. Absence of a posted incident does not rule out an account-specific issue. Collect timestamped query IDs and minimal sanitized evidence.

## 83.52 Platform-Wide Pattern

```text
Many warehouses affected
Many unrelated users affected
Compilation increases simultaneously
No common application deployment
No common warehouse
```

This warrants checking broader Snowflake service conditions.

## 83.53 Account-Local Pattern

```text
One application affected
One service identity
One query pattern
One metadata crawler
Recent deployment
```

Investigate the local workload first.

## 83.54 Network vs Cloud Services

Application connection delay can also originate from DNS, proxy,
firewall, TLS, private connectivity, or identity provider dependencies.

Do not label every pre-execution delay as Snowflake cloud-services
degradation.

## 83.55 Measure end-to-end latency

Record request start, connection checkout, authentication if needed, each statement's submission and completion, fetch completion and response delivery. Match query IDs to spans. A single request may issue discovery statements and retries before the main query. For parallel calls, identify the dependency that delayed the response instead of summing overlapping durations.

## 83.56 Application Example

```text
Application request:   20 sec
Snowflake total:        3 sec
```

Direction: application/network/connection/fetch.

## 83.57 Snowflake Example

```text
Application request:   20 sec
Snowflake total:       18 sec
Compilation:           15 sec
Execution:              2 sec
```

Direction: compilation/query complexity/metadata.

## 83.58 Warehouse Example

```text
Application request:   20 sec
Snowflake total:       18 sec
Compilation:            1 sec
Queue:                 14 sec
Execution:              2 sec
```

Direction: warehouse concurrency.

## 83.59 Execution Example

```text
Application request:   20 sec
Snowflake total:       18 sec
Compilation:            1 sec
Queue:                  0 sec
Execution:             16 sec
```

Direction: query execution.

## 83.60 Compilation Incident Runbook

1.  Capture query IDs.
2.  Capture application impact.
3.  Measure total elapsed time.
4.  Measure compilation time.
5.  Measure execution time.
6.  Measure queue time.
7.  Measure transaction blocking.
8.  Compare with baseline.
9.  Identify query pattern.
10. Compare last-known-good SQL.
11. Check recent view/schema changes.
12. Check generated SQL size/complexity.
13. Check metadata activity.
14. Determine scope.
15. Check service health if widespread.
16. Apply minimum safe mitigation.
17. Validate compilation and application latency.

## 83.61 Metadata Storm Runbook

1.  Identify incident window.
2.  Measure query volume.
3.  Group by user.
4.  Group by role.
5.  Group by query type.
6.  Identify SHOW/DESCRIBE/catalog activity.
7.  Identify client/application.
8.  Check connection count.
9.  Check deployment changes.
10. Reduce unnecessary polling.
11. Scope metadata discovery.
12. Add caching where safe.
13. Validate application behavior.
14. Monitor recurrence.

## 83.62 Catalog Tool Runbook

1.  Identify service account.
2.  Identify query tags/client.
3.  Determine scan frequency.
4.  Determine object scope.
5.  Determine query volume.
6.  Compare normal vs incident.
7.  Check recent configuration.
8.  Reduce scan scope/frequency if appropriate.
9.  Validate catalog requirements.
10. Monitor Snowflake impact.

## 83.63 BI Metadata Runbook

Investigate connection count, dashboard users, dataset refresh, schema
discovery, column discovery, startup behavior, and metadata caching.

Coordinate changes with BI owners.

## 83.64 ORM Metadata Runbook

1.  Identify application version.
2.  Identify ORM/driver.
3.  Capture sanitized startup query patterns and IDs.
4.  Identify metadata discovery.
5.  Determine whether discovery occurs per connection/request.
6.  Check connection-pool behavior.
7.  Cache metadata where safe.
8.  Reduce unnecessary discovery.
9.  Validate deployment.
10. Monitor.

## 83.65 Object Churn Runbook

1.  Count object creation/drop activity.
2.  Identify workload owner.
3.  Identify temporary/transient object pattern.
4.  Determine retention/cleanup.
5.  Check failed jobs leaving objects behind.
6.  Review architecture.
7.  Clean up safely.
8.  Prevent unnecessary object creation.
9.  Add lifecycle controls.
10. Monitor growth.

Before dropping objects, verify exact ownership, object type, active dependency and business retention. Obtain approval for persistent objects and confirm recovery options. Do not drop by a broad wildcard or kill sessions blindly.

## 83.66 Incident Evidence

Capture query IDs, compilation/execution/queue/blocked time, query
pattern, query hash where useful, user, role, application, client,
query tag, metadata query volume, object creation/drop activity, recent
deployments, service health, and application latency.

## 83.67 Before Changing Warehouse Size

Ask:

```text
Is execution time high?
Is queue time high?
Is compilation time high?
Is transaction blocking high?
```

If compilation dominates, warehouse resizing is unlikely to be the
primary solution.

## 83.68 Before Blaming Snowflake Platform

Ask:

```text
Is the issue widespread?
Are unrelated workloads affected?
Did a deployment occur?
Did metadata traffic change?
Did SQL complexity change?
Did connection behavior change?
```

## 83.69 Controlled Testing

Reproduce with same SQL, role, application context, environment, and
comparable data.

Avoid changing multiple variables simultaneously.

Use a dedicated nonproduction warehouse, synthetic/non-sensitive data and a cost/time bound. Compare the same query family, role, schema and result-cache conditions; record cache reuse rather than confusing it with compiler improvement. If disabling persisted result reuse for a test, use USE_CACHED_RESULT = FALSE only in the lab session and restore its prior setting afterward. Do not assume this disables warehouse local cache.

## 83.70 Compare Before and After

Capture compilation, execution, queue, application latency, query
volume, and metadata volume before and after mitigation.

## 83.71 Patient360 Scenario

Normal:

```text
Total Snowflake time:     2 sec
Compilation:            150 ms
Execution:              1.5 sec
```

After deployment:

```text
Total Snowflake time:    12 sec
Compilation:             10 sec
Execution:              1.5 sec
Queue:                    0 sec
```

## 83.72 Investigation

The application deployment introduced dynamically generated SQL
containing significantly more nested views and predicates.

## 83.73 Diagnosis

The regression is primarily compilation/query-complexity related.

The warehouse execution baseline remains normal.

Illustrative scenario: this root cause requires confirmation in a real incident by comparable query shapes and a measured before/after test. A deployment correlation alone is not proof.

## 83.74 Evaluate the proposed resize

The proposed change from Medium to 2X-Large targets warehouse execution. In this example execution remained at 1.5 seconds while compilation rose by 9.85 seconds. Reproduce the SQL change first and keep warehouse size fixed for that test.

## 83.75 Better Mitigation

Depending on the application:

```text
Rollback SQL generation change
Simplify generated query
Reduce unnecessary view nesting
Restore previous query pattern
```

Then validate compilation time.

## 83.76 Metadata Crawler Scenario

Normal:

```text
Metadata queries: 500/hour
```

Incident:

```text
Metadata queries: 50,000/hour
```

A new catalog configuration begins full metadata discovery every few
minutes.

## 83.77 Root Cause

Excessive metadata polling caused by a catalog configuration change.

Illustrative root cause: confirm using the service account's query counts, configuration change and controlled reduction in scan frequency, while validating catalog completeness.

## 83.78 Permanent Remediation

```text
Reduce polling frequency
Scope discovery
Use incremental metadata refresh
Add query tags
Monitor metadata query volume
```

## 83.79 Application startup scenario

A rollout grows from five to 50 pods. If the original five remain active and each new pod makes 40 discovery calls, the 45 new pods add 1,800 calls. Compare this estimate with observed statement and session counts. Rolling restarts and retries can increase the total.

## 83.80 Prevention

Use connection pooling, cached schema metadata, scoped discovery,
controlled pod rollout, and startup concurrency limits where
appropriate.

## 83.81 Object Explosion Scenario

A pipeline creates:

```text
10,000 temporary tables/day
```

and failed runs do not clean them up.

Over time this creates significant operational metadata complexity.

Temporary objects are removed when their creating session ends. Accumulation across failed jobs is plausible when those sessions remain open; persistent transient objects require explicit cleanup. Do not infer permanent accumulation from daily creation count.

## 83.82 Remediation

Review whether the design can use reusable staging tables, temporary
objects with controlled lifecycle, fewer objects, and explicit cleanup
while preserving correctness and isolation.

## 83.83 Deployment Review

Before releasing metadata-heavy applications, test startup metadata
calls, connection behavior, schema discovery, query compilation, object
creation, and object cleanup.

## 83.84 Load Testing

Performance testing should include query execution, compilation,
connection startup, metadata discovery, concurrent sessions, and
application autoscaling.

Use a controlled lab load with bounded concurrent sessions, synthetic schema objects and approved credit limits. Compare cold versus pooled startup, scoped versus broad discovery, and equivalent query templates. Observe compilation distributions, query/session counts and application timings, then remove only the lab-owned objects. Do not generate a metadata storm in production.

## 83.85 Monitoring Compilation

Monitor:

```text
P50 compilation
P95 compilation
P99 compilation
```

by critical workload.

Calculate compilation percentiles in milliseconds or seconds consistently. Section 83.38 gives a query-family example; include sample count, separate error rates and group by service tag. Missing or delayed records must not be interpreted as zero compilation.

## 83.86 Monitoring Metadata Volume

Monitor trends for query count, SHOW/DESCRIBE activity, Information
Schema activity, service-account query volume, and object creation/drop
where operationally useful.

## 83.87 Monitor live table inventory

Replace the database and schema names with your authorized scope. This snapshot counts visible base tables and separates transient status. It excludes views, temporary tables and deleted objects.

```sql
SELECT table_catalog, table_schema, is_transient, COUNT(*) AS live_base_tables
FROM SNOWFLAKE.ACCOUNT_USAGE.TABLES
WHERE table_catalog = 'LAB_DB'
  AND table_schema = 'LAB_SCHEMA'
  AND table_type = 'BASE TABLE'
  AND deleted IS NULL
GROUP BY table_catalog, table_schema, is_transient;
```

Compare timestamped snapshots under the same role and scope. Investigate visibility changes and ingestion lag before concluding objects were dropped. Track creation and deletion rates independently. A job can create and drop thousands of tables between snapshots without changing the final inventory.

## 83.88 Monitoring Application Startup

For large Kubernetes/application environments, correlate pod count,
connection count, metadata query volume, compilation, and application
latency.

## 83.89 Alerting

Example:

```text
Patient360 P95 compilation time exceeds
the established baseline threshold for
10 minutes.
```

Another:

```text
Metadata service account query volume
increases 10x above baseline.
```

Thresholds should be workload-specific.

Use application metrics and recent query telemetry for ten-minute alert objectives, not delayed ACCOUNT_USAGE alone. Set minimum sample/volume criteria, use workload-specific baselines and confirm whether an increase affects SLA before paging.

## 83.90 Avoid Static Universal Thresholds

A complex ETL query may legitimately require more compilation time than
an API lookup.

Use baselines.

## 83.91 Capacity Planning

Cloud-services/metadata performance planning includes more than
warehouse size.

Consider:

```text
Object count
Connection count
Query volume
Compilation complexity
Metadata crawlers
BI tools
Catalogs
Application replicas
Automation
```

## 83.92 Governance

Require ownership for metadata crawlers, catalog integrations, BI
integrations, monitoring tools, and automation accounts.

## 83.93 Service Accounts

Use dedicated service identities.

```text
SVC_DATA_CATALOG
SVC_MONITORING
SVC_BI
SVC_PATIENT360
```

Avoid one generic identity for unrelated systems.

## 83.94 Least Privilege

Metadata integrations should have only the visibility required for their
purpose.

Do not grant excessive access merely to simplify discovery.

## 83.95 Security

Metadata itself can reveal sensitive structural information.

Protect object names, schema names, user information, role structure,
and query text according to organizational policy.

## 83.96 Cost Review

When metadata/control-plane behavior changes materially, review both
performance impact and billing/cost impact against current Snowflake
pricing and account behavior.

## 83.97 RCA Template

```text
Incident:
Environment:
Account:
Region:
Application:

Incident start:
Incident end:

Customer impact:

Affected queries:
Affected users:
Affected roles:

Normal total latency:
Incident total latency:

Normal compilation:
Incident compilation:

Execution:
Queue:
Transaction blocked:

Metadata query volume:
Object activity:
Connection count:

Recent deployments:
Recent configuration changes:

Snowflake service health:

Root cause:

Contributing factors:

Immediate mitigation:

Permanent remediation:

Monitoring improvement:

Cost impact:

Owner:
Due date:
```

## 83.98 Incident communication

Example for the synthetic deployment in 83.71.

> Patient360 query time rose from 2 to 12 seconds after the release. Compilation increased from 150 milliseconds to 10 seconds, while execution stayed at 1.5 seconds. The application team is restoring the previous SQL template. We’ll compare compilation time, response latency and result correctness after rollback.

## 83.99 Blameless RCA language

After a controlled comparison confirms the cause, describe the change and its effect. For example, the new SQL template expanded several nested views and increased compilation time. Add a release test that compares generated SQL, result correctness and compilation percentiles for representative requests.

## 83.100 Preventive Controls

Use compilation baselines, query tagging, dedicated service accounts,
metadata traffic monitoring, connection pooling, metadata caching,
scoped catalog discovery, controlled refresh intervals, object lifecycle
management, deployment testing, and application startup testing.

## 83.101 Common Mistakes

Avoid:

```text
Assuming every Snowflake delay is warehouse compute
Resizing for high compilation time
Ignoring compilation metrics
Ignoring generated SQL complexity
Ignoring nested views
Ignoring metadata crawlers
Polling metadata every minute unnecessarily
Running full-account discovery too frequently
Ignoring connection startup behavior
Ignoring ORM metadata discovery
Ignoring Kubernetes scale-out effects
Ignoring BI metadata traffic
Ignoring object explosion
Ignoring failed-job cleanup
Assuming Account Usage is always real-time
Ignoring service health during widespread incidents
Calling every pre-execution delay cloud-services degradation
Ignoring network/identity dependencies
No workload baseline
No query tags
Shared service accounts
No metadata integration owner
No before/after validation
```

## 83.102 SRE/DBRE Checklist

- [ ] Customer impact captured
- [ ] Query IDs captured
- [ ] Account/region verified
- [ ] Total elapsed measured
- [ ] Compilation time measured
- [ ] Execution time measured
- [ ] Queue time measured
- [ ] Transaction blocked time measured
- [ ] Compilation percentage calculated
- [ ] Baseline comparison completed
- [ ] Query pattern identified
- [ ] Query complexity reviewed
- [ ] View nesting reviewed
- [ ] Generated SQL reviewed
- [ ] Metadata query volume reviewed
- [ ] SHOW/DESCRIBE activity reviewed
- [ ] Information Schema activity reviewed
- [ ] Service account identified
- [ ] Query tag/client identified
- [ ] Connection count reviewed
- [ ] Application startup behavior reviewed
- [ ] Kubernetes scaling reviewed
- [ ] BI/catalog/ORM behavior reviewed
- [ ] Object churn reviewed
- [ ] Recent deployments reviewed
- [ ] Service health checked if widespread
- [ ] Network/auth dependencies reviewed
- [ ] Minimum safe mitigation applied
- [ ] Compilation validated
- [ ] End-to-end latency validated
- [ ] Monitoring updated

## 83.103 Decision guide

| Evidence | Investigate first | Confirm recovery |
| --- | --- | --- |
| One query family compiles slowly | Generated SQL and view changes | Equivalent results and baseline compilation |
| Unrelated families compile slowly | Shared clients, metadata bursts and regional service health | Recovery across independent workloads |
| Discovery calls rise per new session | Driver and catalog configuration | Fewer calls with complete, authorized discovery |
| Warehouse queue dominates | Overload, provisioning or repair in Chapter 82 | Queue and application latency |
| Transaction blocking dominates | Holder and waiter in Chapter 81 | Lock release and data reconciliation |
| Execution dominates | Query profile and scan volume | Comparable execution and results |
| Client time dominates | Pool, identity provider, network and fetch spans | End-to-end request latency |

## 83.104 Quick Reference

These historical queries cover the latest four hours for timing and a one-hour window ending one hour ago for volume. Use 83.5 for recent client-generated statements.

```sql
-- Query timing
SELECT
    QUERY_ID,
    USER_NAME,
    ROLE_NAME,
    WAREHOUSE_NAME,
    TOTAL_ELAPSED_TIME,
    COMPILATION_TIME,
    EXECUTION_TIME,
    QUEUED_OVERLOAD_TIME,
    QUEUED_PROVISIONING_TIME,
    QUEUED_REPAIR_TIME,
    TRANSACTION_BLOCKED_TIME,
    START_TIME
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE START_TIME >= DATEADD('hour', -4, CURRENT_TIMESTAMP())
ORDER BY COMPILATION_TIME DESC NULLS LAST;

-- Compilation percentage
SELECT
    QUERY_ID,
    ROUND(
        COMPILATION_TIME * 100.0 /
        NULLIF(TOTAL_ELAPSED_TIME, 0),
        2
    ) AS COMPILATION_PCT
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE START_TIME >= DATEADD('hour', -4, CURRENT_TIMESTAMP())
ORDER BY COMPILATION_PCT DESC NULLS LAST;

-- Compilation by user
SELECT
    USER_NAME,
    COUNT(*) AS QUERY_COUNT,
    SUM(COMPILATION_TIME) / 1000 AS COMPILATION_SECONDS
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE START_TIME >= DATEADD('hour', -2, CURRENT_TIMESTAMP())
  AND START_TIME < DATEADD('hour', -1, CURRENT_TIMESTAMP())
GROUP BY USER_NAME
ORDER BY COMPILATION_SECONDS DESC NULLS LAST;

-- Query types
SELECT
    QUERY_TYPE,
    COUNT(*) AS QUERY_COUNT
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE START_TIME >= DATEADD('hour', -2, CURRENT_TIMESTAMP())
  AND START_TIME < DATEADD('hour', -1, CURRENT_TIMESTAMP())
GROUP BY QUERY_TYPE
ORDER BY QUERY_COUNT DESC;
```

## 83.105 Key Principles

1.  Cloud services and virtual warehouses are different architectural
    layers.
2.  Not every Snowflake slowdown is a warehouse problem.
3.  Always break down query elapsed time.
4.  Compilation time is an important diagnostic signal.
5.  High compilation time is not fixed by blindly resizing warehouses.
6.  One complex query does not prove a platform incident.
7.  Determine whether the issue is isolated or widespread.
8.  Generated SQL can create significant compilation complexity.
9.  Excessive nested views can increase query complexity.
10. Metadata operations deserve workload governance.
11. Catalog tools can create metadata storms.
12. BI tools can generate metadata traffic.
13. ORMs may perform schema discovery.
14. Application startup can generate metadata bursts.
15. Connection pooling can reduce repeated startup work.
16. Cache metadata where safe.
17. Scope metadata discovery.
18. Avoid unnecessarily frequent full-account scans.
19. Understand Information Schema usage.
20. Understand Account Usage latency.
21. Use appropriate near-real-time interfaces during incidents.
22. Avoid uncontrolled object churn.
23. Clean up temporary working objects.
24. Avoid unnecessary schema/table explosion.
25. Monitor object growth.
26. Use dedicated service accounts.
27. Use query tags.
28. Establish metadata integration ownership.
29. Baseline compilation by workload.
30. Monitor P50/P95/P99 compilation.
31. Correlate metadata traffic with application deployments.
32. Correlate metadata traffic with Kubernetes scaling.
33. Check Snowflake service health for widespread issues.
34. Do not confuse network/auth delay with cloud-services delay.
35. Measure end-to-end application latency.
36. Test metadata behavior before production deployment.
37. Test application startup at production scale.
38. Validate performance after mitigation.
39. Review both operational and cost impact.
40. Troubleshoot the layer where time is actually being spent.

## 83.106 Chapter Completion Checklist

After completing this chapter, you should be able to:

-   Explain the role of Snowflake cloud services.
-   Distinguish cloud-services activity from virtual-warehouse
    execution.
-   Understand the Snowflake query lifecycle.
-   Measure query compilation time.
-   Calculate compilation percentage.
-   Identify high-compilation queries.
-   Distinguish query complexity from platform-wide degradation.
-   Troubleshoot generated SQL.
-   Troubleshoot nested-view complexity.
-   Identify metadata-heavy workloads.
-   Investigate catalog crawlers.
-   Investigate BI metadata traffic.
-   Investigate ORM metadata discovery.
-   Investigate application startup metadata bursts.
-   Understand connection-pool implications.
-   Understand Information Schema and Account Usage use cases.
-   Investigate object churn and object explosion.
-   Build compilation baselines.
-   Monitor metadata volume.
-   Correlate metadata activity with deployments and autoscaling.
-   Execute compilation, metadata-storm, catalog, BI, ORM, and
    object-churn runbooks.
-   Produce evidence-based incident communications.
-   Produce a metadata/cloud-services RCA.
-   Implement preventive metadata governance and monitoring.

## Official references

- [Snowflake architecture](https://docs.snowflake.com/en/user-guide/intro-key-concepts)
- [Query history](https://docs.snowflake.com/en/sql-reference/account-usage/query_history)
- [Recent query history functions](https://docs.snowflake.com/en/sql-reference/functions/query_history)
- [Query hashes](https://docs.snowflake.com/en/user-guide/query-hash)
- [Information Schema](https://docs.snowflake.com/en/sql-reference/info-schema)
- [Temporary and transient tables](https://docs.snowflake.com/en/user-guide/tables-temp-transient)
- [Sessions](https://docs.snowflake.com/en/sql-reference/account-usage/sessions)
- [Login history](https://docs.snowflake.com/en/sql-reference/account-usage/login_history)
- [Persisted query results](https://docs.snowflake.com/en/user-guide/querying-persisted-results)
- [Compute cost](https://docs.snowflake.com/en/user-guide/cost-understanding-compute)
- [Metering daily history](https://docs.snowflake.com/en/sql-reference/account-usage/metering_daily_history)
- [Exploring compute usage](https://docs.snowflake.com/en/user-guide/cost-exploring-compute)
- [Table inventory](https://docs.snowflake.com/en/sql-reference/account-usage/tables)
- [SHOW TABLES](https://docs.snowflake.com/en/sql-reference/sql/show-tables)

[Previous — Resource contention and queueing](82-snowflake-resource-contention-queueing.md) · [Next — Capacity planning and workload isolation](84-snowflake-capacity-planning-workload-isolation.md)
