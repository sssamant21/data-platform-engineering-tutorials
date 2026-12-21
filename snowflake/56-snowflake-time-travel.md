# Chapter 56 — Snowflake Time Travel

## 56.1 Overview

Snowflake Time Travel lets authorized users read earlier versions of data, create historical clones and restore eligible dropped objects. The recovery goal is to reverse the faulty change while preserving legitimate work that followed it.

**During an incident**, contain the faulty writer, record the affected object and time in UTC, and verify retention immediately. For a committed data change, start with section 56.20. For a dropped object, use section 56.40. For an isolated exercise, go directly to section 56.66.

**Review status** — Technical, editorial and static SQL review completed. Live execution and recovery validation remain deferred.

The reference examples use a hypothetical permanent table LAB_DB.TT_LAB.CUSTOMER with a unique non-null CUSTOMER_ID and a nullable STATUS. Replace bracketed values with verified IDs or times. Run only the steps relevant to the incident. Clone and UNDROP statements change objects. The self-contained drill uses separate synthetic tables.

## 56.2 Time Travel Concept

A table changes over time, but Time Travel can expose historical states
as long as the requested version remains within the applicable retention
window.

## 56.3 Time Travel Is Not a Traditional Backup

Time Travel is tightly integrated with Snowflake storage and object
lifecycle. A broader recovery strategy can include Time Travel,
Fail-safe, Zero-Copy Cloning, replication, disaster recovery, and
application-level recovery procedures.

## 56.4 Time Travel and Fail-safe

Time Travel provides self-service recovery within eligible history. For permanent tables, a separate seven-day Fail-safe period follows Time Travel. Snowflake handles recovery on a best-effort basis during Fail-safe. Escalate promptly when eligible data is beyond self-service recovery. Avoid promising a successful restore or a specific turnaround.

## 56.5 Retention by edition and table type

| Standard Snowflake table | Configurable Time Travel | Fail-safe |
|---|---|---|
| Permanent, Standard Edition | 0 or 1 day | 7 days |
| Permanent, Enterprise Edition or higher | 0–90 days | 7 days |
| Transient | 0 or 1 day | None |
| Temporary | 0 or 1 day, bounded by session lifetime | None |

The usual default is one day. An effective zero-day setting disables routine historical access. Do not rely on a delay in physical cleanup to retrieve expired data.

## 56.6 Size the recovery window

Allow for detection, escalation, investigation and time to preserve the needed state. A Friday evening error discovered Monday morning can already be more than 60 hours old. A one-day window cannot cover that scenario. Test the approved recovery objective separately from long-term business retention.

## 56.7 Inspect the affected object

```sql
SHOW TABLES HISTORY LIKE 'CUSTOMER' IN SCHEMA LAB_DB.TT_LAB;
SHOW PARAMETERS LIKE 'DATA_RETENTION_TIME_IN_DAYS'
  IN TABLE LAB_DB.TT_LAB.CUSTOMER;
```

Check the exact object name, creation time, kind, retention_time and dropped_on. Run the second command only for a live table. A newly created table with a reused name has a different history.

## 56.8 Retention hierarchy

A table inherits the nearest applicable setting unless it has an explicit override. For permanent tables the effective retention is the greater of DATA_RETENTION_TIME_IN_DAYS and the account minimum MIN_DATA_RETENTION_TIME_IN_DAYS. The minimum does not apply to transient or temporary tables.

```sql
SHOW PARAMETERS LIKE 'MIN_DATA_RETENTION_TIME_IN_DAYS' IN ACCOUNT;
```

Verify a historical read at the desired boundary. Current settings alone cannot prove that a specific older version still exists.

## 56.9 Inspect the database default

```sql
SHOW PARAMETERS LIKE 'DATA_RETENTION_TIME_IN_DAYS' IN DATABASE LAB_DB;
```

Inventory inheriting objects before proposing a database-wide change. A reduction can shorten the recovery window for many unrelated applications.

## 56.10 Inspect the schema default

```sql
SHOW PARAMETERS LIKE 'DATA_RETENTION_TIME_IN_DAYS' IN SCHEMA LAB_DB.TT_LAB;
```

Compare the value and level fields with the database and table results. Document which objects override the parent setting.

## 56.11 Configure retention safely

For a new sandbox table, section 56.66 sets DATA_RETENTION_TIME_IN_DAYS to 1 at creation. For an existing object, record the prior value and inheritance level, verify edition eligibility and obtain the data owner’s recovery decision. Recheck both the setting and a known historical version after an approved change. Increasing retention cannot recreate history already purged.

## 56.12 Permanent, Transient, and Temporary Objects

