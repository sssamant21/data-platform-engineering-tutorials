# Chapter 87 — Snowflake CDC / Incremental Pipeline Project

## 87.1 Introduction

Chapter 86 built a production batch-ingestion pipeline. This chapter extends that foundation into a production-oriented **Change Data Capture (CDC) and incremental processing pipeline** in Snowflake.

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


## 87.2 Project objective

Keep a current-state EMPI table synchronized with the last consumed source boundary.

| Component | Responsibility |
| --- | --- |
| CH87_LAB.L1.EMPI_SOURCE | Authoritative current state with one non-null global EMPI_ID per row |
| EMPI_SOURCE_STREAM | Standard stream showing net changes since the last committed consumption |
| EMPI_CDC_TASK | Schedule a check for pending work |
| PROCESS_EMPI_CDC | Capture changes, verify prior state, delete or upsert and verify final state |
| CH87_LAB.L2.EMPI | Current consumer view of accepted records |
| CDC_PIPELINE_AUDIT | Record run IDs, timing, affected rows and sanitized failures |

The source writer must resolve event ordering before committing current state. Use a composite key everywhere if IDs are source-scoped. This lab permits hard deletes. Event replay and complete version history require a separate ordered log and tombstones, covered in 87.16–87.22.

**Lab order.** Use 87.5–87.13 for setup and the first manual call. Create the task suspended in 87.14. Sections 87.16–87.22 describe alternatives. Run the second manual exercise in 87.41 before the controlled tests in 87.42. Keep scheduled execution disabled outside the approved test window.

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


## 87.5 Create the Project Objects

For the lab, substitute a unique, approved nonproduction database for every CH87_LAB reference, and a unique lab warehouse for CH87_LAB_WH. Chapter 86 uses a different schema and composite key. Keep its objects separate. Verify account/region/role before running DDL, use synthetic data and a bounded credit budget. Setup statements are intended for a fresh lab namespace only. If objects exist, stop and inspect their definitions; never replace a live source, stream, task or target.

Check the connection first. Compare these values with your approved sandbox inventory.

```sql
SELECT CURRENT_ORGANIZATION_NAME(), CURRENT_ACCOUNT_NAME(), CURRENT_REGION(),
       CURRENT_ROLE(), CURRENT_DATABASE(), CURRENT_WAREHOUSE(), CURRENT_TRANSACTION();
SHOW PARAMETERS LIKE 'AUTOCOMMIT' IN SESSION;
SHOW PARAMETERS LIKE 'ERROR_ON_NONDETERMINISTIC_MERGE' IN SESSION;
```

Only after verifying the account, run the following setup as the authorized deployment role.

```sql
CREATE DATABASE CH87_LAB;

CREATE SCHEMA CH87_LAB.L1;
CREATE SCHEMA CH87_LAB.L2;
CREATE SCHEMA CH87_LAB.CONTROL;
```

Create the source table:

```sql
CREATE TABLE CH87_LAB.L1.EMPI_SOURCE (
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
CREATE TABLE CH87_LAB.L2.EMPI (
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
CREATE WAREHOUSE CH87_LAB_WH
  WAREHOUSE_SIZE = 'XSMALL'
  AUTO_SUSPEND = 60
  AUTO_RESUME = TRUE
  INITIALLY_SUSPENDED = TRUE;
```

Use the actual distinct sandbox warehouse name and select it with USE WAREHOUSE before manual testing. Stop on any creation error. Use a fresh session with no open transaction and AUTOCOMMIT enabled for the lab.


## 87.6 Load Initial Source Data

```sql
INSERT INTO CH87_LAB.L1.EMPI_SOURCE
    (EMPI_ID, FIRST_NAME, LAST_NAME, STATUS, UPDATED_AT, SOURCE_SYSTEM)
VALUES
    (1001, 'Alice', 'Brown', 'ACTIVE', CURRENT_TIMESTAMP(), 'CRM'),
    (1002, 'Bob',   'Smith', 'ACTIVE', CURRENT_TIMESTAMP(), 'CRM'),
    (1003, 'Carol', 'Jones', 'ACTIVE', CURRENT_TIMESTAMP(), 'CRM');
```

Verify:

```sql
SELECT *
FROM CH87_LAB.L1.EMPI_SOURCE
ORDER BY EMPI_ID;
```

Pause all other source writes now and keep them paused through 87.7. Require three distinct source keys, three source rows and an empty target before copying. Never repeat the bootstrap INSERT on an existing target.

```sql
SELECT COUNT(*) AS source_rows, COUNT(DISTINCT empi_id) AS distinct_keys
FROM CH87_LAB.L1.EMPI_SOURCE;
SELECT COUNT(*) AS target_rows FROM CH87_LAB.L2.EMPI;
```

```sql
INSERT INTO CH87_LAB.L2.EMPI (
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
FROM CH87_LAB.L1.EMPI_SOURCE;
```

Bootstrap is a coordinated cutover: pause upstream writes, confirm one source row per EMPI_ID, load an empty target, reconcile source/target and create the stream (87.7) while source writes remain paused. Resume writes only after stream creation succeeds. Otherwise changes committed between the bootstrap snapshot and stream creation can be missed.

Example bootstrap checks (expected zero rows from each duplicate check and zero mismatches, with source writes paused):

