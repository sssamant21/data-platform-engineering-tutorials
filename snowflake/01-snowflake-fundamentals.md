# 01 — Snowflake Fundamentals

**Status:** Canonical  
**Part:** 1 — Foundations & Architecture  
**Goal:** Establish the Snowflake concepts needed for every later tutorial.

## Learning objectives and prerequisites

After this chapter, you should be able to explain Snowflake's storage, compute, and cloud services layers; distinguish databases, schemas, tables, roles, and warehouses; run basic SQL in an isolated lab; and verify the outcome before cleaning up.

**Prerequisites:** Access to a non-production Snowflake account, a role permitted to create a training database/schema and warehouse, and a basic understanding of SQL. Warehouse creation, resumption, and query execution can incur charges. Do not use `ACCOUNTADMIN` for routine labs; request a dedicated least-privilege training role. The examples below have **not** been executed against a live Snowflake account as part of this documentation review.

**Implementation workflow:** Confirm session identity and privileges → create isolated lab objects → choose compute → insert/query/update/delete sample rows → verify results → clean up only owned objects.

## 1. What is Snowflake?

Snowflake is a cloud-native data platform for storing, processing, analyzing, and sharing structured, semi-structured, and unstructured data. A foundational architectural characteristic is the separation of persistent storage, compute, and cloud services.

```text
Applications / BI / Users
          |
          v
+-------------------------+
|     Cloud Services      |
| Auth / Metadata / SQL   |
+-------------------------+
          |
          v
+-------------------------+
|   Virtual Warehouses    |
|      Compute Layer      |
+-------------------------+
          |
          v
+-------------------------+
|   Centralized Storage   |
|      Data Layer         |
+-------------------------+
```

## 2. Three Core Architectural Layers

### Storage layer

Snowflake manages how table data is stored, compressed, organized, and distributed in cloud storage. Users do not manage traditional database files, disks, or storage volumes for Snowflake-managed table storage.

### Compute layer

Queries execute on compute clusters called **virtual warehouses**.

Examples:

```text
ETL_WH
REPORTING_WH
ANALYTICS_WH
DATA_SCIENCE_WH
```

Different workloads can use different warehouses while accessing the same underlying Snowflake data.

### Cloud services layer

The cloud services layer coordinates activities such as authentication, access control, metadata management, query parsing and optimization, and transaction management.

Tutorial 02 examines all three layers in greater depth.

## 3. Basic Snowflake Object Hierarchy

```text
Organization
   |
   +-- Account
        |
        +-- Database
             |
             +-- Schema
                  |
                  +-- Tables
                  +-- Views
                  +-- Stages
                  +-- File Formats
                  +-- Streams
                  +-- Tasks
                  +-- Procedures
                  +-- Functions
```

For example:

```text
Database: DAP
Schema:   L2
Table:    EMPI
```

The fully qualified table name is:

```sql
DAP.L2.EMPI
```

## 4. First Snowflake Commands

Check the current session:

```sql
SELECT
    CURRENT_USER(),
    CURRENT_ROLE(),
    CURRENT_WAREHOUSE(),
    CURRENT_DATABASE(),
    CURRENT_SCHEMA();
```

View databases:

```sql
SHOW DATABASES;
```

Create and select a training database (use an isolated training account; confirm the name is not already used by an application or another learner). **Why:** a database is the top-level namespace for the exercise, keeping sample objects separate from application data:

```sql
CREATE DATABASE SNOWFLAKE_TUTORIAL;
USE DATABASE SNOWFLAKE_TUTORIAL;
```

Create and select a schema. **Why:** a schema groups the sample table and gives the session a default namespace:

```sql
CREATE SCHEMA LAB;
USE SCHEMA LAB;
```

## 5. Working with a Virtual Warehouse

Create a small lab warehouse. **Why:** a warehouse provides compute independently of storage. The X-Small size and 60-second auto-suspend limit idle consumption; `INITIALLY_SUSPENDED` avoids starting it at creation:

```sql
CREATE WAREHOUSE TUTORIAL_WH
    WAREHOUSE_SIZE = 'XSMALL'
    AUTO_SUSPEND = 60
    AUTO_RESUME = TRUE
    INITIALLY_SUSPENDED = TRUE;
```

Select it:

```sql
USE WAREHOUSE TUTORIAL_WH;
```

Inspect warehouses:

```sql
SHOW WAREHOUSES;
```

`AUTO_SUSPEND` is an important control for reducing idle compute consumption.

## 6. Create Your First Table

```sql
CREATE TABLE employees (
    employee_id INTEGER,
    employee_name VARCHAR,
    department VARCHAR,
    salary NUMBER(10,2),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP()
);
```

Insert records. **Expected result:** three employee rows are added to the isolated table:

```sql
INSERT INTO employees
    (employee_id, employee_name, department, salary)
VALUES
    (1, 'Alice', 'Engineering', 120000),
    (2, 'Bob', 'Database', 115000),
    (3, 'Carol', 'Analytics', 110000);
```

Query the rows to confirm that the insert succeeded:

```sql
SELECT employee_id, employee_name, department, salary
FROM employees
ORDER BY employee_id;
```

**Expected result:** employee IDs 1, 2, and 3 appear, with salaries 120000, 115000, and 110000 respectively.

## 7. Basic DML Operations

Update only employee 1. **Why:** the `WHERE` predicate prevents changing every employee's salary:

```sql
UPDATE employees
SET salary = 125000
WHERE employee_id = 1;
```

Delete only employee 3. **Why:** an unqualified `DELETE` would remove all rows:

```sql
DELETE FROM employees
WHERE employee_id = 3;
```

Insert a fourth employee with an explicit timestamp:

```sql
INSERT INTO employees
VALUES (
    4,
    'David',
    'Platform',
    118000,
    CURRENT_TIMESTAMP()
);
```

Later tutorials cover `MERGE`, bulk loading, Snowpipe, Streams, Tasks, and production ingestion patterns.

## 8. Snowflake Roles

Snowflake uses role-based access control.

```sql
SELECT CURRENT_ROLE();
SHOW ROLES;
```

A simplified hierarchy might look like:

```text
ACCOUNTADMIN
     |
  SYSADMIN
     |
DATA_ENGINEER_ROLE
     |
ANALYST_ROLE
```

Production users should follow least-privilege practices rather than routinely operating with the highest administrative role.

## 9. Warehouses and Workload Isolation

Instead of making ingestion, application, and reporting workloads compete on one warehouse, they can use independent compute:

```text
                Snowflake Storage
                      |
        +-------------+-------------+
        |             |             |
        v             v             v
   INGEST_WH       APP_WH      REPORTING_WH
```

This provides compute isolation while allowing the workloads to access shared data.

## 10. Why Snowflake Is Different

Important concepts include:

- **Storage and compute separation** — compute can scale independently of stored data.
- **Virtual warehouses** — different workloads can use independent compute.
- **Managed storage** — users do not administer database data files or storage volumes.
- **Micro-partitions** — Snowflake automatically organizes Snowflake-managed table data into internal storage units.
- **Zero-copy cloning** — supported objects can be cloned without initially copying all underlying data.
- **Time Travel** — historical object/data states can be accessed within applicable retention rules.
- **Secure Data Sharing** — supported data can be shared without traditional file-copy pipelines.

Each topic receives dedicated treatment later.

## 11. Basic Troubleshooting Commands

When someone reports "Snowflake is slow," do not immediately resize a warehouse.

Start by identifying the workload. **Permission and freshness note:** `SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY` requires a role with appropriate monitoring access to the `SNOWFLAKE` database and is delayed, so it is useful for historical investigation rather than immediate incident triage. If you lack access or need recent queries, use Snowsight Query History or an authorized `INFORMATION_SCHEMA.QUERY_HISTORY_BY_SESSION` query.

```sql
SELECT
    query_id,
    user_name,
    warehouse_name,
    execution_status,
    total_elapsed_time,
    query_text
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
ORDER BY start_time DESC
LIMIT 20;
```

Check warehouses:

```sql
SHOW WAREHOUSES;
```

Check context:

```sql
SELECT
    CURRENT_USER(),
    CURRENT_ROLE(),
    CURRENT_WAREHOUSE(),
    CURRENT_DATABASE(),
    CURRENT_SCHEMA();
```

A useful investigation model is:

```text
Slow query
   |
   +-- Poor pruning
   +-- Large scan
   +-- Warehouse undersized
   +-- Warehouse queueing
   +-- Concurrency
   +-- Data skew / row explosion
   +-- Expensive joins
   +-- Cloud services overhead
   +-- Loading workload
   +-- Network/client latency
```

**Operational note:** ACCOUNT_USAGE views are historical/observability interfaces and can have latency. Do not treat them as guaranteed real-time telemetry.

## 12. Hands-On Lab

Build:

```text
Database:  SNOWFLAKE_TUTORIAL
Schema:    LAB
Warehouse: TUTORIAL_WH
Table:     EMPLOYEES
```

Verify:

```sql
SELECT CURRENT_DATABASE();
SELECT CURRENT_SCHEMA();
SELECT CURRENT_WAREHOUSE();

SELECT *
FROM SNOWFLAKE_TUTORIAL.LAB.EMPLOYEES;
```

Inspect **historical** query activity (not necessarily the queries you just executed):

```sql
SELECT
    query_id,
    query_type,
    warehouse_name,
    total_elapsed_time,
    bytes_scanned,
    rows_produced
FROM SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY
WHERE user_name = CURRENT_USER()
ORDER BY start_time DESC
LIMIT 20;
```

