# 13 — COPY INTO: Bulk Data Loading

**Status:** CANONICAL  
**Part:** 3 — Data Loading & Unloading  
**Batch:** 11–15

## Goal
Use `COPY INTO <table>` safely for production bulk loading, including explicit mapping, validation, lineage, file selection, error handling, history, replay, reconciliation, performance, and idempotency.

## Learning objectives and prerequisites

After this chapter, you should be able to distinguish file-level COPY tracking from business-level deduplication; validate staged input; load explicitly mapped columns with source-file lineage; interpret COPY results and history; and plan safe replay, reconciliation, and rollback.

**Prerequisites:** Chapters 01–12, basic SQL, an isolated Snowflake training account, an exclusively lab-owned schema, CREATE TABLE/STAGE/FILE FORMAT privileges, an authorized warehouse, and a local client that supports `PUT`. `PUT` does not run in a Snowsight SQL worksheet. **Live execution is deferred; examples are reviewed statically.**

**Implementation sequence:** Verify account/role/objects → stage synthetic CSV → inspect file/rows → check malformed IDs → run COPY once → capture results/query ID → reconcile row counts and lineage → inspect history → optional guarded cleanup.

## 1. Bulk-load flow
```text
Source -> Stage -> File format -> COPY INTO -> RAW -> Validate -> STAGING -> CURATED
```

Basic load:

```sql
COPY INTO CUSTOMER
FROM @CUSTOMER_STAGE
FILE_FORMAT=(FORMAT_NAME='CUSTOMER_CSV_FORMAT');
```

Use fully qualified object names in production automation.

## 2. Pre-load checks
Before COPY:

```sql
SELECT CURRENT_ACCOUNT_NAME(), CURRENT_REGION(), CURRENT_USER(),
       CURRENT_ROLE(), CURRENT_WAREHOUSE(),
       CURRENT_DATABASE(), CURRENT_SCHEMA();

LIST @RAW_DB.INGESTION.CUSTOMER_STAGE;

SELECT METADATA$FILENAME, METADATA$FILE_ROW_NUMBER,
       $1,$2,$3
FROM @RAW_DB.INGESTION.CUSTOMER_STAGE
  (FILE_FORMAT => 'RAW_DB.INGESTION.CUSTOMER_CSV_FORMAT')
LIMIT 100;
```

If staged parsing is wrong, fix that layer before changing the target.

## 3. Explicit transformation/mapping
```sql
COPY INTO RAW_CUSTOMER (
  CUSTOMER_ID, CUSTOMER_NAME, REGION,
  SOURCE_FILE, SOURCE_ROW_NUMBER, INGESTED_AT
)
FROM (
  SELECT
    $1::NUMBER,
    $2::VARCHAR,
    $3::VARCHAR,
    METADATA$FILENAME,
    METADATA$FILE_ROW_NUMBER,
    CURRENT_TIMESTAMP()
  FROM @CUSTOMER_STAGE
)
FILE_FORMAT=(FORMAT_NAME='CUSTOMER_CSV_FORMAT');
```

Explicit mapping makes production contracts easier to review.

## 4. Defensive validation
Before hard casts:

```sql
SELECT METADATA$FILENAME, METADATA$FILE_ROW_NUMBER,
       $1, TRY_TO_NUMBER($1) AS CUSTOMER_ID
FROM @CUSTOMER_STAGE
  (FILE_FORMAT => 'CUSTOMER_CSV_FORMAT')
WHERE $1 IS NOT NULL
  AND TRY_TO_NUMBER($1) IS NULL;
```

Apply similar `TRY_TO_DATE`, `TRY_TO_TIMESTAMP_*`, and `TRY_PARSE_JSON` checks where appropriate.

## 5. File selection
Load known files explicitly:

```sql
COPY INTO CUSTOMER
FROM @CUSTOMER_STAGE
FILES=('customer_20261004_001.csv.gz',
       'customer_20261004_002.csv.gz')
FILE_FORMAT=(FORMAT_NAME='CUSTOMER_CSV_FORMAT');
```

Or use a carefully tested PATTERN:

```sql
COPY INTO CUSTOMER
FROM @CUSTOMER_STAGE
PATTERN='.*customer.*[.]csv[.]gz'
FILE_FORMAT=(FORMAT_NAME='CUSTOMER_CSV_FORMAT');
```

Use FILES for controlled replay when the affected objects are known.

## 6. Load metadata and idempotency

**Important limitation:** COPY tracks file-loading metadata for a limited period; it is not a permanent idempotency registry. Snowflake's documented load metadata retention is approximately **64 days** for bulk COPY, with additional behavior for older files and uncertain load status. Do not build an indefinite replay guarantee on COPY history alone; maintain a durable batch/file ledger and business-key deduplication.

Snowflake records COPY load metadata and normally avoids reloading the same file. This is file-level idempotency, not business-record deduplication.

```text
COPY history -> Was this file loaded?
MERGE/business key -> Was this logical record already processed?
```

A different filename can contain duplicate business records.

## 7. FORCE
```sql
COPY INTO CUSTOMER
FROM @CUSTOMER_STAGE
FILES=('customer_20261004.csv.gz')
FILE_FORMAT=(FORMAT_NAME='CUSTOMER_CSV_FORMAT')
FORCE=TRUE;
```

FORCE deliberately bypasses normal file-load protection. Before using it, understand what already loaded, duplicate risk, rollback, and replay scope. Never use FORCE as the first response to “0 rows loaded.”

## 8. Error handling and validation

**Scope:** `VALIDATION_MODE` is available for eligible non-transforming COPY statements. It is **not supported for COPY with a SELECT transformation** (as used in the lab below). For transformed loads, validate staged rows with `TRY_TO_*` before executing COPY, and reconcile the COPY result afterward.

Use validation before sensitive loads:

```sql
COPY INTO CUSTOMER
FROM @CUSTOMER_STAGE
FILE_FORMAT=(FORMAT_NAME='CUSTOMER_CSV_FORMAT')
VALIDATION_MODE='RETURN_ERRORS';
```

Choose `ON_ERROR` behavior based on data-integrity requirements. If permissive loading is used, monitor rejected rows/files, thresholds, reconciliation, quarantine, and replay. “CONTINUE” must not mean silent data loss.

## 9. Load history

For recent loads, use the table's Information Schema `COPY_HISTORY` table function (subject to privileges and its documented **14-day** window). For longer account-wide investigation, use Account Usage views, recognizing their latency and retention. Load-history visibility and query-history visibility are not identical.

Use current Snowflake COPY history/load-history interfaces to determine:
- whether a file loaded,
- when,
- target table,
- row/error status,
- whether it was partial/failed.

Use query history for SQL execution context:

```sql
SELECT QUERY_ID, QUERY_TEXT, USER_NAME, ROLE_NAME, WAREHOUSE_NAME,
       START_TIME, END_TIME, EXECUTION_STATUS,
       ERROR_CODE, ERROR_MESSAGE
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE START_TIME >= DATEADD('day',-1,CURRENT_TIMESTAMP())
  AND QUERY_TEXT ILIKE '%COPY INTO%'
ORDER BY START_TIME DESC;
```

ACCOUNT_USAGE has latency; use more immediate Information Schema/session history during live incidents.

## 10. Query tags
```sql
ALTER SESSION SET QUERY_TAG=
'pipeline=customer_bulk_load;env=prod;batch=20261004_001';
-- COPY ...
ALTER SESSION UNSET QUERY_TAG;
```

Tags make automated ingestion easier to find in history.

## 11. RAW-first semi-structured load
```sql
CREATE TABLE RAW_PATIENT_EVENT (
  PAYLOAD VARIANT,
  SOURCE_FILE VARCHAR,
  INGESTED_AT TIMESTAMP_LTZ
);

COPY INTO RAW_PATIENT_EVENT
FROM (
  SELECT $1, METADATA$FILENAME, CURRENT_TIMESTAMP()
  FROM @PATIENT_JSON_STAGE
)
FILE_FORMAT=(FORMAT_NAME='PATIENT_JSON_FORMAT');
```

Preserving raw payloads can improve replay and later normalization.

## 12. Reconciliation
A successful COPY command is not sufficient. Reconcile:
- expected source files,
- expected source rows/control totals,
- loaded rows,
- rejected rows,
- intentionally filtered rows,
- duplicates.

