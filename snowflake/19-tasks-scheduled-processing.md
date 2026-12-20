# 19 — Tasks & Scheduled Processing

**Status:** Canonical documentation and static SQL review; live Snowflake execution deferred.

## Learning objectives and prerequisites

After this chapter, explain scheduled versus triggered tasks, task graph dependencies, serverless versus user-managed compute, stream-driven incremental processing, task ownership, execution history, and safe incident recovery.

**Prerequisites:** Chapters 01–18; a dedicated non-production schema, a preapproved lab warehouse or serverless task privileges, and task owner privileges for all referenced objects. The lab is first-run only and uses synthetic data. **Do not resume tasks in production without change approval.**

**Implementation flow:** Check context and object ownership → create isolated source/target/stream → create a suspended task → inspect SQL, privileges, schedule, and condition → insert test records → manually execute or resume under supervision → reconcile source and target → suspend → optional guarded cleanup.


## Overview

Snowflake Tasks provide native scheduling and orchestration for executing SQL statements, stored procedures, and data-pipeline operations inside Snowflake.

A task can execute work on a schedule, after another task completes, when a condition is satisfied, as part of a task graph, using warehouse-managed compute, or using Snowflake-managed serverless compute.

A common CDC architecture is:

```text
Source Table
     |
     v
Stream
     |
     v
Task
     |
     v
MERGE / INSERT
     |
     v
Target Table
```

Tasks allow Snowflake pipelines to run without requiring an external scheduler for every operation.

---

## 1. What Is a Snowflake Task?

A task is a Snowflake object containing execution logic, a schedule/dependency, and compute configuration.

A simple task might execute:

```sql
INSERT INTO reporting.daily_orders
SELECT *
FROM raw.orders
WHERE order_date >= CURRENT_DATE();
```

on a recurring schedule.

---

## 2. Basic Task Architecture

```text
Schedule
   |
   v
Task
   |
   v
SQL Statement
   |
   v
Target Object
```

For example:

```text
Every 5 minutes
      |
      v
PROCESS_ORDERS_TASK
      |
      v
INSERT / MERGE
      |
      v
CURATED.ORDERS
```

---

## 3. Create the Lab Environment

```sql
CREATE TABLE snowflake_tutorial.raw.task_orders (
    order_id       NUMBER,
    customer_id    NUMBER,
    status         VARCHAR,
    order_amount   NUMBER(12,2),
    updated_at     TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP()
);

CREATE TABLE snowflake_tutorial.raw.task_orders_processed (
    order_id       NUMBER,
    customer_id    NUMBER,
    status         VARCHAR,
    order_amount   NUMBER(12,2),
    processed_at   TIMESTAMP_NTZ
);

INSERT INTO snowflake_tutorial.raw.task_orders
    (order_id, customer_id, status, order_amount)
VALUES
    (1001, 501, 'NEW', 100.00),
    (1002, 502, 'NEW', 200.00);
```

---

## 4. Create a Basic Scheduled Task

A task can run using a user-managed virtual warehouse.

```sql
CREATE TASK snowflake_tutorial.raw.process_orders_task
    WAREHOUSE = tutorial_wh
    SCHEDULE = '5 MINUTES'
AS
INSERT INTO snowflake_tutorial.raw.task_orders_processed
SELECT
    order_id,
    customer_id,
    status,
    order_amount,
    CURRENT_TIMESTAMP()
FROM snowflake_tutorial.raw.task_orders;
```

This defines a task scheduled to run every five minutes. **Do not resume this illustrative task**: the INSERT rereads the entire source on every run and will duplicate rows in the target. Use it only to understand task DDL; use the safe Stream + Task lab in Section 41 for execution. In production, process changes through a stream with idempotent `MERGE`/deduplication or track an explicit watermark; test retries and overlapping schedules before enabling the task.

---

## 5. Tasks Start Suspended

Inspect the task:

```sql
SHOW TASKS
IN SCHEMA snowflake_tutorial.raw;
```

Resume it **only after replacing the non-idempotent introductory SQL with an approved implementation**:

```sql
ALTER TASK snowflake_tutorial.raw.process_orders_task
RESUME;
```

Suspend it:

```sql
ALTER TASK snowflake_tutorial.raw.process_orders_task
SUSPEND;
```

