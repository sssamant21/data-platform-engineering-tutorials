# Chapter 86 — Snowflake Batch Ingestion Production Project

## 86.1 Overview

Build a daily enterprise master patient index (EMPI) pipeline using two synthetic files. The raw layer (L1) preserves source rows and file identity. The curated layer (L2) holds the latest accepted record for each business key.

The exercise succeeds when you can explain what arrived, what changed and how to recover after a failure without publishing duplicates. The SQL illustrates individual steps. A scheduler or driver must enforce the checks, bind values, manage exclusive access and choose between commit and rollback. Do not run the chapter as a single script.

## 86.2 Lab scope and prerequisites

Use only synthetic data, an isolated nonproduction account or sandbox, an approved storage prefix and a bounded credit budget. Substitute unique, unused names for CH86_LAB, CH86_LAB_WH, CH86_LAB_INT and the lab role throughout. Stop if a name resolves to an unrelated object. Never assume IF NOT EXISTS verifies configuration.

```sql
SELECT CURRENT_ORGANIZATION_NAME(), CURRENT_ACCOUNT_NAME(), CURRENT_REGION(),
       CURRENT_ROLE(), CURRENT_DATABASE(), CURRENT_WAREHOUSE();
```

Check the approved environment inventory before provisioning and again in the runtime session. The deployment owner prepares the warehouse, schemas, file format, integration, stage and all tables, including the helper in 86.35 and target in 86.52. The batch identity uses only the runtime grants in 86.94. Use a separate monitoring role for historical reports. Provision the role and grants outside the loader. The scheduler, cloud trust, manifest reader and ledger event writes are integration responsibilities outside the SQL examples.

The lab uses the two files in 86.34 under the stage-relative prefix `2026/10/07/`. The larger volumes in 86.3 are planning assumptions for a production deployment.

## 86.3 Production Requirements

Assume:

```text
Batch frequency: Daily
Expected arrival: 01:00 UTC
Target completion: 02:00 UTC
Expected files: 20–100
Expected rows: 5–20 million
Recovery: Replay failed batch
Retention: Per organizational policy
Environment: Production
```

## 86.4 SLA

Example SLA:

```text
Source arrival: 01:00 UTC

L1 ingestion complete:
< 30 minutes after source arrival

L2 processing complete:
< 60 minutes after source arrival
```

## 86.5 Data Quality Requirements

Validate:

```text
File count
Row count
Required columns
Data types
Duplicate records
Null business keys
Batch completeness
Source-to-target reconciliation
```

This worked example models immutable daily upsert batches, not full-snapshot deletion semantics. Contract: exactly six CSV fields in order (EMPI_ID, SOURCE_SYSTEM, FIRST_NAME, LAST_NAME, DATE_OF_BIRTH in YYYY-MM-DD, ADDRESS_RAW as optional JSON object text); one record per nonblank (EMPI_ID, SOURCE_SYSTEM) per batch. Both key fields are case-sensitive and cannot be blank. Names, date of birth and address are nullable. Validate nonempty date text against the exact calendar format before upload. The batch ID has a zero-padded source-effective chronological timestamp, not retry time. Corrections with conflicting content require an approved new source version and precedence rule. If the actual system uses events, tombstones or multiple versions per key, define a separate source version/deletion contract before adopting this MERGE.

## 86.6 Recovery Requirements

The pipeline must support:

```text
Retry
Replay
Partial failure recovery
Duplicate prevention
Quarantine
Controlled backfill
```

## 86.7 Security Requirements

Use:

```text
Dedicated service identity
Dedicated role
Least privilege
Storage integration
Dedicated warehouse
Query tagging
Auditable access
```

Avoid embedding long-lived cloud credentials directly in SQL or scripts.

## 86.8 Target architecture

| Component | Responsibility | Evidence |
| --- | --- | --- |
| Producer and object storage | Publish immutable files followed by the manifest | Batch ID, object versions, sizes and record counts |
| Integration and external stage | Restrict reads to the approved prefix | Verified identity and location |
| Direct COPY validation | Check six fields and date conversion | Zero structural errors |
| Transformed COPY into L1 | Preserve source fields and ingestion metadata | Query ID and per-file reconciliation |
| L2 MERGE | Apply eligible upserts | Verified keys, versions and payloads |
| Control tables | Record attempts and publish completion | One committed completion for the batch |

## 86.9 Execution order

1. Acquire the durable batch claim. Check for a completed batch before submitting work. Register the new attempt and verify the immutable manifest.
2. Perform the direct preflight in 86.35. Load only the verified files missing from L1. Persist COPY results and reconcile every file.
3. Freeze L1 for the batch. Run 86.46–86.49 and obtain the exclusive target writer claim. Validate the target in 86.54 before executing the MERGE printed in 86.53.
4. Follow the transaction order in 86.56. Publish completion only after the checks in 86.61–86.62. Resolve any uncertain commit before releasing the claim for retry.
5. Record the consumer watermark, duration and outcome. Verify downstream visibility separately.

A scheduler must prevent a previous worker from committing after its claim has been reassigned. Stop overlapping attempts and resolve outstanding statements before transferring ownership.

## 86.10 Object model

| Scope | Objects |
| --- | --- |
| Compute and identity | CH86_LAB_WH, EMPI_BATCH_ROLE, CH86_LAB_INT |
| CH86_LAB.L1 | EMPI_LAB_STAGE, EMPI_CSV_FORMAT, EMPI_VALIDATION_SHAPE, EMPI_RAW |
| CH86_LAB.L2 | EMPI |
| CH86_LAB.CONTROL | BATCH_RUN, BATCH_ATTEMPT, BATCH_FILE, BATCH_ERROR |

In the dedicated runtime connection select the approved role, warehouse and database, then repeat the context check in 86.2. Use AUTOCOMMIT enabled for durable L1 and audit operations outside the explicit L2 transaction. Check session parameters before starting.

```sql
SHOW PARAMETERS LIKE 'AUTOCOMMIT' IN SESSION;
SHOW PARAMETERS LIKE 'ERROR_ON_NONDETERMINISTIC_MERGE' IN SESSION;
SHOW PARAMETERS LIKE 'QUERY_TAG' IN SESSION;
```

## 86.11 Dedicated Warehouse

Example:

```sql
CREATE WAREHOUSE IF NOT EXISTS CH86_LAB_WH
    WAREHOUSE_SIZE = 'MEDIUM'
    AUTO_SUSPEND = 60
    AUTO_RESUME = TRUE
    INITIALLY_SUSPENDED = TRUE;
```

Production sizing must be based on measured workload behavior.

Run warehouse creation only through the approved deployment role with a distinct lab name for the exercise. A Gen1 Medium warehouse is illustrative, not a mandatory size. Automatic suspend/resume has credit minimums and cache effects; monitor load, cost and recovery headroom.

## 86.12 Why Dedicated Compute

A dedicated warehouse isolates the batch workload from Patient360
application, BI dashboards, ad-hoc analytics, and other ETL workloads.

This reduces noisy-neighbor risk.

## 86.13 Warehouse Ownership

Document:

```text
Warehouse: CH86_LAB_WH
Purpose: EMPI production batch ingestion
Owner: Data Engineering
Backup owner: Platform/SRE
SLA: Batch complete within 60 minutes
```

## 86.14 Query Tagging

At the beginning of the batch session:

```sql
ALTER SESSION SET QUERY_TAG =
'env=lab;service=empi;pipeline=batch_ingestion';
```

This helps identify pipeline activity in query history.

For a lab use env=lab consistently, including query-history filters. Restore the prior session QUERY_TAG when done. Never put patient identifiers, names, credentials or source payloads in the tag.

## 86.15 Database and Schemas

```sql
CREATE DATABASE IF NOT EXISTS CH86_LAB;

CREATE SCHEMA IF NOT EXISTS CH86_LAB.L1;
CREATE SCHEMA IF NOT EXISTS CH86_LAB.L2;
CREATE SCHEMA IF NOT EXISTS CH86_LAB.CONTROL;
```

In an existing production environment, these objects should normally
already be governed through established deployment processes.

## 86.16 File Format

Example CSV format:

```sql
CREATE FILE FORMAT IF NOT EXISTS CH86_LAB.L1.EMPI_CSV_FORMAT
    TYPE = CSV
    FIELD_DELIMITER = ','
    SKIP_HEADER = 1
    DATE_FORMAT = 'YYYY-MM-DD'
    ESCAPE_UNENCLOSED_FIELD = NONE
    FIELD_OPTIONALLY_ENCLOSED_BY = '"'
    NULL_IF = ('')
    EMPTY_FIELD_AS_NULL = TRUE
    ERROR_ON_COLUMN_COUNT_MISMATCH = TRUE;
```