Object type matters when designing Time Travel policies. Permanent,
transient, and temporary objects do not provide identical recovery
characteristics. Understand these differences before using transient
objects as a cost optimization.

## 56.13 Query historical data with AT

AT includes changes at the specified boundary. The following example assumes a committed, standalone DELETE. Replace the entire placeholder, retaining the quotes.

```sql
SELECT COUNT(*) AS rows_at_delete
FROM LAB_DB.TT_LAB.CUSTOMER
  AT (STATEMENT => '<DELETE_QUERY_ID>');
```

## 56.14 Use a timestamp with an explicit offset

Substitute an ISO timestamp including its UTC offset, for example `2026-12-20 14:30:00.000 +00:00`. Choose a point after object creation and inside retained history.

```sql
SELECT COUNT(*) AS historical_rows
FROM LAB_DB.TT_LAB.CUSTOMER
  AT (TIMESTAMP => '<VERIFIED_TIMESTAMP_WITH_OFFSET>'::TIMESTAMP_TZ);
```

Record both the original incident time zone and UTC conversion. A bare timestamp can select the wrong historical point.

## 56.15 Query with BEFORE

BEFORE (STATEMENT => ...) selects the state just before the referenced statement completed. If another writer committed during that statement, those changes can be visible. Do not assume this is a snapshot taken at statement start.

## 56.16 Verify the pre-delete state

```sql
SELECT COUNT(*) AS rows_before_delete
FROM LAB_DB.TT_LAB.CUSTOMER
  BEFORE (STATEMENT => '<DELETE_QUERY_ID>');
```

The statement ID must be from the last 14 days even if the table retains longer history. For an older event use a verified timestamp within retention. An ID does not extend the table’s recovery window.

## 56.17 Check transaction boundaries

For an explicit multi-statement transaction, identify the transaction ID and confirm whether it committed or rolled back. Validate the committed state on each side of the transaction. Do not assume an individual DML query ID exposes a separately committed intermediate version. If the transaction is still open, coordinate with its owner before any corrective writes.

## 56.18 Use a relative offset for exploration

```sql
SELECT COUNT(*) AS rows_one_hour_ago
FROM LAB_DB.TT_LAB.CUSTOMER AT (OFFSET => -3600);
```

The offset is in seconds and moves every time the query runs. Record a fixed recovery point before comparing results or creating a clone.

## 56.19 Compare three states

| State | Question |
|---|---|
| BEFORE the committed statement | Which keys and values existed? |
| AT the committed statement | Which keys disappeared or changed at that boundary? |
| Current | Which keys were later recreated, corrected or legitimately removed? |

For a DELETE, start from keys present before and absent at the boundary. Subtract current keys and reconcile subsequent events with the authoritative source. A later authorized deletion can leave a key absent today even though it should stay deleted.

## 56.20 Locate the destructive statement

Use a restricted reporting role. Match job logs, role, warehouse and transaction details to the affected object. Narrow the UTC window as evidence improves. This query deliberately omits SQL text, which may contain sensitive literals.

```sql
ALTER SESSION SET TIMEZONE = 'UTC';

SELECT query_id, transaction_id, warehouse_name, query_type,
       start_time, end_time, execution_status,
       rows_inserted, rows_updated, rows_deleted
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE start_time >= DATEADD(hour, -6, CURRENT_TIMESTAMP())
ORDER BY start_time DESC
LIMIT 200;
```

Confirm target object, predicate and commit outcome in an authorized query detail view. Row counts help corroborate the incident but cannot prove which business keys were affected.

## 56.21 Find recent queries during an incident

Account Usage Query History can lag by 45 minutes. With a current database selected, query the Information Schema table function for recent completed statements.

```sql
SELECT query_id, query_type, start_time, end_time, execution_status,
       warehouse_name
FROM TABLE(INFORMATION_SCHEMA.QUERY_HISTORY(
    END_TIME_RANGE_START => DATEADD(hour, -1, CURRENT_TIMESTAMP()),
    END_TIME_RANGE_END => CURRENT_TIMESTAMP(),
    RESULT_LIMIT => 1000
))
ORDER BY end_time DESC;
```

The function covers up to seven days. It limits rows before outer filters. Narrow the time range on busy accounts and check visibility for the incident role. Absence from these results cannot prove that a query never ran.

## 56.22 Accidental DELETE Scenario

After an accidental DELETE, identify the query ID, verify historical
data, quantify affected records, create a recovery copy, validate it,
and only then restore.

## 56.23 Compare row counts at each boundary

