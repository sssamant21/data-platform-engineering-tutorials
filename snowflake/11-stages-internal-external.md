# 11 — Stages — Internal & External

**Status:** CANONICAL  
**Part:** 3 — Data Loading & Unloading  
**Batch:** 11–15

## Goal
Understand Snowflake stages as the file-access boundary for bulk loading and unloading, including internal/user/table/named stages, external stages, storage integrations, security, lineage, operations, and troubleshooting.

## Learning objectives and prerequisites

By the end of this chapter, you should be able to distinguish user, table, and named internal stages from external stages; explain why stages and file formats are separate objects; create and inspect an isolated named stage; upload and preview a synthetic CSV file; and troubleshoot storage integration, authorization, and file-format issues.

**Prerequisites:** Chapters 01–10; basic SQL; a dedicated non-production Snowflake account; an exclusively lab-owned schema; a role authorized to create stages/file formats; and a warehouse for staged-file SELECT queries. The `PUT` exercise requires a supported local client such as Snowflake CLI or a supported driver. **Do not run PUT in a Snowsight SQL worksheet**; it is not supported there. Live Snowflake execution remains deferred.

**Implementation flow:** Confirm environment and object ownership → create the file format → create the named internal stage → upload a small synthetic CSV from a supported client → LIST files → preview staged rows → validate parsing and metadata → perform narrowly scoped cleanup.

## 1. Stage fundamentals
A stage identifies files that Snowflake can load or unload.

```text
Source files -> Stage -> File format -> COPY INTO -> Table
Table/query  -> COPY INTO <location> -> Stage -> Consumer
```

Named stages are schema objects. Internal stages store files in Snowflake-managed storage; external stages reference S3, Azure, or GCS.

## 2. Internal stage types
Snowflake supports user, table, and named internal stages.

```sql
LIST @~;                  -- current user's stage
LIST @%CUSTOMER;          -- CUSTOMER table stage
CREATE STAGE CUSTOMER_STAGE;
LIST @CUSTOMER_STAGE;     -- named internal stage
```

User stages are convenient for individual/ad-hoc work. Table stages are tied to a table. Named stages are usually clearer for shared production pipelines because they are explicit securable objects.

## 3. Named internal stage
```sql
CREATE STAGE RAW_CUSTOMER_STAGE; -- first-run example only; verify name is unused
SHOW STAGES LIKE 'RAW_CUSTOMER_STAGE';
DESC STAGE RAW_CUSTOMER_STAGE;
LIST @RAW_CUSTOMER_STAGE;
```

Use path prefixes to separate domains or flows:

```sql
LIST @RAW_CUSTOMER_STAGE/inbound/;
LIST @RAW_CUSTOMER_STAGE/archive/;
```

Avoid recreating a production stage casually. `CREATE OR REPLACE` is destructive for an internal stage because it can delete its staged files, and object replacement can disrupt dependencies. Prefer planned, reviewed alterations when appropriate.

## 4. PUT and REMOVE
Local files can be uploaded to internal stages from a client that supports `PUT` (for example Snowflake CLI or supported drivers). **The command cannot be run in a Snowsight worksheet.** Use cloud-native tools to upload to an external stage's bucket/container:

```sql
PUT file://C:/snowflake-lab/customer.csv
@RAW_CUSTOMER_STAGE
AUTO_COMPRESS=TRUE;
```

Verify before deletion:

```sql
LIST @RAW_CUSTOMER_STAGE;
-- First inspect LIST output and use the exact staged object name.
-- Example only, if LIST confirms this exact path:
REMOVE @RAW_CUSTOMER_STAGE/customer.csv.gz;
LIST @RAW_CUSTOMER_STAGE;
```

Do not run broad REMOVE operations until load status, replay requirements, and retention are known. Dropping an internal named stage purges its staged files; dropping an external stage does not delete objects in the external cloud location.

## 5. External stages
External stages reference cloud object storage.

```text
Snowflake -> External Stage -> Storage Integration -> Cloud IAM -> S3/Azure/GCS
```

Examples:

```sql
CREATE STAGE CUSTOMER_S3_STAGE
  URL='s3://company-data/customer/'
  STORAGE_INTEGRATION=CUSTOMER_S3_INT;

CREATE STAGE CUSTOMER_AZURE_STAGE
  URL='azure://account.blob.core.windows.net/container/customer/'
  STORAGE_INTEGRATION=CUSTOMER_AZURE_INT;

CREATE STAGE CUSTOMER_GCS_STAGE
  URL='gcs://company-data/customer/'
  STORAGE_INTEGRATION=CUSTOMER_GCS_INT;
```

