# Chapter 89 — Snowflake Pipeline Observability & Monitoring Project

## 89.1 Project Goal

Build a production-oriented observability framework for Snowflake data pipelines.

By the end of this project, you will be able to answer:

- Is the pipeline running?
- When did it last succeed?
- Is data fresh?
- Is CDC falling behind?
- Are Snowflake tasks failing or being skipped?
- How long are pipeline runs taking?
- How many rows are being processed?
- Are data-quality checks passing?
- Are warehouses consuming unexpected credits?
- Which pipeline breached its SLA/SLO?
- What evidence should an SRE/DBRE collect during an incident?

This project builds on the ingestion, CDC, and data-quality pipelines from Chapters 86–88.

## 89.2 Architecture and lab scope

This standalone lab uses synthetic telemetry. You can build the views without deploying the pipelines from Chapters 86–88. The task, stream and account history examples are optional diagnostics for authorized environments.

| Evidence | Question it answers | Where to look |
| --- | --- | --- |
| Registry and scheduler calendar | What should have run? | Expected frequency, eligible slots and deadlines |
| Attempt history | What started and finished? | Run ID, status, duration and row counters |
| Source and target observations | Is delivery current? | Collector time and committed watermarks |
| Data quality (DQ) evidence | Did this candidate pass its required rules? | Pipeline attempt, candidate, rule revision and validation run |
| Snowflake metadata | What delayed or failed? | Task history, stream status, query IDs and metering |
| Independent monitoring | Is the monitoring path working? | Collector heartbeat and notification receipts |

Use one session for the setup and sample run. If the sample ages out while you read, use the recovery exercise in section 89.50 to create fresh evidence. The views generate alert candidates. Notification delivery requires a separate integration.

## 89.3 Observability Dimensions

A production pipeline should be observable across several dimensions.

| Dimension | Question |
|---|---|
| Availability | Did the pipeline execute successfully? |
| Freshness | How old is the latest available data? |
| Latency | How long did processing take? |
| Throughput | How many rows were processed? |
| Correctness | Did validation and DQ checks pass? |
| Backlog | Is unprocessed data accumulating? |
| Reliability | How often does the pipeline fail? |
| Cost | How much compute is the pipeline consuming? |
| SLA/SLO | Is the pipeline meeting operational objectives? |

Observability should describe pipeline behavior rather than only infrastructure state.

## 89.4 Create the project environment

Use an authorized setup role, synthetic telemetry and unused sandbox names. Replace CH89_LAB and CH89_MONITOR_WH consistently. Verify the account, region and role first. Stop if the context is wrong, any object already exists or a transaction is open.

```sql
SELECT CURRENT_ORGANIZATION_NAME(), CURRENT_ACCOUNT_NAME(), CURRENT_REGION(),
       CURRENT_ROLE(), CURRENT_TRANSACTION();
SHOW PARAMETERS LIKE 'AUTOCOMMIT' IN SESSION;
```

Use a dedicated session with AUTOCOMMIT enabled and a bounded credit budget. Run each setup statement once and stop on failure.

```sql
CREATE DATABASE CH89_LAB;
CREATE SCHEMA CH89_LAB.OBSERVABILITY;
CREATE WAREHOUSE CH89_MONITOR_WH
    WAREHOUSE_SIZE = 'XSMALL'
    AUTO_SUSPEND = 60
    AUTO_RESUME = TRUE
    INITIALLY_SUSPENDED = TRUE;

USE WAREHOUSE CH89_MONITOR_WH;
USE DATABASE CH89_LAB;
USE SCHEMA OBSERVABILITY;
SELECT CURRENT_DATABASE(), CURRENT_SCHEMA(), CURRENT_WAREHOUSE();
```

The remaining unqualified objects belong to CH89_LAB.OBSERVABILITY. Recheck context after any reconnect. Runtime dashboard readers need access only to approved views. Account Usage and task history require their own visibility checks.

## 89.5 Pipeline Registry

Create a registry containing the pipelines we want to monitor.

```sql
CREATE TABLE PIPELINE_REGISTRY (
    PIPELINE_NAME          VARCHAR,
    PIPELINE_TYPE          VARCHAR,
    OWNER_TEAM             VARCHAR,
    EXPECTED_FREQUENCY_MIN NUMBER,
    FRESHNESS_SLO_MIN      NUMBER,
    MAX_RUNTIME_MIN        NUMBER,
    ENABLED                BOOLEAN NOT NULL DEFAULT TRUE,
    REQUIRES_FRESHNESS     BOOLEAN NOT NULL DEFAULT TRUE,
    REQUIRES_DQ            BOOLEAN NOT NULL DEFAULT TRUE,
    MAX_TELEMETRY_AGE_MIN  NUMBER NOT NULL DEFAULT 10,
    CREATED_AT             TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP(),
    PRIMARY KEY (PIPELINE_NAME)
);
```

Add sample pipelines.

```sql
INSERT INTO PIPELINE_REGISTRY
    (PIPELINE_NAME, PIPELINE_TYPE, OWNER_TEAM,
     EXPECTED_FREQUENCY_MIN, FRESHNESS_SLO_MIN, MAX_RUNTIME_MIN)
VALUES
    ('CUSTOMER_INGESTION', 'INGESTION', 'DATA_ENGINEERING', 15, 30, 10),
    ('CUSTOMER_CDC',       'CDC',       'DATA_ENGINEERING', 5, 15, 5),
    ('CUSTOMER_DQ',        'DATA_QUALITY', 'DATA_PLATFORM', 15, 30, 10);
```

The registry becomes the operational contract for each pipeline.

For this lab all three sample pipelines are modeled as periodic heartbeat-producing jobs that require freshness and DQ evidence. A stream-triggered task can legitimately skip idle intervals: for that design, monitor scheduler heartbeat separately from business executions and define freshness against expected source arrivals, not a universal interval of successful DML. Maintain one registry row per unique pipeline; Snowflake standard-table PRIMARY KEY is not enforced. Validate nonnull positive thresholds, enablement and ownership under controlled deployment; distinguish onboarding grace periods from missing telemetry.

## 89.6 Pipeline Run History

Create a central table for pipeline executions.

```sql
CREATE TABLE PIPELINE_RUN_HISTORY (
    RUN_ID              VARCHAR NOT NULL,
    CANDIDATE_ID        VARCHAR,
    PIPELINE_NAME       VARCHAR NOT NULL,
    START_TIME          TIMESTAMP_LTZ,
    END_TIME            TIMESTAMP_LTZ,
    STATUS              VARCHAR,
    ROWS_READ           NUMBER,
    ROWS_INSERTED       NUMBER,
    ROWS_UPDATED        NUMBER,
    ROWS_DELETED        NUMBER,
    ROWS_REJECTED       NUMBER,
    ERROR_CODE          VARCHAR,
    ERROR_MESSAGE       VARCHAR,
    QUERY_ID            VARCHAR,
    WAREHOUSE_NAME      VARCHAR,
    CREATED_AT          TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP()
);
```

Recommended statuses:

```text
RUNNING
SUCCESS
FAILED
PARTIAL
SKIPPED
```

Do not depend only on task history. Custom run telemetry provides business-level context such as processed rows, rejected rows, and logical pipeline status.

NULL row counts represent unknown/not reported, not zero. Capture actual counters, attempt ID, logical batch ID, source-effective watermark, task/query IDs and scheduled slot where appropriate. One run can have multiple query IDs; store a child mapping for production. A standard table does not enforce uniqueness of RUN_ID; allocate once and serialize state transitions. Treat terminal PARTIAL and failed/canceled attempts according to explicit policy.

## 89.7 Record a pipeline start

Create one attempt ID and a separate candidate identity. In production use the immutable version assigned by the producing pipeline. The synthetic candidate label below is local to the exercise.

```sql
SET RUN_ID = UUID_STRING();
SET CANDIDATE_ID = UUID_STRING();

INSERT INTO PIPELINE_RUN_HISTORY
    (RUN_ID, CANDIDATE_ID, PIPELINE_NAME, START_TIME, STATUS, WAREHOUSE_NAME)
VALUES ($RUN_ID, $CANDIDATE_ID, 'CUSTOMER_CDC', CURRENT_TIMESTAMP(),
        'RUNNING', CURRENT_WAREHOUSE());
```

Retain both IDs through section 89.29. Commit start evidence independently of business writes so operators can see an active attempt. A retry receives a new run ID. Reuse a candidate ID only when evaluating the same immutable version.

## 89.8 Record Successful Completion

After processing completes:

```sql
UPDATE PIPELINE_RUN_HISTORY
SET
    END_TIME = CURRENT_TIMESTAMP(),
    STATUS = 'SUCCESS',
    ROWS_READ = 10000,
    ROWS_INSERTED = 500,
    ROWS_UPDATED = 9200,
    ROWS_DELETED = 300,
    ROWS_REJECTED = 0
WHERE RUN_ID = $RUN_ID AND PIPELINE_NAME = 'CUSTOMER_CDC'
  AND STATUS = 'RUNNING' AND END_TIME IS NULL;
```