```sql
SELECT 'before' AS snapshot_label, COUNT(*) AS row_count
FROM LAB_DB.TT_LAB.CUSTOMER BEFORE (STATEMENT => '<DELETE_QUERY_ID>')
UNION ALL
SELECT 'at', COUNT(*)
FROM LAB_DB.TT_LAB.CUSTOMER AT (STATEMENT => '<DELETE_QUERY_ID>')
UNION ALL
SELECT 'current', COUNT(*) FROM LAB_DB.TT_LAB.CUSTOMER;
```

Use the same ID in both clauses. The first two counts should match the known impact for an isolated delete. Legitimate later changes can bring the current count back to its original value with different keys.

## 56.24 Identify candidate keys

```sql
WITH old_keys AS (
    SELECT customer_id FROM LAB_DB.TT_LAB.CUSTOMER
      BEFORE (STATEMENT => '<DELETE_QUERY_ID>')
), post_keys AS (
    SELECT customer_id FROM LAB_DB.TT_LAB.CUSTOMER
      AT (STATEMENT => '<DELETE_QUERY_ID>')
)
SELECT b.customer_id
FROM old_keys b
WHERE b.customer_id IS NOT NULL
  AND NOT EXISTS (SELECT 1 FROM post_keys p WHERE p.customer_id = b.customer_id)
  AND NOT EXISTS (SELECT 1 FROM LAB_DB.TT_LAB.CUSTOMER c
                  WHERE c.customer_id = b.customer_id)
ORDER BY b.customer_id;
```

Restrict results to authorized responders. Intersect this candidate set with verified incident scope and later deletion records. For tenant-scoped IDs, use the full business key in every comparison.

## 56.25 Create a Recovery Table First

Prefer the pattern:

Historical version → Recovery table/clone → Validation → Production
restoration.

## 56.26 Materialize a restricted historical copy

Use a new name in an approved isolated schema and a verified statement ID. This optional CTAS example projects only the two columns needed for the investigation. It does not reproduce the original table’s policy and grant configuration.

```sql
CREATE TABLE LAB_DB.TT_LAB.CUSTOMER_REVIEW AS
SELECT customer_id, status
FROM LAB_DB.TT_LAB.CUSTOMER BEFORE (STATEMENT => '<DELETE_QUERY_ID>');
```

Stop if the target already exists. Set access, retention, owner and cleanup date before exposing any recovery data. Use the clone alternative in section 56.34 when appropriate.

## 56.27 Validate the recovery copy

```sql
SELECT COUNT(*) AS total_rows,
       COUNT(*) - COUNT(customer_id) AS null_keys,
       COUNT(customer_id) - COUNT(DISTINCT customer_id) AS duplicate_excess
FROM LAB_DB.TT_LAB.CUSTOMER_REVIEW;
```

Expect both key checks to be zero and reconcile total_rows with the BEFORE count. Repeat the key checks on the destination and the approved subset. Stop if a required key is ambiguous.

## 56.28 Restore only reviewed keys

Freeze or serialize competing writes to the affected keys. Recheck current state after acquiring that control. Restore only reviewed keys from section 56.24 with explicit column mappings and a final absence check. Verify counts, values, dependencies and downstream replay before committing. If validation fails, roll back the DML transaction. See section 56.66 for the isolated exercise.

## 56.29 Why Blind INSERT Is Dangerous

Do not blindly insert the entire recovery table. Legitimate writes may
have occurred after the incident and recovery must avoid duplicates or
overwriting valid changes.

## 56.30 Accidental UPDATE Scenario

An UPDATE without the intended WHERE clause can preserve rows while
corrupting values. Time Travel can expose previous values.

## 56.31 Compare changed values, including NULLs

```sql
WITH pre_change AS (
    SELECT customer_id, status FROM LAB_DB.TT_LAB.CUSTOMER
      BEFORE (STATEMENT => '<UPDATE_QUERY_ID>')
), post_change AS (
    SELECT customer_id, status FROM LAB_DB.TT_LAB.CUSTOMER
      AT (STATEMENT => '<UPDATE_QUERY_ID>')
)
SELECT b.customer_id, b.status AS prior_status, a.status AS incident_status,
       c.status AS current_status,
       CASE WHEN c.customer_id IS NULL THEN 'MISSING NOW'
            WHEN c.status IS DISTINCT FROM a.status THEN 'LATER CHANGE'
            ELSE 'REVIEW' END AS disposition
FROM pre_change b JOIN post_change a ON a.customer_id = b.customer_id
LEFT JOIN LAB_DB.TT_LAB.CUSTOMER c ON c.customer_id = b.customer_id
WHERE b.status IS DISTINCT FROM a.status;
```

