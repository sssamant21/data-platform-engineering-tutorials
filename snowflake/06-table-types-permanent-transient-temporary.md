# 06 — Table Types: Permanent, Transient & Temporary

**Status:** Canonical  
**Part:** 2 — Data Objects & SQL  
**Goal:** Understand Snowflake permanent, transient, and temporary tables; their lifecycle, Time Travel, Fail-safe, recovery implications, cost tradeoffs, and production selection.

## Learning objectives and prerequisites

After this chapter, you should be able to explain **why** permanent, transient, and temporary tables have different recovery guarantees; choose a type based on data criticality and rebuild capability; create all three in a controlled lab; and validate their metadata and session behavior.

**Prerequisites:** Chapters 01–05, basic SQL, a dedicated non-production Snowflake account, a lab-owned database/schema, an authorized role, and an available warehouse for DML. SQL execution and stored data may incur charges. **All examples are statically reviewed; live lab execution remains deferred.**

**Implementation sequence:** Confirm namespace and ownership → create three uniquely named tables → insert and verify rows → inspect table metadata → test session boundaries → perform guarded cleanup.

## 1. Why table type matters
Snowflake supports three primary table lifecycles: **permanent**, **transient**, and **temporary**. Choosing among them is not merely syntax; it changes persistence and data-protection behavior.

```text
Table type
  ├─ Permanent  → durable business data
  ├─ Transient  → durable across sessions, recreatable working data
  └─ Temporary  → session-scoped scratch data
```

## 2. Permanent tables
A normal `CREATE TABLE` creates a permanent table.

```sql
CREATE TABLE CUSTOMER (
    CUSTOMER_ID NUMBER,
    CUSTOMER_NAME VARCHAR,
    CREATED_AT TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP()
);
```

Use permanent tables for data whose durability and recovery options matter: curated business data, facts/dimensions, authoritative application data, audit data, and other production datasets.

## 3. Permanent-table lifecycle
Conceptually:

```text
Active data
   ↓
Historical versions available through Time Travel
   ↓
Object/rows changed or dropped
   ↓
Time Travel retention window
   ↓
Fail-safe period
   ↓
Expiration
```

Time Travel and Fail-safe solve different problems. **Time Travel** provides user-accessible historical query/recovery operations within retention. **Fail-safe** is a Snowflake-managed, non-queryable recovery period for permanent tables after Time Travel. Permanent tables have a seven-day Fail-safe period; temporary and transient tables have none.

## 4. Time Travel
Time Travel lets authorized users query or restore historical data within the configured retention period.

```sql
SELECT *
FROM CUSTOMER
AT (TIMESTAMP => DATEADD('minute', -10, CURRENT_TIMESTAMP()));
```

A statement-based investigation can use a known query ID:

```sql
SELECT *
FROM CUSTOMER
BEFORE (STATEMENT => '<query-id>');
```

Time Travel is covered deeply in Tutorial 56.

## 5. Inspect retention
```sql
SHOW TABLES LIKE 'CUSTOMER';

SELECT
    TABLE_NAME,
    RETENTION_TIME
FROM INFORMATION_SCHEMA.TABLES
WHERE TABLE_NAME = 'CUSTOMER';
```

Set retention deliberately:

```sql
ALTER TABLE CUSTOMER
SET DATA_RETENTION_TIME_IN_DAYS = 1;
```

Do not change retention globally just to reduce storage without understanding recovery requirements.

## 6. Fail-safe
Fail-safe is an additional Snowflake-managed recovery period for permanent data after Time Travel has ended. It is intended for exceptional recovery and is operated by Snowflake.

Fail-safe is **not**:
- a user-queryable backup system,
- a replacement for Time Travel,
- a substitute for replication/DR,
- or an application recovery workflow.

## 7. Transient tables
Create a transient table explicitly:

```sql
CREATE TRANSIENT TABLE STAGING_CUSTOMER (
    CUSTOMER_ID NUMBER,
    CUSTOMER_NAME VARCHAR,
    SOURCE_FILE VARCHAR
);
```

Transient tables persist across sessions until dropped. They are appropriate for data that must survive session boundaries but can be recreated from another reliable source.

## 8. Good transient use cases
Typical candidates include staging data, ETL/ELT working tables, intermediate transformations, reproducible derived datasets, and pipeline work areas.

```text
Reliable source
    ↓
Transient staging
    ↓
Transform / validate
    ↓
Permanent curated data
```

