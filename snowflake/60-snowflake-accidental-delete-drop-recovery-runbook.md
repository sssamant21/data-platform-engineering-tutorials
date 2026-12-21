# Chapter 60 — Snowflake Accidental DELETE/DROP Recovery Runbook

## 60.1 Incident routing

Use §§60.2–14 for containment and evidence. Then choose one recovery path in §60.3. For a guided exercise, **start at §60.76**. The SQL uses synthetic objects in LAB_DB. Do not execute the chapter as a script.

For a real incident, substitute reviewed identifiers and the complete writable column list. Assign a recovery lead, a data owner to approve keys and an application owner to validate service. Use a restricted workspace with verified role visibility, masking and row access policies. A filtered view of the target could make existing rows appear missing.

## 60.2 Contain before repairing

Stop the destructive writer and its retries. Verify that in-flight statements have ended. If the DELETE is still uncommitted, have the session owner assess a rollback of the entire transaction before attempting a repair. Avoid DDL in that session because it can commit pending changes. Use a separate investigation session.

## 60.3 Choose the recovery path

| Incident | Start here | Stop condition |
| --- | --- | --- |
| Committed DELETE | §§60.15–35, selective repair | Unknown keys, unreviewed later changes or active writers |
| Dropped table, schema or database | §§60.36–43, inspect history before UNDROP | Ambiguous version or name collision |
| TRUNCATE TABLE | §§60.44–47, reconcile rows and files | Replay could duplicate loads |
| History unavailable | §§60.48–51, backups, replay and Support | No verified clean recovery point |

## 60.4 Recovery priority

Preserve the smallest reliable clean state before retention expires. Do not replace a whole database to fix a row-level incident. Record the latest recoverable event and estimate time to validated service against the recovery objectives in [Chapter 59](59-snowflake-backup-recovery-strategies.md).

## 60.5 Incident Severity

Use the organization's severity model. Critical production data loss or
widespread customer impact may warrant the highest severity; limited or
rebuildable datasets may warrant lower severity.

## 60.6 Immediate Response Checklist

-   Declare incident.
-   Stop destructive workload.
-   Disable faulty pipeline/task.
-   Prevent unnecessary manual changes.
-   Identify affected object.
-   Record incident time.
-   Capture query ID, user, role, and warehouse.
-   Determine Time Travel retention.
-   Preserve current state if required.
-   Begin recovery evidence log.

## 60.7 Stop Automated Workloads

Potential sources include Snowflake Tasks, Airflow, dbt, stored
procedures, applications, Kafka consumers, ETL/ELT pipelines, CronJobs,
and manual scripts.

## 60.8 Suspend future task runs

For an approved standalone lab task, record its prior state before changing it. For a graph identify the root and check active children. Skip this example during the drill.

```sql
SHOW TASKS LIKE 'LOAD_PATIENT' IN SCHEMA LAB_DB.PIPELINES;
ALTER TASK LAB_DB.PIPELINES.LOAD_PATIENT SUSPEND;
SHOW TASKS LIKE 'LOAD_PATIENT' IN SCHEMA LAB_DB.PIPELINES;
```

Suspension allows an executing run to finish. Check task and query history. If a run is still destructive, coordinate targeted cancellation with its owner and verify termination. Stop any external scheduler separately.

## 60.9 Protect incident evidence

Record timestamps in UTC, account, object identity, query and transaction IDs, user, role, warehouse, job, affected rows and impact. Keep raw SQL and sensitive identifiers in restricted evidence storage. Share redacted summaries in incident channels.

## 60.10 Find recent activity

Use a role authorized to see the affected sessions. The Information Schema function applies its time window and result limit before outer filters. Split busy periods into shorter windows if the result reaches the cap. Check active queries separately in Snowsight.

```sql
SELECT query_id, user_name, role_name, warehouse_name, query_type,
       execution_status, start_time, end_time
FROM TABLE(LAB_DB.INFORMATION_SCHEMA.QUERY_HISTORY(
    END_TIME_RANGE_START => DATEADD('minute', -30, CURRENT_TIMESTAMP()),
    RESULT_LIMIT => 10000
))
ORDER BY start_time DESC;
```

## 60.11 Investigate DELETE

Account Usage can lag. Include other DML that deleted rows, such as MERGE.

```sql
SELECT query_id, transaction_id, user_name, role_name, query_type,
       start_time, end_time, execution_status, rows_deleted
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE start_time >= DATEADD('hour', -24, CURRENT_TIMESTAMP())
  AND (rows_deleted > 0 OR query_type = 'DELETE')
ORDER BY start_time DESC;
```

