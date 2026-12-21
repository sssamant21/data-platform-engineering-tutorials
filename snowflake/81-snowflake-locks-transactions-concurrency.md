# Chapter 81 — Snowflake Locks, Transactions & Concurrency

## 81.1 Overview

A slow write can spend most of its lifetime waiting. Start with the affected query ID and compare execution, warehouse queueing and transaction blocking before changing capacity. Then identify the transaction holding the resource and reconcile the business operation before any retry.

For an active incident, start at 81.37 and 81.41. For practice, use the synthetic timing exercise in 81.19 and the isolated two-session drill in 81.92.

## 81.2 Transaction basics

A transaction groups changes into one unit. For example, a batch can update an order and record its processing checkpoint together. Begin the transaction on one connection, execute and validate both writes, then commit. If either write fails, roll back the entire unit in that same session. A checkpoint committed separately could cause a retry to skip an order.

## 81.3 ACID

Transactions are commonly described using:

- Atomicity
- Consistency
- Isolation
- Durability

These properties help protect data correctness when multiple operations
occur concurrently.

For standard Snowflake tables, READ COMMITTED is the supported isolation level. Each statement reads committed data as of its start plus the transaction's own earlier writes. Successive statements can see newly committed changes from another transaction; do not assume repeatable-read or serializable isolation.

## 81.4 Autocommit

AUTOCOMMIT defaults to TRUE in Snowflake (clients can override it). Outside an explicit transaction, each successful DML statement commits independently; a failed statement is rolled back. BEGIN starts a multi-statement transaction even when AUTOCOMMIT is TRUE.

```sql
SHOW PARAMETERS LIKE 'AUTOCOMMIT' IN SESSION;
SHOW PARAMETERS LIKE 'TRANSACTION_ABORT_ON_ERROR' IN SESSION;
```

Avoid changing AUTOCOMMIT during an open transaction: setting it implicitly commits an active transaction. Set session policies before beginning work.

## 81.5 Explicit transactions

Use a fresh session in an approved sandbox with AUTOCOMMIT enabled and no active transaction. Choose an unused temporary table name. Run one statement at a time and stop on failure.

```sql
CREATE TEMP TABLE CH81_TX_DEMO (ID NUMBER, STATUS VARCHAR);
INSERT INTO CH81_TX_DEMO (ID, STATUS) VALUES (1, 'NEW');

BEGIN TRANSACTION;
UPDATE CH81_TX_DEMO SET STATUS = 'READY' WHERE ID = 1;
INSERT INTO CH81_TX_DEMO (ID, STATUS) VALUES (2, 'NEW');
SELECT ID, STATUS FROM CH81_TX_DEMO ORDER BY ID;
```

Expect exactly two rows, 1 READY and 2 NEW. Only if all statements and checks succeed, run `COMMIT;` in this session. On failure or unexpected results, run `ROLLBACK;` for the open transaction instead. Recheck the table after the decision. Rollback should leave only 1 NEW because the setup insert committed independently.

A failed statement can leave earlier successful changes pending. Application code must enforce this branch even if the client normally continues after errors. Keep DDL and AUTOCOMMIT changes outside the unit.

## 81.6 Long transactions

The lock can outlive the statement that acquired it. An application might finish an UPDATE in two seconds and spend another minute waiting for an API response before committing. A query list filtered to running UPDATE statements can miss this idle holder. Inspect open transactions as well.

## 81.7 Transaction blocking

Session A updates a standard table and leaves its transaction open. Session B tries to update the same record and can wait until A commits or rolls back.

On standard tables, UPDATE, DELETE and MERGE generally prevent conflicting UPDATE, DELETE and MERGE operations against the same table, even when keys differ. INSERT operations often can proceed concurrently; behavior depends on the operation and resource. Hybrid tables use row-level locks, so row conflicts and timeout settings differ. Do not infer that disjoint keys guarantee concurrent standard-table writes, or that ordinary SELECT statements necessarily wait behind an UPDATE.

## 81.8 Why This Matters

Blocked transactions can produce:

- Application latency
- Pipeline delay
- Timeouts
- Retries
- Connection buildup
- Downstream SLA failure

The original blocking transaction may itself appear healthy.

## 81.9 Blocking and warehouse queues

| Query history field | What the time measures | First investigation |
| --- | --- | --- |
| TRANSACTION_BLOCKED_TIME | Wait for concurrent DML | Inspect locks and transaction ownership |
| QUEUED_OVERLOAD_TIME | Warehouse overload | Compare concurrent demand with capacity |
| QUEUED_PROVISIONING_TIME | Compute provisioning | Check resume and resize events |
| EXECUTION_TIME | Statement execution | Inspect the query profile |

A single statement can accumulate several kinds of delay. Compilation and other phases can account for remaining elapsed time.

## 81.10 Critical Metric

In query history, investigate:

- TRANSACTION_BLOCKED_TIME

when transaction blocking is suspected.

## 81.11 Example

- TOTAL_ELAPSED_TIME:         65 sec
- EXECUTION_TIME:              3 sec
- QUEUED_OVERLOAD_TIME:        0 sec
- TRANSACTION_BLOCKED_TIME:   61 sec

This is not primarily a warehouse-sizing problem.

## 81.12 Wrong Remediation

Do not immediately resize a warehouse because the query took 65 seconds
when nearly all of that time was transaction blocking.

## 81.13 Correct Direction

Investigate:

- Which transaction blocked it?
- Which session owns that transaction?
- What SQL is running?
- How long has the transaction been open?
- Is it expected?
- Can it safely commit/rollback?
- Why was it left open?

## 81.14 Query History

```sql
SELECT
    QUERY_ID,
    USER_NAME,
    ROLE_NAME,
    WAREHOUSE_NAME,
    QUERY_TYPE,
    EXECUTION_STATUS,
    TOTAL_ELAPSED_TIME,
    EXECUTION_TIME,
    QUEUED_OVERLOAD_TIME,
    TRANSACTION_BLOCKED_TIME,
    START_TIME,
    END_TIME,
    ERROR_CODE
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE START_TIME >= DATEADD('hour', -2, CURRENT_TIMESTAMP())
ORDER BY START_TIME DESC;
```