Runtime can be derived from `START_TIME` and `END_TIME` rather than stored independently.

The counters above are fabricated demo values. The lab simulates the gate evidence later in section 89.29. Keep the same session open. Update exactly one active run; if zero/multiple records match, fail monitoring validation. In production only write SUCCESS when the durable target commit and applicable reconciliation/DQ gates are known to have passed. Record query IDs and actual affected rows immediately; don't mark ambiguous commit or telemetry failure as success. Preserve retries under fresh attempt IDs.

## 89.9 Record a known failure

After confirming a rollback, use an independent telemetry session or a separate transaction owned by the procedure. Save the exception code before issuing more SQL. The following example is a template for a different, failed attempt. Do not apply it to the successful sample.

```sql
-- Supply the failed attempt ID in the independent telemetry session.
-- UPDATE PIPELINE_RUN_HISTORY
-- SET end_time = CURRENT_TIMESTAMP(), status = 'FAILED',
--     error_code = 'PROCESSING_FAILURE'
-- WHERE pipeline_name = 'CUSTOMER_CDC' AND run_id = $failed_run_id
--   AND status = 'RUNNING' AND end_time IS NULL;
```

Require exactly one affected row and propagate the original failure. If the commit outcome is uncertain, reconcile the target, audit and offset before assigning a terminal status or retrying. Alert independently when the telemetry write fails. Keep raw exception text and customer data out of shared dashboards.

## 89.10 Measure valid runtimes

An unfinished attempt should accrue time only while its status is RUNNING. A completed attempt with no end time needs investigation. This view returns NULL for invalid timings and uses milliseconds to preserve short durations.

```sql
CREATE VIEW V_PIPELINE_RUNS AS
SELECT run_id, candidate_id, pipeline_name, start_time, end_time, status,
       CASE
         WHEN start_time IS NULL OR start_time > CURRENT_TIMESTAMP() THEN NULL
         WHEN status = 'RUNNING' AND end_time IS NULL
           THEN DATEDIFF('millisecond', start_time, CURRENT_TIMESTAMP()) / 1000.0
         WHEN status IN ('SUCCESS','FAILED','PARTIAL','SKIPPED')
              AND end_time BETWEEN start_time AND CURRENT_TIMESTAMP()
           THEN DATEDIFF('millisecond', start_time, end_time) / 1000.0
       END AS runtime_seconds,
       rows_read, rows_inserted, rows_updated, rows_deleted, rows_rejected,
       error_code, query_id, warehouse_name
FROM PIPELINE_RUN_HISTORY;

SELECT * FROM V_PIPELINE_RUNS ORDER BY start_time DESC NULLS LAST LIMIT 50;
```

Runtime covers pipeline wall time. Compare with Snowflake execution and queuing separately. A NULL runtime should remain visible as a telemetry issue.

## 89.11 Latest Pipeline Status

Operations teams usually care first about the latest execution.

```sql
CREATE VIEW V_LATEST_PIPELINE_STATUS AS
SELECT *
FROM V_PIPELINE_RUNS
QUALIFY ROW_NUMBER() OVER (
    PARTITION BY PIPELINE_NAME
    ORDER BY START_TIME DESC NULLS LAST, RUN_ID DESC
) = 1;
```

Check pipelines with observed attempts.

```sql
SELECT
    PIPELINE_NAME,
    STATUS,
    START_TIME,
    END_TIME,
    RUNTIME_SECONDS,
    ERROR_CODE
FROM V_LATEST_PIPELINE_STATUS
ORDER BY PIPELINE_NAME;
```

RUN_ID is a deterministic tie-breaker, not a chronological sequence; use an authoritative attempt sequence when simultaneous starts are meaningful. The latest-run view only contains pipelines with history; the registry-driven health view includes never-run pipelines. Monitor last successful completion separately from latest attempt.

## 89.12 Freshness Monitoring

Pipeline success does not guarantee fresh data. Store independent source and applied-source watermark observations, with collection timestamp and a unique sample ID. The synthetic values below are unrelated to any real customer data.

```sql
CREATE TABLE PIPELINE_FRESHNESS (
    SAMPLE_ID           VARCHAR NOT NULL,
    PIPELINE_NAME       VARCHAR NOT NULL,
    OBSERVED_AT         TIMESTAMP_LTZ NOT NULL,
    MAX_SOURCE_EVENT_TS TIMESTAMP_LTZ,
    MAX_TARGET_EVENT_TS TIMESTAMP_LTZ
);

INSERT INTO PIPELINE_FRESHNESS
VALUES (
    UUID_STRING(), 'CUSTOMER_CDC', CURRENT_TIMESTAMP(),
    DATEADD('minute', -2, CURRENT_TIMESTAMP()),
    DATEADD('minute', -4, CURRENT_TIMESTAMP())
);
```

In the production adapter, collect upstream latest expected committed event/version independently from the target's applied source watermark at a comparable observation boundary. Use durable pipeline control metrics for deletes, late events and no-change periods. The lab timestamp values illustrate 2 minutes source age and 4 minutes target age at observation, with a 2-minute timestamp gap. Do not use MAX(UPDATED_AT) from the same target twice; the actual Chapter 88 table has UPDATED_AT, not EVENT_TS. A maximum timestamp alone does not prove all intermediate changes were processed. Timestamp metrics are approximations; prefer authoritative sequence/watermark and expected-arrival checks.

## 89.13 Freshness SLO View

Use registry-driven coverage, explicit unknown states and freshness recalculated relative to current time:

```sql
CREATE VIEW V_PIPELINE_FRESHNESS_STATUS AS
WITH LATEST AS (
    SELECT *
    FROM PIPELINE_FRESHNESS
    QUALIFY ROW_NUMBER() OVER (
        PARTITION BY PIPELINE_NAME
        ORDER BY OBSERVED_AT DESC, SAMPLE_ID DESC
    ) = 1
)
SELECT R.PIPELINE_NAME, F.OBSERVED_AT, F.MAX_SOURCE_EVENT_TS,
       F.MAX_TARGET_EVENT_TS,
       DATEDIFF('second', F.MAX_SOURCE_EVENT_TS, CURRENT_TIMESTAMP()) AS SOURCE_LAG_SECONDS,
       DATEDIFF('second', F.MAX_TARGET_EVENT_TS, CURRENT_TIMESTAMP()) AS TARGET_LAG_SECONDS,
       DATEDIFF('second', F.MAX_TARGET_EVENT_TS, F.MAX_SOURCE_EVENT_TS) AS SOURCE_TO_TARGET_GAP_SECONDS,
       R.FRESHNESS_SLO_MIN,
       CASE
         WHEN NOT R.REQUIRES_FRESHNESS THEN 'NOT_APPLICABLE'
         WHEN F.OBSERVED_AT IS NULL OR F.MAX_SOURCE_EVENT_TS IS NULL
              OR F.MAX_TARGET_EVENT_TS IS NULL THEN 'UNKNOWN'
         WHEN F.OBSERVED_AT > CURRENT_TIMESTAMP()
              OR F.MAX_SOURCE_EVENT_TS > F.OBSERVED_AT
              OR F.MAX_TARGET_EVENT_TS > F.OBSERVED_AT
              OR F.MAX_TARGET_EVENT_TS > F.MAX_SOURCE_EVENT_TS THEN 'UNKNOWN'
         WHEN F.OBSERVED_AT < DATEADD('minute', -R.MAX_TELEMETRY_AGE_MIN, CURRENT_TIMESTAMP())
              THEN 'STALE_TELEMETRY'
         WHEN F.MAX_TARGET_EVENT_TS < DATEADD('minute', -R.FRESHNESS_SLO_MIN, CURRENT_TIMESTAMP())
              THEN 'BREACHED'
         ELSE 'HEALTHY'
       END AS FRESHNESS_STATUS
FROM PIPELINE_REGISTRY R
LEFT JOIN LATEST F ON R.PIPELINE_NAME = F.PIPELINE_NAME
WHERE R.ENABLED = TRUE;

SELECT * FROM V_PIPELINE_FRESHNESS_STATUS;
```

For the continuously delivered timestamp model, future/inconsistent timestamps or missing observations are not healthy; distinguish a stale collector from an actual stale dataset. Recalculate age instead of using a frozen sample's original lag. If a pipeline legitimately has no new events for longer than SLO, define a different expected-arrival/heartbeat contract rather than suppressing alerts arbitrarily.

## 89.14 Detect Missing Pipeline Runs

A pipeline can fail silently if it simply stops running.

