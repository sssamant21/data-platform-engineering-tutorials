# Chapter 90 — Snowflake Production Pipeline Reliability & Recovery Project

## 90.1 Recover a customer pipeline without losing a delivery

A client disconnects just as batch 1 commits. Should the scheduler retry? First check the checkpoint, successful run, event ledger and target together. If they agree on batch 1, skip it. If they agree on batch 0 and the first attempt has stopped, retry the same sealed input. If they disagree, isolate the writer and investigate.

This capstone uses synthetic events. Read [Chapter 89](89-snowflake-pipeline-observability-monitoring-project.md) for monitoring context. Run the lab in a new sandbox. Sections 90.5–90.12 and 17 establish the first checkpoint. Sections 90.46–90.51 describe independent failure drills after the ordered fixtures. Live Snowflake execution remains deferred.

## 90.2 What You Will Build

By the end of this chapter, you will have a production-oriented framework containing:

1. pipeline run tracking,
2. checkpoint and watermark management,
3. retry classification,
4. idempotent `MERGE` processing,
5. duplicate-event protection,
6. partial-load recovery,
7. CDC stream recovery procedures,
8. replay and backfill controls,
9. reconciliation checks,
10. Time Travel recovery examples,
11. accidental object-drop recovery,
12. failure-injection tests,
13. RPO/RTO measurements,
14. operational recovery runbooks,
15. production acceptance criteria.

Scope: a disposable event-log lab distinct from Chapters 86–89. It implements a single-writer, manifest-batched event pipeline with monotonically increasing **delivery batch number** and independent **source version per customer**. Raw event IDs and versions are immutable; deletes are versioned tombstones. The static lab does not implement a full scheduler, distributed lock, external manifest service, notification delivery or regional failover. Those must be implemented and tested for an actual production service.

## 90.3 Follow one delivery through the transaction

| Boundary | Evidence | Decision |
|---|---|---|
| Producer | Sealed batch, immutable IDs and verified contents | Reject a gap or an unsealed delivery. |
| Prior checkpoint | Exact event ID set through the last committed batch | Stop if an ID is missing, duplicated or recorded too early. |
| Target | Highest source version per customer, including deletes | Compare all keys and values with retained history. |
| Commit | Updated ledger, checkpoint, target and successful run | Commit together or roll back. |

Batch 1 contains three events for two customers. The ledger retains all three IDs even though only two rows reach the target. The optional stream in Section 90.18 is a separate diagnostic exercise.

## 90.4 Recovery Principles

- **Idempotency:** replaying identical immutable events must preserve target state, including deletion state. Reduce to one source-version winner per customer, reject conflicting versions or event identities, and use strict newer-version comparison.
- **Checkpoint safety:** commit target DML, event ledger, reconciliation evidence, successful run and delivery checkpoint in one transaction. A subsequent independent checkpoint commit is unsafe.
- **Durable replay:** retain immutable source events and manifest/offset history through an approved replay horizon. Streams are not event archives.
- **Retries:** apply bounded backoff with jitter only to transient failures; fix deterministic SQL, security, schema and data defects before retry. Reconcile ambiguous commits before restarting.

The complete worked MERGE and transaction are in Section 90.17. Do not run illustrative recovery SQL against production.

## 90.5 Create an isolated lab

Check the account and role before running any DDL. Use approved unique names throughout. Stop on any creation error, including a name collision. The PROD schema below contains synthetic data only. Use a dedicated lab role and a warehouse with an approved credit budget.

```sql
SELECT CURRENT_ACCOUNT(), CURRENT_REGION(), CURRENT_ROLE(), CURRENT_DATABASE();
```

```sql
CREATE DATABASE CH90_LAB;
USE DATABASE CH90_LAB;
CREATE SCHEMA CONTROL;
CREATE SCHEMA RAW;
CREATE SCHEMA STAGE;
CREATE SCHEMA PROD;
CREATE SCHEMA RECOVERY;
CREATE WAREHOUSE CH90_LAB_WH
  WAREHOUSE_SIZE = 'XSMALL' AUTO_SUSPEND = 60
  AUTO_RESUME = TRUE INITIALLY_SUSPENDED = TRUE;
USE WAREHOUSE CH90_LAB_WH;
USE DATABASE CH90_LAB;
USE SCHEMA CONTROL;
ALTER SESSION SET TIMEZONE = 'UTC';
ALTER SESSION SET ERROR_ON_NONDETERMINISTIC_MERGE = TRUE;
SELECT CURRENT_DATABASE(), CURRENT_SCHEMA(), CURRENT_WAREHOUSE();
```

Confirm CH90_LAB, CONTROL and CH90_LAB_WH. Use a fresh session with autocommit enabled and no open transaction. Validate numeric inputs before conversion to integer columns because rounding can hide fractional source versions.

## 90.6 Pipeline Run Control Table

Create a durable run-control ledger. Each execution attempt has its own RUN_ID; the batch ID is stable across retries.

```sql
CREATE TABLE CONTROL.PIPELINE_RUN_CONTROL (
    RUN_ID STRING,
    PIPELINE_NAME STRING,
    BATCH_ID STRING,
    STARTED_AT TIMESTAMP_LTZ,
    COMPLETED_AT TIMESTAMP_LTZ,
    STATUS STRING,
    ATTEMPT_NUMBER NUMBER,
    SOURCE_ROWS NUMBER,
    TARGET_ROWS NUMBER,
    ERROR_CODE STRING,
    ERROR_MESSAGE STRING,
    RECOVERY_REQUIRED BOOLEAN,
    CREATED_AT TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP(),
    UPDATED_AT TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP()
);
```

In the worked procedure terminal SUCCEEDED is committed atomically with the target and checkpoint; FAILED is written separately after rollback. A live invocation is observed through scheduler/query history. If a client loses the response, reconcile the durable ledger and checkpoint before retry. The lab does not maintain a separate RUNNING heartbeat, retry attempt number or external scheduler state; add those from the orchestrator for production. Standard table uniqueness is not enforced, so use a durable exclusive claim and prevent competing calls/backfill.

## 90.7 Durable Checkpoint Table

Create and initialize the checkpoint once for a fresh lab:

```sql
CREATE TABLE CONTROL.PIPELINE_CHECKPOINT (
    PIPELINE_NAME STRING NOT NULL,
    CHECKPOINT_TYPE STRING NOT NULL,
    CHECKPOINT_VALUE NUMBER NOT NULL,
    LAST_SUCCESSFUL_RUN_ID STRING,
    LAST_SUCCESSFUL_BATCH_ID STRING,
    LAST_SUCCESSFUL_AT TIMESTAMP_LTZ,
    UPDATED_AT TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP()
);

INSERT INTO CONTROL.PIPELINE_CHECKPOINT (
    PIPELINE_NAME, CHECKPOINT_TYPE, CHECKPOINT_VALUE
)
VALUES ('CUSTOMER_CDC','DELIVERY_BATCH',0);
```

The delivery batch is a contiguous, producer-confirmed arrival unit, not MAX(EVENT_TS) or MAX(SOURCE_VERSION). A late older event can appear in a later delivery batch and still be accounted for. The checkpoint advances only for the next fully sealed batch with an independently verified manifest; never jump a missing batch. Use a verified source-offset vector for partitioned event logs rather than forcing every real source into this single numeric scheme.

## 90.8 Checkpoint Safety Rule

Unsafe sequence: updating the checkpoint before target writes, or committing target changes then updating the checkpoint in a separate transaction, permits inconsistent recovery after failure.

Safe sequence:

```text
Verify sealed batch and exclusive writer claim
BEGIN TRANSACTION
    validate event identity/version and batch completeness
    apply deterministic versioned MERGE
    reconcile expected state
    record processed events + successful run
    advance checkpoint with conditional update
COMMIT all together
```

On any error, ROLLBACK and record the failure afterward. A committed stream-based variant must also include stream consumption in that same transaction. Never issue DDL/CTAS or change AUTOCOMMIT inside the atomic unit; Snowflake DDL implicitly commits. Under default transaction error behavior, a failed statement does not necessarily roll back previous DML. Check exact row counts for state changes.

## 90.9 Build the Source and Target Tables

Create immutable input events and a target with versioned tombstones. Event version is a source-defined ordering token, not delivery time or Snowflake row identifier.

```sql
CREATE TABLE RAW.CUSTOMER_EVENTS (
    DELIVERY_BATCH NUMBER NOT NULL,
    EVENT_ID STRING,
    CUSTOMER_ID NUMBER,
    OPERATION STRING,
    CUSTOMER_NAME STRING,
    EMAIL STRING,
    SOURCE_VERSION NUMBER,
    EVENT_TS TIMESTAMP_LTZ,
    INGESTED_AT TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP()
);

CREATE TABLE PROD.CUSTOMER (
    CUSTOMER_ID NUMBER NOT NULL,
    CUSTOMER_NAME STRING,
    EMAIL STRING,
    SOURCE_VERSION NUMBER NOT NULL,
    SOURCE_EVENT_ID STRING NOT NULL,
    SOURCE_EVENT_TS TIMESTAMP_LTZ NOT NULL,
    IS_DELETED BOOLEAN NOT NULL DEFAULT FALSE,
    UPDATED_AT TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP()
) DATA_RETENTION_TIME_IN_DAYS = 1;

CREATE VIEW PROD.ACTIVE_CUSTOMERS AS
SELECT CUSTOMER_ID, CUSTOMER_NAME, EMAIL, SOURCE_VERSION, SOURCE_EVENT_TS
FROM PROD.CUSTOMER
WHERE NOT IS_DELETED;

INSERT INTO RAW.CUSTOMER_EVENTS (
  DELIVERY_BATCH, EVENT_ID, CUSTOMER_ID, OPERATION, CUSTOMER_NAME,
  EMAIL, SOURCE_VERSION, EVENT_TS
)
VALUES
(1,'EVT-001',101,'INSERT','Synthetic A','a@example.com',1,
 '2026-10-07 12:00:00 +00:00'),
(1,'EVT-002',102,'INSERT','Synthetic B','b@example.com',1,
 '2026-10-07 12:01:00 +00:00'),
(1,'EVT-003',101,'UPDATE','Synthetic A2','a2@example.com',2,
 '2026-10-07 12:02:00 +00:00');
```