Only an empty field represents missing data here. Preserve literal null and NULL as text so JSON validation can reject them. NULL_IF applies to all fields. Confirm quoting, delimiter and line-ending conventions with the producer. The header is skipped rather than validated by COPY, so validate exact header names/order separately. IF NOT EXISTS avoids replacement but does not verify the existing definition; compare DESC FILE FORMAT before use. Changes require versioned deployment and compatibility tests.

## 86.17 File Format Ownership

Treat file formats as production configuration.

Manage them through version control, change management, IaC where
appropriate, and testing.

## 86.18 Storage Integration

Use an approved storage integration rather than embedded cloud credentials. Amazon S3 example (commented intentionally; substitute approved IAM role and bucket/prefix):

```sql
-- CREATE STORAGE INTEGRATION CH86_LAB_INT
--     TYPE = EXTERNAL_STAGE
--     STORAGE_PROVIDER = S3
--     STORAGE_AWS_ROLE_ARN = 'arn:aws:iam::<account-id>:role/<approved-role>'
--     ENABLED = TRUE
--     STORAGE_ALLOWED_LOCATIONS = ('s3://<approved-bucket>/empi/');
-- DESC INTEGRATION CH86_LAB_INT;
```

The cloud administrator must configure the IAM trust relationship with the generated Snowflake principal and external ID, restrict List/Get to the approved source prefix, and grant KMS decrypt only if required for approved encrypted input. Do not grant write/delete for this read-only source. Azure and GCS have different required properties; use the provider-specific setup documentation. Test approved and denied access before enabling the batch role.

## 86.19 Storage Security

Limit allowed locations to the required paths.

Avoid granting access to an entire storage account or bucket when only
one ingestion prefix is required.

## 86.20 External Stage

After the integration and cloud trust are approved, create the external stage at the exact root prefix allowed by the integration:

```sql
-- CREATE STAGE IF NOT EXISTS CH86_LAB.L1.EMPI_LAB_STAGE
--     URL = 's3://<approved-bucket>/empi/'
--     STORAGE_INTEGRATION = CH86_LAB_INT
--     FILE_FORMAT = (FORMAT_NAME = 'CH86_LAB.L1.EMPI_CSV_FORMAT');
```

Validate the existing stage definition when IF NOT EXISTS skips creation. Do not replace an existing production stage or change its location during a load.

## 86.21 Verify Stage

```sql
LIST @CH86_LAB.L1.EMPI_LAB_STAGE/2026/10/07/;
```

Verify expected files before ingestion.

Compare exact discovered names, expected versions/checksums, sizes and manifest file list, not just file count. LIST is scoped to the batch prefix. The manifest itself is not a CSV input. Use the same frozen manifest-derived FILES list for validation and loading.

## 86.22 Stage Path Convention

Use predictable paths.

Example:

```text
empi/YYYY/MM/DD/
```

Benefits include replay, troubleshooting, retention, auditability, and
backfill.

## 86.23 Raw Table Design

Example:

```sql
CREATE TABLE IF NOT EXISTS CH86_LAB.L1.EMPI_RAW (
    EMPI_ID                VARCHAR,
    SOURCE_SYSTEM          VARCHAR,
    FIRST_NAME             VARCHAR,
    LAST_NAME              VARCHAR,
    DATE_OF_BIRTH          DATE,
    ADDRESS_RAW            VARCHAR,
    SOURCE_FILE_NAME       VARCHAR,
    SOURCE_FILE_ROW_NUMBER NUMBER,
    LOAD_TIMESTAMP         TIMESTAMP_LTZ,
    BATCH_ID               VARCHAR
);
```

Preserve JSON text intact in L1 so invalid JSON is distinguishable from missing data. DATE_OF_BIRTH is intentionally typed in this example; malformed dates fail the structural preflight. Retain the original immutable file for byte-for-byte fidelity. Apply masking/access policies and retention appropriate to regulated fields; the synthetic lab must not contain actual patient data.

## 86.24 Ingestion Metadata

Always consider storing ingestion metadata.

Useful fields:

```text
SOURCE_FILE_NAME
SOURCE_FILE_ROW_NUMBER
LOAD_TIMESTAMP
BATCH_ID
```

These are invaluable during reconciliation and recovery.

Use METADATA$FILENAME and METADATA$FILE_ROW_NUMBER to trace source rows, and METADATA$START_SCAN_TIME for load timing. Store immutable manifest file identity (path plus producer-controlled content hash/version) in the file ledger; metadata filename alone is not a globally unique file version.

## 86.25 Batch ID

Generate a unique batch identifier.

Example:

```text
EMPI_20261007_010000
```

The batch ID should identify one logical ingestion run.

A logical batch ID is stable across retries. Allocate a distinct attempt ID per execution and maintain an append-only attempt history. Only one active attempt per logical batch and one serialized writer per target are permitted in this simplified design. Standard Snowflake primary/unique keys are generally not enforced; use a durable scheduler/lock and explicit duplicate checks instead of assuming table constraints provide exactly-once control.

## 86.26 Batch Control Table

```sql
CREATE TABLE IF NOT EXISTS CH86_LAB.CONTROL.BATCH_RUN (
    BATCH_ID           VARCHAR,
    PIPELINE_NAME      VARCHAR,
    STATUS             VARCHAR,
    START_TIME         TIMESTAMP_LTZ,
    END_TIME           TIMESTAMP_LTZ,
    EXPECTED_FILES     NUMBER,
    DISCOVERED_FILES   NUMBER,
    LOADED_FILES       NUMBER,
    REJECTED_FILES     NUMBER,
    SOURCE_ROWS        NUMBER,
    LOADED_ROWS        NUMBER,
    CURATED_ROWS       NUMBER,
    ERROR_MESSAGE      VARCHAR,
    CREATED_BY         VARCHAR
);
```

The batch run table is a current-state ledger. Persist attempt history separately, for example:

```sql
CREATE TABLE IF NOT EXISTS CH86_LAB.CONTROL.BATCH_ATTEMPT (
    BATCH_ID VARCHAR,
    ATTEMPT_ID VARCHAR,
    EVENT_TIME TIMESTAMP_LTZ,
    PHASE VARCHAR,
    STATUS VARCHAR,
    QUERY_ID VARCHAR,
    ERROR_CODE VARCHAR
);
```

Enforce the logical keys in the orchestration layer; keep failure details sanitized and retain the append-only audit trail across retries. A failed state and later successful retry must remain independently traceable.

## 86.27 Batch status

| Committed state | Required evidence before advancing |
| --- | --- |
| STARTED | Unique logical batch and immutable manifest |
| FILES_DISCOVERED | Exact set of paths, versions and sizes confirmed |
| VALIDATING | Preflight completed without errors |
| LOADING | Committed COPY results matched to the ledger |
| L1_COMPLETE | File, row, key and JSON checks passed |
| COMPLETED | L2 changes and completion record committed together |
| FAILED | Known failure recorded after confirming transaction outcome |

Record TRANSFORMING and RECONCILING as transaction-local states in 86.56. The orchestrator applies each transition with a predicate on batch ID and prior state and checks exactly one affected row. On an approved retry, log a REPLAYING attempt event and resume at the last verified step. An ambiguous commit requires investigation before any state change.

## 86.28 File Control Table

```sql
CREATE TABLE IF NOT EXISTS CH86_LAB.CONTROL.BATCH_FILE (
    BATCH_ID        VARCHAR NOT NULL,
    FILE_NAME       VARCHAR NOT NULL,
    FILE_SIZE       NUMBER,
    MANIFEST_ID     VARCHAR NOT NULL,
    FILE_VERSION    VARCHAR NOT NULL,
    EXPECTED_ROWS   NUMBER NOT NULL,
    ATTEMPT_ID      VARCHAR,
    COPY_QUERY_ID   VARCHAR,
    STATUS          VARCHAR,
    ROWS_PARSED     NUMBER,
    ROWS_LOADED     NUMBER,
    ERROR_COUNT     NUMBER,
    LOAD_TIME       TIMESTAMP_LTZ
);
```

Use one current ledger row per logical batch and immutable file path. Preserve the original successful COPY evidence on a skipped retry. Keep separate attempt events for each replay. Verify manifest ID and file version before any update. The scheduler must enforce uniqueness.

## 86.29 Error Table