These ACCOUNT_USAGE timings are in milliseconds and may arrive up to 45 minutes late. Use authorized Snowsight Query History, SHOW LOCKS and SHOW TRANSACTIONS for active incident investigation, rather than treating historical data as live. The Information Schema QUERY_HISTORY table functions provide recent query visibility, subject to privileges and result limits. Use an approved monitoring role and protect query text, error messages and patient identifiers.

## 81.15 Find High Blocking Time

```sql
SELECT
    QUERY_ID,
    USER_NAME,
    WAREHOUSE_NAME,
    QUERY_TYPE,
    TOTAL_ELAPSED_TIME,
    EXECUTION_TIME,
    TRANSACTION_BLOCKED_TIME,
    START_TIME
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE START_TIME >= DATEADD('hour', -4, CURRENT_TIMESTAMP())
  AND TRANSACTION_BLOCKED_TIME > 0
ORDER BY TRANSACTION_BLOCKED_TIME DESC;
```

## 81.16 Convert Milliseconds

```sql
SELECT
    QUERY_ID,
    TOTAL_ELAPSED_TIME / 1000 AS TOTAL_SECONDS,
    EXECUTION_TIME / 1000 AS EXECUTION_SECONDS,
    TRANSACTION_BLOCKED_TIME / 1000 AS BLOCKED_SECONDS
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE START_TIME >= DATEADD('hour', -4, CURRENT_TIMESTAMP())
ORDER BY TRANSACTION_BLOCKED_TIME DESC;
```

## 81.17 Blocking Percentage

Blocking percentage = 100 × transaction blocked time / total elapsed time. Both inputs must use the same unit; exclude zero elapsed time from the denominator.

## 81.18 Blocking Percentage SQL

```sql
SELECT
    QUERY_ID,
    TOTAL_ELAPSED_TIME,
    TRANSACTION_BLOCKED_TIME,
    ROUND(
        TRANSACTION_BLOCKED_TIME * 100.0 /
        NULLIF(TOTAL_ELAPSED_TIME, 0),
        2
    ) AS BLOCKED_PCT
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE START_TIME >= DATEADD('hour', -4, CURRENT_TIMESTAMP())
  AND TRANSACTION_BLOCKED_TIME > 0
ORDER BY BLOCKED_PCT DESC NULLS LAST;
```

## 81.19 Practice interpreting timing data

Run this read-only exercise without account history privileges. The 50% threshold is a teaching aid. Treat missing measurements as unknown even when another metric is high.

```sql
WITH samples AS (
    SELECT 'A' AS sample_id, 120000 AS elapsed_ms, 114000 AS blocked_ms, 0 AS queued_ms
    UNION ALL SELECT 'B', 60000, 0, 40000
    UNION ALL SELECT 'C', 0, 0, 0
    UNION ALL SELECT 'D', 5000, NULL, 0
    UNION ALL SELECT 'E', 10000, 3000, 3000
)
SELECT sample_id,
       ROUND(100.0 * blocked_ms / NULLIF(elapsed_ms, 0), 2) AS blocked_pct,
       CASE
         WHEN elapsed_ms IS NULL OR elapsed_ms <= 0
           OR blocked_ms IS NULL OR queued_ms IS NULL THEN 'unknown'
         WHEN blocked_ms > elapsed_ms * 0.5 THEN 'inspect locks'
         WHEN queued_ms > elapsed_ms * 0.5 THEN 'inspect queue'
         ELSE 'review full profile'
       END AS next_check
FROM samples
ORDER BY sample_id;
```

A spent 95% of elapsed time blocked. B spent two-thirds queued for overload. C has no usable denominator and D has missing telemetry. E spent 30% in each wait category, so inspect both alongside execution and compilation.

## 81.20 Common Blocking Workloads

Typical operations include:

- UPDATE
- DELETE
- MERGE
- INSERT
- DDL
- Table maintenance
- ETL
- CDC processing
- Application writes

The exact concurrency behavior depends on the operations and objects
involved.

## 81.21 MERGE in a sandbox

Use a fresh, dedicated session in an approved sandbox with AUTOCOMMIT enabled and no open transaction. Choose unused names to avoid shadowing existing tables. Run setup once, then inspect both inputs using 81.57 before running the MERGE.

```sql
CREATE TEMP TABLE CH81_SOURCE (ID NUMBER, STATUS VARCHAR);
CREATE TEMP TABLE CH81_TARGET (ID NUMBER, STATUS VARCHAR);
INSERT INTO CH81_SOURCE VALUES (1, 'READY'), (2, 'NEW');
INSERT INTO CH81_TARGET VALUES (1, 'NEW');
```

Stop on any setup or validation failure. For clean inputs, run the following block twice.

```sql
MERGE INTO CH81_TARGET AS t
USING CH81_SOURCE AS s
ON t.ID = s.ID
WHEN MATCHED THEN UPDATE SET STATUS = s.STATUS
WHEN NOT MATCHED THEN INSERT (ID, STATUS) VALUES (s.ID, s.STATUS);

SELECT ID, STATUS FROM CH81_TARGET ORDER BY ID;
```

Both runs should leave exactly two rows, 1 READY and 2 NEW. The second run can still execute updates. Stable final values alone do not prove that downstream effects happen only once. Close the dedicated session to release the temporary tables.

## 81.22 CDC example

Two change data capture pipelines merge different source feeds into one target. Each source can be unique while the combined feeds contain conflicting updates for one key. Define which version wins, serialize conflicting writes and reject stale events so a late retry cannot overwrite newer data.

## 81.23 Batch Overlap

- 01:00 ETL Batch A starts
- 01:05 ETL Batch B starts

