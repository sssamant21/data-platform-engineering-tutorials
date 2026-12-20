# Chapter 87 — Snowflake CDC / Incremental Pipeline Project

## 87.1 Introduction

Chapter 86 built a production batch-ingestion pipeline. This chapter extends that foundation into a production-ready **Change Data Capture (CDC) and incremental processing pipeline** in Snowflake.

The objective is to process only data that has changed since the previous successful pipeline execution instead of repeatedly rebuilding an entire target table.

A production CDC pipeline must handle more than inserts. It must safely process:

- Inserts
- Updates
- Deletes
- Duplicate events
- Out-of-order events
- Pipeline retries
- Task failures
- Replay and recovery
- Schema changes
- Monitoring and alerting
- Data reconciliation

The reference implementation uses:

- Snowflake tables
- Snowflake Streams
- Snowflake Tasks
- `MERGE`
- Control and audit tables
- Data-quality validation
- Operational monitoring

---

## 87.2 Project Objective

Build an incremental pipeline with the following logical flow:

```text
Source / Upstream Feed
        |
        v
+-------------------------+
| DAP.L1.EMPI_SOURCE      |
| Current landing state   |
+------------+------------+
             |
             | Snowflake Stream
             v
+-------------------------+
| EMPI_SOURCE_STREAM      |
| INSERT / UPDATE / DELETE|
+------------+------------+
             |
             | Scheduled Task
             v
+-------------------------+
| CDC Processing          |
| Validation + MERGE      |
+------------+------------+
             |
             v
+-------------------------+
| DAP.L2.EMPI             |
| Current trusted state   |
+------------+------------+
             |
             v
+-------------------------+
| Audit / Monitoring      |
| Reconciliation          |
+-------------------------+
```

### Production requirements

The pipeline should provide:

1. Incremental processing.
2. Correct insert/update/delete behavior.
3. Idempotent target state.
4. Controlled task execution.
5. Failure visibility.
6. Recovery procedures.
7. Reconciliation between source changes and target results.
8. Operational evidence for incident investigation.

Scope: the runnable example mirrors the authoritative **current state** of one L1 table. Standard Streams expose net changes between offsets, not a durable ordered event log; they do not independently resolve out-of-order external CDC messages. The upstream writer must enforce a global, non-null, unique EMPI_ID in L1 and apply source ordering before committing current state. Hard deletes are allowed only under the approved data contract. If a key is source-scoped, use the composite key consistently throughout. For event-level replay, audit history, SCD2 or out-of-order ingestion, retain an immutable event log with source sequence and delete tombstones (see 87.19–87.22); the reference procedure does not implement that separate model.

---

## 87.3 CDC Versus Batch Processing

A batch pipeline often processes a complete file, partition, or dataset for each run.

CDC processes only changed records.

Example source state:

| EMPI_ID | NAME | STATUS | UPDATED_AT |
|---|---|---|---|
| 1001 | Alice | ACTIVE | 10:00 |
| 1002 | Bob | ACTIVE | 10:00 |

Later changes:

```text
1001 -> STATUS changes ACTIVE -> INACTIVE
1002 -> deleted
1003 -> inserted
```

A full batch could reload all records.

A CDC pipeline should process only:

```text
UPDATE 1001
DELETE 1002
INSERT 1003
```

This can reduce unnecessary scanning, compute consumption, and processing latency for suitable workloads.

A standard stream reports net row changes, not necessarily every operation: an insert followed by a delete between offsets can disappear, and multiple updates may collapse into the final row state. An append-only stream is inappropriate for this current-state mirror because it does not capture deletes/updates as required.

---

## 87.4 CDC Design Principles

A reliable CDC design should follow these principles.

### Principle 1 — Changes must be identifiable

The system needs a reliable way to determine what changed.

Examples include:

- Snowflake Streams
- Source CDC sequence numbers
- Source transaction timestamps
- Incrementing IDs
- Reliable `UPDATED_AT` columns
- External CDC tools

### Principle 2 — Processing must be restartable

A failed pipeline should be recoverable without corrupting the target.

### Principle 3 — Target changes should be idempotent

Reprocessing the same logical source change should converge on the same target state whenever possible.

### Principle 4 — Deletes must be explicitly designed

Ignoring deletes produces stale target data.

### Principle 5 — Operational state must be observable

Operators need to know:

- When the pipeline last succeeded
- Whether changes are waiting
- How many rows were processed
- Whether tasks failed
- Whether source and target remain consistent

---

## 87.5 Create the Project Objects

For the lab, substitute a unique, approved nonproduction database for every DAP reference, and a unique lab warehouse for CDC_WH. Never use the Chapter 86 production-shaped DAP.L2.EMPI table: this project has a different schema. Verify account/region/role before running DDL, use synthetic data and a bounded credit budget. Setup statements are intended for a fresh lab namespace only. If objects exist, stop and inspect their definitions; never replace a live source, stream, task or target.

```sql
CREATE DATABASE IF NOT EXISTS DAP;

CREATE SCHEMA IF NOT EXISTS DAP.L1;
CREATE SCHEMA IF NOT EXISTS DAP.L2;
CREATE SCHEMA IF NOT EXISTS DAP.CONTROL;
```

Create the source table:

```sql
CREATE TABLE DAP.L1.EMPI_SOURCE (
    EMPI_ID        NUMBER NOT NULL,
    FIRST_NAME     VARCHAR,
    LAST_NAME      VARCHAR,
    STATUS         VARCHAR,
    UPDATED_AT     TIMESTAMP_LTZ,
    SOURCE_SYSTEM  VARCHAR
);
```

Create the target table:

```sql
CREATE TABLE DAP.L2.EMPI (
    EMPI_ID          NUMBER NOT NULL,
    FIRST_NAME       VARCHAR,
    LAST_NAME        VARCHAR,
    STATUS           VARCHAR,
    SOURCE_SYSTEM    VARCHAR,
    SOURCE_UPDATED_AT TIMESTAMP_LTZ,
    CREATED_AT       TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP(),
    MODIFIED_AT      TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP()
);
```

For this project, `EMPI_ID` is treated as the business key used to match source changes to target rows.

Standard Snowflake table uniqueness declarations are generally not enforced. Validate source and target uniqueness explicitly and enforce it at the upstream writer. This example assumes a single authoritative writer to L1 and one exclusive CDC consumer/target writer; do not use concurrent manual CALLs or another task for the same stream/target. Allocate a lab warehouse using the authorized deployment role:

```sql
CREATE WAREHOUSE IF NOT EXISTS CDC_WH
  WAREHOUSE_SIZE = 'XSMALL'
  AUTO_SUSPEND = 60
  AUTO_RESUME = TRUE
  INITIALLY_SUSPENDED = TRUE;
```

Use the actual distinct sandbox warehouse name and select it with USE WAREHOUSE before manual testing. Check its definition if IF NOT EXISTS skips creation.

---

## 87.6 Load Initial Source Data

```sql
INSERT INTO DAP.L1.EMPI_SOURCE
    (EMPI_ID, FIRST_NAME, LAST_NAME, STATUS, UPDATED_AT, SOURCE_SYSTEM)
VALUES
    (1001, 'Alice', 'Brown', 'ACTIVE', CURRENT_TIMESTAMP(), 'CRM'),
    (1002, 'Bob',   'Smith', 'ACTIVE', CURRENT_TIMESTAMP(), 'CRM'),
    (1003, 'Carol', 'Jones', 'ACTIVE', CURRENT_TIMESTAMP(), 'CRM');
```

Verify:

```sql
SELECT *
FROM DAP.L1.EMPI_SOURCE
ORDER BY EMPI_ID;
```

For an initial deployment, bootstrap the target before starting normal incremental processing.

```sql
INSERT INTO DAP.L2.EMPI (
    EMPI_ID,
    FIRST_NAME,
    LAST_NAME,
    STATUS,
    SOURCE_SYSTEM,
    SOURCE_UPDATED_AT
)
SELECT
    EMPI_ID,
    FIRST_NAME,
    LAST_NAME,
    STATUS,
    SOURCE_SYSTEM,
    UPDATED_AT
FROM DAP.L1.EMPI_SOURCE;
```

Bootstrap is a coordinated cutover: pause upstream writes, confirm one source row per EMPI_ID, load an empty target, reconcile source/target and create the stream (87.7) while source writes remain paused. Resume writes only after stream creation succeeds. Otherwise changes committed between the bootstrap snapshot and stream creation can be missed.

Example bootstrap checks (expected zero rows from each duplicate check and zero mismatches, with source writes paused):

