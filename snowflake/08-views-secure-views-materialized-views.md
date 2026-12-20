# 08 — Views, Secure Views & Materialized Views

**Status:** Canonical  
**Part:** 2 — Data Objects & SQL  
**Goal:** Understand standard views, secure views, and materialized views; when to use each; security, performance, maintenance, cost, and production troubleshooting.

## Learning objectives and prerequisites

After this chapter, you should be able to distinguish standard, secure, and materialized views; explain their access-control and performance trade-offs; publish an explicit-column view contract; validate row filtering with synthetic data; and assess whether an Enterprise Edition materialized view is cost-effective.

**Prerequisites:** Chapters 01–07, basic SQL, an isolated training account, a dedicated lab-owned schema, a role authorized to create tables/views, and a warehouse for DML. The optional materialized-view exercise requires Enterprise Edition or higher and can incur maintenance/storage charges. **Live execution remains deferred; examples are statically reviewed.**

**Implementation sequence:** Verify session/namespace → create the synthetic base table → create standard and secure views → verify expected rows and columns → optionally create an MV → inspect metadata → perform guarded cleanup.

## 1. What is a view?
A view is a named SQL query over underlying objects.

```sql
CREATE VIEW ACTIVE_CUSTOMERS AS
SELECT CUSTOMER_ID, CUSTOMER_NAME, EMAIL
FROM CUSTOMER
WHERE STATUS = 'ACTIVE';
```

A standard view stores a query definition rather than a separately maintained result set. **This introductory SQL assumes a `CUSTOMER` table exists**; for a self-contained implementation, use Sections 38–45.

## 2. Why use views?
Views provide SQL abstraction, simplify complex queries, hide unnecessary columns, provide stable interfaces, reuse business logic, and separate consumers from base tables.

## 3. Standard views
```sql
CREATE VIEW CUSTOMER_SUMMARY AS
SELECT CUSTOMER_ID, CUSTOMER_NAME, STATUS
FROM CUSTOMER;

SHOW VIEWS;
DESC VIEW CUSTOMER_SUMMARY;
SELECT GET_DDL('VIEW','CUSTOMER_SUMMARY');
```

## 4. Query-time derivation
A standard view resolves its definition and queries underlying objects when used. Changes to underlying data are reflected in subsequent view queries.

## 5. Example
```sql
CREATE TABLE CUSTOMER (
    CUSTOMER_ID NUMBER,
    CUSTOMER_NAME VARCHAR,
    STATUS VARCHAR,
    EMAIL VARCHAR
);

INSERT INTO CUSTOMER VALUES
(1,'Alice','ACTIVE','alice@example.com'),
(2,'Bob','INACTIVE','bob@example.com'),
(3,'Carol','ACTIVE','carol@example.com');

CREATE VIEW ACTIVE_CUSTOMER AS
SELECT CUSTOMER_ID, CUSTOMER_NAME, EMAIL
FROM CUSTOMER
WHERE STATUS='ACTIVE';
```

## 6. Abstraction layer
A common architecture is Applications/BI → Published Views → Curated Tables → Raw/Staging. This decouples consumers from internal table design.

## 7. Avoid SELECT *
For important published views, explicit columns provide a clearer contract, easier review, stronger governance, and less accidental exposure if a sensitive base-table column is later added.

## 8. Views do not automatically provide security

**Why:** A view can expose a restricted interface, but it is not a substitute for a reviewed privilege model. Consumers generally need USAGE on the containing database/schema and SELECT on the view, while base-table access should be restricted separately.

A view that omits SSN can be part of access control, but creating it does not automatically secure the base table. Privileges must ensure the consumer can select the view without inappropriate direct access to the base table.

## 9. Secure views
```sql
CREATE SECURE VIEW CUSTOMER_SECURE AS
SELECT CUSTOMER_ID, CUSTOMER_NAME, EMAIL
FROM CUSTOMER
WHERE STATUS='ACTIVE';
```

Secure views protect sensitive definitions and restrict optimizer behavior that could otherwise leak information through query behavior. They are **not** an encryption mechanism and do not automatically prevent leakage through an unsafe SELECT list, exposed identifiers, or overly broad grants.

## 10. Why secure views exist
Secure views protect view definitions/details from unauthorized consumers and are especially relevant in secure sharing and sensitive publication.

## 11. Secure view example
```sql
CREATE SECURE VIEW SHARED_PATIENT AS
SELECT PATIENT_ID, FIRST_NAME, LAST_NAME, STATUS
FROM PATIENT
WHERE STATUS='ACTIVE';
```

