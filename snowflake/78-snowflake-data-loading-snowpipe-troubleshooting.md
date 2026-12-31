# Chapter 78 — Snowflake Data Loading / Snowpipe Troubleshooting

## 78.1 Locate the first missing handoff

Use this runbook for file-based Snowpipe and bulk COPY into ordinary tables. For streaming ingestion see §78.117. Start with the source manifest and follow one batch through storage, stage visibility, load history, target rows and consumer availability.

Verify account and role with [Chapter 75](75-snowflake-production-administration-runbook.md). Replace angle-bracket placeholders with verified values. DAP names are illustrative incident objects. LAB_DB examples require separate synthetic fixtures. Restrict access to filenames, rejected records and error details.

**Execution boundary.** Start with read-only diagnostics. Section 78.25 loads a disposable lab table. Section 78.40 independently queues a pipe recovery. Do not run these operations against the same files. Production recovery needs an approved manifest, a recovery owner, a rollback plan and confirmation that competing writers cannot duplicate work.

## 78.2 Choose the next check

| First missing evidence | Investigate | Hold off on |
| --- | --- | --- |
| Expected object absent | Producer completion and upload receipt, §§78.5–8 | Restarting a pipe |
| Object exists but LIST misses it | Stage URL, relative path and access, §§78.10–17 | Changing parsing options |
| Visible object, no load attempt | Event delivery, pipe state and history coverage, §§78.35–47 | Assuming the file is safe to replay |
| Failed or partial load | Error evidence and committed rows, §§78.47–57 | Refreshing a processed file |
| Target reconciled, consumer stale | Downstream transformations and caches, §§78.68–73 | Reloading the landing table |
| Uncertain replay outcome | Manifest and key reconciliation, §§78.109–110 | Starting a second recovery job |

## 78.3 Capture Scope

Record environment, pipeline, source system, storage location, stage,
pipe, target table, expected file, expected/actual arrival,
expected/actual rows, incident start, and customer impact.

## 78.4 Patient360 incident

A synthetic Patient360 export is due in cloud storage at 14:05 UTC on October 7, 2026. At 14:30 UTC the consumer still lacks the batch in DAP.L2.EMPI. The expected object is `2026/10/07/empi_20261007_1400.csv` relative to the DAP.L1.EMPI_STAGE root. DAP.L1.EMPI_PIPE loads DAP.L1.EMPI. A separate transformation populates L2. See §§78.92–101 for the investigation.

## 78.5 Do Not Start with Snowpipe

First verify that the expected source file actually exists. A missing
source file cannot be fixed by restarting or recreating Snowpipe.

## 78.6 Source Questions

Was the file generated, uploaded, complete, named correctly, delivered
to the expected prefix/path, overwritten, or delivered late?

## 78.7 Storage Validation

Verify the object exists in the expected bucket/container, prefix,
folder, region, account, and environment.

## 78.8 Common Path Problem

Expected `prod/empi/2026/10/07/file.csv` but actual path is
`prod/empi/2026/10/7/file.csv`. Small path differences can prevent
expected ingestion.

## 78.9 Snowflake Stage

A stage provides Snowflake access to files used for loading. Stages can
be internal, external, table, or user stages.

## 78.10 Locate the expected object

```sql
LIST @DAP.L1.EMPI_STAGE/2026/10/07/empi_20261007_1400.csv;
```

The path is a prefix. Match the complete returned object name, size and modification time against the manifest. Confirm the storage version or checksum with the producer. An object-store ETag is not always a content checksum.

## 78.11 Inspect adjacent deliveries

```sql
LIST @DAP.L1.EMPI_STAGE/2026/10/07/;
```

Use the narrowest relevant prefix. Check the stage root before appending date folders. If adjacent objects appear but the expected one does not, compare case, zero padding, compression suffix and object version.

## 78.12 Expected File

If the expected file is not visible, investigate storage path, storage
integration, credentials/permissions, stage URL, encryption, and
environment before troubleshooting COPY or Snowpipe.

## 78.13 Review the stage configuration

```sql
DESC STAGE DAP.L1.EMPI_STAGE;
```

Compare the configured URL, storage integration, encryption and file format with the deployment record. Successful listing under the operator role does not establish that the pipe owner can read and decrypt the object.

## 78.14 Storage Integration

External stages commonly rely on storage integrations. Review the
configured integration when stage access fails.

## 78.15 Inspect the storage integration

```sql
DESC STORAGE INTEGRATION <STORAGE_INTEGRATION_NAME>;
```

Use an authorized role. Check enabled state and allowed or blocked locations. Keep cloud identity details in restricted evidence.

## 78.16 Stage Access Failure

Typical symptoms include access denied, authorization failure, file not
found, inability to list the stage, or inability to read an object.

## 78.17 Access Investigation

Validate storage integration, cloud IAM role/identity, bucket/container
policy, object permissions, stage URL, allowed locations, encryption
configuration, and environment.

## 78.18 File Format Problems

A file can exist and still fail because its contents do not match the
configured format.

## 78.19 List candidate file formats

```sql
SHOW FILE FORMATS IN SCHEMA DAP.L1;
```

## 78.20 Verify the effective format