```sql
SELECT EMPI_ID, COUNT(*) AS CNT
FROM DAP.L1.EMPI_SOURCE
GROUP BY EMPI_ID
HAVING COUNT(*) > 1 OR EMPI_ID IS NULL;

SELECT EMPI_ID, COUNT(*) AS CNT
FROM DAP.L2.EMPI
GROUP BY EMPI_ID
HAVING COUNT(*) > 1 OR EMPI_ID IS NULL;

SELECT COUNT(*) AS MISMATCH_COUNT
FROM DAP.L1.EMPI_SOURCE S
FULL OUTER JOIN DAP.L2.EMPI T ON S.EMPI_ID = T.EMPI_ID
WHERE S.EMPI_ID IS NULL OR T.EMPI_ID IS NULL
   OR S.FIRST_NAME IS DISTINCT FROM T.FIRST_NAME
   OR S.LAST_NAME IS DISTINCT FROM T.LAST_NAME
   OR S.STATUS IS DISTINCT FROM T.STATUS
   OR S.SOURCE_SYSTEM IS DISTINCT FROM T.SOURCE_SYSTEM
   OR S.UPDATED_AT IS DISTINCT FROM T.SOURCE_UPDATED_AT;
```

Any mismatch blocks bootstrap; do not create the stream and proceed until corrected. For zero-downtime deployment use an explicitly aligned snapshot and historical stream offset within available retention, with a tested catch-up/cutover plan.

---

## 87.7 Create a Snowflake Stream

A Snowflake Stream records change information for a source object between offsets.

Create the stream after the initial bootstrap:

```sql
CREATE STREAM DAP.L1.EMPI_SOURCE_STREAM
ON TABLE DAP.L1.EMPI_SOURCE;
```

Inspect it:

```sql
SHOW STREAMS IN SCHEMA DAP.L1;
```

Check whether the stream currently has data:

```sql
SELECT SYSTEM$STREAM_HAS_DATA('DAP.L1.EMPI_SOURCE_STREAM');
```

Expected immediately after creation:

```text
FALSE
```

The initial FALSE expectation assumes no source writes since stream creation; SYSTEM$STREAM_HAS_DATA can also return true without net rows. SELECT from a stream is nonconsuming. A stream has its own transactional offset; give independent consumers separate streams. Do not recreate an existing stream to troubleshoot because a new offset may discard unconsumed changes.

---

## 87.8 Understand Stream Metadata

Query the stream:

```sql
SELECT
    EMPI_ID,
    FIRST_NAME,
    LAST_NAME,
    STATUS,
    UPDATED_AT,
    SOURCE_SYSTEM,
    METADATA$ACTION,
    METADATA$ISUPDATE,
    METADATA$ROW_ID
FROM DAP.L1.EMPI_SOURCE_STREAM;
```

Important metadata fields include:

| Field | Purpose |
|---|---|
| `METADATA$ACTION` | Indicates INSERT or DELETE |
| `METADATA$ISUPDATE` | Helps identify rows participating in an UPDATE |
| `METADATA$ROW_ID` | Snowflake row identifier associated with change tracking |

A standard table stream represents an update as a DELETE plus INSERT pair, with update metadata indicating the relationship.

That behavior must be considered when building downstream logic.

ROW_ID identifies a source row; it is not a sequence or event timestamp. When a row inserted after the previous offset is updated before consumption, the net stream may show an INSERT with ISUPDATE = FALSE. Never sort ROW_ID to infer business event order.

---

## 87.9 Generate CDC Events

### Insert

```sql
INSERT INTO DAP.L1.EMPI_SOURCE
VALUES (
    1004,
    'David',
    'Wilson',
    'ACTIVE',
    CURRENT_TIMESTAMP(),
    'CRM'
);
```

### Update

```sql
UPDATE DAP.L1.EMPI_SOURCE
SET
    STATUS = 'INACTIVE',
    UPDATED_AT = CURRENT_TIMESTAMP()
WHERE EMPI_ID = 1001;
```

### Delete

```sql
DELETE FROM DAP.L1.EMPI_SOURCE
WHERE EMPI_ID = 1002;
```

Inspect the stream:

```sql
SELECT
    EMPI_ID,
    STATUS,
    METADATA$ACTION,
    METADATA$ISUPDATE,
    METADATA$ROW_ID
FROM DAP.L1.EMPI_SOURCE_STREAM
ORDER BY EMPI_ID, METADATA$ACTION;
```

The stream should now contain change records representing the insert, update, and delete operations.

---

## 87.10 CDC Processing Strategy

The inputs are a net delta from the authoritative current-state source. In this design a target key with an INSERT side is upserted; a key with a DELETE side and no INSERT for that key is removed. This covers a true delete, an ordinary update (old DELETE plus new INSERT of the same key), a delete/reinsert of the same key, and a permitted key change (old key removed, new key inserted).

```text
For each changed business key:
  if exactly one INSERT side exists -> upsert its final row
  else if a DELETE side exists     -> delete the key
```

Do not blindly delete all update DELETE sides or blindly ignore all of them when keys can change. The procedure rejects multiple INSERT or DELETE sides per business key instead of arbitrarily sorting by timestamp/ROW_ID. This relies on unique business keys at both source offset boundaries; invalid upstream state must be rejected. An append-only event feed requires different sequence/tombstone logic.

---

## 87.11 Create an Audit Table

Production pipelines need execution evidence.

```sql
CREATE TABLE DAP.CONTROL.CDC_PIPELINE_AUDIT (
    RUN_ID            VARCHAR,
    PIPELINE_NAME     VARCHAR,
    STARTED_AT        TIMESTAMP_LTZ,
    COMPLETED_AT      TIMESTAMP_LTZ,
    STATUS            VARCHAR,
    STREAM_ROWS       NUMBER,
    INSERT_UPDATE_ROWS NUMBER,
    DELETE_ROWS       NUMBER,
    ERROR_MESSAGE     VARCHAR
);
```

Example terminal audit statuses:

```text
SUCCESS
FAILED
```

The audit table provides a durable operational record independent of transient task monitoring views.

SUCCESS is committed atomically with the target and stream offset. A failure is logged in a separate transaction after rollback; a running invocation is monitored via task history. The procedure does not publish a durable RUNNING audit row before commit; do not infer absence of a row means no execution. Store sanitized error codes, not raw source payload. Production evidence should also retain the task/query ID, deployment version and source watermarks where available.

---

## 87.12 Create the CDC Processing Procedure

### Pre-create the work table outside any processing transaction

Deploy once in the lab. A persistent, run-keyed work table avoids session naming ambiguity and can be cleared by DML. Protect it as sensitive source data, and define an appropriate retention policy; intermediate work is reconstructable from the still-unconsumed stream if a transaction fails.

```sql
CREATE TRANSIENT TABLE DAP.CONTROL.EMPI_CDC_WORK (
    RUN_ID         VARCHAR NOT NULL,
    EMPI_ID        NUMBER,
    FIRST_NAME     VARCHAR,
    LAST_NAME      VARCHAR,
    STATUS         VARCHAR,
    UPDATED_AT     TIMESTAMP_LTZ,
    SOURCE_SYSTEM  VARCHAR,
    CDC_ACTION     VARCHAR,
    CDC_ISUPDATE   BOOLEAN,
    CDC_ROW_ID     VARCHAR
);
```

### Transactional processing procedure

A critical Snowflake rule: CTAS is DDL, and DDL implicitly commits an active transaction. CTAS from a stream also consumes its changes on commit. Therefore never CREATE OR REPLACE TEMP TABLE AS SELECT from a stream inside the intended atomic target-update transaction. Use INSERT ... SELECT against the pre-created table and only DML inside the transaction. Keep the calling session free of an outer transaction and invoke this owner-rights procedure under the approved exclusive consumer policy.