A control table can track batch ID, source file, expected/loaded/rejected counts, status, query ID, start/end time, and replay count.

## 13. File retention
Do not automatically REMOVE files immediately after COPY. Use:

```text
Inbound -> COPY -> Validate -> Reconcile -> Mark success
        -> retain/archive -> delete after approved retention
```

Source files can be recovery assets.

## 14. Performance

**Cost caution:** Creating a warehouse in a tutorial can incur charges once it resumes or runs queries. The example below is illustrative; reuse an approved existing lab warehouse whenever possible. Do not create a production ingestion warehouse without an owner, budget, resource monitoring, and workload sizing.

Bulk loading uses warehouse compute. Investigate file count/size, compression, parsing, transformation complexity, warehouse queueing, concurrency, and cloud-storage behavior before resizing.

A dedicated ingestion warehouse can isolate COPY from BI/application workloads:

```sql
CREATE WAREHOUSE IF NOT EXISTS INGEST_WH
  WAREHOUSE_SIZE='SMALL'
  AUTO_SUSPEND=60
  AUTO_RESUME=TRUE
  INITIALLY_SUSPENDED=TRUE;
```

Choose size from measured workload.

## 15. Common incidents
**0 rows loaded:** verify LIST, FILES/PATTERN, path, file arrival, and whether files already loaded.

**Conversion error:** query staged data and use TRY_TO_* to identify exact file/row.

**Duplicate data after replay:** inspect FORCE usage, renamed files, producer resend, lineage, and business-key MERGE/dedup.

**Partial load:** capture COPY result, rejected rows, affected files, reconcile, and do not publish until understood.

**Slow load:** compare current file count/size and queue/execution metrics with a normal baseline.

## 16. Hands-on lab

### Lab scope and preflight

The lab uses four synthetic customers and a dedicated internal stage. **First run only:** Do not rerun setup inserts, replace shared objects, or assume that `IF NOT EXISTS` proves the namespace is yours.

After the lab schema exists, inspect names and current context:

```sql
SELECT CURRENT_ACCOUNT_NAME(), CURRENT_ROLE(), CURRENT_WAREHOUSE(),
       CURRENT_DATABASE(), CURRENT_SCHEMA();
SHOW TABLES IN SCHEMA SNOWFLAKE_TUTORIAL.COPY_LAB;
SHOW STAGES IN SCHEMA SNOWFLAKE_TUTORIAL.COPY_LAB;
SHOW FILE FORMATS IN SCHEMA SNOWFLAKE_TUTORIAL.COPY_LAB;
```

Stop if any intended object already exists and is not exclusively owned by this exercise. The following warehouse DDL is optional; if a preapproved lab warehouse exists, use that instead and omit its CREATE/DROP statements.

```sql
CREATE DATABASE IF NOT EXISTS SNOWFLAKE_TUTORIAL;
CREATE SCHEMA IF NOT EXISTS SNOWFLAKE_TUTORIAL.COPY_LAB;
USE DATABASE SNOWFLAKE_TUTORIAL;
USE SCHEMA COPY_LAB;

CREATE WAREHOUSE IF NOT EXISTS TUTORIAL_INGEST_WH
  WAREHOUSE_SIZE='XSMALL'
  AUTO_SUSPEND=60 AUTO_RESUME=TRUE
  INITIALLY_SUSPENDED=TRUE;
USE WAREHOUSE TUTORIAL_INGEST_WH;

CREATE FILE FORMAT CUSTOMER_CSV_FORMAT
  TYPE=CSV FIELD_DELIMITER=',' SKIP_HEADER=1
  FIELD_OPTIONALLY_ENCLOSED_BY='"'
  NULL_IF=('NULL','\\N')
  EMPTY_FIELD_AS_NULL=TRUE
  ERROR_ON_COLUMN_COUNT_MISMATCH=TRUE;

CREATE STAGE CUSTOMER_STAGE
  FILE_FORMAT=(FORMAT_NAME='CUSTOMER_CSV_FORMAT');

CREATE TABLE RAW_CUSTOMER (
  CUSTOMER_ID NUMBER,
  CUSTOMER_NAME VARCHAR,
  REGION VARCHAR,
  SOURCE_FILE VARCHAR,
  SOURCE_ROW_NUMBER NUMBER,
  INGESTED_AT TIMESTAMP_LTZ
);
```

