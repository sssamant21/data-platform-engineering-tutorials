# Chapter 89 — Snowflake Pipeline Observability & Monitoring Project

## 1. Project Goal

Build a production-ready observability framework for Snowflake data pipelines.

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

---

## 2. Target Architecture

```text
Source / Landing
      |
      v
Ingestion Pipeline
      |
      v
CDC / Incremental Processing
      |
      v
Curated Tables
      |
      +--------------------+
      |                    |
      v                    v
Data Quality          Pipeline Metrics
      |                    |
      +---------+----------+
                |
                v
       Observability Schema
                |
        +-------+-------+
        |               |
        v               v
 Monitoring Views   Alert Queries
        |               |
        +-------+-------+
                |
                v
          SRE / DBRE
```

We will combine custom telemetry with Snowflake operational metadata.

This chapter is a standalone synthetic monitoring lab. It does not create the actual ingestion, CDC or DQ pipelines, nor send external notifications. Integrations are illustrative adapters with explicit prerequisites. For production, use independent scheduler/collector heartbeat, durable telemetry and an alert delivery path that survives pipeline failure.

---

## 3. Observability Dimensions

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

---

## 4. Create the Project Environment

```sql
USE ROLE SYSADMIN;

CREATE DATABASE IF NOT EXISTS PIPELINE_LAB;
CREATE SCHEMA IF NOT EXISTS PIPELINE_LAB.OBSERVABILITY;

CREATE WAREHOUSE IF NOT EXISTS PIPELINE_MONITOR_WH
    WAREHOUSE_SIZE = 'XSMALL'
    AUTO_SUSPEND = 60
    AUTO_RESUME = TRUE
    INITIALLY_SUSPENDED = TRUE;

USE WAREHOUSE PIPELINE_MONITOR_WH;
USE DATABASE PIPELINE_LAB;
USE SCHEMA OBSERVABILITY;
```

For production, use your organization's role hierarchy rather than routinely operating as `SYSADMIN`.

Use a fresh uniquely named authorized sandbox, substitute names consistently, and verify account/region/role. SYSADMIN is a setup example only, not a dashboard runtime identity. Use bounded credits and synthetic telemetry; do not deploy these views over shared production monitoring objects. Account Usage and task history queries require separately authorized visibility.

---

## 5. Pipeline Registry

Create a registry containing the pipelines we want to monitor.