Always verify task state after deployment.

---

## 6. Inspect Tasks

```sql
SHOW TASKS;

SHOW TASKS
IN SCHEMA snowflake_tutorial.raw;

DESC TASK snowflake_tutorial.raw.process_orders_task;
```

This helps verify schedule, compute, state, task definition, dependencies, and conditions.

---

## 7. Schedule Syntax

A task can use interval-based scheduling:

```sql
SCHEDULE = '10 MINUTE'
```

Another common scheduling mechanism is CRON:

```sql
SCHEDULE = 'USING CRON 0 2 * * * UTC'
```

Always specify and document the intended timezone. Cron expressions are evaluated in the specified timezone, so daylight-saving changes may affect wall-clock schedules. For interval tasks, document cadence and expected maximum runtime separately.

---

## 8. CRON Scheduling

CRON schedules are useful for predictable calendar-based processing such as hourly, daily, weekly, month-end, and business-hour workflows.

```sql
CREATE TASK daily_processing_task
    WAREHOUSE = tutorial_wh
    SCHEDULE = 'USING CRON 0 3 * * * UTC'
AS
CALL process_daily_data();
```

Document schedules in operational runbooks.

---

## 9. Serverless Tasks

Snowflake can manage compute for tasks instead of requiring a specific virtual warehouse.

```sql
CREATE TASK serverless_processing_task
    SCHEDULE = '10 MINUTE'
AS
INSERT INTO target_table
SELECT *
FROM source_table;
```

Snowflake manages compute sizing according to the serverless task configuration and workload. **This illustrative INSERT is also non-idempotent and should not be resumed.** For a serverless triggered task, configure the required `TARGET_COMPLETION_INTERVAL` and a supported trigger, and verify the owner has `EXECUTE MANAGED TASK`.

---

## 10. User-Managed vs Serverless Tasks

| Area | User-Managed | Serverless |
|---|---|---|
| Compute | Virtual warehouse | Snowflake managed |
| Warehouse sizing | Administrator | Snowflake |
| Warehouse monitoring | Required | Reduced |
| Compute isolation | Warehouse design | Service managed |
| Cost model | Warehouse credits | Serverless consumption |
| Operational control | Higher | Simpler |

Choose based on workload predictability, isolation, cost, performance, and operational requirements.

---

## 11. Task History

Task execution history is critical during troubleshooting.

```sql
SELECT *
FROM TABLE(
    INFORMATION_SCHEMA.TASK_HISTORY(
        TASK_NAME => 'PROCESS_ORDERS_TASK',
        SCHEDULED_TIME_RANGE_START =>
            DATEADD('hour', -4, CURRENT_TIMESTAMP())
    )
)
ORDER BY SCHEDULED_TIME DESC;
```

Review scheduled time, execution state, completion time, error information, and query identifiers.

---

## 12. Check Failed Task Runs

```sql
SELECT *
FROM TABLE(
    INFORMATION_SCHEMA.TASK_HISTORY(
        SCHEDULED_TIME_RANGE_START =>
            DATEADD('day', -1, CURRENT_TIMESTAMP())
    )
)
WHERE STATE = 'FAILED'
ORDER BY SCHEDULED_TIME DESC;
```

---

## 13. Manually Execute a Task

```sql
EXECUTE TASK snowflake_tutorial.raw.process_orders_task;
```

Manual execution is useful for deployment validation, troubleshooting, controlled testing, and verifying corrected SQL.

Do not repeatedly execute production tasks manually without understanding whether the operation is idempotent.

---

## 14. Tasks with Streams

```text
Source Table
     |
     v
Stream
     |
     v
Task
     |
     v
Target
```

Create a stream:

```sql
CREATE STREAM snowflake_tutorial.raw.task_orders_stream
ON TABLE snowflake_tutorial.raw.task_orders;
```

Now the task can process only changed data.

---

## 15. Conditional Task Execution

```sql
CREATE TASK snowflake_tutorial.raw.process_order_changes
    WAREHOUSE = tutorial_wh
    SCHEDULE = '5 MINUTES'
    WHEN SYSTEM$STREAM_HAS_DATA(
        'SNOWFLAKE_TUTORIAL.RAW.TASK_ORDERS_STREAM'
    )
AS
INSERT INTO snowflake_tutorial.raw.task_orders_processed
SELECT
    order_id,
    customer_id,
    status,
    order_amount,
    CURRENT_TIMESTAMP()
FROM snowflake_tutorial.raw.task_orders_stream
WHERE METADATA$ACTION = 'INSERT'
  AND METADATA$ISUPDATE = FALSE;
```

