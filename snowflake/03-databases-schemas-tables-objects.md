# 03 — Databases, Schemas, Tables & Objects

**Status:** Canonical  
**Part:** 1 — Foundations & Architecture  
**Goal:** Understand Snowflake's logical object hierarchy, namespaces, object naming, session context, and core commands for managing database objects.

## Learning objectives and prerequisites

After this chapter, you should be able to distinguish account-level resources from database/schema objects, explain why namespaces and object ownership matter, implement a small RAW → STAGING → CURATED flow, inspect metadata, and troubleshoot name-resolution errors.

**Prerequisites:** Chapters 01–02, basic SQL, a dedicated non-production training account, a lab-owned database, and a role authorized to create the example schemas, tables, and view. Query execution may incur warehouse compute charges. **Live lab execution remains deferred**; SQL is reviewed statically.

**Implementation sequence:** Confirm account and role → establish isolated namespaces → create source data → transform and curate → inspect metadata and expected rows → clean up only objects created by this exercise.

## 1. Snowflake Object Hierarchy

A database is a logical container for schemas, and schemas provide namespaces for many database objects.

```text
Snowflake Account
|
+-- Warehouses
+-- Users
+-- Roles
+-- Databases
    |
    +-- DEV
    |   +-- RAW
    |   +-- STAGING
    |   +-- CURATED
    |
    +-- PROD
        +-- RAW
        +-- STAGING
        +-- CURATED
```

Inside a schema you can have objects such as:

```text
Schema
|
+-- Tables
+-- Views
+-- Materialized Views
+-- Stages
+-- File Formats
+-- Sequences
+-- Streams
+-- Tasks
+-- Functions
+-- Procedures
```

## 2. Database

**Concept:** A database groups schemas and provides a logical boundary for data organization, access grants, and lifecycle operations. It is not a separate virtual warehouse: compute is selected independently. **When to use:** separate applications, environments, or governance boundaries where appropriate. **Trade-off:** excessive database proliferation can complicate grants, deployment, and discovery.


**First-run example only:** The following unguarded `CREATE DATABASE` succeeds only when `SNOWFLAKE_TUTORIAL` does not already exist. If you completed Chapter 01, reuse the existing lab database instead of running this statement again. Verify account ownership and permissions first.

Create:

```sql
CREATE DATABASE SNOWFLAKE_TUTORIAL;
```

Inspect:

```sql
SHOW DATABASES;
DESCRIBE DATABASE SNOWFLAKE_TUTORIAL;
```

Set context:

```sql
USE DATABASE SNOWFLAKE_TUTORIAL;
SELECT CURRENT_DATABASE();
```

Snowflake supports lifecycle operations such as CREATE, ALTER, DROP, UNDROP, USE, SHOW, and cloning for applicable database objects.

## 3. Schema

**Concept:** A schema is a namespace inside a database. It groups objects and can support ownership and privilege boundaries. Creating a schema does not copy data or automatically provision compute.


Organize the tutorial database:

```text
SNOWFLAKE_TUTORIAL
|
+-- RAW
+-- STAGING
+-- CURATED
+-- ADMIN
```

**First-run example only:** These unguarded `CREATE SCHEMA` statements fail if the schemas already exist. For repeatable lab setup, use the `CREATE SCHEMA IF NOT EXISTS` statements in the hands-on section below. Do not reuse these names in shared or production databases.

Create and inspect:

```sql
CREATE SCHEMA RAW;
CREATE SCHEMA STAGING;
CREATE SCHEMA CURATED;
CREATE SCHEMA ADMIN;

SHOW SCHEMAS;
```

Set context:

```sql
USE SCHEMA RAW;

SELECT
    CURRENT_DATABASE(),
    CURRENT_SCHEMA();
```

## 4. Why Schemas Matter in Production

Avoid putting every object into `PROD.PUBLIC` simply because the schema already exists.

A deliberate organization might be:

```text
PROD
|
+-- RAW
|   +-- Incoming/source data
+-- STAGING
|   +-- Intermediate transformations
+-- CURATED
|   +-- Validated business data
+-- ANALYTICS
|   +-- Reporting objects
+-- ADMIN
    +-- Administrative objects
```

This can provide cleaner boundaries for ownership, RBAC, lifecycle management, governance, troubleshooting, and deployment automation. The exact schema model should follow the organization's architecture.

## 5. Tables