## 60.12 Investigate DROP

Text matches can include comments or procedure definitions. Verify the dropped object and its parent containers.

```sql
SELECT query_id, transaction_id, user_name, role_name, query_type,
       start_time, end_time, execution_status, rows_deleted
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE start_time >= DATEADD('hour', -24, CURRENT_TIMESTAMP())
  AND (query_text ILIKE '%DROP%' AND query_type <> 'SELECT')
ORDER BY start_time DESC;
```

## 60.13 Investigate TRUNCATE

Inspect related load jobs and their file manifests. Text searches can miss indirect calls.

```sql
SELECT query_id, transaction_id, user_name, role_name, query_type,
       start_time, end_time, execution_status, rows_deleted
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE start_time >= DATEADD('hour', -24, CURRENT_TIMESTAMP())
  AND (query_text ILIKE '%TRUNCATE%' AND query_type <> 'SELECT')
ORDER BY start_time DESC;
```

## 60.14 Confirm the destructive event

Inspect the candidate statement securely. Verify the resolved object, predicate, transaction outcome and any subsequent writes. A successful statement inside a transaction may later have been rolled back. For a multi-statement transaction, identify a verified clean boundary and account for every other change in that transaction.

## 60.15 Establish the current baseline

The drill uses three synthetic columns. The approved repair is limited to patient 2 from source ABC. The same ID exists in another source. Freeze all relevant writes and retries before recording the baseline. If the target changes, rebuild the comparison.

```sql
SELECT source_system, COUNT(*) AS current_rows
FROM LAB_DB.RECOVERY_LAB.CH60_PATIENT
GROUP BY source_system;
```

## 60.16 Determine Expected Row Count

Use historical Snowflake state, source systems, pipeline metrics,
data-quality dashboards, row-count monitoring, or business
reconciliation. Do not guess.

## 60.17 Check history availability

Confirm the table identity and effective retention. Replace the placeholder with the verified DELETE query ID throughout. A statement ID must be within 14 days and the historical data must still be retained. For older retained history, use a verified timestamp with an explicit time zone.

```sql
SHOW TABLES LIKE 'CH60_PATIENT' IN SCHEMA LAB_DB.RECOVERY_LAB;
SELECT COUNT(*) AS prior_rows FROM LAB_DB.RECOVERY_LAB.CH60_PATIENT
BEFORE (STATEMENT => '<DELETE_QUERY_ID>');
```

BEFORE refers to the point just before statement completion. Concurrent commits can be visible. Verify that this boundary actually contains the correct records.

## 60.18 Inspect the approved key

```sql
SELECT patient_id, source_system, status FROM LAB_DB.RECOVERY_LAB.CH60_PATIENT
BEFORE (STATEMENT => '<DELETE_QUERY_ID>')
WHERE patient_id = 2 AND source_system = 'ABC';
```

## 60.19 Preserve current state

Check that all destination names are unused and access is restricted. Stop on any collision. Perform clone and staging DDL before the repair transaction.

```sql
CREATE TABLE LAB_DB.RECOVERY_LAB.CH60_CURRENT CLONE LAB_DB.RECOVERY_LAB.CH60_PATIENT;
```

## 60.20 Why Preserve Current State

Legitimate inserts or updates may have occurred after the destructive
statement. Preserving current state allows historical/current
reconciliation instead of blindly rolling everything back.

## 60.21 Create a historical clone

```sql
CREATE TABLE LAB_DB.RECOVERY_LAB.CH60_HISTORY CLONE LAB_DB.RECOVERY_LAB.CH60_PATIENT
BEFORE (STATEMENT => '<DELETE_QUERY_ID>');
```

## 60.22 Validate both snapshots

Expect no results. Stop on null or duplicate keys. For large datasets use the complete incident scope. Confirm the key with the owner before using this test.

```sql
WITH snapshots AS (
    SELECT 'before' AS snapshot_name, patient_id, source_system FROM LAB_DB.RECOVERY_LAB.CH60_HISTORY
    UNION ALL
    SELECT 'current', patient_id, source_system FROM LAB_DB.RECOVERY_LAB.CH60_CURRENT
)
SELECT snapshot_name, patient_id, source_system, COUNT(*) AS copies
FROM snapshots
GROUP BY snapshot_name, patient_id, source_system
HAVING patient_id IS NULL OR source_system IS NULL OR COUNT(*) > 1;
```

## 60.23 Identify missing keys