The synthetic manifest for batch 1 contains 3 deliveries. In real ingestion verify exact immutable IDs/content checksums, version ranges, count and completeness before sealing the batch, then prevent additional mutation. This example accepts exact row count from that verified manifest; count alone cannot establish source completeness. The lab displays timestamps in UTC. A repeated EVENT_ID must match every immutable payload field, excluding delivery batch and ingestion timestamp. Versions are nonnegative, unique per customer and strictly ordered; differing events at the same version are invalid. Standard-table uniqueness must be checked, not merely declared. Retention/tombstone legal and security requirements belong to business/data owners and compliance.

## 90.10 Duplicate Event Protection

An event-processing ledger is a separate defense against repeat deliveries.

```sql
CREATE TABLE CONTROL.PROCESSED_EVENT (
    PIPELINE_NAME STRING NOT NULL,
    EVENT_ID STRING NOT NULL,
    PROCESSED_AT TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP(),
    RUN_ID STRING NOT NULL
);

CREATE VIEW STAGE.CUSTOMER_DELTA AS
SELECT DISTINCT DELIVERY_BATCH, EVENT_ID, CUSTOMER_ID, OPERATION,
       CUSTOMER_NAME, EMAIL, SOURCE_VERSION, EVENT_TS
FROM RAW.CUSTOMER_EVENTS;
```

The view removes identical duplicate deliveries within a batch, excluding ingestion time. It does not choose a winner for conflicting payloads. Section 90.17 checks event identity and source-version conflicts against retained history and records each distinct accepted EVENT_ID once in the same transaction as output/checkpoint. Keep immutable source history through the ledger's required retention and enforce single-writer access. Do not insert ledger records independently or use the ledger as a substitute for target integrity checks.

## 90.11 Handle Out-of-Order Events

For each customer, choose the latest authoritative source version among eligible events. Example: version 2 arriving before version 1 must remain current even when version 1 appears in a later delivery batch. Use strict greater-than comparison on source version; equal version with different immutable content is a contract failure, not a tie to choose arbitrarily. An event timestamp or a Snowflake stream ROW_ID is not a reliable business sequence.

The complete MERGE in Section 90.17 selects one winner per key; same-version exact replay makes no change, and the ledger still records explicitly accepted deliveries. The procedure validates post-merge target state against retained eligible events, so an unrecorded data modification cannot silently pass reconciliation.

## 90.12 Delete Handling

This lab uses tombstones. Retain key, last source version, event ID and timestamp with IS_DELETED = TRUE, while clearing business payload fields. Insert a tombstone even when a DELETE arrives for a target key that does not yet exist; an older insert arriving later must not resurrect it. A newer authorized upsert can reactivate it, if business policy permits.

Consumers must use the approved ACTIVE_CUSTOMERS view (or equivalent mandatory filtering). Physical removal of tombstones loses the version boundary unless a separate durable version ledger exists. Hard delete or retention expiry requires an approved business/privacy contract and consideration of Time Travel/Fail-safe. The versioned delete logic is part of the same MERGE and transaction in Section 90.17.

## 90.13 Retry Log

```sql
CREATE TABLE CONTROL.PIPELINE_RETRY_LOG (
    RETRY_ID STRING,
    RUN_ID STRING,
    PIPELINE_NAME STRING,
    ATTEMPT_NUMBER NUMBER,
    FAILURE_CLASS STRING,
    RETRYABLE BOOLEAN,
    ERROR_MESSAGE STRING,
    RETRY_SCHEDULED_AT TIMESTAMP_LTZ,
    RETRY_STARTED_AT TIMESTAMP_LTZ,
    RETRY_COMPLETED_AT TIMESTAMP_LTZ,
    RETRY_STATUS STRING,
    CREATED_AT TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP()
);
```

Possible failure classes:

```text
TRANSIENT_DEPENDENCY
WAREHOUSE_RESOURCE
DATA_QUALITY
SCHEMA_CHANGE
SQL_ERROR
PERMISSION_ERROR
SOURCE_DELAY
CDC_GAP
UNKNOWN
```

## 90.14 Retry Policy

An example operational policy:

| Failure | Retry? | Action |
|---|---:|---|
| Temporary dependency failure | Yes | Retry with bounded backoff |
| Warehouse resource contention | Yes | Retry or resize after investigation |
| Source data not arrived | Yes | Wait/retry |
| Invalid SQL | No | Fix deployment |
| Missing privilege | No | Correct RBAC |
| DQ failure | Usually no | Quarantine/investigate |
| Schema incompatibility | No | Apply schema remediation |
| Duplicate event | No failure | Skip idempotently |
| Stream staleness | Recovery | Replay from retained source |

Retries should always have a maximum attempt count.

Never create an infinite retry loop.

Resource/contention retries require evidence and a bounded policy, not automatic resize. If a request times out or the connection is lost, determine committed state and any open transaction before retry. Use one active writer and reconcile the same logical batch; do not submit overlapping mutations.

## 90.15 Bounded Backoff

A simple conceptual schedule might be:

```text
Attempt 1 -> immediate
Attempt 2 -> +1 minute
Attempt 3 -> +5 minutes
Attempt 4 -> +15 minutes
Attempt 5 -> operator intervention
```

The actual schedule should match the workload's latency objectives and failure characteristics.

Record every attempt so that retries are observable.

Use jitter, a maximum total elapsed retry budget and a durable attempt record. Operator intervention is an escalation state, not an unlimited fifth attempt.

## 90.16 Partial-Load Failure Scenario

Assume a pipeline performs:

```text
RAW -> STAGE -> TARGET
```

and fails after staging.

Do not blindly reload the entire source.

Determine:

1. which batch was being processed,
2. whether target changes committed,
3. whether the checkpoint advanced,
4. whether the source data remains available,
5. whether replay is idempotent.

Example query:

```sql
SELECT *
FROM CONTROL.PIPELINE_RUN_CONTROL
WHERE PIPELINE_NAME = 'CUSTOMER_CDC'
ORDER BY STARTED_AT DESC;
```

Then inspect the checkpoint:

```sql
SELECT *
FROM CONTROL.PIPELINE_CHECKPOINT
WHERE PIPELINE_NAME = 'CUSTOMER_CDC';
```

Recovery should begin from the last successful durable boundary.

## 90.17 Transaction Boundaries

### Atomic application procedure

Create this procedure after Sections 90.5–90.12. The scheduler must hold an exclusive writer claim and provide the next sealed delivery batch and exact verified delivery count. Protection against duplicate calls is not a distributed lock. Source rows through the batch must remain immutable. This small lab reconciles the entire eligible source history each batch; at scale use affected-key checks, bounded ledgers and approved full reconciliations.