```sql
CREATE VIEW V_MISSING_PIPELINE_RUNS AS
SELECT
    R.PIPELINE_NAME,
    R.EXPECTED_FREQUENCY_MIN,
    MAX(H.START_TIME) AS LAST_RUN_TIME,
    DATEDIFF('minute', MAX(H.START_TIME), CURRENT_TIMESTAMP()) AS MINUTES_SINCE_LAST_RUN,
    CASE
        WHEN MAX(H.START_TIME) IS NULL THEN 'NEVER_RUN'
        WHEN MAX(H.START_TIME) > CURRENT_TIMESTAMP() THEN 'INVALID_TELEMETRY'
        WHEN MAX(H.START_TIME) < DATEADD('minute', -R.EXPECTED_FREQUENCY_MIN * 2, CURRENT_TIMESTAMP())
            THEN 'MISSING_RUN'
        ELSE 'HEALTHY'
    END AS RUN_STATUS
FROM PIPELINE_REGISTRY R
LEFT JOIN PIPELINE_RUN_HISTORY H
    ON R.PIPELINE_NAME = H.PIPELINE_NAME
WHERE R.ENABLED = TRUE
GROUP BY
    R.PIPELINE_NAME,
    R.EXPECTED_FREQUENCY_MIN;
```

Using `2 × expected frequency` is only a sample policy. Tune it to your scheduling and alerting requirements.

HEALTHY in this view only means a run/heartbeat started within the example grace window. It does not mean the run completed successfully. For event-triggered pipelines, send independent heartbeat/events or compare expected scheduler slots; do not page simply because the stream was legitimately empty. Distinguish disabled pipelines and maintenance windows from missing runs.

## 89.15 Long-Running Pipeline Detection

```sql
CREATE VIEW V_LONG_RUNNING_PIPELINES AS
SELECT
    H.RUN_ID,
    H.PIPELINE_NAME,
    H.START_TIME,
    DATEDIFF('minute', H.START_TIME, CURRENT_TIMESTAMP()) AS RUNNING_MINUTES,
    R.MAX_RUNTIME_MIN
FROM PIPELINE_RUN_HISTORY H
JOIN PIPELINE_REGISTRY R
    ON H.PIPELINE_NAME = R.PIPELINE_NAME
WHERE H.STATUS = 'RUNNING'
  AND R.ENABLED = TRUE
  AND H.START_TIME < DATEADD('minute', -R.MAX_RUNTIME_MIN, CURRENT_TIMESTAMP());
```

This catches pipelines that started but never completed normally.

A stale RUNNING row may indicate collector failure or a completed job whose status was never updated. Inspect live task/query state before cancellation, rollback or retry. Check all running attempts, not only the newest.

## 89.16 Throughput Monitoring

Calculate pipeline throughput.

```sql
SELECT
    PIPELINE_NAME,
    START_TIME,
    ROWS_READ,
    RUNTIME_SECONDS,
    ROUND(
        ROWS_READ / NULLIF(RUNTIME_SECONDS, 0),
        2
    ) AS ROWS_PER_SECOND
FROM V_PIPELINE_RUNS
WHERE STATUS = 'SUCCESS'
  AND ROWS_READ >= 0 AND RUNTIME_SECONDS > 0
ORDER BY START_TIME DESC;
```

A pipeline may remain successful while throughput steadily degrades. That makes throughput a valuable early-warning signal.

## 89.17 Build a throughput baseline

Compare successful attempts of similar size and workload mix. Keep zero processed rows when the measurement is real. Exclude missing counts, negative counts and nonpositive durations.

```sql
SELECT pipeline_name, COUNT(*) AS measured_runs,
       AVG(rows_read / runtime_seconds) AS mean_run_rate,
       MEDIAN(rows_read / runtime_seconds) AS median_run_rate,
       SUM(rows_read) / NULLIF(SUM(runtime_seconds), 0) AS duration_weighted_rate
FROM V_PIPELINE_RUNS
WHERE status = 'SUCCESS' AND rows_read >= 0 AND runtime_seconds > 0
  AND start_time >= DATEADD('day', -7, CURRENT_TIMESTAMP())
GROUP BY pipeline_name;
```

A 10-second run reading 100 rows and a 90-second run reading 1,800 rows have rates of 10 and 20 rows per second. Their mean is 15. The duration-weighted rate is 19. Overlapping attempts require a separate wall-clock throughput measurement.

## 89.18 Failure Rate

Compute reliability on observed terminal execution attempts, excluding RUNNING and separately reporting skipped runs:

```sql
SELECT PIPELINE_NAME,
       COUNT(*) AS OBSERVED_ATTEMPTS,
       COALESCE(COUNT_IF(STATUS IN ('SUCCESS','FAILED','PARTIAL')),0) AS COMPLETED_ATTEMPTS,
       COALESCE(COUNT_IF(STATUS IN ('FAILED','PARTIAL')),0) AS UNSUCCESSFUL_ATTEMPTS,
       COALESCE(COUNT_IF(STATUS = 'SKIPPED'),0) AS SKIPPED_ATTEMPTS,
       ROUND(100.0 * COALESCE(COUNT_IF(STATUS IN ('FAILED','PARTIAL')),0) /
           NULLIF(COALESCE(COUNT_IF(STATUS IN ('SUCCESS','FAILED','PARTIAL')),0),0),2)
           AS ATTEMPT_FAILURE_PERCENT
FROM PIPELINE_RUN_HISTORY
WHERE START_TIME >= DATEADD('day', -7, CURRENT_TIMESTAMP())
GROUP BY PIPELINE_NAME;
```

COUNT_IF can return NULL for no matches; COALESCE produces zero counts, while a zero denominator returns NULL (not 0% failure). This is an attempt failure rate, not a scheduled-run SLO. Count canceled, timed-out or unknown outcomes according to the declared taxonomy; alert on unexplained missing telemetry. Retried attempts may differ from logical batch outcomes.

## 89.19 Snowflake Task Monitoring

Snowflake exposes task execution history through metadata functions and Account Usage.

For near-real-time troubleshooting, use the Information Schema table function.

```sql
SELECT
    NAME,
    STATE,
    SCHEDULED_TIME,
    QUERY_START_TIME,
    COMPLETED_TIME,
    ERROR_CODE,
    QUERY_ID
FROM TABLE(
    INFORMATION_SCHEMA.TASK_HISTORY(
        SCHEDULED_TIME_RANGE_START => DATEADD('hour', -4, CURRENT_TIMESTAMP()),
        SCHEDULED_TIME_RANGE_END => CURRENT_TIMESTAMP(),
        RESULT_LIMIT => 100
    )
)
ORDER BY SCHEDULED_TIME DESC;
```

`ACCOUNT_USAGE.TASK_HISTORY` is useful for historical analysis but Account Usage views can have ingestion latency. Do not treat them as zero-latency alert sources.

The table function includes recent history and may include future scheduled runs if no end range is specified. Limit and task filters apply before outer WHERE, so scope by DATABASE_NAME, SCHEMA_NAME, TASK_NAME (unqualified) or task graph on busy accounts. Track failed, canceled, skipped and running outcomes separately; task WHEN false is often intentional. Visibility depends on privileges. Correlate retries to scheduled slot/graph run rather than counting every history record as a unique logical execution.

## 89.20 Investigate failed and canceled tasks

The table function can select errors before the result limit. Keep the returned state to distinguish failures, automatic suspension and cancellations.

```sql
SELECT database_name, schema_name, name, state, scheduled_time, query_id, error_code
FROM TABLE(INFORMATION_SCHEMA.TASK_HISTORY(
    SCHEDULED_TIME_RANGE_START => DATEADD('hour', -24, CURRENT_TIMESTAMP()),
    SCHEDULED_TIME_RANGE_END => CURRENT_TIMESTAMP(),
    ERROR_ONLY => TRUE, RESULT_LIMIT => 10000
))
ORDER BY scheduled_time DESC;
```

Narrow the range or specify the unqualified task name plus database and schema if the limit is reached. Investigate skipped runs separately. Use the query ID for restricted follow-up.

## 89.21 Task Runtime Analysis

```sql
SELECT
    NAME,
    SCHEDULED_TIME,
    QUERY_START_TIME,
    COMPLETED_TIME,
    DATEDIFF('second', QUERY_START_TIME, COMPLETED_TIME) AS RUNTIME_SECONDS,
    STATE,
    QUERY_ID
FROM TABLE(
    INFORMATION_SCHEMA.TASK_HISTORY(
        SCHEDULED_TIME_RANGE_START => DATEADD('day', -1, CURRENT_TIMESTAMP()),
        SCHEDULED_TIME_RANGE_END => CURRENT_TIMESTAMP(),
        RESULT_LIMIT => 1000
    )
)
WHERE QUERY_START_TIME IS NOT NULL
ORDER BY SCHEDULED_TIME DESC;
```

Watch for increasing runtime even when tasks still succeed.

For ongoing runs COMPLETED_TIME may be NULL: keep those as unknown completed duration and use a separate live elapsed calculation. Compare queue/start delay separately from task execution duration.

## 89.22 Inspect CDC backlog

These optional examples use the Chapter 87 lab. Confirm the actual authorized stream name before running them. Skip this section if only the monitoring sandbox exists.