```sql
DESC FILE FORMAT DAP.L1.EMPI_CSV_FORMAT;
```

Read the actual COPY definition. If it specifies different options, reproduce those settings in the lab. Compare header handling, quoting, delimiters, null markers, encoding and column order with the source contract.

## 78.21 Common CSV Problems

Wrong delimiter, unexpected quotes, embedded delimiters, header
mismatch, escape/newline problems, invalid encoding, or wrong column
count.

## 78.22 Common JSON Problems

Malformed JSON, unexpected arrays, schema evolution, invalid characters,
oversized records, unexpected nesting, and mixed data types.

## 78.23 Common Parquet Problems

Unexpected schema, type changes, corrupt files, producer changes, or
nested structure changes.

## 78.24 Validate a synthetic file without loading rows

Prepare an isolated, unwatched stage LAB_DB.L1.EMPI_TEST_STAGE, an empty disposable table LAB_DB.L1.EMPI_TEST with columns EVENT_ID NUMBER(10,0), STATUS VARCHAR and AMOUNT_CENTS NUMBER(12,0), and a named CSV format LAB_DB.L1.EMPI_CSV_FORMAT with comma delimiters and SKIP_HEADER = 1. Use a separate lab warehouse. Stage this uncompressed UTF-8 file as `empi_sample.csv` at the root using an approved upload method.

```csv
EVENT_ID,STATUS,AMOUNT_CENTS
101,ACTIVE,1250
102,ACTIVE,750
103,VOID,500
```

```sql
LIST @LAB_DB.L1.EMPI_TEST_STAGE/empi_sample.csv;

COPY INTO LAB_DB.L1.EMPI_TEST
FROM @LAB_DB.L1.EMPI_TEST_STAGE
FILES = ('empi_sample.csv')
FILE_FORMAT = (FORMAT_NAME = 'LAB_DB.L1.EMPI_CSV_FORMAT')
VALIDATION_MODE = RETURN_ERRORS;
```

Verify the exact file first. Expect no error rows and no target changes. A missing file or an empty source cannot establish correctness. Validation mode excludes SELECT transformations, MATCH_BY_COLUMN_NAME and Iceberg targets. It does not evaluate CHECK constraints. Test those separately on disposable objects. Restrict validation output.

## 78.25 Optional lab load and acceptance check

Only after §78.24 succeeds, verify that the lab table is empty and the file has no earlier load history for this target. Run this write once. Save the COPY query ID and per-file outcome.

```sql
COPY INTO LAB_DB.L1.EMPI_TEST
FROM @LAB_DB.L1.EMPI_TEST_STAGE
FILES = ('empi_sample.csv')
FILE_FORMAT = (FORMAT_NAME = 'LAB_DB.L1.EMPI_CSV_FORMAT')
ON_ERROR = ABORT_STATEMENT;
```

```sql
SELECT COUNT(*) AS rows_loaded, COUNT(DISTINCT event_id) AS distinct_events,
       SUM(amount_cents) AS total_cents,
       SUM(CASE WHEN status = 'ACTIVE' THEN amount_cents ELSE 0 END) AS active_cents
FROM LAB_DB.L1.EMPI_TEST;
```

Expect 3 rows, 3 distinct keys, 2,500 total cents and 2,000 active cents. Compare each record with the fixture as well. On a timeout or skipped file, inspect history before another attempt. Retire the isolated fixture through the lab cleanup process.

## 78.26 Why Load History Matters

Load history helps determine whether a file loaded successfully,
partially loaded, failed, was skipped, or was previously loaded.

## 78.27 Match an expected object to load history

Use the actual relative FILE_NAME recorded for the target. The example assumes the October 7 incident is being investigated within the function’s 14-day window. Replace the dates when rehearsing with a recent batch.

```sql
SELECT file_name, pipe_name, pipe_received_time, last_load_time, status,
       row_parsed, row_count, error_count,
       DATEDIFF('second', pipe_received_time, last_load_time) AS pipe_seconds
FROM TABLE(DAP.INFORMATION_SCHEMA.COPY_HISTORY(
    TABLE_NAME => 'DAP.L1.EMPI',
    START_TIME => TO_TIMESTAMP_LTZ('2026-10-07 13:45:00 +00:00'),
    END_TIME => TO_TIMESTAMP_LTZ('2026-10-07 14:30:00 +00:00')
))
WHERE file_name = '2026/10/07/empi_20261007_1400.csv'
ORDER BY last_load_time DESC;
```

The receipt time is NULL for bulk COPY. Check path normalization, role visibility and time bounds if no row appears. Aborted bulk statements can be absent. Use their query IDs and COPY responses. Dropping or recreating a pipe or table can remove relevant history from this function. For older evidence, Account Usage COPY_HISTORY covers 365 days and usually lags up to two hours, sometimes up to two days on low-activity tables.

## 78.28 Important Load Fields

Review file name, stage location, load time, status, rows parsed, rows
loaded, errors, and first error as available.

## 78.29 Failure Categories

Parsing, type conversion, column mismatch, corruption, access, file
format, target constraints, and transformation SQL.

## 78.30 ON_ERROR