```sql
CREATE PROCEDURE CONTROL.APPLY_CUSTOMER_BATCH(P_BATCH NUMBER, P_EXPECTED_ROWS NUMBER)
RETURNS VARCHAR
LANGUAGE SQL
EXECUTE AS OWNER
AS
$$
DECLARE
    V_RUN_ID STRING DEFAULT UUID_STRING();
    V_STARTED TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP();
    V_LAST NUMBER;
    V_BAD NUMBER DEFAULT 0;
    V_COUNT NUMBER DEFAULT 0;
    V_TARGET NUMBER DEFAULT 0;
    V_ERROR NUMBER;
    V_OPEN BOOLEAN DEFAULT FALSE;
    E_GATE EXCEPTION (-20001, 'Batch, identity, ordering or reconciliation gate failed');
BEGIN
    BEGIN TRANSACTION;
    V_OPEN := TRUE;

    SELECT COUNT(*), MAX(CHECKPOINT_VALUE) INTO :V_BAD, :V_LAST
    FROM CONTROL.PIPELINE_CHECKPOINT
    WHERE PIPELINE_NAME = 'CUSTOMER_CDC' AND CHECKPOINT_TYPE = 'DELIVERY_BATCH';

    IF (V_BAD <> 1 OR V_LAST IS NULL OR P_BATCH IS NULL OR
        P_EXPECTED_ROWS IS NULL OR P_EXPECTED_ROWS <= 0 OR
        P_BATCH <> V_LAST + 1) THEN
        RAISE E_GATE;
    END IF;

    SELECT COUNT(*) INTO :V_COUNT
    FROM RAW.CUSTOMER_EVENTS WHERE DELIVERY_BATCH = :P_BATCH;
    IF (V_COUNT <> P_EXPECTED_ROWS) THEN
        RAISE E_GATE;
    END IF;

    SELECT COUNT(*) INTO :V_BAD FROM RAW.CUSTOMER_EVENTS
    WHERE DELIVERY_BATCH <= :P_BATCH
      AND (DELIVERY_BATCH < 1 OR EVENT_ID IS NULL OR TRIM(EVENT_ID) = '' OR CUSTOMER_ID IS NULL
           OR OPERATION IS NULL OR OPERATION NOT IN ('INSERT','UPDATE','DELETE')
           OR SOURCE_VERSION IS NULL OR SOURCE_VERSION < 0
           OR SOURCE_VERSION <> TRUNC(SOURCE_VERSION)
           OR EVENT_TS IS NULL
           OR (OPERATION <> 'DELETE' AND (CUSTOMER_NAME IS NULL OR EMAIL IS NULL)));
    IF (V_BAD <> 0) THEN RAISE E_GATE; END IF;

    -- Identical repeated events are allowed; conflicting identity or
    -- version is rejected, even if it arrived in a different batch.
    SELECT COUNT(*) INTO :V_BAD
    FROM (
        SELECT EVENT_ID FROM (
            SELECT DISTINCT EVENT_ID, CUSTOMER_ID, OPERATION, CUSTOMER_NAME,
                   EMAIL, SOURCE_VERSION, EVENT_TS
            FROM STAGE.CUSTOMER_DELTA WHERE DELIVERY_BATCH <= :P_BATCH
        )
        GROUP BY EVENT_ID HAVING COUNT(*) > 1
    );
    IF (V_BAD <> 0) THEN RAISE E_GATE; END IF;

    SELECT COUNT(*) INTO :V_BAD
    FROM (
        SELECT CUSTOMER_ID, SOURCE_VERSION
        FROM STAGE.CUSTOMER_DELTA
        WHERE DELIVERY_BATCH <= :P_BATCH
        GROUP BY CUSTOMER_ID, SOURCE_VERSION
        HAVING COUNT(DISTINCT EVENT_ID) > 1
    );
    IF (V_BAD <> 0) THEN RAISE E_GATE; END IF;

    SELECT COUNT(*) INTO :V_BAD FROM (
        SELECT CUSTOMER_ID FROM PROD.CUSTOMER
        GROUP BY CUSTOMER_ID HAVING COUNT(*) > 1
    );
    IF (V_BAD <> 0) THEN RAISE E_GATE; END IF;

    SELECT COUNT(*) INTO :V_BAD FROM (
        SELECT EVENT_ID FROM CONTROL.PROCESSED_EVENT
        WHERE PIPELINE_NAME = 'CUSTOMER_CDC'
        GROUP BY EVENT_ID HAVING COUNT(*) > 1
    );
    IF (V_BAD <> 0) THEN RAISE E_GATE; END IF;

    -- Reject pre-existing ledger drift before deduplication can mask it.
    SELECT COUNT(*) INTO :V_BAD
    FROM (
        SELECT DISTINCT EVENT_ID FROM STAGE.CUSTOMER_DELTA
        WHERE DELIVERY_BATCH <= :V_LAST
    ) S
    FULL OUTER JOIN (
        SELECT EVENT_ID FROM CONTROL.PROCESSED_EVENT
        WHERE PIPELINE_NAME='CUSTOMER_CDC'
    ) P ON P.EVENT_ID = S.EVENT_ID
    WHERE S.EVENT_ID IS NULL OR P.EVENT_ID IS NULL;
    IF (V_BAD <> 0) THEN RAISE E_GATE; END IF;

    MERGE INTO PROD.CUSTOMER T
    USING (
        SELECT S.*
        FROM STAGE.CUSTOMER_DELTA S
        WHERE DELIVERY_BATCH = :P_BATCH
          AND NOT EXISTS (
              SELECT 1 FROM CONTROL.PROCESSED_EVENT P
              WHERE P.PIPELINE_NAME = 'CUSTOMER_CDC' AND P.EVENT_ID = S.EVENT_ID
          )
        QUALIFY ROW_NUMBER() OVER (
            PARTITION BY CUSTOMER_ID ORDER BY SOURCE_VERSION DESC, EVENT_ID
        ) = 1
    ) S
    ON T.CUSTOMER_ID = S.CUSTOMER_ID
    WHEN MATCHED AND S.SOURCE_VERSION > T.SOURCE_VERSION THEN UPDATE SET
        T.CUSTOMER_NAME = IFF(S.OPERATION='DELETE',NULL,S.CUSTOMER_NAME),
        T.EMAIL = IFF(S.OPERATION='DELETE',NULL,S.EMAIL),
        T.IS_DELETED = (S.OPERATION='DELETE'),
        T.SOURCE_VERSION = S.SOURCE_VERSION,
        T.SOURCE_EVENT_ID = S.EVENT_ID,
        T.SOURCE_EVENT_TS = S.EVENT_TS,
        T.UPDATED_AT = CURRENT_TIMESTAMP()
    WHEN NOT MATCHED THEN INSERT (
        CUSTOMER_ID, CUSTOMER_NAME, EMAIL, IS_DELETED, SOURCE_VERSION,
        SOURCE_EVENT_ID, SOURCE_EVENT_TS
    ) VALUES (
        S.CUSTOMER_ID, IFF(S.OPERATION='DELETE',NULL,S.CUSTOMER_NAME),
        IFF(S.OPERATION='DELETE',NULL,S.EMAIL), S.OPERATION='DELETE',
        S.SOURCE_VERSION, S.EVENT_ID, S.EVENT_TS
    );

    -- Reconcile the current state, including tombstones, against
    -- the latest eligible immutable source version per key.
    SELECT COUNT(*) INTO :V_BAD
    FROM (
        SELECT CUSTOMER_ID, OPERATION, CUSTOMER_NAME, EMAIL,
               SOURCE_VERSION, EVENT_ID, EVENT_TS
        FROM STAGE.CUSTOMER_DELTA WHERE DELIVERY_BATCH <= :P_BATCH
        QUALIFY ROW_NUMBER() OVER (
            PARTITION BY CUSTOMER_ID ORDER BY SOURCE_VERSION DESC, EVENT_ID
        ) = 1
    ) S
    FULL OUTER JOIN PROD.CUSTOMER T ON S.CUSTOMER_ID = T.CUSTOMER_ID
    WHERE S.CUSTOMER_ID IS NULL OR T.CUSTOMER_ID IS NULL
       OR T.SOURCE_VERSION IS DISTINCT FROM S.SOURCE_VERSION
       OR T.SOURCE_EVENT_ID IS DISTINCT FROM S.EVENT_ID
       OR T.SOURCE_EVENT_TS IS DISTINCT FROM S.EVENT_TS
       OR T.IS_DELETED IS DISTINCT FROM (S.OPERATION='DELETE')
       OR T.CUSTOMER_NAME IS DISTINCT FROM IFF(S.OPERATION='DELETE',NULL,S.CUSTOMER_NAME)
       OR T.EMAIL IS DISTINCT FROM IFF(S.OPERATION='DELETE',NULL,S.EMAIL);
    IF (V_BAD <> 0) THEN RAISE E_GATE; END IF;

    INSERT INTO CONTROL.PROCESSED_EVENT (PIPELINE_NAME,EVENT_ID,RUN_ID)
    SELECT DISTINCT 'CUSTOMER_CDC', S.EVENT_ID, :V_RUN_ID
    FROM STAGE.CUSTOMER_DELTA S WHERE S.DELIVERY_BATCH = :P_BATCH
      AND NOT EXISTS (
          SELECT 1 FROM CONTROL.PROCESSED_EVENT P
          WHERE P.PIPELINE_NAME='CUSTOMER_CDC' AND P.EVENT_ID=S.EVENT_ID
      );

    -- Require exact membership at the proposed boundary.
    SELECT COUNT(*) INTO :V_BAD
    FROM (
        SELECT DISTINCT EVENT_ID FROM STAGE.CUSTOMER_DELTA
        WHERE DELIVERY_BATCH <= :P_BATCH
    ) S
    FULL OUTER JOIN (
        SELECT EVENT_ID FROM CONTROL.PROCESSED_EVENT
        WHERE PIPELINE_NAME='CUSTOMER_CDC'
    ) P ON P.EVENT_ID = S.EVENT_ID
    WHERE S.EVENT_ID IS NULL OR P.EVENT_ID IS NULL;
    IF (V_BAD <> 0) THEN RAISE E_GATE; END IF;

    SELECT COUNT(*) INTO :V_TARGET FROM PROD.ACTIVE_CUSTOMERS;

    UPDATE CONTROL.PIPELINE_CHECKPOINT
    SET CHECKPOINT_VALUE=:P_BATCH, LAST_SUCCESSFUL_RUN_ID=:V_RUN_ID,
        LAST_SUCCESSFUL_BATCH_ID=TO_VARCHAR(:P_BATCH),
        LAST_SUCCESSFUL_AT=CURRENT_TIMESTAMP(), UPDATED_AT=CURRENT_TIMESTAMP()
    WHERE PIPELINE_NAME='CUSTOMER_CDC' AND CHECKPOINT_TYPE='DELIVERY_BATCH'
      AND CHECKPOINT_VALUE=:V_LAST;
    IF (SQLROWCOUNT IS NULL OR SQLROWCOUNT <> 1) THEN RAISE E_GATE; END IF;

    INSERT INTO CONTROL.PIPELINE_RUN_CONTROL (
        RUN_ID, PIPELINE_NAME, BATCH_ID, STARTED_AT, COMPLETED_AT, STATUS,
        SOURCE_ROWS, TARGET_ROWS, RECOVERY_REQUIRED
    ) VALUES (
        :V_RUN_ID,'CUSTOMER_CDC',TO_VARCHAR(:P_BATCH),:V_STARTED,
        CURRENT_TIMESTAMP(),'SUCCEEDED',:V_COUNT,:V_TARGET,FALSE
    );

    COMMIT;
    V_OPEN := FALSE;
    RETURN 'SUCCEEDED: ' || V_RUN_ID;
EXCEPTION
    WHEN OTHER THEN
        V_ERROR := SQLCODE;
        IF (V_OPEN) THEN ROLLBACK; V_OPEN := FALSE; END IF;
        BEGIN TRANSACTION;
        INSERT INTO CONTROL.PIPELINE_RUN_CONTROL (
            RUN_ID, PIPELINE_NAME, BATCH_ID, STARTED_AT, COMPLETED_AT,
            STATUS, ERROR_CODE, ERROR_MESSAGE, RECOVERY_REQUIRED
        ) VALUES (
            :V_RUN_ID,'CUSTOMER_CDC',TO_VARCHAR(:P_BATCH),:V_STARTED,
            CURRENT_TIMESTAMP(),'FAILED',TO_VARCHAR(:V_ERROR),
            'Batch failed; inspect restricted query history',TRUE
        );
        COMMIT;
        RAISE;
END;
$$;
```