This combines scheduling with change detection. It is **insert-only** and deliberately ignores update/delete records; consuming the stream still advances its offset across all records in the committed change window. It is not a general CDC replica. `SYSTEM$STREAM_HAS_DATA` can return false positives; TRUE does not guarantee rows will be inserted.

---

## 16. Why Use a WHEN Condition?

Without a condition, a task can wake up and run SQL even when no new data exists.

With a condition:

```text
Task evaluation
     |
     v
Stream has data?
   /       \
 No        Yes
 |          |
Skip       Execute
```

This can reduce unnecessary processing.

---

## 17. Task Graphs

Tasks can be connected through dependencies.

```text
ROOT_TASK
    |
    v
LOAD_RAW
    |
    v
TRANSFORM
    |
    v
PUBLISH
```

This creates a task graph.

---

## 18. Create a Child Task

```sql
CREATE TASK transform_orders_task
    WAREHOUSE = tutorial_wh
    AFTER load_orders_task
AS
INSERT INTO curated.orders
SELECT *
FROM raw.orders;
```

The `AFTER` dependency connects the child to its predecessor.

---

## 19. Branching Task Graph

```text
                 ROOT
                   |
                   v
               LOAD_RAW
              /        \
             v          v
      PROCESS_ORDERS  PROCESS_CUSTOMERS
             \          /
              v        v
                PUBLISH
```

Task graphs allow more sophisticated Snowflake-native orchestration. Keep graphs understandable; extremely complex business workflows may be easier to operate with an external orchestration platform.

---

## 20. Root and Child Tasks

The root task defines the primary schedule. Child tasks generally execute based on dependencies.

When troubleshooting a child task that did not run, investigate the parent chain.

---

## 21. Task Dependencies

A downstream task depends on successful progression through its graph. For graph edits, suspend the root task first, change dependencies deliberately, then resume the root and inspect task graph history. Newly created tasks are suspended; do not assume creation activates scheduling.

Troubleshooting should ask:

- Did the root run?
- Did the parent succeed?
- Was the child eligible?
- Did its WHEN condition evaluate appropriately?
- Did the child fail?

Looking only at the final task can hide the actual upstream failure.

---

## 22. Suspend Before Structural Changes

For production task graphs, use controlled change procedures:

```text
Inspect
   |
   v
Suspend as required
   |
   v
Modify
   |
   v
Validate
   |
   v
Resume
   |
   v
Verify execution
```

Do not casually recreate active production task graphs.

---

## 23. Task Failure Behavior

Tasks can fail because of SQL errors, missing objects, permission changes, schema changes, warehouse problems, resource limits, stored procedure failures, invalid data, or dependency problems.

Always capture the exact error from task history before changing the task.

---

## 24. Permissions

A task executes within Snowflake's security model.

Required privileges depend on task ownership, referenced objects, compute model, called procedures, and target tables.

A deployment can succeed while execution later fails because the task owner lacks a required privilege.

Test execution using the actual production role model.

---

## 25. Warehouse Considerations

For user-managed tasks:

```sql
SHOW WAREHOUSES LIKE 'TUTORIAL_WH';
```

Operational considerations include warehouse size, auto-suspend, auto-resume, concurrency, queueing, workload isolation, and credit consumption.

A task problem may actually be a compute problem.

---

## 26. Task Overlap

Consider what should happen when one scheduled execution takes longer than the scheduling interval.

Example:

```text
Schedule = every 5 minutes
Runtime  = 12 minutes
```

Ask whether executions can or should overlap, whether processing is idempotent, and whether two runs could modify the same data.

Never assume a high-frequency schedule is safe merely because Snowflake accepts it.

---

## 27. Scheduling Frequency

Choose frequency based on business freshness requirements, data arrival frequency, processing duration, cost, and downstream dependencies.

If the SLA is 30 minutes, executing expensive transformations every minute may provide little business value.

---

## 28. Task and Data Freshness

A task being successful does not prove the data is current.