Both modify the same target table.

The schedule itself becomes a contributing factor.

## 81.24 Application retry amplification

If the client times out while Snowflake still waits, an immediate retry can put a second copy of the same request behind the same holder. Track the original query ID and logical request ID separately.

## 81.25 Retry Principle

Retries should normally use:

- Bounded attempts
- Backoff
- Jitter
- Idempotency

Avoid immediate unlimited retries.

Retry only transient failures under an explicit error policy. After timeout or disconnect, establish whether the original query or transaction completed before retrying. Roll back a failed open transaction before returning its connection to the pool; use a durable batch or request identifier to reconcile ambiguous commits.

## 81.26 Transactions and Application Timeouts

An application timeout does not necessarily mean Snowflake stopped
processing at that point.

Investigate what happened to the underlying Snowflake query and
transaction.

## 81.27 Client Disconnect

Do not assume closing an application request automatically produced the
intended transaction outcome.

Verify transaction/query state.

## 81.28 Open transaction risk

An external API call between UPDATE and COMMIT extends the lock window. It may succeed even if the database work later rolls back. Record a durable intent with the database change when a downstream action must follow a commit.

## 81.29 Keep transactions short

Prepare immutable inputs first. Inside the transaction, recheck any state that could have changed, apply the required writes, verify affected rows and commit promptly. Perform downstream delivery separately with a deduplication key.

## 81.30 User Think Time

Interactive workflows should not unnecessarily hold a transaction open
while waiting for user input.

## 81.31 Large Transactions

Very large transactions can increase runtime, recovery complexity,
conflict window, rollback impact, and operational risk.

## 81.32 Do Not Blindly Split Transactions

Splitting one transaction into many smaller transactions changes
atomicity.

Do this only when the application/data-correctness model allows it.

## 81.33 Transaction Ownership

During an incident, identify:

- User
- Role
- Application
- Warehouse
- Query
- Pipeline
- Session
- Transaction

This is easier when workloads use dedicated service identities and query
tags.

## 81.34 Query Tags

In a dedicated lab session, set and later restore the existing query tag (if any). Do not place patient identifiers, credentials or other sensitive values in tags.

```sql
SHOW PARAMETERS LIKE 'QUERY_TAG' IN SESSION;
ALTER SESSION SET QUERY_TAG =
'service=training;chapter=81;env=lab';
-- Run approved diagnostic work here.
ALTER SESSION UNSET QUERY_TAG;
```

If a tag was explicitly set before the exercise, restore that value instead of unsetting it. Never change a shared application's session settings during an incident.

## 81.35 Application Identity

Prefer dedicated identities such as:

- SVC_PATIENT360_API
- SVC_EMPI_ETL
- SVC_REPORTING

over one shared service account.

## 81.36 Blocking investigation flow

Compare the affected request with a healthy execution of the same operation. If the extra time appears before Snowflake receives the query, inspect connection checkout and client retries. For server-side delay, apply the timing breakdown in 81.9 and capture live locks before they disappear.

## 81.37 First Five Minutes

1.  Capture affected query ID.
2.  Capture start time.
3.  Capture user.
4.  Capture warehouse.
5.  Capture SQL operation.
6.  Check `TRANSACTION_BLOCKED_TIME`.
7.  Identify other writes against the object.
8.  Check recent batch/deployment activity.
9.  Determine customer impact.
10. Avoid resizing without evidence.

## 81.38 Find Concurrent Writes

During the incident window, search query history for INSERT, UPDATE,
DELETE, MERGE, and DDL against the affected workload/object.

## 81.39 Find recent statements without exposing SQL

Use a selected database with access to Information Schema. Omit END_TIME_RANGE_END to include ongoing queries. The function applies its result limit before the outer filter. Shorten the window on busy accounts and check monitoring privileges before interpreting missing rows.

```sql
SELECT query_id, session_id, query_type, execution_status,
       start_time, end_time, transaction_blocked_time, queued_overload_time
FROM TABLE(INFORMATION_SCHEMA.QUERY_HISTORY(
    END_TIME_RANGE_START => DATEADD('minute', -15, CURRENT_TIMESTAMP()),
    RESULT_LIMIT => 10000
))
WHERE query_type IN ('INSERT', 'UPDATE', 'DELETE', 'MERGE')
ORDER BY start_time DESC;
```

Short-running hybrid-table queries may be absent from query history. Remove the type filter to investigate DDL or other statements. Use the query ID for authorized investigation in Snowsight. Keep SQL literals and raw errors out of shared incident reports.

## 81.40 Timeline Analysis

- 13:59 MERGE A begins
- 14:00 MERGE B begins
- 14:00 B starts waiting
- 14:03 application timeout
- 14:04 retry starts
- 14:05 additional waits
- 14:08 A commits
- 14:08 blocked workload proceeds

This tells the story far better than simply saying Snowflake was slow.

## 81.41 Identify the waiter and the holder

Capture live evidence first. Compare WAITING and HOLDING rows for the resource, then match transaction IDs to open transactions.

```sql
SHOW LOCKS;
SHOW TRANSACTIONS;
```

Both commands default to the current user across sessions. Role visibility can restrict the results. Account-wide IN ACCOUNT inspection requires ACCOUNTADMIN. Escalate to the designated administrator if the suspected holder is outside your view.

For historical analysis, replace the placeholder with the affected query ID and adjust the window. Account Usage data can arrive late.

```sql
SELECT w.query_id AS waiting_query_id,
       w.transaction_id AS waiting_transaction_id,
       w.object_name, w.requested_at,
       b.index AS blocker_position,
       b.value:query_id::VARCHAR AS blocker_query_id,
       b.value:transaction_id::VARCHAR AS blocker_transaction_id,
       b.value:is_snowflake::BOOLEAN AS background_process
FROM SNOWFLAKE.ACCOUNT_USAGE.LOCK_WAIT_HISTORY AS w,
     LATERAL FLATTEN(INPUT => w.blocker_queries, OUTER => TRUE) AS b
WHERE w.requested_at >= DATEADD('hour', -4, CURRENT_TIMESTAMP())
  AND w.query_id = '<waiting_query_id>'
ORDER BY w.requested_at, b.index;
```