For recurring protected-storage access, prefer storage integrations/cloud-native identity over long-lived credentials embedded in SQL. **These are illustrative placeholders, not runnable commands:** each referenced integration must exist, be enabled, and permit the target URL, and cloud-side IAM/trust must be configured first.

## 6. Least privilege and path design
Restrict access to the narrowest practical bucket/container/prefix. Separate DEV, STAGING, and PROD locations and avoid one unrestricted stage for unrelated domains.

```text
customer/inbound/
customer/archive/
claims/inbound/
claims/archive/
```

Document owner, source system, storage location, consumer pipeline, classification, retention, and replay policy.

## 7. File formats on stages
A stage can reference a named file format:

```sql
CREATE FILE FORMAT CUSTOMER_CSV_FORMAT
  TYPE=CSV
  FIELD_DELIMITER=','
  SKIP_HEADER=1
  FIELD_OPTIONALLY_ENCLOSED_BY='"';

CREATE STAGE CUSTOMER_CSV_STAGE
  FILE_FORMAT=(FORMAT_NAME='CUSTOMER_CSV_FORMAT');
```

Named formats improve reuse and change control. File-format options can also be supplied directly by stage queries or COPY commands.

## 8. Query staged files before loading

**Why:** A staged-file SELECT confirms that the location, file format, and parsing logic work before a COPY changes target data. It does not replace load-history checks or target-row reconciliation. A running warehouse and appropriate privileges are required.

```sql
SELECT
  METADATA$FILENAME,
  METADATA$FILE_ROW_NUMBER,
  $1,$2,$3
FROM @CUSTOMER_STAGE
  (FILE_FORMAT => 'CUSTOMER_CSV_FORMAT')
LIMIT 100;
```

For JSON:

```sql
SELECT
  METADATA$FILENAME,
  $1:patient_id::NUMBER AS patient_id,
  $1:name::VARCHAR AS patient_name
FROM @PATIENT_STAGE
  (FILE_FORMAT => 'PATIENT_JSON_FORMAT');
```

Stage queries isolate storage/parsing problems before COPY is involved.

## 9. Lineage
Persist source metadata when operational traceability matters:

```sql
CREATE TABLE RAW_CUSTOMER (
  CUSTOMER_ID VARCHAR,
  CUSTOMER_NAME VARCHAR,
  REGION VARCHAR,
  SOURCE_FILE VARCHAR,
  SOURCE_FILE_ROW_NUMBER NUMBER,
  INGESTED_AT TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP()
);
```

Source-file lineage answers which file/row produced a bad record and supports targeted replay.

## 10. RBAC
Named stages are securable objects. Use dedicated ingestion/operations roles, database/schema USAGE, warehouse USAGE where required, and only the stage privileges needed. Do not use ACCOUNTADMIN for routine ingestion.

## 11. Inventory and inspection
```sql
SHOW STAGES IN ACCOUNT;
DESC STAGE RAW_DB.INGESTION.CUSTOMER_STAGE;

SELECT GET_DDL(
  'STAGE',
  'RAW_DB.INGESTION.CUSTOMER_STAGE'
);
```

Use fully qualified stage names in production jobs to reduce dependence on session context.

## 12. External-stage troubleshooting
Use this sequence:

```text
Correct account/role?
 -> stage exists?
 -> DESC STAGE
 -> correct URL/prefix?
 -> DESC INTEGRATION
 -> allowed location?
 -> cloud IAM/trust?
 -> encryption-key access?
 -> network/storage policy?
 -> LIST works?
 -> staged file query works?
```

Useful context:

```sql
SELECT CURRENT_ACCOUNT_NAME(), CURRENT_REGION(), CURRENT_USER(),
       CURRENT_ROLE(), CURRENT_WAREHOUSE(),
       CURRENT_DATABASE(), CURRENT_SCHEMA();
```

If LIST fails, fix stage/storage access before debugging COPY.

## 13. File lifecycle and replay
Define what happens after successful ingestion:

```text
Inbound -> Load -> Validate -> Reconcile -> Archive/retain -> Delete after policy
```

A staged source can be a recovery asset. Do not delete it before reconciliation and the approved replay window.

## 14. Production architecture
```text
Source -> Cloud storage -> External stage -> COPY/Snowpipe
       -> RAW -> Validation -> STAGING -> CURATED
```

Separate transport from business transformation. RAW-first designs improve traceability and replayability.

## 15. Hands-on lab