Grant access according to RBAC/sharing design rather than exposing the sensitive base table.

## 12. Secure views do not replace RBAC
Security architecture can include RBAC, object privileges, secure views, masking policies, row access policies, tags/classification, and network controls.

## 13. Secure-view performance
Security guarantees can constrain optimizer transformations that might expose underlying information. Do not automatically make every view secure; use secure views when security requirements justify them.

## 14. Standard vs secure
| Feature | Standard View | Secure View |
|---|---|---|
| Stores result data | No | No |
| Query abstraction | Yes | Yes |
| Definition protection | Standard | Stronger |
| Security-focused | No | Yes |
| Sharing use cases | Possible | Common |
| Optimizer freedom | Normal | Security can constrain optimization |

## 15. Materialized views
A materialized view stores precomputed results and Snowflake maintains them as base-table data changes. **Snowflake ensures queries see current data:** when maintenance is behind, it can combine maintained data with newer base-table data rather than returning stale results. Materialized views are not user-managed refresh snapshots.

```sql
CREATE MATERIALIZED VIEW CUSTOMER_ACTIVE_MV AS
SELECT CUSTOMER_ID, CUSTOMER_NAME, EMAIL
FROM CUSTOMER
WHERE STATUS='ACTIVE';
```

## 16. Why materialized views?
They can reduce repeated work for eligible, frequently repeated access patterns over large tables, especially when the materialized subset is substantially smaller or cheaper to access.

## 17. Cost model
Materialized views can incur storage and maintenance compute. Evaluate query savings against storage and maintenance cost.

## 18. Maintenance
INSERT/UPDATE/DELETE activity on the base table can create maintenance work. Highly volatile tables can therefore be more expensive to maintain.

## 19. Good candidates
Potential candidates have a large base table, repeated expensive access pattern, high query frequency, meaningful reduction opportunity, and manageable data-change rate.

## 20. Poor candidates
Be cautious with small tables, rare queries, highly volatile data, cases where a standard view already performs well, problems better solved by query design, or SQL shapes unsupported by materialized views.

## 21. SQL restrictions
Materialized-view definitions are more restricted than standard views. Snowflake materialized views query a **single base table**; joins, window functions, and several other constructs are unsupported. Check the current supported SQL before designing one; do not assume any `CREATE VIEW` definition can become a materialized view.

## 22. Automatic optimizer use
Snowflake can sometimes use a suitable materialized view when a query references the base table rather than naming the MV directly.

## 23. Do not create MVs blindly
For slow queries first inspect Query Profile: pruning, scan volume, joins, queueing, spill, warehouse sizing, Search Optimization, clustering, and whether an MV is actually a good fit.

## 24. Comparison
| Feature | Standard View | Secure View | Materialized View |
|---|---|---|---|
| Logical abstraction | Yes | Yes | Yes |
| Stores derived data | No | No | Yes |
| Automatically maintained | N/A | N/A | Yes |
| Primary goal | Abstraction | Security | Performance |
| Result storage cost | No | No | Yes |
| MV maintenance cost | No | No | Yes |
| SQL restrictions | Least | Security considerations | More restrictive |

## 25. Production layering
RAW → STAGING → CURATED, with standard views for internal consumers, secure views for protected publication/sharing, and carefully selected MVs for performance-sensitive workloads.

## 26. Replace views carefully

**Illustrative change only — do not execute against an existing consumer-facing view without an approved migration.** `CREATE OR REPLACE VIEW` replaces the view definition and can disrupt downstream consumers. Verify ownership, dependencies, grants, and rollback strategy first.

```sql
CREATE OR REPLACE VIEW CUSTOMER_VIEW AS
SELECT CUSTOMER_ID, CUSTOMER_NAME, EMAIL, STATUS
FROM CUSTOMER;
```

Changing names, order, data types, filters, or business logic can break consumers. Treat published views as interfaces.

## 27. Views as data contracts
A stable view can shield applications from internal table evolution when the published contract remains compatible.

## 28. Version published views
For breaking changes, consider versioned interfaces such as API_CUSTOMER_V1 and API_CUSTOMER_V2. Migrate consumers before retiring V1.

## 29. Inspect views
```sql
SHOW VIEWS IN DATABASE SNOWFLAKE_TUTORIAL;
DESC VIEW SNOWFLAKE_TUTORIAL.VIEWS.ACTIVE_CUSTOMER;
SELECT GET_DDL('VIEW','SNOWFLAKE_TUTORIAL.VIEWS.ACTIVE_CUSTOMER');
```