**Concept:** A table stores rows; its fully qualified identity includes database and schema. The following is a **standalone demonstration**, not an additional prerequisite for the data-flow exercise in Section 11. If you create `RAW.CUSTOMERS` here, **skip its CREATE TABLE statement in Section 11** or use a fresh, separately named lab table. Do not overwrite an existing table to make the examples run.


```sql
USE DATABASE SNOWFLAKE_TUTORIAL;
USE SCHEMA RAW;

CREATE TABLE CUSTOMERS (
    CUSTOMER_ID NUMBER,
    FIRST_NAME VARCHAR,
    LAST_NAME VARCHAR,
    EMAIL VARCHAR,
    CREATED_AT TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP()
);
```

Inspect:

```sql
DESCRIBE TABLE CUSTOMERS;
SHOW TABLES;
```

## 6. Fully Qualified Object Names

**Why it matters:** A fully qualified name is stable across changes to session database/schema context. It does **not** grant access; the active role still needs privileges.


A schema object can be referenced with:

```text
DATABASE.SCHEMA.OBJECT
```

Example:

```text
SNOWFLAKE_TUTORIAL.RAW.CUSTOMERS
```

Query:

```sql
SELECT *
FROM SNOWFLAKE_TUTORIAL.RAW.CUSTOMERS;
```

This is especially useful in production automation where ambiguity is undesirable.

## 7. Session Context

```sql
USE DATABASE SNOWFLAKE_TUTORIAL;
USE SCHEMA RAW;
```

Now:

```sql
SELECT *
FROM CUSTOMERS;
```

can resolve through the current database and schema.

Always be able to verify:

```sql
SELECT
    CURRENT_DATABASE(),
    CURRENT_SCHEMA(),
    CURRENT_WAREHOUSE(),
    CURRENT_ROLE(),
    CURRENT_USER();
```

## 8. Production Recommendation: Qualify Critical References

Interactive exploration may use:

```sql
SELECT * FROM CUSTOMERS;
```

For production pipelines, procedures, operational SQL, and automation, explicit references can reduce ambiguity:

```sql
SELECT *
FROM PROD.CURATED.CUSTOMERS;
```

This reduces the chance that a script runs against the wrong object because session context differs from what the operator expected.

## 9. Identifier Case Sensitivity

**Implementation detail:** Unquoted identifiers are generally normalized to uppercase. Double-quoted identifiers preserve spelling and case under default identifier behavior. Account parameters can affect identifier resolution; avoid relying on unusual settings in portable scripts.


Unquoted identifiers are normally stored and resolved in uppercase.

```sql
CREATE TABLE CUSTOMER_DATA (
    ID NUMBER
);
```

These normally resolve to the same unquoted identifier:

```sql
SELECT * FROM customer_data;
SELECT * FROM CUSTOMER_DATA;
```

Quoted identifiers preserve case and special characters:

```sql
CREATE TABLE "CustomerData" (
    ID NUMBER
);
```

Reference it exactly:

```sql
SELECT *
FROM "CustomerData";
```

### Production recommendation

Prefer simple, consistent naming unless quoted identifiers are genuinely required:

```text
CUSTOMER
CUSTOMER_ADDRESS
CLAIM_HEADER
CLAIM_DETAIL
```

Unnecessary quoted names can create avoidable operational friction.

## 10. Naming Convention

One possible convention:

```text
Database
PROD

Schemas
RAW
STAGING
CURATED
ANALYTICS

Tables
CUSTOMER
CUSTOMER_ADDRESS
CLAIM
CLAIM_DETAIL

Warehouses
ETL_WH
REPORTING_WH
APP_WH

Roles
DATA_ENGINEER_ROLE
ANALYST_ROLE
APP_ROLE
```

Consistency becomes increasingly valuable when CI/CD, Terraform, monitoring, and automation are introduced.

## 11. Create a Simple Data Flow

**Concept:** RAW retains source-shaped records; STAGING applies initial normalization; CURATED exposes a business-ready representation. This simple example copies all rows once. It is **not** an incremental ingestion pipeline and does not by itself provide data quality rules, deduplication, or governance.

**Important prerequisite:** Section 5 already demonstrates creating `RAW.CUSTOMERS`. Execute **either** the Section 5 standalone table creation **or** the Section 11 end-to-end flow on a fresh lab namespace—not both CREATE statements against the same table. For the full flow below, ensure the `RAW.CUSTOMERS`, `STAGING.CUSTOMERS`, and `CURATED.CUSTOMERS` names are unused. Verify `CURRENT_DATABASE()` is `SNOWFLAKE_TUTORIAL` before proceeding.