Do not change `ON_ERROR` merely to make a pipeline appear successful. Bulk COPY defaults to ABORT_STATEMENT; Snowpipe defaults to SKIP_FILE. CONTINUE can partially load files and needs rejected-row reconciliation. Pipe definitions cannot use ABORT_STATEMENT, FORCE, FILES or VALIDATION_MODE.

## 78.31 Error-Handling Warning

Understand what rows failed, how many failed, why they failed, and
whether missing rows are acceptable before changing error behavior.

## 78.32 Successful COPY Does Not Guarantee Correct Data

Validate row count, key count, null rate, duplicate count, date range,
expected partitions, and business totals.

## 78.33 Snowpipe

Snowpipe provides continuous file ingestion as files become available
for loading.

## 78.34 Identify how the file is submitted

For cloud auto-ingest, an object event reaches a configured notification channel. Snowpipe matches the path and schedules a load. For REST-based file submission, check the submitting client and file list instead. Both paths require target validation after processing.

## 78.35 Scope the pipe inventory

```sql
SHOW PIPES IN SCHEMA DAP.L1;
```

## 78.36 Check the exact pipe definition

```sql
DESC PIPE DAP.L1.EMPI_PIPE;
```

Verify the target, stage, FROM path, PATTERN, file format and error policy. Compare the notification channel or integration with the configured cloud destination. Confirm the owner role still has the required privileges.

## 78.37 Read selected pipe status fields

```sql
WITH health AS (
    SELECT PARSE_JSON(SYSTEM$PIPE_STATUS('DAP.L1.EMPI_PIPE')) AS info
)
SELECT info:executionState::STRING AS pipe_state,
       info:pendingFileCount::NUMBER AS pending_files,
       info:oldestFileTimestamp::STRING AS oldest_pending,
       info:lastReceivedMessageTimestamp::STRING AS last_received,
       info:lastForwardedMessageTimestamp::STRING AS last_forwarded,
       info:lastIngestedTimestamp::STRING AS last_ingested
FROM health;
```

## 78.38 Interpret status conservatively

Use a role with MONITOR or OWNERSHIP on the pipe. Compare at least two samples. Rising backlog and an aging oldest file warrant investigation. Recent receipt without forwarding suggests a matching or routing problem. Missing fields may be inapplicable. Aggregate timestamps, RUNNING state and zero pending files cannot establish what happened to one specific object.

## 78.39 Handle a paused or stale pipe

Find the pause reason and owner before resuming. Notifications can expire during a pause longer than 14 days. For staleness or ownership changes during a pause, use the approved recovery procedure in the pipe management guide. Reconcile the entire gap independently. Recreating the pipe discards its processed-file metadata and can expose previously loaded files to replay.

## 78.40 Recover a missed notification

**Separate authorized action.** REFRESH can queue eligible files staged in the last seven days. It checks both pipe and table load metadata. A file recorded as failed by the pipe counts as processed. Follow §78.50 for that case.

Use a dedicated recovery pipe and target with a controlled source prefix. Verify that every object matching the prefix belongs to the approved manifest. Stop if new arrivals could expand the scope. PREFIX is appended to the pipe’s FROM location. MODIFIED_AFTER narrows eligibility by modification time. Replace both placeholders before execution.

```sql
ALTER PIPE <LAB_DB>.<LAB_SCHEMA>.<RECOVERY_PIPE> REFRESH
  PREFIX = '<verified-relative-prefix>/'
  MODIFIED_AFTER = '<verified-ISO-8601-cutoff-with-offset>';
```

For a recently recreated pipe, establish a verified cutoff from the old pipe’s pause or last ingestion and reconcile the boundary files before proceeding. On S3, REFRESH can evaluate PATTERN against the full bucket-relative path. Check both that path and the normal ingestion match. The command queues work asynchronously. Verify history, exact target keys and the next automatic delivery. Never schedule REFRESH as a substitute for event delivery.

## 78.41 Verify refresh authority