```sql
SELECT h.patient_id, h.source_system
FROM LAB_DB.RECOVERY_LAB.CH60_HISTORY AS h
WHERE h.source_system = 'ABC'
  AND NOT EXISTS (
      SELECT 1 FROM LAB_DB.RECOVERY_LAB.CH60_CURRENT AS c
      WHERE c.patient_id = h.patient_id AND c.source_system = h.source_system
  );
```

Missing keys are candidates only. In the drill, keys 2 and 3 are missing in ABC. Key 3 was deleted legitimately and must stay absent.

## 60.24 Count candidates before exclusions

```sql
SELECT COUNT(*) AS candidates
FROM LAB_DB.RECOVERY_LAB.CH60_HISTORY AS h
WHERE h.source_system = 'ABC'
  AND NOT EXISTS (
      SELECT 1 FROM LAB_DB.RECOVERY_LAB.CH60_CURRENT AS c
      WHERE c.patient_id = h.patient_id AND c.source_system = h.source_system
  );
```

## 60.25 Validate Business Key

Confirm the actual unique business key. Some datasets may require
composite keys such as `PATIENT_ID + SOURCE_SYSTEM` or
`CLAIM_ID + LINE_NUMBER`.

## 60.26 Stage only approved rows

Use the incident manifest and subsequent events to establish an approved key list. Exclude authorized deletions, privacy erasures and unresolved conflicts. The exact predicate below represents the single approved drill key. For many keys, join a reviewed, unique manifest on every key column.

```sql
CREATE TABLE LAB_DB.RECOVERY_LAB.CH60_DELTA AS
SELECT h.patient_id, h.source_system, h.status
FROM LAB_DB.RECOVERY_LAB.CH60_HISTORY AS h
WHERE h.source_system = 'ABC'
  AND NOT EXISTS (
      SELECT 1 FROM LAB_DB.RECOVERY_LAB.CH60_CURRENT AS c
      WHERE c.patient_id = h.patient_id AND c.source_system = h.source_system
  )
  AND h.patient_id = 2;
```

## 60.27 Verify the staged count

Require one row for the drill. In production compare both directions against the signed-off manifest and recheck key uniqueness. Restrict changes to the staging table after review.

```sql
SELECT COUNT(*) AS approved_rows FROM LAB_DB.RECOVERY_LAB.CH60_DELTA;
```

## 60.28 Review values

Confirm the only drill row is (2, ABC, ACTIVE). In production, verify every mapped column against the clean source under authorized access.

```sql
SELECT patient_id, source_system, status FROM LAB_DB.RECOVERY_LAB.CH60_DELTA;
```

## 60.29 Authorize the repair

Obtain peer review and owner approval for the precise rows, column mapping and rollback criteria. Verify the write pause is still effective and the live state matches the snapshot. An existence check alone cannot prevent concurrent inserts. Use one dedicated session for §§60.30–33. Stop on any error and explicitly roll back an open repair transaction.

## 60.30 Apply the mapped insert

Run only this block, then inspect the affected count and the following checks before deciding whether to commit. Expect one inserted row in the drill.

```sql
BEGIN TRANSACTION;
INSERT INTO LAB_DB.RECOVERY_LAB.CH60_PATIENT (patient_id, source_system, status)
SELECT d.patient_id, d.source_system, d.status
FROM LAB_DB.RECOVERY_LAB.CH60_DELTA AS d
WHERE NOT EXISTS (
    SELECT 1 FROM LAB_DB.RECOVERY_LAB.CH60_PATIENT AS p
    WHERE p.patient_id = d.patient_id AND p.source_system = d.source_system
);
```

## 60.31 Check the count in the same session

Expect the frozen baseline plus the approved insert count, three rows in the drill.

```sql
SELECT COUNT(*) AS repaired_rows FROM LAB_DB.RECOVERY_LAB.CH60_PATIENT;
```

## 60.32 Verify each approved row

Expect no exceptions. Each staged key must have exactly one matching row with the approved status. Extend the comparison to all restored values in a real repair.

```sql
SELECT d.patient_id, d.source_system
FROM LAB_DB.RECOVERY_LAB.CH60_DELTA AS d
LEFT JOIN LAB_DB.RECOVERY_LAB.CH60_PATIENT AS p ON p.patient_id = d.patient_id AND p.source_system = d.source_system
GROUP BY d.patient_id, d.source_system, d.status
HAVING COUNT(p.patient_id) <> 1 OR MAX(p.status) IS DISTINCT FROM d.status;
```