```sql
SELECT CURRENT_ACCOUNT_NAME(), CURRENT_ROLE(), CURRENT_DATABASE();
SHOW TABLES IN SCHEMA SNOWFLAKE_TUTORIAL.RAW;
```



**Lab safety:** This example creates persistent `RAW.CUSTOMERS`, `STAGING.CUSTOMERS`, and `CURATED.CUSTOMERS` tables. Run it only in a dedicated lab database that you own, and verify that none of these table names already exists. The `CREATE TABLE` statements intentionally fail rather than overwrite existing objects; do not substitute `CREATE OR REPLACE` in a shared environment. This is a first-run example, not a rerunnable ingestion pipeline.

```sql
CREATE SCHEMA IF NOT EXISTS RAW;
CREATE SCHEMA IF NOT EXISTS STAGING;
CREATE SCHEMA IF NOT EXISTS CURATED;
```

Raw table:

```sql
CREATE TABLE RAW.CUSTOMERS (
    CUSTOMER_ID NUMBER,
    FIRST_NAME VARCHAR,
    LAST_NAME VARCHAR,
    EMAIL VARCHAR
);

INSERT INTO RAW.CUSTOMERS
VALUES
    (1, 'Alice', 'Smith', 'alice@example.com'),
    (2, 'Bob', 'Jones', 'bob@example.com');
```

Transform:

```sql
CREATE TABLE STAGING.CUSTOMERS AS
SELECT
    CUSTOMER_ID,
    UPPER(FIRST_NAME) AS FIRST_NAME,
    UPPER(LAST_NAME) AS LAST_NAME,
    LOWER(EMAIL) AS EMAIL
FROM RAW.CUSTOMERS;
```

Curate:

```sql
CREATE TABLE CURATED.CUSTOMERS AS
SELECT *
FROM STAGING.CUSTOMERS;
```

Conceptually:

```text
Source
  |
  v
RAW.CUSTOMERS
  |
  v
STAGING.CUSTOMERS
  |
  v
CURATED.CUSTOMERS
  |
  v
Analytics / Applications
```

Later tutorials replace this simplified full-copy example with incremental patterns using MERGE, Streams, Tasks, and Dynamic Tables.

## 12. Views

**Concept:** A standard view stores a SQL definition rather than a second physical copy of the underlying table's rows. It provides a reusable interface, but access control and the view definition determine what data is exposed.

**Naming caveat:** `ACTIVE_CUSTOMERS` below is only a teaching name. The example has no `IS_ACTIVE` field or active-status filter, so it returns **all** curated customers. Do not treat this view as an actual active-customer filter in production.


```sql
CREATE VIEW CURATED.ACTIVE_CUSTOMERS AS
SELECT
    CUSTOMER_ID,
    FIRST_NAME,
    LAST_NAME,
    EMAIL
FROM CURATED.CUSTOMERS;
```

Query:

```sql
SELECT *
FROM CURATED.ACTIVE_CUSTOMERS;
```

Secure and materialized views are covered separately.

## 13. Discovering Objects

```sql
SHOW DATABASES;
SHOW SCHEMAS IN DATABASE SNOWFLAKE_TUTORIAL;
SHOW TABLES IN DATABASE SNOWFLAKE_TUTORIAL;
SHOW TABLES IN SCHEMA SNOWFLAKE_TUTORIAL.RAW;

DESC TABLE SNOWFLAKE_TUTORIAL.RAW.CUSTOMERS;
DESC DATABASE SNOWFLAKE_TUTORIAL;
```

These commands are useful during both administration and incident response.

## 14. INFORMATION_SCHEMA

Each database exposes an INFORMATION_SCHEMA.

```sql
SELECT
    TABLE_SCHEMA,
    TABLE_NAME,
    TABLE_TYPE
FROM SNOWFLAKE_TUTORIAL.INFORMATION_SCHEMA.TABLES
ORDER BY TABLE_SCHEMA, TABLE_NAME;
```

Use cases include inventory, metadata inspection, automation, and object discovery.

Later we compare INFORMATION_SCHEMA with SNOWFLAKE.ACCOUNT_USAGE and discuss freshness/retention differences.

## 15. Troubleshooting: Object Not Found

If an application reports:

```text
Object 'CUSTOMERS' does not exist
```

do not immediately assume deletion.

Check:

```sql
SELECT
    CURRENT_DATABASE(),
    CURRENT_SCHEMA(),
    CURRENT_ROLE();

SHOW TABLES LIKE 'CUSTOMERS';

SHOW TABLES LIKE 'CUSTOMERS'
IN SCHEMA PROD.CURATED;
```

Potential causes:

```text
Object not found
      |
      +-- Wrong database
      +-- Wrong schema
      +-- Wrong role / insufficient visibility
      +-- Incorrect identifier case
      +-- Quoted identifier mismatch
      +-- Object renamed
      +-- Object dropped
```

Namespace and identifier behavior are therefore troubleshooting concepts, not just syntax details.

## 16. Hands-On Lab

**Prerequisites:** Use a dedicated training account and confirm that `SNOWFLAKE_TUTORIAL` is a lab-owned database. The `IF NOT EXISTS` statements reuse existing objects rather than guaranteeing an empty environment. Run `SHOW DATABASES LIKE 'SNOWFLAKE_TUTORIAL'` before setup and never run the earlier unguarded `CREATE DATABASE` example against an existing shared database.


Build:

```text
SNOWFLAKE_TUTORIAL
|
+-- RAW
|   +-- CUSTOMERS
+-- STAGING
|   +-- CUSTOMERS
+-- CURATED
    +-- CUSTOMERS
    +-- ACTIVE_CUSTOMERS (view)
```

Start:

```sql
CREATE DATABASE IF NOT EXISTS SNOWFLAKE_TUTORIAL;

CREATE SCHEMA IF NOT EXISTS SNOWFLAKE_TUTORIAL.RAW;
CREATE SCHEMA IF NOT EXISTS SNOWFLAKE_TUTORIAL.STAGING;
CREATE SCHEMA IF NOT EXISTS SNOWFLAKE_TUTORIAL.CURATED;
```

Verify:

```sql
SHOW SCHEMAS IN DATABASE SNOWFLAKE_TUTORIAL;
SHOW TABLES IN DATABASE SNOWFLAKE_TUTORIAL;
```

Metadata:

```sql
SELECT
    TABLE_SCHEMA,
    TABLE_NAME,
    TABLE_TYPE
FROM SNOWFLAKE_TUTORIAL.INFORMATION_SCHEMA.TABLES
WHERE TABLE_SCHEMA <> 'INFORMATION_SCHEMA'
ORDER BY TABLE_SCHEMA, TABLE_NAME;
```

Context:

```sql
SELECT
    CURRENT_USER(),
    CURRENT_ROLE(),
    CURRENT_WAREHOUSE(),
    CURRENT_DATABASE(),
    CURRENT_SCHEMA();
```

**Expected lab results:** The metadata query lists the schemas and tables visible to your active role. Creating a schema does not automatically create its example tables; run the earlier data-flow exercise first if you want the complete `RAW` → `STAGING` → `CURATED` hierarchy. Keep this shared tutorial database for subsequent chapters rather than dropping it.

## Practical explanation: namespaces and safe operations

A database groups schemas, and a schema groups tables, views, and other objects. Session context determines how Snowflake resolves an unqualified name. For example, `UPDATE CUSTOMER` could target a different table after `USE SCHEMA` changes; production scripts should therefore use fully qualified object names and verify the active account and role. Qualification does not bypass access controls.

**Expected behavior:** `SHOW` and `INFORMATION_SCHEMA` generally reflect objects visible to the active role. An object-not-found error can mean a wrong database/schema, a quoted case-sensitive identifier, or insufficient privileges. **Production practice:** separate environments, standardize naming, and review object ownership and grants before DDL.

## 17. Worked validation and expected results

**Scenario:** A data engineer receives two customer records and wants a normalized, curated dataset. After running the **Section 11 flow once** in the isolated tutorial database, validate with read-only SQL:

```sql
SELECT 'RAW' AS LAYER, COUNT(*) AS ROW_COUNT
FROM SNOWFLAKE_TUTORIAL.RAW.CUSTOMERS
UNION ALL
SELECT 'STAGING', COUNT(*)
FROM SNOWFLAKE_TUTORIAL.STAGING.CUSTOMERS
UNION ALL
SELECT 'CURATED', COUNT(*)
FROM SNOWFLAKE_TUTORIAL.CURATED.CUSTOMERS;
```

**Expected:** Three rows, one per layer, each with `ROW_COUNT = 2`. If counts differ, check which creation/insert step completed and whether a table predated the exercise.