## 9. Transient is not temporary
A transient table does **not** disappear when the session ends.

```text
TRANSIENT
Session A creates table
Session A ends
Session B connects
Table still exists
```

It remains until explicitly dropped or otherwise removed.

## 10. Transient Time Travel
Transient tables support limited Time Travel retention. For example:

```sql
CREATE TRANSIENT TABLE STAGING_ORDER (
    ORDER_ID NUMBER,
    PAYLOAD VARIANT
)
DATA_RETENTION_TIME_IN_DAYS = 1;
```

Keep the retention design aligned with the fact that transient data is expected to be reproducible.

## 11. Transient tables and Fail-safe
Transient tables do **not** have Fail-safe. That is a key recovery tradeoff.

Do not classify critical unrecoverable data as transient merely to reduce historical-storage cost.

## 12. Temporary tables
Temporary tables are session-scoped.

```sql
CREATE TEMPORARY TABLE TEMP_CUSTOMER (
    CUSTOMER_ID NUMBER,
    CUSTOMER_NAME VARCHAR
);
```

The shorter form is also valid:

```sql
CREATE TEMP TABLE TEMP_CUSTOMER (
    CUSTOMER_ID NUMBER
);
```

## 13. Temporary-table lifecycle
```text
Session starts
    ↓
CREATE TEMP TABLE
    ↓
Use scratch/intermediate data
    ↓
Session ends
    ↓
Temporary table removed
```

Temporary tables are useful for session-local calculations and intermediate work.

## 14. Session scope
A temporary table is visible only within the session in which it was created. It should not be used as a durable handoff mechanism between independent jobs or sessions.

## 15. Connection-pool warning
Application connection pools can make temporary-table behavior surprising:

```text
Request 1 → Connection / Session A → creates TMP_CUSTOMER
Request 2 → Connection / Session B → TMP_CUSTOMER not found
```

If an application relies on temporary objects, understand whether it is guaranteed to reuse the same Snowflake session.

## 16. Name conflicts and shadowing
Temporary objects can use names that overlap with other objects in the same namespace, which can create confusing resolution behavior. **Important:** A session's temporary table can shadow a permanent or transient table of the same name, even when referenced with a fully qualified name. A careless `DROP TABLE` can therefore target the temporary object instead of the persistent one. Prefer clear names such as `TMP_CUSTOMER` and avoid ambiguous production naming.

## 17. Comparison

**Retention details:** For transient and temporary tables, Time Travel retention is **0 or 1 day**; the default is 1 day. Temporary-table history ends when its creating session ends, even if its configured retention would otherwise be longer. Permanent tables support 0 or 1 day on Standard Edition, and up to 90 days on Enterprise Edition or higher where applicable. Permanent tables have a fixed seven-day Fail-safe period; transient and temporary tables have none. Confirm current edition and retention policy before setting values.

| Capability | Permanent | Transient | Temporary |
|---|---|---|---|
| Persists across sessions | Yes | Yes | No |
| Session scoped | No | No | Yes |
| Time Travel | Yes | Limited | Limited |
| Fail-safe | Yes | No | No |
| Typical use | Durable business data | Re-creatable staging/work data | Session scratch data |

## 18. Decision model
Ask:

```text
Must data survive the session?
   ├─ No → Temporary may fit
   └─ Yes
       ↓
Is Fail-safe / stronger recovery protection required?
   ├─ Yes → Permanent
   └─ No
       ↓
Can data be reliably recreated?
   ├─ Yes → Transient may fit
   └─ No → Permanent
```

## 19. Production architecture pattern
A practical architecture is:

```text
Source
  ↓
RAW              Permanent
  ↓
STAGING          Transient
  ↓
CURATED          Permanent
  ↓
Analytics / Apps

Inside a transformation session:
TMP_*            Temporary
```

The exact design depends on recovery requirements, not merely layer names.

## 20. Transient schemas
A schema can be transient:

```sql
CREATE TRANSIENT SCHEMA STAGING;
```

Tables created in a transient schema are transient by default. This can be useful for a deliberately re-creatable work area.

## 21. Transient databases
A database can also be transient:

```sql
CREATE TRANSIENT DATABASE ETL_WORK;
```

This is a broad recovery decision. Do not make an entire database transient without reviewing every dataset that will live inside it.

## 22. Inspect table types
```sql
SHOW TABLES;
```

Metadata inspection:

```sql
SELECT
    TABLE_CATALOG,
    TABLE_SCHEMA,
    TABLE_NAME,
    TABLE_TYPE,
    IS_TRANSIENT,
    RETENTION_TIME
FROM INFORMATION_SCHEMA.TABLES
ORDER BY TABLE_SCHEMA, TABLE_NAME;
```

## 23. Operational audit
When auditing transient objects, ask:
- Is the table truly re-creatable?
- Where is the authoritative source?
- How long would a rebuild take?
- Is the source retained long enough?
- Would loss interrupt a critical production service?
- Is the documented recovery procedure tested?

## 24. Anti-pattern: transient everywhere
Reducing Fail-safe storage can lower cost, but converting every table to transient weakens recovery protection. Cost optimization must not silently become a recovery-risk decision.

## 25. Anti-pattern: critical data only in temporary tables
Temporary tables disappear with the session. Do not use them as the sole copy of data that another job, user, or later session requires.

## 26. Anti-pattern: treating Fail-safe as backup
Fail-safe is not a normal backup interface. Production recovery should be designed around Time Travel, source replay, cloning, replication/DR, and documented runbooks as appropriate.

## 27. Storage-cost consideration
Historical data retained for Time Travel and Fail-safe can contribute to storage. Optimize retention based on business and recovery objectives, not just the smallest possible bill.

## 28. Hands-on lab

### What this implementation demonstrates

The three tables hold the same simple structure but have different persistence and recovery behavior. **Why it matters:** table type is a data-protection decision, not a query-performance optimization switch. Use a unique, exclusively owned lab namespace; `IF NOT EXISTS` does not guarantee that an existing database or schema is safe to reuse.

**Before setup, verify identity and naming conflicts:**

```sql
SELECT CURRENT_ACCOUNT_NAME(), CURRENT_USER(), CURRENT_ROLE(), CURRENT_DATABASE();
SHOW TABLES IN SCHEMA SNOWFLAKE_TUTORIAL.TABLE_TYPES;
```

The `SHOW` statement assumes the lab schema already exists; if it does not, create it in the isolated account first. If any of the intended table names already exists, stop and choose new names rather than overwriting objects.


**Prerequisites:** Use a dedicated training account and verify the `SNOWFLAKE_TUTORIAL.TABLE_TYPES` schema is lab-owned. `IF NOT EXISTS` does not prove the database or schema is empty. The three table names are reserved for this exercise; do not run `CREATE TABLE` against pre-existing objects with the same names. Temporary tables exist only within the session that creates them.

```sql
CREATE DATABASE IF NOT EXISTS SNOWFLAKE_TUTORIAL;
CREATE SCHEMA IF NOT EXISTS SNOWFLAKE_TUTORIAL.TABLE_TYPES;

USE DATABASE SNOWFLAKE_TUTORIAL;
USE SCHEMA TABLE_TYPES;

CREATE TABLE PERMANENT_CUSTOMER (
    CUSTOMER_ID NUMBER,
    CUSTOMER_NAME VARCHAR
);

CREATE TRANSIENT TABLE TRANSIENT_CUSTOMER (
    CUSTOMER_ID NUMBER,
    CUSTOMER_NAME VARCHAR
);

CREATE TEMP TABLE TEMP_CUSTOMER (
    CUSTOMER_ID NUMBER,
    CUSTOMER_NAME VARCHAR
);
```

Load each table:

```sql
INSERT INTO PERMANENT_CUSTOMER VALUES (1, 'Alice');
INSERT INTO TRANSIENT_CUSTOMER VALUES (2, 'Bob');
INSERT INTO TEMP_CUSTOMER VALUES (3, 'Carol');

SELECT * FROM SNOWFLAKE_TUTORIAL.TABLE_TYPES.PERMANENT_CUSTOMER;
SELECT * FROM SNOWFLAKE_TUTORIAL.TABLE_TYPES.TRANSIENT_CUSTOMER;
-- In the creating session, this returns Carol. After the session ends, it is unavailable.
SELECT * FROM SNOWFLAKE_TUTORIAL.TABLE_TYPES.TEMP_CUSTOMER;
```

**Expected results:** Each table returns one customer row: Alice from the permanent table, Bob from the transient table, and Carol from the temporary table. The temporary table is accessible only in the session where it was created.

## 29. Inspect metadata