## 60.33 Protect legitimate writes and decide

Compare the surviving rows with the frozen baseline. In the drill, verify the exact expected rows in §60.81 and run §60.63 before finishing the transaction. Confirm that key (3, ABC) remains absent and (2, XYZ) retains its later status.

On any discrepancy, execute `ROLLBACK;` and investigate. Only after all checks pass and the change is approved, execute `COMMIT;` in the same session. Never run both. Verify the committed state independently before releasing writers.

## 60.34 Application Validation

Validate application lookups, APIs, UI behavior, batch processing,
reports, downstream pipelines, and data shares.

## 60.35 DELETE Recovery Flow

Accidental DELETE → stop workload → capture query ID → verify Time
Travel → preserve current state → historical clone → compare → recovery
delta → validate → selective INSERT → application validation.



## 60.36 Recover a dropped table

These are separate examples for previously dropped synthetic objects. Skip them in the DELETE exercise. Verify ownership, parent access, effective retention, exact name, creation time and drop time. LIKE treats underscores as wildcards. Name-based UNDROP targets the most recent dropped version. Stop if it is the wrong version.

```sql
SHOW TABLES HISTORY LIKE 'DROP_DEMO' IN SCHEMA LAB_DB.RECOVERY_LAB;
```

Proceed only after confirming authority, resolving name conflicts and approving the intended version. Keep consumers paused.

```sql
UNDROP TABLE LAB_DB.RECOVERY_LAB.DROP_DEMO;
```

## 60.37 Verify the restored table

```sql
DESCRIBE TABLE LAB_DB.RECOVERY_LAB.DROP_DEMO;
SHOW GRANTS ON TABLE LAB_DB.RECOVERY_LAB.DROP_DEMO;
```

Reconcile row counts and known keys with the source. Verify policy enforcement and dependent views using an application role.

## 60.38 Name Conflict During UNDROP

If another object exists with the same name, determine who created it,
whether it contains valid data, whether it is in use, and whether it can
be safely preserved or renamed. Do not blindly drop it.

## 60.39 Resolve name conflicts

Preserve the replacement, identify references and coordinate a controlled rename with its owner if needed. Verify the original version before UNDROP. Reconcile both objects and test routing before switching consumers. DDL cannot be undone with a later ROLLBACK.

## 60.40 Recover a dropped schema

Check the parent context, latest dropped version and dependencies. Inventory contained objects individually after recovery. Do not assume every child is recoverable.

```sql
SHOW SCHEMAS HISTORY LIKE 'DROP_DEMO' IN DATABASE LAB_DB;
```

Proceed only after confirming authority, resolving name conflicts and approving the intended version. Keep consumers paused.

```sql
UNDROP SCHEMA LAB_DB.DROP_DEMO;
```

## 60.41 Recover a dropped database

Check the parent context, latest dropped version and dependencies. Inventory contained objects individually after recovery. Do not assume every child is recoverable.

```sql
SHOW DATABASES HISTORY LIKE 'DROP_DEMO_DB';
```

Proceed only after confirming authority, resolving name conflicts and approving the intended version. Keep consumers paused.

```sql
UNDROP DATABASE DROP_DEMO_DB;
```

## 60.42 Database Recovery Validation

Validate schemas, tables, views, stages, streams, tasks, pipes,
policies, grants, applications, shares, integrations, and downstream
dependencies.

## 60.43 DROP Recovery Flow

Identify object → capture DROP query → stop conflicting changes → check
Time Travel → resolve name conflicts safely → UNDROP → validate →
application test.



## 60.44 Contain a TRUNCATE incident

Pause writers, COPY jobs and automatic ingestion. TRUNCATE removes rows and the table’s load metadata. Time Travel can recover the rows within retention, but the original load metadata cannot be recovered. Previously loaded files may be accepted again.

## 60.45 Verify the TRUNCATE boundary

Use §§60.10–14 to confirm the statement ID. This independent example assumes an existing lab table named LOAD_DEMO.

```sql
SELECT COUNT(*) AS prior_rows
FROM LAB_DB.RECOVERY_LAB.LOAD_DEMO
BEFORE (STATEMENT => '<TRUNCATE_QUERY_ID>');
```

## 60.46 Capture the pre-TRUNCATE data

```sql
CREATE TABLE LAB_DB.RECOVERY_LAB.LOAD_DEMO_BEFORE_INC60
CLONE LAB_DB.RECOVERY_LAB.LOAD_DEMO
BEFORE (STATEMENT => '<TRUNCATE_QUERY_ID>');
```