Create and upload:

```text
customer_id,customer_name,region
1,Alice,EAST
2,Bob,WEST
3,"Carol Jones",SOUTH
4,David,EAST
```

```sql
-- Run PUT in Snowflake CLI or another supported client, NOT Snowsight worksheets.
-- The local path must exist on the machine running the client.
PUT file://C:/snowflake-lab/customer.csv
@CUSTOMER_STAGE AUTO_COMPRESS=TRUE;

LIST @CUSTOMER_STAGE;

SELECT METADATA$FILENAME, METADATA$FILE_ROW_NUMBER,
       $1,$2,$3
FROM @CUSTOMER_STAGE
  (FILE_FORMAT => 'CUSTOMER_CSV_FORMAT');
```

Validate the source types before loading. `VALIDATION_MODE` is not supported for COPY statements that transform staged data; use a staged-file query with `TRY_TO_NUMBER` and review bad rows first:

```sql
SELECT METADATA$FILENAME, METADATA$FILE_ROW_NUMBER, $1 AS CUSTOMER_ID_RAW
FROM @CUSTOMER_STAGE (FILE_FORMAT => 'CUSTOMER_CSV_FORMAT')
WHERE $1 IS NOT NULL AND TRY_TO_NUMBER($1) IS NULL;
```

When this returns no rows, run the transformed COPY (without `VALIDATION_MODE`):

```sql
COPY INTO RAW_CUSTOMER (
  CUSTOMER_ID,CUSTOMER_NAME,REGION,
  SOURCE_FILE,SOURCE_ROW_NUMBER,INGESTED_AT
)
FROM (
  SELECT $1::NUMBER,$2::VARCHAR,$3::VARCHAR,
         METADATA$FILENAME,METADATA$FILE_ROW_NUMBER,
         CURRENT_TIMESTAMP()
  FROM @CUSTOMER_STAGE
)
FILE_FORMAT=(FORMAT_NAME='CUSTOMER_CSV_FORMAT')
ON_ERROR='ABORT_STATEMENT';
```

After COPY succeeds, verify:

```sql
SELECT SOURCE_FILE, COUNT(*) AS ROW_COUNT,
       MIN(SOURCE_ROW_NUMBER), MAX(SOURCE_ROW_NUMBER)
FROM RAW_CUSTOMER
GROUP BY SOURCE_FILE;
```

Rerun the **COPY statement only** without FORCE to observe file-level load tracking; do not rerun the DDL or upload a renamed duplicate. Avoid FORCE even in the lab unless you intentionally want to demonstrate duplicates and are prepared to reset the lab. Never use FORCE as a routine retry strategy.

## 17. Cleanup

**Destructive and optional.** Only execute after verifying exclusive lab ownership, that reconciliation is complete, and that staged files are no longer needed for replay. A broad `REMOVE` is intentionally omitted. Dropping an internal stage removes its staged files. **Do not drop an existing shared warehouse**; drop the optional tutorial warehouse only if this lab created it and no other workload uses it.

```sql
SELECT CURRENT_ACCOUNT_NAME(), CURRENT_ROLE(), CURRENT_DATABASE(), CURRENT_SCHEMA();
LIST @SNOWFLAKE_TUTORIAL.COPY_LAB.CUSTOMER_STAGE;

-- Execute only for lab-created, unshared objects:
DROP TABLE IF EXISTS SNOWFLAKE_TUTORIAL.COPY_LAB.RAW_CUSTOMER;
DROP STAGE IF EXISTS SNOWFLAKE_TUTORIAL.COPY_LAB.CUSTOMER_STAGE;
DROP FILE FORMAT IF EXISTS SNOWFLAKE_TUTORIAL.COPY_LAB.CUSTOMER_CSV_FORMAT;

-- Optional, only if this lab created the warehouse:
-- DROP WAREHOUSE IF EXISTS TUTORIAL_INGEST_WH;
```

## Worked validation, load evidence, and replay decision

After a **single** successful upload and COPY, run:

```sql
SELECT COUNT(*) AS LOADED_ROWS,
       COUNT(DISTINCT CUSTOMER_ID) AS DISTINCT_CUSTOMER_IDS,
       COUNT(DISTINCT SOURCE_FILE) AS SOURCE_FILES,
       COUNT_IF(CUSTOMER_ID IS NULL) AS INVALID_IDS
FROM SNOWFLAKE_TUTORIAL.COPY_LAB.RAW_CUSTOMER;

SELECT CUSTOMER_ID, CUSTOMER_NAME, REGION,
       SOURCE_FILE, SOURCE_ROW_NUMBER
FROM SNOWFLAKE_TUTORIAL.COPY_LAB.RAW_CUSTOMER
ORDER BY CUSTOMER_ID;
```

**Expected:** Four loaded rows, four distinct customer IDs, one source file, and zero invalid IDs. Names and regions should match the synthetic CSV. Source row numbers reflect the physical source file (including the header), not necessarily sequential target row numbers.

### Inspect recent COPY activity

```sql
SELECT FILE_NAME, STATUS, ROW_COUNT, ERROR_COUNT, LAST_LOAD_TIME
FROM TABLE(
    SNOWFLAKE_TUTORIAL.INFORMATION_SCHEMA.COPY_HISTORY(
        TABLE_NAME => 'SNOWFLAKE_TUTORIAL.COPY_LAB.RAW_CUSTOMER',
        START_TIME => DATEADD('day', -1, CURRENT_TIMESTAMP())
    )
)
ORDER BY LAST_LOAD_TIME DESC;
```

This query requires appropriate privileges and is limited to recent history. It is an **observability check**, not a permanent audit ledger. Capture the immediate COPY command output and query ID as part of a production batch record.

### Replay decision tree

1. **Zero rows loaded:** Confirm stage LIST, filename/pattern, source-file arrival, and whether the file already appears in COPY history.
2. **Malformed source rows:** Identify exact file and row using metadata; quarantine or correct the source and obtain a new approved file.
3. **Partial or failed load:** Reconcile the COPY result and target state before retrying. Confirm the configured `ON_ERROR` semantics.
4. **Business duplicates:** Check target business keys and durable batch/file ledger. A new filename or `FORCE=TRUE` can defeat file-level deduplication.
5. **Controlled replay:** Define how previously loaded rows will be removed, merged, or superseded; obtain approval and validate before exposing curated data.

### Production acceptance checklist

- Expected files and row counts reconciled with COPY results and target tables.
- Invalid conversions and rejected rows counted and investigated.
- Source filename and source row lineage retained for traceability.
- Duplicate business keys detected independently of COPY metadata.
- Query ID, role, warehouse, batch ID, and error status captured.
- Recovery/replay plan and retention policy approved.
- Warehouse cost and load throughput reviewed against workload baselines.
- Sensitive records handled under classification and least-privilege controls.

## Review and execution status

- **Content:** Expanded implementation rationale, validation, history, replay, and production safeguards.
- **SQL:** Static review only; no COPY, PUT, warehouse creation, or cleanup executed.
- **Production readiness:** Requires environment-specific permission, file-format, performance, and recovery testing.

## Production takeaways
1. LIST and stage-query before COPY troubleshooting.
2. Capture source filename/row lineage.
3. Validate types before large loads.
4. COPY file history is not business deduplication.
5. FORCE is a controlled replay operation.
6. ON_ERROR must align with data-quality policy.
7. Reconcile source, loaded, rejected, filtered, and duplicate counts.
8. Keep ingestion idempotent and replayable.
9. Retain source data according to recovery requirements.
10. Tune based on evidence, not warehouse size alone.

## Technical references

Official Snowflake documentation supporting this chapter:

- COPY INTO table syntax, validation, FORCE, and load behavior: https://docs.snowflake.com/en/sql-reference/sql/copy-into-table
- Bulk loading workflow: https://docs.snowflake.com/en/user-guide/data-load-bulk
- VALIDATE table function: https://docs.snowflake.com/en/sql-reference/functions/validate
- COPY_HISTORY table function and recent load history: https://docs.snowflake.com/en/sql-reference/functions/copy_history
- Source-file metadata columns: https://docs.snowflake.com/en/user-guide/querying-metadata