**Why:** `SHOW TABLES` and Information Schema help distinguish table types and configured retention. Inspect the returned `IS_TRANSIENT` and `RETENTION_TIME` values; temporary tables may appear differently across sessions because their visibility is session-scoped. Metadata visibility is also role-dependent.

```sql
SHOW TABLES IN SCHEMA SNOWFLAKE_TUTORIAL.TABLE_TYPES;

SELECT
    TABLE_NAME,
    TABLE_TYPE,
    IS_TRANSIENT,
    RETENTION_TIME
FROM SNOWFLAKE_TUTORIAL.INFORMATION_SCHEMA.TABLES
WHERE TABLE_SCHEMA = 'TABLE_TYPES'
ORDER BY TABLE_NAME;
```

## 30. Test session behavior

**Expected verification:** In the original session, the three SELECT statements return Alice, Bob, and Carol. After closing that Snowflake session and opening a new one with the same authorized role, only the permanent and transient tables remain. **A new worksheet tab or connection does not necessarily prove a new session**; confirm the session identifier if testing session boundaries.

End the session and reconnect **using the same role with access to the lab schema**. Temporary tables disappear when their creating session ends; permanent and transient tables persist. Use fully qualified names below so this test does not depend on the new session's database/schema context. The third query is expected to fail with an object-not-found or authorization-style error because the temporary table no longer exists.

```sql
SELECT * FROM SNOWFLAKE_TUTORIAL.TABLE_TYPES.PERMANENT_CUSTOMER;
SELECT * FROM SNOWFLAKE_TUTORIAL.TABLE_TYPES.TRANSIENT_CUSTOMER;
-- Expected to fail after reconnect: the session-scoped table no longer exists.
SELECT * FROM SNOWFLAKE_TUTORIAL.TABLE_TYPES.TEMP_CUSTOMER;
```

Permanent and transient tables remain. The temporary table from the previous session does not.

## 31. Troubleshooting “temporary table does not exist”
If `TMP_CUSTOMER` suddenly cannot be found, check session identity and context:

```sql
SELECT
    CURRENT_SESSION(),
    CURRENT_DATABASE(),
    CURRENT_SCHEMA(),
    CURRENT_ROLE();
```

Ask whether the connection pool switched sessions, the client reconnected, a timeout occurred, or the workload is using a different connection.

## 32. Recovery scenario
If a staging table is dropped unexpectedly:
1. Determine whether it was permanent, transient, or temporary.
2. Determine the configured Time Travel retention.
3. Capture the drop time/query ID.
4. Determine whether Time Travel recovery is available.
5. Do not assume Fail-safe exists for transient or temporary data.
6. If necessary, identify the authoritative source and rebuild path.

## 33. Production design checklist
```text
[ ] Business criticality understood
[ ] Session persistence requirement understood
[ ] Source/rebuild path documented
[ ] Time Travel requirement defined
[ ] Fail-safe requirement understood
[ ] Retention configured intentionally
[ ] Connection/session behavior understood for temp tables
[ ] Cost tradeoff reviewed
[ ] Recovery procedure tested
```

## 34. Cleanup

**Production safety:** Before dropping any table, verify the active account, schema, table identity, and that no dependent workload uses it. Do not use `CREATE OR REPLACE` or `DROP` against existing shared objects. Cleanup statements below are for the isolated lab only.


Run cleanup only after confirming that the permanent and transient tables belong to this lab. Fully qualified names avoid accidentally targeting a different schema. **If you already completed the reconnect test in Section 30, the original temporary table has disappeared and needs no cleanup.** If you have not reconnected, you can drop that temporary table in its creating session. Do not create or drop a new table merely to make cleanup succeed; a temporary table can shadow a permanent table with the same name in the same schema, so check object identity and session context before issuing `DROP TABLE`.

```sql
SELECT CURRENT_DATABASE(), CURRENT_SCHEMA(), CURRENT_ROLE();
DROP TABLE IF EXISTS SNOWFLAKE_TUTORIAL.TABLE_TYPES.PERMANENT_CUSTOMER;
DROP TABLE IF EXISTS SNOWFLAKE_TUTORIAL.TABLE_TYPES.TRANSIENT_CUSTOMER;
DROP TABLE IF EXISTS SNOWFLAKE_TUTORIAL.TABLE_TYPES.TEMP_CUSTOMER;
```

**Shared-lab safety:**