IS DISTINCT FROM catches transitions to and from NULL. A matching current value is only a candidate. Check version history for intervening updates that returned the field to the same value.

## 56.32 Restore Incorrectly Updated Values

Use a controlled UPDATE or MERGE after validating the historical values
and affected population. Preserve legitimate post-incident changes.

## 56.33 Accidental MERGE Scenario

A faulty MERGE can create incorrect updates, unexpected inserts, missing
matches, or logical duplicates. Understand each mutation category before
recovery.

## 56.34 Historical zero-copy clone

Choose one of sections 56.34 and 56.37–56.39 based on recovery scope. Use a unique destination and an approved isolated environment. The following table clone preserves the pre-change state for inspection.

```sql
CREATE TABLE LAB_DB.TT_LAB.CUSTOMER_PRE_CHANGE
CLONE LAB_DB.TT_LAB.CUSTOMER
BEFORE (STATEMENT => '<QUERY_ID>');
```

Compare key counts with the verified historical read. Check grants, policies and clone dependencies before allowing other users to access the copy.

## 56.35 Why Historical Cloning Is Valuable

Historical cloning provides a fast, isolated recovery workspace that can
be validated before production changes.

## 56.36 Recovery Clone Naming

Use clear names such as:

-   `CUSTOMER_RECOVERY_INC12345`
-   `CUSTOMER_PRE_DELETE_20261006`
-   `CUSTOMER_RECOVERY_20261006_1030`

## 56.37 Clone at a timestamp

```sql
CREATE TABLE LAB_DB.TT_LAB.CUSTOMER_AT_TIME
CLONE LAB_DB.TT_LAB.CUSTOMER
AT (TIMESTAMP => '<VERIFIED_TIMESTAMP_WITH_OFFSET>'::TIMESTAMP_TZ);
```

Use the same explicit timestamp as the successful historical read. A moving offset would select a different point on each execution.

## 56.38 Database historical clone

```sql
CREATE DATABASE LAB_DB_REVIEW
CLONE LAB_DB
AT (TIMESTAMP => '<VERIFIED_TIMESTAMP_WITH_OFFSET>'::TIMESTAMP_TZ);
```

A child table with insufficient retention can cause the clone to fail. IGNORE TABLES WITH INSUFFICIENT DATA RETENTION can omit tables. Use it only when partial recovery is explicitly acceptable and document every missing dependency.

## 56.39 Schema historical clone

```sql
CREATE SCHEMA LAB_DB.TT_LAB_REVIEW
CLONE LAB_DB.TT_LAB
AT (TIMESTAMP => '<VERIFIED_TIMESTAMP_WITH_OFFSET>'::TIMESTAMP_TZ);
```

Reconcile the expected object inventory, cross-schema references and security controls at the chosen point. Retain the workspace until recovery sign-off. Remove only verified recovery objects under the approved cleanup policy.

## 56.40 Accidental DROP

A dropped object must still be eligible for Time Travel. Identify the correct version from history and check for conflicts first. Sections 56.41–56.43 are alternative recovery operations on hypothetical dropped objects. Run only the applicable command after confirming authorization and original parent context.

## 56.41 UNDROP TABLE

```sql
SHOW TABLES HISTORY LIKE 'CUSTOMER' IN SCHEMA LAB_DB.TT_LAB;
```

Confirm the original schema, drop time and absence of a current name collision. Restore by name only when the most recent dropped version is intended.

```sql
UNDROP TABLE LAB_DB.TT_LAB.CUSTOMER;
```

## 56.42 UNDROP SCHEMA

Inspect schema history in the original database. After verifying the correct dropped version and a free destination name, an authorized operator can run the following command.

```sql
UNDROP SCHEMA LAB_DB.TT_LAB;
```

Verify the restored tables, dependent views and access before restarting consumers.

## 56.43 UNDROP DATABASE

Confirm account, database history, original name and drop time. Restore only the intended dropped database.

```sql
UNDROP DATABASE LAB_DB;
```

Check the restored inventory, grants, integrations and dependent jobs before reconnecting applications.

## 56.44 Name conflicts and version selection

When multiple dropped versions share a name, Snowflake supports specifying the numeric object ID with IDENTIFIER, for example `UNDROP TABLE IDENTIFIER(408578)`. The number is illustrative. Verify it against the relevant Account Usage object view and the drop record. This restores the original name and cannot bypass an existing name conflict.

Preserve the live replacement, its grants and all later writes. Agree on a controlled rename and dependency plan with the owner before any restoration. Never drop the replacement merely to free the name.

## 56.45 DROP Recovery Runbook