Monitor task success, source freshness, and target freshness.

```sql
SELECT
    MAX(processed_at)
FROM snowflake_tutorial.raw.task_orders_processed;
```

A task can successfully process zero rows while upstream ingestion has stopped.

---

## 29. Task Monitoring Strategy

Monitor at least:

- task state
- last scheduled run
- last successful run
- recent failures
- execution duration
- rows/data processed
- warehouse behavior
- stream backlog
- target freshness

This provides much stronger operational coverage than checking only `SHOW TASKS`.

---

## 30. Troubleshooting — Task Did Not Run

1. Confirm the task exists with `SHOW TASKS`.
2. Verify it is resumed.
3. Check task history to determine whether it was scheduled.
4. For task graphs, inspect upstream dependencies.
5. Check whether a WHEN condition prevented execution.
6. Inspect task history for failures.

For Streams-based tasks:

```sql
SELECT SYSTEM$STREAM_HAS_DATA(
    'SNOWFLAKE_TUTORIAL.RAW.TASK_ORDERS_STREAM'
);
```

---

## 31. Troubleshooting — Task Failed

```sql
SELECT *
FROM TABLE(
    INFORMATION_SCHEMA.TASK_HISTORY(
        SCHEDULED_TIME_RANGE_START =>
            DATEADD('hour', -6, CURRENT_TIMESTAMP())
    )
)
ORDER BY SCHEDULED_TIME DESC;
```

Identify task, scheduled time, start time, completion time, state, error, and query ID.

Then investigate the failing SQL/query rather than immediately recreating the task.

---

## 32. Troubleshooting — Task Is Successful but Data Is Missing

Check:

- Did source data arrive?
- Did the stream contain changes?
- Did the WHEN condition execute?
- How many rows were processed?
- Was filtering logic correct?
- Was the expected target queried?

A technically successful task may have legitimately processed zero records.

---

## 33. Troubleshooting — Task Is Slow

Investigate query profile, warehouse size, warehouse queueing, data volume, pruning, join behavior, MERGE behavior, spilling, concurrency, and downstream contention.

Do not automatically increase warehouse size. Determine whether the bottleneck is compute, SQL design, data layout, or concurrency.

---

## 34. Troubleshooting — Stream Backlog Increasing

If backlog grows, determine whether the task is running, failing, processing slower than the arrival rate, scheduled too infrequently, facing increased volume, or using insufficient compute.

The stream itself may be healthy.

---

## 35. Production CDC Pattern

```text
Snowpipe / Streaming
        |
        v
     RAW TABLE
        |
        v
      STREAM
        |
        v
      TASK
        |
        v
      MERGE
        |
        v
   CURATED TABLE
```

Responsibilities:

```text
Ingestion → Snowpipe
Change tracking → Stream
Scheduling → Task
Incremental application → MERGE
Consumption → Curated table
```

This separation helps isolate failures.

---

## 36. Task Cost Management

For user-managed tasks, cost is strongly influenced by warehouse size, runtime, execution frequency, auto-suspend, and concurrency.

For serverless tasks, monitor serverless task consumption.

A common waste pattern is a frequent task with no new data performing expensive processing. Conditional execution can help avoid unnecessary work.

---

## 37. Idempotency

Scheduled pipelines must consider retries and manual execution.

Ask:

```text
If this task runs twice, what happens?
```

Better designs use business keys, MERGE, CDC offsets, deduplication, and transactional processing.

Manual recovery should not create silent duplicate data.

---

## 38. Production Deployment Checklist

Before enabling a task:

- Validate SQL independently.
- Verify object names.
- Verify owner/role.
- Verify privileges.
- Verify compute configuration.
- Verify schedule/timezone.
- Verify dependency graph.
- Verify WHEN condition.
- Verify idempotency.
- Verify failure/retry behavior.
- Verify monitoring.
- Verify freshness alerting.
- Verify recovery procedure.

Only then resume production execution.

---

## 39. Operational Runbook

When a Snowflake task pipeline stops processing:

1. Confirm the expected data should exist.
2. Run `SHOW TASKS`.
3. Verify task state.
4. Inspect `TASK_HISTORY`.
5. Identify the last successful run.
6. Identify the first failed or missing run.
7. Capture the exact error.
8. Check parent tasks.
9. Check `WHEN` conditions.
10. Check stream state.
11. Check warehouse/serverless compute.
12. Inspect the failing query.
13. Check permissions.
14. Check recent deployments/schema changes.
15. Determine the unprocessed data window.
16. Correct the root cause.
17. Test safely.
18. Resume the task.
19. Backfill/replay if required.
20. Verify target freshness and completeness.

---

## 40. Production Best Practices

Use explicit schedules, documented timezones, Streams for incremental processing, WHEN conditions where appropriate, task history monitoring, target freshness monitoring, idempotent SQL, meaningful task names, workload isolation, controlled task graph changes, backfill procedures, and least-privilege ownership.

Avoid scheduling everything every minute, assuming task success means data freshness, ignoring task history, recreating failed tasks before investigation, manual execution without idempotency checks, ignoring stream staleness, oversizing warehouses before query analysis, unnecessarily complex task graphs, and leaving failed pipelines without backlog monitoring.

---

## 41. Hands-On Lab

### Preflight and isolation

The following objects must belong exclusively to this lab: `ORDERS_TASK_LAB`, `ORDERS_TASK_TARGET`, `ORDERS_TASK_STREAM`, and `ORDERS_TASK`. `CREATE DATABASE IF NOT EXISTS` does not establish ownership. Run the following after the lab schema has been created and stop if any name collides with shared resources:

```sql
SELECT CURRENT_ACCOUNT_NAME(), CURRENT_ROLE(), CURRENT_WAREHOUSE(),
       CURRENT_DATABASE(), CURRENT_SCHEMA();
SHOW TABLES IN SCHEMA SNOWFLAKE_TUTORIAL.RAW;
SHOW STREAMS IN SCHEMA SNOWFLAKE_TUTORIAL.RAW;
SHOW TASKS IN SCHEMA SNOWFLAKE_TUTORIAL.RAW;
SHOW WAREHOUSES LIKE 'TUTORIAL_WH';
```

Confirm that `TUTORIAL_WH` is an approved lab warehouse, with suitable auto-suspend and cost controls. If unavailable, substitute an existing approved warehouse; do not create shared compute casually. For this exercise, the source is **append-only**. Any UPDATE/DELETE test requires a separate, explicitly designed CDC task.

### Objective

Build a Stream + Task incremental processing pipeline.

### Step 1 — Create source

```sql
CREATE TABLE snowflake_tutorial.raw.orders_task_lab (
    order_id       NUMBER,
    customer_id    NUMBER,
    amount         NUMBER(12,2),
    updated_at     TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP()
);
```

### Step 2 — Create target

```sql
CREATE TABLE snowflake_tutorial.raw.orders_task_target (
    order_id       NUMBER,
    customer_id    NUMBER,
    amount         NUMBER(12,2),
    processed_at   TIMESTAMP_NTZ
);
```

### Step 3 — Create stream

```sql
CREATE STREAM snowflake_tutorial.raw.orders_task_stream
ON TABLE snowflake_tutorial.raw.orders_task_lab;
```

### Step 4 — Create task

```sql
CREATE TASK snowflake_tutorial.raw.orders_task
    WAREHOUSE = tutorial_wh
    SCHEDULE = '5 MINUTE'
    WHEN SYSTEM$STREAM_HAS_DATA(
        'SNOWFLAKE_TUTORIAL.RAW.ORDERS_TASK_STREAM'
    )
AS
INSERT INTO snowflake_tutorial.raw.orders_task_target
SELECT
    order_id,
    customer_id,
    amount,
    CURRENT_TIMESTAMP()
FROM snowflake_tutorial.raw.orders_task_stream
WHERE METADATA$ACTION = 'INSERT'
  AND METADATA$ISUPDATE = FALSE;
```

### Step 5 — Inspect before enabling

```sql
DESC TASK snowflake_tutorial.raw.orders_task;
```

### Step 6 — Manually test before scheduling

Leave the new task **suspended** initially. Insert the two synthetic rows in Step 7, then test the task once:

```sql
EXECUTE TASK SNOWFLAKE_TUTORIAL.RAW.ORDERS_TASK;
```

Wait for the task to finish and inspect `TASK_HISTORY` and target reconciliation before enabling recurring execution. `EXECUTE TASK` schedules an execution; it does not synchronously prove success.