```sql
SELECT SYSTEM$STREAM_HAS_DATA('CH87_LAB.L1.EMPI_SOURCE_STREAM');
SELECT * FROM TABLE(SYSTEM$STREAM_BACKLOG('CH87_LAB.L1.EMPI_SOURCE_STREAM'));
```

The first function can return TRUE when there are zero net rows. The second describes unconsumed table versions. To measure current net delta records when scan cost is acceptable, use a read-only count.

```sql
SELECT COUNT(*) AS pending_delta_rows FROM CH87_LAB.L1.EMPI_SOURCE_STREAM;
```

A standard stream can represent an update with two rows and collapse intervening edits. Pending rows do not measure elapsed lag. SELECT leaves the offset in place. Never issue consuming DML just to inspect a backlog.

## 89.23 Stream staleness risk

Use the same source schema as the previous check.

```sql
SHOW STREAMS LIKE 'EMPI_SOURCE_STREAM' IN SCHEMA CH87_LAB.L1;
```

Verify the exact name and review STALE and STALE_AFTER. An empty result can reflect permissions. If the stream is stale, stop normal consumption, preserve evidence and follow Chapter 87 to restore an aligned source and target boundary. Recreating a stream immediately can skip outstanding changes.

## 89.24 Trace a pipeline query

Use the query ID recorded by the driver or task. Replace the placeholder with an actual ID. A monitoring warehouse may be entirely separate from the pipeline warehouse.

```sql
SELECT query_id, warehouse_name, start_time, end_time, execution_status,
       total_elapsed_time, error_code
FROM TABLE(INFORMATION_SCHEMA.QUERY_HISTORY(
    END_TIME_RANGE_START => DATEADD('hour', -1, CURRENT_TIMESTAMP()),
    RESULT_LIMIT => 10000, INCLUDE_CLIENT_GENERATED_STATEMENT => TRUE
))
WHERE query_id = '<pipeline_query_id>';
```

The function includes ongoing queries when the end bound is omitted. Outer filtering follows the result limit. Adjust the time range and verify visibility before treating an absent row as evidence. Account Usage query history may lag 45 minutes. Keep SQL text and raw error messages restricted.

## 89.25 Query Performance Signals

Substitute the exact pipeline warehouse name for the placeholder. Sections 89.26–89.27 measure the monitoring warehouse itself unless you substitute a different warehouse. Review these query-history fields.

```text
TOTAL_ELAPSED_TIME
BYTES_SCANNED
ROWS_PRODUCED
PARTITIONS_SCANNED
PARTITIONS_TOTAL
BYTES_SPILLED_TO_LOCAL_STORAGE
BYTES_SPILLED_TO_REMOTE_STORAGE
QUEUED_OVERLOAD_TIME
QUEUED_PROVISIONING_TIME
COMPILATION_TIME
EXECUTION_TIME
```

Example:

```sql
SELECT
    QUERY_ID,
    TOTAL_ELAPSED_TIME,
    COMPILATION_TIME,
    QUEUED_PROVISIONING_TIME,
    QUEUED_REPAIR_TIME,
    TRANSACTION_BLOCKED_TIME,
    EXECUTION_TIME,
    QUEUED_OVERLOAD_TIME,
    BYTES_SCANNED,
    BYTES_SPILLED_TO_LOCAL_STORAGE,
    BYTES_SPILLED_TO_REMOTE_STORAGE
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE START_TIME >= DATEADD('hour', -6, CURRENT_TIMESTAMP())
  AND WAREHOUSE_NAME = '<pipeline_warehouse>'
ORDER BY TOTAL_ELAPSED_TIME DESC NULLS LAST
LIMIT 100;
```

This helps distinguish execution cost from queuing, scanning, and spill-related symptoms.

Timing values are milliseconds; add compilation, provisioning, repair and TRANSACTION_BLOCKED_TIME where appropriate. Queue, blocking and execution require different remediation. BYTES_SCANNED and partition metrics reflect query behavior, not billed warehouse CPU time.

## 89.26 Warehouse Load Monitoring

```sql
SELECT
    START_TIME,
    END_TIME,
    WAREHOUSE_NAME,
    AVG_RUNNING,
    AVG_QUEUED_LOAD,
    AVG_QUEUED_PROVISIONING,
    AVG_BLOCKED
FROM SNOWFLAKE.ACCOUNT_USAGE.WAREHOUSE_LOAD_HISTORY
WHERE START_TIME >= DATEADD('hour', -6, CURRENT_TIMESTAMP())
  AND WAREHOUSE_NAME = 'CH89_MONITOR_WH'
ORDER BY START_TIME DESC;
```

Repeated queuing can indicate concurrency pressure or warehouse-sizing issues.

Historical warehouse load may lag up to three hours and has five-minute intervals. AVG_RUNNING and queue fields represent query-state time divided by interval duration (average concurrent activity), not CPU percentage. Use recent authorized warehouse load history and application signals for active incident triage.

## 89.27 Warehouse Credit Monitoring

```sql
SELECT
    START_TIME,
    END_TIME,
    WAREHOUSE_NAME,
    CREDITS_USED,
    CREDITS_USED_COMPUTE,
    CREDITS_USED_CLOUD_SERVICES
FROM SNOWFLAKE.ACCOUNT_USAGE.WAREHOUSE_METERING_HISTORY
WHERE START_TIME >= DATEADD('day', -7, CURRENT_TIMESTAMP())
  AND WAREHOUSE_NAME = 'CH89_MONITOR_WH'
ORDER BY START_TIME DESC;
```

Cost observability belongs beside performance observability.

A faster pipeline is not automatically better if its compute consumption increases disproportionately.

Hourly warehouse metering includes idle compute and is delayed up to three hours, with cloud-services fields up to six hours. CREDITS_USED includes gross cloud services before daily billing adjustments; do not treat it as net invoice cost. Warehouse metering does not include every serverless workload. Use METERING_DAILY_HISTORY and approved service-specific views/contract rates to reconcile billed cost.

## 89.28 Daily Credit Trend

```sql
SELECT
    DATE_TRUNC('day', START_TIME) AS USAGE_DAY,
    WAREHOUSE_NAME,
    SUM(CREDITS_USED_COMPUTE) AS COMPUTE_CREDITS,
    SUM(CREDITS_USED) AS GROSS_CREDITS
FROM SNOWFLAKE.ACCOUNT_USAGE.WAREHOUSE_METERING_HISTORY
WHERE START_TIME >= DATEADD('day', -31, CURRENT_DATE())
  AND START_TIME < DATEADD('day', -1, CURRENT_DATE())
GROUP BY 1, 2
ORDER BY 1 DESC, 2;
```

Use a UTC reporting session. This report covers 30 complete days, leaving yesterday out for ingestion delay. Compare similar workloads and reconcile gross credits against daily billing adjustments.

For pipeline-level cost where warehouses are shared, use query-tag/ID attribution through QUERY_ATTRIBUTION_HISTORY (delayed, excludes unallocated idle time and other service charges), plus an explicit idle allocation policy. Do not count all warehouse credits for every pipeline or add attributed credits on top of metered totals. Use complete reporting windows and comparable workload volumes.

## 89.29 Correlate data quality with the candidate

Use Chapter 88’s v1 contract for this exercise. The expected count of nine comes from the approved rule set. A collector must verify the nine distinct rule names and the exact candidate before recording a verified result. The standalone fixture simulates this check.

```sql
CREATE TABLE DQ_GATE_HISTORY (
    pipeline_name VARCHAR NOT NULL,
    run_id VARCHAR NOT NULL,
    candidate_id VARCHAR NOT NULL,
    dq_run_id VARCHAR NOT NULL,
    ruleset_version VARCHAR NOT NULL,
    observed_at TIMESTAMP_LTZ NOT NULL,
    gate_status VARCHAR NOT NULL,
    total_checks NUMBER,
    passed_checks NUMBER,
    failed_checks NUMBER,
    coverage_verified BOOLEAN NOT NULL
);

INSERT INTO DQ_GATE_HISTORY
VALUES ('CUSTOMER_CDC', $RUN_ID, $CANDIDATE_ID, UUID_STRING(), 'v1',
        CURRENT_TIMESTAMP(), 'PASSED', 9, 9, 0, TRUE);

CREATE VIEW V_DQ_FAILURES AS
SELECT pipeline_name, run_id, candidate_id, dq_run_id, observed_at,
       ruleset_version, gate_status, total_checks, passed_checks, failed_checks
FROM DQ_GATE_HISTORY
WHERE gate_status <> 'PASSED' OR ruleset_version <> 'v1'
   OR total_checks IS DISTINCT FROM 9 OR passed_checks IS DISTINCT FROM 9
   OR failed_checks IS DISTINCT FROM 0 OR NOT coverage_verified
   OR observed_at > CURRENT_TIMESTAMP();
```