The array contains up to 20 entries. The first query was current in the holding transaction when waiting began. Earlier statements may have acquired the lock. Background work can have empty IDs. For an observed nonempty blocker transaction ID, inspect its history and widen the window if the transaction began earlier.

```sql
SELECT transaction_id, session_id, query_id, query_type,
       start_time, end_time, execution_status
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE transaction_id = TRY_TO_NUMBER('<blocker_transaction_id>')
  AND start_time >= DATEADD('day', -1, CURRENT_TIMESTAMP())
ORDER BY start_time, query_id;
```

Use TRANSACTION_BLOCKED_TIME for the affected statement. Subtracting the holder's acquisition time from the waiter's request time mixes two events and cannot measure the wait. Overlapping timestamps alone cannot establish the blocker.

## 81.42 Long-Running Does Not Mean Blocking

A query may run for 30 minutes because it is legitimately processing
large data.

Do not cancel it merely because another workload is slow. Establish
causal evidence.

## 81.43 Cancellation

Cancellation targets a running statement, not necessarily the entire explicit transaction. Use only after the checks in 81.44 and 81.87, with the actual query ID, the necessary privileges and incident approval. Prefer the workload owner's controlled stop or completion when safe.

```sql
-- Approved incident action only; replace the placeholder.
-- SELECT SYSTEM$CANCEL_QUERY('<query_id>');
```

Verify both query and transaction state after the action. The owner may still need to roll back an open transaction.

## 81.44 Before Canceling

Determine:

- Who owns the query?
- What business process is it?
- Is it blocking production?
- Will cancellation roll back work?
- Can it be safely restarted?
- Could cancellation create partial upstream/downstream state?

## 81.45 Commit vs Rollback

For an open transaction, the correct resolution may be COMMIT or
ROLLBACK depending on application intent and data correctness.

Do not choose one simply to remove blocking.

COMMIT or ROLLBACK must be executed in the owning session and appropriate transaction scope. For an abandoned explicit transaction, an authorized operator may use SYSTEM$ABORT_TRANSACTION with the verified transaction ID only after establishing ownership, impact and approval. Do not use it merely because a statement is slow. For autocommit work, investigate the associated query instead.

## 81.46 Data Correctness First

Incident mitigation must preserve data correctness.

A fast recovery that corrupts business data is not successful recovery.

## 81.47 DDL Concurrency

Schema/object changes can interact with concurrent workloads.

Examples:

- ALTER TABLE
- DROP
- RENAME
- SWAP
- Schema deployment
- Object replacement

Coordinate production DDL with active data pipelines.

DDL executes in a separate transaction and implicitly commits an active transaction before running. A subsequent ROLLBACK does not undo that committed work. Keep schema changes outside intended atomic DML units.

## 81.48 Deployment Window

Avoid high-risk schema changes during known peak write windows unless
designed and tested for that concurrency.

## 81.49 ETL Scheduling

Concurrent starts can create contention when workloads share resources.

- 01:00 Customer load
- 01:00 EMPI MERGE
- 01:00 Claims MERGE
- 01:00 Maintenance

If SLAs permit, sequence competing jobs by completion. Illustrative start times follow.

- 01:00 EMPI
- 01:30 Claims
- 02:00 Maintenance

## 81.50 Workload Isolation

Separate warehouses can help compute contention:

- ETL_WH
- APP_WH
- BI_WH

but warehouse separation does not automatically eliminate transaction
conflicts against the same data.

## 81.51 Important Distinction

Two warehouses can still run operations that contend against overlapping
target data.

Compute isolation and transaction isolation are different concepts.

## 81.52 Multi-Cluster Warehouse

Multi-cluster warehouses can improve compute concurrency for appropriate
workloads.

They are not a universal solution for transaction blocking.

## 81.53 Scale Up

Increasing warehouse size can improve execution performance when compute
is the bottleneck.

It does not remove a logical transaction dependency.

## 81.54 Transaction Design

Ask:

- What must be atomic?
- What can be prepared before BEGIN?
- What data can overlap?
- How long is the transaction?
- What happens on retry?
- Is the operation idempotent?

## 81.55 Idempotency

A retry should not accidentally create duplicate inserts, duplicate
business events, repeated billing, or repeated state transitions.

## 81.56 MERGE and Idempotency

A properly designed MERGE can support idempotent ingestion patterns, but
correctness depends on stable business keys, source uniqueness, matching
conditions, duplicate-source handling, and update semantics.

## 81.57 Reject ambiguous merge inputs

Run after setup in 81.21. A clean result contains zero rows. Stop if either side has a null or repeated key.

```sql
SELECT 'source' AS input_name, ID, COUNT(*) AS row_count
FROM CH81_SOURCE
GROUP BY ID
HAVING ID IS NULL OR COUNT(*) > 1
UNION ALL
SELECT 'target', ID, COUNT(*)
FROM CH81_TARGET
GROUP BY ID
HAVING ID IS NULL OR COUNT(*) > 1;

SHOW PARAMETERS LIKE 'ERROR_ON_NONDETERMINISTIC_MERGE' IN SESSION;
```

Keep ERROR_ON_NONDETERMINISTIC_MERGE enabled. It protects against ambiguous updates but duplicate unmatched source rows can still produce multiple inserts. Standard table primary and unique keys generally do not enforce uniqueness. Validate a stable input batch, coordinate target writers and reject ambiguous versions unless a business rule defines a deterministic winner.

## 81.58 Transaction Failures

Determine which statement failed, whether the transaction rolled back,
whether the application retried, and whether external side effects
already occurred.