1.  Confirm the object was dropped.
2.  Identify drop timestamp/query.
3.  Confirm retention eligibility.
4.  Check whether the object name has been reused.
5.  Preserve any new object if necessary.
6.  Execute the appropriate UNDROP operation.
7.  Validate object metadata.
8.  Validate row counts.
9.  Validate permissions and dependencies.
10. Validate application access.
11. Monitor.
12. Document the incident.

## 56.46 Time Travel Storage Impact

Large tables with high UPDATE/DELETE/MERGE activity and longer retention
can create greater historical storage consumption.

## 56.47 Monitor historical storage

```sql
SELECT id, table_catalog, table_schema, table_name, deleted,
       active_bytes, time_travel_bytes, failsafe_bytes, retained_for_clone_bytes
FROM SNOWFLAKE.ACCOUNT_USAGE.TABLE_STORAGE_METRICS
WHERE time_travel_bytes > 0
ORDER BY time_travel_bytes DESC
LIMIT 100;
```

The view can lag by 90 minutes and include dropped versions. A high byte count does not prove that a particular recovery point is available. Use section 56.16 to test the intended boundary.

## 56.48 High-Churn Tables

Frequently updated customer tables, large MERGE targets, CDC targets,
high-volume DELETE/INSERT workloads, and frequently refreshed datasets
can generate significant Time Travel storage.

## 56.49 Retention vs. Storage Tradeoff

Longer retention provides a larger recovery window but can increase
historical storage. Balance recovery objectives, incident detection
time, business criticality, and storage cost.

## 56.50 Do Not Reduce Retention Only to Save Cost

Before reducing retention, evaluate incident detection time, response
time, recovery requirements, alternative recovery mechanisms, and
business impact.

## 56.51 Time Travel and Zero-Copy Cloning

A strong recovery pattern is:

Production Object → Historical Point → Zero-Copy Recovery Clone →
Validation → Selective Restoration.

## 56.52 Time Travel and transactions

Prepare recovery tables and clones before BEGIN TRANSACTION. Snowflake DDL can implicitly commit an active transaction. Within the corrective transaction, use only the reviewed DML and validation queries. Roll back explicitly on errors or unexpected results. A rollback cannot undo an earlier committed change. Keep an independent recovery plan for issues discovered after commit.

## 56.53 Stop Writes or Keep Writes Running?

Stop writes when corruption is continuing or reconciliation is unsafe.
Writes may continue when damage is isolated and recovery can safely
preserve concurrent legitimate activity.

## 56.54 Time Zone Problems

Document incident timestamp, timestamp time zone, session time zone,
query start/end time, and application time zone. Statement-based
recovery reduces ambiguity when the query ID is available.

## 56.55 Historical Data Not Available

Investigate retention expiration, incorrect timestamps, wrong objects,
lifecycle changes, object-type limitations, retention configuration, and
incorrect statement IDs.

## 56.56 Recovery privileges

| Operation | Access to verify |
|---|---|
| Historical table query | SELECT on the affected table, parent access and warehouse access |
| Table clone | SELECT on the source and CREATE TABLE in the destination schema, with parent access |
| UNDROP TABLE | CREATE TABLE in the original schema and required parent access |
| UNDROP SCHEMA | CREATE SCHEMA in the original database |
| UNDROP DATABASE | CREATE DATABASE on the account |
| Corrective DML | Only the required privileges on the authorized destination |

Separate evidence collection from corrective writes. Check the effective role and policy-filtered visibility before treating a missing row as deleted.

## 56.57 Time Travel Recovery Role

Use a controlled least-privilege recovery role with audited access for
historical reads, recovery object creation, and controlled restoration.

## 56.58 Production Recovery Safety Rules

-   Never overwrite production blindly.
-   Never assume the incident timestamp.
-   Never restore before validating historical data.
-   Never assume all current rows are corrupted.
-   Never discard legitimate post-incident changes.
-   Never reduce retention during an active incident.
-   Never remove recovery objects before validation completes.
-   Never perform large corrective DML without a rollback strategy.

## 56.59 Recommended Recovery Pattern

Incident detected → Stop faulty process → Identify destructive query →
Verify Time Travel availability → Create historical recovery clone/table
→ Validate recovered state → Determine affected records → Restore
selectively → Validate production/application → Monitor → Document RCA.

## 56.60 Accidental DELETE recovery runbook

1. Contain the faulty job and record its commit scope, query ID and affected population.
2. Verify retention and preserve the BEFORE state in an isolated workspace.
3. Compare BEFORE and AT keys. Match candidates to independent job or audit evidence.
4. Exclude re-created keys, later authorized deletions and unresolved conflicts.
5. Coordinate writers and rehearse the exact repair with rollback. Recheck eligibility immediately before execution.
6. Restore approved keys only. Validate row-level values, totals, application access and downstream replay.
7. Record recovery time and preventive actions. Retire recovery copies after sign-off.