Use the original session variables from section 89.7. The generated DQ UUID is a synthetic stand-in only. A deployed collector must use the exact UUID returned by Chapter 88, inspect its terminal header and rule results, and retain ERROR even if no rule rows exist. Capture one immutable gate record per pipeline attempt. Validate identifier uniqueness at ingestion and restrict writes to the trusted collector.

V_DQ_FAILURES inspects records that exist. The next view also detects missing, duplicated or mismatched evidence. Monitoring cannot prevent publication by itself. The producing pipeline must block release before exposing a failed or unverified candidate.

## 89.30 Unified Pipeline Health View

Join all required signals and conservatively classify missing telemetry. In this simplified lab a RUNNING attempt is WARNING if it has a previous success and all required signals remain healthy. This lab assumes serialized starts with unique timestamps. DQ_CHECKED_RUN_ID identifies the successful attempt with the latest start, even while a new attempt runs. A required gate must match that attempt and candidate. A fresh DQ observation on another candidate cannot satisfy it.

```sql
CREATE VIEW V_PIPELINE_HEALTH AS
WITH LAST_SUCCESS AS (
    SELECT PIPELINE_NAME, RUN_ID, CANDIDATE_ID, START_TIME, END_TIME
    FROM V_PIPELINE_RUNS
    WHERE STATUS = 'SUCCESS' AND RUNTIME_SECONDS IS NOT NULL
    QUALIFY ROW_NUMBER() OVER (
        PARTITION BY PIPELINE_NAME ORDER BY START_TIME DESC, RUN_ID DESC
    ) = 1
), DQ AS (
    SELECT S.PIPELINE_NAME, S.RUN_ID, COUNT(G.RUN_ID) AS GATE_COUNT,
           COUNT(CASE WHEN G.GATE_STATUS = 'PASSED'
                  AND G.CANDIDATE_ID = S.CANDIDATE_ID
                  AND NULLIF(TRIM(G.CANDIDATE_ID), '') IS NOT NULL
                  AND NULLIF(TRIM(G.DQ_RUN_ID), '') IS NOT NULL
                  AND G.RULESET_VERSION = 'v1' AND G.COVERAGE_VERIFIED
                  AND G.TOTAL_CHECKS = 9 AND G.PASSED_CHECKS = 9
                  AND G.FAILED_CHECKS = 0
                  AND G.OBSERVED_AT BETWEEN S.START_TIME AND CURRENT_TIMESTAMP()
                 THEN 1 END) AS PASS_COUNT
    FROM LAST_SUCCESS S LEFT JOIN DQ_GATE_HISTORY G
      ON G.PIPELINE_NAME = S.PIPELINE_NAME AND G.RUN_ID = S.RUN_ID
    GROUP BY S.PIPELINE_NAME, S.RUN_ID
), OVERDUE AS (
    SELECT DISTINCT PIPELINE_NAME FROM V_LONG_RUNNING_PIPELINES
), SIGNALS AS (
    SELECT R.PIPELINE_NAME, L.RUN_ID AS LAST_RUN_ID,
           L.STATUS AS LAST_RUN_STATUS, L.START_TIME AS LAST_RUN_TIME,
           L.RUNTIME_SECONDS, R.MAX_RUNTIME_MIN,
           DATEDIFF('minute', L.START_TIME, CURRENT_TIMESTAMP()) AS MINUTES_SINCE_LAST_RUN,
           R.EXPECTED_FREQUENCY_MIN, S.END_TIME AS LAST_SUCCESS_TIME,
           F.OBSERVED_AT AS FRESHNESS_OBSERVED_AT, F.FRESHNESS_STATUS, F.TARGET_LAG_SECONDS,
           S.RUN_ID AS DQ_CHECKED_RUN_ID,
           CASE WHEN NOT R.REQUIRES_DQ THEN 'NOT_APPLICABLE'
                WHEN COALESCE(D.GATE_COUNT,0) = 0 THEN 'UNKNOWN'
                WHEN D.GATE_COUNT <> 1 OR D.PASS_COUNT <> 1 THEN 'FAILED'
                ELSE 'PASSED' END AS DQ_STATUS,
           CASE
             WHEN R.EXPECTED_FREQUENCY_MIN IS NULL OR R.EXPECTED_FREQUENCY_MIN <= 0
                  OR R.MAX_RUNTIME_MIN IS NULL OR R.MAX_RUNTIME_MIN <= 0
                  OR (R.REQUIRES_FRESHNESS AND (R.MAX_TELEMETRY_AGE_MIN <= 0
                      OR R.FRESHNESS_SLO_MIN IS NULL OR R.FRESHNESS_SLO_MIN <= 0))
                  THEN 'INVALID_CONFIG'
             WHEN L.RUN_ID IS NULL THEN 'NEVER_RUN'
             WHEN L.RUNTIME_SECONDS IS NULL THEN 'INVALID_TELEMETRY'
             WHEN L.STATUS = 'FAILED' OR L.STATUS = 'PARTIAL' THEN 'PIPELINE_FAILURE'
             WHEN O.PIPELINE_NAME IS NOT NULL THEN 'LONG_RUNNING'
             WHEN M.RUN_STATUS IN ('MISSING_RUN','NEVER_RUN','INVALID_TELEMETRY')
                  THEN 'MISSING_RUN'
             WHEN S.END_TIME IS NULL THEN 'NO_SUCCESS'
             WHEN S.END_TIME > CURRENT_TIMESTAMP() THEN 'INVALID_TELEMETRY'
             WHEN S.END_TIME < DATEADD('minute', -R.EXPECTED_FREQUENCY_MIN * 2, CURRENT_TIMESTAMP())
                  THEN 'NO_RECENT_SUCCESS'
             WHEN R.REQUIRES_FRESHNESS AND COALESCE(F.FRESHNESS_STATUS,'UNKNOWN') <> 'HEALTHY'
                  THEN 'FRESHNESS_' || COALESCE(F.FRESHNESS_STATUS,'UNKNOWN')
             WHEN R.REQUIRES_DQ AND (COALESCE(D.GATE_COUNT,0) <> 1 OR COALESCE(D.PASS_COUNT,0) <> 1)
                  THEN 'DQ_FAILED_OR_UNKNOWN'
             WHEN L.STATUS = 'RUNNING' THEN 'RUNNING'
             WHEN L.STATUS = 'SKIPPED' THEN 'SKIPPED'
             WHEN L.END_TIME > DATEADD('minute', R.MAX_RUNTIME_MIN, L.START_TIME) THEN 'RUNTIME_SLO_BREACH'
             ELSE 'OK'
           END AS HEALTH_REASON
    FROM PIPELINE_REGISTRY R
    LEFT JOIN V_LATEST_PIPELINE_STATUS L ON R.PIPELINE_NAME = L.PIPELINE_NAME
    LEFT JOIN LAST_SUCCESS S ON R.PIPELINE_NAME = S.PIPELINE_NAME
    LEFT JOIN V_PIPELINE_FRESHNESS_STATUS F ON R.PIPELINE_NAME = F.PIPELINE_NAME
    LEFT JOIN DQ D ON S.PIPELINE_NAME = D.PIPELINE_NAME AND S.RUN_ID = D.RUN_ID
    LEFT JOIN V_MISSING_PIPELINE_RUNS M ON R.PIPELINE_NAME = M.PIPELINE_NAME
    LEFT JOIN OVERDUE O ON R.PIPELINE_NAME = O.PIPELINE_NAME
    WHERE R.ENABLED = TRUE
)
SELECT SIGNALS.*,
       CASE WHEN HEALTH_REASON = 'OK' THEN 'HEALTHY'
            WHEN HEALTH_REASON IN ('RUNNING','SKIPPED','RUNTIME_SLO_BREACH') THEN 'WARNING'
            ELSE 'CRITICAL' END AS HEALTH_STATUS
FROM SIGNALS;

SELECT * FROM V_PIPELINE_HEALTH ORDER BY PIPELINE_NAME;
```

The view reports a primary reason, while the freshness, DQ, missing-run and overdue views expose independent components. Never interpret an absent pipeline as healthy; compare registry coverage and freshness of the collector externally. Stream staleness, per-rule failures, actual publication evidence and cost remain separate required signals for a real deployment; add explicit collectors/gates for those rather than claiming the simplified view certifies every condition. For the synthetic CDC sample, the status is HEALTHY only during the configured run/freshness window after both the sample DQ and independent freshness observations exist. Other sample pipelines have no history and therefore appear critical.

## 89.31 SLA and SLO Definitions

Example operational objectives:

| Metric | Target |
|---|---:|
| Pipeline success rate | >= 99.5% |
| Data freshness | <= 15 minutes |
| CDC processing runtime | <= 5 minutes |
| DQ critical-rule success | 100% |
| Missing scheduled runs | 0 |

Do not choose thresholds simply because they are easy to monitor.

They should reflect business requirements and pipeline design.

## 89.32 Measure scheduled delivery compliance