Execute the first sealed fixture:

```sql
CALL CONTROL.APPLY_CUSTOMER_BATCH(1,3);
SELECT CUSTOMER_ID, SOURCE_VERSION, IS_DELETED FROM PROD.CUSTOMER ORDER BY CUSTOMER_ID;
SELECT * FROM CONTROL.PIPELINE_CHECKPOINT;
SELECT COUNT(*) AS PROCESSED_EVENTS FROM CONTROL.PROCESSED_EVENT;
```

Expected: 101 version 2 active, 102 version 1 active, two active customers, three ledger IDs, checkpoint 1. A repeated call for batch 1 is rejected by the next-boundary gate (an orchestrator should inspect its committed run and skip rather than mark a retry failure). Duplicate event deliveries in a new sealed batch are accepted and skipped by the ledger. Multiple source versions per customer are valid; one deterministic winner per key reaches MERGE. Conflicting event IDs/versions fail closed. Keep ERROR_ON_NONDETERMINISTIC_MERGE enabled. Standard-table uniqueness is checked here, not assumed.

Invoke with no caller transaction; no DDL within the processing unit. Failure logging is separate after rollback; if it fails, use task/query history. In an ambiguous commit do not infer failure from a client error: check the checkpoint, run ID, ledger and target. The lab does not validate every business-specific attribute or external manifest, record a scheduler claim, or automatically populate all recovery metadata. Those are production integration requirements.

## 90.18 Stream-Based CDC Recovery

Create a stream:

```sql
CREATE STREAM RAW.CUSTOMER_EVENTS_STREAM
ON TABLE RAW.CUSTOMER_EVENTS;
```

Inspect it:

```sql
SELECT *
FROM RAW.CUSTOMER_EVENTS_STREAM;
```

Check whether data exists:

```sql
SELECT SYSTEM$STREAM_HAS_DATA(
    'CH90_LAB.RAW.CUSTOMER_EVENTS_STREAM'
);
```

Streams are change-tracking objects, not permanent event archives.

The recovery architecture should therefore not depend on a stream being the only copy of replayable CDC data.

Create the optional stream only after coordinating a proven raw/event boundary. Since it is created after the existing fixture, it normally does not expose prior inserts. This lab's APPLY_CUSTOMER_BATCH uses the durable raw ledger/checkpoint, **not** the optional stream. Do not assume calling it consumes stream records. A stream-based implementation must include its INSERT ... SELECT consumption, target and checkpoint in one explicit transaction, as in Chapter 87. For an immutable append-only event log an append-only stream can be appropriate. SELECT alone does not consume a stream.

## 90.19 Stream Staleness Risk

A stream can become unusable if it is not consumed within the relevant retention window.

Operational monitoring should therefore track stream health.

Example:

```sql
SHOW STREAMS IN DATABASE CH90_LAB;
```

Review fields such as:

```text
stale
stale_after
```

Operational rule:

> Alert before the stream reaches its staleness boundary.

Chapter 89's observability framework should be used to surface this condition before recovery is required.

STALE_AFTER is a predicted limit; SYSTEM$STREAM_HAS_DATA can yield true with no net records. A stale stream must not be recreated blindly because its offset may be lost. Confirm retention and use durable replay history.

## 90.20 Recovery When the Stream Is Still Valid

If processing stopped but the stream remains valid:

1. stop competing consumers if necessary,
2. identify the failed run,
3. confirm the target checkpoint,
4. inspect pending stream changes,
5. fix the root cause,
6. rerun the idempotent consumer,
7. reconcile source and target,
8. mark the recovery successful.

Example:

```sql
SELECT COUNT(*)
FROM RAW.CUSTOMER_EVENTS_STREAM;
```

Do not consume pending changes merely to inspect them through a DML operation.

## 90.21 Recovery When a Stream Is Stale

If a stream can no longer provide the required change set, recovery must come from another retained source.

Possible sources include:

```text
immutable raw table
landing files
source-system CDC archive
event bus retention
historical extraction
backup/recovery dataset
```

Recovery pattern:

```text
Determine last successful checkpoint
        |
        v
Identify missing time/sequence range
        |
        v
Re-extract or read retained source
        |
        v
Load replay staging table
        |
        v
Run idempotent MERGE
        |
        v
Reconcile
        |
        v
Reset normal CDC path
```

This is why raw-data retention is part of reliability design.

Pause/fence competing consumers and coordinate upstream writes or use an explicitly aligned retained source position. Re-establish a stream at the exact recovered boundary and ensure arrivals during recovery are captured. Do not reset its offset at current time and inadvertently skip a gap. Separate warehouse capacity does not isolate write conflicts.

## 90.22 Replay Request Table

```sql
CREATE TABLE RECOVERY.PIPELINE_REPLAY_REQUEST (
    REPLAY_ID STRING,
    PIPELINE_NAME STRING,
    REQUESTED_BY STRING,
    REQUESTED_AT TIMESTAMP_LTZ,
    RANGE_START TIMESTAMP_LTZ,
    RANGE_END TIMESTAMP_LTZ,
    REASON STRING,
    STATUS STRING,
    APPROVED_BY STRING,
    STARTED_AT TIMESTAMP_LTZ,
    COMPLETED_AT TIMESTAMP_LTZ,
    ROWS_REPLAYED NUMBER,
    ERROR_MESSAGE STRING
);
```

Example request:

```sql
INSERT INTO RECOVERY.PIPELINE_REPLAY_REQUEST (
    REPLAY_ID,
    PIPELINE_NAME,
    REQUESTED_BY,
    REQUESTED_AT,
    RANGE_START,
    RANGE_END,
    REASON,
    STATUS
)
VALUES (
    UUID_STRING(),
    'CUSTOMER_CDC',
    CURRENT_USER(),
    CURRENT_TIMESTAMP(),
    '2026-10-07 12:00:00',
    '2026-10-07 13:00:00',
    'Recover missed CDC window',
    'REQUESTED'
);
```

Production replay should be controlled and auditable.

Record approved exact delivery batch IDs/manifest hashes or source partition/offset bounds, not just timestamp range. A late event can fall outside an event-time filter. Track owner, approval, reason, upper/lower range, checkpoint policy, estimated volume, target version, audit and reconciliation. A replay request is not authorization to execute.

## 90.23 Build a Replay Dataset

Build a read-only inspection dataset for the authorized delivery boundary. This sample uses batch 1, not a timestamp filter:

```sql
SELECT EVENT_ID, CUSTOMER_ID, OPERATION, SOURCE_VERSION, EVENT_TS
FROM STAGE.CUSTOMER_DELTA WHERE DELIVERY_BATCH = 1
ORDER BY CUSTOMER_ID, SOURCE_VERSION;

SELECT COUNT(*) AS deliveries, COUNT(DISTINCT EVENT_ID) AS event_ids
FROM RAW.CUSTOMER_EVENTS WHERE DELIVERY_BATCH = 1;
```

Expected initial: 3 deliveries and 3 event IDs. Compare exact manifest membership/checksum and completeness, not just counts. Any persistent replay work table is created outside the atomic processing transaction under a unique run-scoped name and restricted role.

## 90.24 Replay Safely

For the next uncommitted sealed batch, rerun the same APPLY_CUSTOMER_BATCH procedure from Section 90.17 after remediation. Checkpoint and accepted-event ledger remain atomic with the target. A previously committed batch is not re-applied by this procedure; check recorded outcome and skip the duplicate execution. New delivery batches containing duplicate events safely pass through the ledger.

For repairing target data from an already committed window, the ledger's existence check would suppress those events, so do not just call the normal consumer. Instead reconstruct a separate recovery candidate from retained immutable history through the validated committed boundary, include tombstones and source-version ordering, reconcile exact values and keys, then publish/repair under an approved fenced recovery change. Preserve ledger/checkpoint consistency and audit the repair; never rewind or manually advance the live checkpoint as a shortcut. A backfill introducing new historical facts needs an explicit source/version and conflict policy.

## 90.25 Backfill vs Replay

These operations are related but different.

### Replay

Reprocesses data that should already have been processed.

Example:

```text
CDC failed from 12:00–13:00.
Replay that missing window.
```

### Backfill

Processes historical data that was not previously part of normal pipeline coverage.

Example:

```text
A new derived column requires recalculating six months of history.
```

Both operations should be:

- bounded,
- auditable,
- idempotent,
- resource controlled,
- reconciled.

## 90.26 Prevent Backfills From Hurting Production

Large recovery operations can compete with production workloads.

Possible controls:

- dedicated recovery warehouse,
- smaller replay batches,
- resource monitors,
- scheduled recovery windows,
- query timeouts,
- bounded concurrency,
- incremental reconciliation.

Example:

```sql
CREATE WAREHOUSE CH90_RECOVERY_WH
WAREHOUSE_SIZE = 'SMALL'
AUTO_SUSPEND = 60
AUTO_RESUME = TRUE
INITIALLY_SUSPENDED = TRUE;
```

A separate warehouse isolates compute, although shared data and metadata considerations still remain.

Create a recovery warehouse only via authorized sandbox deployment and cost controls. Since live and replay writes can contend on the same table, enforce exclusive writer ownership; use a short approved recovery window and a bounded credit/time budget.

## 90.27 Reconciliation Table

```sql
CREATE TABLE RECOVERY.PIPELINE_RECONCILIATION (
    RECON_ID STRING,
    RUN_ID STRING,
    PIPELINE_NAME STRING,
    RECONCILED_AT TIMESTAMP_LTZ,
    SOURCE_COUNT NUMBER,
    TARGET_COUNT NUMBER,
    MISSING_COUNT NUMBER,
    EXTRA_COUNT NUMBER,
    MISMATCH_COUNT NUMBER,
    STATUS STRING,
    DETAILS VARIANT
);
```

Recovery is not complete until correctness has been verified.

The procedure performs an internal exact reconciliation gate but does not populate this optional external recovery report automatically. The recovery orchestrator should record the actual run ID, verified manifest/version boundary, expected/actual counts, missing/extra/attribute mismatches and test evidence. Unknown/failed results cannot be marked PASSED.

## 90.28 Count Reconciliation

Counts distinguish raw deliveries, unique events and active entities. Example for the current committed checkpoint:

```sql
WITH B AS (
 SELECT CHECKPOINT_VALUE AS BATCH_NO FROM CONTROL.PIPELINE_CHECKPOINT
 WHERE PIPELINE_NAME='CUSTOMER_CDC' AND CHECKPOINT_TYPE='DELIVERY_BATCH'
)
SELECT (SELECT COUNT(*) FROM RAW.CUSTOMER_EVENTS R, B WHERE R.DELIVERY_BATCH<=B.BATCH_NO) AS DELIVERIES,
       (SELECT COUNT(*) FROM PROD.CUSTOMER) AS TARGET_KEYS_INCLUDING_TOMBSTONES,
       (SELECT COUNT(*) FROM PROD.ACTIVE_CUSTOMERS) AS ACTIVE_KEYS;
```

Compare the same frozen boundary; after the initial batch there are 3 deliveries and 2 active keys. Raw event counts and target rows need not be equal.

## 90.29 Missing-Key Reconciliation

Determine expected final state at the committed boundary, without excluding deletes before choosing the winner:

```sql
WITH EXPECTED AS (
    SELECT S.* FROM STAGE.CUSTOMER_DELTA S
    JOIN CONTROL.PIPELINE_CHECKPOINT C ON C.PIPELINE_NAME='CUSTOMER_CDC'
        AND C.CHECKPOINT_TYPE='DELIVERY_BATCH'
        AND S.DELIVERY_BATCH<=C.CHECKPOINT_VALUE
    QUALIFY ROW_NUMBER() OVER (
        PARTITION BY CUSTOMER_ID ORDER BY SOURCE_VERSION DESC, EVENT_ID
    ) = 1
)
SELECT COALESCE(S.CUSTOMER_ID,T.CUSTOMER_ID) AS CUSTOMER_ID
FROM EXPECTED S FULL OUTER JOIN PROD.CUSTOMER T
ON S.CUSTOMER_ID=T.CUSTOMER_ID
WHERE S.CUSTOMER_ID IS NULL OR T.CUSTOMER_ID IS NULL;
```

Expected zero missing/unexpected keys including tombstones. Validate duplicate/null key integrity separately and compare active consumer view against latest non-delete winners. Keep the snapshot and checkpoint consistent.

## 90.30 Find value differences at the committed boundary

Check for exactly one checkpoint and unique target keys first. With the writer paused, run this query in the repair transaction before deciding whether to commit. A missing customer, an unexpected key or any different attribute counts as a mismatch.

```sql
WITH EXPECTED AS (
    SELECT S.* FROM STAGE.CUSTOMER_DELTA S
    JOIN CONTROL.PIPELINE_CHECKPOINT C
      ON C.PIPELINE_NAME='CUSTOMER_CDC' AND C.CHECKPOINT_TYPE='DELIVERY_BATCH'
     AND S.DELIVERY_BATCH <= C.CHECKPOINT_VALUE
    QUALIFY ROW_NUMBER() OVER (
        PARTITION BY CUSTOMER_ID ORDER BY SOURCE_VERSION DESC, EVENT_ID
    ) = 1
)
SELECT COUNT(*) AS MISMATCHES
FROM EXPECTED S FULL OUTER JOIN PROD.CUSTOMER T
  ON S.CUSTOMER_ID = T.CUSTOMER_ID
WHERE S.CUSTOMER_ID IS NULL OR T.CUSTOMER_ID IS NULL
   OR T.SOURCE_VERSION IS DISTINCT FROM S.SOURCE_VERSION
   OR T.SOURCE_EVENT_ID IS DISTINCT FROM S.EVENT_ID
   OR T.SOURCE_EVENT_TS IS DISTINCT FROM S.EVENT_TS
   OR T.IS_DELETED IS DISTINCT FROM (S.OPERATION='DELETE')
   OR T.CUSTOMER_NAME IS DISTINCT FROM IFF(S.OPERATION='DELETE',NULL,S.CUSTOMER_NAME)
   OR T.EMAIL IS DISTINCT FROM IFF(S.OPERATION='DELETE',NULL,S.EMAIL);
```

Expect zero. Choosing the winner before filtering deletes preserves tombstones. NULL-safe comparisons distinguish missing values from empty strings. A clean target still requires separate ledger and manifest checks.

## 90.31 Hash Reconciliation

For wider records, a deterministic hash can simplify comparison.

Example:

```sql
SELECT
    CUSTOMER_ID,
    HASH(
        CUSTOMER_NAME,
        EMAIL
    ) AS RECORD_HASH
FROM PROD.CUSTOMER;
```

Use the same canonical column ordering and normalization on both sides.

Hash comparison does not eliminate the need to understand business semantics.

Snowflake HASH is 64-bit and may collide; it is not a proof of equality or an anonymization mechanism. Include version and delete flag in comparisons and confirm discrepancies with exact NULL-safe values.

## 90.32 Recovery Audit Table

```sql
CREATE TABLE RECOVERY.PIPELINE_RECOVERY_AUDIT (
    RECOVERY_ID STRING,
    PIPELINE_NAME STRING,
    FAILED_RUN_ID STRING,
    FAILURE_STARTED_AT TIMESTAMP_LTZ,
    FAILURE_DETECTED_AT TIMESTAMP_LTZ,
    RECOVERY_STARTED_AT TIMESTAMP_LTZ,
    RECOVERY_COMPLETED_AT TIMESTAMP_LTZ,
    FAILURE_CLASS STRING,
    ROOT_CAUSE STRING,
    RECOVERY_ACTION STRING,
    REPLAY_RANGE_START TIMESTAMP_LTZ,
    REPLAY_RANGE_END TIMESTAMP_LTZ,
    ROWS_RECOVERED NUMBER,
    RPO_SECONDS NUMBER,
    RTO_SECONDS NUMBER,
    VALIDATION_STATUS STRING,
    OPERATOR STRING,
    NOTES STRING
);
```

This provides a history for:

- incidents,
- reliability reviews,
- capacity planning,
- recurring-failure analysis,
- audit evidence.

## 90.33 RPO

**Recovery Point Objective (RPO)** is the maximum acceptable data loss measured as time: the difference between the disruption boundary and latest recoverable durable source point. It is not current processing backlog or time to replay.

Example RPO = 5 minutes. If disruption occurred at 12:00 UTC and the latest independently recoverable committed source boundary is 11:58 UTC, observed potential data-loss window is 2 minutes. If the retained source can reconstruct all committed data, logical loss can be zero even with a 45-minute processing backlog. A source offset/sequence and validated replay completeness are often better evidence than event time alone; if the boundary is unknown, RPO is NOT VERIFIED. Retention must cover the worst outage, detection, repair, replay and reconciliation duration plus margin, not merely the numeric RPO.

## 90.34 RTO

**Recovery Time Objective (RTO)** defines how quickly service should be restored.

Example:

```text
RTO = 30 minutes
```

RTO includes activities such as:

```text
detect
diagnose
repair
replay
reconcile
resume
```

Observability from Chapter 89 directly affects achievable RTO.

A failure that takes 20 minutes to detect already consumes most of a 30-minute RTO.

## 90.35 Measure Actual Recovery Time

Measure recovery from disruption, not detection, and report detection separately:

```sql
SELECT RECOVERY_ID, PIPELINE_NAME,
       DATEDIFF('second', FAILURE_STARTED_AT, FAILURE_DETECTED_AT) AS DETECTION_SECONDS,
       DATEDIFF('second', FAILURE_DETECTED_AT, RECOVERY_COMPLETED_AT) AS AFTER_DETECTION_SECONDS,
       DATEDIFF('second', FAILURE_STARTED_AT, RECOVERY_COMPLETED_AT) AS ACTUAL_RTO_SECONDS
FROM RECOVERY.PIPELINE_RECOVERY_AUDIT
WHERE VALIDATION_STATUS = 'PASSED'
  AND FAILURE_STARTED_AT <= FAILURE_DETECTED_AT
  AND FAILURE_DETECTED_AT <= RECOVERY_STARTED_AT
  AND RECOVERY_STARTED_AT <= RECOVERY_COMPLETED_AT;
```