```sql
CREATE TABLE IF NOT EXISTS CH86_LAB.CONTROL.BATCH_ERROR (
    BATCH_ID       VARCHAR,
    FILE_NAME      VARCHAR,
    ERROR_TIME     TIMESTAMP_LTZ,
    ERROR_TYPE     VARCHAR,
    ERROR_MESSAGE  VARCHAR,
    QUERY_ID       VARCHAR
);
```

## 86.30 Start Batch

Example:

```sql
INSERT INTO CH86_LAB.CONTROL.BATCH_RUN (
    BATCH_ID,
    PIPELINE_NAME,
    STATUS,
    START_TIME,
    CREATED_BY
)
VALUES (
    'EMPI_20261007_010000',
    'EMPI_BATCH',
    'STARTED',
    CURRENT_TIMESTAMP(),
    CURRENT_USER()
);
```

Execute this INSERT only once for a new logical batch after the scheduler acquires its durable exclusive claim and confirms there is no existing BATCH_ID. On restart, resume from the existing state and append an attempt event, rather than inserting a duplicate run row. Check the control-table update row count equals one at every state transition; zero or multiple rows are an operational failure.

## 86.31 File Discovery

Before loading, determine expected files, actual files, file names, file
sizes, and arrival time.

Do not start blindly if the upstream batch is incomplete.

## 86.32 Completeness gate

Compare sets, not just totals. If the manifest lists files A and B but storage contains A and C, two discovered files still represent a failed delivery. Reject duplicate manifest entries, missing or unexpected inputs, changed versions, size mismatches and header-only files for this contract. Keep control files outside the data list. Freeze source objects against replacement until loading finishes.

## 86.33 Stable File Gate

Avoid processing a file that is still being written by the upstream
producer.

Common patterns include:

```text
Temporary suffix then rename
Manifest file
_SUCCESS marker
Control file
Stable-size check
```

Choose one contract with the source team.

Object stores often implement rename as copy/delete rather than an atomic filesystem rename. Prefer immutable final object names plus a manifest or completion marker published only after all file uploads are verified. Stable size alone is not a strong completeness guarantee.

## 86.34 Manifest Pattern

Example:

```text
empi_20261007_0001.csv
empi_20261007_0002.csv
empi_20261007_0003.csv
manifest_20261007.json
```

The manifest can contain expected file names, file count, row count,
checksums, and batch ID.

For a minimal nonproduction fixture, upload these two files only after substituting a lab stage and bucket. Use source-generated actual byte counts and checksums in the manifest, not fabricated values.

File empi_20261007_0001.csv:

```csv
EMPI_ID,SOURCE_SYSTEM,FIRST_NAME,LAST_NAME,DATE_OF_BIRTH,ADDRESS_RAW
LAB001,LAB,Synthetic,One,2000-01-01,"{""city"":""Example""}"
```

File empi_20261007_0002.csv:

```csv
EMPI_ID,SOURCE_SYSTEM,FIRST_NAME,LAST_NAME,DATE_OF_BIRTH,ADDRESS_RAW
LAB002,LAB,Synthetic,Two,2001-01-01,
```

Manifest expectations: two exact filenames, two total records, one per file, immutable checksum/version and logical batch EMPI_20261007_010000. The SQL examples below use this two-file fixture; real runs generate the exact FILES lists from their frozen manifest and split into groups when necessary.

## 86.35 Validate Before Load

Snowflake does not support VALIDATION_MODE with transformed COPY (SELECT expressions or metadata columns). Validate structural CSV and date conversion against a six-column validation-shape table using a direct COPY, without metadata columns. Deploy this empty helper table once in the sandbox:

```sql
CREATE TABLE IF NOT EXISTS CH86_LAB.L1.EMPI_VALIDATION_SHAPE (
    EMPI_ID VARCHAR,
    SOURCE_SYSTEM VARCHAR,
    FIRST_NAME VARCHAR,
    LAST_NAME VARCHAR,
    DATE_OF_BIRTH DATE,
    ADDRESS_RAW VARCHAR
);

COPY INTO CH86_LAB.L1.EMPI_VALIDATION_SHAPE
FROM @CH86_LAB.L1.EMPI_LAB_STAGE/2026/10/07/
FILES = ('empi_20261007_0001.csv', 'empi_20261007_0002.csv')
FILE_FORMAT = (FORMAT_NAME = 'CH86_LAB.L1.EMPI_CSV_FORMAT')
VALIDATION_MODE = 'RETURN_ALL_ERRORS';
```

This preflight returns errors without loading rows. Stop on any error or command failure; ensure the manifest/header and files are unchanged. Structural validation does not evaluate business keys, JSON object semantics or all constraints. Column-count mismatch checks are ignored in transformed COPY, so the direct COPY preflight is important. Use identical format settings and exact files for both steps. Restrict access to validation results, which can contain source payloads.

## 86.36 Validation Purpose

Validation can identify malformed records, invalid dates, column
mismatch, parsing failures, and unexpected data before committing the
production load.

## 86.37 Validation threshold

This fixture requires zero structural errors and zero rejected records. Fail closed on a command failure, an unreadable result or any preflight error. If a future contract allows partial acceptance, define quarantine ownership and a new reconciliation equation before changing COPY behavior.

## 86.38 Load Raw Data

After the manifest and direct COPY preflight pass, load the validated immutable files into L1 with metadata. In this fixed two-file example:

```sql
COPY INTO CH86_LAB.L1.EMPI_RAW (
    EMPI_ID, SOURCE_SYSTEM, FIRST_NAME, LAST_NAME, DATE_OF_BIRTH,
    ADDRESS_RAW, SOURCE_FILE_NAME, SOURCE_FILE_ROW_NUMBER,
    LOAD_TIMESTAMP, BATCH_ID
)
FROM (
    SELECT $1, $2, $3, $4, TO_DATE($5, 'YYYY-MM-DD'), $6,
           METADATA$FILENAME, METADATA$FILE_ROW_NUMBER,
           METADATA$START_SCAN_TIME, 'EMPI_20261007_010000'
    FROM @CH86_LAB.L1.EMPI_LAB_STAGE/2026/10/07/
)
FILES = ('empi_20261007_0001.csv', 'empi_20261007_0002.csv')
FILE_FORMAT = (FORMAT_NAME = 'CH86_LAB.L1.EMPI_CSV_FORMAT')
ON_ERROR = 'ABORT_STATEMENT'
FORCE = FALSE
PURGE = FALSE;
```

Capture the result and query ID immediately; if split across statements, previous successful chunks may already be committed. Reconcile each file and source record before promotion. Do not use a broad prefix-only COPY that could load nonmanifest files. Raw JSON is intentionally stored as text and validated before parsing in MERGE.

## 86.39 Why ABORT_STATEMENT

For critical data, silently skipping malformed rows can create
incomplete datasets.

The correct `ON_ERROR` policy depends on business requirements.

ABORT_STATEMENT protects the current COPY statement; it does not roll back earlier successful autocommitted COPY chunks or all pipeline operations. Record the actual committed state before recovery.

## 86.40 Load Result

Capture COPY output.

Important information includes file, status, rows parsed, rows loaded,
errors, and first error.

Persist relevant results into the control tables.

Capture the COPY query ID directly from the driver (or LAST_QUERY_ID immediately in the same dedicated session before unrelated statements). The result can be queried using RESULT_SCAN with the observed query ID while available; persist per-file status/row counts and query IDs to the ledger. Treat skipped files as a reconciliation case, not automatically as either success or failure. Never export raw first-error text without redaction.

## 86.41 Load History

Use Snowflake load history to investigate ingestion.

Operationally capture file name, load time, status, rows loaded, and
errors.

For recent file history, query the authorized target in context:

```sql
SELECT file_name, status, last_load_time, row_count,
       row_parsed, error_count
FROM TABLE(CH86_LAB.INFORMATION_SCHEMA.COPY_HISTORY(
    TABLE_NAME => 'CH86_LAB.L1.EMPI_RAW',
    START_TIME => DATEADD('day', -1, CURRENT_TIMESTAMP())
))
ORDER BY last_load_time DESC;
```

Use longer-term Account Usage COPY_HISTORY for audit, subject to latency and retention. Historical load metadata/history can be affected by target recreation or truncate. Use durable ledger and L1 evidence as the primary replay control.

## 86.42 Duplicate File Protection

Snowflake maintains load metadata for COPY operations, but production
replay design should still explicitly define:

```text
What constitutes a duplicate?
When is replay allowed?
When can FORCE be used?
Who approves it?
How is downstream duplication prevented?
```

Bulk COPY load metadata has a limited window (64 days for uncertainty rules). Older files with unknown status may be skipped by default; LOAD_UNCERTAIN_FILES is not a proof they were never loaded. Reconcile durable file identity, raw-row evidence and source manifest before any exceptional reload. Do not TRUNCATE the target or recreate it to reset deduplication metadata.