## 30. INFORMATION_SCHEMA
```sql
SELECT
    TABLE_CATALOG,
    TABLE_SCHEMA,
    TABLE_NAME,
    VIEW_DEFINITION,
    IS_SECURE
FROM SNOWFLAKE_TUTORIAL.INFORMATION_SCHEMA.VIEWS
ORDER BY TABLE_SCHEMA, TABLE_NAME;
```

## 31. Dependency troubleshooting
For a broken view, get its definition, identify referenced objects, and verify existence, schema, column changes, privileges, and type changes throughout the dependency chain.

## 32. “Object does not exist”
```sql
SELECT CURRENT_ROLE(), CURRENT_DATABASE(), CURRENT_SCHEMA();

SHOW VIEWS LIKE 'CUSTOMER_VIEW' IN SCHEMA REPORTING;

SELECT GET_DDL('VIEW','REPORTING.CUSTOMER_VIEW');
```

Then verify each referenced object.

## 33. Privilege troubleshooting
A consumer typically needs appropriate USAGE on database/schema and SELECT on the view. Snowflake view semantics can allow querying a view without direct SELECT on each underlying object, enabling controlled publication.

## 34. Security anti-pattern
If the purpose of CUSTOMER_PUBLIC_VIEW is to hide sensitive base columns, granting the same analyst direct SELECT on the base table defeats that boundary.

## 35. Secure sharing
A provider can expose a secure view rather than sensitive base tables through Snowflake sharing. Secure Data Sharing is covered in Tutorials 61–65.

## 36. MV troubleshooting
If an MV is not helping, check query eligibility/use, selectivity, base-table change rate, maintenance cost, and whether base-table pruning is already good.

## 37. Cost review
Measure current query frequency, scans, duration, and warehouse cost, then compare projected MV storage/maintenance and query savings.

## 38. Lab setup

### Lab purpose and preflight

This scenario publishes active customers through a standard view and a secure view that omits email, then optionally tests a materialized view. The lab uses synthetic data; **the secure view is a security-behavior demonstration, not a full access-control test** until separate consumer-role grants and negative-access tests are performed.

Run these read-only checks **after confirming the lab schema exists**:

```sql
SELECT CURRENT_ACCOUNT_NAME(), CURRENT_ROLE(), CURRENT_DATABASE(), CURRENT_SCHEMA();
SHOW TABLES IN SCHEMA SNOWFLAKE_TUTORIAL.VIEWS;
SHOW VIEWS IN SCHEMA SNOWFLAKE_TUTORIAL.VIEWS;
```

If `CUSTOMER` or any intended view name already exists, stop and select a new isolated namespace; do not replace shared objects.


**Prerequisites:** Use a dedicated training account and confirm `SNOWFLAKE_TUTORIAL.VIEWS` is a lab-owned schema with no pre-existing `CUSTOMER` or `ACTIVE_CUSTOMER` objects. A standard view and secure view require appropriate creation privileges; the optional materialized-view lab has additional edition, privilege, and cost requirements.

```sql
CREATE DATABASE IF NOT EXISTS SNOWFLAKE_TUTORIAL;
CREATE SCHEMA IF NOT EXISTS SNOWFLAKE_TUTORIAL.VIEWS;
USE DATABASE SNOWFLAKE_TUTORIAL;
USE SCHEMA VIEWS;

CREATE TABLE CUSTOMER (
    CUSTOMER_ID NUMBER,
    CUSTOMER_NAME VARCHAR,
    EMAIL VARCHAR,
    STATUS VARCHAR,
    REGION VARCHAR
);

INSERT INTO CUSTOMER VALUES
(1,'Alice','alice@example.com','ACTIVE','EAST'),
(2,'Bob','bob@example.com','INACTIVE','WEST'),
(3,'Carol','carol@example.com','ACTIVE','EAST'),
(4,'David','david@example.com','ACTIVE','WEST');
```

## 39. Standard-view lab
```sql
CREATE VIEW ACTIVE_CUSTOMER AS
SELECT CUSTOMER_ID, CUSTOMER_NAME, EMAIL, REGION
FROM CUSTOMER
WHERE STATUS='ACTIVE';

SELECT * FROM ACTIVE_CUSTOMER ORDER BY CUSTOMER_ID;
```

## 40. Secure-view lab
```sql
CREATE SECURE VIEW ACTIVE_CUSTOMER_SECURE AS
SELECT CUSTOMER_ID, CUSTOMER_NAME, REGION
FROM CUSTOMER
WHERE STATUS='ACTIVE';

SELECT * FROM ACTIVE_CUSTOMER_SECURE ORDER BY CUSTOMER_ID;
SHOW VIEWS LIKE 'ACTIVE_CUSTOMER_SECURE';
```