```sql
SELECT EMPI_ID, COUNT(*) AS CNT
FROM CH87_LAB.L1.EMPI_SOURCE
GROUP BY EMPI_ID
HAVING COUNT(*) > 1 OR EMPI_ID IS NULL;

SELECT EMPI_ID, COUNT(*) AS CNT
FROM CH87_LAB.L2.EMPI
GROUP BY EMPI_ID
HAVING COUNT(*) > 1 OR EMPI_ID IS NULL;

SELECT COUNT(*) AS MISMATCH_COUNT
FROM CH87_LAB.L1.EMPI_SOURCE S
FULL OUTER JOIN CH87_LAB.L2.EMPI T ON S.EMPI_ID = T.EMPI_ID
WHERE S.EMPI_ID IS NULL OR T.EMPI_ID IS NULL
   OR S.FIRST_NAME IS DISTINCT FROM T.FIRST_NAME
   OR S.LAST_NAME IS DISTINCT FROM T.LAST_NAME
   OR S.STATUS IS DISTINCT FROM T.STATUS
   OR S.SOURCE_SYSTEM IS DISTINCT FROM T.SOURCE_SYSTEM
   OR S.UPDATED_AT IS DISTINCT FROM T.SOURCE_UPDATED_AT;
```

Any mismatch blocks bootstrap; do not create the stream and proceed until corrected. For zero-downtime deployment use an explicitly aligned snapshot and historical stream offset within available retention, with a tested catch-up/cutover plan.


## 87.7 Create a Snowflake Stream

A Snowflake Stream records change information for a source object between offsets.

Create the stream after the initial bootstrap:

```sql
CREATE STREAM CH87_LAB.L1.EMPI_SOURCE_STREAM
ON TABLE CH87_LAB.L1.EMPI_SOURCE;
```

Inspect it:

```sql
SHOW STREAMS IN SCHEMA CH87_LAB.L1;
```

Check whether the stream currently has data:

```sql
SELECT SYSTEM$STREAM_HAS_DATA('CH87_LAB.L1.EMPI_SOURCE_STREAM');
```

Expected immediately after creation:

```text
FALSE
```

The initial FALSE expectation assumes no source writes since stream creation; SYSTEM$STREAM_HAS_DATA can also return true without net rows. SELECT from a stream is nonconsuming. A stream has its own transactional offset; give independent consumers separate streams. Do not recreate an existing stream to troubleshoot because a new offset may discard unconsumed changes.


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
FROM CH87_LAB.L1.EMPI_SOURCE_STREAM;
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


## 87.9 Generate CDC Events

### Insert

```sql
INSERT INTO CH87_LAB.L1.EMPI_SOURCE
    (EMPI_ID, FIRST_NAME, LAST_NAME, STATUS, UPDATED_AT, SOURCE_SYSTEM)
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
UPDATE CH87_LAB.L1.EMPI_SOURCE
SET
    STATUS = 'INACTIVE',
    UPDATED_AT = CURRENT_TIMESTAMP()
WHERE EMPI_ID = 1001;
```

### Delete

```sql
DELETE FROM CH87_LAB.L1.EMPI_SOURCE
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
FROM CH87_LAB.L1.EMPI_SOURCE_STREAM
ORDER BY EMPI_ID, METADATA$ACTION;
```

The stream should now contain change records representing the insert, update, and delete operations.


## 87.10 CDC Processing Strategy

The inputs are a net delta from the authoritative current-state source. In this design a target key with an INSERT side is upserted; a key with a DELETE side and no INSERT for that key is removed. This covers a true delete, an ordinary update (old DELETE plus new INSERT of the same key), a delete/reinsert of the same key, and a permitted key change (old key removed, new key inserted).

```text
For each changed business key:
  if exactly one INSERT side exists -> upsert its final row
  else if a DELETE side exists     -> delete the key
```

Do not blindly delete all update DELETE sides or blindly ignore all of them when keys can change. The procedure rejects multiple INSERT or DELETE sides per business key instead of arbitrarily sorting by timestamp/ROW_ID. This relies on unique business keys at both source offset boundaries; invalid upstream state must be rejected. An append-only event feed requires different sequence/tombstone logic.


## 87.11 Create an Audit Table

Production pipelines need execution evidence.