After a successful, reconciled manual run, optional supervised scheduling:

```sql
ALTER TASK SNOWFLAKE_TUTORIAL.RAW.ORDERS_TASK RESUME;
```

Keep the task running only for the minimum lab window, then suspend it.

### Step 7 — Generate data (perform **before** the manual execution in Step 6)

```sql
INSERT INTO snowflake_tutorial.raw.orders_task_lab
    (order_id, customer_id, amount)
VALUES
    (2001, 601, 50.00),
    (2002, 602, 75.00);
```

### Step 8 — Check stream

```sql
SELECT *
FROM snowflake_tutorial.raw.orders_task_stream;
```

### Step 9 — Inspect task history

```sql
SELECT *
FROM TABLE(
    SNOWFLAKE_TUTORIAL.INFORMATION_SCHEMA.TASK_HISTORY(
        TASK_NAME => 'ORDERS_TASK',
        SCHEDULED_TIME_RANGE_START =>
            DATEADD('hour', -1, CURRENT_TIMESTAMP())
    )
)
ORDER BY SCHEDULED_TIME DESC;
```

### Step 10 — Validate target

```sql
SELECT *
FROM snowflake_tutorial.raw.orders_task_target
ORDER BY processed_at DESC;
```

### Step 11 — Suspend after lab

**Expected acceptance:** After one successful run, the target contains **two rows**, IDs `2001` and `2002`, total amount `125.00`, with no duplicate order IDs. A second run with no new stream changes should not add rows. A scheduled run that was skipped because the stream was empty is not a failure.

```sql
SELECT COUNT(*) AS LOADED_ROWS,
       COUNT(DISTINCT ORDER_ID) AS DISTINCT_ORDERS,
       SUM(AMOUNT) AS TOTAL_AMOUNT
FROM SNOWFLAKE_TUTORIAL.RAW.ORDERS_TASK_TARGET;

SELECT ORDER_ID, CUSTOMER_ID, AMOUNT, PROCESSED_AT
FROM SNOWFLAKE_TUTORIAL.RAW.ORDERS_TASK_TARGET
ORDER BY ORDER_ID;
```

If the result differs, check task state/history, source data, stream offset, and the `WHEN` condition before retrying. A successful task does not guarantee target completeness.



```sql
ALTER TASK snowflake_tutorial.raw.orders_task
SUSPEND;
```

Do not leave unnecessary lab tasks running.

---

## Production design corrections and operational acceptance

### Task compute, ownership, and scheduling

- **User-managed:** Task specifies `WAREHOUSE`; the owner needs `EXECUTE TASK`, appropriate warehouse `USAGE`, and referenced-object privileges.
- **Serverless:** Task omits `WAREHOUSE`; the owner needs `EXECUTE MANAGED TASK`. Set minimum/maximum statement sizes or completion targets where appropriate and monitor serverless credits.
- **Triggered tasks:** Use supported event conditions (for example, `WHEN SYSTEM$STREAM_HAS_DATA(...)`) rather than polling unnecessarily; serverless triggered tasks require a target completion interval.
- **Graphs:** Maintain a clear root/child dependency map, validate failure and overlap behavior, and suspend the root before structural modifications. Do not replace active production tasks as a shortcut; replacement suspends the task and can cancel the next scheduled root run.

### Safe task history and validation

```sql
SELECT NAME, STATE, SCHEDULED_TIME, COMPLETED_TIME,
       QUERY_ID, ERROR_CODE, ERROR_MESSAGE
FROM TABLE(
    SNOWFLAKE_TUTORIAL.INFORMATION_SCHEMA.TASK_HISTORY(
        TASK_NAME => 'ORDERS_TASK',
        SCHEDULED_TIME_RANGE_START =>
            DATEADD('hour', -4, CURRENT_TIMESTAMP())
    )
)
ORDER BY SCHEDULED_TIME DESC;
```

This is an example of recent Information Schema history. Check account-level history and task graph execution history for longer incident windows, allowing for Account Usage latency. Record the query ID and exact failing statement. **Do not assume a scheduled task executed just because it was eligible.**

### Incident decision matrix