## 41. View update test
```sql
INSERT INTO CUSTOMER
VALUES (5,'Emma','emma@example.com','ACTIVE','SOUTH');

SELECT * FROM ACTIVE_CUSTOMER ORDER BY CUSTOMER_ID;
```

The new qualifying row appears because the view derives from current underlying data.

## 42. Materialized-view lab

**Edition and cost prerequisite:** Materialized views require **Enterprise Edition or higher**. Snowflake automatically maintains materialized views, which can incur additional compute and storage charges. Run this optional exercise only in an authorized training environment with the required edition and permissions; otherwise skip it. Review refresh cost before considering a production materialized view.

Verify account/edition and current SQL support before running.

```sql
CREATE MATERIALIZED VIEW ACTIVE_CUSTOMER_MV AS
SELECT CUSTOMER_ID, CUSTOMER_NAME, EMAIL, STATUS, REGION
FROM CUSTOMER
WHERE STATUS='ACTIVE';

SELECT * FROM ACTIVE_CUSTOMER_MV ORDER BY CUSTOMER_ID;
SHOW MATERIALIZED VIEWS;
```

The tiny lab demonstrates object behavior, not realistic performance. Materialized views cannot be updated directly with `INSERT`, `UPDATE`, `DELETE`, or `MERGE`; change the underlying base table instead. Use a materialized view for eligible repeated single-table query patterns, not as a replacement for a multi-table transformation pipeline.

## 43. Inspect all three
```sql
SHOW VIEWS IN SCHEMA SNOWFLAKE_TUTORIAL.VIEWS;
SHOW MATERIALIZED VIEWS IN SCHEMA SNOWFLAKE_TUTORIAL.VIEWS;

SELECT GET_DDL('VIEW','SNOWFLAKE_TUTORIAL.VIEWS.ACTIVE_CUSTOMER');
SELECT GET_DDL('VIEW','SNOWFLAKE_TUTORIAL.VIEWS.ACTIVE_CUSTOMER_SECURE');
```

## 44. Troubleshooting lab
```sql
SELECT
    CURRENT_USER(),
    CURRENT_ROLE(),
    CURRENT_WAREHOUSE(),
    CURRENT_DATABASE(),
    CURRENT_SCHEMA();

SHOW VIEWS;
SHOW MATERIALIZED VIEWS;

SELECT TABLE_SCHEMA, TABLE_NAME, IS_SECURE
FROM SNOWFLAKE_TUTORIAL.INFORMATION_SCHEMA.VIEWS
WHERE TABLE_SCHEMA='VIEWS'
ORDER BY TABLE_NAME;
```

**Expected results:** The standard view initially returns three active customers (Alice, Carol, and David). The secure-view query in Section 40 also returns those three customers, but omits email. After Section 41 inserts Emma, **both views** would return four active customers if queried again; the standard-view query shown there returns four. The optional materialized view is created after Emma is inserted and therefore returns four active customers if that step is run. This small dataset is not a performance benchmark.

## 45. Cleanup

**Destructive operation:** Run the following statements only after verifying every named object was created by this chapter and has no other consumers. `IF EXISTS` prevents missing-object errors but does **not** establish ownership.


Run only after confirming the objects were created by this lab. If the optional materialized-view step was skipped, the `IF EXISTS` cleanup remains safe **provided no unrelated object has the same name**.

```sql
SELECT CURRENT_DATABASE(), CURRENT_SCHEMA(), CURRENT_ROLE();
DROP MATERIALIZED VIEW IF EXISTS SNOWFLAKE_TUTORIAL.VIEWS.ACTIVE_CUSTOMER_MV;
DROP VIEW IF EXISTS SNOWFLAKE_TUTORIAL.VIEWS.ACTIVE_CUSTOMER_SECURE;
DROP VIEW IF EXISTS SNOWFLAKE_TUTORIAL.VIEWS.ACTIVE_CUSTOMER;
DROP TABLE IF EXISTS SNOWFLAKE_TUTORIAL.VIEWS.CUSTOMER;
```

## 46. Decision guide
Use a standard view for abstraction, a secure view when protected definition/secure publication is required, and evaluate an MV for a repeated expensive eligible access pattern where measured benefit exceeds maintenance/storage cost.

## Practical explanation: choosing a view type

A standard **view** is a saved query definition that exposes a stable interface without separately storing its results. A **secure view** provides additional protection for sensitive definitions and sharing, but still requires appropriate privileges and governance. A **materialized view** maintains stored results for supported query shapes, potentially improving repeated reads at the expense of maintenance compute and storage.