Start with an independent calendar of due, eligible deliveries. Exclude future deadlines and approved maintenance before evaluating the period. Retain the original slot ID through retries. The synthetic example uses minutes after midnight in one reporting day.

```sql
WITH slots AS (
    SELECT 1 AS slot_id, 10 AS deadline_min
    UNION ALL SELECT 2, 20
    UNION ALL SELECT 3, 30
    UNION ALL SELECT 4, 40
), attempts AS (
    SELECT 1 AS slot_id, 'FAILED' AS outcome, 5 AS finished_min
    UNION ALL SELECT 1, 'SUCCESS', 10
    UNION ALL SELECT 2, 'SUCCESS', 22
    UNION ALL SELECT 4, 'FAILED', 39
), delivery AS (
    SELECT s.slot_id,
           CASE WHEN COUNT(a.slot_id) = 0 THEN 'NO_EVIDENCE'
                WHEN MAX(CASE WHEN a.outcome = 'SUCCESS'
                               AND a.finished_min <= s.deadline_min
                              THEN 1 ELSE 0 END) = 1 THEN 'ON_TIME'
                WHEN MAX(CASE WHEN a.outcome = 'SUCCESS'
                               AND a.finished_min > s.deadline_min
                              THEN 1 ELSE 0 END) = 1 THEN 'LATE'
                ELSE 'NO_CONFIRMED_SUCCESS' END AS slot_status
    FROM slots s LEFT JOIN attempts a ON s.slot_id = a.slot_id
    GROUP BY s.slot_id
)
SELECT COUNT(*) AS due_slots,
       COUNT(CASE WHEN slot_status = 'ON_TIME' THEN 1 END) AS on_time_slots,
       COUNT(CASE WHEN slot_status = 'LATE' THEN 1 END) AS late_slots,
       COUNT(CASE WHEN slot_status = 'NO_EVIDENCE' THEN 1 END) AS missing_slots,
       COUNT(CASE WHEN slot_status = 'NO_CONFIRMED_SUCCESS' THEN 1 END) AS unresolved_slots,
       ROUND(100.0 * COUNT(CASE WHEN slot_status = 'ON_TIME' THEN 1 END)
             / NULLIF(COUNT(*), 0), 2) AS on_time_pct
FROM delivery;
```

Slot 1 succeeds on retry exactly at its deadline. Slot 2 finishes late, slot 3 has no evidence and slot 4 fails. One of four due deliveries met the deadline, giving 25% compliance. The attempt failure rate in section 89.18 answers a different question.

Use validated publication timestamps and a unique pipeline plus slot identity in production. Confirm missing evidence against scheduler and collector heartbeats before declaring a missed execution. A verified calendar with zero eligible slots yields a NULL percentage and is not applicable. An unavailable calendar is unknown. Evaluate freshness separately across expected observation windows.

## 89.33 Alert Candidate View

Expose actionable conditions from the unified primary health reason:

```sql
CREATE VIEW V_PIPELINE_ALERTS AS
SELECT H.PIPELINE_NAME, H.HEALTH_REASON AS ALERT_TYPE,
       H.HEALTH_STATUS AS SEVERITY,
       'Inspect pipeline health: ' || H.HEALTH_REASON AS MESSAGE,
       H.LAST_RUN_ID AS RUN_ID, R.OWNER_TEAM,
       CURRENT_TIMESTAMP() AS OBSERVED_AT
FROM V_PIPELINE_HEALTH H
JOIN PIPELINE_REGISTRY R ON R.PIPELINE_NAME = H.PIPELINE_NAME
WHERE H.HEALTH_STATUS = 'CRITICAL'
   OR H.HEALTH_REASON = 'RUNTIME_SLO_BREACH';

SELECT * FROM V_PIPELINE_ALERTS;
```

This catches failed/partial runs, missing or invalid telemetry, expired runs, missing/failed DQ and freshness problems (including stale collection). For additional simultaneous conditions evaluate the independent component views; add authorized stream-staleness and cost detectors for deployment. A candidate view does not send alerts. Stable incident identity should be pipeline + condition (+ run/slot where appropriate), not OBSERVED_AT, which changes on every poll.

## 89.34 Alert delivery

Route alert candidates through a separately deployed notifier with approved destinations, deduplication, bounded retries and a queue for failed deliveries. Send recovery notifications after confirming service recovery. Test both delivery and resolution through an isolated route.

A collector can fail before the SQL view runs. Have an independent service check its last successful poll and the expected pipeline inventory. Raise a monitoring incident when the poll fails, the result is empty unexpectedly or required pipelines disappear.

## 89.35 Avoid Alert Noise

Do not alert on every transient anomaly.

Useful techniques include:

- require multiple consecutive failures when appropriate;
- separate warning and critical thresholds;
- suppress duplicate notifications;
- alert on SLO impact rather than every metric fluctuation;
- include pipeline owner and run identifier;
- automatically resolve alerts when health returns;
- maintain runbooks for actionable alerts.

An alert that nobody can act on is operational noise.

Never suppress mandatory DQ, unknown telemetry or data-loss signals merely to reduce noise. Use maintenance suppressions only with scope, owner, expiry and separate independent monitoring. A dead-man heartbeat should alert even if Snowflake cannot evaluate its own health view.

## 89.36 Pipeline Dashboard Dataset

Create a dashboard-ready view.

```sql
CREATE VIEW V_PIPELINE_DASHBOARD AS
SELECT
    R.PIPELINE_NAME,
    R.PIPELINE_TYPE,
    R.OWNER_TEAM,
    H.HEALTH_STATUS,
    H.HEALTH_REASON,
    H.LAST_SUCCESS_TIME,
    H.LAST_RUN_ID,
    H.DQ_CHECKED_RUN_ID,
    H.FRESHNESS_OBSERVED_AT,
    H.FRESHNESS_STATUS,
    H.TARGET_LAG_SECONDS,
    H.DQ_STATUS,
    L.STATUS AS LAST_RUN_STATUS,
    L.START_TIME AS LAST_RUN_TIME,
    L.RUNTIME_SECONDS,
    L.ROWS_READ,
    L.ROWS_INSERTED,
    L.ROWS_UPDATED,
    L.ROWS_DELETED,
    L.ROWS_REJECTED,
    R.EXPECTED_FREQUENCY_MIN,
    R.FRESHNESS_SLO_MIN,
    R.MAX_RUNTIME_MIN
FROM PIPELINE_REGISTRY R
LEFT JOIN V_PIPELINE_HEALTH H
    ON R.PIPELINE_NAME = H.PIPELINE_NAME
LEFT JOIN V_LATEST_PIPELINE_STATUS L
    ON R.PIPELINE_NAME = L.PIPELINE_NAME
WHERE R.ENABLED = TRUE;
```

This view can feed Snowsight or an approved external BI/monitoring platform.

Display the most recent telemetry observation timestamp/coverage from the freshness view and keep missing values as unknown. This dashboard is a dataset, not a deployed or tested Snowsight/BI dashboard.

## 89.37 Recommended Dashboard Panels

A useful pipeline dashboard should include:

| Panel | Purpose |
|---|---|
| Pipeline health | Current status |
| Last successful run | Detect stopped pipelines |
| Freshness lag | Detect stale data |
| Runtime trend | Detect performance degradation |
| Throughput trend | Detect processing slowdown |
| Failure count | Reliability |
| DQ failures | Data correctness |
| CDC backlog | Incremental processing health |
| Warehouse queue | Compute contention |
| Credit usage | Cost trend |

Avoid dashboards with dozens of metrics that do not support an operational decision.

## 89.38 Failure Injection Test

Observability must be tested, not assumed.

Simulate a pipeline failure:

```sql
SET TEST_RUN_ID = UUID_STRING();

INSERT INTO PIPELINE_RUN_HISTORY (
    RUN_ID,
    PIPELINE_NAME,
    START_TIME,
    END_TIME,
    STATUS,
    ERROR_CODE,
    ERROR_MESSAGE
)
VALUES (
    $TEST_RUN_ID,
    'CUSTOMER_CDC',
    CURRENT_TIMESTAMP(),
    CURRENT_TIMESTAMP(),
    'FAILED',
    'TEST_FAILURE',
    'Synthetic failure generated for observability validation'
);
```

Verify:

```sql
SELECT *
FROM V_PIPELINE_HEALTH
WHERE PIPELINE_NAME = 'CUSTOMER_CDC';
```

Expected result:

```text
HEALTH_STATUS = CRITICAL
```

Then verify the alert view:

```sql
SELECT *
FROM V_PIPELINE_ALERTS
WHERE PIPELINE_NAME = 'CUSTOMER_CDC';
```

Run these synthetic tests only in the independent monitoring lab. Ensure the failure attempt starts after the original sample run (verify its start timestamp is strictly later before interpreting the latest row). Verify the specific ALERT_TYPE = PIPELINE_FAILURE, not merely any critical alert. No actual pipeline or production notification is changed.

## 89.39 Missing-Run Test

Insert an intentionally old successful run for a test pipeline.