## 86.43 FORCE caution

Keep FORCE disabled. If file history is uncertain, compare immutable versions, prior COPY outcomes and raw identities. Use an isolated recovery target for approved repair. A forced reload into the shared raw table can duplicate an entire batch.

## 86.44 Row-level idempotency

The raw identity is the batch ID, exact staged path and source row number. The curated business key is (EMPI_ID, SOURCE_SYSTEM). A replay of the identical source version must leave both the payload and UPDATED_AT unchanged. A newer batch may replace the entire payload, including clearing an optional address. A missing source key never deletes a target row in this design.

## 86.45 L1 Philosophy

L1 should preserve source fidelity where practical.

Responsibilities:

```text
Capture source
Add ingestion metadata
Minimize destructive transformation
Support replay
Support audit
```

## 86.46 Reconcile L1 with the file ledger

Before COPY, persist one BATCH_FILE row per manifest entry using producer-supplied versions, byte sizes and data-row counts. Store FILE_NAME in the same full path representation as METADATA$FILENAME. Verify this mapping with a staged metadata sample. Never join on basename alone. After each successful COPY, save its verified outcome as LOADED with the original query ID and counts.

```sql
WITH expected AS (
    SELECT file_name, COUNT(*) AS ledger_rows,
           MIN(expected_rows) AS expected_rows,
           MIN(CASE WHEN status = 'LOADED' AND error_count = 0
                       AND rows_parsed = expected_rows AND rows_loaded = expected_rows
                       AND copy_query_id IS NOT NULL THEN 1 ELSE 0 END) AS copy_ok
    FROM CH86_LAB.CONTROL.BATCH_FILE
    WHERE batch_id = 'EMPI_20261007_010000'
    GROUP BY file_name
), actual AS (
    SELECT source_file_name AS file_name, COUNT(*) AS raw_rows,
           COUNT(DISTINCT source_file_row_number) AS distinct_positions
    FROM CH86_LAB.L1.EMPI_RAW
    WHERE batch_id = 'EMPI_20261007_010000'
    GROUP BY source_file_name
)
SELECT COALESCE(e.file_name, a.file_name) AS file_name,
       e.expected_rows, a.raw_rows,
       CASE WHEN e.ledger_rows = 1 AND e.copy_ok = 1 AND e.expected_rows > 0
                  AND e.expected_rows = a.raw_rows AND a.raw_rows = a.distinct_positions
            THEN 'PASS' ELSE 'FAIL' END AS file_check
FROM expected e FULL OUTER JOIN actual a ON e.file_name = a.file_name
ORDER BY 1;
```

Require exactly two PASS rows for the fixture, one per manifest path with one raw record each. Compare the returned set with the independent frozen manifest. An empty result, a missing ledger and raw pair, a repeated row position or an unexpected file must stop promotion. Recheck versions against storage separately.

## 86.47 Required-Key Validation

```sql
SELECT COUNT(*) AS INVALID_ROWS
FROM CH86_LAB.L1.EMPI_RAW
WHERE BATCH_ID = 'EMPI_20261007_010000'
  AND (EMPI_ID IS NULL OR TRIM(EMPI_ID) = ''
       OR SOURCE_SYSTEM IS NULL OR TRIM(SOURCE_SYSTEM) = '');
```

Require zero invalid rows.

## 86.48 Duplicate validation

Stop if any group repeats. Only aggregate counts leave the restricted environment.

```sql
SELECT COUNT(*) AS duplicate_key_groups
FROM (
    SELECT EMPI_ID, SOURCE_SYSTEM
    FROM CH86_LAB.L1.EMPI_RAW
    WHERE BATCH_ID = 'EMPI_20261007_010000'
    GROUP BY EMPI_ID, SOURCE_SYSTEM
    HAVING COUNT(*) > 1
) AS duplicates;
```

The contract requires zero duplicate groups. If upstream treats whitespace or letter case as insignificant, define a canonical key and apply it consistently to validation, matching and reconciliation.

## 86.49 JSON Validation

Keep the raw JSON text and distinguish SQL NULL from malformed JSON, JSON null or an unexpected array/scalar. This example contract permits either missing address or a valid JSON object.

```sql
SELECT COUNT(*) AS invalid_address_rows
FROM CH86_LAB.L1.EMPI_RAW
WHERE BATCH_ID = 'EMPI_20261007_010000'
  AND ADDRESS_RAW IS NOT NULL
  AND (TRY_PARSE_JSON(ADDRESS_RAW) IS NULL
       OR COALESCE(TYPEOF(TRY_PARSE_JSON(ADDRESS_RAW)), 'NULL') <> 'OBJECT');
```

Require zero invalid rows. An empty CSV field maps to SQL NULL and passes. The literal null parses as JSON null and fails the object check. An array, quoted scalar, malformed object or whitespace-only field must also fail. Confirm the deployed format matches 86.16 before testing. Gate promotion until invalid rows are reconciled according to policy.

## 86.50 Data type drift

Stop if the producer changes a date format, encodes an object as a JSON string or starts sending arrays. Snowflake can accept multiple representations in a VARIANT column, so a successful insert alone cannot establish contract compatibility.

## 86.51 Schema Contract

Maintain a source contract containing:

```text
Column name
Type
Nullable
Business meaning
Required/optional
Expected format
```

## 86.52 L2 Table

Example:

```sql
CREATE TABLE IF NOT EXISTS CH86_LAB.L2.EMPI (
    EMPI_ID          VARCHAR,
    SOURCE_SYSTEM    VARCHAR,
    FIRST_NAME       VARCHAR,
    LAST_NAME        VARCHAR,
    DATE_OF_BIRTH    DATE,
    ADDRESS          VARIANT,
    UPDATED_AT       TIMESTAMP_LTZ,
    SOURCE_BATCH_ID  VARCHAR
);
```

## 86.53 L1 to L2 Transformation

**Read 86.54–86.56 before executing this block.** Run it only inside the promotion transaction after both source and target gates pass.

```sql
MERGE INTO CH86_LAB.L2.EMPI T
USING (
    SELECT
        EMPI_ID,
        SOURCE_SYSTEM,
        FIRST_NAME,
        LAST_NAME,
        DATE_OF_BIRTH,
        PARSE_JSON(ADDRESS_RAW) AS ADDRESS_JSON,
        BATCH_ID
    FROM CH86_LAB.L1.EMPI_RAW
    WHERE BATCH_ID = 'EMPI_20261007_010000'
) S
ON T.EMPI_ID = S.EMPI_ID
AND T.SOURCE_SYSTEM = S.SOURCE_SYSTEM

WHEN MATCHED AND S.BATCH_ID > T.SOURCE_BATCH_ID THEN UPDATE SET
    FIRST_NAME      = S.FIRST_NAME,
    LAST_NAME       = S.LAST_NAME,
    DATE_OF_BIRTH   = S.DATE_OF_BIRTH,
    ADDRESS         = S.ADDRESS_JSON,
    UPDATED_AT      = CURRENT_TIMESTAMP(),
    SOURCE_BATCH_ID = S.BATCH_ID

WHEN NOT MATCHED THEN INSERT (
    EMPI_ID,
    SOURCE_SYSTEM,
    FIRST_NAME,
    LAST_NAME,
    DATE_OF_BIRTH,
    ADDRESS,
    UPDATED_AT,
    SOURCE_BATCH_ID
)
VALUES (
    S.EMPI_ID,
    S.SOURCE_SYSTEM,
    S.FIRST_NAME,
    S.LAST_NAME,
    S.DATE_OF_BIRTH,
    S.ADDRESS_JSON,
    CURRENT_TIMESTAMP(),
    S.BATCH_ID
);
```

This upsert assumes fixed-width chronological source batch IDs and one row per business key in both source and target. The matched condition makes same-batch retries no-ops and prevents an older batch overwriting a newer row. This is not a substitute for an actual upstream source version when records can arrive out of order; do not use it for full snapshot deletes or historical insertions without an approved precedence policy. Run only after the source and target gates pass and the writer claim is held. Keep ERROR_ON_NONDETERMINISTIC_MERGE = TRUE (default). Capture inserted/updated row counts from the MERGE result before other statements. A changed payload under the same batch ID violates immutable-source assumptions and must fail, not silently overwrite.

## 86.54 Target gate before MERGE

While holding the target writer claim, verify that every target key is valid and unique and every version belongs to the approved batch sequence. This fixture starts with an empty target. Require zero invalid groups.