With the default TRANSACTION_ABORT_ON_ERROR = FALSE, a statement error does not automatically abort the whole explicit transaction. Roll back on any failure when the unit must be atomic; if configured TRUE, close the aborted transaction before reusing the connection. Never issue COMMIT on an unknown or failed unit of work.

## 81.59 External Side Effects

Snowflake transactions, Kafka events, and API calls do not automatically
behave as one distributed transaction.

Design failure/retry handling explicitly.

## 81.60 Stored Procedures

Stored procedures may contain multiple DML operations.

Inspect transaction boundaries rather than treating the procedure as an
opaque operation.

Snowflake stored procedures support scoped transactions: start and finish a transaction within the same scope. Do not assume a transaction begun in a caller can be committed inside a procedure, or vice versa. Test exception paths and avoid unintended implicit DDL commits.

## 81.61 Task Concurrency

Scheduled tasks can create unexpected write overlap.

Investigate task schedule, duration, previous-run duration, overlapping
pipelines, and target objects.

## 81.62 Task history

In Snowsight, compare the task's scheduled time with its actual query start and completion times. Match the run's query ID to the wait evidence. A skipped run cannot be the active writer. If the task calls a procedure, investigate the DML executed inside it.

## 81.63 Streams and CDC

Concurrency design must consider consumer pattern, transaction
boundaries, MERGE target, task scheduling, and retry behavior.

A stream offset advances when the stream is consumed by DML in a transaction that commits; reading it with SELECT alone does not advance it. Rollback does not advance that offset. Monitor staleness and coordinate task scheduling with target writes.

## 81.64 Multiple Consumers

Do not assume multiple consumers can independently mutate the same
target without coordination.

Use a separate stream per independent consumer when each must receive the full change set. Multiple consumers sharing one stream can advance its offset and deprive another consumer of changes.

## 81.65 Application Connection Pools

- 10 application pods with 30 connections each can open 300 sessions.

This does not mean all 300 should perform concurrent writes.

A session has a shared transaction context, so concurrent threads using the same connection can interfere with each other's COMMIT, ROLLBACK and session settings. Assign one connection exclusively per transaction, roll back failed units, reconcile unknown outcomes and reset session settings before pool reuse.

## 81.66 Bound Write Concurrency

Control application-side write concurrency when appropriate.

More concurrent writers do not always mean more throughput.

## 81.67 Retry storm example

If 50 clients time out and each retries once while every original statement remains active, up to 100 statements can be outstanding for 50 requests. Measure both counts. Stop admitting duplicate attempts while reconciling the original outcomes.

## 81.68 Backoff

Use bounded exponential backoff where appropriate and add jitter to
avoid synchronized retries.

## 81.69 Timeout Design

Coordinate timeouts across application, driver, load balancer, API,
Snowflake operation, and orchestration system.

Misaligned timeouts can create orphaned or repeated work.

Inspect effective settings before changing anything:

```sql
SHOW PARAMETERS LIKE 'LOCK_TIMEOUT' IN SESSION;
SHOW PARAMETERS LIKE 'HYBRID_TABLE_LOCK_TIMEOUT' IN SESSION;
SHOW PARAMETERS LIKE 'STATEMENT_TIMEOUT_IN_SECONDS' IN SESSION;
```

LOCK_TIMEOUT controls standard lock waits; hybrid row locks use HYBRID_TABLE_LOCK_TIMEOUT. STATEMENT_TIMEOUT_IN_SECONDS governs statement duration and is not a substitute for lock-wait policy. Test timeout behavior with the actual connector and table type; avoid global changes as an incident shortcut.

## 81.70 Incident Metrics

Capture:

- Blocked query count
- Transaction blocked time
- Application latency
- Application timeout count
- Retry count
- Concurrent writes
- Affected tables
- Warehouse queue time
- Execution time

## 81.71 Baseline

Know normal write duration, transaction blocked time, concurrent
writers, MERGE duration, and batch overlap.

## 81.72 Alerting

Consider alerting on sustained abnormal transaction blocked time,
blocked query count, write latency, application timeout rate, retry
rate, and pipeline SLA delay.

Use delayed ACCOUNT_USAGE data for trend reporting and RCA, not as the only real-time paging signal. Combine active monitoring, application latency/timeouts and pipeline SLA signals; choose thresholds against the workload baseline.

## 81.73 Do Not Alert on Every Wait

Brief waits may be normal.

Alert on sustained or impactful contention.

## 81.74 Patient360 Scenario

At 14:00:

- Patient360 write operations increase from 2 sec to 45 sec.

Initial assumption: Snowflake warehouse is overloaded.

## 81.75 Timing Evidence

- Total elapsed:             46 sec
- Execution:                  2 sec
- Queued overload:            0 sec
- Transaction blocked:       43 sec

## 81.76 Confirm the dependency

In this synthetic incident, EMPI_BATCH_MERGE began at 13:59. The application's waiting query ID appears in LOCK_WAIT_HISTORY with the batch transaction as the holder. Its transaction history confirms an update to the same target before the wait. This evidence supports attributing the delay to the batch.

## 81.77 Additional Finding

Application timeout of 30 seconds caused retries while the original
workload remained blocked.

## 81.78 Root Cause

A scheduled EMPI batch and an application write workload created
conflicting transaction activity against overlapping target data.

## 81.79 Contributing Factor

Application retry behavior amplified concurrency after requests timed
out.

## 81.80 Immediate Mitigation

Depending on business priority and transaction safety:

- Pause/resequence noncritical batch
- Allow blocking transaction to complete
- Reduce application retry amplification

Do not blindly cancel the blocking transaction.

## 81.81 Permanent Remediation

Possible actions:

- Separate write windows
- Reduce transaction duration
- Improve batch partitioning
- Bound application write concurrency
- Use backoff/jitter
- Improve idempotency
- Add blocking monitoring
- Document workload ownership

## 81.82 Batch Overlap Runbook