### Preflight and expected scope

This is a **first-run-only** exercise with synthetic CSV data. Use an isolated account and confirm that `SNOWFLAKE_TUTORIAL.STAGES` is owned by this lab. `CREATE DATABASE IF NOT EXISTS` and `CREATE SCHEMA IF NOT EXISTS` do not establish exclusive ownership. If `CUSTOMER_STAGE` or `CUSTOMER_CSV_FORMAT` already exists, **stop** and choose another namespace; never replace it to make the lab work.

After the schema exists, run these read-only checks:

```sql
SELECT CURRENT_ACCOUNT_NAME(), CURRENT_ROLE(), CURRENT_WAREHOUSE(),
       CURRENT_DATABASE(), CURRENT_SCHEMA();
SHOW STAGES IN SCHEMA SNOWFLAKE_TUTORIAL.STAGES;
SHOW FILE FORMATS IN SCHEMA SNOWFLAKE_TUTORIAL.STAGES;
```

The following DDL creates objects only after name conflicts and ownership have been checked:

```sql
CREATE DATABASE IF NOT EXISTS SNOWFLAKE_TUTORIAL;
CREATE SCHEMA IF NOT EXISTS SNOWFLAKE_TUTORIAL.STAGES;
USE DATABASE SNOWFLAKE_TUTORIAL;
USE SCHEMA STAGES;

CREATE FILE FORMAT CUSTOMER_CSV_FORMAT
  TYPE=CSV
  FIELD_DELIMITER=','
  SKIP_HEADER=1
  FIELD_OPTIONALLY_ENCLOSED_BY='"'
  NULL_IF=('NULL','\\N');

CREATE STAGE CUSTOMER_STAGE
  FILE_FORMAT=(FORMAT_NAME='CUSTOMER_CSV_FORMAT');

DESC STAGE CUSTOMER_STAGE;
LIST @CUSTOMER_STAGE;
LIST @~;
```

Create `C:\snowflake-lab\customer.csv`:

```text
customer_id,customer_name,region
1,Alice,EAST
2,Bob,WEST
3,Carol,SOUTH
```

Upload **from Snowflake CLI or another supported local client**, not a Snowsight worksheet. The example Windows path must exist on the machine running the client. With `AUTO_COMPRESS=TRUE`, expect a gzip-compressed staged file:

```sql
PUT file://C:/snowflake-lab/customer.csv
@CUSTOMER_STAGE
AUTO_COMPRESS=TRUE;

LIST @CUSTOMER_STAGE;

SELECT METADATA$FILENAME, METADATA$FILE_ROW_NUMBER,
       $1,$2,$3
FROM @CUSTOMER_STAGE
  (FILE_FORMAT => 'CUSTOMER_CSV_FORMAT');
```

Validate numeric IDs:

```sql
SELECT $1, TRY_TO_NUMBER($1) AS CUSTOMER_ID
FROM @CUSTOMER_STAGE
  (FILE_FORMAT => 'CUSTOMER_CSV_FORMAT');
```

## 16. Cleanup

**Destructive operations — optional.** Run only after confirming the stage and format were created by this lab and are not referenced by other processes. `DROP STAGE` for an internal stage removes the staged files; do not issue a broad `REMOVE @CUSTOMER_STAGE`. A failed or incomplete load is not a reason to discard source files.

```sql
SELECT CURRENT_ACCOUNT_NAME(), CURRENT_ROLE(), CURRENT_DATABASE(), CURRENT_SCHEMA();
LIST @SNOWFLAKE_TUTORIAL.STAGES.CUSTOMER_STAGE;

-- Run only after verifying exclusive lab ownership and replay is unnecessary:
DROP STAGE IF EXISTS SNOWFLAKE_TUTORIAL.STAGES.CUSTOMER_STAGE;
DROP FILE FORMAT IF EXISTS SNOWFLAKE_TUTORIAL.STAGES.CUSTOMER_CSV_FORMAT;
```

Never drop a shared database or schema as part of this exercise.

Never run broad REMOVE/DROP commands against shared production stages.

## 17. Production checklist
- Stage type, owner, source, and consumer documented.
- Storage integration/cloud identity used where appropriate.
- Cloud path and permissions follow least privilege.
- DEV/STAGING/PROD are isolated.
- File format and schema contract are documented.
- Source filename/row lineage captured where useful.
- File retention and replay policy defined.
- Stage access is monitored.
- Recovery procedure is tested.

## Worked validation and expected evidence

After the upload, use the following **read-only** checks in the same authorized environment:

```sql
LIST @SNOWFLAKE_TUTORIAL.STAGES.CUSTOMER_STAGE;

SELECT
    METADATA$FILENAME AS SOURCE_FILE,
    METADATA$FILE_ROW_NUMBER AS SOURCE_ROW_NUMBER,
    TRY_TO_NUMBER($1) AS CUSTOMER_ID,
    $2::VARCHAR AS CUSTOMER_NAME,
    $3::VARCHAR AS REGION
FROM @SNOWFLAKE_TUTORIAL.STAGES.CUSTOMER_STAGE
    (FILE_FORMAT => 'SNOWFLAKE_TUTORIAL.STAGES.CUSTOMER_CSV_FORMAT')
ORDER BY SOURCE_ROW_NUMBER;
```

**Expected after a single successful upload:** One staged `customer.csv.gz` file (name may include a path prefix) and **three data rows**: (1, Alice, EAST), (2, Bob, WEST), and (3, Carol, SOUTH). The CSV header is skipped. `METADATA$FILE_ROW_NUMBER` refers to the physical source-file row position; do not assume it starts at 1 for the first data record when a header is present.

```sql
SELECT
    COUNT(*) AS PARSED_ROWS,
    COUNT_IF(TRY_TO_NUMBER($1) IS NULL) AS INVALID_CUSTOMER_IDS
FROM @SNOWFLAKE_TUTORIAL.STAGES.CUSTOMER_STAGE
    (FILE_FORMAT => 'SNOWFLAKE_TUTORIAL.STAGES.CUSTOMER_CSV_FORMAT');
```

**Expected:** `PARSED_ROWS = 3` and `INVALID_CUSTOMER_IDS = 0`. If the stage contains other files, these counts may differ; use an isolated stage or a specific file path/prefix to make validation deterministic.

### External-stage implementation sequence (conceptual)

For an S3, Azure Blob, or GCS stage, first have an authorized cloud/security administrator establish the integration and cloud-side identity trust. Confirm that the integration's allowed locations include only the approved bucket/container prefix, then create the external stage using the correct URL and integration. Test `DESC STAGE`, `LIST`, and a staged-file SELECT with a least-privileged ingestion role. `PUT` does **not** upload into external stages; use the cloud provider's upload mechanism.

### Production operations and troubleshooting

- **LIST fails:** Verify current role, stage privileges, stage URL, storage integration, allowed locations, cloud IAM/trust, and KMS access.
- **LIST succeeds but SELECT fails:** Check warehouse availability, file-format settings, encoding, compression, CSV header/quoting, and unexpected column counts.
- **Unexpected row counts:** Inspect duplicate uploads, path prefixes, source header handling, and parsing errors before running COPY.
- **Sensitive data:** Keep PHI/PII out of tutorials; apply classification, least privilege, encryption, retention, and audit requirements.
- **Recovery:** Record source file name and row number; retain files until ingestion reconciliation and the approved replay period are complete.
- **Cost:** Review internal-stage storage duration, external cloud storage/requests, warehouse compute for file queries, and lifecycle policies.
- **Change control:** Do not casually `CREATE OR REPLACE` stages, rotate integration identities without validation, or delete staged files that may be needed for replay.

## Review and execution status

- **Documentation:** Expanded with architecture rationale, safe implementation, validation, expected results, and operational troubleshooting.
- **SQL:** Static review only; no PUT, cloud integration, staged-file query, or cleanup was executed.
- **Production approval:** Requires account-specific role review, cloud integration configuration, data classification, and recovery validation.

## Production takeaways
1. A stage answers where files are; a file format answers how to parse them.
2. Prefer named stages for governed shared pipelines.
3. Prefer storage integrations to embedded long-lived credentials.
4. LIST is an early troubleshooting command.
5. Query staged files before changing target tables.
6. Preserve lineage and replayability.
7. Treat external stages as cloud-security boundaries.
8. Verify exact environment and role before incident changes.

## Technical references

Official Snowflake documentation for the commands and behavior used in this chapter:

- CREATE STAGE, internal/external stage definitions, and replacement considerations: https://docs.snowflake.com/en/sql-reference/sql/create-stage
- LIST staged files: https://docs.snowflake.com/en/sql-reference/sql/list
- PUT, supported clients, and internal-stage uploads: https://docs.snowflake.com/en/sql-reference/sql/put
- Querying staged data: https://docs.snowflake.com/en/user-guide/querying-stage
- Metadata columns and source-file lineage: https://docs.snowflake.com/en/user-guide/querying-metadata