## 56.61 Accidental UPDATE Recovery Runbook

1.  Stop the faulty process.
2.  Identify UPDATE query ID.
3.  Query state before the statement.
4.  Create recovery clone/table.
5.  Compare current and historical values.
6.  Identify affected rows/columns.
7.  Preserve legitimate subsequent changes.
8.  Restore through controlled UPDATE/MERGE.
9.  Validate business data and application behavior.
10. Monitor and document.

## 56.62 Accidental DROP Recovery Runbook

1.  Identify the dropped object.
2.  Determine drop time.
3.  Confirm Time Travel eligibility.
4.  Check for name reuse.
5.  Preserve conflicting new objects if necessary.
6.  UNDROP the object.
7.  Validate metadata and data.
8.  Validate grants/dependencies.
9.  Validate application behavior.
10. Monitor and document.

## 56.63 Recovery Validation Checklist

-   Correct historical point identified
-   Query ID verified
-   Recovery object created
-   Row counts validated
-   Business keys validated
-   Duplicate risk checked
-   Legitimate current writes preserved
-   Schema validated
-   Application validated
-   Downstream pipelines validated
-   Security/grants validated where relevant
-   Monitoring normal
-   Faulty process corrected
-   Recovery evidence retained
-   RCA initiated

## 56.64 Time Travel Troubleshooting Checklist

-   Check retention period
-   Check object type
-   Check timestamp and time zone
-   Check statement/query ID
-   Check object name
-   Check whether object was recreated
-   Check privileges
-   Check retention configuration/inheritance
-   Check whether historical state expired
-   Verify the selected point is actually before the incident

## 56.65 SRE/DBRE Time Travel Health Review

Periodically review critical databases, schemas, tables, retention
policies, transient object usage, Time Travel storage, high-churn
tables, recovery privileges, recovery runbooks, recovery testing, and
incident detection latency.

## 56.66 Recovery drill — protect later changes

**Sandbox only.** Use a fresh session with AUTOCOMMIT enabled, an approved warehouse and an existing, isolated permanent database and schema. Run statements individually. Use unique names throughout. Stop on any creation error or unexpected output. No other writer should access these tables. Compute and retained storage may incur charges.

### 1. Confirm context and create synthetic records

```sql
SELECT CURRENT_ACCOUNT(), CURRENT_ROLE(), CURRENT_DATABASE(),
       CURRENT_SCHEMA(), CURRENT_WAREHOUSE();
SHOW PARAMETERS LIKE 'AUTOCOMMIT' IN SESSION;

CREATE TABLE TT56_SOURCE (id NUMBER, status VARCHAR)
  DATA_RETENTION_TIME_IN_DAYS = 1;

INSERT INTO TT56_SOURCE (id, status)
VALUES (1, 'ACTIVE'), (2, 'ACTIVE'), (3, 'ACTIVE');

SELECT id, status FROM TT56_SOURCE ORDER BY id;
```

Confirm three distinct IDs and start the recovery timer. The next DELETE simulates the incident.

### 2. Capture the incident ID

```sql
DELETE FROM TT56_SOURCE WHERE id = 2;
SELECT LAST_QUERY_ID() AS delete_query_id;
```

Run the SELECT immediately after the DELETE in the same session. Copy the DELETE ID from the result and verify it in query history. Intervening statements, including client-generated statements, can change LAST_QUERY_ID(). Substitute that same ID for every `<DELETE_QUERY_ID>` below. Retain the single quotes. Expect one deletion.

### 3. Simulate legitimate activity

```sql
UPDATE TT56_SOURCE SET status = 'VERIFIED' WHERE id = 1;
DELETE FROM TT56_SOURCE WHERE id = 3;
INSERT INTO TT56_SOURCE (id, status) VALUES (4, 'NEW');

SELECT id, status FROM TT56_SOURCE ORDER BY id;
```

Expect only 1 VERIFIED and 4 NEW. The later deletion of ID 3 is intentional.

### 4. Verify both sides of the incident

```sql
SELECT id, status FROM TT56_SOURCE
  BEFORE (STATEMENT => '<DELETE_QUERY_ID>') ORDER BY id;

SELECT id, status FROM TT56_SOURCE
  AT (STATEMENT => '<DELETE_QUERY_ID>') ORDER BY id;

CREATE TABLE TT56_BEFORE CLONE TT56_SOURCE
  BEFORE (STATEMENT => '<DELETE_QUERY_ID>');

SELECT id, status FROM TT56_BEFORE ORDER BY id;
```