1.  Capture affected queries.
2.  Check transaction blocked time.
3.  Identify concurrent write workloads.
4.  Identify target objects.
5.  Build timeline.
6.  Determine blocking workload.
7.  Determine business priority.
8.  Determine safe commit/rollback/cancel options.
9.  Mitigate minimum workload.
10. Validate data.
11. Validate application latency.
12. Review scheduling.
13. Prevent recurrence.

## 81.83 Application Write Runbook

1.  Capture application request ID.
2.  Capture Snowflake query ID.
3.  Compare app latency with Snowflake timing.
4.  Check transaction blocked time.
5.  Check query execution time.
6.  Check warehouse queueing.
7.  Check concurrent writers.
8.  Check application retries.
9.  Check connection-pool concurrency.
10. Determine transaction boundary.
11. Mitigate.
12. Validate data correctness.
13. Monitor.

## 81.84 MERGE Blocking Runbook

1.  Identify MERGE query.
2.  Identify target table and source.
3.  Check start time and transaction blocked time.
4.  Find concurrent target writers.
5.  Determine overlap.
6.  Review batch schedule and transaction duration.
7.  Review retry behavior.
8.  Apply safe mitigation.
9.  Validate target data.
10. Adjust scheduling/design.

## 81.85 Long Transaction Runbook

1.  Identify transaction owner/session/application.
2.  Determine start time and statements.
3.  Determine whether transaction is expected.
4.  Identify blocked workloads and business impact.
5.  Contact workload owner.
6.  Determine correct commit/rollback/cancel action.
7.  Apply approved action.
8.  Validate data.
9.  Fix application transaction lifecycle.

## 81.86 Retry Storm Runbook

1.  Confirm timeout and retry increase.
2.  Identify original dependency.
3.  Bound new retries.
4.  Add/increase backoff if safe.
5.  Reduce write concurrency if appropriate.
6.  Restore underlying dependency.
7.  Validate outstanding requests.
8.  Check duplicate processing.
9.  Review retry policy.

## 81.87 Cancellation Runbook

Before cancellation:

- [ ] Query identified
- [ ] Owner identified
- [ ] Business process identified
- [ ] Blocking relationship established
- [ ] Data impact understood
- [ ] Restart/recovery understood
- [ ] Approval obtained

If cancellation is appropriate:

```sql
-- Approved incident action only; replace the placeholder.
-- SELECT SYSTEM$CANCEL_QUERY('<query_id>');
```

Afterward validate rollback/state, dependent workloads, and application
recovery, and document the action.

Run the cancellation statement only with the actual verified query ID and approval. Confirm via live transaction/lock inspection whether locks remain. If the owning session is unavailable and an explicit transaction is abandoned, escalate to an authorized operator to assess SYSTEM$ABORT_TRANSACTION; never assume query cancellation closed it. Reconcile committed data and any external effects before restarting.

## 81.88 Transaction RCA Template

```text
Incident:
Environment:
Application:
Pipeline:
Affected object:
Affected query:
Blocked query:
Blocking workload:
Incident start:
Last known good:
First known bad:
Total elapsed time:
Execution time:
Queued overload time:
Transaction blocked time:
Transaction owner:
Application owner:
Warehouse:
Concurrent writers:
Batch schedule:
Application retries:
Connection pool:
Root cause:
Contributing factors:
Immediate mitigation:
Data validation:
Permanent remediation:
Monitoring improvement:
Owner:
Due date:
```

## 81.89 Preventive Controls

Production controls should include:

- Short transactions
- Clear workload ownership
- Controlled write concurrency
- Non-overlapping batch schedules
- Idempotent retries
- Backoff and jitter
- Query tagging
- Dedicated service identities
- Transaction monitoring
- Runbooks

## 81.90 Change Management

Before introducing a new writer against an existing production table,
review existing writers, write frequency, transaction duration, batch
windows, MERGE strategy, retry policy, business keys, and idempotency.

## 81.91 Capacity Testing

Test:

- 1 writer
- 5 writers
- 10 writers
- Expected production concurrency
- Burst concurrency
- Retry behavior

## 81.92 Two-session lock drill

Use two separate, disposable sessions A and B under the same authorized lab user and role, plus an observer session. Select the same isolated sandbox database and schema in each. Verify distinct session IDs, AUTOCOMMIT enabled and no open transactions. Replace CH81_LOCK_DEMO_7F31 throughout with a unique unused name. Use a shared standard table because temporary tables are private to a session.

```sql
SELECT CURRENT_SESSION(), CURRENT_DATABASE(), CURRENT_SCHEMA(), CURRENT_TRANSACTION();
SHOW PARAMETERS LIKE 'AUTOCOMMIT' IN SESSION;
```

**A — setup and hold.** Stop on any setup error, including an existing name. Confirm the insert succeeded before beginning.

```sql
CREATE TRANSIENT TABLE CH81_LOCK_DEMO_7F31 (ID NUMBER, VAL NUMBER);
INSERT INTO CH81_LOCK_DEMO_7F31 VALUES (1, 0);
BEGIN TRANSACTION;
UPDATE CH81_LOCK_DEMO_7F31 SET VAL = 1 WHERE ID = 1;
```

**B — request the same resource.** Verify the committed value is still zero. Set the timeout before beginning. Run the update separately so you can observe it.

```sql
SELECT VAL FROM CH81_LOCK_DEMO_7F31 WHERE ID = 1;
ALTER SESSION SET LOCK_TIMEOUT = 30;
BEGIN TRANSACTION;
UPDATE CH81_LOCK_DEMO_7F31 SET VAL = 2 WHERE ID = 1;
```

**Observer — capture the wait.** Immediately run the SHOW commands in 81.41. Look for A holding and B waiting. Record both transaction IDs and B's query ID. B may time out before observation. The lock timeout applies to lock acquisition and other statement limits can fire earlier.

**Release and verify.** In A run `ROLLBACK;` promptly. When B returns, whether successful or timed out, issue `ROLLBACK;` in B if its transaction remains open. Follow the same cleanup on unexpected errors. Verify CURRENT_TRANSACTION() is NULL in both sessions and confirm the test locks have cleared. If a session is lost, resolve its state before cleanup.