| Symptom | Evidence | Safe response |
|---|---|---|
| Task not scheduled | `SHOW TASKS`, task history, timezone | Verify suspended state, schedule, and graph root |
| Task skipped | `WHEN` condition and stream state | Confirm expected data arrival; false positives are possible |
| Task failed | Error code, query ID, role privileges | Correct SQL/permissions before retry |
| Task succeeded, target stale | Source freshness, target counts, stream offsets | Reconcile data and inspect filters |
| Duplicates after retry | Business keys, task SQL, manual runs | Stop non-idempotent replay; repair using approved dedup |
| Long runtime | Query Profile, warehouse queueing, volume | Tune based on bottleneck, not blind resizing |
| Stream approaching staleness | `SHOW STREAMS`, `STALE_AFTER` | Recover consumer and preserve replay evidence |

### Recovery and rollback

1. Suspend the **lab** task before changing its SQL or replay strategy.
2. Capture task definition, query ID, history, last successful run, and target counts.
3. Determine the missing or duplicate business-key range and whether the source stream is still valid.
4. Repair the SQL or privilege issue and test against synthetic data.
5. Replay only the approved missing range with idempotent logic; avoid resetting streams or blindly rerunning a full-table INSERT.
6. Validate source/target counts, uniqueness, freshness, cost, and downstream consumers before resuming.

### Cleanup (destructive, optional)

After confirming exclusive lab ownership and that no downstream task depends on these objects:

```sql
-- Execute only if the lab task exists:
ALTER TASK SNOWFLAKE_TUTORIAL.RAW.ORDERS_TASK SUSPEND;
DROP TASK IF EXISTS SNOWFLAKE_TUTORIAL.RAW.ORDERS_TASK;
DROP STREAM IF EXISTS SNOWFLAKE_TUTORIAL.RAW.ORDERS_TASK_STREAM;
DROP TABLE IF EXISTS SNOWFLAKE_TUTORIAL.RAW.ORDERS_TASK_TARGET;
DROP TABLE IF EXISTS SNOWFLAKE_TUTORIAL.RAW.ORDERS_TASK_LAB;
```

Never drop the shared warehouse, schema, or database as part of tutorial cleanup.

## Review and execution status

**Documentation:** Reviewed for safe DDL, task execution, conditional scheduling, observability, and recovery. **SQL:** Static review only; no Snowflake session, task run, warehouse usage, or cleanup executed. Production readiness still requires environment-specific role testing, idempotency, performance, and recovery exercises.

## Official Snowflake references

- [Introduction to tasks](https://docs.snowflake.com/en/user-guide/tasks-intro)
- [CREATE TASK](https://docs.snowflake.com/en/sql-reference/sql/create-task)
- [ALTER TASK](https://docs.snowflake.com/en/sql-reference/sql/alter-task)
- [EXECUTE TASK](https://docs.snowflake.com/en/sql-reference/sql/execute-task)
- [TASK_HISTORY](https://docs.snowflake.com/en/sql-reference/functions/task_history)
- [Triggered tasks](https://docs.snowflake.com/en/user-guide/tasks-triggered)

## 42. Acceptance Criteria

The chapter is complete when you can:

- explain Snowflake Tasks
- create a scheduled task
- use interval and CRON schedules
- distinguish user-managed and serverless tasks
- resume and suspend tasks
- inspect task definitions
- query task execution history
- manually execute a task safely
- combine Streams with Tasks
- use `SYSTEM$STREAM_HAS_DATA`
- explain conditional task execution
- design parent/child task graphs
- troubleshoot dependency failures
- identify task SQL vs compute problems
- monitor target freshness
- reason about overlapping schedules
- design idempotent scheduled processing
- manage task cost
- perform safe production recovery

---

## Key Takeaways

Snowflake Tasks provide the orchestration layer for Snowflake-native pipelines.

```text
Schedule
   |
   v
Task
   |
   v
SQL / Procedure
   |
   v
Target
```

For incremental pipelines:

```text
Source
   |
   v
Stream
   |
   v
Task
   |
   v
MERGE / INSERT
   |
   v
Target
```

Production task operations require more than confirming that the task exists.

Always monitor execution, failures, dependencies, backlog, freshness, and cost.

A successful scheduler is useful only when the expected data reaches the expected destination correctly and on time.

The next chapter is **Chapter 20 — Dynamic Tables & Declarative Pipelines**.