```sql
INSERT INTO PIPELINE_REGISTRY (
    PIPELINE_NAME,
    PIPELINE_TYPE,
    OWNER_TEAM,
    EXPECTED_FREQUENCY_MIN,
    FRESHNESS_SLO_MIN,
    MAX_RUNTIME_MIN
)
VALUES (
    'OBSERVABILITY_TEST',
    'TEST',
    'DATA_PLATFORM',
    5,
    10,
    5
);

INSERT INTO PIPELINE_RUN_HISTORY (
    RUN_ID,
    PIPELINE_NAME,
    START_TIME,
    END_TIME,
    STATUS
)
VALUES (
    UUID_STRING(),
    'OBSERVABILITY_TEST',
    DATEADD('minute', -30, CURRENT_TIMESTAMP()),
    DATEADD('minute', -29, CURRENT_TIMESTAMP()),
    'SUCCESS'
);
```

Verify:

```sql
SELECT *
FROM V_MISSING_PIPELINE_RUNS
WHERE PIPELINE_NAME = 'OBSERVABILITY_TEST';
```

Expected:

```text
RUN_STATUS = MISSING_RUN
```

Use a fresh test name on each exercise or reset the synthetic test dataset under approval; never insert duplicate registry keys. The test pipeline is intentionally missing freshness/DQ evidence as well, so check the specific MISSING_RUN signal.

## 89.40 Long-Running Test

```sql
INSERT INTO PIPELINE_RUN_HISTORY (
    RUN_ID,
    PIPELINE_NAME,
    START_TIME,
    STATUS
)
VALUES (
    UUID_STRING(),
    'OBSERVABILITY_TEST',
    DATEADD('minute', -20, CURRENT_TIMESTAMP()),
    'RUNNING'
);
```

Verify:

```sql
SELECT *
FROM V_LONG_RUNNING_PIPELINES
WHERE PIPELINE_NAME = 'OBSERVABILITY_TEST';
```

The test pipeline should appear because its runtime exceeds the configured five-minute maximum.

Verify LONG_RUNNING as primary health reason and alert type. This is a fabricated RUNNING telemetry row, not an executing Snowflake query; do not attempt to cancel any workload. Also test a fresh success with no/failed DQ evidence, missing freshness observation, stale collector sample, future watermark, and unknown terminal status. None should become HEALTHY.

## 89.41 Incident Troubleshooting Workflow

When a Snowflake pipeline incident occurs, investigate in this order.

### Step 1 — Confirm Impact

```sql
SELECT *
FROM V_PIPELINE_HEALTH
WHERE HEALTH_STATUS <> 'HEALTHY';
```

Determine:

- affected pipeline;
- last success;
- current status;
- freshness impact;
- downstream impact.

### Step 2 — Check Recent Runs

```sql
SELECT *
FROM V_PIPELINE_RUNS
WHERE PIPELINE_NAME = '<pipeline>'
ORDER BY START_TIME DESC
LIMIT 20;
```

Look for repeated failures, increasing runtime, and unusual row counts.

### Step 3 — Check Task History

```sql
SELECT DATABASE_NAME, SCHEMA_NAME, NAME, STATE, QUERY_ID, ERROR_CODE, SCHEDULED_TIME
FROM TABLE(
    INFORMATION_SCHEMA.TASK_HISTORY(
        SCHEDULED_TIME_RANGE_START => DATEADD('hour', -4, CURRENT_TIMESTAMP()),
        SCHEDULED_TIME_RANGE_END => CURRENT_TIMESTAMP(),
        RESULT_LIMIT => 100
    )
)
ORDER BY SCHEDULED_TIME DESC;
```

### Step 4 — Capture Query IDs

Use the failed task or pipeline run to identify the relevant Snowflake query IDs.

### Step 5 — Inspect Query Behavior

Check:

```text
execution time
queue time
bytes scanned
partitions scanned
spill
errors
warehouse
```

### Step 6 — Check CDC State

Inspect streams and backlog indicators.

### Step 7 — Check Data Quality

Confirm whether bad data caused processing to stop or whether invalid data was published.

### Step 8 — Check Warehouse Pressure

Review load history and queuing.

### Step 9 — Check Cost Regression

Determine whether a recent change increased warehouse consumption.

### Step 10 — Recover and Validate

After remediation:

1. replay or restart safely;
2. confirm successful processing;
3. validate source-to-target counts;
4. validate DQ rules;
5. verify freshness;
6. confirm backlog clears;
7. confirm alerts resolve.

Check official service health and recent telemetry first; delayed metering/Account Usage supports later RCA. Confirm original transaction outcome before retry, particularly when process status is missing or disconnected. Keep evidence sanitized and do not issue destructive recovery actions solely from a monitoring view.

## 89.42 Troubleshooting Matrix

| Symptom | Likely Area | Check |
|---|---|---|
| Pipeline failed | SQL/task/procedure | Run history + task history |
| Pipeline never started | Scheduler/task state | Task history |
| Data stale | Missing run/backlog | Freshness + stream |
| Runtime increasing | Query/warehouse | Query history + load history |
| Low throughput | Query/data volume | Runtime and row metrics |
| CDC behind | Stream/task | Stream state + task history |
| Data incorrect | DQ/transformation | DQ history |
| High credits | Warehouse/query | Metering + query history |
| Query queued | Warehouse contention | Warehouse load history |
| Stream stale | Retention/consumer outage | SHOW STREAMS |

## 89.43 Operational Runbook — Pipeline Failure

When a pipeline fails:

```text
1. Identify pipeline and RUN_ID.
2. Record incident start time.
3. Determine last successful execution.
4. Check the error code and restrict detailed messages to authorized responders.
5. Capture QUERY_ID.
6. Review task history.
7. Review query history.
8. Check warehouse load/queueing.
9. Check stream/backlog state for CDC pipelines.
10. Check DQ failures.
11. Determine whether replay is safe.
12. Fix the underlying issue.
13. Re-run/replay using the pipeline's idempotent recovery procedure.
14. Validate counts and DQ.
15. Confirm freshness is restored.
16. Confirm monitoring returns to healthy.
17. Document cause, impact, remediation, and prevention.
```

Never blindly restart a CDC pipeline without understanding its replay and idempotency behavior.

## 89.44 Operational Runbook — Freshness Breach

```text
1. Confirm the freshness breach.
2. Determine source maximum event timestamp.
3. Determine target maximum event timestamp.
4. Check whether ingestion is delayed.
5. Check whether CDC processing is delayed.
6. Check stream state.
7. Check task history.
8. Check warehouse queuing.
9. Check failed DQ gates.
10. Recover the blocked stage.
11. Verify backlog drains.
12. Confirm freshness returns within SLO.
```

Freshness monitoring helps identify the affected stage instead of treating the entire pipeline as one black box.

## 89.45 Operational Runbook — Cost Spike

```text
1. Identify the warehouse with increased credits.
2. Compare usage against the historical baseline.
3. Identify queries executed during the spike.
4. Check bytes scanned and runtime.
5. Check query frequency.
6. Check warehouse size changes.
7. Check auto-suspend behavior.
8. Check retry loops or repeated failed jobs.
9. Check unexpected backfills.
10. Optimize or stop the responsible workload if appropriate.
11. Confirm credit consumption returns to baseline.
```

Do not resize a warehouse based only on credit usage. First identify the workload causing the increase.

Use the actual warehouse, cluster event history, and query-level attribution where available. Separate billed credits from gross usage and include serverless costs. Coordinate any scaling or suspension with owners; verify cost after complete metering windows.

## 89.46 Observability Retention

Custom telemetry should have an explicit retention policy.

Example:

```sql
-- Authorized retention job only, after aggregation and audit approval:
-- DELETE FROM PIPELINE_RUN_HISTORY
-- WHERE END_TIME < DATEADD('day', -90, CURRENT_TIMESTAMP())
--   AND STATUS IN ('SUCCESS','FAILED','PARTIAL','SKIPPED');
```

For longer-term analysis, aggregate detailed telemetry before deleting it.

Example strategy:

```text
Raw run history       -> 90 days
Hourly aggregates     -> 1 year
Daily SLA/SLO metrics -> multiple years if required
```

Retention should reflect operational, compliance, and cost requirements.

Never purge pending RUNNING/unknown attempts simply because they started long ago; investigate and reconcile them first. Preserve linked DQ evidence and scheduled SLA aggregates, honor legal holds, and test deletion scope in a lab. Coordinate data retention with policy owners.

## 89.47 Security and RBAC

Monitoring data can expose:

- query text;
- object names;
- user names;
- operational errors;
- workload patterns;
- cost information.

Use least privilege.

A production model might separate roles such as:

```text
PIPELINE_RUNTIME_ROLE
PIPELINE_MONITOR_ROLE
PIPELINE_ADMIN_ROLE
COST_OBSERVER_ROLE
```

Do not grant broad account-level metadata access merely to support a dashboard.