```sql
SELECT COUNT(*) AS invalid_target_groups
FROM (
    SELECT empi_id, source_system
    FROM CH86_LAB.L2.EMPI
    GROUP BY empi_id, source_system
    HAVING COUNT(*) > 1 OR NULLIF(TRIM(empi_id), '') IS NULL
        OR NULLIF(TRIM(source_system), '') IS NULL
        OR COUNT(source_batch_id) <> COUNT(*)
        OR MIN(CASE WHEN REGEXP_LIKE(source_batch_id, 'EMPI_[0-9]{8}_[0-9]{6}')
                    THEN 1 ELSE 0 END) = 0
) AS invalid_groups;
```

Check effective timestamps against the source ledger as well. A valid shape alone cannot establish a valid date or chronological ordering. Standard table unique constraints generally do not enforce uniqueness. Even with ERROR_ON_NONDETERMINISTIC_MERGE enabled, duplicate source keys missing in the target can both insert. Run the source gate in 86.48 first.

## 86.55 Deduplication Policy

If duplicate source records are valid, define deterministic precedence.

Example:

```text
Latest source timestamp wins
```

or:

```text
Highest source sequence wins
```

Never use arbitrary deduplication.

## 86.56 Promotion transaction

Persist L1 and its checks before opening this transaction. Use a single dedicated connection and a driver that stops on any error. Confirm one run record in L1_COMPLETE. Under the exclusive writer claim, run the comparison in 86.61 once before promotion to capture expected actions.

```sql
BEGIN TRANSACTION;
UPDATE CH86_LAB.CONTROL.BATCH_RUN
SET STATUS = 'TRANSFORMING'
WHERE BATCH_ID = 'EMPI_20261007_010000' AND STATUS = 'L1_COMPLETE';
```

Require exactly one updated run. Execute the MERGE in 86.53 now, saving its query ID and inserted and updated counts from the driver. Then run the following statement.

```sql
UPDATE CH86_LAB.CONTROL.BATCH_RUN
SET STATUS = 'RECONCILING'
WHERE BATCH_ID = 'EMPI_20261007_010000' AND STATUS = 'TRANSFORMING';
```

Require exactly one update. Repeat 86.61 in this transaction and proceed to 86.62 only if all counts and payloads reconcile. On a failed statement or check, issue `ROLLBACK;` in the same session and verify the outcome. Under default settings a failed statement can leave earlier successful writes pending. Keep DDL, changes to AUTOCOMMIT and external waits outside the transaction. A disconnect requires outcome reconciliation before retry.

## 86.57 Reconciliation

After transformation compare source, L1, and L2 using business-aware
rules.

## 86.58 Source Row Count

If provided by manifest:

```text
Source rows = 10,000,000
```

Compare with loaded rows.

## 86.59 L1 Count

```sql
SELECT COUNT(*)
FROM CH86_LAB.L1.EMPI_RAW
WHERE BATCH_ID = 'EMPI_20261007_010000';
```

## 86.60 L2 Batch Count

```sql
SELECT COUNT(*)
FROM CH86_LAB.L2.EMPI
WHERE SOURCE_BATCH_ID = 'EMPI_20261007_010000';
```

Remember that MERGE updates can make L2 batch counts different from raw
input counts.

Reconciliation must understand inserts vs updates.

This query is a current-state snapshot, not historical affected-row counts: a newer batch can overwrite the marker. Capture MERGE output during execution and validate keys/content before committing. For the synthetic first load into an empty target, expected L1 = 2, inserted = 2, updated = 0, matched keys = 2. A same-batch retry should insert/update zero; an older replay must not overwrite newer state.

## 86.61 Reconcile keys, versions and payloads

Run this comparison before and after MERGE with L1 frozen. It returns counts without exposing source records. IS DISTINCT FROM compares nullable values safely.

```sql
WITH compared AS (
    SELECT CASE
             WHEN t.empi_id IS NULL THEN 'INSERT_NEEDED'
             WHEN t.source_batch_id IS NULL THEN 'CONFLICT'
             WHEN t.source_batch_id > s.batch_id THEN 'NEWER_TARGET'
             WHEN t.source_batch_id < s.batch_id THEN 'UPDATE_NEEDED'
             WHEN t.first_name IS DISTINCT FROM s.first_name
               OR t.last_name IS DISTINCT FROM s.last_name
               OR t.date_of_birth IS DISTINCT FROM s.date_of_birth
               OR t.address IS DISTINCT FROM PARSE_JSON(s.address_raw) THEN 'CONFLICT'
             ELSE 'MATCHED'
           END AS outcome
    FROM CH86_LAB.L1.EMPI_RAW s
    LEFT JOIN CH86_LAB.L2.EMPI t
      ON t.empi_id = s.empi_id AND t.source_system = s.source_system
    WHERE s.batch_id = 'EMPI_20261007_010000'
)
SELECT outcome, COUNT(*) AS key_count
FROM compared
GROUP BY outcome
ORDER BY outcome;
```

- Before MERGE, require a nonempty result whose counts sum to all validated source keys. Reject any CONFLICT. Record expected inserts and updates, treating absent categories as zero only after confirming full coverage.
- After MERGE, require the driver’s insert and update counts to match the precheck. Every key must now be MATCHED or an explicitly approved NEWER_TARGET. Confirm the same newer keys and versions remain unchanged. Reject missing rows, conflicts and count discrepancies.
- In the two-row fixture, expect two INSERT_NEEDED before the first merge and two MATCHED afterward. A same-version replay should already show two MATCHED. Changing any payload under the same version is a conflict even if counts agree.

An older batch can still insert a missing key. Block historical inserts unless the backfill plan explicitly permits them. The lab assumes no deletes or tombstones. Verify the original file version independently even when a newer target prevents comparing historical values.

## 86.62 Commit the reconciled fixture

For the initial two-file fixture only, the following counts are the verified expectations. In an orchestrator bind actual reconciled counts and require them to match the manifest. CURATED_ROWS here counts source keys confirmed at the intended version, including unchanged matches. Track superseded keys separately for approved backfills.

```sql
UPDATE CH86_LAB.CONTROL.BATCH_RUN
SET STATUS = 'COMPLETED', END_TIME = CURRENT_TIMESTAMP(),
    EXPECTED_FILES = 2, DISCOVERED_FILES = 2, LOADED_FILES = 2,
    REJECTED_FILES = 0, SOURCE_ROWS = 2, LOADED_ROWS = 2, CURATED_ROWS = 2
WHERE BATCH_ID = 'EMPI_20261007_010000' AND STATUS = 'RECONCILING';
```

Check exactly one affected row. Append the success event to BATCH_ATTEMPT using the real attempt and MERGE query IDs in this transaction. Only after all checks succeed issue `COMMIT;`. Otherwise roll back. Verify committed completion from a separate authorized session before notifying consumers. Never rerun the unconditional start INSERT for a completed batch.

## 86.63 Known failure and uncertain outcome

After a confirmed rollback, record the failed attempt separately, including sanitized error code, phase, query ID and attempt ID. Update the run to FAILED only from the expected durable state and verify one affected row. Preserve the last good checkpoint in the attempt history.

If the connection drops during commit, pause retry. Inspect the run, attempt events, query history and L2 versions from a separate session. A confirmed COMPLETED run with matching evidence needs no further MERGE. If the outcome remains uncertain, retain the claim and escalate. Never overwrite a successful completion with a failure from a stale worker.

## 86.64 Do Not Hide Failure

Avoid automation that converts `FAILED` into `SUCCESS` simply because a
retry eventually started.

Preserve the operational history.

## 86.65 Retry Classification

Classify failures:

```text
Transient
Permanent
Data quality
Configuration
Authentication
Authorization
Capacity
Dependency
```

Retry only failures that are appropriate to retry.

## 86.66 Retry Policy

Example:

```text
Maximum attempts: 3
Backoff: exponential
Jitter: enabled
```

Do not use unlimited immediate retries.

A timed-out client does not prove COPY or MERGE stopped. Reconcile original query outcome and transaction state; use a single active attempt, bounded delays and a dead-letter/escalation state. Do not retry data defects without an approved correction.

## 86.67 Replay Runbook

Before replay:

1.  Identify failed batch.
2.  Identify failed stage.
3.  Identify files already loaded.
4.  Identify L1 rows already present.
5.  Identify L2 changes already committed.
6.  Determine whether retry is safe.
7.  Correct root cause.
8.  Define replay scope.
9.  Obtain approval if destructive action is required.
10. Replay.
11. Reconcile.
12. Close batch.

## 86.68 Replay From File Discovery

If nothing was loaded, restart the batch after correcting the
source/dependency issue.

## 86.69 Replay After Partial L1 Load