Expect IDs 1, 2, 3 before the incident and in the clone. Expect IDs 1, 3 at the incident. Comparing only the clone with the current table would incorrectly suggest recovering both 2 and 3.

### 5. Build and verify the candidate set

```sql
CREATE TABLE TT56_CANDIDATES AS
SELECT b.id, b.status
FROM TT56_BEFORE b
WHERE NOT EXISTS (
    SELECT 1 FROM TT56_SOURCE AT (STATEMENT => '<DELETE_QUERY_ID>') a
    WHERE a.id = b.id
)
AND NOT EXISTS (
    SELECT 1 FROM TT56_SOURCE c WHERE c.id = b.id
);

SELECT id, status FROM TT56_CANDIDATES ORDER BY id;
```

Proceed only with exactly one row, 2 ACTIVE. The drill’s known incident key is a second safeguard.

### 6. Rehearse and roll back

```sql
BEGIN TRANSACTION;

INSERT INTO TT56_SOURCE (id, status)
SELECT r.id, r.status FROM TT56_CANDIDATES r
WHERE r.id = 2 AND r.status = 'ACTIVE'
  AND NOT EXISTS (SELECT 1 FROM TT56_SOURCE c WHERE c.id = r.id);

SELECT id, status FROM TT56_SOURCE ORDER BY id;
```

Check that exactly one row was inserted. Expect 1 VERIFIED, 2 ACTIVE and 4 NEW. If any transaction step fails, issue ROLLBACK before troubleshooting. End the first rehearsal with the following statements even when the results are correct.

```sql
ROLLBACK;
SELECT id, status FROM TT56_SOURCE ORDER BY id;
```

Expect the original post-incident state of 1 VERIFIED and 4 NEW. To complete the repair, repeat only the BEGIN, INSERT and SELECT block above. After the same three rows pass validation, run `COMMIT;` in that session. On any discrepancy run `ROLLBACK;` instead. Keep all DDL outside this transaction.

### 7. Verify and clean up

```sql
SELECT id, status FROM TT56_SOURCE ORDER BY id;
```

Record the committed result and elapsed time. Confirm the three expected records before cleanup. Check the account, database, schema and creation records again. Remove only objects created successfully for this drill. Skip any object of uncertain ownership.

```sql
DROP TABLE TT56_CANDIDATES;
DROP TABLE TT56_BEFORE;
DROP TABLE TT56_SOURCE;
```

Check the live table inventory. Historical versions can remain during Time Travel and Fail-safe.

## 56.67 Recovery drill acceptance criteria

| Checkpoint | Expected IDs | Evidence |
|---|---|---|
| BEFORE and clone | 1, 2, 3 | Verified DELETE ID and matching pre-change data |
| AT | 1, 3 | ID 2 alone was removed |
| Current and after rehearsal rollback | 1, 4 | Legitimate later activity remains |
| Candidate set | 2 | One ACTIVE record |
| After commit | 1, 2, 4 | VERIFIED, ACTIVE, NEW respectively |

Pass only after confirming no duplicates, no resurrection of ID 3, rollback behavior, committed results and cleanup. Record the actual recovery duration against the recovery objective. Static review cannot establish a passing drill.

## 56.68 Time Travel Decision Tree

Determine whether the object still exists. For DML incidents, identify
the destructive statement, query the historical state, create a recovery
object, validate, and selectively restore. For dropped objects,
determine whether they remain within retention and use UNDROP where
supported.

## 56.69 Production scenario

A pipeline accidentally removes records from multiple source systems when the approved scope covered one batch. Stop the faulty job and obtain the approved batch manifest. Preserve the historical state in a restricted recovery schema.

Compare keys using the full tenant, source and record identifiers. Exclude records whose deletion was authorized, then replay the subsequent change history to find legitimate updates, reinsertions and erasure requests. Route ambiguous keys to the data owner. Keep sensitive records out of tickets and shared query logs.

Serialize the repair with affected writers, validate per-source totals and sample application reads, then restart the pipeline from a verified checkpoint. Confirm downstream consumers processed each correction exactly once or deduplicated retries.

## 56.70 Time Travel Production Standards

-   Critical objects have documented retention requirements.
-   Retention aligns with recovery objectives.
-   Critical production objects are not made transient solely for cost
    savings without recovery review.