Grant runtime telemetry writers only required INSERT/UPDATE on scoped tables, monitoring roles SELECT on sanitized views and necessary metadata privileges, and cost observers appropriate cost view access. Restrict raw error text, user names, query text and source identifiers. Separate installation/change authority from runtime. Avoid granting ACCOUNTADMIN or unrestricted imported privileges merely for routine dashboard access.

## 89.48 Production Design Principles

### Principle 1 — Monitor outcomes

A running warehouse does not prove that fresh, correct data reached consumers.

### Principle 2 — Preserve identifiers

Capture:

```text
RUN_ID
QUERY_ID
PIPELINE_NAME
TASK_NAME
WAREHOUSE_NAME
```

These connect telemetry during troubleshooting.

### Principle 3 — Separate detection from notification

Views and queries should identify problems independently of Slack, email, or paging integrations.

### Principle 4 — Measure trends

Runtime, throughput, and cost regressions often appear gradually.

### Principle 5 — Test monitoring failures

Inject controlled failures so you know the observability system actually detects them.

### Principle 6 — Make alerts actionable

Every critical alert should have:

```text
owner
severity
impact
runbook
recovery path
```

## 89.49 Production Acceptance Test

The project is complete only when all of the following are validated.

### Pipeline Telemetry

- [ ] Every pipeline has a registry entry.
- [ ] Every execution receives a unique `RUN_ID`.
- [ ] Start and completion status are recorded.
- [ ] Failed executions preserve error details.
- [ ] Query IDs are captured where applicable.
- [ ] Row-processing metrics are recorded.

### Reliability

- [ ] Latest pipeline status is visible.
- [ ] Missing runs are detected.
- [ ] Long-running executions are detected.
- [ ] Failure rate can be calculated.

### Freshness

- [ ] Source freshness is measurable.
- [ ] Target freshness is measurable.
- [ ] Freshness SLO breaches are detected.

### CDC

- [ ] Stream state is observable.
- [ ] Backlog can be investigated.
- [ ] Stream staleness risk is monitored.

### Data Quality

- [ ] Critical DQ failures are visible.
- [ ] Invalid data cannot appear healthy simply because SQL completed successfully.

### Performance

- [ ] Runtime trends are available.
- [ ] Throughput trends are available.
- [ ] Query history can be correlated with pipeline runs.
- [ ] Warehouse queueing can be investigated.

### Cost

- [ ] Warehouse credit usage is measurable.
- [ ] Daily cost trends are available.
- [ ] Cost spikes can be correlated with workloads.

### Alerting

- [ ] Failure conditions produce alert candidates.
- [ ] Missing runs produce alert candidates.
- [ ] Long-running jobs produce alert candidates.
- [ ] Alerts map to an owner and runbook.

### Recovery

- [ ] Synthetic failure test succeeds.
- [ ] Missing-run test succeeds.
- [ ] Long-running test succeeds.
- [ ] Recovery returns pipeline health to normal.

Acceptance requires actual observed outcomes: healthy baseline, pipeline failure, missing and overdue run, missing/failed DQ, stale/missing/future timestamp, skipped/no-change behavior, cost data delay, alert delivery and dead-man heartbeat. Restore healthy telemetry with a new successful attempt and correlated PASS plus fresh sample; do not delete failure evidence to turn the dashboard green. Live task/stream monitoring and alert delivery are separate from the synthetic views.

## 89.50 Verify recovery without erasing history

After the failure in section 89.38, create a later synthetic success for CUSTOMER_CDC. Keep the original failure row. Confirm the current database and schema first. Run this in the isolated sandbox with no open transaction. Use fresh IDs on each exercise.

```sql
SET RECOVERY_RUN = UUID_STRING();
SET RECOVERY_CANDIDATE = UUID_STRING();
SET RECOVERY_TS = CURRENT_TIMESTAMP();

SELECT COUNT(*) AS conflicting_starts
FROM PIPELINE_RUN_HISTORY
WHERE pipeline_name = 'CUSTOMER_CDC' AND start_time >= $RECOVERY_TS;
```

Require zero conflicting starts. Execute the following inserts in the same session, stopping on any failure. The synthetic timestamps represent a short, successful heartbeat with no measured processing duration.

```sql
BEGIN TRANSACTION;

INSERT INTO PIPELINE_RUN_HISTORY
    (run_id, candidate_id, pipeline_name, start_time, end_time, status)
VALUES ($RECOVERY_RUN, $RECOVERY_CANDIDATE, 'CUSTOMER_CDC',
        $RECOVERY_TS, $RECOVERY_TS, 'SUCCESS');

INSERT INTO DQ_GATE_HISTORY
VALUES ('CUSTOMER_CDC', $RECOVERY_RUN, $RECOVERY_CANDIDATE, UUID_STRING(),
        'v1', $RECOVERY_TS, 'PASSED', 9, 9, 0, TRUE);

INSERT INTO PIPELINE_FRESHNESS
VALUES (UUID_STRING(), 'CUSTOMER_CDC', $RECOVERY_TS,
        DATEADD('minute', -1, $RECOVERY_TS), DATEADD('minute', -2, $RECOVERY_TS));

SELECT pipeline_name, last_run_id, health_status, health_reason,
       freshness_status, dq_status
FROM V_PIPELINE_HEALTH WHERE pipeline_name = 'CUSTOMER_CDC';
```

Require one row with the recovery attempt ID, HEALTHY, OK, HEALTHY and PASSED in the respective fields. On failure or mismatch, issue `ROLLBACK;` in this session. If all three inserts affected one row each and the check passed, issue `COMMIT;` and verify the committed result again.

```sql
SELECT * FROM V_PIPELINE_DASHBOARD ORDER BY pipeline_name;
SELECT * FROM V_PIPELINE_ALERTS ORDER BY pipeline_name;
SELECT * FROM V_MISSING_PIPELINE_RUNS;
SELECT * FROM V_LONG_RUNNING_PIPELINES;
SELECT run_id, status, start_time FROM V_PIPELINE_RUNS
WHERE pipeline_name = 'CUSTOMER_CDC' ORDER BY start_time DESC LIMIT 10;
```

Expect the CDC alert to clear while the earlier failed run stays visible. CUSTOMER_INGESTION and CUSTOMER_DQ remain critical without telemetry. The fabricated overdue attempt for OBSERVABILITY_TEST also remains visible if you ran section 89.40. Never cancel a real query to clear a synthetic row. Save evidence and clean up only verified lab resources after testing.

## 89.51 What the lab demonstrates

You built a registry, attempt history, freshness and quality checks, alert candidates and a dashboard dataset. These demonstrate how missing evidence can change a health decision. Connecting actual pipelines, testing notification delivery and verifying the independent heartbeat remain deployment work. The sample does not certify a production service.

## 89.52 Key Takeaways

1. Pipeline observability must measure **data outcomes**, not only compute availability.
2. A successful task does not guarantee fresh or correct data.
3. `RUN_ID` and Snowflake `QUERY_ID` provide critical correlation during incidents.
4. Monitor runtime, throughput, freshness, backlog, correctness, reliability, and cost together.
5. Use near-real-time metadata sources for active troubleshooting and understand latency in Account Usage views.
6. CDC pipelines require explicit stream and staleness monitoring.
7. Cost regressions are operational regressions too.
8. Alerts should represent actionable conditions tied to owners and runbooks.
9. Observability must be validated through controlled failure injection.
10. Recovery is complete only after pipeline health, freshness, backlog, and data quality return to expected levels.

## Official references

- [TASK_HISTORY](https://docs.snowflake.com/en/sql-reference/functions/task_history)
- [Query history](https://docs.snowflake.com/en/sql-reference/account-usage/query_history)
- [Warehouse load history](https://docs.snowflake.com/en/sql-reference/account-usage/warehouse_load_history)
- [Warehouse metering history](https://docs.snowflake.com/en/sql-reference/account-usage/warehouse_metering_history)
- [Query attribution history](https://docs.snowflake.com/en/sql-reference/account-usage/query_attribution_history)
- [Metering daily history](https://docs.snowflake.com/en/sql-reference/account-usage/metering_daily_history)
- [Stream management](https://docs.snowflake.com/en/user-guide/streams-manage)
- [SYSTEM$STREAM_HAS_DATA](https://docs.snowflake.com/en/sql-reference/functions/system_stream_has_data)
- [SYSTEM$STREAM_BACKLOG](https://docs.snowflake.com/en/sql-reference/functions/system_stream_backlog)
- [Transactions](https://docs.snowflake.com/en/sql-reference/transactions)
- [COUNT_IF](https://docs.snowflake.com/en/sql-reference/functions/count_if)
- [Recent query history](https://docs.snowflake.com/en/sql-reference/functions/query_history)

## Chapter navigation

[Previous — Data quality and validation](88-snowflake-data-quality-validation-project.md) · [Next — Production pipeline reliability and recovery](90-snowflake-production-pipeline-reliability-recovery-project.md)