**Do not drop `SNOWFLAKE_TUTORIAL` as routine cleanup.** The setup uses `CREATE DATABASE IF NOT EXISTS`, so that database may predate this lab or contain objects from other chapters. Leave the database and schema intact. Remove them separately only if an authorized administrator has verified exclusive lab ownership and no unrelated objects.

## Practical explanation: durability and lifecycle

Use a **permanent table** for business-critical curated data requiring applicable Time Travel and Fail-safe protection. Use a **transient table** for reproducible staging data when reduced recovery protection is acceptable. Use a **temporary table** for session-scoped intermediate results; it is not available in a different session.

**Expected behavior:** Transient and temporary tables have no Fail-safe. A pooled application connection may reuse a session, so do not assume a temporary table disappears between logical requests. **Production practice:** select table type using data criticality, retention, recoverability, and cost rather than applying transient tables everywhere.

## Worked implementation validation and expected evidence

Run the following **read-only** checks in the same session immediately after loading the three lab tables:

```sql
SELECT 'PERMANENT' AS TABLE_KIND, COUNT(*) AS ROW_COUNT
FROM SNOWFLAKE_TUTORIAL.TABLE_TYPES.PERMANENT_CUSTOMER
UNION ALL
SELECT 'TRANSIENT', COUNT(*)
FROM SNOWFLAKE_TUTORIAL.TABLE_TYPES.TRANSIENT_CUSTOMER
UNION ALL
SELECT 'TEMPORARY', COUNT(*)
FROM SNOWFLAKE_TUTORIAL.TABLE_TYPES.TEMP_CUSTOMER;
```

**Expected:** Three result rows, each with `ROW_COUNT = 1`, assuming the lab INSERT statements were executed once. If a row count differs, inspect the table and previous INSERT results before retrying; rerunning inserts can create duplicates.

```sql
SELECT CURRENT_SESSION(), CURRENT_ROLE(), CURRENT_DATABASE(), CURRENT_SCHEMA();
SHOW TABLES IN SCHEMA SNOWFLAKE_TUTORIAL.TABLE_TYPES;
```

Record the session ID. After ending that session and reconnecting, check the new session ID and query the permanent and transient tables. The temporary table should no longer exist. **Do not create a replacement table merely to make the last SELECT succeed.**

### Troubleshooting and recovery

- **Temporary table unexpectedly missing:** Check session identity, connection pooling, session expiration, and active schema.
- **Wrong table affected:** Check for temporary-name shadowing; a fully qualified name alone does not disambiguate a shadowed table.
- **Transient table accidentally dropped:** Determine whether its Time Travel window is still open; otherwise rebuild from the authoritative source. There is no Fail-safe fallback.
- **Retention not as expected:** Inspect table type, retention parameter, edition, and parent transient database/schema behavior before changing settings.
- **Metadata inconsistent:** Verify role visibility and whether the temporary object belongs to the current session.

### Production implementation considerations

Choose permanent tables when the business needs stronger recovery protection. Use transient tables only when an authoritative source and tested rebuild process exist. Use temporary tables for session-local intermediate data; explicitly drop large temporary tables when no longer needed because they can incur storage charges while the session remains open. High volumes of temporary tables can also degrade some Information Schema metadata queries. Do not optimize Fail-safe cost at the expense of approved recovery objectives.

## Review and execution status

- **Concepts and references:** Reviewed against official Snowflake table-type, Time Travel, and Fail-safe documentation.
- **SQL:** Static review only; no live Snowflake execution in this pass.
- **Session-boundary and recovery tests:** Described but not executed.
- **Production approval:** Requires account-specific security, retention, cost, and recovery validation.

## 35. Production takeaways
**Permanent** = durable across sessions + Time Travel + Fail-safe; use for critical and authoritative data.

**Transient** = durable across sessions + limited Time Travel + no Fail-safe; use for staging/intermediate data that can be reliably rebuilt.

**Temporary** = session-scoped + limited Time Travel + no Fail-safe; use for scratch/intermediate work within one session.

Table type is a **recovery, lifecycle, architecture, and cost decision**, not just a `CREATE TABLE` option.

## Technical references
- Temporary and transient tables (lifecycles, retention, shadowing, and storage): https://docs.snowflake.com/en/user-guide/tables-temp-transient
- Time Travel: https://docs.snowflake.com/en/user-guide/data-time-travel
- Fail-safe: https://docs.snowflake.com/en/user-guide/data-failsafe
- CREATE TABLE: https://docs.snowflake.com/en/sql-reference/sql/create-table