Before a non-owner initiates refresh, check the permission set against the [Snowpipe management reference](https://docs.snowflake.com/en/user-guide/data-load-snowpipe-manage): the parent database and schema must be accessible; the role needs pipe OPERATE, target INSERT, and USAGE for a referenced named file format. Stage privileges depend on stage type: external stages require USAGE; internal stages require READ. If any required grant is missing, hand the operation to an authorized operator.

## 78.42 Auto-Ingest Dependency

Automatic Snowpipe ingestion depends on cloud event notification
configuration. If a file exists, the stage sees it, and the pipe is
configured but the file does not load, investigate notification
delivery.

## 78.43 Trace a notification

Match the object version and UTC upload time to the provider event ID. Check subscription filters, delivery outcome and destination against the pipe definition. Compare event, pipe receipt and load timestamps without assuming that the latest notification belongs to this object.

## 78.44 Event Failure Symptoms

If files are visible in the stage and manual COPY works but Snowpipe
does not ingest automatically, investigate the automatic notification
path.

## 78.45 Cloud-Side Checks

Depending on cloud provider, validate event configuration,
queue/topic/subscription, permissions, destination, filters/prefixes,
dead-letter behavior, and delivery failures.

## 78.46 Notification Filters

A pipe expecting `prod/empi/` will not necessarily receive the expected
event when files move to `prod/empi-v2/`.

## 78.47 Inspect recorded Snowpipe errors

```sql
SELECT category, code, COUNT(*) AS recorded_errors
FROM TABLE(DAP.INFORMATION_SCHEMA.VALIDATE_PIPE_LOAD(
    PIPE_NAME => 'DAP.L1.EMPI_PIPE',
    START_TIME => DATEADD('hour', -4, CURRENT_TIMESTAMP())
))
GROUP BY category, code
ORDER BY recorded_errors DESC;
```

This function reports retained errors from the past 14 days. It cannot test an unprocessed file. It supports CSV transformations, but semi-structured COPY transformations and MATCH_BY_COLUMN_NAME can cause a user error. CHECK constraint violations are omitted. An empty result does not prove completeness.

Use the pipe owner or an authorized role with pipe monitoring rights, required stage access, SELECT and INSERT on the target and parent object access. Do not expand a read-only role simply to run this check. Avoid exposing rejected records, raw messages or filenames.

## 78.48 Duplicate Data Investigation

Duplicates can originate from duplicate source files, repeated source
records, pipeline replay, different filenames containing the same data,
downstream MERGE logic, or manual reload.

## 78.49 Distinguish processed-file metadata from audit history

| Mechanism | Scope | Replay consequence |
| --- | --- | --- |
| File-based Snowpipe | Pipe-specific path and filename records for 14 days, including failures | Replacing contents at the same path can be ignored. A new name can load the same business records twice |
| Bulk COPY | Target-table load metadata for 64 days | Older files can have uncertain status. Verify the manifest before backfill |
| ALTER PIPE REFRESH | Checks both sources for eligible files staged within seven days | A failed file already recorded by the pipe remains excluded |

Ordinary bulk and pipe ingestion track separate metadata. Truncating a target does not clear the pipe’s history. Keep a durable manifest with immutable object version, checksum, source batch, expected keys and load disposition.

## 78.50 Recover a failed or partially loaded file

Bulk FORCE bypasses normal file checks and is unavailable in a pipe definition. Preserve the source version and identify rows already committed. Stage a corrected immutable version outside watched prefixes. Use an exact FILES list to load an empty recovery table, reconcile business keys and apply only approved missing or corrected records under §78.110. Standard-table primary and unique constraints do not enforce deduplication.

## 78.51 File Loaded but Rows Missing

Compare rows in source, rows parsed, rows loaded, errors, and target
rows.

## 78.52 Quantify the discrepancy

A file has 1,000,000 expected and parsed rows, but only 999,940 loaded. The gap is 60 rows, or 0.006% of the source. Identify the affected keys and error policy before deciding whether recovery is required. Recorded errors may differ from rejected row counts.

## 78.53 Schema Drift

Schema drift occurs when incoming structure changes while the pipeline
expects the old structure.

## 78.54 Drift Examples

New/removed/reordered columns, VARCHAR↔NUMBER changes, JSON structure
changes, timestamp-format changes, or unexpected nullability.

## 78.55 Schema Drift Symptoms

Sudden failures, conversion errors, column-count mismatch, unexpected
NULLs, shifted data, and downstream failures.

## 78.56 Type Conversion

If a target expects NUMBER but the source sends `UNKNOWN`, loading may
fail or require explicit handling.

## 78.57 Validate a numeric field before conversion

For the §78.24 fixture, inspect column three as integer cents. Count invalid and missing values separately. The digit check rejects decimals before conversion can round them.

```sql
WITH raw_input AS (
    SELECT NULLIF(TRIM($3::VARCHAR), '') AS raw_cents
    FROM @LAB_DB.L1.EMPI_TEST_STAGE/empi_sample.csv
      (FILE_FORMAT => 'LAB_DB.L1.EMPI_CSV_FORMAT')
), classified AS (
    SELECT CASE
        WHEN raw_cents IS NULL THEN 'MISSING'
        WHEN NOT REGEXP_LIKE(raw_cents, '^[0-9]+$')
          OR TRY_TO_NUMBER(raw_cents, 12, 0) IS NULL THEN 'INVALID'
        ELSE 'VALID'
    END AS outcome
    FROM raw_input
)
SELECT outcome, COUNT(*) AS records
FROM classified
GROUP BY outcome;
```

Expect three VALID records. Confirm the stage prefix matches exactly one file. For a separate negative test, use empty, UNKNOWN, 12.5 and 1000000000000 values. Expect one missing and three invalid values. Quarantine failures in restricted storage. Use a different contract for signed or decimal amounts.

## 78.58 Timestamp Problems

Timezone changes, format changes, invalid dates, locale differences, and
unexpected epoch units can cause ingestion errors.

## 78.59 Very Small Files

Large numbers of tiny files can reduce ingestion efficiency and increase
operational overhead.

## 78.60 Tiny File Pattern

```text
1,000,000 files
Each file: 5 KB
```

This is generally less efficient than appropriately sized files.

## 78.61 Very Large Files

Very large files can increase latency and recovery impact because each
file takes longer to produce, transfer, and process.

## 78.62 File Sizing Principle

A throughput starting point is roughly 100–250 MB compressed per file, not a hard requirement. For low-volume Snowpipe, smaller files delivered about once per minute can meet latency goals without waiting to accumulate this size. Test against the actual format, throughput and SLA.

## 78.63 Compression

Compressed files generally reduce storage/network transfer. Ensure
configured format/compression matches the actual file.

## 78.64 Slow Bulk Load

Investigate file count/sizes, compression, warehouse size, concurrent
load, transformation complexity, target design, and cloud-storage
location.

## 78.65 Diagnose bulk COPY compute

Bulk COPY runs on a virtual warehouse. Check the query ID and separate overload, provisioning, blocking and execution using [Chapter 77](77-snowflake-warehouse-concurrency-troubleshooting.md). A faster warehouse cannot resolve a missing source object.

## 78.66 Shared Load Warehouse

Multiple large COPY and transformation jobs sharing an ETL warehouse can
contend.

## 78.67 Snowpipe Compute

Snowpipe uses managed compute, not a user-managed virtual warehouse. Resizing a user warehouse does not speed up Snowpipe itself, though downstream transforms may benefit.

## 78.68 Define Ingestion Latency

Measure file creation → upload → notification → Snowpipe receipt → load
→ consumer visibility.

## 78.69 Locate the largest latency interval

This independent example uses one batch and a common UTC clock.

| Milestone | UTC | Minutes since previous milestone |
| --- | --- | ---: |
| File generated | 14:00 | 0 |
| Upload complete | 14:01 | 1 |
| Notification emitted | 14:01 | 0 |
| Pipe receipt | 14:02 | 1 |
| Load complete | 14:03 | 1 |
| Application visible | 14:20 | 17 |

The full delay is 20 minutes. Pipe receipt to load took one minute. The 17 minutes after load account for 85% of the total. Investigate transformations, publication and application caches first.

## 78.70 Downstream Processing

After load, check streams, tasks, dynamic tables, transformations, MERGE
jobs, and application caches where applicable.

## 78.71 Streams

If ingestion feeds CDC-style processing, validate stream state and
consumer processing.

## 78.72 Inspect task execution history

SHOW TASKS describes configuration. Use the relevant task’s execution history for the affected interval. Replace the task name and adjust the example window to include the incident.

```sql
SELECT name, state, scheduled_time, completed_time, query_id, error_code
FROM TABLE(DAP.INFORMATION_SCHEMA.TASK_HISTORY(
    DATABASE_NAME => 'DAP',
    SCHEMA_NAME => 'L2',
    TASK_NAME => '<TRANSFORM_TASK>',
    SCHEDULED_TIME_RANGE_START => DATEADD('hour', -4, CURRENT_TIMESTAMP()),
    SCHEDULED_TIME_RANGE_END => CURRENT_TIMESTAMP(),
    RESULT_LIMIT => 1000
))
ORDER BY scheduled_time DESC
LIMIT 30;
```

For skipped or absent runs check predecessor state, schedule, conditions and visibility. A successful task can process zero rows. Compare its input watermark and output keys with the expected batch before retrying.

## 78.73 End-to-End Principle

Do not stop at COPY success. The requirement is usually that correct
source data becomes available to the consumer within SLA.

## 78.74 Interpret a manual COPY test

A successful isolated COPY demonstrates that the test role could read and parse that synthetic input. Compare the actual pipe owner, paths, credentials, filters, transformations and target privileges. Test notification delivery independently. Never load the live pipe’s files manually into its target as a diagnostic shortcut.

## 78.75 Keep test paths separate

Use a disposable lab table and an unwatched prefix for manual COPY. A notification test needs a separate dedicated lab pipe, its own watched prefix and a unique synthetic file. Never reuse either lab path for production backfill.

## 78.76 Metadata Latency

During active incidents combine recent COPY_HISTORY, pipe status and Snowsight with cloud delivery telemetry. Account Usage COPY_HISTORY can lag two hours or more; PIPE_USAGE_HISTORY can lag three hours. Record event time and ingestion delay.

## 78.77 COPY Query ID

For warehouse-based COPY, capture query ID to correlate query history,
warehouse, runtime, errors, and queueing.

## 78.78 COPY Queueing Example

```text
COPY total elapsed:      120 sec
Execution:                20 sec
Queued overload:          95 sec
```

The ingestion issue is largely warehouse contention.

## 78.79 COPY Execution Example

```text
COPY total elapsed:      120 sec
Execution:               115 sec
Queueing:                  0 sec
```

Investigate file layout, warehouse size, transformations, and execution.

## 78.80 Monitor Expected Files

For critical pipelines, monitor whether expected files arrive within
SLA.

## 78.81 Monitor Loaded Files

Do not monitor only source delivery. Monitor successful Snowflake
loading.

## 78.82 Monitor Business Completeness

Examples include expected patient/claims/activity counts, date ranges,
and distinct EMPI counts.

## 78.83 Define the service clock

Example objective from scheduled generation to consumer visibility is 17 minutes. Budget five minutes for generation, two for delivery, five for ingestion and five for transformation and publication. Record missing timestamps as unknown. Do not compare a file-generation-to-visibility duration with a schedule-to-visibility target unless the scheduled start is also known.

## 78.84 First 10 Minutes

1.  Confirm business impact.
2.  Identify pipeline and expected file.
3.  Verify source generation and cloud object.
4.  Verify stage visibility.
5.  Check load history and pipe status.
6.  Check errors.
7.  Verify target data.
8.  Check downstream processing.
9.  Record timestamps for each stage.

## 78.85 Missing File Runbook

1.  Identify expected file.
2.  Verify source generation/upload.
3.  Verify storage path/environment/filename.
4.  LIST stage.
5.  Check stage configuration, integration, and cloud permissions.
6.  Restore file delivery.
7.  Validate load, target, and downstream processing.
8.  Document root cause.

## 78.86 COPY Failure Runbook

1.  Capture COPY query ID/error/source file.
2.  LIST stage.
3.  Validate file format/source schema/target schema.
4.  Use safe validation mode.
5.  Identify failing rows.
6.  Determine data vs configuration issue.
7.  Correct and retry safely.
8.  Validate row counts/business data.
9.  Document.

## 78.87 Snowpipe Not Loading Runbook

1.  Identify pipe.
2.  `SHOW PIPES`.
3.  `DESC PIPE`.
4.  Run `SYSTEM$PIPE_STATUS`.
5.  Verify expected file and LIST stage.
6.  Check load history and whether file was already processed.
7.  Check pipe execution state.
8.  Check notification configuration/event delivery/filters/integration
    permissions.
9.  Review errors.
10. Use controlled refresh/recovery if appropriate.
11. Validate file load, target rows, and downstream processing.
12. Monitor next automatic file.
13. Document root cause.

## 78.88 Snowpipe Latency Runbook

Capture file creation, upload, notification, pipe receipt, load
completion, and downstream completion times. Identify the largest
interval before remediation.

## 78.89 Duplicate Data Runbook

1.  Identify duplicate business keys/files.
2.  Check source duplication, filenames, manual reloads, forced COPY,
    refresh history, and downstream MERGE logic.
3.  Determine whether duplication occurred before or after ingestion.
4.  Correct safely.
5.  Validate counts.
6.  Add idempotency controls.

## 78.90 Schema Drift Runbook

1.  Capture failing file.
2.  Compare with last successful file and schemas.
3.  Identify added/removed/changed columns.
4.  Review file format, target schema, and transformation logic.
5.  Determine expected contract.
6.  Coordinate source correction or target evolution.
7.  Test, deploy, replay safely, validate, and add schema monitoring.

## 78.91 Slow COPY Runbook

1.  Capture query ID/warehouse.
2.  Measure queueing/execution.
3.  Review file count/sizes/compression/transformations/concurrent
    workload/warehouse size.
4.  Test controlled optimization.
5.  Measure runtime and credits.
6.  Select best configuration and document.

## 78.92 Patient360 EMPI pipeline

The source writes a batch to S3. DAP.L1.EMPI_STAGE exposes that path. DAP.L1.EMPI_PIPE loads the landing table DAP.L1.EMPI. A downstream job applies the source-to-consumer mapping and publishes DAP.L2.EMPI.

## 78.93 Incident

Operations reports latest EMPI data missing from `DAP.L2.EMPI`.

## 78.94 Initial Assumption

Do not accept "Snowpipe failed" without evidence.

## 78.95 Investigation

Source confirms generation and storage confirms `empi_20261007_1400.csv`
exists.

## 78.96 Check the exact path

The scoped LIST in §78.10 returns the expected object. Match its storage version and size to the manifest before proceeding.

## 78.97 Check the pipe

In this scenario §78.37 returns RUNNING and zero pending files. This observation describes the pipe at inspection time. Confirm the individual batch separately.

## 78.98 Match the load record

The exact file has a Loaded history row for DAP.L1.EMPI. The pipe name, parsed count and loaded count match the expected delivery. Check the independent batch manifest before accepting the data.

## 78.99 Verify both targets

The L1 source keys, versions and totals match the manifest. The corresponding expected records are absent from L2 after allowing for the approved mapping and filters. Confirm the check used the correct tenant, batch, access context and freshness cutoff.

## 78.100 Limit the conclusion

For this batch, the first observed gap is between L1 and L2. Hold Snowpipe replay. Review the downstream task graph, stream consumption, transformation predicates, commit history and publication watermark. The precise cause remains unconfirmed until supported by execution evidence.

## 78.101 Lesson

Always determine the exact pipeline boundary where data stopped.

## 78.102 File Visible but Not Auto-Loaded

If the file exists, LIST sees it, manual COPY succeeds, but Snowpipe
does not automatically load it, investigate cloud notification,
notification integration, prefix filtering, and auto-ingest
configuration.

## 78.103 Check competing explanations

Compare event delivery with the pipe’s stage path and PATTERN. Also check whether the pipe already processed the filename or lacks access. A successful manual test alone cannot identify the failed layer.

## 78.104 COPY Slow

```text
Total COPY runtime:     180 sec
Execution:               25 sec
Queued overload:        150 sec
```

## 78.105 Interpret queueing

Overload wait accounts for 150 of 180 seconds, or 83.33% of elapsed time. Identify overlapping workloads and retry volume before assigning responsibility. The five seconds outside the reported queue and execution components require separate evidence.

## 78.106 Capture the incident review

| Field | Evidence |
| --- | --- |
| Impact | Affected consumer, batch, scheduled cutoff and actual visibility |
| Delivery | Manifest reference, immutable object version, upload and event timestamps |
| Ingestion | Stage, pipe, load disposition, query ID where applicable and rejection counts |
| Correctness | Expected and observed keys, versions, totals and downstream watermark |
| Diagnosis | First failed handoff, confirmed cause and unresolved hypotheses |
| Recovery | Owner, scope, duplicate safeguards, authorization and rollback |
| Closure | Reconciliation result, next automatic batch, monitoring change and due date |

## 78.107 Pipeline Monitoring Layers

Monitor source generation, storage arrival, stage visibility, load
success, pipe health, ingestion latency, row/error counts, downstream
completion, and business completeness.

## 78.108 Useful Alerts

Expected file missing, delayed arrival, COPY failure, Snowpipe fault,
SLA exceeded, low row counts, schema drift, duplicate data, and
downstream task failure.

## 78.109 Idempotency

Every production pipeline should define whether files can be replayed,
duplicate behavior, unique event/record keys, and partial-load handling.

## 78.110 Authorize and verify replay

1. Freeze competing jobs for the affected keys, agree on the cutoff and preserve the current target state.
2. Classify each object as missing, pending, failed, partial, complete or unknown. Stop on unknown outcomes and resolve in-flight loads.
3. For an eligible missed notification use §78.40. For a processed failure, partial load or older file use isolated recovery under §78.50. If landing data is complete, investigate downstream work only.
4. Verify immutable source versions, duplicate keys and update ordering. Reject ambiguous source versions. Prepare the exact change set and obtain approval.
5. Apply through one authorized writer. Reconcile the resulting keys, values and totals with the source owner. Stop and follow the recovery plan if checks fail.
6. Resume normal processing once. Verify the next expected batch arrives automatically and reaches the consumer. Retain the audit evidence.

## 78.111 Do Not Blindly Reload

Never reload all files without understanding current state. A
missing-data incident can become a duplicate-data incident.

## 78.112 Stage Security

Use storage integrations, least privilege, approved cloud identities,
restricted locations, encryption, and network controls where applicable.
Avoid long-lived embedded credentials.

## 78.113 PHI / PII

Do not expose sensitive records in incident tickets, Slack, logs,
screenshots, test files, or troubleshooting output. Use safe identifiers
and masked examples.

## 78.114 Compare Snowpipe volume and credits

File-based Snowpipe charges a fixed credit rate per billed GB. Text formats such as CSV and JSON use uncompressed size. Binary formats such as Parquet use observed size. Check the applicable service consumption table and agreement for the rate.

```sql
WITH cutoff AS (
    SELECT DATE_TRUNC('hour', DATEADD('hour', -3, CURRENT_TIMESTAMP())) AS until_hour
)
SELECT p.start_time, p.end_time, p.pipe_id, p.pipe_name,
       p.bytes_inserted, p.bytes_billed, p.files_inserted, p.credits_used
FROM SNOWFLAKE.ACCOUNT_USAGE.PIPE_USAGE_HISTORY p
CROSS JOIN cutoff c
WHERE p.pipe_id = <VERIFIED_NUMERIC_PIPE_ID>
  AND p.start_time >= DATEADD('day', -7, c.until_hour)
  AND p.start_time < c.until_hour
ORDER BY p.start_time;
```

Verify the pipe ID against the inventory, especially after recreation. Use a UTC reporting session. This example excludes the newest three hours for reporting latency. Separate billed bytes from inserted bytes and measure downstream compute independently.

## 78.115 Tiny Files and Cost

Tiny files affect latency, throughput and operational overhead. Under the current credit-per-GB model, file count alone does not increase Snowpipe load charges for identical billed volume; cloud-side operations and downstream compute can still affect cost.

## 78.116 Batch vs Continuous

Large scheduled batches commonly fit `COPY INTO`; continuous file
arrival commonly fits Snowpipe. Select based on latency, throughput,
operations, and cost.

## 78.117 Snowpipe Streaming

If using Snowpipe Streaming rather than file-based Snowpipe, use
streaming-specific observability/troubleshooting. Validate channel health, rejected records and committed offset tokens against source checkpoints. Do not apply file notification, COPY_HISTORY, file deduplication or REFRESH assumptions to streaming.

## 78.118 Recommended Standards

Every production ingestion pipeline should define owner, source,
storage, stage, file format, load method, target, frequency, volume,
SLA, retry/replay behavior, duplicate protection, schema contract,
data-quality validation, monitoring, alerting, runbook, and escalation
path.

## 78.119 Common Mistakes

Avoid assuming Snowpipe is broken before checking source/storage/stage;
ignoring file format/load history/pipe status/event notifications/path
filters/downstream processing; blind refresh/replay/FORCE; changing
ON_ERROR to hide bad rows; ignoring parsed-vs-loaded counts, schema
drift, warehouse contention, tiny files, end-to-end timestamps, SLA,
data validation, idempotency, or replay procedures.

## 78.120 Data Loading Troubleshooting Checklist

-   [ ] Business impact and incident window confirmed
-   [ ] Pipeline/source/expected file identified
-   [ ] Cloud object/path verified
-   [ ] Stage identified and LIST completed
-   [ ] Stage/integration/file format reviewed
-   [ ] Target table reviewed
-   [ ] Load history reviewed
-   [ ] COPY query ID/queueing/execution checked where applicable
-   [ ] Pipe/definition/status reviewed
-   [ ] Auto-ingest/notification/filter configuration reviewed
-   [ ] Rows parsed/loaded/errors reviewed
-   [ ] Schema drift and duplicate risk reviewed
-   [ ] Target/downstream data validated
-   [ ] End-to-end latency measured
-   [ ] Root cause identified
-   [ ] Recovery/data quality validated
-   [ ] Preventive monitoring added

## 78.121 Rehearse a replay decision

This read-only exercise assumes one non-null key per source event within a single batch. The target has three rows totaling 2,500 cents, just like the source. Determine whether it is safe to release.

```sql
WITH expected AS (
    SELECT 101 AS event_id, 1250 AS cents
    UNION ALL SELECT 102, 750
    UNION ALL SELECT 103, 500
), observed AS (
    SELECT 101 AS event_id, 1000 AS cents
    UNION ALL SELECT 102, 750
    UNION ALL SELECT 102, 750
), counts AS (
    SELECT event_id, COUNT(*) AS copies, SUM(cents) AS actual_cents
    FROM observed
    GROUP BY event_id
)
SELECT COALESCE(e.event_id, c.event_id) AS event_id,
       CASE WHEN e.event_id IS NULL THEN 'UNEXPECTED'
            WHEN c.event_id IS NULL THEN 'MISSING'
            WHEN c.copies > 1 THEN 'DUPLICATE'
            WHEN c.actual_cents IS NULL OR c.actual_cents <> e.cents THEN 'VALUE_MISMATCH'
            ELSE 'MATCH' END AS outcome
FROM expected e
FULL OUTER JOIN counts c ON e.event_id = c.event_id
ORDER BY 1;
```

Hold publication. Event 101 has the wrong amount, 102 is duplicated and 103 is missing. Correct the observed fixture to match the expected rows and rerun. Expect three matches. Before adapting this exercise, verify source uniqueness and include tenant, source, event version and all required attributes in the comparison.

## 78.122 Quick reference

For a missing file use §§78.10–17. For an attempted load use §§78.27 and 47. For a stalled pipe use §§78.36–39. For a reconciled target and stale consumer use §§78.69–73. Only consider replay after completing the checks in §78.110.

## 78.123 Close the incident

Close after the data owner confirms batch completeness, the application sees the expected data and a subsequent scheduled batch completes without manual intervention. Track unresolved root causes separately from service restoration.

## 78.124 Chapter completion checklist

- [ ] Distinguish an unseen file from an attempted failure and a partial load.
- [ ] Explain the seven-day refresh window and the separate 14-day and 64-day metadata windows.
- [ ] Detect incorrect keys despite matching counts and totals.
- [ ] Identify the first failed handoff in the Patient360 case.
- [ ] Record live COPY, event delivery and recovery tests separately.

## Official references

- [Snowpipe introduction and limits](https://docs.snowflake.com/en/user-guide/data-load-snowpipe-intro), [troubleshooting](https://docs.snowflake.com/en/user-guide/data-load-snowpipe-ts) and [safe pipe management](https://docs.snowflake.com/en/user-guide/data-load-snowpipe-manage)
- [COPY INTO table](https://docs.snowflake.com/en/sql-reference/sql/copy-into-table), [recent COPY_HISTORY](https://docs.snowflake.com/en/sql-reference/functions/copy_history) and [historical COPY_HISTORY](https://docs.snowflake.com/en/sql-reference/account-usage/copy_history)
- [SYSTEM$PIPE_STATUS](https://docs.snowflake.com/en/sql-reference/functions/system_pipe_status), [VALIDATE_PIPE_LOAD](https://docs.snowflake.com/en/sql-reference/functions/validate_pipe_load) and [ALTER PIPE](https://docs.snowflake.com/en/sql-reference/sql/alter-pipe)
- [File sizing](https://docs.snowflake.com/en/user-guide/data-load-considerations-prepare), [Snowpipe costs](https://docs.snowflake.com/en/user-guide/data-load-snowpipe-billing) and [PIPE_USAGE_HISTORY](https://docs.snowflake.com/en/sql-reference/account-usage/pipe_usage_history)
- [Pipe definition options](https://docs.snowflake.com/en/sql-reference/sql/create-pipe)
- [Stage listing](https://docs.snowflake.com/en/sql-reference/sql/list)
- [Task history](https://docs.snowflake.com/en/sql-reference/functions/task_history)
- [Pipe configuration](https://docs.snowflake.com/en/sql-reference/sql/desc-pipe)
- [Pipe inventory](https://docs.snowflake.com/en/sql-reference/sql/show-pipes)
- [Numeric conversion](https://docs.snowflake.com/en/sql-reference/functions/try_to_decimal)
- [File format options](https://docs.snowflake.com/en/sql-reference/sql/create-file-format)

[Previous — Warehouse concurrency](77-snowflake-warehouse-concurrency-troubleshooting.md) · [Next — Authentication and permissions](79-snowflake-authentication-permission-troubleshooting.md)