```sql
CREATE PROCEDURE DAP.CONTROL.PROCESS_EMPI_CDC()
RETURNS VARCHAR
LANGUAGE SQL
EXECUTE AS OWNER
AS
$$
DECLARE
    V_RUN_ID VARCHAR DEFAULT UUID_STRING();
    V_STARTED_AT TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP();
    V_STREAM_ROWS NUMBER DEFAULT 0;
    V_UPSERT_ROWS NUMBER DEFAULT 0;
    V_DELETE_ROWS NUMBER DEFAULT 0;
    V_BAD_KEYS NUMBER DEFAULT 0;
    V_ERROR_CODE NUMBER;
    V_TX_OPEN BOOLEAN DEFAULT FALSE;
    E_INVALID_KEYS EXCEPTION (-20001, 'Invalid or duplicate CDC business keys');
BEGIN
    BEGIN TRANSACTION;
    V_TX_OPEN := TRUE;

    INSERT INTO DAP.CONTROL.EMPI_CDC_WORK (
        RUN_ID, EMPI_ID, FIRST_NAME, LAST_NAME, STATUS, UPDATED_AT,
        SOURCE_SYSTEM, CDC_ACTION, CDC_ISUPDATE, CDC_ROW_ID
    )
    SELECT
        :V_RUN_ID, EMPI_ID, FIRST_NAME, LAST_NAME, STATUS, UPDATED_AT,
        SOURCE_SYSTEM, METADATA$ACTION, METADATA$ISUPDATE, METADATA$ROW_ID
    FROM DAP.L1.EMPI_SOURCE_STREAM;

    V_STREAM_ROWS := SQLROWCOUNT;

    -- Reject null keys or multiple before/after rows for a key.
    SELECT COUNT(*) INTO :V_BAD_KEYS
    FROM (
        SELECT EMPI_ID
        FROM DAP.CONTROL.EMPI_CDC_WORK
        WHERE RUN_ID = :V_RUN_ID
        GROUP BY EMPI_ID
        HAVING EMPI_ID IS NULL
            OR COUNT_IF(CDC_ACTION = 'INSERT') > 1
            OR COUNT_IF(CDC_ACTION = 'DELETE') > 1
    );

    IF (V_BAD_KEYS > 0) THEN
        RAISE E_INVALID_KEYS;
    END IF;

    -- Target uniqueness for the affected keys.
    SELECT COUNT(*) INTO :V_BAD_KEYS
    FROM (
        SELECT T.EMPI_ID
        FROM DAP.L2.EMPI T
        JOIN (
            SELECT DISTINCT EMPI_ID
            FROM DAP.CONTROL.EMPI_CDC_WORK
            WHERE RUN_ID = :V_RUN_ID
        ) S ON T.EMPI_ID = S.EMPI_ID
        GROUP BY T.EMPI_ID
        HAVING COUNT(*) > 1
    );

    IF (V_BAD_KEYS > 0) THEN
        RAISE E_INVALID_KEYS;
    END IF;

    -- A DELETE side without a final INSERT side means the key
    -- is absent at the stream's end boundary.
    DELETE FROM DAP.L2.EMPI
    USING (
        SELECT DISTINCT D.EMPI_ID
        FROM DAP.CONTROL.EMPI_CDC_WORK D
        WHERE D.RUN_ID = :V_RUN_ID
          AND D.CDC_ACTION = 'DELETE'
          AND NOT EXISTS (
              SELECT 1
              FROM DAP.CONTROL.EMPI_CDC_WORK I
              WHERE I.RUN_ID = :V_RUN_ID
                AND I.CDC_ACTION = 'INSERT'
                AND I.EMPI_ID = D.EMPI_ID
          )
    ) S
    WHERE EMPI.EMPI_ID = S.EMPI_ID;

    V_DELETE_ROWS := SQLROWCOUNT;

    MERGE INTO DAP.L2.EMPI T
    USING (
        SELECT EMPI_ID, FIRST_NAME, LAST_NAME, STATUS,
               UPDATED_AT, SOURCE_SYSTEM
        FROM DAP.CONTROL.EMPI_CDC_WORK
        WHERE RUN_ID = :V_RUN_ID AND CDC_ACTION = 'INSERT'
    ) S
    ON T.EMPI_ID = S.EMPI_ID
    WHEN MATCHED AND (
            T.FIRST_NAME IS DISTINCT FROM S.FIRST_NAME
         OR T.LAST_NAME IS DISTINCT FROM S.LAST_NAME
         OR T.STATUS IS DISTINCT FROM S.STATUS
         OR T.SOURCE_SYSTEM IS DISTINCT FROM S.SOURCE_SYSTEM
         OR T.SOURCE_UPDATED_AT IS DISTINCT FROM S.UPDATED_AT
    ) THEN UPDATE SET
        T.FIRST_NAME        = S.FIRST_NAME,
        T.LAST_NAME         = S.LAST_NAME,
        T.STATUS            = S.STATUS,
        T.SOURCE_SYSTEM     = S.SOURCE_SYSTEM,
        T.SOURCE_UPDATED_AT = S.UPDATED_AT,
        T.MODIFIED_AT       = CURRENT_TIMESTAMP()
    WHEN NOT MATCHED THEN INSERT (
        EMPI_ID, FIRST_NAME, LAST_NAME, STATUS, SOURCE_SYSTEM,
        SOURCE_UPDATED_AT, CREATED_AT, MODIFIED_AT
    ) VALUES (
        S.EMPI_ID, S.FIRST_NAME, S.LAST_NAME, S.STATUS, S.SOURCE_SYSTEM,
        S.UPDATED_AT, CURRENT_TIMESTAMP(), CURRENT_TIMESTAMP()
    );

    V_UPSERT_ROWS := SQLROWCOUNT;

    INSERT INTO DAP.CONTROL.CDC_PIPELINE_AUDIT (
        RUN_ID, PIPELINE_NAME, STARTED_AT, COMPLETED_AT, STATUS,
        STREAM_ROWS, INSERT_UPDATE_ROWS, DELETE_ROWS
    ) VALUES (
        :V_RUN_ID, 'EMPI_CDC_PIPELINE', :V_STARTED_AT, CURRENT_TIMESTAMP(),
        'SUCCESS', :V_STREAM_ROWS, :V_UPSERT_ROWS, :V_DELETE_ROWS
    );

    DELETE FROM DAP.CONTROL.EMPI_CDC_WORK
    WHERE RUN_ID = :V_RUN_ID;

    COMMIT;
    V_TX_OPEN := FALSE;

    RETURN 'SUCCESS: ' || V_RUN_ID;

EXCEPTION
    WHEN OTHER THEN
        V_ERROR_CODE := SQLCODE;
        IF (V_TX_OPEN) THEN
            ROLLBACK;
            V_TX_OPEN := FALSE;
        END IF;

        -- Failure evidence must be written after rollback, in
        -- a separate scoped transaction. Do not persist raw SQLERRM.
        BEGIN TRANSACTION;
        INSERT INTO DAP.CONTROL.CDC_PIPELINE_AUDIT (
            RUN_ID, PIPELINE_NAME, STARTED_AT, COMPLETED_AT, STATUS,
            STREAM_ROWS, ERROR_MESSAGE
        ) VALUES (
            :V_RUN_ID, 'EMPI_CDC_PIPELINE', :V_STARTED_AT,
            CURRENT_TIMESTAMP(), 'FAILED', :V_STREAM_ROWS,
            'CDC failure; SQLCODE=' || TO_VARCHAR(:V_ERROR_CODE)
        );
        COMMIT;
        RAISE;
END;
$$;
```

### Transaction boundaries and correctness

- All stream records are inserted into the work table in one explicit transaction. A committed DML statement referencing a stream advances its offset (even if no rows survive a filter); a standalone SELECT does not.
- The stream snapshot for an explicit transaction is bounded at transaction start; later source commits remain for subsequent processing. Standard table SELECT statements outside that stream do not necessarily share the same fixed snapshot, so do not reconcile against an advancing live source inside the run.
- DELETE, MERGE, success audit and work-table cleanup commit together with offset advancement; rollback preserves the pending delta and undoes target DML. The code has no DDL inside the transaction.
- STREAM_ROWS is the count of stream delta records, not the number of upstream events. DELETE_ROWS and INSERT_UPDATE_ROWS are affected target row counts captured immediately after DML (update-before/after pairs need not equal the sum).
- If the session disconnects or the client sees an ambiguous commit outcome, first reconcile the durable success audit, target state and stream status. A failure handler or task status cannot prove the transaction did not commit. If the audit itself fails, investigate task/query history and reconcile rather than assuming a FAILED row exists.
- The reference procedure enforces changed-key shape and affected target uniqueness, but depends on validated uniqueness of the upstream current-state table; it cannot repair an invalid source or supply event ordering. Keep ERROR_ON_NONDETERMINISTIC_MERGE enabled. Apply additional business-quality checks before commit for production use.

---

## 87.13 Test the Procedure Manually

Before automating CDC, execute it manually.

```sql
CALL DAP.CONTROL.PROCESS_EMPI_CDC();
```

Verify target state:

```sql
SELECT *
FROM DAP.L2.EMPI
ORDER BY EMPI_ID;
```

Expected business result:

```text
1001 -> INACTIVE
1002 -> removed
1003 -> unchanged
1004 -> inserted
```

Verify audit state:

```sql
SELECT *
FROM DAP.CONTROL.CDC_PIPELINE_AUDIT
ORDER BY STARTED_AT DESC;
```

Verify stream state:

```sql
SELECT SYSTEM$STREAM_HAS_DATA('DAP.L1.EMPI_SOURCE_STREAM');
```

After successful transactional consumption, it should normally report no pending changes until new source DML occurs.

Run manually before resuming the task; once scheduled automation exists, suspend it and confirm no invocation is still running before a manual call. For the initial lab fixture expect 4 stream records (two for update, one insert, one delete), 2 affected upsert rows, 1 affected delete and 3 final target rows. When no source changes are pending a manual repeat should produce zero affected rows and not change target business state. If SYSTEM$STREAM_HAS_DATA is true but the stream has zero rows, this procedure still commits the DML consumption, avoiding repeated false-positive task runs.

---

## 87.14 Automate the Pipeline with a Snowflake Task

Create a task that runs only when the stream contains changes.