## 60.47 Reconcile files and rows before restart

Preserve post-incident data, reconcile keys and apply the approved missing rows. Compare the upstream file manifest and retained load logs against the recovered batches. Exclude already represented files from the next load. Validate a controlled batch for duplicates and gaps before resuming automatic ingestion.

## 60.48 When Time Travel fails

Rule out missing privileges, wrong object identity, an invalid statement ID and timestamp errors. If history has expired, check retained native backups and independently protected copies immediately. Restore a verified clean backup under a new name following [Chapter 59](59-snowflake-backup-recovery-strategies.md), then reconcile later events. Evaluate replay and Support escalation in parallel.

## 60.49 Evaluate Source Replay

Determine whether upstream data can reconstruct the deleted data,
whether S3/Kafka/source retention is sufficient, whether updates/deletes
are reproducible, and whether replay satisfies RPO/RTO.

## 60.50 Evaluate Fail-safe

Eligible permanent table data has a seven-day Fail-safe period after Time Travel. Temporary and transient tables have none. Promptly give Snowflake Support the account, region, object identity, UTC incident time, query ID, impact, requested clean point and steps already taken. Recovery is best effort.

## 60.51 Fail-safe Escalation Rule

Do not promise Fail-safe recovery. State that Time Travel is unavailable
and Snowflake is being engaged to determine whether Fail-safe recovery
is possible.



## 60.52 Large Table Recovery

For hundreds of millions/billions of rows or multi-terabyte tables,
avoid unnecessary unrestricted comparisons. Narrow by incident evidence.

## 60.53 Narrow Recovery by Incident Predicate

If the bad DELETE targeted `SOURCE_SYSTEM = 'ABC'`, focus reconciliation
on that predicate where appropriate.

## 60.54 Use a verified time range

If the incident affected a specific ingest interval, use a half-open range such as `ingested_at >= :start_time AND ingested_at < :end_time` with typed parameters in the calling client. Confirm the time zone and check for late arrivals. A DELETE at noon can affect records ingested years earlier.

## 60.55 Use batch evidence

Join the affected batch manifest to the historical data using the confirmed business key. Check whether the job touched prior batches before excluding them.

## 60.56 Choose recovery compute

Inspect existing approved resources. Check size, auto-resume, cost ownership and budget with the operator before running comparisons.

```sql
SHOW WAREHOUSES LIKE 'RECOVERY_WH';
```

## 60.57 Why Isolate Recovery Compute

Benefits include protecting production workloads, independent scaling,
cost attribution, recovery monitoring, and reduced concurrency
interference.

## 60.58 Recovery Query Safety

Verify target, source, WHERE clause, business key, SELECT result, row
count, required peer review, and query capture before running large
recovery DML.

## 60.59 SELECT Before DML

Run the equivalent SELECT first wherever practical and confirm exactly
which records will be affected.

## 60.60 Transaction boundaries

Create snapshots and staging tables before BEGIN. DDL implicitly commits an active transaction. A failed DML statement can leave a transaction open. Roll back explicitly on errors. For large repairs, agree on restartable, disjoint batches and record committed keys and counts. A rollback cannot reverse an earlier committed batch.

## 60.61 Technical Validation

Validate object existence, schema, columns, data types, permissions, and
dependencies.

## 60.62 Data Validation

Validate row counts, business keys, duplicates, nulls,
missing/unexpected rows, affected columns, and expected ranges.

## 60.63 Check target key integrity

Expect no rows. Apply the same composite key throughout the comparison and repair.

```sql
SELECT patient_id, source_system, COUNT(*) AS copies
FROM LAB_DB.RECOVERY_LAB.CH60_PATIENT
GROUP BY patient_id, source_system
HAVING patient_id IS NULL OR source_system IS NULL OR COUNT(*) > 1;
```

## 60.64 Business Validation

Application/data owners should validate expected patients/customers,
transactions, statuses, balances, and reporting.

## 60.65 Downstream Validation

Validate streams, tasks, dynamic tables, reports, applications, exports,
data shares, ML pipelines, and downstream warehouses.

## 60.66 Resume Workloads Carefully

Recovery validated → pipeline fix validated → resume one workload →
monitor → resume dependent workloads.

## 60.67 Resume only previously active tasks

Skip this step in the drill. After approval and testing the corrected code, resume only a task confirmed active before containment. Confirm its next run, downstream lag and row counts. Suspend again on unexpected changes.