```sql
SELECT CUSTOMER_ID, FIRST_NAME, LAST_NAME, EMAIL
FROM SNOWFLAKE_TUTORIAL.CURATED.CUSTOMERS
ORDER BY CUSTOMER_ID;
```

**Expected:** Alice and Bob's names are uppercase and their email addresses are lowercase. This checks transformation behavior, not whether the source records are correct or deduplicated.

```sql
SELECT TABLE_SCHEMA, TABLE_NAME, TABLE_TYPE
FROM SNOWFLAKE_TUTORIAL.INFORMATION_SCHEMA.TABLES
WHERE TABLE_SCHEMA IN ('RAW', 'STAGING', 'CURATED')
ORDER BY TABLE_SCHEMA, TABLE_NAME;
```

**Expected:** Metadata reflects the three tables and, if Section 12 was run, the view. Visibility depends on the active role's privileges.

### Troubleshooting and recovery

If a `CREATE TABLE` reports that an object already exists, **do not replace it**. Confirm whether it belongs to a prior tutorial run, another learner, or an application. If an object is not found, verify the account, database, schema, role, quoted identifier case, and applicable grants. If row counts differ, inspect the specific layer and rerun only the missing step in an isolated lab after assessing duplication risk.

### Guarded lab cleanup

These statements are **optional** and destructive. Run them **only after confirming ownership and that no later tutorial relies on these objects**. They intentionally preserve the shared tutorial database and schemas.

```sql
SELECT CURRENT_ACCOUNT_NAME(), CURRENT_ROLE(), CURRENT_DATABASE();
SHOW TABLES IN SCHEMA SNOWFLAKE_TUTORIAL.RAW;
SHOW TABLES IN SCHEMA SNOWFLAKE_TUTORIAL.STAGING;
SHOW TABLES IN SCHEMA SNOWFLAKE_TUTORIAL.CURATED;
```

After separately verifying each object belongs exclusively to this exercise:

```sql
DROP VIEW IF EXISTS SNOWFLAKE_TUTORIAL.CURATED.ACTIVE_CUSTOMERS;
DROP TABLE IF EXISTS SNOWFLAKE_TUTORIAL.CURATED.CUSTOMERS;
DROP TABLE IF EXISTS SNOWFLAKE_TUTORIAL.STAGING.CUSTOMERS;
DROP TABLE IF EXISTS SNOWFLAKE_TUTORIAL.RAW.CUSTOMERS;
```

**Do not run cleanup in shared or production environments.** Dropping a table can affect downstream queries, views, and pipelines.

## Production considerations

- **Security and ownership:** Use environment-specific roles and grants; qualifying a name does not bypass RBAC. Avoid privileged roles for routine object creation.
- **Data lifecycle:** Define retention, recovery, and dependency ownership before replacing or dropping tables.
- **Cost and performance:** CTAS operations read and write data and can consume warehouse compute and storage. A full-copy pipeline is illustrative, not a scalable incremental default.
- **Operational controls:** Version DDL, review migrations, test in non-production, and check downstream dependencies before changes.
- **Observability:** Record expected row counts, freshness, and transformation checks; metadata alone does not validate data quality.

## Review and execution status

- **Concepts and documentation:** Reviewed and expanded to the canonical structure.
- **SQL:** Static review only; no live Snowflake execution or measured query results in this pass.
- **Production readiness:** Requires account-specific privileges, data governance, change approval, and execution validation.

## 18. Production Takeaways

```text
DATABASE
   |
   +-- SCHEMA
          |
          +-- TABLE
          +-- VIEW
          +-- STAGE
          +-- STREAM
          +-- TASK
          +-- FUNCTION
          +-- PROCEDURE
```

Remember the namespace:

```text
DATABASE.SCHEMA.OBJECT
```

Production rules:

- Use schemas deliberately rather than putting everything in PUBLIC.
- Use consistent naming conventions.
- Understand session context before troubleshooting missing objects.
- Prefer fully qualified names in critical automation where ambiguity would be dangerous.
- Avoid unnecessary quoted/case-sensitive identifiers.
- Separate logical concerns such as RAW → STAGING → CURATED when that model fits the workload.

## Technical references

- Database and schema DDL: https://docs.snowflake.com/en/sql-reference/ddl-database
- Identifiers: https://docs.snowflake.com/en/sql-reference/identifiers
- Object name resolution: https://docs.snowflake.com/en/sql-reference/name-resolution
- Table DDL: https://docs.snowflake.com/en/sql-reference/ddl-table