```sql
CREATE TASK DAP.CONTROL.EMPI_CDC_TASK
    WAREHOUSE = CDC_WH
    SCHEDULE = '1 MINUTE'
    WHEN SYSTEM$STREAM_HAS_DATA('DAP.L1.EMPI_SOURCE_STREAM')
AS
    CALL DAP.CONTROL.PROCESS_EMPI_CDC();
```

Enable it:

```sql
ALTER TASK DAP.CONTROL.EMPI_CDC_TASK RESUME;
```

Check task definition:

```sql
SHOW TASKS LIKE 'EMPI_CDC_TASK' IN SCHEMA DAP.CONTROL;
```

For production, choose the schedule based on actual latency requirements rather than automatically selecting the shortest possible interval.

Tasks are created suspended. Resume only after manual and failure testing and privilege verification. The task owner requires EXECUTE TASK at account level, warehouse USAGE, parent database/schema access, privileges for its WHEN expression and USAGE on the owner-rights procedure; the procedure owner requires narrowly scoped data privileges. Configure timeout and failure-suspension policy according to SLA, and monitor skipped schedules. A standalone task normally does not overlap its own scheduled runs; that does not prevent manual CALL or other writers. Restrict manual invocation and use external serialization if multiple entry points exist. Keep task suspended for the manual lab in 87.41, then resume only if approved.

---

## 87.15 Monitor Task Execution

Query task history:

```sql
SELECT
    NAME,
    STATE,
    SCHEDULED_TIME,
    QUERY_START_TIME,
    COMPLETED_TIME,
    ERROR_CODE,
    ERROR_MESSAGE
FROM TABLE(
    INFORMATION_SCHEMA.TASK_HISTORY(
        TASK_NAME => 'EMPI_CDC_TASK',
        DATABASE_NAME => 'DAP',
        SCHEMA_NAME => 'CONTROL',
        SCHEDULED_TIME_RANGE_START => DATEADD('day', -1, CURRENT_TIMESTAMP()),
        SCHEDULED_TIME_RANGE_END => CURRENT_TIMESTAMP(),
        RESULT_LIMIT => 100
    )
)
ORDER BY SCHEDULED_TIME DESC;
```

Investigate failures:

```sql
SELECT
    NAME,
    STATE,
    SCHEDULED_TIME,
    ERROR_CODE,
    ERROR_MESSAGE
FROM TABLE(
    INFORMATION_SCHEMA.TASK_HISTORY(
        TASK_NAME => 'EMPI_CDC_TASK',
        DATABASE_NAME => 'DAP',
        SCHEMA_NAME => 'CONTROL',
        SCHEDULED_TIME_RANGE_START => DATEADD('day', -1, CURRENT_TIMESTAMP()),
        SCHEDULED_TIME_RANGE_END => CURRENT_TIMESTAMP(),
        RESULT_LIMIT => 100
    )
)
WHERE STATE = 'FAILED'
ORDER BY SCHEDULED_TIME DESC;
```

Also inspect the pipeline audit table:

```sql
SELECT *
FROM DAP.CONTROL.CDC_PIPELINE_AUDIT
ORDER BY STARTED_AT DESC;
```

Do not rely on only one monitoring source. Task history shows scheduler execution; the audit table shows pipeline-level processing state.

TASK_NAME is unqualified; scope DATABASE_NAME and SCHEMA_NAME to avoid unrelated matches. Information Schema TASK_HISTORY supports recent runs and result limits; ERROR_ONLY or narrower ranges can prevent failures being hidden by busy histories. The Account Usage view is historical and delayed. Retain task Query IDs and sanitized error codes; a task success does not establish data correctness.

---

## 87.16 Incremental Watermark Pattern

Streams are not the only incremental pattern.

Some sources provide a reliable timestamp or sequence number instead.

Example control table:

```sql
CREATE TABLE DAP.CONTROL.PIPELINE_WATERMARK (
    PIPELINE_NAME       VARCHAR,
    LAST_WATERMARK_TS   TIMESTAMP_LTZ,
    LAST_SUCCESS_AT     TIMESTAMP_LTZ
);
```

Initialize:

```sql
INSERT INTO DAP.CONTROL.PIPELINE_WATERMARK
VALUES (
    'EMPI_INCREMENTAL',
    '1970-01-01 00:00:00',
    NULL
);
```

Incremental extraction:

```sql
SELECT S.*
FROM DAP.L1.EMPI_SOURCE S
JOIN DAP.CONTROL.PIPELINE_WATERMARK W
  ON W.PIPELINE_NAME = 'EMPI_INCREMENTAL'
WHERE S.UPDATED_AT > W.LAST_WATERMARK_TS;
```

### Critical warning

A timestamp-only watermark can lose changes when:

- Multiple records share the same timestamp.
- Events arrive late.
- Source clocks are inconsistent.
- The watermark is advanced before target commit.

A stronger design can use a composite cursor such as:

```text
(UPDATED_AT, EMPI_ID)
```

or a source-provided monotonically increasing sequence/LSN when available.

The timestamp-only SQL is intentionally a weak example, not a production cursor. Establish a fixed upper bound, use a stable source-provided monotonic cursor where available, and persist the last successfully committed bound with target DML. A composite timestamp/key cursor alone does not solve late or mutable updates, delete discovery, or repeated changes to the same key. A current-state timestamp scan cannot recover rows physically deleted from the source; use tombstones or periodic reconciliation.

---

## 87.17 Watermark Safety Window

A common production pattern is to intentionally overlap incremental extraction windows.

Example:

```sql
WHERE UPDATED_AT >= DATEADD(
    'minute',
    -5,
    :LAST_SUCCESSFUL_WATERMARK
)
```

The overlap reduces the chance of missing late-arriving records.

However, overlap introduces duplicates.

Therefore:

```text
Overlap window
      +
Deterministic deduplication
      +
Idempotent MERGE
      =
Safer incremental processing
```

Do not add an overlap window without also designing deduplication.

Set a finite upper watermark from a stable source snapshot, only advance it after target commit, and ensure a defined replay horizon longer than realistic late-arrival delays. Reject obsolete versions instead of assuming any overlapping record is fresh. A safety window is mitigation, not proof against arbitrarily late data.

---

## 87.18 Idempotency

An idempotent pipeline can safely process the same logical input more than once without creating incorrect target state.

Bad pattern:

```sql
INSERT INTO target
SELECT * FROM incremental_source;
```

Repeated execution can create duplicates.

Better pattern:

```sql
MERGE INTO target T
USING source S
ON T.EMPI_ID = S.EMPI_ID
WHEN MATCHED THEN UPDATE ...
WHEN NOT MATCHED THEN INSERT ...;
```

For a production `MERGE`, ensure the source contains at most one deterministic winner for each target key.

Example:

```sql
SELECT *
FROM source_changes
QUALIFY ROW_NUMBER() OVER (
    PARTITION BY EMPI_ID
    ORDER BY UPDATED_AT DESC
) = 1;
```

If timestamps can tie, add another deterministic ordering field such as a source sequence number.

The ellipses and generic table names here are illustrative SQL fragments, not runnable statements. In the worked stream mirror, reject duplicates rather than choose a row using a timestamp with no reliable version. An idempotent event-target merge also must not advance business metadata on an identical replay unnecessarily.

---

## 87.19 Duplicate Event Handling

CDC systems can receive duplicate events because of:

- Source retries
- Connector retries
- Replay
- Network recovery
- Overlapping extraction windows
- At-least-once delivery

Recommended source event metadata:

```text
EVENT_ID
SOURCE_SEQUENCE
SOURCE_UPDATED_AT
SOURCE_SYSTEM
BUSINESS_KEY
```

If a globally unique event ID exists, retain processed event IDs for the required replay horizon.

Example:

```sql
CREATE TABLE DAP.CONTROL.PROCESSED_CDC_EVENTS (
    EVENT_ID        VARCHAR,
    PROCESSED_AT    TIMESTAMP_LTZ,
    PIPELINE_NAME   VARCHAR
);
```

Then reject already-processed events when exact event-level deduplication is required.

A processed-event table alone does not prevent duplicate inserts: standard table uniqueness is generally unenforced. Under a single-writer/atomic claim policy, check event identity and record accepted IDs in the same transaction as target changes. Retain IDs for the replay horizon, reject conflicting payloads for an existing ID, and reconcile uncertainty before retry.

---

## 87.20 Out-of-Order Event Handling

Consider two events:

```text
Event A: EMPI_ID=1001, STATUS=ACTIVE,   source sequence=100
Event B: EMPI_ID=1001, STATUS=INACTIVE, source sequence=101
```

If Event B arrives first and Event A arrives later, a naive pipeline could incorrectly restore the older state.

Protect the target with source ordering metadata.

Example:

```sql
WHEN MATCHED
 AND S.SOURCE_SEQUENCE > T.SOURCE_SEQUENCE
THEN UPDATE ...
```

The strongest ordering field should come from the source transaction/change system.

Do not assume ingestion time represents source transaction order.