Determine exactly which files succeeded.

Do not automatically reload the entire directory.

For partially completed chunks, use the exact remaining manifest files and preserve already committed raw rows. If a partial file load occurred under a different error policy, reconcile by immutable file version and source row number before repair. For exceptional reload use an isolated staging/recovery target and deduplicate/validate before publishing, not broad FORCE on L1.

## 86.70 Replay After L2 Failure

If L1 is complete and valid, do not reload source unnecessarily.

Retry the L2 transformation when safe.

## 86.71 Replay Safety

Before replay answer:

```text
Will this duplicate L1?
Will this duplicate L2?
Will this overwrite valid data?
Will downstream consumers see duplicates?
```

## 86.72 Quarantine

Invalid files should be logically or physically quarantined according to
the platform design.

Record batch, file, reason, error, owner, and resolution.

## 86.73 Bad Record Handling

Possible policies:

```text
Reject entire batch
Reject file
Quarantine bad rows
Continue with threshold
```

The choice depends on data criticality.

## 86.74 Backfill

A backfill is not a normal retry.

Example:

```text
Replay 90 days of historical EMPI data
```

Treat it as a controlled production change.

## 86.75 Backfill Planning

Document date range, data volume, files, warehouse, concurrency,
estimated runtime, estimated credits, consumer impact, and rollback.

## 86.76 Backfill Isolation

Use dedicated compute where practical so historical processing does not
interfere with current production ingestion.

## 86.77 File Size

Avoid creating extremely large numbers of tiny files.

Also avoid single massive files that limit parallelism.

Test representative file sizes for the workload.

For conventional bulk loading, Snowflake generally recommends roughly 100–250 MB compressed files (or larger depending on workload) to support parallelism and avoid per-file overhead. Benchmark actual formats and volume; avoid rigid assumptions for tiny or sparse batches.

## 86.78 Parallel Loading

Batch throughput depends partly on file count, file size, warehouse
capacity, compression, and parsing complexity.

Measure rather than assume.

## 86.79 Compression

Use appropriate compression supported by the source format and ingestion
design.

Evaluate storage, network transfer, load throughput, and CPU cost.

## 86.80 Warehouse Sizing Test

Example:

```text
MEDIUM
10M rows
12 minutes

LARGE
10M rows
7 minutes
```

Then compare credits and SLA.

For illustrative one-cluster Gen1 standard warehouses, Medium at 4 credits/hour for 12 minutes ≈ 0.80 compute credits; Large at 8 for 7 minutes ≈ 0.93. Compare measured billed runtime, idle/resume overhead, end-to-end SLA and recovery margin. Rates differ by generation/type and contract.

## 86.81 Scaling Decision

Choose the smallest configuration that consistently meets SLA,
throughput, recovery requirement, and operational headroom at acceptable
cost.

## 86.82 Query History

Investigate batch queries using:

```sql
SELECT
    QUERY_ID,
    QUERY_TYPE,
    WAREHOUSE_NAME,
    TOTAL_ELAPSED_TIME,
    COMPILATION_TIME,
    EXECUTION_TIME,
    TRANSACTION_BLOCKED_TIME,
    QUEUED_REPAIR_TIME,
    QUEUED_OVERLOAD_TIME,
    QUEUED_PROVISIONING_TIME,
    START_TIME,
    END_TIME,
    EXECUTION_STATUS,
    ERROR_CODE
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE QUERY_TAG =
      'env=lab;service=empi;pipeline=batch_ingestion'
  AND START_TIME >= DATEADD('day', -1, CURRENT_TIMESTAMP())
ORDER BY START_TIME;
```

Historical query history can lag up to 45 minutes. Use recent query history and the driver's query IDs for active runs. Filter env=lab if using the synthetic lab and avoid exposing ERROR_MESSAGE or raw data to broad audiences.

## 86.83 Queueing

If batch queries show high `QUEUED_OVERLOAD_TIME`, investigate
concurrency, warehouse sharing, overlapping jobs, retry storms, and
warehouse capacity.

## 86.84 Execution

If queue is low and execution is high, investigate data volume, Query
Profile, MERGE behavior, warehouse size, and transformation efficiency.

## 86.85 Batch Metrics

Monitor:

```text
Batch duration
Source files
Loaded files
Rejected files
Source rows
Loaded rows
Rejected rows
L2 rows affected
Load throughput
Transformation duration
Queue time
Credits
Retry count
Freshness
```

## 86.86 Freshness metric

Track source-effective watermarks separately from processing completion. Measure the age of the latest fully reconciled, contiguous delivery visible to consumers. A late replay completed today cannot make yesterday’s source data current. Alert separately on missing expected batches, unknown watermarks and clock skew.

## 86.87 Pipeline Dashboard

Recommended:

```text
Current batch
Last successful batch
Last failed batch
Batch duration
File count
Row count
Reject count
Freshness
Warehouse
Queue
Credits
Retry count
```

## 86.88 Alerting

Alert on:

```text
Source late
Missing files
Validation failure
COPY failure
Transformation failure
Reconciliation failure
Batch SLA breach
Freshness breach
Repeated retries
Cost anomaly
```

## 86.89 Late Source Alert

Example:

```text
Expected arrival: 01:00
Grace period: 10 minutes
No manifest by 01:10
=> Alert
```

## 86.90 SLA alert

Track the 02:00 UTC delivery deadline independently of elapsed processing time. Also alert if L1 reaches 30 minutes or L2 reaches 60 minutes from actual arrival without completion. A late start or retry must not reset the original clock.

## 86.91 Freshness Alert

Even if the job reports success:

```text
CH86_LAB.L2.EMPI freshness > SLA
=> Alert
```

This catches incomplete downstream processing.

## 86.92 Cost Monitoring

Track:

```text
Credits per batch
Credits per million rows
Credits per GB
Monthly ingestion credits
Backfill credits
```

Compute cost per successful reconciled batch using warehouse metering or query-attributed credits, with explicit allocation of idle and overlapping work. Query-level attributed credits exclude some costs and may be delayed; include storage, serverless, cloud-services adjustments and backfill separately. Avoid charging failed retries twice in batch and warehouse totals.

## 86.93 Cost Regression

Example:

```text
Normal:
0.8 credits / batch

Current:
2.5 credits / batch
```

Investigate even if SLA is still met.

## 86.94 Security Model

Illustrative least-privilege role design (grants are defined by an authorized deployment/security owner, not the service identity):

- USAGE on the warehouse, CH86_LAB database, required schemas, external stage and named file format.
- Storage integration USAGE as required by the stage ownership/configuration; underlying AWS role restricted to read-only source prefix.
- INSERT on EMPI_VALIDATION_SHAPE for COPY validation, INSERT and SELECT on EMPI_RAW.
- SELECT, INSERT and UPDATE on the L2 target for this upsert design.
- SELECT, INSERT and UPDATE on batch/file control tables as required; INSERT on append-only attempt/error history, with separate monitoring read access.

External stages use USAGE, not the READ privilege used for internal stages. USAGE on an external stage can permit write operations if the cloud policy allows them; restrict the storage IAM role to source reads, and keep PURGE disabled. No DELETE, DROP, ownership or broad account-level privileges for the normal loader. Validate role inheritance and positive/negative access tests; keep provisioning authority separate.

## 86.95 Avoid ACCOUNTADMIN

The batch service should not run as `ACCOUNTADMIN` or another broad
administrative role simply for convenience.

## 86.96 Secret Management

Store private keys, OAuth credentials, or other secrets in an approved
secret-management system.

Do not commit them into Git, SQL files, Docker images, ConfigMaps, or
logs.

## 86.97 Logging

Log batch ID, pipeline, start/end, file, rows, status, query ID, error
category, and retry.

Do not log secrets or sensitive source records unnecessarily.

## 86.98 Auditability

Given a production row, operations should be able to determine:

```text
Which batch loaded it?
Which source file contained it?
When was it loaded?
Which pipeline processed it?
```

## 86.99 Deployment

Review SQL, file contracts and orchestration changes together. In CI, check fixture parsing and expected results. In the isolated sandbox, test the actual stage, privileges, COPY, transaction handling and recovery. Promote versioned definitions through the approved deployment process and record the deployed revision.

## 86.100 Change Management

For ingestion changes document schema change, file-format change, stage
change, warehouse change, MERGE logic change, schedule change, and retry
change.

## 86.101 Rollback

A deployment plan should define rollback for DDL, transformation logic,
role/grant changes, file-format changes, and pipeline configuration.

Data rollback may require a separate recovery procedure.

## 86.102 Schema change scenario