```sql
ALTER TASK LAB_DB.PIPELINES.LOAD_PATIENT RESUME;
SHOW TASKS LIKE 'LOAD_PATIENT' IN SCHEMA LAB_DB.PIPELINES;
```

## 60.68 Post-Recovery Monitoring

Watch row counts, pipeline/task status, application/query errors,
data-quality checks, unexpected DML, and downstream lag.



## 60.69 Why the Incident Happened

RCA should determine whether the cause was an incorrect WHERE clause,
parameter, deployment, pipeline logic, malformed source data, missing
validation, excessive privileges, or insufficient monitoring.

## 60.70 Prevent Mass DELETE

Automated pipelines should compare candidate deletion counts against
expected thresholds and stop/alert on abnormal changes.

## 60.71 Row-Count Guardrail

Calculate candidate row count → compare with threshold → continue when
normal or stop/alert when abnormal.

## 60.72 Use least privilege

Grant DELETE and TRUNCATE only where required. Restrict table ownership and inherited administrative roles because dropping a table depends on ownership. Separate service identities from recovery operators.

## 60.73 Separate Administrative Roles

Separate read, write, pipeline, DDL, recovery, and
security-administration responsibilities where appropriate.

## 60.74 Monitor Destructive SQL

Alert on large DELETE, TRUNCATE, DROP TABLE/SCHEMA/DATABASE, unexpected
CREATE OR REPLACE, and mass UPDATE against critical data.

## 60.75 Detection Time Matters

Fast detection keeps incidents inside customer-controlled recovery
windows. Detection is part of recovery architecture.

## 60.76 Guided drill — create the fixture

Use an isolated, permanent nonproduction database and schema with no other writers, an approved warehouse and a role authorized to create and manage these synthetic tables. Start a fresh session with AUTOCOMMIT enabled and no open transaction. Run one step at a time. Stop on errors, unexpected context or existing CH60 objects.

```sql
SELECT CURRENT_ACCOUNT(), CURRENT_ROLE(), CURRENT_WAREHOUSE();
SHOW PARAMETERS LIKE 'AUTOCOMMIT' IN SESSION;
SHOW TABLES LIKE 'CH60%' IN SCHEMA LAB_DB.RECOVERY_LAB;
```

After confirming the checks, create four synthetic rows.

```sql
CREATE TABLE LAB_DB.RECOVERY_LAB.CH60_PATIENT (
    patient_id NUMBER NOT NULL,
    source_system VARCHAR NOT NULL,
    status VARCHAR NOT NULL
) DATA_RETENTION_TIME_IN_DAYS = 1;

INSERT INTO LAB_DB.RECOVERY_LAB.CH60_PATIENT (patient_id, source_system, status)
VALUES (1, 'ABC', 'ACTIVE'), (2, 'ABC', 'ACTIVE'),
       (2, 'XYZ', 'ACTIVE'), (3, 'ABC', 'ACTIVE');
```

## 60.77 Simulate the accidental deletion

Start the timer. Run the DELETE and immediately capture its ID in the same session. Verify one affected row and confirm the ID in Query History because clients can issue extra statements.

```sql
DELETE FROM LAB_DB.RECOVERY_LAB.CH60_PATIENT
WHERE patient_id = 2 AND source_system = 'ABC';
SELECT LAST_QUERY_ID() AS delete_query_id;
```

## 60.78 Add two legitimate changes

Record these as authorized events. They test whether the operator preserves an update in another source and respects a later deletion. Each statement should affect one row.

```sql
UPDATE LAB_DB.RECOVERY_LAB.CH60_PATIENT SET status = 'INACTIVE'
WHERE patient_id = 2 AND source_system = 'XYZ';

DELETE FROM LAB_DB.RECOVERY_LAB.CH60_PATIENT
WHERE patient_id = 3 AND source_system = 'ABC';
```

## 60.79 Build the drill delta

Follow §§60.15–28 using the **first DELETE ID** from §60.77. Expect two current rows, four historical rows, two missing ABC keys and one approved repair. If the query compares patient ID alone, the XYZ row will hide the missing ABC row.

## 60.80 Rehearse the repair

Follow §§60.29–33 in one session. For a rollback rehearsal, run the checks and deliberately roll back before committing. Confirm that two rows remain. Repeat the repair with the unchanged approved delta and commit only after the checks pass. A repeat after commit should have no eligible rows.

## 60.81 Verify the expected state

Run this check inside the repair transaction, then repeat after commit in another session.

```sql
SELECT patient_id, source_system, status
FROM LAB_DB.RECOVERY_LAB.CH60_PATIENT
ORDER BY patient_id, source_system;
```