**A — verify before removal.** Expect one row with ID 1 and VAL 0. Only after verifying the object belongs to this run and both transactions have ended, execute the commented drop manually. Close the disposable sessions to discard test settings.

```sql
SELECT ID, VAL FROM CH81_LOCK_DEMO_7F31;
-- DROP TABLE CH81_LOCK_DEMO_7F31;
```

## 81.93 Operational Ownership

Every critical write pipeline should document:

- Owner
- Schedule
- Target tables
- Warehouse
- Service identity
- Expected duration
- Retry policy
- Recovery procedure
- SLA

## 81.94 Query Tag Standard

Example:

- env=prod
- service=patient360
- pipeline=empi-cdc
- operation=merge

## 81.95 Transaction Monitoring Dashboard

Include:

- Transaction blocked time
- Blocked query count
- Top blocked workloads
- Top writers
- MERGE duration
- UPDATE duration
- DELETE duration
- Application timeouts
- Retries
- Pipeline SLA

## 81.96 Blocking percentage dashboard

For a workload, divide summed blocked milliseconds by summed elapsed milliseconds over the same measured queries. Include zero-wait writes. Averaging per-query percentages gives a short request as much weight as a long batch. Summed query time can exceed wall-clock time when writes overlap.

## 81.97 Rank write workloads

The following report groups measured writes by identity, warehouse and operation. It excludes incomplete timings. Use query tags to separate pipelines that share an identity.

```sql
SELECT user_name, warehouse_name, query_type,
       COUNT(*) AS measured_writes,
       SUM(CASE WHEN transaction_blocked_time > 0 THEN 1 ELSE 0 END) AS blocked_writes,
       SUM(transaction_blocked_time) / 1000.0 AS blocked_seconds,
       ROUND(100.0 * SUM(transaction_blocked_time)
             / NULLIF(SUM(total_elapsed_time), 0), 2) AS blocked_pct
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE start_time >= DATEADD('hour', -4, CURRENT_TIMESTAMP())
  AND query_type IN ('INSERT', 'UPDATE', 'DELETE', 'MERGE')
  AND total_elapsed_time > 0
  AND transaction_blocked_time IS NOT NULL
GROUP BY user_name, warehouse_name, query_type
ORDER BY blocked_seconds DESC;
```

Sections 81.98 and 81.99 count only affected queries across all statement types. Their counts answer a different question.

## 81.98 Top Blocked Users

```sql
SELECT
    USER_NAME,
    COUNT(*) AS BLOCKED_QUERIES,
    SUM(TRANSACTION_BLOCKED_TIME) / 1000 AS BLOCKED_SECONDS
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE START_TIME >= DATEADD('hour', -4, CURRENT_TIMESTAMP())
  AND TRANSACTION_BLOCKED_TIME > 0
GROUP BY USER_NAME
ORDER BY BLOCKED_SECONDS DESC;
```

## 81.99 Top Blocked Warehouses

```sql
SELECT
    WAREHOUSE_NAME,
    COUNT(*) AS BLOCKED_QUERIES,
    SUM(TRANSACTION_BLOCKED_TIME) / 1000 AS BLOCKED_SECONDS
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE START_TIME >= DATEADD('hour', -4, CURRENT_TIMESTAMP())
  AND TRANSACTION_BLOCKED_TIME > 0
GROUP BY WAREHOUSE_NAME
ORDER BY BLOCKED_SECONDS DESC;
```

A warehouse appearing here does not prove warehouse capacity caused the
blocking.

## 81.100 Incident Communication

> Current evidence shows the affected writes are spending most of their elapsed time waiting on transaction blocking rather than warehouse queueing or SQL execution. We identified an overlapping batch MERGE against the same target during the incident window. The team is validating the safest mitigation while preserving transaction and data correctness.

Avoid saying "Snowflake is locked" without evidence.

## 81.101 Blameless Language

Prefer:

> The batch schedule overlapped the application write window.

rather than assigning individual blame.

Focus corrective actions on system design and controls.

## 81.102 Common Mistakes

Avoid:

- Resizing warehouse for transaction blocking
- Assuming every slow write is compute
- Ignoring TRANSACTION_BLOCKED_TIME
- Canceling long queries without causal evidence
- Killing a transaction without understanding data impact
- Leaving transactions open unnecessarily
- Calling external APIs inside long transaction windows
- Unlimited retries
- Immediate retries without backoff
- Unbounded connection pools
- Too many concurrent writers
- Overlapping heavy MERGE jobs
- Assuming separate warehouses eliminate data conflicts
- Using ACCOUNTADMIN to troubleshoot application behavior
- No query tagging
- Shared service identities
- No workload owner
- No batch schedule documentation
- No blocking alerts
- No data validation after mitigation

## 81.103 SRE/DBRE Checklist

- [ ] Incident scope captured
- [ ] Affected query IDs captured
- [ ] User/role/warehouse captured
- [ ] Target object/query type identified
- [ ] Total elapsed/execution/queue/transaction blocked time checked
- [ ] Blocking percentage calculated
- [ ] Concurrent writes identified
- [ ] Batch overlap/task schedules checked
- [ ] Application retries/connection pool checked
- [ ] Transaction boundary understood
- [ ] Business priority established
- [ ] Blocking workload owner identified
- [ ] Safe mitigation determined
- [ ] Cancellation impact reviewed
- [ ] Data correctness validated
- [ ] Application recovery validated
- [ ] Retry amplification stopped
- [ ] Permanent remediation assigned
- [ ] Monitoring/runbook updated

## 81.104 Decision guide