Report excluded records as unverified. Set RECOVERY_COMPLETED_AT only after service/freshness/DQ/reconciliation and downstream availability are restored. Require nonnull correctly ordered timestamps, record uncertainty when failure start is estimated, and report RPO based on the validated latest recoverable state. For a 30-minute RTO, 20-minute detection plus 15-minute repair exceeds the objective.

## 90.36 Investigate task failures and cancellations

The lab creates no scheduled task. Substitute the actual database, schema and unqualified task name for a deployed consumer. Check privileges and shorten the time window if the result reaches the limit.

```sql
SELECT NAME, STATE, SCHEDULED_TIME, COMPLETED_TIME, QUERY_ID, ERROR_CODE
FROM TABLE(INFORMATION_SCHEMA.TASK_HISTORY(
    SCHEDULED_TIME_RANGE_START => DATEADD('hour', -24, CURRENT_TIMESTAMP()),
    SCHEDULED_TIME_RANGE_END => CURRENT_TIMESTAMP(),
    RESULT_LIMIT => 1000,
    TASK_NAME => 'APPLY_CUSTOMER_TASK',
    DATABASE_NAME => 'CH90_LAB',
    SCHEMA_NAME => 'CONTROL',
    ERROR_ONLY => TRUE
))
ORDER BY SCHEDULED_TIME DESC;
```

Repeat with ERROR_ONLY set to FALSE to investigate skips and gaps against the expected schedule. Inspect sensitive error details only in restricted history. Match the query to its run and checkpoint before resuming.

## 90.37 Task Recovery Workflow

```text
Task failure detected
       |
       v
Identify failed run
       |
       v
Determine committed state
       |
       v
Check checkpoint
       |
       v
Classify failure
       |
       +--> transient -> retry
       |
       +--> permanent -> remediate
       |
       v
Replay safely
       |
       v
Reconcile
       |
       v
Resume schedule
```

If a task was suspended during investigation:

```sql
-- ALTER TASK <approved_task_name> RESUME;
```

Resume only after the recovery boundary is understood.

Suspension prevents future schedules; verify whether a run is still executing and determine committed state before recovery. Resume only with authorization after reconciliation, no overlapping consumer and known stream/checkpoint boundary.

## 90.38 Time Travel Recovery

Snowflake Time Travel can help recover from accidental data modifications while the historical data remains within the applicable retention period.

Example investigation:

```sql
SELECT *
FROM PROD.CUSTOMER
AT (OFFSET => -60 * 5);
```

This queries an earlier table state approximately five minutes before the current time.

Always verify the desired historical point before restoring data.

Use an actual validated UTC timestamp or query ID when possible. Relative offset changes as time passes and may point before object creation or outside configured retention. Standard native permanent table Time Travel is up to one day on Standard Edition and up to 90 days on Enterprise and higher; temporary/transient tables have shorter limits and no Fail-safe. Fail-safe is a best-effort Snowflake-managed recovery mechanism for eligible permanent data, not a user-operated restore or RTO guarantee.

## 90.39 Recover an Accidentally Modified Table

For the isolated lab, capture the actual bad UPDATE query ID from the driver immediately, and clone before it (provided retention covers the point). Use a uniquely named recovery object. BEFORE uses the point immediately before statement completion. Concurrent commits during that statement can appear in the clone. Verify the data independently. The query ID must be within 14 days and the historical point within table retention. This lab requests one day.

```sql
-- Replace with the actual observed incident statement ID:
-- CREATE TABLE RECOVERY.CUSTOMER_BEFORE_INCIDENT
-- CLONE PROD.CUSTOMER BEFORE (STATEMENT => '<bad_update_query_id>');
```

Validate the snapshot is known-good, affected-key scope, current versions, duplicate keys and downstream dependencies. A historical clone does not automatically restore the matching stream, checkpoint, event ledger or grants/policies. Use a separate approved recovery change; never overwrite a live object as initial diagnosis.

## 90.40 Recover Specific Rows

In the test from Section 90.50, repair only synthetic key 101's erroneous email. Freeze the writer and validate that the current source version/event still matches the known-good snapshot; preserve all unrelated columns and checkpoint state. This template is a controlled repair, not a general historical replay:

```sql
-- Run only in the isolated lab after creating and validating the clone.
-- BEGIN TRANSACTION;
-- UPDATE PROD.CUSTOMER T
-- SET EMAIL = S.EMAIL, UPDATED_AT = CURRENT_TIMESTAMP()
-- FROM RECOVERY.CUSTOMER_BEFORE_INCIDENT S
-- WHERE T.CUSTOMER_ID = 101 AND S.CUSTOMER_ID = 101
--   AND T.SOURCE_VERSION = S.SOURCE_VERSION
--   AND T.SOURCE_EVENT_ID = S.SOURCE_EVENT_ID
--   AND T.EMAIL = 'incorrect@example.com' AND S.EMAIL = 'a2@example.com'
--   AND S.SOURCE_EVENT_ID = 'EVT-003' AND S.SOURCE_VERSION = 2
--   AND NOT T.IS_DELETED AND NOT S.IS_DELETED;
-- Verify exactly one affected row and current-source reconciliation.
-- Run Section 90.30 in this session. Roll back on any error or discrepancy.
-- Choose COMMIT only after confirming one repair and zero mismatches.
```

Never regress the stored version or overwrite legitimate newer changes. If a row is missing, deleted, has a newer version or the comparison fails, build a verified current-state repair candidate using the authoritative event log instead of blindly restoring history. A production repair requires separate approval, preserved evidence, a rollback plan and reconciliation of all relevant controls and dependencies.

## 90.41 Recover a Dropped Object

Only after verifying retention, role authority, correct schema/object identity and no conflicting current object, use UNDROP on a known dropped **lab-owned** table. For production consult the approved recovery runbook and object-owner/change authority.

```sql
-- UNDROP TABLE RECOVERY.DROP_TEST_90;
-- SELECT COUNT(*) FROM RECOVERY.DROP_TEST_90;
```

Check schema, permissions, row versions/tombstones, target/checkpoint consistency, dependencies, and stream state. Time Travel retrieval and UNDROP are limited by available retention and object type. UNDROP cannot guarantee complete pipeline, account or regional recovery.

## 90.42 Recovery From Bad Deployment

Suppose a transformation deployment writes incorrect values.

Recovery procedure:

```text
1. Stop or suspend affected processing
2. Record incident time
3. Identify affected runs
4. Identify affected rows/time window
5. Roll back/fix transformation
6. Build recovery dataset
7. Replay affected range
8. Reconcile
9. Resume pipeline
10. Document root cause
```

Avoid continuing to process bad data merely to keep the schedule green.

## 90.43 Schema-Change Failure

Example failure:

```text
Source changes CUSTOMER_ID from NUMBER to VARCHAR.
```

Possible pipeline impact:

- transformation failure,
- failed cast,
- DQ rejection,
- incorrect joins,
- silent data loss if unsafe conversion is used.

Detect the problem before replay.

Example inspection:

```sql
DESC TABLE RAW.CUSTOMER_EVENTS;
```

Recovery should include:

```text
schema remediation
+
reprocessing affected range
+
reconciliation
```

## 90.44 Quarantine Invalid Data

Not every invalid record should stop an entire batch.

Create a quarantine table:

```sql
CREATE TABLE RECOVERY.CUSTOMER_QUARANTINE (
    EVENT_ID STRING,
    CUSTOMER_ID NUMBER,
    RAW_RECORD VARIANT,
    FAILURE_REASON STRING,
    QUARANTINED_AT TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP(),
    RUN_ID STRING,
    RESOLUTION_STATUS STRING
);
```

Use quarantine when business policy permits valid records to continue.

Do not use quarantine to hide systemic pipeline failures.

The worked procedure fails the whole batch on invalid data, leaving its checkpoint unchanged. The optional quarantine table is not automatically populated. If approved partial continuation is needed, persist each rejected event and its immutable identity/version atomically with checkpoint and target changes, and demonstrate a replay/repair path. Do not log raw payload indiscriminately; restrict access, sanitize errors, retain only required metadata or protected source references.

## 90.45 Dead-Letter Pattern

A dead-letter pattern can isolate records that repeatedly fail deterministic processing.

Example lifecycle:

```text
NEW
  |
  v
FAILED
  |
  v
RETRY
  |
  +--> SUCCESS
  |
  +--> DEAD_LETTER
```

Dead-letter records require:

- reason,
- restricted reference to the immutable source,
- attempt count,
- source identifier,
- remediation status,
- replay capability.

## 90.46 Failure Injection Test 1 — Duplicate Event

After batch 1 succeeds, deliver the same immutable event in the next sealed batch:

```sql
INSERT INTO RAW.CUSTOMER_EVENTS
    (DELIVERY_BATCH,EVENT_ID,CUSTOMER_ID,OPERATION,CUSTOMER_NAME,EMAIL,SOURCE_VERSION,EVENT_TS)
SELECT 2,EVENT_ID,CUSTOMER_ID,OPERATION,CUSTOMER_NAME,EMAIL,SOURCE_VERSION,EVENT_TS
FROM RAW.CUSTOMER_EVENTS WHERE DELIVERY_BATCH=1 AND EVENT_ID='EVT-001';

CALL CONTROL.APPLY_CUSTOMER_BATCH(2,1);
```

Expected checkpoint 2, two active keys, three unique ledger IDs and customer 101 still version 2. Repeated submission of a committed batch number is rejected; verify its committed outcome rather than forcing it. Run these tests once in sequence in a fresh lab.

## 90.47 Failure Injection Test 2 — Out-of-Order Event