Store and compare source version for every operation, including deletes. A versioned tombstone (or separate durable per-key version ledger) is necessary if physical deletion would otherwise erase the last version and allow an older replay to resurrect the row. Use source-defined ordering for ties and validate clock/partition semantics. This event design is not implemented by the current-state stream lab; test it separately before integrating external CDC.

---

## 87.21 Delete Handling Patterns

Deletes require an explicit business decision.

### Pattern A — Hard delete

```sql
DELETE FROM target
WHERE key = deleted_source_key;
```

Use when the target must mirror current source state and retention rules permit physical deletion.

### Pattern B — Soft delete

Add columns:

```text
IS_DELETED
DELETED_AT
```

Then update:

```sql
UPDATE target
SET
    IS_DELETED = TRUE,
    DELETED_AT = CURRENT_TIMESTAMP()
WHERE EMPI_ID = :EMPI_ID;
```

Soft delete can be preferable when downstream consumers need deletion history or auditability.

### Pattern C — Historical/SCD processing

Maintain version history instead of representing only current state.

That pattern is useful when the business requires point-in-time reconstruction.

Hard delete from a Snowflake table does not immediately erase all storage copies because Time Travel/Fail-safe can apply. Data retention and deletion semantics require data-owner, business and compliance approval. For an out-of-order event model, preserve versioned delete state even when the consumer view hides deleted records.

---

## 87.22 CDC and Slowly Changing Dimensions

CDC answers:

> What changed?

SCD design answers:

> How should the target preserve that change historically?

For SCD Type 1:

```text
old value -> overwritten
```

For SCD Type 2:

```text
old row -> expired
new row -> inserted
```

Typical SCD2 fields:

```text
EFFECTIVE_FROM
EFFECTIVE_TO
IS_CURRENT
```

CDC and SCD are complementary patterns, not competing concepts.

A standard table stream may collapse intermediate changes. It cannot guarantee every intermediate SCD2 version or a full event audit. Use a durable ordered change log when history of all transitions is required; do not infer an event sequence from stream ROW_ID.

---

## 87.23 Stream Staleness

Streams cannot be ignored indefinitely.

Snowflake data retention and stream offset behavior must be considered operationally. A stream that is not consumed within the applicable retention window can become stale and may need to be recreated.

Check stream metadata:

```sql
SHOW STREAMS IN SCHEMA DAP.L1;
```

Monitor attributes such as:

```text
STALE
STALE_AFTER
```

### Operational rule

Do not treat a stream as permanent storage for unprocessed CDC events.

Alert when:

- The pipeline has not succeeded for an abnormal period.
- A stream is approaching its staleness boundary.
- Pending CDC data remains unconsumed.

STALE_AFTER is a predicted boundary and can change; after staleness the required changes might be unrecoverable from that stream. Table retention and MAX_DATA_EXTENSION_TIME_IN_DAYS influence the effective window. A SYSTEM$STREAM_HAS_DATA call returning FALSE for an empty stream can help prevent staleness; a TRUE result is not a row count and may be false positive. Consume with the intended target transaction, not a dummy discard operation during an incident.

---

## 87.24 Failure Scenario — Task Fails Before Processing

Example:

```text
Source DML
   |
Stream has pending changes
   |
Task execution fails before transaction consumes stream
```

The changes remain available for a later successful consumer transaction, subject to retention/staleness constraints.

Operator actions:

1. Identify the task failure.
2. Correct the underlying problem.
3. Confirm the stream is not stale.
4. Confirm pending stream data.
5. Execute or resume processing.
6. Reconcile target state.

Useful query:

```sql
SELECT SYSTEM$STREAM_HAS_DATA('DAP.L1.EMPI_SOURCE_STREAM');
```

---

## 87.25 Failure Scenario — Target DML Fails

Suppose a target constraint, conversion, or SQL error occurs.

Desired behavior:

```text
BEGIN TRANSACTION
    capture stream change set
    apply target changes
    validation
COMMIT
```

On failure:

```text
ROLLBACK
```

The pipeline should not mark the run successful.

The audit record should contain:

- Run ID
- Start time
- Failure time
- Failure state
- Error message

After correction, rerun the transaction and verify the stream/target state.

Test a failure after target DML but before COMMIT, not only a compilation failure before processing. Snowflake's default TRANSACTION_ABORT_ON_ERROR behavior does not necessarily invalidate all prior successful statements, which is why the handler explicitly rolls back.

---

## 87.26 Failure Scenario — Bad Record

A single malformed record should not create an endless production outage.

Possible design:

```text
CDC changes
    |
Validation
    +------ valid ------> target
    |
    +------ invalid ----> quarantine
```

Example quarantine table:

```sql
CREATE TABLE DAP.CONTROL.EMPI_CDC_QUARANTINE (
    RUN_ID          VARCHAR,
    EMPI_ID         NUMBER,
    RAW_PAYLOAD     VARIANT,
    ERROR_REASON    VARCHAR,
    QUARANTINED_AT  TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP()
);
```

Whether the pipeline continues or fails the entire transaction depends on the data contract and business correctness requirements.

Do not silently discard invalid records.

The worked procedure is fail-closed and does not implement partial quarantine continuation. If continuing after rejects is approved, persist quarantined payloads with original source identity/version in the same transaction that advances the offset, plus a tested reprocessing path and alerts. A filtered DML still consumes the entire stream offset range. If rejecting a whole transaction, record sanitized evidence after rollback; a quarantine insert inside that rolled-back transaction will not persist.

---

## 87.27 Replay Strategy

A production CDC design needs a replay mechanism independent of normal forward processing.

Possible replay sources:

- Retained raw files
- Durable source CDC log
- Kafka topic retention
- Landing/history table
- Time Travel, where applicable and within retention
- Upstream system re-extraction

Recommended architecture:

```text
Source
  |
  +----> durable raw/history layer
  |
  +----> current CDC processing
```

If the only copy of an event exists in a transient incremental mechanism, recovery options are limited.

For staleness recovery, pause the CDC task and coordinate upstream writes, identify the last successful boundary and replay from authoritative retained data or rebuild a verified current-state snapshot. Create a new stream only at a proven consistent boundary; source writes during the gap must be captured or paused. Retain immutable history independently of stream offset, with business-approved retention and security. Do not treat CREATE OR REPLACE STREAM as a repair by itself.

---

## 87.28 Backfill Strategy

CDC handles forward changes. Backfill repairs or loads historical ranges.

Do not blindly run a large backfill through the normal low-latency task.

Preferred approach:

```text
Historical source
      |
      v
Dedicated backfill process
      |
      v
Validation / deduplication
      |
      v
MERGE into target
```

Backfill should define:

- Time/key range
- Expected row count
- Dedicated warehouse if appropriate
- Duplicate handling
- Conflict rules with live CDC
- Reconciliation
- Rollback/recovery plan

---

## 87.29 Live CDC and Backfill Concurrency

A dangerous scenario is:

```text
Live CDC updating target
          +
Historical backfill updating same keys
```

Potential outcomes include:

- Old values overwriting newer values
- Unnecessary transaction contention
- Non-deterministic final state

Protect the target using source version/sequence checks.

Example principle:

```text
Apply incoming record only when
incoming_source_version > target_source_version
```

If no trustworthy ordering metadata exists, operationally isolate the backfill or define a controlled cutover strategy.

A dedicated warehouse isolates compute, not locks or logical conflicts. The worked current-state procedure has no version ledger for backfill. Stop competing writes and reconcile a controlled snapshot/cutover, or implement a tested versioned target with tombstones before allowing concurrent historical replay.

---

## 87.30 Reconciliation

A successful task does not automatically prove business correctness.

Reconciliation should answer:

```text
Did the expected changes reach the target correctly?
```

### Current-state count comparison

```sql
SELECT COUNT(*) FROM DAP.L1.EMPI_SOURCE;
SELECT COUNT(*) FROM DAP.L2.EMPI;
```

Counts alone are insufficient, but large unexpected differences are useful signals.

### Missing target keys

```sql
SELECT S.EMPI_ID
FROM DAP.L1.EMPI_SOURCE S
LEFT JOIN DAP.L2.EMPI T
    ON S.EMPI_ID = T.EMPI_ID
WHERE T.EMPI_ID IS NULL;
```

### Unexpected target keys

```sql
SELECT T.EMPI_ID
FROM DAP.L2.EMPI T
LEFT JOIN DAP.L1.EMPI_SOURCE S
    ON T.EMPI_ID = S.EMPI_ID
WHERE S.EMPI_ID IS NULL;
```

### Attribute mismatch

```sql
SELECT
    S.EMPI_ID,
    S.STATUS AS SOURCE_STATUS,
    T.STATUS AS TARGET_STATUS
FROM DAP.L1.EMPI_SOURCE S
JOIN DAP.L2.EMPI T
    ON S.EMPI_ID = T.EMPI_ID
WHERE S.STATUS IS DISTINCT FROM T.STATUS;
```

For large datasets, reconciliation may use partitions, hashes, sampling, business aggregates, or exception-based checks rather than full row-by-row comparisons on every run.