-   Recovery roles and privileges are pre-established.
-   Destructive query IDs are captured during incidents.
-   Recovery uses isolated clones/tables where practical.
-   Legitimate post-incident writes are preserved.
-   UNDROP procedures are documented.
-   Time zones are documented during incidents.
-   Recovery drills are performed periodically.
-   Historical storage is monitored.
-   Retention changes follow change management.
-   Recovery objects have cleanup procedures.
-   Every recovery produces incident evidence and RCA actions.

## 56.71 Common Time Travel Mistakes

Avoid assuming Time Travel is an unlimited backup, waiting until
retention expires, using incorrect timestamps/time zones, restoring
entire tables unnecessarily, overwriting legitimate changes, blind
INSERTs, ignoring duplicate keys, reducing retention solely for cost
savings, misunderstanding transient objects, discovering missing
privileges during incidents, deleting recovery clones too early,
treating Fail-safe like Time Travel, or running corrective DML before
validation.

## 56.72 Key Takeaways

1.  Time Travel provides access to historical Snowflake data within the
    applicable retention period.
2.  It is a core production recovery capability.
3.  It can help recover from accidental DELETE, UPDATE, MERGE, and
    supported object drops.
4.  `DATA_RETENTION_TIME_IN_DAYS` controls the intended recovery window
    within applicable limits.
5.  Retention should be based on recovery requirements.
6.  `AT` accesses a specified historical point.
7.  `BEFORE` is particularly useful for destructive-statement recovery.
8.  Statement-based recovery can reduce timestamp ambiguity.
9.  Query history is critical for identifying destructive operations.
10. Historical data should be validated before restoration.
11. Recovery clones/tables are safer than immediate production
    modification.
12. Recovery should normally be selective.
13. Legitimate post-incident writes must be preserved.
14. `UNDROP` can restore supported dropped objects within retention.
15. Name conflicts must be handled carefully.
16. Time Travel storage increases with retention and data churn.
17. Retention changes affect recovery capability.
18. Object types have different recovery characteristics.
19. Time Travel and zero-copy cloning form a powerful recovery
    combination.
20. Production recovery procedures should be tested before an incident.

## 56.73 Chapter Completion Checklist

After completing this chapter, you should be able to:

-   Explain Snowflake Time Travel and retention.
-   Configure `DATA_RETENTION_TIME_IN_DAYS`.
-   Understand object-type recovery differences.
-   Query historical data using `AT` and `BEFORE`.
-   Use timestamps, statement IDs, and offsets appropriately.
-   Find destructive queries.
-   Investigate accidental DELETE, UPDATE, and MERGE operations.
-   Create and validate recovery tables/clones.
-   Restore deleted rows and incorrect values selectively.
-   Preserve legitimate post-incident writes.
-   Recover supported dropped tables, schemas, and databases.
-   Handle UNDROP naming conflicts.
-   Analyze Time Travel storage.
-   Balance retention against storage cost.
-   Troubleshoot unavailable historical data.
-   Design recovery privileges and roles.
-   Execute production recovery runbooks.
-   Perform Time Travel recovery drills.
-   Validate recovery readiness.

### Snowflake documentation

- [AT and BEFORE](https://docs.snowflake.com/en/sql-reference/constructs/at-before)
- [Historical cloning](https://docs.snowflake.com/en/sql-reference/sql/create-clone)
- [UNDROP TABLE](https://docs.snowflake.com/en/sql-reference/sql/undrop-table)
- [UNDROP SCHEMA](https://docs.snowflake.com/en/sql-reference/sql/undrop-schema)
- [UNDROP DATABASE](https://docs.snowflake.com/en/sql-reference/sql/undrop-database)
- [Retention parameters](https://docs.snowflake.com/en/sql-reference/parameters)
- [Query history functions](https://docs.snowflake.com/en/sql-reference/functions/query_history)
- [Account Usage query history](https://docs.snowflake.com/en/sql-reference/account-usage/query_history)
- [LAST_QUERY_ID](https://docs.snowflake.com/en/sql-reference/functions/last_query_id)
- [Transactions](https://docs.snowflake.com/en/sql-reference/transactions)
- [SHOW TABLES](https://docs.snowflake.com/en/sql-reference/sql/show-tables)
- [SHOW PARAMETERS](https://docs.snowflake.com/en/sql-reference/sql/show-parameters)
- [Table storage metrics](https://docs.snowflake.com/en/sql-reference/account-usage/table_storage_metrics)
- [Time Travel](https://docs.snowflake.com/en/user-guide/data-time-travel)
- [Fail-safe](https://docs.snowflake.com/en/user-guide/data-failsafe)
- [Temporary and transient tables](https://docs.snowflake.com/en/user-guide/tables-temp-transient)

Next up is [Chapter 57 — Snowflake Fail-safe](57-snowflake-fail-safe.md).