Deliver a distinct older event after the newer version in batch 3:

```sql
INSERT INTO RAW.CUSTOMER_EVENTS
    (DELIVERY_BATCH,EVENT_ID,CUSTOMER_ID,OPERATION,CUSTOMER_NAME,EMAIL,SOURCE_VERSION,EVENT_TS)
VALUES (3,'EVT-OLD-101',101,'UPDATE','Old synthetic','old@example.com',0,
        '2026-10-07 11:00:00 +00:00');

CALL CONTROL.APPLY_CUSTOMER_BATCH(3,1);

INSERT INTO RAW.CUSTOMER_EVENTS
    (DELIVERY_BATCH,EVENT_ID,CUSTOMER_ID,OPERATION,CUSTOMER_NAME,EMAIL,SOURCE_VERSION,EVENT_TS)
VALUES (4,'EVT-DEL-102',102,'DELETE',NULL,NULL,2,'2026-10-07 12:05:00 +00:00');

CALL CONTROL.APPLY_CUSTOMER_BATCH(4,1);

INSERT INTO RAW.CUSTOMER_EVENTS
    (DELIVERY_BATCH,EVENT_ID,CUSTOMER_ID,OPERATION,CUSTOMER_NAME,EMAIL,SOURCE_VERSION,EVENT_TS)
SELECT 5,EVENT_ID,CUSTOMER_ID,OPERATION,CUSTOMER_NAME,EMAIL,SOURCE_VERSION,EVENT_TS
FROM RAW.CUSTOMER_EVENTS WHERE DELIVERY_BATCH=1 AND EVENT_ID='EVT-002';

CALL CONTROL.APPLY_CUSTOMER_BATCH(5,1);
```

Expected checkpoint 5; customer 101 version 2 active, customer 102 version 2 tombstone; one active customer and five distinct event IDs. The old event and repeated insert cannot overwrite newer state or resurrect deleted customer 102.

## 90.48 Failure Injection Test 3 — Bad Data

Preserve the checkpoint-5 baseline for Section 90.49 first. In an isolated branch of the disposable lab add a sealed test batch with missing required key:

```sql
INSERT INTO RAW.CUSTOMER_EVENTS
    (DELIVERY_BATCH,EVENT_ID,CUSTOMER_ID,OPERATION,CUSTOMER_NAME,EMAIL,SOURCE_VERSION,EVENT_TS)
VALUES (6,'EVT-BAD-001',NULL,'INSERT','Invalid synthetic','invalid@example.com',1,CURRENT_TIMESTAMP());

CALL CONTROL.APPLY_CUSTOMER_BATCH(6,1);
```

Expected: explicit gate error, checkpoint remains 5, no new processed ledger ID, target unchanged, failure audit exists if logging succeeds. Also test a missing batch, wrong manifest count, conflicting version and conflicting event ID in independent disposable copies. Do not edit sealed raw history to bypass failures. For later tests return to an isolated copy of the verified checkpoint-5 state, or resolve the bad batch through a formally approved corrected-delivery workflow; this lab does not implement a skip/waiver path.

## 90.49 Failure Injection Test 4 — Processing Interruption

Use a separate disposable copy of the verified checkpoint-5 lab *without* the invalid batch 6. Add a valid new sealed batch 6, then make a lab-only copy of the procedure that deliberately raises E_GATE after MERGE and before reconciliation/checkpoint/COMMIT. Expect target, event ledger and checkpoint unchanged and a durable FAILED record. Call the normal procedure for the same sealed batch and verify versioned state, exact reconciliation, unique event IDs and checkpoint 6. Test loss of the response after a successful commit separately: inspect durable committed state before any retry. Do not suspend or interrupt production to simulate failure.

## 90.50 Failure Injection Test 5 — Accidental Update

Only in the disposable lab after a successful known-good checkpoint, preserve a known clone/snapshot and verify nonzero Time Travel retention. Intentionally update synthetic key 101 and capture the query ID immediately:

```sql
-- Sandbox only:
-- UPDATE PROD.CUSTOMER SET EMAIL='incorrect@example.com' WHERE CUSTOMER_ID=101;
```

Inspect/clone BEFORE the exact statement (Section 90.39), then execute the scoped repair in Section 90.40 after checking target version and expected immutable source payload. Confirm email is restored, checkpoint/ledger remain consistent, and exact reconciliation passes. Log recovery times and the actual affected row count.

## 90.51 Failure Injection Test 6 — Dropped Table

Use a separate uniquely named disposable table, not the pipeline target (even in the lab):

```sql
CREATE TABLE RECOVERY.DROP_TEST_90 (ID NUMBER) DATA_RETENTION_TIME_IN_DAYS=1;
INSERT INTO RECOVERY.DROP_TEST_90 VALUES (1);
-- Only after confirming the object and sandbox:
DROP TABLE RECOVERY.DROP_TEST_90;
UNDROP TABLE RECOVERY.DROP_TEST_90;
SELECT COUNT(*) FROM RECOVERY.DROP_TEST_90;
```

Expected one row if retention and privileges allow. This demonstrates object recovery, not account/region DR. Do not attempt this on a real production object or overwrite a conflicting object name.

## 90.52 Recovery Validation Checklist

After any recovery, verify:

```text
[ ] failed interval identified
[ ] root cause understood
[ ] source replay range identified
[ ] source data still available
[ ] replay is idempotent
[ ] checkpoint is correct
[ ] duplicate protection verified
[ ] target counts reconciled
[ ] missing keys checked
[ ] value/hash reconciliation passed
[ ] DQ checks passed
[ ] task schedule restored
[ ] stream health verified
[ ] pipeline freshness restored
[ ] recovery audit recorded
[ ] RPO measured
[ ] RTO measured
```

Use the exact committed run/checkpoint/source boundary and verify all attempted changes are recoverable. Record missing test results as NOT VERIFIED, not PASS.

## 90.53 Incident Query Pack

### Recent failed pipeline runs

```sql
SELECT *
FROM CONTROL.PIPELINE_RUN_CONTROL
WHERE STATUS IN (
    'FAILED',
    'RETRY_PENDING',
    'RECOVERY_REQUIRED'
)
ORDER BY STARTED_AT DESC;
```

### Current checkpoints

```sql
SELECT *
FROM CONTROL.PIPELINE_CHECKPOINT
ORDER BY PIPELINE_NAME;
```

### Retry history

```sql
SELECT *
FROM CONTROL.PIPELINE_RETRY_LOG
ORDER BY CREATED_AT DESC;
```

### Open replay requests

```sql
SELECT *
FROM RECOVERY.PIPELINE_REPLAY_REQUEST
WHERE STATUS NOT IN ('COMPLETED', 'CANCELLED')
ORDER BY REQUESTED_AT;
```

### Recovery history

```sql
SELECT *
FROM RECOVERY.PIPELINE_RECOVERY_AUDIT
ORDER BY FAILURE_STARTED_AT DESC;
```

## 90.54 Operational Runbook — Pipeline Failed

### Step 1 — Confirm scope

Determine:

```text
pipeline
failed run
failure start
last successful run
last successful checkpoint
affected downstream datasets
```

### Step 2 — Stop unsafe processing

If continued processing could worsen the incident, suspend the affected task or orchestration path.

### Step 3 — Classify failure

Determine whether it is:

```text
transient
data quality
schema
permission
SQL/deployment
CDC gap
resource
source dependency
```

### Step 4 — Determine commit state

Answer:

```text
Did target DML commit?
Did the checkpoint advance?
Were processed-event records written?
Was the stream consumed?
```

### Step 5 — Fix root cause

Do not replay before the underlying deterministic failure is fixed.

### Step 6 — Replay

Replay from the last known-good boundary.

### Step 7 — Reconcile

Validate counts, keys, values, DQ, and freshness.

### Step 8 — Resume

Restore normal scheduling only after recovery validation succeeds.

### Step 9 — Audit

Record:

```text
cause
impact
replay window
rows recovered
RPO
RTO
follow-up actions
```

Identify and fence all writers (task suspension alone is not cancellation); preserve source/target/ledger evidence. If checkpoint, target or event ledger disagree, treat this as a consistency incident and rebuild or repair under approval, not an ordinary retry.

## 90.55 Operational Runbook — Missing CDC Window

```text
1. Identify last successful CDC checkpoint.
2. Identify first healthy event after the gap.
3. Determine exact missing range.
4. Verify retained raw/source data.
5. Pause normal consumer if overlap could occur.
6. Load replay staging dataset.
7. Deduplicate source events.
8. Apply ordering rules.
9. Merge versioned upserts and tombstones together.
10. Check the event ledger and checkpoint in the same transaction.
11. Reconcile target.
12. Re-establish normal CDC processing.
13. Verify stream/task health.
14. Record recovery.
```

## 90.56 Operational Runbook — Data Corruption

```text
1. Stop the writer causing corruption.
2. Identify incident start/end.
3. Identify affected objects and keys.
4. Determine whether Time Travel contains clean state.
5. Clone historical state for investigation.
6. Compare historical and current data.
7. Recover only affected rows where possible.
8. Reconcile.
9. Resume processing.
10. Record the recovery and root cause.
```

## 90.57 Operational Runbook — Stream Stale

```text
1. Confirm stream state.
2. Determine last successfully processed source boundary.
3. Determine missing CDC interval.
4. Locate durable raw/source history.
5. Rebuild the missing delta.
6. Replay through normal merge logic.
7. Reconcile.
8. Recreate/reset the CDC path as required.
9. Resume consumers.
10. Increase monitoring/retention protection if necessary.
```