| Evidence | Next action | Recovery check |
| --- | --- | --- |
| High blocked time | Match waiter and holder, confirm owner and agree on a safe resolution | Locks clear and writes reconcile |
| High overload queue time | Inspect concurrent demand and scheduling | Queue time returns to baseline |
| High execution time | Compare query profiles and input volume | Execution improves on comparable inputs |
| Several delays | Build a timeline and address each contributor | End-to-end latency and retries recover |
| Missing telemetry | Check role, time range, history lag and live state | Confirm coverage before attributing cause |

## 81.105 Quick Reference

```sql
SELECT
    CURRENT_USER(),
    CURRENT_ROLE(),
    CURRENT_WAREHOUSE(),
    CURRENT_DATABASE(),
    CURRENT_SCHEMA();

SELECT
    QUERY_ID,
    USER_NAME,
    WAREHOUSE_NAME,
    QUERY_TYPE,
    TOTAL_ELAPSED_TIME,
    EXECUTION_TIME,
    QUEUED_OVERLOAD_TIME,
    TRANSACTION_BLOCKED_TIME,
    START_TIME
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE START_TIME >= DATEADD('hour', -4, CURRENT_TIMESTAMP())
  AND TRANSACTION_BLOCKED_TIME > 0
ORDER BY TRANSACTION_BLOCKED_TIME DESC;

SELECT
    QUERY_ID,
    ROUND(
        TRANSACTION_BLOCKED_TIME * 100.0 /
        NULLIF(TOTAL_ELAPSED_TIME, 0),
        2
    ) AS BLOCKED_PCT
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE START_TIME >= DATEADD('hour', -4, CURRENT_TIMESTAMP())
  AND TRANSACTION_BLOCKED_TIME > 0
ORDER BY BLOCKED_PCT DESC NULLS LAST;

SHOW LOCKS;
SHOW TRANSACTIONS;
```

## 81.106 Key Principles

1.  Slow queries are not always executing slowly.
2.  Separate compute queueing from transaction blocking.
3.  Check `TRANSACTION_BLOCKED_TIME`.
4.  High blocked time is not fixed by warehouse resizing.
5.  Identify both blocked and blocking workloads.
6.  Build a transaction timeline.
7.  Long-running does not automatically mean blocking.
8.  Do not cancel workloads without causal evidence.
9.  Preserve data correctness during mitigation.
10. Keep transaction duration as short as practical.
11. Do slow preparation before opening a transaction where possible.
12. Avoid unnecessary external work inside transactions.
13. Understand transaction boundaries.
14. Coordinate concurrent writers.
15. Overlapping MERGE workloads can create contention.
16. Separate warehouses do not guarantee absence of transaction
    conflicts.
17. Multi-cluster warehouses do not universally solve transaction
    blocking.
18. Bound application write concurrency.
19. Avoid unlimited retries.
20. Use backoff and jitter.
21. Design retries to be idempotent.
22. Coordinate application and Snowflake timeouts.
23. Monitor connection-pool concurrency.
24. Document batch schedules.
25. Avoid unnecessary write-window overlap.
26. Use dedicated service identities.
27. Use query tags.
28. Establish workload ownership.
29. Monitor transaction blocked time.
30. Monitor blocked query count.
31. Compare blocking against workload baseline.
32. Validate data after transaction incidents.
33. Reconcile temporary operational changes.
34. Test concurrent writes before production.
35. Test retry behavior.
36. Test failure recovery.
37. Separate root cause from retry amplification.
38. Keep incident communication evidence based.
39. Keep RCA blameless.
40. Fix transaction design rather than repeatedly treating symptoms.

## 81.107 Chapter Completion Checklist

After completing this chapter, you should be able to:

-   Explain Snowflake transaction fundamentals.
-   Understand explicit and implicit transaction behavior.
-   Distinguish transaction blocking from warehouse queueing.
-   Use transaction blocked time during investigations.
-   Calculate blocking percentage.
-   Identify affected write workloads.
-   Investigate concurrent MERGE/UPDATE/DELETE operations.
-   Build a blocking timeline.
-   Distinguish blocked from blocking workloads.
-   Investigate long-running transactions.
-   Safely evaluate query cancellation.
-   Protect data correctness during mitigation.
-   Understand why warehouse scaling does not solve logical blocking.
-   Understand why separate warehouses do not eliminate data conflicts.
-   Design shorter transaction windows.
-   Control application write concurrency.
-   Design bounded retries with backoff and jitter.
-   Design idempotent retry behavior.
-   Investigate connection-pool amplification.
-   Troubleshoot overlapping batch workloads.
-   Troubleshoot retry storms.
-   Execute blocking, MERGE, long-transaction, retry-storm, and
    cancellation runbooks.
-   Build transaction monitoring dashboards.
-   Produce an evidence-based transaction RCA.
-   Implement preventive transaction/concurrency controls.

## Official references

- [Transactions and locking](https://docs.snowflake.com/en/sql-reference/transactions)
- [Session parameters](https://docs.snowflake.com/en/sql-reference/parameters)
- [SHOW LOCKS](https://docs.snowflake.com/en/sql-reference/sql/show-locks)
- [SHOW TRANSACTIONS](https://docs.snowflake.com/en/sql-reference/sql/show-transactions)
- [LOCK_WAIT_HISTORY](https://docs.snowflake.com/en/sql-reference/account-usage/lock_wait_history)
- [QUERY_HISTORY](https://docs.snowflake.com/en/sql-reference/account-usage/query_history)
- [MERGE](https://docs.snowflake.com/en/sql-reference/sql/merge)
- [Query cancellation](https://docs.snowflake.com/en/sql-reference/functions/system_cancel_query)
- [Transaction abort](https://docs.snowflake.com/en/sql-reference/functions/system_abort_transaction)
- [Streams](https://docs.snowflake.com/en/user-guide/streams-intro)
- [Recent query history](https://docs.snowflake.com/en/sql-reference/functions/query_history)

[Previous — Production incident investigation](80-snowflake-production-incident-investigation-runbook.md) · [Next — Resource contention and queueing](82-snowflake-resource-contention-queueing.md)