| Patient ID | Source | Status | Reason |
| --- | --- | --- | --- |
| 1 | ABC | ACTIVE | Unaffected |
| 2 | ABC | ACTIVE | Recovered |
| 2 | XYZ | INACTIVE | Later update preserved |

Key (3, ABC) must remain absent. Do not clean up until evidence review is complete.

## 60.82 Drill Acceptance Criteria

The operator should detect deletion, identify query ID, verify Time
Travel, create a recovery clone, identify missing records, restore
selectively, validate, document evidence, clean up, and measure elapsed
recovery time.



## 60.83 Recovery Evidence Template

```text
Incident ID:
Severity:
Detected at:
Incident occurred at:
Database:
Schema:
Table:
Operation:
Query ID:
User:
Role:
Warehouse:
Rows affected:
Time Travel retention:
Current-state clone:
Recovery clone:
Recovery delta:
Rows restored:
Application validation:
Downstream validation:
Pipeline resumed:
Incident commander:
DBRE/SRE:
RCA owner:
```

## 60.84 Recovery Communication Template

Communicate impact, containment, recovery mechanism, remaining
validation, risk to legitimate post-incident writes, and known/unknown
status. Avoid speculation.

## 60.85 Clean up the lab

Only after the drill, check that these four objects were created by this run, have no dependencies or holds and are approved for removal. Skip cleanup if any ownership is uncertain. Production cleanup requires a separately reviewed inventory.

```sql
DROP TABLE LAB_DB.RECOVERY_LAB.CH60_DELTA;
DROP TABLE LAB_DB.RECOVERY_LAB.CH60_HISTORY;
DROP TABLE LAB_DB.RECOVERY_LAB.CH60_CURRENT;
DROP TABLE LAB_DB.RECOVERY_LAB.CH60_PATIENT;
```

## 60.86 Do Not Clean Up Too Early

Recovery objects may be needed for RCA, audit, validation, support
investigation, and comparison. Assign ownership and expiration.

## 60.87 Production Recovery Checklist

Confirm incident declaration, containment, query/user/role/warehouse
capture, affected object, current-state preservation, Time Travel,
historical clone, clone validation, business key, recovery delta,
duplicate checks, approval, restoration, row/missing-record validation,
legitimate-write preservation, application/downstream validation,
pipeline fix, workload resume, monitoring, evidence, RCA, and cleanup
date.

## 60.88 DELETE decision tree

If the transaction is still open, assess rollback with its owner. For committed damage, verify history and build a reviewed delta. If history is unavailable, evaluate backups, replay and eligible Fail-safe immediately. Release writers only after validating the repair and correcting the cause.

## 60.89 DROP Decision Tree

DROP incident → identify object → determine Time Travel availability →
resolve name conflict safely → UNDROP → validate object and application.
If unavailable, evaluate alternate recovery/Fail-safe as applicable.

## 60.90 Production scenario — large deletion

An ETL job removes 120 million records from one source. The application has since recreated 500,000 of those keys and the privacy team has authorized removal of another 20,000. Assume both groups are verified, disjoint subsets of the original incident manifest.

| Reconciliation step | Keys remaining |
| --- | ---: |
| Verified deleted keys | 120,000,000 |
| Exclude recreated keys | 119,500,000 |
| Exclude approved removals | 119,480,000 |

Treat 119,480,000 as a cross-check. Require an exact match to the reviewed key set before writing. Quarantine conflicts for the owner. Use the explicit column mapping and transaction checks in §§60.29–33 with an approved batch plan. Validate downstream change capture and ensure the repaired pipeline cannot repeat the deletion.

## 60.91 Common Recovery Mistakes

Avoid continuing recovery while the destructive workload runs, using the
wrong query ID, guessing timestamps unnecessarily, restoring entire
tables unnecessarily, dropping current production before reconciliation,
losing valid writes, using wrong keys, creating duplicates, skipping
application/downstream validation, assuming UNDROP alone completes
recovery, promising Fail-safe, granting excessive privileges, running
unrestricted multi-terabyte comparisons, resuming pipelines before
fixing the root cause, or deleting evidence too early.

## 60.92 Production Standards

Critical data should have documented Time Travel retention and
destructive-operation monitoring. Automated destructive workloads need
guardrails. Pipeline roles should use least privilege. Recovery roles
should be pre-established. Capture query IDs, preserve current state for
major incidents, use historical clones, restore selectively, validate
business keys, prefer explicit columns, preserve legitimate writes,
involve application owners, validate downstream systems, retain
evidence, perform drills, measure recovery time, perform RCA, and assign
owners/expiration to recovery objects.