The agreed address is optional JSON object text. If a producer starts sending arrays or double-encoded strings, stop promotion, retain the original source and agree on a versioned mapping. Test old and new payloads before changing the contract.

## 86.103 Type Inspection

Inspect parsed JSON types without discarding the original text:

```sql
SELECT TYPEOF(TRY_PARSE_JSON(ADDRESS_RAW)) AS parsed_type,
       COUNT(*) AS row_count
FROM CH86_LAB.L1.EMPI_RAW
WHERE BATCH_ID = 'EMPI_20261007_010000'
GROUP BY 1;
```

This distribution alone cannot distinguish missing values from failed parses; use the explicit validation gate in 86.49/86.104.

## 86.104 Parsing Validation

Validate retained raw JSON text before any L2 promotion:

```sql
SELECT COUNT(*) AS INVALID_JSON
FROM CH86_LAB.L1.EMPI_RAW
WHERE BATCH_ID = 'EMPI_20261007_010000'
  AND ADDRESS_RAW IS NOT NULL
  AND TRY_PARSE_JSON(ADDRESS_RAW) IS NULL;
```

Expected zero; additionally reject valid JSON of an unexpected type, including JSON null, using 86.49. Keep invalid payloads access-controlled and report only sanitized counts/categories.

## 86.105 Incident Scenario — Missing Files

Symptom: batch has not completed.

Investigation:

```text
Expected files = 50
Discovered = 42
```

Snowflake is healthy.

Root cause: upstream delivery incomplete.

Correct action:

```text
Do not resize warehouse.
Escalate upstream delivery.
```

## 86.106 Incident Scenario — Slow Load

Observed:

```text
Normal COPY = 8 min
Current COPY = 35 min
```

Check file count, file size, data volume, queue, execution, warehouse,
and concurrent workload.

Do not assume warehouse capacity first.

## 86.107 Incident Scenario — Queueing

Observed:

```text
COPY total = 30 min
Execution = 6 min
Queue = 23 min
```

Diagnosis: concurrency / warehouse contention, not primarily slow file
parsing.

## 86.108 Incident Scenario — Data Quality

Observed: COPY validation fails.

Error: invalid DATE value.

Correct action:

```text
Quarantine / reject according to policy
Notify source owner
Preserve evidence
```

Do not convert invalid data silently merely to make the batch green.

## 86.109 Incident Scenario — L2 Failure

Observed:

```text
L1 load successful
L2 MERGE failed
```

Do not reload L1 automatically.

Investigate the MERGE and retry the transformation if safe.

## 86.110 Incident Scenario — Retry Storm

Observed:

```text
Batch timeout
Retry
Timeout
Retry
Timeout
Retry
```

Impact:

```text
More concurrent queries
More queueing
Higher credits
Longer recovery
```

Use bounded retries with backoff and jitter.

## 86.111 Incident Scenario — Duplicate Replay

An operator uses `FORCE = TRUE` against the full batch path without
checking prior load state.

Potential impact:

```text
Duplicate L1 records
Duplicate downstream processing
Incorrect reconciliation
```

Replay must be controlled.

## 86.112 First 10-Minute Batch Troubleshooting

1.  Identify batch ID.
2.  Check batch status.
3.  Verify source arrival.
4.  Verify expected file count.
5.  LIST stage.
6.  Check COPY/load history.
7.  Check query history.
8.  Separate queue from execution.
9.  Check validation errors.
10. Check L1 count.
11. Check L2 status.
12. Check recent changes.
13. Check retries.
14. Check freshness.
15. Preserve query IDs and evidence.

## 86.113 Missing data runbook

Trace the affected batch backward from the consumer watermark through L2 key versions, L1 row identity, COPY results, staged object versions and the upstream manifest. Stop at the first unexplained gap. Preserve evidence and coordinate recovery with the owner of that handoff.

## 86.114 Batch Failure Runbook

1.  Identify batch.
2.  Freeze uncontrolled retries.
3.  Determine failure stage.
4.  Capture error/query ID.
5.  Determine committed state.
6.  Determine source completeness.
7.  Determine L1 state.
8.  Determine L2 state.
9.  Classify failure.
10. Correct root cause.
11. Select retry/replay scope.
12. Execute controlled recovery.
13. Reconcile.
14. Validate consumer freshness.
15. Close incident.

## 86.115 Performance Runbook

1.  Capture baseline.
2.  Capture current duration.
3.  Split COPY vs transformation.
4.  Split queue vs execution.
5.  Compare data volume.
6.  Compare file count.
7.  Compare file sizes.
8.  Review warehouse.
9.  Review overlapping workload.
10. Review Query Profile.
11. Review recent changes.
12. Test remediation.
13. Compare credits.
14. Validate SLA.

## 86.116 Data Quality Runbook

1.  Stop promotion to L2 if required.
2.  Identify batch.
3.  Identify invalid files/rows.
4.  Determine source vs pipeline defect.
5.  Preserve source.
6.  Quarantine according to policy.
7.  Notify owner.
8.  Correct source or transformation.
9.  Replay controlled scope.
10. Reconcile.
11. Validate downstream.
12. Document root cause.

## 86.117 Replay Runbook

1.  Identify batch ID.
2.  Identify original files.
3.  Check load history.
4.  Check L1 rows.
5.  Check L2 effects.
6.  Determine safe restart point.
7.  Remove/correct invalid state only when approved.
8.  Replay.
9.  Validate counts.
10. Validate duplicates.
11. Validate L2.
12. Validate consumer freshness.
13. Record replay event.

## 86.118 Backfill Runbook

1.  Define date range.
2.  Estimate volume.
3.  Identify files.
4.  Define warehouse.
5.  Define concurrency.
6.  Estimate credits.
7.  Identify consumer impact.
8.  Define query tag.
9.  Define batch IDs.
10. Execute limited sample.
11. Validate.
12. Scale controlled processing.
13. Monitor.
14. Reconcile.
15. Close backfill.

## 86.119 Production Acceptance Test

A production acceptance test should demonstrate:

```text
Normal load
Malformed input
Missing file
Duplicate file
Partial failure
L2 failure
Retry
Replay
Backfill
Monitoring
Alerting
Recovery
```

All acceptance testing is nonproduction with synthetic fixtures, bounded cost, documented setup/cleanup and actual observed outcomes. Include extra-column CSV, invalid date, malformed JSON, same filename/different content, duplicate key, missing file, header-only file, ambiguous commit and old-batch replay after a newer batch. Require actual PASS evidence; documentation review is not execution.

## 86.120 Acceptance Test — Normal Batch

Verify:

```text
Files discovered
Validation passes
COPY succeeds
L1 count correct
L2 transformation succeeds
Reconciliation succeeds
Status COMPLETED
Freshness within SLA
```

## 86.121 Acceptance Test — Bad File

Inject a controlled malformed file in nonproduction.

Expected:

```text
Validation detects issue
Batch follows policy
Alert fires
Evidence captured
No silent corruption
```

## 86.122 Acceptance Test — Duplicate File

Attempt to reprocess a previously loaded file.

Verify duplicate behavior matches the documented design.

Repeat the exact frozen two-file manifest under the same batch ID: expected no additional L1 source row identities and no L2 changes. Run a stale replay after a newer source batch updates LAB001; verify the current L2 row is unchanged. For changed bytes under an existing immutable filename or batch ID, expect manifest validation failure.

## 86.123 Acceptance Test — L2 Failure

Force a controlled transformation failure.

Verify:

```text
L1 remains recoverable
Batch marked failed
Retry is safe
No unnecessary source reload
```

## 86.124 Acceptance Test — Monitoring

Verify alerts actually fire.

Do not accept `Alert configured` as proof.

Require `Alert tested`.

## 86.125 Acceptance Test — Recovery

Recover a failed batch using the documented runbook.

Measure detection time, diagnosis time, recovery time, and total RTO.

Record evidence of counts, query IDs, data reconciliation, recovery duration and no downstream duplicates. Remove only uniquely named lab-owned objects and test source files using the approved teardown procedure after checking active sessions. Never delete shared stages, integrations or warehouse objects by name pattern.

## 86.126 SRE/DBRE Dashboard

Recommended panels:

```text
Last batch
Current status
Last success
Last failure
Freshness
Duration
Files expected
Files loaded
Rows loaded
Rows rejected
L2 affected rows
COPY duration
Transformation duration
Queue time
Warehouse
Credits
Retries
```

## 86.127 Capacity Planning

Track growth in rows/day, GB/day, files/day, batch duration, and
credits/batch.

Forecast 3 months, 6 months, and 12 months.

## 86.128 Capacity Trigger

Example:

```text
If P95 batch duration exceeds
70% of the SLA window,
initiate capacity review.
```

This creates recovery headroom before an SLA breach.

## 86.129 Recovery Headroom

If SLA allows 60 minutes and normal batch duration is 58 minutes, the
pipeline has almost no recovery margin.

Production design should consider failure and retry time.

## 86.130 Operational Ownership

Document pipeline owner, Snowflake owner, source owner, consumer owner,
cloud storage owner, IAM owner, on-call, and escalation.

## 86.131 Handoff Checklist

Before handing the pipeline to operations:

- [ ] Architecture documented
- [ ] Source contract documented
- [ ] Stage documented
- [ ] File format documented
- [ ] Warehouse documented
- [ ] Role documented
- [ ] Batch control implemented
- [ ] File control implemented
- [ ] Query tagging implemented
- [ ] Validation implemented
- [ ] Reconciliation implemented
- [ ] Retry policy documented
- [ ] Replay tested
- [ ] Backfill tested
- [ ] Monitoring implemented
- [ ] Alerts tested
- [ ] Dashboard available
- [ ] Recovery runbook available
- [ ] Ownership documented
- [ ] Escalation documented

## 86.132 Production Readiness Checklist

### Architecture

- [ ] Source identified
- [ ] Storage identified
- [ ] Stage configured
- [ ] File format configured
- [ ] L1 defined
- [ ] L2 defined
- [ ] Control schema defined

### Security

- [ ] Service identity configured
- [ ] Least-privilege role configured
- [ ] Storage integration configured
- [ ] Secrets managed securely
- [ ] No broad admin role required

### Ingestion

- [ ] File discovery implemented
- [ ] Completeness gate implemented
- [ ] Validation implemented
- [ ] COPY configured
- [ ] Load history monitored
- [ ] Duplicate behavior documented

### Data Quality

- [ ] Required fields validated
- [ ] Duplicate keys validated
- [ ] Data types validated
- [ ] Schema drift detected
- [ ] JSON validated
- [ ] Source contract documented

### Transformation

- [ ] L1 to L2 logic defined
- [ ] MERGE key validated
- [ ] Deduplication deterministic
- [ ] Reconciliation implemented

### Reliability

- [ ] Retry bounded
- [ ] Backoff enabled
- [ ] Jitter enabled
- [ ] Replay documented
- [ ] Partial failure handled
- [ ] Backfill documented

### Observability

- [ ] Batch status monitored
- [ ] File count monitored
- [ ] Row count monitored
- [ ] Freshness monitored
- [ ] Queue monitored
- [ ] Execution monitored
- [ ] Credits monitored
- [ ] Alerts tested

### Operations

- [ ] Runbooks complete
- [ ] Ownership assigned
- [ ] Escalation defined
- [ ] Acceptance test passed
- [ ] Recovery tested
- [ ] Capacity baseline established

## 86.133 Choose a restart point

| Last verified evidence | Next action | Stop condition |
| --- | --- | --- |
| Missing or changed manifest entry | Ask the producer to reconcile the delivery | Keep COPY paused until the set is immutable |
| File preflight failed | Quarantine and require corrected input under the version policy | No raw load for rejected input |
| Some COPY chunks committed | Load only verified missing files | Stop if any prior file outcome is ambiguous |
| L1 complete, L2 rolled back | Revalidate frozen rows and retry promotion under the claim | No duplicate L1 load |
| Commit response lost | Check durable results from another connection | No retry while the outcome is unknown |
| Completed batch received again | Verify manifest and prior completion, record duplicate delivery | No new data writes |
| Newer L2 version exists | Preserve it and account for the superseded key | Reject unapproved historical inserts |

## 86.134 Key Principles

1.  Production ingestion is more than COPY INTO.
2.  Define the SLA before building the pipeline.
3.  Define data-quality requirements.
4.  Define recovery requirements.
5.  Use least privilege.
6.  Prefer storage integrations over embedded cloud credentials.
7.  Use dedicated workload identities.
8.  Isolate critical batch compute where appropriate.
9.  Tag pipeline queries.
10. Use predictable storage paths.
11. Track a batch ID.
12. Track source files.
13. Store ingestion metadata.
14. Validate source completeness.
15. Avoid reading files still being written.
16. Use manifests or equivalent source contracts where useful.
17. Validate before production load.
18. Define explicit error thresholds.
19. Preserve source fidelity in L1.
20. Validate required business keys.
21. Detect duplicate business keys.
22. Detect schema drift.
23. Validate semi-structured data.
24. Make L1-to-L2 transformation deterministic.
25. Validate MERGE source uniqueness.
26. Define deterministic deduplication.
27. Reconcile source, L1, and L2.
28. Preserve failure history.
29. Classify failures before retry.
30. Use bounded retries.
31. Use backoff and jitter.
32. Design replay before production.
33. Know the safe restart point.
34. Do not use FORCE casually.
35. Treat backfills as production changes.
36. Isolate backfill capacity where practical.
37. Measure file-size behavior.
38. Measure load throughput.
39. Right-size using performance and credits.
40. Separate queueing from execution.
41. Monitor freshness.
42. Monitor credits per batch.
43. Alert on source lateness.
44. Alert on SLA breach.
45. Test bad-data behavior.
46. Test duplicate behavior.
47. Test partial failure.
48. Test replay.
49. Test monitoring.
50. Test recovery.
51. Maintain operational headroom.
52. Document ownership.
53. Document escalation.
54. Make the pipeline auditable.
55. A production pipeline is not complete until operations can safely
    recover it.

## 86.135 Chapter Completion Checklist

After completing this project, you should be able to:

-   Design a production Snowflake batch-ingestion architecture.
-   Define ingestion SLAs.
-   Design source-file contracts.
-   Configure file formats and external stages.
-   Use storage integrations.
-   Create a dedicated batch warehouse.
-   Implement workload query tagging.
-   Design L1 and L2 tables.
-   Add source-file and batch metadata.
-   Create batch control tables.
-   Implement file discovery and completeness gates.
-   Validate files before loading.
-   Use COPY INTO safely.
-   Interpret load results and history.
-   Design duplicate-file protection.
-   Implement row-level idempotency.
-   Validate required keys and duplicates.
-   Detect semi-structured type drift.
-   Build deterministic MERGE processing.
-   Reconcile source, L1, and L2.
-   Implement batch state management.
-   Classify failures.
-   Implement bounded retries.
-   Design safe replay.
-   Design quarantine handling.
-   Execute controlled backfills.
-   Measure load throughput.
-   Right-size warehouse capacity.
-   Troubleshoot queueing vs execution.
-   Build batch dashboards.
-   Monitor freshness.
-   Monitor cost per batch.
-   Design production alerts.
-   Apply least-privilege RBAC.
-   Protect secrets.
-   Maintain ingestion auditability.
-   Manage pipeline changes and rollback.
-   Troubleshoot missing files, slow loads, queueing, bad data, L2
    failures, retry storms, and duplicate replay.
-   Execute batch-failure, performance, data-quality, replay, and
    backfill runbooks.
-   Perform production acceptance testing.
-   Establish capacity and recovery headroom.
-   Hand the pipeline safely to production operations.

## Official references

- [COPY INTO table](https://docs.snowflake.com/en/sql-reference/sql/copy-into-table)
- [Transform data during a load](https://docs.snowflake.com/en/user-guide/data-load-transform)
- [File format](https://docs.snowflake.com/en/sql-reference/sql/create-file-format)
- [Storage integration](https://docs.snowflake.com/en/sql-reference/sql/create-storage-integration)
- [Secure S3 access](https://docs.snowflake.com/en/user-guide/data-load-s3-config)
- [Stage creation](https://docs.snowflake.com/en/sql-reference/sql/create-stage)
- [Staged file metadata](https://docs.snowflake.com/en/user-guide/querying-metadata)
- [COPY_HISTORY](https://docs.snowflake.com/en/sql-reference/functions/copy_history)
- [TRY_PARSE_JSON](https://docs.snowflake.com/en/sql-reference/functions/try_parse_json)
- [MERGE](https://docs.snowflake.com/en/sql-reference/sql/merge)
- [Transactions](https://docs.snowflake.com/en/sql-reference/transactions)
- [Access control privileges](https://docs.snowflake.com/en/user-guide/security-access-control-privileges)
- [Null-safe comparison](https://docs.snowflake.com/en/sql-reference/functions/is-distinct-from)

[Previous — Production health check and readiness](85-snowflake-production-health-check-readiness-review.md) · [Next — CDC incremental pipeline project](87-snowflake-cdc-incremental-pipeline-project.md)