Reconcile only at a comparable boundary (for the lab, pause source writes and finish consuming pending changes; for production use a consistent source snapshot matching the committed offset). Sequential queries against moving tables can report false mismatches. Check source and target duplicate/null keys and compare all required attributes, not only STATUS. Report aggregate differences without exposing identifiers/payloads. A count-only or sample-only check may miss important correctness issues.

---

## 87.31 CDC Lag Monitoring

CDC lag measures how far processing is behind the source.

A simple application-level approximation can be derived from source timestamps:

```sql
SELECT
    MAX(SOURCE_UPDATED_AT) AS LATEST_PROCESSED_SOURCE_TIME,
    DATEDIFF(
        'second',
        MAX(SOURCE_UPDATED_AT),
        CURRENT_TIMESTAMP()
    ) AS APPROX_PROCESSING_AGE_SECONDS
FROM DAP.L2.EMPI;
```

However, this is only meaningful when source timestamps are reliable and source activity is expected.

A more robust operational dashboard can combine:

- Last successful pipeline execution
- Oldest pending event time
- Latest source event time
- Latest target-applied source sequence
- Stream pending state
- Task failures

The displayed age of the latest applied source update is not true CDC lag: it grows during source inactivity and may be misleading after deletes. For an accurate freshness signal compare committed upstream and applied watermarks/versions, pending age and expected arrivals; treat empty/unknown source data distinctly.

---

## 87.32 Monitoring Dashboard

Recommended production dashboard signals:

| Metric | Purpose |
|---|---|
| Last successful CDC run | Detect stalled pipeline |
| Last failed CDC run | Detect execution problems |
| Pending stream data | Detect unprocessed changes |
| CDC rows/run | Detect workload anomalies |
| Deletes/run | Detect unusual deletion activity |
| Processing duration | Detect performance degradation |
| Source-to-target lag | Detect freshness problems |
| Quarantined rows | Detect data-quality problems |
| Reconciliation failures | Detect correctness issues |
| Stream stale/stale-after | Protect recoverability |

---

## 87.33 Alerting Strategy

Example alert conditions:

### Critical

```text
Task repeatedly failing
Stream stale
CDC freshness SLA breached
Reconciliation detects material data loss/corruption
```

### Warning

```text
Processing duration significantly above baseline
Pending changes remain for multiple task intervals
Quarantine volume above threshold
CDC volume unexpectedly high/low
Stream approaching staleness window
```

Thresholds should be based on business SLAs and observed workload baselines.

---

## 87.34 Troubleshooting Runbook

When the CDC pipeline is not updating the target:

### Step 1 — Check whether source changes exist

```sql
SELECT *
FROM DAP.L1.EMPI_SOURCE
ORDER BY UPDATED_AT DESC
LIMIT 100;
```

### Step 2 — Check stream state

```sql
SELECT SYSTEM$STREAM_HAS_DATA('DAP.L1.EMPI_SOURCE_STREAM');
```

### Step 3 — Inspect stream metadata

```sql
SELECT
    *,
    METADATA$ACTION,
    METADATA$ISUPDATE,
    METADATA$ROW_ID
FROM DAP.L1.EMPI_SOURCE_STREAM;
```

### Step 4 — Check task state

```sql
SHOW TASKS LIKE 'EMPI_CDC_TASK' IN SCHEMA DAP.CONTROL;
```

### Step 5 — Check task history

```sql
SELECT *
FROM TABLE(
    INFORMATION_SCHEMA.TASK_HISTORY(
        TASK_NAME => 'EMPI_CDC_TASK',
        DATABASE_NAME => 'DAP',
        SCHEMA_NAME => 'CONTROL',
        SCHEDULED_TIME_RANGE_START => DATEADD('day', -1, CURRENT_TIMESTAMP()),
        SCHEDULED_TIME_RANGE_END => CURRENT_TIMESTAMP(),
        RESULT_LIMIT => 50
    )
)
ORDER BY SCHEDULED_TIME DESC;
```

### Step 6 — Check audit history

```sql
SELECT *
FROM DAP.CONTROL.CDC_PIPELINE_AUDIT
ORDER BY STARTED_AT DESC;
```

### Step 7 — Check target freshness

```sql
SELECT
    MAX(SOURCE_UPDATED_AT),
    MAX(MODIFIED_AT)
FROM DAP.L2.EMPI;
```

### Step 8 — Reconcile source and target

Run missing-key, unexpected-key, and attribute-mismatch checks.

### Step 9 — Correct the root cause

Examples:

- Warehouse unavailable
- Privilege change
- Invalid SQL
- Schema drift
- Data conversion failure
- Stale stream
- Incorrect task state

### Step 10 — Recover and validate

Do not close the incident merely because the task turns green. Confirm target correctness and freshness.

The source and stream SELECT * examples are for synthetic lab investigation only. In production select bounded, necessary diagnostic fields or aggregate counts under a least-privilege monitoring role; sensitive clinical/identity data must not be copied to incident reports. Inspecting a stream with SELECT does not consume it. Do not advance an offset for diagnosis.

---

## 87.35 Common Production Problems

### Problem 1 — Task is suspended

Symptom:

```text
Source changes exist but target is stale.
```

Check:

```sql
SHOW TASKS LIKE 'EMPI_CDC_TASK' IN SCHEMA DAP.CONTROL;
```

Resolution:

```sql
ALTER TASK DAP.CONTROL.EMPI_CDC_TASK RESUME;
```

Then validate pending changes and target state.

### Problem 2 — Stream is stale

Symptom:

```text
Normal stream-based recovery is no longer available.
```

Resolution:

1. Stop normal processing.
2. Determine the missing data interval.
3. Recover from the durable source/raw layer.
4. Reconcile target state.
5. Recreate/re-establish the stream as required.
6. Resume CDC only after correctness is verified.

### Problem 3 — Duplicate target rows

Likely causes:

- Target business key not unique in practice
- Source contains multiple rows for a key
- Non-deterministic `MERGE` source
- Append-only processing used where upsert was required

Resolution:

1. Identify duplicate business keys.
2. Determine authoritative row ordering.
3. Deduplicate the target.
4. Add deterministic source reduction before `MERGE`.

### Problem 4 — Old event overwrites new data

Cause:

```text
No source version/sequence protection.
```

Resolution:

Store source ordering metadata in the target and update only when the incoming event is newer.

### Problem 5 — Deletes never reach target

Cause:

```text
Pipeline processes inserts/updates only.
```

Resolution:

Implement an explicit hard-delete, soft-delete, or history-retention policy.

RESUME is a controlled operational action, not a read-only diagnostic step. Check why the task was suspended, confirm no active consumer/recovery/backfill, validate stream retention and target state, and obtain workload-owner authorization. For duplicates, do not delete rows arbitrarily; use an approved deterministic repair or rebuild and verify against the source.

---

## 87.36 Schema Evolution

CDC pipelines are sensitive to schema changes.

Examples:

```text
Column added
Column removed
VARCHAR -> NUMBER
Timestamp precision changed
JSON structure changed
Business key changed
```

Production process:

```text
Schema change detected
        |
        v
Assess compatibility
        |
        +--> backward compatible -> deploy target/pipeline change
        |
        +--> breaking change -> controlled migration
```

Never allow a breaking upstream schema change to silently enter a critical CDC pipeline.

Recommended controls:

- Contract/version checks
- Schema-change alerts
- Quarantine for incompatible records
- Backward-compatible deployment sequencing
- Rollback plan

---

## 87.37 Security and Access Control

Use least privilege.

Example role separation:

```text
CDC_OWNER_ROLE
    owns procedure/task objects

CDC_RUNTIME_ROLE
    required execution privileges

CDC_MONITOR_ROLE
    read-only operational visibility
```

Typical privileges can include only what is required for:

- Source table/stream access
- Target DML
- Procedure execution
- Task operation
- Warehouse usage
- Audit table access

Avoid using `ACCOUNTADMIN` for routine pipeline execution.

Sensitive CDC data should inherit the same masking, row-access, governance, and audit requirements as the authoritative datasets it represents.

For EXECUTE AS OWNER, the procedure owner (not the caller) needs parent USAGE, SELECT on the stream, SELECT/INSERT/DELETE on the work table, SELECT/INSERT/UPDATE/DELETE on L2, and INSERT on the audit table. The task owner needs OWNERSHIP on its task, account EXECUTE TASK, USAGE on the warehouse, parent containers and procedure, and visibility/SELECT needed for the stream WHEN condition. Use separate deployment, runtime and monitor privileges where practical. Do not expose arbitrary dynamic SQL or grant general manual CALL access; restrict and audit entry points, and protect all work/audit/quarantine data under the applicable policy.

---

## 87.38 Warehouse and Cost Design

CDC workloads are often small and frequent.

A poorly configured pipeline can waste compute through excessive task frequency or oversized warehouses.

Cost considerations:

```text
CDC volume
Task frequency
Warehouse size
Execution duration
Idle/resume behavior
Number of dependent transformations
```

Recommended approach:

1. Measure actual rows/run.
2. Measure execution duration.
3. Size the warehouse to meet the freshness SLA.
4. Avoid unnecessarily frequent polling.
5. Use stream-data conditions to avoid unnecessary task work.
6. Reassess when CDC volume changes materially.

Cost optimization must not compromise correctness or recovery capability.

WHEN predicates can use cloud-services resources even for skipped runs; false positives can start a warehouse. A resume has a minimum compute charge and cached data may be cold. Compare actual credits per successful processed workload and latency rather than assuming every one-minute schedule is free.

---

## 87.39 Performance Optimization

### Keep CDC transformations incremental

Avoid turning an incremental pipeline into a full-table transformation.

Bad pattern:

```sql
MERGE INTO target
USING (
    SELECT ... FROM very_large_source_table
) ...;
```

when only a small number of records changed.

Better:

```text
Stream/change set
      |
Transform changed rows only
      |
MERGE changed keys only
```

### Reduce multiple events per key

```sql
QUALIFY ROW_NUMBER() OVER (
    PARTITION BY EMPI_ID
    ORDER BY SOURCE_SEQUENCE DESC
) = 1
```

### Monitor target growth

Large target tables may require physical design and query optimization based on actual access patterns. Do not introduce clustering automatically without evidence that it provides benefit.

ROW_NUMBER by SOURCE_SEQUENCE is an illustrative event-log pattern; require a stable source-defined tie-breaker or fail when conflicting versions tie. Do not use it to suppress invalid duplicate current-state rows. The worked procedure reads only stream deltas; target affected-key scans still depend on pruning and workload design.

---

## 87.40 Task Graph Extension

A larger pipeline may require multiple dependent stages.

Example:

```text
ROOT_CDC_TASK
      |
      v
VALIDATE_TASK
      |
      v
L2_MERGE_TASK
      |
      +------> RECONCILIATION_TASK
      |
      +------> DOWNSTREAM_REFRESH_TASK
```

Task graphs should make dependencies explicit rather than relying on unrelated schedules that can race each other.

Each stage should define:

- Input contract
- Success criteria
- Failure behavior
- Retry/recovery behavior
- Monitoring ownership

Tasks in a graph generally run in separate transactions. Do not consume a stream in a staging task and assume subsequent validation/MERGE can roll back its offset. Either keep offset and target DML atomic in a single task/procedure (as here), or commit the consumed changes into a durable, replayable run ledger with independent downstream checkpoints and idempotent target writes. Prevent overlapping graphs from racing the same target.

---

## 87.41 End-to-End Hands-On Lab

### Lab objective

Prove that the pipeline correctly handles insert, update, delete, retry-safe processing, and monitoring.

### Step 1 — Confirm clean baseline

```sql
SELECT * FROM DAP.L1.EMPI_SOURCE ORDER BY EMPI_ID;
SELECT * FROM DAP.L2.EMPI ORDER BY EMPI_ID;
```

### Step 2 — Generate an insert

```sql
INSERT INTO DAP.L1.EMPI_SOURCE
VALUES (
    2001,
    'Test',
    'Insert',
    'ACTIVE',
    CURRENT_TIMESTAMP(),
    'LAB'
);
```

### Step 3 — Generate an update

```sql
UPDATE DAP.L1.EMPI_SOURCE
SET
    STATUS = 'INACTIVE',
    UPDATED_AT = CURRENT_TIMESTAMP()
WHERE EMPI_ID = 1003;
```

### Step 4 — Generate a delete

```sql
DELETE FROM DAP.L1.EMPI_SOURCE
WHERE EMPI_ID = 1004;
```

### Step 5 — Verify pending CDC

```sql
SELECT SYSTEM$STREAM_HAS_DATA('DAP.L1.EMPI_SOURCE_STREAM');
```

Expected:

```text
TRUE
```

### Step 6 — Execute CDC

```sql
CALL DAP.CONTROL.PROCESS_EMPI_CDC();
```

### Step 7 — Validate target

```sql
SELECT *
FROM DAP.L2.EMPI
WHERE EMPI_ID IN (1003, 1004, 2001)
ORDER BY EMPI_ID;
```

Expected:

```text
1003 -> INACTIVE
1004 -> absent
2001 -> ACTIVE
```

### Step 8 — Validate audit

```sql
SELECT *
FROM DAP.CONTROL.CDC_PIPELINE_AUDIT
ORDER BY STARTED_AT DESC
LIMIT 10;
```

### Step 9 — Validate stream consumption

```sql
SELECT SYSTEM$STREAM_HAS_DATA('DAP.L1.EMPI_SOURCE_STREAM');
```

### Step 10 — Reconcile

```sql
SELECT S.EMPI_ID
FROM DAP.L1.EMPI_SOURCE S
FULL OUTER JOIN DAP.L2.EMPI T
    ON S.EMPI_ID = T.EMPI_ID
WHERE S.EMPI_ID IS NULL
   OR T.EMPI_ID IS NULL;
```

Expected for a correctly synchronized current-state model:

```text
0 unexpected differences
```

Run the manual steps only after the first manual test in 87.13, with the task suspended and no execution in progress, and no other source writes. Expected final target keys: 1001, 1003, 2001; three rows. The last reconciliation SELECT detects missing keys but not attribute or duplicate errors; also run 87.30's full checks. Resume the task only after the manual/failure tests succeed.

---

## 87.42 Failure Injection Lab

A production tutorial should test failure behavior, not only the happy path. Use only the isolated synthetic lab, with a bounded warehouse and task paused before manual calls. Record target counts, attributes, pending stream delta, audit and query IDs before/after each test.

### Test 1 — Task suspension and catch-up

Suspend the lab task; wait for any in-flight run to finish. Generate a new source change and verify it remains pending using SELECT and SYSTEM$STREAM_HAS_DATA. Resume the task after approval, verify catch-up and reconcile. Suspend again for the manual tests.

### Test 2 — Rollback after target DML

In a **separate disposable lab copy** of the procedure only, insert a deliberate RAISE of a declared test exception after the MERGE and before the success-audit insert / COMMIT. Use a new synthetic change, capture pre-run target state and stream delta, and call the lab failure version with automation paused. Expected: error surfaced, target unchanged, stream records still present, no SUCCESS row, and a FAILED audit row if failure logging succeeds. Call the normal procedure, verify the pending change is applied exactly once and reconcile. Also test failure when duplicate CDC business keys are presented; do not leave the source in an invalid state.

### Test 3 — Repeat / false positive / key replacement

Call the normal procedure again without new source changes; target state remains unchanged. Test an insert followed by delete between offsets (net zero), a delete and reinsert of the same key, and an approved key change. Verify final current-state equality and expected delta metrics.

### Test 4 — Out-of-order event

This is a separate acceptance test of the upstream/event pipeline with version and tombstone logic: submit older version after newer, and older insert after newer delete. Verify neither overwrites/resurrects the newer state. The worked current-state mirror does not implement that upstream ordering rule; fail readiness if the actual external CDC implementation lacks it.

### Test 5 — Recovery cutover

In a disposable lab, exercise the documented recovery procedure from a retained synthetic snapshot/event log with source-write coordination. Reconcile data and stream boundary before allowing the task to consume again. Record measured recovery time and missing-data window; do not force live stream staleness or replace a production stream.

---

## 87.43 Production Acceptance Criteria

The CDC pipeline is ready for production only when all required checks pass.

### Functional

- [ ] Inserts reach target.
- [ ] Updates reach target.
- [ ] Deletes follow the approved delete policy.
- [ ] Multiple events for the same key are deterministic.
- [ ] Duplicate/replayed input does not corrupt target state.
- [ ] Out-of-order handling is defined.

### Reliability

- [ ] Failure does not silently lose pending changes.
- [ ] Recovery procedure is documented and tested.
- [ ] Durable replay source exists for the required recovery horizon.
- [ ] Backfill procedure is defined.
- [ ] Stream staleness risk is monitored.

### Observability

- [ ] Task execution is monitored.
- [ ] Pipeline audit records are retained.
- [ ] Freshness/lag is monitored.
- [ ] Data-quality failures are visible.
- [ ] Reconciliation is implemented.

### Security

- [ ] Least-privilege execution role is used.
- [ ] Sensitive data controls are applied.
- [ ] Administrative roles are not used for normal execution.

### Performance and cost

- [ ] Warehouse sizing is validated.
- [ ] Task frequency matches the SLA.
- [ ] Incremental processing avoids unnecessary full scans.
- [ ] Cost baseline is documented.

These are execution gates, not assertions that tests have run. Out-of-order event ordering, durable replay, approved deletion policy, role grants and reconciliation must be proven for the actual design, including upstream components. Any required failing or unverified criterion blocks production release.

---

## 87.44 Production Runbook

### Normal operation

Check:

```text
Task healthy
Last successful run within SLA
Stream not stale
CDC lag acceptable
No unexpected quarantine growth
Reconciliation healthy
```

### Pipeline delayed

```text
1. Check source activity.
2. Check stream pending state.
3. Check task status.
4. Check task history.
5. Check warehouse availability.
6. Check procedure/audit failures.
7. Estimate lag.
8. Recover processing.
9. Reconcile target.
```

### Pipeline failed

```text
1. Stop repeated failure if necessary.
2. Preserve evidence.
3. Identify last successful run.
4. Determine pending/missing change range.
5. Correct root cause.
6. Replay/reprocess safely.
7. Reconcile source and target.
8. Resume automation.
9. Monitor until backlog is cleared.
```

### Stream stale

```text
1. Do not assume no changes were lost.
2. Identify the affected time/change range.
3. Recover from durable source/history.
4. Rebuild current target state as required.
5. Re-establish the stream.
6. Validate reconciliation.
7. Resume automated CDC.
```

---

## 87.45 Production Case Study

Assume an EMPI source receives continuous member updates.

Normal workload:

```text
20 million current records
100,000 changes/hour
95% updates
4% inserts
1% deletes
```

A full-table rebuild every few minutes would repeatedly scan and transform millions of unchanged rows.

Incremental architecture:

```text
EMPI source table
      |
      v
Snowflake stream
      |
      v
CDC task
      |
      v
Validate changed keys
      |
      v
MERGE / DELETE
      |
      v
DAP.L2.EMPI
      |
      +--> reconciliation
      +--> audit
      +--> downstream consumers
```

Incident scenario:

```text
CDC task fails for 45 minutes.
```

Correct operational response:

1. Detect the failure through task/audit monitoring.
2. Confirm the stream remains valid and pending changes exist.
3. Fix the failure.
4. Resume CDC processing.
5. Measure backlog clearance and freshness.
6. Reconcile the affected interval/current state.
7. Confirm downstream consumers are current.

The incident is not resolved merely because the task succeeds again. It is resolved when data correctness and freshness are demonstrated.

The quoted event distribution is a hypothetical upstream workload, not measured stream delta records. Capacity-test effective net changes, peak backlog clearing and freshness under a realistic failure window; confirm durable replay/retention is sufficient.

---

## 87.46 Anti-Patterns

Avoid these designs.

### Anti-pattern 1

```text
Use UPDATED_AT > last_timestamp with no tie-breaker.
```

Risk: missed records at timestamp boundaries.

### Anti-pattern 2

```text
Advance watermark before target commit.
```

Risk: permanent data loss after failure.

### Anti-pattern 3

```text
Treat every stream DELETE as a business delete.
```

Risk: update pairs can be misinterpreted.

### Anti-pattern 4

```text
MERGE multiple source rows into one target key without deterministic reduction.
```

Risk: incorrect or non-deterministic results.

### Anti-pattern 5

```text
Assume task SUCCESS means data is correct.
```

Risk: logical errors remain undetected.

### Anti-pattern 6

```text
Use stream retention as the only disaster-recovery strategy.
```

Risk: unrecoverable gaps after staleness/retention loss.

### Anti-pattern 7

```text
Run live CDC and historical backfill against the same keys without ordering rules.
```

Risk: older data overwrites newer state.

Additional anti-pattern: CTAS or any implicit-commit DDL inside the transaction intended to atomically consume a stream and update the target. Another is splitting stream consumption and target mutation across separate task transactions without durable checkpoints. Both can lose unprocessed changes on failure.

---

## 87.47 Automation Opportunities

The following checks can be automated:

```text
Task failure detection
Last-success SLA monitoring
Stream staleness warning
Pending-change detection
CDC volume anomaly detection
Quarantine threshold monitoring
Source-target reconciliation
Backlog/lag alerting
Warehouse cost monitoring
Schema drift detection
```

A mature CDC platform should make these controls reusable across pipelines rather than implementing them independently for every dataset.

---

## 87.48 Key Production Principles

### Principle 1

```text
CDC is a correctness problem before it is a performance optimization.
```

### Principle 2

```text
Incremental processing must have a deterministic position or change boundary.
```

### Principle 3

```text
MERGE does not automatically make a pipeline idempotent; source deduplication and ordering still matter.
```

### Principle 4

```text
Deletes, duplicates, and out-of-order events are normal CDC design cases, not edge cases to ignore.
```

### Principle 5

```text
A pipeline is recoverable only when the required source history remains available.
```

### Principle 6

```text
Operational success requires both pipeline execution health and data reconciliation.
```

---

## 87.49 Final Architecture

```text
                   +----------------------+
                   | Upstream Source      |
                   +----------+-----------+
                              |
                              v
                   +----------------------+
                   | DAP.L1.EMPI_SOURCE   |
                   +----------+-----------+
                              |
                              v
                   +----------------------+
                   | Snowflake Stream     |
                   | CDC change set       |
                   +----------+-----------+
                              |
                    SYSTEM$STREAM_HAS_DATA
                              |
                              v
                   +----------------------+
                   | Snowflake Task       |
                   +----------+-----------+
                              |
                              v
                   +----------------------+
                   | CDC Procedure        |
                   | Transaction          |
                   | Deduplication        |
                   | Delete handling      |
                   | MERGE                |
                   +----+------------+----+
                        |            |
                        v            v
              +-------------+   +----------------+
              | DAP.L2.EMPI |   | Audit / Errors |
              +------+------+   +----------------+
                     |
                     v
              +------------------+
              | Reconciliation   |
              | Freshness / Lag  |
              +--------+---------+
                       |
                       v
              +------------------+
              | Consumers        |
              +------------------+
```

---

## 87.50 Chapter Summary

In this project you built a production-oriented Snowflake CDC and incremental pipeline using Streams, Tasks, transactional processing, and `MERGE`.

You covered:

- CDC architecture
- Snowflake Streams
- Stream metadata
- Insert/update/delete handling
- Transactional stream processing
- `MERGE`-based upserts
- Snowflake Tasks
- Audit tables
- Watermark patterns
- Safety windows
- Idempotency
- Duplicate handling
- Out-of-order events
- Hard and soft deletes
- CDC with SCD models
- Stream staleness
- Failure recovery
- Quarantine handling
- Replay
- Backfill
- Reconciliation
- Lag monitoring
- Alerting
- Security
- Cost optimization
- Performance
- Task graphs
- Failure-injection testing
- Production acceptance criteria
- Operational runbooks

The central lesson is:

> A production CDC pipeline is not complete when changed rows merely reach the target. It is complete when change ordering, duplicate handling, deletes, failure recovery, replay, reconciliation, monitoring, security, and operational ownership are all defined and tested.

---

## Chapter 87 Completion Checklist

- [ ] CDC architecture understood
- [ ] Source and target tables created
- [ ] Stream created and validated
- [ ] Stream metadata understood
- [ ] Insert handling tested
- [ ] Update handling tested
- [ ] Delete handling tested
- [ ] CDC procedure implemented
- [ ] Transaction behavior validated
- [ ] `MERGE` logic validated
- [ ] Task created and monitored
- [ ] Audit records validated
- [ ] Idempotency tested
- [ ] Duplicate handling defined
- [ ] Out-of-order handling defined
- [ ] Watermark alternative understood
- [ ] Stream staleness monitoring defined
- [ ] Replay source identified
- [ ] Backfill procedure documented
- [ ] Reconciliation implemented
- [ ] Freshness/lag monitoring implemented
- [ ] Security reviewed
- [ ] Cost/performance baseline reviewed
- [ ] Failure-injection tests completed
- [ ] Production runbook reviewed

**Chapter 87 status: Documentation validation complete; live Snowflake SQL, task execution, rollback and failure-injection tests pending. This tutorial is not a production deployment certification.**

### Official references

- [Introduction to streams](https://docs.snowflake.com/en/user-guide/streams-intro)
- [Managing streams and staleness](https://docs.snowflake.com/en/user-guide/streams-manage)
- [CREATE STREAM](https://docs.snowflake.com/en/sql-reference/sql/create-stream)
- [CHANGES clause](https://docs.snowflake.com/en/sql-reference/constructs/changes)
- [Transactions](https://docs.snowflake.com/en/sql-reference/transactions)
- [Snowflake Scripting procedures](https://docs.snowflake.com/en/developer-guide/stored-procedure/stored-procedures-snowflake-scripting)
- [Owner and caller rights](https://docs.snowflake.com/en/developer-guide/stored-procedure/stored-procedures-rights)
- [RAISE](https://docs.snowflake.com/en/sql-reference/snowflake-scripting/raise)
- [MERGE](https://docs.snowflake.com/en/sql-reference/sql/merge)
- [CREATE TASK](https://docs.snowflake.com/en/sql-reference/sql/create-task)
- [Task history](https://docs.snowflake.com/en/sql-reference/functions/task_history)
- [Troubleshooting tasks](https://docs.snowflake.com/en/user-guide/tasks-ts)