```sql
CREATE TABLE PIPELINE_REGISTRY (
    PIPELINE_NAME          VARCHAR,
    PIPELINE_TYPE          VARCHAR,
    OWNER_TEAM             VARCHAR,
    EXPECTED_FREQUENCY_MIN NUMBER,
    FRESHNESS_SLO_MIN      NUMBER,
    MAX_RUNTIME_MIN        NUMBER,
    ENABLED                BOOLEAN DEFAULT TRUE,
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

---

## 6. Pipeline Run History

Create a central table for pipeline executions.

```sql
CREATE TABLE PIPELINE_RUN_HISTORY (
    RUN_ID              VARCHAR,
    PIPELINE_NAME       VARCHAR,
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

---

## 7. Record Pipeline Start

Generate a run identifier before processing.

```sql
SET RUN_ID = UUID_STRING();

INSERT INTO PIPELINE_RUN_HISTORY (
    RUN_ID,
    PIPELINE_NAME,
    START_TIME,
    STATUS,
    WAREHOUSE_NAME
)
VALUES (
    $RUN_ID,
    'CUSTOMER_CDC',
    CURRENT_TIMESTAMP(),
    'RUNNING',
    CURRENT_WAREHOUSE()
);
```

The same `RUN_ID` should follow the pipeline through processing, validation, and incident investigation.

This is synthetic telemetry using a dedicated session, with no open pipeline transaction. In production, commit a start/heartbeat record independently so it remains visible during processing, or use an external orchestrator. Do not perform an incidental COMMIT of business DML just to publish telemetry. Hold a durable execution claim and create one run record per attempt.

---

## 8. Record Successful Completion

After processing completes:

```sql
UPDATE PIPELINE_RUN_HISTORY
SET
    END_TIME = CURRENT_TIMESTAMP(),
    STATUS = 'SUCCESS',
    ROWS_READ = 10000,
    ROWS_INSERTED = 500,
    ROWS_UPDATED = 9200,
    ROWS_DELETED = 300
WHERE RUN_ID = $RUN_ID
  AND STATUS = 'RUNNING';
```

Runtime can be derived from `START_TIME` and `END_TIME` rather than stored independently.

The counters above are fabricated demo values. Update exactly one active run; if zero/multiple records match, fail monitoring validation. In production only write SUCCESS when the durable target commit and applicable reconciliation/DQ gates are known to have passed. Record query IDs and actual affected rows immediately; don't mark ambiguous commit or telemetry failure as success. Preserve retries under fresh attempt IDs.

---

## 9. Record Pipeline Failure

A failure must be recorded outside a transaction that will be rolled back. For a procedure that controls its own transaction, first roll back its business DML (and stream consumption if applicable), then write failure telemetry in a separate committed scope. For an external orchestrator use its independent telemetry session. Example fragment, not a standalone SQL statement:

```sql
-- Within a Snowflake Scripting exception handler, after
-- confirming the procedure owns the active transaction:
-- V_ERROR_CODE := SQLCODE;
-- ROLLBACK;
-- BEGIN TRANSACTION;
-- UPDATE PIPELINE_RUN_HISTORY
-- SET END_TIME = CURRENT_TIMESTAMP(), STATUS = 'FAILED',
--     ERROR_CODE = TO_VARCHAR(:V_ERROR_CODE),
--     ERROR_MESSAGE = 'Processing failed; inspect restricted query history'
-- WHERE RUN_ID = :V_RUN_ID AND STATUS = 'RUNNING';
-- COMMIT;
-- RAISE;
```

The start record must already be durable. Capture the exception code before other SQL, check one-row update and rethrow. Never issue an unconditional ROLLBACK of a caller's transaction scope. Do not store raw SQLERRM or PHI in shared telemetry. If commit outcome is unknown, reconcile durable target and audit state before retrying; if failure logging itself fails, alert on missing/stale telemetry. See Chapter 87 for scoped transactional CDC.

---

## 10. Pipeline Runtime View

Create a reusable monitoring view.

```sql
CREATE VIEW V_PIPELINE_RUNS AS
SELECT
    RUN_ID,
    PIPELINE_NAME,
    START_TIME,
    END_TIME,
    STATUS,
    DATEDIFF('second', START_TIME, COALESCE(END_TIME, CURRENT_TIMESTAMP()))
        AS RUNTIME_SECONDS,
    ROWS_READ,
    ROWS_INSERTED,
    ROWS_UPDATED,
    ROWS_DELETED,
    ROWS_REJECTED,
    ERROR_CODE,
    ERROR_MESSAGE,
    QUERY_ID,
    WAREHOUSE_NAME
FROM PIPELINE_RUN_HISTORY;
```

Query it:

```sql
SELECT *
FROM V_PIPELINE_RUNS
ORDER BY START_TIME DESC;
```

Running duration advances with current time, but a finished run must have a valid end time. An invalid terminal row (missing end, end before start, future timestamp) is telemetry corruption, not a healthy run. Runtime as displayed includes wall-clock pipeline work; it is not warehouse execution time or billed duration.

---

## 11. Latest Pipeline Status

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

Check all pipelines:

```sql
SELECT
    PIPELINE_NAME,
    STATUS,
    START_TIME,
    END_TIME,
    RUNTIME_SECONDS,
    ERROR_MESSAGE
FROM V_LATEST_PIPELINE_STATUS
ORDER BY PIPELINE_NAME;
```

RUN_ID is a deterministic tie-breaker, not a chronological sequence; use an authoritative attempt sequence when simultaneous starts are meaningful. The latest-run view only contains pipelines with history; the registry-driven health view includes never-run pipelines. Monitor last successful completion separately from latest attempt.

---

## 12. Freshness Monitoring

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

---

## 13. Freshness SLO View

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

---

## 14. Detect Missing Pipeline Runs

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

---

## 15. Long-Running Pipeline Detection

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

---

## 16. Throughput Monitoring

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
ORDER BY START_TIME DESC;
```

A pipeline may remain successful while throughput steadily degrades. That makes throughput a valuable early-warning signal.

---

## 17. Throughput Baseline

Create a rolling baseline.

```sql
SELECT
    PIPELINE_NAME,
    AVG(ROWS_READ / NULLIF(RUNTIME_SECONDS, 0)) AS AVG_ROWS_PER_SECOND,
    MEDIAN(ROWS_READ / NULLIF(RUNTIME_SECONDS, 0)) AS MEDIAN_ROWS_PER_SECOND
FROM V_PIPELINE_RUNS
WHERE STATUS = 'SUCCESS'
  AND START_TIME >= DATEADD('day', -7, CURRENT_TIMESTAMP())
GROUP BY PIPELINE_NAME;
```

Compare current throughput with historical behavior before concluding that a pipeline is slow.

Calculate only for successful runs with known counts and positive durations; exclude NULL/invalid durations and compare equivalent data volume, cache state and workload. The average of per-run rates weights each run equally; total rows divided by total run seconds weights by runtime. Record sample counts.

---

## 18. Failure Rate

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

---

## 19. Snowflake Task Monitoring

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
    ERROR_MESSAGE,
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

---

## 20. Failed Tasks

```sql
SELECT
    NAME,
    STATE,
    SCHEDULED_TIME,
    QUERY_ID,
    ERROR_CODE,
    ERROR_MESSAGE
FROM TABLE(
    INFORMATION_SCHEMA.TASK_HISTORY(
        SCHEDULED_TIME_RANGE_START => DATEADD('hour', -24, CURRENT_TIMESTAMP()),
        SCHEDULED_TIME_RANGE_END => CURRENT_TIMESTAMP(),
        ERROR_ONLY => TRUE,
        RESULT_LIMIT => 1000
    )
)
WHERE STATE = 'FAILED'
ORDER BY SCHEDULED_TIME DESC;
```

Capture the `QUERY_ID`; it is one of the most useful identifiers during Snowflake incident analysis.

ERROR_ONLY narrows the function results; WHERE STATE = 'FAILED' is still a failed-state view, not a complete view of canceled/skipped/timed-out outcomes. Keep raw ERROR_MESSAGE access restricted and capture sanitized error codes for dashboards.

---

## 21. Task Runtime Analysis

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

---

## 22. Stream Backlog Monitoring

For CDC pipelines, monitor whether a stream contains unconsumed change records.

```sql
-- Example only; substitute the actual authorized stream from Chapter 87.
-- SELECT SYSTEM$STREAM_HAS_DATA('DAP.L1.EMPI_SOURCE_STREAM');
```

This returns whether the stream currently contains change data.

It does **not** tell you the exact backlog size.

When operationally safe, a stream can also be queried to inspect pending records:

```sql
-- SELECT COUNT(*) AS PENDING_CHANGE_ROWS
-- FROM DAP.L1.EMPI_SOURCE_STREAM;
```

Remember that stream semantics and consumption are transaction-dependent. Monitoring queries should be designed so they do not accidentally alter pipeline behavior.

The lab does not create this stream. For an authorized existing stream, SYSTEM$STREAM_HAS_DATA is a boolean hint and can return true for zero net rows; SELECT does not advance the stream offset. COUNT can be expensive and returns delta records, not upstream event count or exact processing lag. SYSTEM$STREAM_BACKLOG can provide estimated changes by source table version where supported; do not consume/discard data solely to inspect backlog. See Chapter 87 for correct transactional consumption.

---

## 23. Stream Staleness Risk

Inspect stream metadata.

```sql
SHOW STREAMS IN DATABASE PIPELINE_LAB;
```

Then inspect the result if needed:

```sql
SELECT *
FROM TABLE(RESULT_SCAN(LAST_QUERY_ID()));
```

Pay particular attention to stream staleness metadata such as `stale_after`.

A stream that is not consumed before its retention window is exceeded can become stale and may require recreation or pipeline recovery.

STALE_AFTER is a predicted boundary, not guaranteed recoverability. If stale, preserve the old offset/evidence where possible; stop normal processing and recover from a durable source or aligned snapshot before creating a stream at a validated boundary. Never recreate a live stream just to clear the alert. RESULT_SCAN(LAST_QUERY_ID()) must immediately follow SHOW in the same session.

---

## 24. Query History for Pipeline Investigation

```sql
SELECT
    QUERY_ID,
    QUERY_TEXT,
    USER_NAME,
    ROLE_NAME,
    WAREHOUSE_NAME,
    START_TIME,
    END_TIME,
    TOTAL_ELAPSED_TIME,
    EXECUTION_STATUS,
    ERROR_CODE,
    ERROR_MESSAGE
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE START_TIME >= DATEADD('hour', -2, CURRENT_TIMESTAMP())
  AND WAREHOUSE_NAME = 'PIPELINE_MONITOR_WH'
ORDER BY START_TIME DESC;
```

For very recent queries, Information Schema query-history functions can be preferable because Account Usage has latency.

ACCOUNT_USAGE.QUERY_HISTORY can lag up to 45 minutes; use recent Information Schema functions and Snowsight, subject to access/result limits, for current impact. The example warehouse filter is suitable for monitoring workload queries only, not necessarily ingestion or CDC. Correlate actual pipeline query IDs, source task/run and dedicated warehouse or query tags. Do not expose QUERY_TEXT or raw ERROR_MESSAGE in broad dashboards; redact sensitive values.

---

## 25. Query Performance Signals

Useful fields from query history include:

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
    EXECUTION_TIME,
    QUEUED_OVERLOAD_TIME,
    BYTES_SCANNED,
    BYTES_SPILLED_TO_LOCAL_STORAGE,
    BYTES_SPILLED_TO_REMOTE_STORAGE
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE START_TIME >= DATEADD('hour', -6, CURRENT_TIMESTAMP())
  AND WAREHOUSE_NAME = 'PIPELINE_MONITOR_WH'
ORDER BY TOTAL_ELAPSED_TIME DESC;
```

This helps distinguish execution cost from queuing, scanning, and spill-related symptoms.

Timing values are milliseconds; add compilation, provisioning, repair and TRANSACTION_BLOCKED_TIME where appropriate. Queue, blocking and execution require different remediation. BYTES_SCANNED and partition metrics reflect query behavior, not billed warehouse CPU time.

---

## 26. Warehouse Load Monitoring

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
  AND WAREHOUSE_NAME = 'PIPELINE_MONITOR_WH'
ORDER BY START_TIME DESC;
```

Repeated queuing can indicate concurrency pressure or warehouse-sizing issues.

Historical warehouse load may lag up to three hours and has five-minute intervals. AVG_RUNNING and queue fields represent query-state time divided by interval duration (average concurrent activity), not CPU percentage. Use recent authorized warehouse load history and application signals for active incident triage.

---

## 27. Warehouse Credit Monitoring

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
  AND WAREHOUSE_NAME = 'PIPELINE_MONITOR_WH'
ORDER BY START_TIME DESC;
```

Cost observability belongs beside performance observability.

A faster pipeline is not automatically better if its compute consumption increases disproportionately.

Hourly warehouse metering includes idle compute and is delayed up to three hours, with cloud-services fields up to six hours. CREDITS_USED includes gross cloud services before daily billing adjustments; do not treat it as net invoice cost. Warehouse metering does not include every serverless workload. Use METERING_DAILY_HISTORY and approved service-specific views/contract rates to reconcile billed cost.

---

## 28. Daily Credit Trend

```sql
SELECT
    DATE_TRUNC('day', START_TIME) AS USAGE_DAY,
    WAREHOUSE_NAME,
    SUM(CREDITS_USED) AS TOTAL_CREDITS
FROM SNOWFLAKE.ACCOUNT_USAGE.WAREHOUSE_METERING_HISTORY
WHERE START_TIME >= DATEADD('day', -30, CURRENT_TIMESTAMP())
GROUP BY 1, 2
ORDER BY 1 DESC, 2;
```

Use trends rather than isolated credit values when investigating cost regressions.

For pipeline-level cost where warehouses are shared, use query-tag/ID attribution through QUERY_ATTRIBUTION_HISTORY (delayed, excludes unallocated idle time and other service charges), plus an explicit idle allocation policy. Do not count all warehouse credits for every pipeline or add attributed credits on top of metered totals. Use complete reporting windows and comparable workload volumes.

---

## 29. Data Quality Integration

Chapter 88 actually creates DQ.VALIDATION_RUNS and DQ.VALIDATION_RESULTS, not DATA_QUALITY.DQ_VALIDATION_HISTORY. Use a small local adapter table so the standalone observability lab is executable without the other projects:

```sql
CREATE TABLE DQ_GATE_HISTORY (
    PIPELINE_NAME VARCHAR NOT NULL,
    RUN_ID VARCHAR NOT NULL,
    DQ_RUN_ID VARCHAR NOT NULL,
    OBSERVED_AT TIMESTAMP_LTZ NOT NULL,
    GATE_STATUS VARCHAR NOT NULL,
    EXPECTED_CHECKS NUMBER NOT NULL,
    TOTAL_CHECKS NUMBER,
    PASSED_CHECKS NUMBER,
    FAILED_CHECKS NUMBER
);

-- Synthetic gate evidence for the run created in Sections 7-8.
INSERT INTO DQ_GATE_HISTORY
VALUES ('CUSTOMER_CDC', $RUN_ID, UUID_STRING(), CURRENT_TIMESTAMP(),
        'PASSED', 9, 9, 9, 0);

CREATE VIEW V_DQ_FAILURES AS
SELECT PIPELINE_NAME, RUN_ID, DQ_RUN_ID, OBSERVED_AT, GATE_STATUS,
       EXPECTED_CHECKS, TOTAL_CHECKS, PASSED_CHECKS, FAILED_CHECKS
FROM DQ_GATE_HISTORY
WHERE GATE_STATUS <> 'PASSED'
   OR EXPECTED_CHECKS <= 0
   OR TOTAL_CHECKS IS DISTINCT FROM EXPECTED_CHECKS
   OR PASSED_CHECKS IS DISTINCT FROM EXPECTED_CHECKS
   OR FAILED_CHECKS IS DISTINCT FROM 0;
```

Run the synthetic INSERT in the same lab session as Section 7 or substitute the exact recorded synthetic run ID; never invent a correlation. Production adapter: link the logical pipeline RUN_ID and immutable candidate/version to the exact DQ RUN_ID returned by Chapter 88, validate the exact approved rule set and scope, and copy the terminal result plus expected rule count. For Chapter 88 v1 the expected count is nine; other pipelines may differ. Never join on latest global DQ run or substitute unrelated PASS. Read actual rule-level FAIL rows from the authorized Chapter 88 VALIDATION_RESULTS by that exact DQ_RUN_ID; keep ERROR runs visible from VALIDATION_RUNS even if no rule results exist. Emit one immutable terminal gate record per pipeline run; missing/duplicate records are telemetry errors. Restrict access to actual DQ details. This step is evidence ingestion, not a quality publication gate; the pipeline must itself block publication on failed/unknown DQ.

---

## 30. Unified Pipeline Health View

Join all required signals and conservatively classify missing telemetry. In this simplified lab a RUNNING attempt is WARNING if it has a previous success and all required signals remain healthy. The last validated pipeline run must have exactly one passing DQ record if DQ is required.

```sql
CREATE VIEW V_PIPELINE_HEALTH AS
WITH LAST_SUCCESS AS (
    SELECT PIPELINE_NAME, RUN_ID, END_TIME
    FROM PIPELINE_RUN_HISTORY
    WHERE STATUS = 'SUCCESS' AND END_TIME IS NOT NULL
    QUALIFY ROW_NUMBER() OVER (
        PARTITION BY PIPELINE_NAME ORDER BY END_TIME DESC, RUN_ID DESC
    ) = 1
), DQ AS (
    SELECT PIPELINE_NAME, RUN_ID, COUNT(*) AS GATE_COUNT,
           COALESCE(COUNT_IF(GATE_STATUS = 'PASSED'
                  AND EXPECTED_CHECKS > 0
                  AND TOTAL_CHECKS = EXPECTED_CHECKS
                  AND PASSED_CHECKS = EXPECTED_CHECKS
                  AND FAILED_CHECKS = 0
                  AND OBSERVED_AT <= CURRENT_TIMESTAMP()),0) AS PASS_COUNT
    FROM DQ_GATE_HISTORY
    GROUP BY 1,2
), OVERDUE AS (
    SELECT DISTINCT PIPELINE_NAME FROM V_LONG_RUNNING_PIPELINES
), SIGNALS AS (
    SELECT R.PIPELINE_NAME, L.RUN_ID AS LAST_RUN_ID,
           L.STATUS AS LAST_RUN_STATUS, L.START_TIME AS LAST_RUN_TIME,
           L.RUNTIME_SECONDS, R.MAX_RUNTIME_MIN,
           DATEDIFF('minute', L.START_TIME, CURRENT_TIMESTAMP()) AS MINUTES_SINCE_LAST_RUN,
           R.EXPECTED_FREQUENCY_MIN, S.END_TIME AS LAST_SUCCESS_TIME,
           F.FRESHNESS_STATUS, F.TARGET_LAG_SECONDS,
           CASE WHEN NOT R.REQUIRES_DQ THEN 'NOT_APPLICABLE'
                WHEN D.GATE_COUNT IS NULL THEN 'UNKNOWN'
                WHEN D.GATE_COUNT <> 1 OR D.PASS_COUNT <> 1 THEN 'FAILED'
                ELSE 'PASSED' END AS DQ_STATUS,
           CASE
             WHEN L.RUN_ID IS NULL THEN 'NEVER_RUN'
             WHEN L.STATUS = 'FAILED' OR L.STATUS = 'PARTIAL' THEN 'PIPELINE_FAILURE'
             WHEN O.PIPELINE_NAME IS NOT NULL THEN 'LONG_RUNNING'
             WHEN L.START_TIME IS NULL OR L.START_TIME > CURRENT_TIMESTAMP()
                  OR L.STATUS IS NULL OR L.STATUS NOT IN ('SUCCESS','RUNNING','SKIPPED')
                  OR (L.STATUS <> 'RUNNING' AND
                     (L.END_TIME IS NULL OR L.END_TIME < L.START_TIME
                      OR L.END_TIME > CURRENT_TIMESTAMP()))
                  OR (L.STATUS = 'RUNNING' AND L.END_TIME IS NOT NULL)
                  THEN 'INVALID_TELEMETRY'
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
             WHEN L.RUNTIME_SECONDS > R.MAX_RUNTIME_MIN * 60 THEN 'RUNTIME_SLO_BREACH'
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

---

## 31. SLA and SLO Definitions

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

---

## 32. SLO Compliance Query

Observed terminal attempt success rate (not a scheduled-slot compliance SLO):

```sql
WITH DAILY AS (
    SELECT PIPELINE_NAME, DATE_TRUNC('day', START_TIME) AS RUN_DAY,
           COALESCE(COUNT_IF(STATUS IN ('SUCCESS','FAILED','PARTIAL')),0) AS TERMINAL_ATTEMPTS,
           COALESCE(COUNT_IF(STATUS = 'SUCCESS'),0) AS SUCCESSFUL_ATTEMPTS,
           COALESCE(COUNT_IF(STATUS = 'SKIPPED'),0) AS SKIPPED_ATTEMPTS
    FROM PIPELINE_RUN_HISTORY
    WHERE START_TIME >= DATEADD('day', -30, CURRENT_TIMESTAMP())
    GROUP BY 1,2
)
SELECT *, ROUND(100.0 * SUCCESSFUL_ATTEMPTS / NULLIF(TERMINAL_ATTEMPTS,0),3)
          AS OBSERVED_SUCCESS_PERCENT
FROM DAILY ORDER BY RUN_DAY DESC, PIPELINE_NAME;
```

For an actual schedule SLO, materialize the expected eligible schedule slots (including maintenance/WHEN policy), correlate each to a logical batch/slot with its final outcome and deadline, and left join observed results to count missing/late/failed slots. Count at most one success per slot after retries; missing days must not disappear or become 100%. If no slots are eligible, report NOT_APPLICABLE. Track freshness compliance over actual eligible observation windows including collection gaps; require coverage instead of silently ignoring missing samples.

---

## 33. Alert Candidate View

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

---

## 34. Alerting Design

Possible alert delivery paths include:

```text
Snowflake monitoring query
        |
        v
Snowflake Alert / Task / Procedure
        |
        v
Notification integration or external monitoring platform
        |
        v
Pager / Slack / Email / Incident platform
```

The exact integration depends on your organization's security and notification architecture.

Keep detection logic separate from notification delivery whenever possible.

Configure alert scheduling, least-privilege execution, authorized destinations, deduplication, retry/dead-letter, suppression expiry and resolution events as a separate deployment. Use a sandbox notification route for tests. Validate actual receipt and recovery notifications. Monitor the notification/collector system externally so a Snowflake or monitoring warehouse outage cannot silently suppress pages.

---

## 35. Avoid Alert Noise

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

---

## 36. Pipeline Dashboard Dataset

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

---

## 37. Recommended Dashboard Panels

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

---

## 38. Failure Injection Test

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

Run these synthetic tests only in the independent monitoring lab. Ensure the failure attempt starts after the original sample run (the example backdates by two minutes; if the earlier sample is newer, use CURRENT_TIMESTAMP() for START_TIME instead). Verify the specific ALERT_TYPE = PIPELINE_FAILURE, not merely any critical alert. No actual pipeline or production notification is changed.

---

## 39. Missing-Run Test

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

---

## 40. Long-Running Test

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

---

## 41. Incident Troubleshooting Workflow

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
SELECT *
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

---

## 42. Troubleshooting Matrix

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

---

## 43. Operational Runbook — Pipeline Failure

When a pipeline fails:

```text
1. Identify pipeline and RUN_ID.
2. Record incident start time.
3. Determine last successful execution.
4. Check ERROR_CODE and ERROR_MESSAGE.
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

---

## 44. Operational Runbook — Freshness Breach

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

---

## 45. Operational Runbook — Cost Spike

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

---

## 46. Observability Retention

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

---

## 47. Security and RBAC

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

---

## 48. Production Design Principles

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

---

## 49. Production Acceptance Test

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

---

## 50. Final Project Validation

Run the primary operational checks.

```sql
SELECT * FROM V_PIPELINE_HEALTH;
```

```sql
SELECT * FROM V_PIPELINE_ALERTS;
```

```sql
SELECT * FROM V_PIPELINE_FRESHNESS_STATUS;
```

```sql
SELECT * FROM V_LONG_RUNNING_PIPELINES;
```

```sql
SELECT * FROM V_MISSING_PIPELINE_RUNS;
```

```sql
SELECT *
FROM V_PIPELINE_RUNS
ORDER BY START_TIME DESC
LIMIT 50;
```

The observability project is successful when an operator can determine pipeline health, impact, probable failure domain, and recovery status without manually reconstructing the entire execution history.

For the lab, other registry entries remain critical until their own valid evidence is collected or they are explicitly disabled with authorization. Do not declare acceptance from one healthy sample. Cleanup only lab-owned objects and warehouse after verifying no active work; retain test evidence as needed. In production require owner sign-off, actual notified alerts and demonstrated recovery.

---

## 51. What You Built

You now have a reusable Snowflake pipeline observability framework containing:

```text
Pipeline registry
Pipeline run telemetry
Failure logging
Latest-status monitoring
Runtime monitoring
Freshness monitoring
Missing-run detection
Long-running detection
Throughput metrics
Failure-rate metrics
Task monitoring
CDC stream monitoring
Query-history investigation
Warehouse-load analysis
Credit monitoring
Data-quality integration
SLA/SLO reporting
Alert candidate views
Dashboard-ready datasets
Failure-injection tests
Incident runbooks
Production acceptance criteria
```

This turns the pipelines created in earlier chapters into operationally supportable production workloads.

---

## 52. Key Takeaways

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

---

**Chapter 89 status: Documentation validation complete; live SQL execution, actual pipeline integration, alert delivery and monitoring failure tests pending.**

### Official references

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

---

## Next Chapter

**Chapter 90 — Snowflake Production Pipeline Reliability & Recovery Project**