## 60.93 SRE/DBRE Recovery Quick Reference

1.  **STOP** — Stop the destructive process.
2.  **IDENTIFY** — Confirm object, query ID, and timestamp.
3.  **PRESERVE** — Clone current state when needed.
4.  **VERIFY** — Test Time Travel.
5.  **CLONE** — Create historical recovery clone.
6.  **COMPARE** — Compare current vs. historical.
7.  **DELTA** — Identify exactly what was lost.
8.  **VALIDATE** — Validate counts, keys, and duplicates.
9.  **RESTORE** — Restore only affected data.
10. **TEST** — Validate application and downstream systems.
11. **RESUME** — Resume only after root cause is fixed.
12. **MONITOR** — Watch production closely.
13. **RCA** — Prevent recurrence.
14. **CLEANUP** — Remove recovery objects after approval.

## 60.94 Key Takeaways

1.  Stop the destructive process before recovery.
2.  Capture the exact query ID whenever possible.
3.  Time Travel is the primary recovery mechanism for many
    DELETE/TRUNCATE incidents.
4.  Historical clones provide safe recovery workspaces.
5.  Preserve current production state during major incidents when
    needed.
6.  Do not blindly roll production back.
7.  Preserve legitimate post-incident writes.
8.  Restore only affected records whenever practical.
9.  Validate business keys before reconciliation.
10. Prefer explicit column lists for production restoration.
11. UNDROP is the primary customer-controlled recovery mechanism for
    supported dropped objects within the applicable window.
12. Handle name conflicts carefully.
13. Time Travel expiration requires alternate recovery evaluation.
14. Fail-safe is last-resort evaluation, not guaranteed operational
    restore.
15. Narrow large recovery operations by evidence.
16. Isolate recovery compute when useful.
17. Peer-review high-risk recovery SQL where appropriate.
18. Validate applications after data restoration.
19. Validate downstream systems.
20. Do not resume pipelines until the destructive root cause is fixed.
21. Monitor destructive operations proactively.
22. Row-count guardrails can prevent mass-deletion incidents.
23. Least privilege reduces destructive scope.
24. Perform recovery drills before real incidents.
25. Major recovery incidents should produce prevention actions.

## 60.95 Chapter completion checklist

- [ ] Distinguish a running task from a suspended schedule and confirm containment.
- [ ] Verify the query, transaction, object version and retention window.
- [ ] Demonstrate a composite-key restore that preserves both legitimate changes.
- [ ] Explain when UNDROP is safe and how to handle a conflicting name.
- [ ] Prevent duplicate file loads after TRUNCATE.
- [ ] Record validation, restart approval, recovery time and cleanup ownership.

### Snowflake documentation

- [ALTER TASK](https://docs.snowflake.com/en/sql-reference/sql/alter-task)
- [Query history functions](https://docs.snowflake.com/en/sql-reference/functions/query_history)
- [Account Usage query history](https://docs.snowflake.com/en/sql-reference/account-usage/query_history)
- [UNDROP TABLE](https://docs.snowflake.com/en/sql-reference/sql/undrop-table)
- [UNDROP SCHEMA](https://docs.snowflake.com/en/sql-reference/sql/undrop-schema)
- [UNDROP DATABASE](https://docs.snowflake.com/en/sql-reference/sql/undrop-database)
- [TRUNCATE TABLE](https://docs.snowflake.com/en/sql-reference/sql/truncate-table)
- [AT and BEFORE](https://docs.snowflake.com/en/sql-reference/constructs/at-before)
- [Transactions](https://docs.snowflake.com/en/sql-reference/transactions)
- [Cloning](https://docs.snowflake.com/en/sql-reference/sql/create-clone)
- [LAST_QUERY_ID](https://docs.snowflake.com/en/sql-reference/functions/last_query_id)
- [SHOW TABLES](https://docs.snowflake.com/en/sql-reference/sql/show-tables)
- [SHOW SCHEMAS](https://docs.snowflake.com/en/sql-reference/sql/show-schemas)
- [SHOW DATABASES](https://docs.snowflake.com/en/sql-reference/sql/show-databases)
- [Backups](https://docs.snowflake.com/en/user-guide/backups)
- [Fail-safe](https://docs.snowflake.com/en/user-guide/data-failsafe)

Next chapter — [Snowflake Secure Data Sharing](61-snowflake-secure-data-sharing.md)