```sql
CREATE TABLE CH87_LAB.CONTROL.CDC_PIPELINE_AUDIT (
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


## 87.12 Create the CDC Processing Procedure

### Pre-create the work table outside any processing transaction

Deploy once in the lab. A persistent, run-keyed work table avoids session naming ambiguity and can be cleared by DML. Protect it as sensitive source data, and define an appropriate retention policy; intermediate work is reconstructable from the still-unconsumed stream if a transaction fails.

```sql
CREATE TRANSIENT TABLE CH87_LAB.CONTROL.EMPI_CDC_WORK (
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
CREATE PROCEDURE CH87_LAB.CONTROL.PROCESS_EMPI_CDC()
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
    E_BOUNDARY EXCEPTION (-20002, 'CDC target disagrees with expected boundary');
    E_INVALID_KEYS EXCEPTION (-20001, 'Invalid or duplicate CDC business keys');
BEGIN
    BEGIN TRANSACTION;
    V_TX_OPEN := TRUE;

    INSERT INTO CH87_LAB.CONTROL.EMPI_CDC_WORK (
        RUN_ID, EMPI_ID, FIRST_NAME, LAST_NAME, STATUS, UPDATED_AT,
        SOURCE_SYSTEM, CDC_ACTION, CDC_ISUPDATE, CDC_ROW_ID
    )
    SELECT
        :V_RUN_ID, EMPI_ID, FIRST_NAME, LAST_NAME, STATUS, UPDATED_AT,
        SOURCE_SYSTEM, METADATA$ACTION, METADATA$ISUPDATE, METADATA$ROW_ID
    FROM CH87_LAB.L1.EMPI_SOURCE_STREAM;

    V_STREAM_ROWS := SQLROWCOUNT;

    -- Reject null keys or multiple before/after rows for a key.
    SELECT COUNT(*) INTO :V_BAD_KEYS
    FROM (
        SELECT EMPI_ID
        FROM CH87_LAB.CONTROL.EMPI_CDC_WORK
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
        FROM CH87_LAB.L2.EMPI T
        JOIN (
            SELECT DISTINCT EMPI_ID
            FROM CH87_LAB.CONTROL.EMPI_CDC_WORK
            WHERE RUN_ID = :V_RUN_ID
        ) S ON T.EMPI_ID = S.EMPI_ID
        GROUP BY T.EMPI_ID
        HAVING COUNT(*) > 1
    );

    IF (V_BAD_KEYS > 0) THEN
        RAISE E_INVALID_KEYS;
    END IF;

    -- Confirm the starting state before touching L2.
    -- A bare INSERT requires an absent key. A DELETE must match the old row.
    SELECT COUNT(*) INTO :V_BAD_KEYS
    FROM CH87_LAB.CONTROL.EMPI_CDC_WORK W
    LEFT JOIN CH87_LAB.L2.EMPI T ON T.EMPI_ID = W.EMPI_ID
    LEFT JOIN CH87_LAB.CONTROL.EMPI_CDC_WORK D
      ON D.RUN_ID = W.RUN_ID AND D.EMPI_ID = W.EMPI_ID
     AND D.CDC_ACTION = 'DELETE'
    WHERE W.RUN_ID = :V_RUN_ID AND (
        (W.CDC_ACTION = 'INSERT' AND D.EMPI_ID IS NULL AND T.EMPI_ID IS NOT NULL)
        OR (W.CDC_ACTION = 'DELETE' AND (
               T.EMPI_ID IS NULL
            OR T.FIRST_NAME IS DISTINCT FROM W.FIRST_NAME
            OR T.LAST_NAME IS DISTINCT FROM W.LAST_NAME
            OR T.STATUS IS DISTINCT FROM W.STATUS
            OR T.SOURCE_SYSTEM IS DISTINCT FROM W.SOURCE_SYSTEM
            OR T.SOURCE_UPDATED_AT IS DISTINCT FROM W.UPDATED_AT
        ))
    );
    IF (V_BAD_KEYS > 0) THEN
        RAISE E_BOUNDARY;
    END IF;

    -- A DELETE side without a final INSERT side means the key
    -- is absent at the stream's end boundary.
    DELETE FROM CH87_LAB.L2.EMPI
    USING (
        SELECT DISTINCT D.EMPI_ID
        FROM CH87_LAB.CONTROL.EMPI_CDC_WORK D
        WHERE D.RUN_ID = :V_RUN_ID
          AND D.CDC_ACTION = 'DELETE'
          AND NOT EXISTS (
              SELECT 1
              FROM CH87_LAB.CONTROL.EMPI_CDC_WORK I
              WHERE I.RUN_ID = :V_RUN_ID
                AND I.CDC_ACTION = 'INSERT'
                AND I.EMPI_ID = D.EMPI_ID
          )
    ) S
    WHERE EMPI.EMPI_ID = S.EMPI_ID;

    V_DELETE_ROWS := SQLROWCOUNT;

    MERGE INTO CH87_LAB.L2.EMPI T
    USING (
        SELECT EMPI_ID, FIRST_NAME, LAST_NAME, STATUS,
               UPDATED_AT, SOURCE_SYSTEM
        FROM CH87_LAB.CONTROL.EMPI_CDC_WORK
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

    -- Validate the ending state using the captured delta, before audit and commit.
    SELECT COUNT(*) INTO :V_BAD_KEYS
    FROM CH87_LAB.CONTROL.EMPI_CDC_WORK W
    LEFT JOIN CH87_LAB.L2.EMPI T ON T.EMPI_ID = W.EMPI_ID
    LEFT JOIN CH87_LAB.CONTROL.EMPI_CDC_WORK I
      ON I.RUN_ID = W.RUN_ID AND I.EMPI_ID = W.EMPI_ID
     AND I.CDC_ACTION = 'INSERT'
    WHERE W.RUN_ID = :V_RUN_ID AND (
        (W.CDC_ACTION = 'DELETE' AND I.EMPI_ID IS NULL AND T.EMPI_ID IS NOT NULL)
        OR (W.CDC_ACTION = 'INSERT' AND (
               T.EMPI_ID IS NULL
            OR T.FIRST_NAME IS DISTINCT FROM W.FIRST_NAME
            OR T.LAST_NAME IS DISTINCT FROM W.LAST_NAME
            OR T.STATUS IS DISTINCT FROM W.STATUS
            OR T.SOURCE_SYSTEM IS DISTINCT FROM W.SOURCE_SYSTEM
            OR T.SOURCE_UPDATED_AT IS DISTINCT FROM W.UPDATED_AT
        ))
    );
    IF (V_BAD_KEYS > 0) THEN
        RAISE E_BOUNDARY;
    END IF;

    INSERT INTO CH87_LAB.CONTROL.CDC_PIPELINE_AUDIT (
        RUN_ID, PIPELINE_NAME, STARTED_AT, COMPLETED_AT, STATUS,
        STREAM_ROWS, INSERT_UPDATE_ROWS, DELETE_ROWS
    ) VALUES (
        :V_RUN_ID, 'EMPI_CDC_PIPELINE', :V_STARTED_AT, CURRENT_TIMESTAMP(),
        'SUCCESS', :V_STREAM_ROWS, :V_UPSERT_ROWS, :V_DELETE_ROWS
    );

    DELETE FROM CH87_LAB.CONTROL.EMPI_CDC_WORK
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
        INSERT INTO CH87_LAB.CONTROL.CDC_PIPELINE_AUDIT (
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

### What the two target checks protect

An unchanged key can already exist in L2 when a faulty source writer inserts a second row under that key. The delta then contains one INSERT, so grouping the delta alone cannot catch it. The first check rejects the collision and verifies that each DELETE image agrees with the target before mutation. A matching DELETE plus INSERT can represent an update or replacement.

The second check requires the final INSERT image to match all mirrored fields and verifies removal of delete-only keys. Both checks use the captured changes. Reading the live source again could include later commits. Error −20002 requires investigation of source uniqueness, target drift, policy visibility and bootstrap alignment before retry. Periodically reconcile untouched keys using 87.30.

### Transaction boundaries and correctness

- All stream records are inserted into the work table in one explicit transaction. A committed DML statement referencing a stream advances its offset (even if no rows survive a filter); a standalone SELECT does not.
- The stream snapshot for an explicit transaction is bounded at transaction start; later source commits remain for subsequent processing. Standard table SELECT statements outside that stream do not necessarily share the same fixed snapshot, so do not reconcile against an advancing live source inside the run.
- DELETE, MERGE, success audit and work-table cleanup commit together with offset advancement; rollback preserves the pending delta and undoes target DML. The code has no DDL inside the transaction.
- STREAM_ROWS is the count of stream delta records, not the number of upstream events. DELETE_ROWS and INSERT_UPDATE_ROWS are affected target row counts captured immediately after DML (update-before/after pairs need not equal the sum).
- If the session disconnects or the client sees an ambiguous commit outcome, first reconcile the durable success audit, target state and stream status. A failure handler or task status cannot prove the transaction did not commit. If the audit itself fails, investigate task/query history and reconcile rather than assuming a FAILED row exists.
- The reference procedure enforces changed-key shape, starting and ending images and affected target uniqueness, but depends on validated uniqueness of the upstream current-state table; it cannot repair an invalid source or supply event ordering. Keep ERROR_ON_NONDETERMINISTIC_MERGE enabled. Apply additional business-quality checks before commit for production use.


## 87.13 Test the Procedure Manually

Before automating CDC, execute it manually.

```sql
CALL CH87_LAB.CONTROL.PROCESS_EMPI_CDC();
```

Verify target state:

```sql
SELECT *
FROM CH87_LAB.L2.EMPI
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
FROM CH87_LAB.CONTROL.CDC_PIPELINE_AUDIT
ORDER BY STARTED_AT DESC;
```

Verify stream state:

```sql
SELECT SYSTEM$STREAM_HAS_DATA('CH87_LAB.L1.EMPI_SOURCE_STREAM');
```

After successful transactional consumption, it should normally report no pending changes until new source DML occurs.

Run manually before resuming the task; once scheduled automation exists, suspend it and confirm no invocation is still running before a manual call. For the initial lab fixture expect 4 stream records (two for update, one insert, one delete), 2 affected upsert rows, 1 affected delete and 3 final target rows. When no source changes are pending a manual repeat should produce zero affected rows and not change target business state. If SYSTEM$STREAM_HAS_DATA is true but the stream has zero rows, this procedure still commits the DML consumption, avoiding repeated false-positive task runs.


## 87.14 Create a suspended task

Create the task only in the isolated lab. A one-minute schedule illustrates polling. Choose a production interval from measured latency, duration and cost.

```sql
CREATE TASK CH87_LAB.CONTROL.EMPI_CDC_TASK
    WAREHOUSE = CH87_LAB_WH
    SCHEDULE = '1 MINUTE'
    WHEN SYSTEM$STREAM_HAS_DATA('CH87_LAB.L1.EMPI_SOURCE_STREAM')
AS
    CALL CH87_LAB.CONTROL.PROCESS_EMPI_CDC();

SHOW TASKS LIKE 'EMPI_CDC_TASK' IN SCHEMA CH87_LAB.CONTROL;
```

Confirm the exact task name and SUSPENDED state. Do not resume it before the manual lab. A true condition can occur with zero net rows. The procedure handles that case by committing the consuming DML.

Verify task and procedure ownership using 87.37. A scheduled task can skip a scheduled start when the prior invocation is still running. That scheduling behavior cannot prevent an independent manual CALL. Restrict invocation to one consumer, review timeout and automatic suspension settings, and monitor skipped runs.

## 87.15 Monitor scheduled execution

Use the task’s unqualified name with explicit database and schema filters. Include skipped and canceled runs as well as errors.

```sql
SELECT name, state, scheduled_time, query_start_time, completed_time,
       query_id, error_code
FROM TABLE(CH87_LAB.INFORMATION_SCHEMA.TASK_HISTORY(
    TASK_NAME => 'EMPI_CDC_TASK',
    DATABASE_NAME => 'CH87_LAB',
    SCHEMA_NAME => 'CONTROL',
    SCHEDULED_TIME_RANGE_START => DATEADD('day', -1, CURRENT_TIMESTAMP()),
    SCHEDULED_TIME_RANGE_END => CURRENT_TIMESTAMP(),
    RESULT_LIMIT => 10000
))
ORDER BY scheduled_time DESC;
```

For failure triage, add `ERROR_ONLY => TRUE` inside the function or narrow the interval. An outer filter runs after the result limit. Verify permissions and time coverage when rows are absent.

```sql
SELECT run_id, started_at, completed_at, status, stream_rows,
       insert_update_rows, delete_rows
FROM CH87_LAB.CONTROL.CDC_PIPELINE_AUDIT
WHERE pipeline_name = 'EMPI_CDC_PIPELINE'
ORDER BY started_at DESC
LIMIT 50;
```

Correlate scheduler query IDs with the procedure result and audit run ID when available. The audit table does not record skipped schedules. A task success alone cannot prove target accuracy.

## 87.16 Alternative pattern using an ordered cursor

This separate example assumes a source log with a single ordered sequence and a confirmed contiguous upper bound. Persist one committed cursor per pipeline and source partition where applicable. The producer must guarantee that no earlier event can arrive after the bound is declared complete.

```sql
WITH source_log AS (
    SELECT 100 AS seq, 'UPDATE' AS operation
    UNION ALL SELECT 101, 'DELETE'
    UNION ALL SELECT 102, 'INSERT'
), bounds AS (
    SELECT 100 AS committed_seq, 101 AS upper_seq
)
SELECT seq, operation
FROM source_log CROSS JOIN bounds
WHERE seq > committed_seq AND seq <= upper_seq
ORDER BY seq;
```

Only 101 is eligible. Apply its deletion and persist cursor 101 in the same transaction. A rollback must leave the cursor at 100. Sequence 102 waits for a later complete interval. Never infer a gap-free upper bound from the largest observed ID.

## 87.17 Timestamp overlap and late delivery

A timestamp extractor might reread the five minutes before its committed watermark up to a fixed snapshot boundary. A row arriving six minutes late can still be missed. Equal timestamps also create problems when paging across a boundary. A stable secondary key helps with pagination but cannot recover physical deletes.

Use a durable event ID to recognize repeated observations and a source version to decide which value wins. Persist the new bound with the target changes. If lateness is unbounded, retain a replay log or perform periodic snapshot reconciliation.

## 87.18 Idempotency in the mirror

After the first successful call, record the target values and MODIFIED_AT. With no new source changes, call the procedure again. Expect a new audit record, zero target writes and unchanged business timestamps.

The stream offset prevents re-reading a committed delta. If an old delta is manually injected into the work table, the starting-state guard may reject it. Recovery uses the verified offset or a coordinated rebuild. Replaying arbitrary historical rows into this mirror is unsafe.

## 87.19 Duplicate events in an external feed

A connector retry may deliver the same event ID twice. Compare its source, key, operation, sequence and canonical payload with the stored event. An identical repeat is harmless. The same ID carrying different content requires quarantine or rejection.

Record accepted identities in the same transaction as the target and cursor. Serialize writers or use an atomic claim. Standard Snowflake tables generally do not enforce unique keys. Retain deduplication evidence for at least the replay horizon.

## 87.20 Practice ordering updates and tombstones

This read-only exercise is separate from the mirror procedure. Each row is an independent comparison with a stored version. The sample state token represents all business content and the operation, including deletion. Both tokens and sequences are required.

```sql
WITH cases AS (
    SELECT 'A' AS sample_id, 101 AS stored_seq, 'INACTIVE' AS stored_state,
           100 AS incoming_seq, 'ACTIVE' AS incoming_state
    UNION ALL SELECT 'B', 102, 'DELETED', 101, 'ACTIVE'
    UNION ALL SELECT 'C', 102, 'DELETED', 102, 'DELETED'
    UNION ALL SELECT 'D', 102, 'DELETED', 102, 'ACTIVE'
    UNION ALL SELECT 'E', 101, 'ACTIVE', 102, 'DELETED'
    UNION ALL SELECT 'F', 102, 'DELETED', NULL, 'ACTIVE'
)
SELECT sample_id,
       CASE WHEN stored_seq IS NULL OR incoming_seq IS NULL
              OR stored_state IS NULL OR incoming_state IS NULL THEN 'REJECT'
            WHEN incoming_seq < stored_seq THEN 'STALE'
            WHEN incoming_seq > stored_seq THEN 'APPLY'
            WHEN incoming_state = stored_state THEN 'REPEAT'
            ELSE 'CONFLICT' END AS decision
FROM cases
ORDER BY sample_id;
```

A and B are stale. B cannot resurrect a deleted key because the tombstone retains version 102. C repeats the same deletion. D conflicts at an equal version. E applies a newer deletion. F lacks ordering evidence. Define whether a newer insert can reopen a deleted key under your business rules.

## 87.21 Delete policies

| Policy | Consumer behavior | Recovery consideration |
| --- | --- | --- |
| Hard delete in the lab | The row disappears from current results | Time Travel and Fail-safe can retain storage copies |
| Soft delete | Filter rows marked deleted from active views | Carry deletion time and source sequence |
| Versioned history | Close the prior validity interval | Preserve ordering and prevent overlapping versions |

Obtain approval for the chosen retention and deletion semantics. A feed that permits out-of-order events needs durable delete-version evidence even when a serving table physically removes the row.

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


## 87.23 Stream Staleness

Streams cannot be ignored indefinitely.

Snowflake data retention and stream offset behavior must be considered operationally. A stream that is not consumed within the applicable retention window can become stale and may need to be recreated.

Check stream metadata:

```sql
SHOW STREAMS IN SCHEMA CH87_LAB.L1;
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


## 87.24 Task fails before processing

A failed task launch leaves the delta available until consumption or staleness. Inspect task history, ownership, warehouse access and stream status. Verify no invocation is active and confirm the intended recovery point before restarting. Afterward reconcile the target and consumer freshness.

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


## 87.26 Bad records and quarantine

The mirror rolls back the whole run on invalid key shape or a target mismatch. Capture a sanitized error code after rollback and alert the data owner. Repeated retries cannot repair a broken source contract. Check the source, the stream delta and the previous target before approving a correction.

A different design can accept valid records while isolating rejects. It must persist every rejected change with identity, version, reason and replay state in the same transaction that consumes the stream. A filtered consuming statement can advance past every excluded record. Protect quarantine data like the source and verify reprocessing before enabling partial acceptance.

## 87.27 Replay Strategy

A production CDC design needs a replay mechanism independent of normal forward processing.

Possible replay sources:

- Retained raw files
- Durable source CDC log
- Kafka topic retention
- Landing/history table
- Time Travel, where applicable and within retention
- Upstream system re-extraction

Keep an immutable recovery source independent of the active stream. Verify its coverage and retention before the first bootstrap.

For staleness recovery, pause the CDC task and coordinate upstream writes, identify the last successful boundary and replay from authoritative retained data or rebuild a verified current-state snapshot. Create a new stream only at a proven consistent boundary; source writes during the gap must be captured or paused. Retain immutable history independently of stream offset, with business-approved retention and security. Do not treat CREATE OR REPLACE STREAM as a repair by itself.


## 87.28 Backfill Strategy

CDC handles forward changes. Backfill repairs or loads historical ranges.

Do not blindly run a large backfill through the normal low-latency task.

Stage the requested range separately. Validate its keys and source versions, compare proposed changes with the current target and obtain approval before publishing under an exclusive writer claim.

Backfill should define:

- Time/key range
- Expected row count
- Dedicated warehouse if appropriate
- Duplicate handling
- Conflict rules with live CDC
- Reconciliation
- Rollback/recovery plan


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


## 87.30 Reconcile the complete mirror

For the lab, pause source writes, finish consumption and confirm no other invocation is active. For a live pipeline, use a source snapshot corresponding to the committed offset. Comparing a moving source to an older target can produce false alarms.

The following check reports only counts. It detects duplicate keys, missing rows and differences across all mirrored attributes, including changes to or from SQL NULL.

```sql
WITH src AS (
    SELECT empi_id, first_name, last_name, status, source_system, updated_at,
           COUNT(*) OVER (PARTITION BY empi_id) AS copies
    FROM CH87_LAB.L1.EMPI_SOURCE
), tgt AS (
    SELECT empi_id, first_name, last_name, status, source_system, source_updated_at,
           COUNT(*) OVER (PARTITION BY empi_id) AS copies
    FROM CH87_LAB.L2.EMPI
), checked AS (
    SELECT COALESCE(s.empi_id, t.empi_id) AS key_id,
           CASE WHEN s.copies > 1 OR t.copies > 1 THEN 'DUPLICATE'
                WHEN s.empi_id IS NULL THEN 'TARGET_ONLY'
                WHEN t.empi_id IS NULL THEN 'SOURCE_ONLY'
                WHEN s.first_name IS DISTINCT FROM t.first_name
                  OR s.last_name IS DISTINCT FROM t.last_name
                  OR s.status IS DISTINCT FROM t.status
                  OR s.source_system IS DISTINCT FROM t.source_system
                  OR s.updated_at IS DISTINCT FROM t.source_updated_at
                  THEN 'DIFFERENT'
                ELSE 'MATCHED' END AS outcome
    FROM src s FULL OUTER JOIN tgt t ON s.empi_id = t.empi_id
)
SELECT outcome, COUNT(DISTINCT key_id) AS key_count
FROM checked
GROUP BY outcome
ORDER BY outcome;
```

Both lab tables enforce non-null identifiers. After 87.13 or 87.41, expect only MATCHED with three keys. Any other category blocks acceptance. An empty result means both visible inputs are empty, which fails this fixture. Check role visibility and masking first. At scale, schedule bounded partitions with documented coverage and retain periodic full reconciliation.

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
FROM CH87_LAB.L2.EMPI;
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


## 87.34 Troubleshooting runbook

Start with read-only checks. Use the source delivery ledger to establish whether work is due. Compare its watermark with the applied watermark if the application provides one.

```sql
SHOW STREAMS IN SCHEMA CH87_LAB.L1;
SHOW TASKS LIKE 'EMPI_CDC_TASK' IN SCHEMA CH87_LAB.CONTROL;
SELECT SYSTEM$STREAM_HAS_DATA('CH87_LAB.L1.EMPI_SOURCE_STREAM');

SELECT METADATA$ACTION AS change_action,
       METADATA$ISUPDATE AS update_side, COUNT(*) AS delta_rows
FROM CH87_LAB.L1.EMPI_SOURCE_STREAM
GROUP BY 1, 2;
```

1. Check STALE and STALE_AFTER before interpreting an empty delta. A stream SELECT leaves the offset in place. Bound the cost of scanning a large backlog.
2. Compare task history and run audit using 87.15. A skipped schedule may be expected when the source is idle. A missing audit record can also indicate failure before the handler ran.
3. For error −20001, investigate duplicate keys. For −20002, verify the previous target and the captured change boundary. The work table is rolled back on failure, so preserve evidence from the still-pending stream and historical snapshots under restricted access.
4. Resolve any in-flight transaction, fix the cause and follow 87.27 for a stale stream. Confirm freshness and run 87.30 before closing the incident.

## 87.35 Common production problems

| Symptom | Evidence to inspect | Recovery |
| --- | --- | --- |
| Task suspended | Last run, automatic suspension, active maintenance | Obtain owner approval and verify exclusive access before resuming |
| Stream stale | Retained source history and last verified boundary | Rebuild and align the new offset using 87.27 |
| Duplicate target keys | Inconsistent bootstrap or competing writers | Stop writes and restore a verified unique snapshot |
| Older events overwrite current values | Source version assignment and tombstones | Correct ordering upstream before rebuilding the mirror |
| Deletes never reach consumers | Stream type, change capture and consumer filters | Verify the approved delete policy end to end |

Do not resume a task during a manual call, backfill or unresolved commit. Recreating the stream at the current time can skip the entire missing interval.

## 87.36 Schema evolution

Compare source, work-table and target definitions before release. Test nullable additions, type conversions, timestamp precision, field removal and key changes with an unconsumed delta. A stream can reference historical data that is incompatible with a changed source schema.

For compatible additions, deploy downstream support first and verify the new field in both comparison checks. For breaking changes, coordinate a final consumption window, pause writers, reconcile the old boundary and plan an aligned migration with rollback. Do not replace the source under an active stream.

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


## 87.39 Performance optimization

Profile the stream capture, key checks, target DELETE, MERGE and final verification separately. A small delta can still trigger large target scans. Compare partitions scanned, spill, elapsed time and credits at equivalent load before changing warehouse size or clustering.

Keep run IDs in every work-table join. The procedure rejects ambiguous current-state rows. Reducing them with ROW_NUMBER could hide a producer defect. Only reduce ordered events after defining how to handle equal versions and conflicting payloads.

## 87.40 Task graph extension

Keep stream consumption, target changes, affected-key verification and the success audit in the same procedure transaction. A dependent task can reconcile a committed run, followed by consumer refresh once validation passes. Give each stage a run identifier, retry policy and owner.

Separate tasks do not share rollback. If a staging task must consume the stream independently, commit the delta into durable replay storage first. Keep downstream checkpoints and idempotent writes. Prevent a failed reconciliation from triggering publication and prevent overlapping writers.

## 87.41 End-to-End Hands-On Lab

### Lab objective

Prove that the pipeline correctly handles insert, update, delete, retry-safe processing, and monitoring.

**Before any DML**, finish 87.13, verify the task is suspended, wait for active runs to finish and pause other source writers. Use each change exactly once. Require the three matching keys 1001, 1003 and 1004 before continuing.

### Step 1 — Confirm clean baseline

```sql
SELECT * FROM CH87_LAB.L1.EMPI_SOURCE ORDER BY EMPI_ID;
SELECT * FROM CH87_LAB.L2.EMPI ORDER BY EMPI_ID;
```

### Step 2 — Generate an insert

```sql
INSERT INTO CH87_LAB.L1.EMPI_SOURCE
    (EMPI_ID, FIRST_NAME, LAST_NAME, STATUS, UPDATED_AT, SOURCE_SYSTEM)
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
UPDATE CH87_LAB.L1.EMPI_SOURCE
SET
    STATUS = 'INACTIVE',
    UPDATED_AT = CURRENT_TIMESTAMP()
WHERE EMPI_ID = 1003;
```

### Step 4 — Generate a delete

```sql
DELETE FROM CH87_LAB.L1.EMPI_SOURCE
WHERE EMPI_ID = 1004;
```

### Step 5 — Verify pending CDC

```sql
SELECT SYSTEM$STREAM_HAS_DATA('CH87_LAB.L1.EMPI_SOURCE_STREAM');
```

Expected:

```text
TRUE
```

### Step 6 — Execute CDC

```sql
CALL CH87_LAB.CONTROL.PROCESS_EMPI_CDC();
```

### Step 7 — Validate target

```sql
SELECT *
FROM CH87_LAB.L2.EMPI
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
FROM CH87_LAB.CONTROL.CDC_PIPELINE_AUDIT
ORDER BY STARTED_AT DESC
LIMIT 10;
```

### Step 9 — Validate stream consumption

```sql
SELECT SYSTEM$STREAM_HAS_DATA('CH87_LAB.L1.EMPI_SOURCE_STREAM');
```

### Step 10 — Reconcile

Run 87.30. Expect three matched keys (1001, 1003 and 2001), four stream records in the successful run, two upserts and one deletion. Confirm the unchanged key 1001 is still INACTIVE. Keep the task suspended until the scheduled catch-up exercise.

## 87.42 Failure Injection Lab

A production tutorial should test failure behavior, not only the happy path. Use only the isolated synthetic lab, with a bounded warehouse and task paused before manual calls. Record target counts, attributes, pending stream delta, audit and query IDs before/after each test.

### Test 1 — Rollback after target DML

In a **separate disposable lab copy** of the procedure only, insert a deliberate RAISE of a declared test exception after the MERGE and before the success-audit insert / COMMIT. Use a new synthetic change, capture pre-run target state and stream delta, and call the lab failure version with automation paused. Expected: error surfaced, target unchanged, stream records still present, no SUCCESS row, and a FAILED audit row if failure logging succeeds. Call the normal procedure, verify the pending change is applied exactly once and reconcile. Use a separate disposable fixture for duplicate tests. Insert two rows for a previously absent key to exercise −20001. In another fixture, add a single duplicate to a key that already exists at the committed boundary. Expect −20002 and no committed target change. Preserve the original lab baseline.

### Test 2 — Repeat / false positive / key replacement

Call the normal procedure again without new source changes; target state remains unchanged. Test an insert followed by delete between offsets (net zero), a delete and reinsert of the same key, and an approved key change. Verify final current-state equality and expected delta metrics.

### Test 3 — Task suspension and catch-up

For the scheduled test, confirm no other writer is active. Change one synthetic row, verify its delta and obtain approval for a bounded scheduled run. Execute each command separately. Always suspend the disposable task at the deadline, including on test failure.

```sql
-- Execute only during the approved scheduled test.
ALTER TASK CH87_LAB.CONTROL.EMPI_CDC_TASK RESUME;
```

Observe the task and audit using 87.15. As soon as the run completes or time expires, stop future starts.

```sql
ALTER TASK CH87_LAB.CONTROL.EMPI_CDC_TASK SUSPEND;
```

Wait for any active invocation to finish. Reconcile using 87.30. Leave the task suspended and release lab resources through the approved teardown after all exercises.

### Test 4 — Out-of-order event

This is a separate acceptance test of the upstream/event pipeline with version and tombstone logic: submit older version after newer, and older insert after newer delete. Verify neither overwrites/resurrects the newer state. The worked current-state mirror does not implement that upstream ordering rule; fail readiness if the actual external CDC implementation lacks it.

### Test 5 — Recovery cutover

In a disposable lab, exercise the documented recovery procedure from a retained synthetic snapshot/event log with source-write coordination. Reconcile data and stream boundary before allowing the task to consume again. Record measured recovery time and missing-data window; do not force live stream staleness or replace a production stream.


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


## 87.44 Production Runbook

### Normal operation

Check:

```text
Task healthy
Successful processing within SLA when work is due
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


## 87.45 Recovery capacity example

Assume 20 million current records and 100,000 upstream changes per hour, with 95% updates, 4% inserts and 1% deletes. A 45-minute pause accumulates about 75,000 upstream changes. If every change affects a distinct key and every update produces two sides, that is 71,250 update pairs, 3,000 inserts and 750 deletes, or 146,250 stream rows. Repeated edits to one key can reduce this count.

Suppose controlled tests show sustainable processing of 250,000 upstream-equivalent changes per hour for that same mix. With arrivals continuing at 100,000 per hour, spare throughput is 150,000 per hour. Clearing 75,000 changes takes about 30 minutes after processing restarts. At or below the incoming rate, the backlog cannot drain under those assumptions.

Verify stream retention first. Measure the actual delta, provisioning time, reconciliation time and consumer lag. Confirm recovery against the business deadline before closing the incident.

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


## 87.49 Final architecture

| Boundary | What persists | How to verify |
| --- | --- | --- |
| Upstream commit | Ordered current state and independent replay history | Unique business keys and authoritative versions |
| Stream consumption | An offset advances with the committed procedure transaction | Inspect pending net changes and audit together |
| Target commit | Changed rows, removals, work cleanup and success evidence | Check affected rows and the aligned snapshot |
| Failed invocation | Pending delta after rollback, plus a separate failure record if logging succeeds | Check task history, target state and retained history |
| Consumer delivery | Business-visible data | Check the expected watermark and consumer results |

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

## Official references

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
- [Snowflake Scripting row counts](https://docs.snowflake.com/en/developer-guide/snowflake-scripting/dml-status)
- [Stream data condition](https://docs.snowflake.com/en/sql-reference/functions/system_stream_has_data)
- [Task suspension and resumption](https://docs.snowflake.com/en/sql-reference/sql/alter-task)

[Previous — Batch ingestion project](86-snowflake-batch-ingestion-production-project.md) · [Next — Data quality validation project](88-snowflake-data-quality-validation-project.md)