The exact stream recreation procedure depends on the pipeline design and the desired CDC boundary.

Coordinate source arrivals across recovery and stream creation. A new stream at current state can skip an uncovered interval; align to a verified snapshot/offset or pause writes and reconcile before release.

## 90.58 Reliability SLOs

Example SLOs:

| Metric | Example Objective |
|---|---:|
| Pipeline success rate | >= 99.9% |
| Data freshness | <= 15 min |
| Failure detection | <= 5 min |
| Recovery RTO | <= 30 min |
| Recoverable source window | >= 24 h |
| Unreconciled recovery | 0 |
| Silent data loss | 0 |

These are examples only.

Production objectives must be based on business requirements.

## 90.59 Reliability Dashboard

Chapter 89's monitoring layer can expose:

```text
Pipeline Health
--------------
Success Rate
Failure Count
Retry Count
Recovery Required
Current Lag
Freshness
Stream Health
Checkpoint Age
Open Replay Requests
Open Quarantine Records
RPO Compliance
RTO Compliance
Reconciliation Failures
```

Reliability should be visible before an incident occurs.

## 90.60 Alert Conditions

Useful alert candidates include:

```text
pipeline failed
retry attempts exceeded
checkpoint not advancing
freshness SLO violated
stream approaching staleness
reconciliation failed
quarantine volume above threshold
replay request failed
RTO threshold exceeded
source-to-target gap detected
task repeatedly failing
```

Avoid alerts that do not lead to an operator action.

## 90.61 Recovery Access Control

Recovery operations can be destructive.

Separate normal pipeline permissions from recovery permissions.

Conceptually:

```text
PIPELINE_RUNTIME_ROLE
PIPELINE_OPERATOR_ROLE
PIPELINE_RECOVERY_ROLE
PIPELINE_ADMIN_ROLE
```

Examples of privileged recovery actions:

```text
UNDROP
historical restore
large replay
task suspension/resumption
production target correction
recovery warehouse changes
```

Use least privilege and auditable role activation.

The runtime owner-rights procedure role needs only parent USAGE, raw/stage SELECT, target SELECT/INSERT/UPDATE, ACTIVE_CUSTOMERS view SELECT, ledger SELECT/INSERT, checkpoint SELECT/UPDATE and run ledger INSERT, with procedure USAGE limited to the controlled orchestrator. Separate operator, recovery and administrator privileges; Time Travel access inherits object visibility and restored/cloned objects must have appropriate grants and policies before consumer access. Private data must remain protected in raw, recovery, telemetry and audit.

## 90.62 Recovery Change Control

High-risk recovery actions should capture:

```text
incident/ticket ID
operator
approver
object
time range
estimated row count
recovery SQL/version
rollback approach
validation query
start/end time
result
```

The objective is not bureaucracy.

The objective is repeatability under pressure.

## 90.63 Avoid These Recovery Anti-Patterns

### Anti-pattern 1

```text
Just rerun everything.
```

Why it is dangerous:

- duplicate processing,
- unnecessary compute,
- extended recovery,
- unintended updates.

### Anti-pattern 2

```text
Advance the checkpoint manually to make the alert disappear.
```

This can create silent data loss.

### Anti-pattern 3

```text
Retry forever.
```

Permanent failures will never recover automatically.

### Anti-pattern 4

```text
Use the stream as the permanent CDC archive.
```

Streams are not a substitute for durable replay history.

### Anti-pattern 5

```text
Recovery succeeded because the SQL completed.
```

SQL success does not prove data correctness.

Reconciliation is mandatory.

## 90.64 Production Readiness Review

Before calling a pipeline production-ready, answer:

### Data durability

```text
Can we reconstruct missing data?
How long is source history retained?
Does retention satisfy the RPO?
```

### Idempotency

```text
Can the same batch run twice safely?
Can duplicate events arrive safely?
Can out-of-order events arrive safely?
```

### Checkpointing

```text
Where is the durable boundary?
When does it advance?
Can operators inspect it?
```

### Recovery

```text
Can we replay a bounded range?
Can we backfill safely?
Can we recover corrupted data?
```

### Observability

```text
Can we detect failures quickly?
Can we see pipeline lag?
Can we see stream health?
```

### Validation

```text
Can we prove recovery correctness?
```

If any answer is "no," the pipeline still has a reliability gap.

Regional/account DR is distinct from logical replay and Time Travel. Verify replication scope/edition (account-object replication and failover/failback require Business Critical or higher), external dependencies, failover/failback and actual recovery points where required. Fail closed for mandatory unverified evidence. Business/data and Security/Compliance owners approve deletion policy and retention, Data Engineering owns replay/data correctness, DBRE/SRE owns operational safety and capacity, and change authority approves restoration.

## 90.65 Final Acceptance Test

The project passes only when all of the following are demonstrated.

### Normal processing

```text
[ ] insert processed
[ ] update processed
[ ] delete processed
[ ] checkpoint advanced
[ ] run marked successful
```

### Duplicate safety

```text
[ ] duplicate event replayed
[ ] no duplicate business state
```

### Ordering safety

```text
[ ] old event delivered after new event
[ ] newer target state preserved
```

### Failure handling

```text
[ ] failed run recorded
[ ] failure classified
[ ] retry behavior correct
[ ] maximum retries enforced
```

### Replay

```text
[ ] bounded replay requested
[ ] replay executed
[ ] replay audited
```

### Reconciliation

```text
[ ] row/count validation passed
[ ] missing-key validation passed
[ ] value/hash validation passed
[ ] DQ checks passed
```

### Recovery

```text
[ ] accidental update recovered
[ ] historical state validated
[ ] dropped test object recovered
```

### Operations

```text
[ ] RPO measurable
[ ] RTO measurable
[ ] alert conditions defined
[ ] recovery runbooks usable
```

All tests are required execution gates, not evidence already obtained. Record actual outputs, query/run IDs, expected versus actual target/ledger/checkpoint, recovery duration, source recoverability and approved sign-off. Cleanup only authorized sandbox objects after all tests and no active work. No production release based only on this tutorial's static review.

## 90.66 End-to-End Production Pattern

The following integration design includes optional controls that require separate deployment.

```text
                    +----------------------+
                    |   Observability      |
                    |   Chapter 89         |
                    +----------+-----------+
                               |
                               v
Source -> Raw -> CDC -> Stage -> DQ -> MERGE -> Target
  |       |      |       |      |       |        |
  |       |      |       |      |       |        |
  +-------+------+-------+------+-------+--------+
                               |
                               v
                    Reliability Controls
                    --------------------
                    Run Control
                    Checkpoints
                    Retry Log
                    Event Ledger
                    Replay Requests
                    Quarantine
                    Reconciliation
                    Recovery Audit
                               |
                               v
                       Recovery Runbooks
```

Use this sequence for a recovery exercise.

```text
ingest
   ->
incrementally process
   ->
validate
   ->
observe
   ->
detect failure
   ->
recover
   ->
reconcile
   ->
resume
```

## 90.67 Key Takeaways

A reliable Snowflake pipeline is designed for failure before failure occurs.

The most important practices are:

1. Keep a durable last-known-good checkpoint.
2. Make processing idempotent.
3. Protect against duplicate and out-of-order events.
4. Retain replayable source data.
5. Separate retryable from permanent failures.
6. Bound all automatic retries.
7. Treat streams as change-tracking objects, not permanent archives.
8. Make replay and backfill explicit operational workflows.
9. Reconcile after every recovery.
10. Use Time Travel carefully for data-recovery scenarios.
11. Measure actual RPO and RTO performance.
12. Audit recovery operations.
13. Test failure scenarios before production incidents occur.
14. Never equate successful SQL execution with successful recovery.

The final reliability rule is simple:

> A production pipeline is not reliable because it never fails. It is reliable because failures are detected quickly, data remains recoverable, recovery is safe and repeatable, and correctness can be proven afterward.

## 90.68 Completion evidence

Record the batch ID, run and query IDs, exact ledger membership, active and deleted keys, mismatch count and recovery duration for each drill. Distinguish expected results from measured outcomes.

**Documentation reviewed.** Live Snowflake SQL, rollback, Time Travel, UNDROP, disaster recovery and production acceptance remain unverified.

[Previous chapter](89-snowflake-pipeline-observability-monitoring-project.md) · [Return to the curriculum](MASTER-LAYOUT.md)

## Official references

- [Snowflake transactions](https://docs.snowflake.com/en/sql-reference/transactions)
- [MERGE](https://docs.snowflake.com/en/sql-reference/sql/merge)
- [Constraints](https://docs.snowflake.com/en/sql-reference/constraints)
- [SQL stored procedures](https://docs.snowflake.com/en/developer-guide/stored-procedure/stored-procedures-snowflake-scripting)
- [Streams](https://docs.snowflake.com/en/user-guide/streams-intro)
- [Manage streams](https://docs.snowflake.com/en/user-guide/streams-manage)
- [Time Travel and Fail-safe](https://docs.snowflake.com/en/user-guide/data-availability)
- [AT and BEFORE](https://docs.snowflake.com/en/sql-reference/constructs/at-before)
- [CREATE TABLE and CLONE](https://docs.snowflake.com/en/sql-reference/sql/create-table)
- [UNDROP TABLE](https://docs.snowflake.com/en/sql-reference/sql/undrop-table)
- [Fail-safe](https://docs.snowflake.com/en/user-guide/data-failsafe)
- [Task history](https://docs.snowflake.com/en/sql-reference/functions/task_history)
- [Account replication and failover](https://docs.snowflake.com/en/user-guide/account-replication-intro)