## Implementation validation and expected evidence

Run these **read-only** checks after the DML examples, before cleanup:

```sql
SELECT
    COUNT(*) AS employee_count,
    COUNT_IF(employee_id = 1 AND salary = 125000) AS updated_employee_count,
    COUNT_IF(employee_id = 3) AS deleted_employee_remaining,
    COUNT_IF(employee_id = 4) AS inserted_employee_count
FROM SNOWFLAKE_TUTORIAL.LAB.EMPLOYEES;
```

**Expected result:** `EMPLOYEE_COUNT = 3`, `UPDATED_EMPLOYEE_COUNT = 1`, `DELETED_EMPLOYEE_REMAINING = 0`, and `INSERTED_EMPLOYEE_COUNT = 1`. These checks assume each DML statement ran once against a fresh lab table; rerunning the insert can change the count.

```sql
SELECT CURRENT_DATABASE(), CURRENT_SCHEMA(), CURRENT_WAREHOUSE(), CURRENT_ROLE();
```

**Interpretation:** Confirm the intended lab namespace and warehouse before executing any additional write statement. If an object cannot be found, inspect session context and privileges before recreating it.

## Production implementation considerations

- **Security:** Grant only the minimum `USAGE` and object privileges needed. Use a training role and avoid using production data or credentials in examples.
- **Performance:** Isolate ingestion and reporting warehouses when workloads interfere; use Query Profile and query history to identify the bottleneck before resizing.
- **Cost:** Warehouse compute is billed when running; auto-suspend reduces idle time but does not make execution free. Review warehouse ownership and consumption.
- **Change safety:** Verify the active account, role, database, schema, and target rows before `UPDATE`, `DELETE`, or `DROP`.
- **Observability:** `ACCOUNT_USAGE` is delayed and requires appropriate access; use recent query history interfaces for immediate triage.

## 13. Cleanup

**Safety:** Run cleanup only in your isolated lab environment after verifying the current account and object ownership. Do not drop a shared database or warehouse. The statements below remove the lab table and warehouse, but intentionally preserve the database and schema in case other tutorials use them.

```sql
SELECT CURRENT_ACCOUNT_NAME(), CURRENT_ROLE();
DROP TABLE IF EXISTS SNOWFLAKE_TUTORIAL.LAB.EMPLOYEES;
DROP WAREHOUSE IF EXISTS TUTORIAL_WH;
```

An administrator may remove the dedicated lab database separately **only after confirming that it contains no unrelated objects**.

## Guided explanation: how the first lab fits together

A Snowflake **database** groups related schemas; a **schema** organizes objects; a **table** stores rows. A **warehouse** supplies compute when a query needs execution. Creating a table does not require you to allocate disks or tune database files.

In the lab, `USE DATABASE` and `USE SCHEMA` change the session's default namespace. `USE WAREHOUSE` chooses compute. `INSERT` writes rows, `SELECT` reads them, and `UPDATE`/`DELETE` change matching rows. The `WHERE` clause is essential: without it, an update or delete may affect every row. Verify `CURRENT_DATABASE()`, `CURRENT_SCHEMA()`, and `CURRENT_ROLE()` before making changes.

**Expected outcome:** Check the actual inserted employee names and row counts in the lab above. The `UPDATE` changes only rows matching its `WHERE` predicate, the `DELETE` removes only matching rows, and the final `INSERT` adds another record. Re-run `SELECT` after each statement to verify the result. These changes affect only the lab table when the session context is correct.

**Production connection:** Give ingestion and reporting workloads separate warehouses when isolation is needed, restrict write privileges, and investigate query profiles and history before increasing compute.

## Production Takeaways

```text
Snowflake
|
+-- Storage
+-- Compute
|   +-- Virtual Warehouses
+-- Cloud Services
+-- Databases
|   +-- Schemas
|       +-- Objects
+-- RBAC
+-- Consumption-based operation
```

The most important foundation is the separation of storage and compute. Many later decisions about performance tuning, workload isolation, scaling, concurrency, and cost follow from this architecture.

## Review and execution status

- **Documentation:** reviewed and aligned to the canonical concept-to-implementation chapter structure.
- **SQL:** static review only; sample statements and expected outcomes have not been executed in a live Snowflake lab in this pass.
- **Production certification:** pending environment-specific privilege, edition, cost, and operational acceptance checks.

## Technical references

- Snowflake key concepts: https://docs.snowflake.com/en/user-guide/intro-key-concepts
- Virtual warehouses: https://docs.snowflake.com/en/user-guide/warehouses
- Access control overview: https://docs.snowflake.com/en/user-guide/security-access-control-overview
- Query history: https://docs.snowflake.com/en/sql-reference/account-usage/query_history