**Expected behavior:** A normal view reflects base-table changes according to transaction visibility. Materialized views have SQL restrictions and edition requirements. **Production practice:** publish explicit columns, treat views as data contracts, and measure end-to-end cost before deploying a materialized view.

## Worked validation and production acceptance checks

### Verify row filtering and column contracts

After Sections 38–41, run:

```sql
SELECT COUNT(*) AS ACTIVE_ROWS
FROM SNOWFLAKE_TUTORIAL.VIEWS.ACTIVE_CUSTOMER;

SELECT COUNT(*) AS SECURE_ACTIVE_ROWS
FROM SNOWFLAKE_TUTORIAL.VIEWS.ACTIVE_CUSTOMER_SECURE;

SELECT COLUMN_NAME, DATA_TYPE
FROM SNOWFLAKE_TUTORIAL.INFORMATION_SCHEMA.COLUMNS
WHERE TABLE_SCHEMA = 'VIEWS'
  AND TABLE_NAME = 'ACTIVE_CUSTOMER_SECURE'
ORDER BY ORDINAL_POSITION;
```

**Expected:** Both views return four active customers after Emma is inserted. The secure view exposes `CUSTOMER_ID`, `CUSTOMER_NAME`, and `REGION` but **not** `EMAIL`. This verifies the published schema; it does not prove that a separate consumer role cannot access the base table.

### Validate access boundaries

For a real security acceptance test, have an authorized administrator provision a **separate least-privileged test role** with USAGE on the database/schema and SELECT on the secure view only. Confirm that it can query the secure view, cannot query the base table, and cannot retrieve the secure view definition through `GET_DDL`. Do not grant broad privileges merely to make a tutorial succeed. View owners and other authorized roles can see definitions; visibility varies by role.

### Assess a materialized view before deployment

```sql
SHOW MATERIALIZED VIEWS IN SCHEMA SNOWFLAKE_TUTORIAL.VIEWS;
```

For production, measure baseline query frequency, scan/elapsed time, and credit consumption; compare them with materialized-view storage and maintenance charges over a representative workload. A tiny four-row lab cannot demonstrate a performance benefit. The optimizer **may**, but is not guaranteed to, rewrite a base-table query to use an eligible materialized view.

### Troubleshooting and rollback

- **Object not found:** Check fully qualified names, role privileges, and base-table/view dependencies.
- **Secure-view definition unavailable:** This may be intentional for non-owner roles; verify role identity before escalating.
- **Unexpected rows or sensitive columns:** Review the view definition, filters, and consumer grants; remove inappropriate access before publication.
- **Materialized view not used:** Check supported SQL, query shape, selectivity, optimizer choice, and maintenance costs.
- **Published view changed incompatibly:** Roll back to a reviewed versioned definition and migrate consumers deliberately; do not blindly run `CREATE OR REPLACE` against a shared interface.

### Production checklist

- Publish explicit columns and stable versioned contracts.
- Use secure views when privacy requirements justify the optimizer/security trade-off.
- Test base-table denial and view access with a least-privileged consumer role.
- Apply masking/row-access policies and classification where required.
- Evaluate MV storage and background maintenance credits against measured query savings.
- Review dependencies, grants, and rollback before changing consumer-facing views.

## Review and execution status

- **Documentation and references:** Expanded with official Snowflake view/security/materialized-view guidance.
- **SQL:** Static review only; no live execution or access-control test performed.
- **Production certification:** Requires account-specific grants, security testing, cost measurement, and change approval.

## 47. Production takeaways
Use standard views for abstraction and stable interfaces. Use secure views when security requirements justify them. Secure views do not replace RBAC/masking/row-access controls. Use MVs only after identifying a qualifying workload and measuring total cost. Treat published views as contracts, prefer explicit columns, and troubleshoot dependencies/context/privileges systematically.

## Technical references

Official Snowflake documentation directly supporting the chapter's implementation and trade-offs:

- View concepts: https://docs.snowflake.com/en/user-guide/views-introduction
- CREATE VIEW syntax and privileges: https://docs.snowflake.com/en/sql-reference/sql/create-view
- Secure views, definition visibility, and optimizer security: https://docs.snowflake.com/en/user-guide/views-secure
- Materialized views, maintenance, and cost considerations: https://docs.snowflake.com/en/user-guide/views-materialized
- CREATE MATERIALIZED VIEW syntax and restrictions: https://docs.snowflake.com/en/sql-reference/sql/create-materialized-view
