# Chapter 88 — Snowflake Data Quality & Validation Project

## 1. Project Goal

This chapter builds a production-oriented data quality and validation framework in Snowflake.

The framework validates data after ingestion or CDC processing and provides a repeatable way to detect, record, investigate, and remediate bad data before downstream consumers are affected.

By the end of this project, you will have a framework that can validate:

- row completeness
- required columns
- uniqueness
- duplicate records
- accepted values
- numeric and date ranges
- referential integrity
- data freshness
- source-to-target row counts
- source-to-target aggregates
- CDC reconciliation
- schema expectations

The project also introduces configurable rules, execution history, failed-record quarantine, operational monitoring, and acceptance testing.

---

## 2. Architecture

```text
Source / Landing Data
        |
        v
+---------------------+
| RAW / STAGING       |
+---------------------+
        |
        | ingestion / CDC
        v
+---------------------+
| CURATED TARGET      |
+---------------------+
        |
        v
+-----------------------------+
| DATA QUALITY FRAMEWORK      |
|                             |
| Rule Configuration          |
| Validation Procedures       |
| Reconciliation              |
| Freshness Checks            |
| Failure Logging             |
| Quarantine                  |
+-----------------------------+
        |
        +------------------+
        |                  |
        v                  v
+---------------+   +----------------+
| DQ RESULTS    |   | QUARANTINE     |
+---------------+   +----------------+
        |
        v
Monitoring / Alerting / Investigation
```

The important design principle is that validation results are treated as operational data themselves.

A failed check should leave enough evidence to answer:

1. What failed?
2. When did it fail?
3. Which object was affected?
4. What rule was violated?
5. How many records were affected?
6. What was expected?
7. What was actually observed?
8. Can the affected records be identified?
9. Can the validation safely be rerun?

In this lab, CURATED.CUSTOMERS is an isolated **unpublished candidate**, not a consumer-accessible production table. In production validate a frozen batch/candidate before publishing, and give consumers access only to the approved version. A quality check performed after a committed MERGE against a live consumer table cannot retroactively prevent exposure.

---

## 3. Create the Project Environment

Use a fresh, uniquely named approved training database and warehouse; consistently substitute the names below, including qualified metadata queries. Never run against production or reuse existing shared objects. Verify account, region, role and database. Use only synthetic data, a bounded warehouse and an authorized setup role; SYSADMIN is illustrated for setup only where permitted, not routine execution.

```sql
USE ROLE SYSADMIN;

CREATE DATABASE IF NOT EXISTS SNOWFLAKE_DQ_PROJECT;

CREATE SCHEMA IF NOT EXISTS SNOWFLAKE_DQ_PROJECT.RAW;
CREATE SCHEMA IF NOT EXISTS SNOWFLAKE_DQ_PROJECT.CURATED;
CREATE SCHEMA IF NOT EXISTS SNOWFLAKE_DQ_PROJECT.DQ;
CREATE SCHEMA IF NOT EXISTS SNOWFLAKE_DQ_PROJECT.QUARANTINE;
```

Create or select a warehouse.

```sql
CREATE WAREHOUSE IF NOT EXISTS DQ_PROJECT_WH
    WAREHOUSE_SIZE = 'XSMALL'
    AUTO_SUSPEND = 60
    AUTO_RESUME = TRUE
    INITIALLY_SUSPENDED = TRUE;

USE WAREHOUSE DQ_PROJECT_WH;
USE DATABASE SNOWFLAKE_DQ_PROJECT;
```

---

## 4. Create the Source Dataset

Create a sample customer landing table.

```sql
CREATE TABLE RAW.CUSTOMER_EVENTS (
    EVENT_ID       NUMBER,
    CUSTOMER_ID    NUMBER,
    EMAIL          VARCHAR,
    COUNTRY_CODE   VARCHAR,
    STATUS         VARCHAR,
    CREDIT_LIMIT   NUMBER(12,2),
    UPDATED_AT     TIMESTAMP_LTZ,
    INGESTED_AT    TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP()
);
```

Insert mostly valid data plus several intentional quality problems.

```sql
INSERT INTO RAW.CUSTOMER_EVENTS
    (EVENT_ID, CUSTOMER_ID, EMAIL, COUNTRY_CODE, STATUS,
     CREDIT_LIMIT, UPDATED_AT)
VALUES
    (1, 1001, 'alice@example.com', 'US', 'ACTIVE',   5000, DATEADD('minute', -5, CURRENT_TIMESTAMP())),
    (2, 1002, 'bob@example.com',   'US', 'ACTIVE',   2500, DATEADD('minute', -4, CURRENT_TIMESTAMP())),
    (3, 1003, NULL,                'CA', 'ACTIVE',   4000, DATEADD('minute', -3, CURRENT_TIMESTAMP())),
    (4, 1004, 'dave@example.com',  'XX', 'ACTIVE',   3000, DATEADD('minute', -2, CURRENT_TIMESTAMP())),
    (5, 1005, 'eve@example.com',   'US', 'UNKNOWN',  1500, DATEADD('minute', -1, CURRENT_TIMESTAMP())),
    (6, 1006, 'frank@example.com', 'US', 'ACTIVE',   -500, CURRENT_TIMESTAMP()),
    (7, 1002, 'bob2@example.com',  'US', 'ACTIVE',   2700, CURRENT_TIMESTAMP());
```

The intentional defects are:

- customer `1003` has no email
- customer `1004` has an unsupported country code
- customer `1005` has an unsupported status
- customer `1006` has a negative credit limit
- customer `1002` has two distinct source events; this is valid version history, not a duplicate EVENT_ID

The contract is one final current-state row per nonnull CUSTOMER_ID, with unique nonnull EVENT_ID and nonnull UPDATED_AT on source events. In this synthetic fixture, timestamp and EVENT_ID define precedence; real event ordering requires a trustworthy source version/sequence and tombstone handling. Source events are upserts only. Do not use this reduction to reconstruct deletes or arbitrary out-of-order source changes.

---

## 5. Create the Curated Target

```sql
CREATE TABLE CURATED.CUSTOMERS (
    CUSTOMER_ID    NUMBER,
    EMAIL          VARCHAR,
    COUNTRY_CODE   VARCHAR,
    STATUS         VARCHAR,
    CREDIT_LIMIT   NUMBER(12,2),
    UPDATED_AT     TIMESTAMP_LTZ,
    LOAD_TS        TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP()
);
```

Load a sample target dataset.

```sql
INSERT INTO CURATED.CUSTOMERS
    (CUSTOMER_ID, EMAIL, COUNTRY_CODE, STATUS, CREDIT_LIMIT, UPDATED_AT)
SELECT
    CUSTOMER_ID,
    EMAIL,
    COUNTRY_CODE,
    STATUS,
    CREDIT_LIMIT,
    UPDATED_AT
FROM RAW.CUSTOMER_EVENTS
QUALIFY ROW_NUMBER() OVER (
    PARTITION BY CUSTOMER_ID
    ORDER BY UPDATED_AT DESC, EVENT_ID DESC
) = 1;
```

This target intentionally contains the bad source values so the validation framework can detect them.

Expected initial candidate: 6 current-state rows from 7 events; customer 1002 has the latest email and limit 2700. There are four deliberately invalid current rows (null email, invalid country, invalid status, negative limit). Target key uniqueness should initially pass. The candidate must not be published.

---

# Part I — Data Quality Metadata

## 6. Create the Rule Configuration Table

A production framework should avoid hard-coding every rule into one monolithic procedure.

Create a metadata table describing the validations.

```sql
CREATE TABLE DQ.RULE_CONFIG (
    RULE_ID             NUMBER AUTOINCREMENT,
    RULE_NAME           VARCHAR,
    DATABASE_NAME       VARCHAR,
    SCHEMA_NAME         VARCHAR,
    TABLE_NAME          VARCHAR,
    COLUMN_NAME         VARCHAR,
    RULE_TYPE           VARCHAR,
    EXPECTED_VALUE      VARCHAR,
    SEVERITY            VARCHAR,
    IS_ACTIVE           BOOLEAN DEFAULT TRUE,
    CREATED_AT          TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP(),
    UPDATED_AT          TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP()
);
```

Example rule types include:

```text
NOT_NULL
UNIQUE
ACCEPTED_VALUES
MIN_VALUE
MAX_VALUE
FRESHNESS
ROW_COUNT
REFERENTIAL_INTEGRITY
CUSTOM_SQL
```

Insert representative rules.

```sql
INSERT INTO DQ.RULE_CONFIG
    (RULE_NAME, DATABASE_NAME, SCHEMA_NAME, TABLE_NAME,
     COLUMN_NAME, RULE_TYPE, EXPECTED_VALUE, SEVERITY)
VALUES
    ('customer_id_not_null',
     'SNOWFLAKE_DQ_PROJECT', 'CURATED', 'CUSTOMERS',
     'CUSTOMER_ID', 'NOT_NULL', NULL, 'CRITICAL'),

    ('customer_id_unique',
     'SNOWFLAKE_DQ_PROJECT', 'CURATED', 'CUSTOMERS',
     'CUSTOMER_ID', 'UNIQUE', NULL, 'CRITICAL'),

    ('email_not_null',
     'SNOWFLAKE_DQ_PROJECT', 'CURATED', 'CUSTOMERS',
     'EMAIL', 'NOT_NULL', NULL, 'HIGH'),

    ('valid_status',
     'SNOWFLAKE_DQ_PROJECT', 'CURATED', 'CUSTOMERS',
     'STATUS', 'ACCEPTED_VALUES', 'ACTIVE,INACTIVE,SUSPENDED', 'HIGH'),

    ('credit_limit_non_negative',
     'SNOWFLAKE_DQ_PROJECT', 'CURATED', 'CUSTOMERS',
     'CREDIT_LIMIT', 'MIN_VALUE', '0', 'HIGH');
```

Review the configuration.

```sql
SELECT *
FROM DQ.RULE_CONFIG
ORDER BY RULE_ID;
```

This table is a rule catalogue, not an arbitrary SQL execution engine. The worked procedure uses a fixed, reviewed nine-rule contract, not dynamic SQL from RULE_CONFIG; changing IS_ACTIVE or EXPECTED_VALUE here does not change runtime behavior. In production version rule definitions and approved thresholds with the deployed implementation, and enforce exact rule coverage. Never run untrusted CUSTOM_SQL as an owner-rights procedure.

Add the remaining four catalogue entries for the fixed lab contract:

```sql
INSERT INTO DQ.RULE_CONFIG
    (RULE_NAME, DATABASE_NAME, SCHEMA_NAME, TABLE_NAME,
     COLUMN_NAME, RULE_TYPE, EXPECTED_VALUE, SEVERITY)
VALUES
    ('valid_country', 'SNOWFLAKE_DQ_PROJECT', 'CURATED', 'CUSTOMERS',
     'COUNTRY_CODE', 'REFERENTIAL_INTEGRITY', '0', 'HIGH'),
    ('credit_source_contract', 'SNOWFLAKE_DQ_PROJECT', 'RAW', 'CUSTOMER_EVENTS',
     'EVENT_ID', 'CUSTOM_SQL', '0', 'CRITICAL'),
    ('customer_freshness', 'SNOWFLAKE_DQ_PROJECT', 'CURATED', 'CUSTOMERS',
     'UPDATED_AT', 'FRESHNESS', '0-1800 seconds', 'HIGH'),
    ('customer_reconciliation', 'SNOWFLAKE_DQ_PROJECT', 'CURATED', 'CUSTOMERS',
     NULL, 'CUSTOM_SQL', '0', 'CRITICAL');
```

For this lab, all nine rules are blocking at zero tolerance. Catalogue names must match the static implementation. The reference list is illustrative only, not a complete world-country reference dataset.

---

## 7. Create the Validation Run Table

Each execution should have a unique run identifier.

```sql
CREATE TABLE DQ.VALIDATION_RUNS (
    RUN_ID          VARCHAR,
    PIPELINE_NAME   VARCHAR,
    STARTED_AT      TIMESTAMP_LTZ,
    COMPLETED_AT    TIMESTAMP_LTZ,
    STATUS          VARCHAR,
    TOTAL_CHECKS    NUMBER,
    PASSED_CHECKS   NUMBER,
    FAILED_CHECKS   NUMBER,
    ERROR_MESSAGE   VARCHAR
);
```

Possible statuses:

```text
RUNNING
PASSED
FAILED
ERROR
```

Each evaluation creates a fresh attempt/run ID. Version and bind the run to the exact candidate, rule-set revision and source watermark in a deployed system. The static lab uses an exclusive, frozen candidate and does not persist those deployment-specific identifiers; do not reuse its PASS after any candidate change. ERROR means execution failed and blocks promotion, not zero failures.

---

## 8. Create the Validation Result Table

```sql
CREATE TABLE DQ.VALIDATION_RESULTS (
    RUN_ID              VARCHAR,
    RULE_NAME           VARCHAR,
    DATABASE_NAME       VARCHAR,
    SCHEMA_NAME         VARCHAR,
    TABLE_NAME          VARCHAR,
    COLUMN_NAME         VARCHAR,
    RULE_TYPE           VARCHAR,
    SEVERITY            VARCHAR,
    STATUS              VARCHAR,
    EXPECTED_VALUE      VARCHAR,
    ACTUAL_VALUE        VARCHAR,
    FAILED_ROW_COUNT    NUMBER,
    CHECKED_AT          TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP(),
    DETAILS             VARCHAR
);
```

This becomes the primary operational history for data quality checks.

FAILED_ROW_COUNT is nullable: dataset-level freshness and other non-row metrics must not be reported as failed rows. Duplicate excess counts and mismatch counts are violations, not necessarily distinct affected customers. Preserve rule metadata for each run.

---

# Part II — Core Validation Patterns

## 9. Required-Column Validation

Check whether required values are missing or blank:

```sql
SELECT COUNT(*) AS FAILED_ROWS
FROM CURATED.CUSTOMERS
WHERE EMAIL IS NULL OR TRIM(EMAIL) = '';
```

Expected result: 1 for the initial fixture. This is a read-only diagnostic; the procedure in Section 20 persists the result with the associated validation run ID. Do not insert standalone result rows with unrelated UUIDs. This rule checks presence only, not address format, deliverability or consent.

---

## 10. Uniqueness Validation

A simple duplicate check is:

```sql
SELECT
    CUSTOMER_ID,
    COUNT(*) AS RECORD_COUNT
FROM CURATED.CUSTOMERS
GROUP BY CUSTOMER_ID
HAVING COUNT(*) > 1;
```

For large datasets, count duplicate rows:

```sql
SELECT COALESCE(SUM(RECORD_COUNT - 1), 0) AS DUPLICATE_ROWS
FROM (
    SELECT CUSTOMER_ID, COUNT(*) AS RECORD_COUNT
    FROM CURATED.CUSTOMERS
    GROUP BY CUSTOMER_ID
    HAVING COUNT(*) > 1
);
```

Do not assume a declared Snowflake primary key automatically guarantees uniqueness. Validate business-key uniqueness explicitly when correctness depends on it.

The sum of RECORD_COUNT - 1 counts excess rows, not every row in a duplicate group. Initial curated result is zero; raw CUSTOMER_ID is intentionally repeated across events. Check NULL keys separately. Standard table primary/unique/foreign-key constraints are generally unenforced (NOT NULL and CHECK are enforced per current Snowflake documentation); hybrid-table constraints differ.

---

## 11. Accepted-Value Validation

Validate status values.

```sql
SELECT *
FROM CURATED.CUSTOMERS
WHERE STATUS NOT IN ('ACTIVE', 'INACTIVE', 'SUSPENDED')
   OR STATUS IS NULL;
```

Count failures.

```sql
SELECT COUNT(*) AS FAILED_ROWS
FROM CURATED.CUSTOMERS
WHERE STATUS NOT IN ('ACTIVE', 'INACTIVE', 'SUSPENDED')
   OR STATUS IS NULL;
```

---

## 12. Range Validation

Validate that credit limits cannot be negative.

```sql
SELECT *
FROM CURATED.CUSTOMERS
WHERE CREDIT_LIMIT IS NULL OR CREDIT_LIMIT < 0;
```

A more general numeric validation can test both boundaries.

```sql
SELECT *
FROM CURATED.CUSTOMERS
WHERE CREDIT_LIMIT IS NULL OR CREDIT_LIMIT < 0
   OR CREDIT_LIMIT > 1000000;
```

The fixed procedure enforces a nonnull, nonnegative value, not the optional upper bound example. A NULL is not caught by ordinary comparisons, so explicitly define and test null policy. Do not infer domain rules from SQL types alone.

---

## 13. Reference Data Validation

Create a valid-country reference table.

```sql
CREATE TABLE CURATED.COUNTRY_REFERENCE (
    COUNTRY_CODE VARCHAR,
    COUNTRY_NAME VARCHAR
);

INSERT INTO CURATED.COUNTRY_REFERENCE VALUES
    ('US', 'United States'),
    ('CA', 'Canada'),
    ('GB', 'United Kingdom'),
    ('AU', 'Australia');
```

Identify invalid references.

```sql
SELECT c.*
FROM CURATED.CUSTOMERS c
LEFT JOIN CURATED.COUNTRY_REFERENCE r
    ON c.COUNTRY_CODE = r.COUNTRY_CODE
WHERE r.COUNTRY_CODE IS NULL;
```

This detects customer `1004` with country code `XX`.

Validate reference-key uniqueness/nullability and use a versioned authorized reference snapshot. The lab list is deliberately scoped to four countries. An unmatched null/unknown code fails; use NOT EXISTS for violation counts to avoid multiplying rows if reference data is duplicated.

---

## 14. Freshness Validation

For this continuously delivered synthetic workload, freshness requires a nonempty dataset with newest source update between 0 and 1800 seconds old.

```sql
SELECT MAX(UPDATED_AT) AS latest_record,
       DATEDIFF('second', MAX(UPDATED_AT), CURRENT_TIMESTAMP()) AS age_seconds,
       CASE WHEN MAX(UPDATED_AT) IS NULL THEN 'FAIL'
            WHEN MAX(UPDATED_AT) > CURRENT_TIMESTAMP() THEN 'FAIL'
            WHEN MAX(UPDATED_AT) < DATEADD('second', -1800, CURRENT_TIMESTAMP()) THEN 'FAIL'
            ELSE 'PASS' END AS status
FROM CURATED.CUSTOMERS;
```

This rejects empty/all-null and future timestamps, and uses the exact 30-minute boundary instead of truncating to whole minutes. Initial data passes only when run promptly. In production, MAX(updated_at) is data age, not exact CDC lag or evidence that all records are fresh. Use expected batch/arrival windows, applied source watermark and monitoring heartbeats; distinguish legitimate inactivity, clock skew, late arrivals and missing data.

---

# Part III — Source-to-Target Reconciliation

## 15. Row Count Reconciliation

For append-only pipelines, source and target counts may sometimes be directly comparable.

For CDC pipelines, raw event count and target row count usually are not equivalent because multiple events can represent the same business key.

Instead compare the expected current-state population.

```sql
WITH EXPECTED AS (
    SELECT CUSTOMER_ID
    FROM RAW.CUSTOMER_EVENTS
    QUALIFY ROW_NUMBER() OVER (
        PARTITION BY CUSTOMER_ID
        ORDER BY UPDATED_AT DESC, EVENT_ID DESC
    ) = 1
)
SELECT
    (SELECT COUNT(*) FROM EXPECTED) AS EXPECTED_ROWS,
    (SELECT COUNT(*) FROM CURATED.CUSTOMERS) AS ACTUAL_ROWS;
```

Calculate the difference.

```sql
WITH EXPECTED AS (
    SELECT CUSTOMER_ID
    FROM RAW.CUSTOMER_EVENTS
    QUALIFY ROW_NUMBER() OVER (
        PARTITION BY CUSTOMER_ID
        ORDER BY UPDATED_AT DESC, EVENT_ID DESC
    ) = 1
)
SELECT
    (SELECT COUNT(*) FROM EXPECTED)
      -
    (SELECT COUNT(*) FROM CURATED.CUSTOMERS)
        AS ROW_COUNT_DIFFERENCE;
```

Expected:

```text
0
```

Freeze the expected source event boundary, candidate and reference data for all checks and promotion. The lab expects 6 versus 6; raw event count is 7. A count difference of zero is not a quality PASS if other rules fail. When source and target are changing concurrently, compare a documented common snapshot rather than sequential live counts.

---

## 16. Missing-Key Reconciliation

Find records expected from the source but missing from the target.

```sql
WITH EXPECTED AS (
    SELECT CUSTOMER_ID
    FROM RAW.CUSTOMER_EVENTS
    QUALIFY ROW_NUMBER() OVER (
        PARTITION BY CUSTOMER_ID
        ORDER BY UPDATED_AT DESC, EVENT_ID DESC
    ) = 1
)
SELECT e.CUSTOMER_ID
FROM EXPECTED e
LEFT JOIN CURATED.CUSTOMERS t
    ON e.CUSTOMER_ID = t.CUSTOMER_ID
WHERE t.CUSTOMER_ID IS NULL;
```

Find unexpected target records.

```sql
WITH EXPECTED AS (
    SELECT CUSTOMER_ID
    FROM RAW.CUSTOMER_EVENTS
    QUALIFY ROW_NUMBER() OVER (
        PARTITION BY CUSTOMER_ID
        ORDER BY UPDATED_AT DESC, EVENT_ID DESC
    ) = 1
)
SELECT t.CUSTOMER_ID
FROM CURATED.CUSTOMERS t
LEFT JOIN EXPECTED e
    ON t.CUSTOMER_ID = e.CUSTOMER_ID
WHERE e.CUSTOMER_ID IS NULL;
```

Check null/duplicate keys independently, using a stable candidate. Unexpected and missing keys can offset each other in counts; both must be tested.

---

## 17. Aggregate Reconciliation

Row counts alone do not prove data correctness.

Compare business aggregates as well.

```sql
WITH EXPECTED AS (
    SELECT
        CUSTOMER_ID,
        CREDIT_LIMIT
    FROM RAW.CUSTOMER_EVENTS
    QUALIFY ROW_NUMBER() OVER (
        PARTITION BY CUSTOMER_ID
        ORDER BY UPDATED_AT DESC, EVENT_ID DESC
    ) = 1
)
SELECT
    (SELECT SUM(CREDIT_LIMIT) FROM EXPECTED) AS SOURCE_TOTAL,
    (SELECT SUM(CREDIT_LIMIT) FROM CURATED.CUSTOMERS) AS TARGET_TOTAL;
```

Other useful reconciliation dimensions include:

- record count
- distinct business keys
- monetary totals
- min/max timestamps
- status counts
- counts by date
- counts by region
- counts by tenant/customer

Initial fixture source and candidate totals both equal 15,700. Matching totals do not establish validity: the negative amount is included on both sides. Compare the same eligible population and exact numeric types/currencies; define approved tolerances and treat NULL/missing data explicitly.

---

## 18. Hash-Based Reconciliation

For selected deterministic columns, create a row-level comparison hash.

```sql
WITH SOURCE_CURRENT AS (
    SELECT
        CUSTOMER_ID,
        EMAIL,
        COUNTRY_CODE,
        STATUS,
        CREDIT_LIMIT,
        UPDATED_AT
    FROM RAW.CUSTOMER_EVENTS
    QUALIFY ROW_NUMBER() OVER (
        PARTITION BY CUSTOMER_ID
        ORDER BY UPDATED_AT DESC, EVENT_ID DESC
    ) = 1
),
SOURCE_HASH AS (
    SELECT
        CUSTOMER_ID,
        HASH(
            CUSTOMER_ID,
            EMAIL,
            COUNTRY_CODE,
            STATUS,
            CREDIT_LIMIT,
            UPDATED_AT
        ) AS ROW_HASH
    FROM SOURCE_CURRENT
),
TARGET_HASH AS (
    SELECT
        CUSTOMER_ID,
        HASH(
            CUSTOMER_ID,
            EMAIL,
            COUNTRY_CODE,
            STATUS,
            CREDIT_LIMIT,
            UPDATED_AT
        ) AS ROW_HASH
    FROM CURATED.CUSTOMERS
)
SELECT
    COALESCE(s.CUSTOMER_ID, t.CUSTOMER_ID) AS CUSTOMER_ID,
    s.ROW_HASH AS SOURCE_HASH,
    t.ROW_HASH AS TARGET_HASH
FROM SOURCE_HASH s
FULL OUTER JOIN TARGET_HASH t
    ON s.CUSTOMER_ID = t.CUSTOMER_ID
WHERE s.ROW_HASH IS DISTINCT FROM t.ROW_HASH;
```

Hash comparison is useful when many columns need to be compared efficiently, but the selected columns and normalization rules must remain consistent on both sides.

HASH is a signed 64-bit noncryptographic hash and can collide; it is not a uniqueness proof or PHI anonymization technique. Confirm material discrepancies with exact NULL-safe comparisons (IS DISTINCT FROM) and key uniqueness checks. The fixed procedure uses exact comparisons of all six candidate fields.

---

# Part IV — Quarantine Pattern

## 19. Create a Quarantine Table

Invalid records should not disappear silently. Retain a restricted diagnostic record referencing the immutable candidate/run rather than copying all personal fields by default.

```sql
CREATE TABLE QUARANTINE.CUSTOMER_FAILURES (
    RUN_ID VARCHAR,
    CUSTOMER_ID NUMBER,
    RULE_NAME VARCHAR,
    FAILURE_REASON VARCHAR,
    QUARANTINED_AT TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP()
);
```

After running Section 20, use the returned failed run ID, while the associated candidate is still frozen. Set the session variable to the actual ID before executing (the example is intentionally commented).

```sql
-- SET DQ_RUN_ID = '<returned-failed-run-id>';
-- INSERT INTO QUARANTINE.CUSTOMER_FAILURES
--     (RUN_ID, CUSTOMER_ID, RULE_NAME, FAILURE_REASON)
-- SELECT $DQ_RUN_ID, C.CUSTOMER_ID,
--        'credit_limit_non_negative', 'Missing or negative credit limit'
-- FROM CURATED.CUSTOMERS C
-- WHERE (C.CREDIT_LIMIT IS NULL OR C.CREDIT_LIMIT < 0)
--   AND EXISTS (
--       SELECT 1 FROM DQ.VALIDATION_RESULTS R
--       WHERE R.RUN_ID = $DQ_RUN_ID
--         AND R.RULE_NAME = 'credit_limit_non_negative'
--         AND R.STATUS = 'FAIL'
--   );
```

Use one approved capture per run and scope to the immutable candidate; retries require a serialized idempotency policy or distinct audit attempt. This example records evidence for one rule only. Customer identifiers remain sensitive and require restricted access, appropriate masking and retention. If operationally necessary, store an access-controlled source record/version reference for replay. Quarantine is not equivalent to removing a row from a production dataset: approved actions include WARN, BLOCK_BATCH, BLOCK_PUBLISH or controlled correction/replay. The worked project blocks all nine failures and never deletes production data automatically.

---

# Part V — Reusable Validation Procedure

## 20. Create a Simple Validation Procedure

### Fixed nine-rule validation engine

The procedure implements reviewed rules explicitly rather than executing rule-config strings as SQL. All checks evaluate in a single INSERT ... SELECT statement, using a consistent statement snapshot of the frozen candidate, source and reference tables. It commits results and the terminal run state together. Invoke with no outer transaction and only under an exclusive candidate validation/publication workflow.

```sql
CREATE PROCEDURE DQ.RUN_CUSTOMER_VALIDATION()
RETURNS VARCHAR
LANGUAGE SQL
EXECUTE AS OWNER
AS
$$
DECLARE
    V_RUN_ID VARCHAR DEFAULT UUID_STRING();
    V_STARTED_AT TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP();
    V_FAILED NUMBER DEFAULT 0;
    V_TOTAL NUMBER DEFAULT 0;
    V_ERROR_CODE NUMBER;
    V_TX_OPEN BOOLEAN DEFAULT FALSE;
    E_COVERAGE EXCEPTION (-20001, 'Incomplete DQ rule coverage');
BEGIN
    BEGIN TRANSACTION;
    V_TX_OPEN := TRUE;

    INSERT INTO DQ.VALIDATION_RESULTS (
        RUN_ID, RULE_NAME, DATABASE_NAME, SCHEMA_NAME, TABLE_NAME,
        COLUMN_NAME, RULE_TYPE, SEVERITY, STATUS, EXPECTED_VALUE,
        ACTUAL_VALUE, FAILED_ROW_COUNT, DETAILS
    )
    WITH EXPECTED AS (
        SELECT CUSTOMER_ID, EMAIL, COUNTRY_CODE, STATUS,
               CREDIT_LIMIT, UPDATED_AT
        FROM RAW.CUSTOMER_EVENTS
        QUALIFY ROW_NUMBER() OVER (
            PARTITION BY CUSTOMER_ID
            ORDER BY UPDATED_AT DESC NULLS LAST, EVENT_ID DESC NULLS LAST
        ) = 1
    ),
    TARGET_METRICS AS (
        SELECT
            COALESCE(COUNT_IF(CUSTOMER_ID IS NULL), 0) AS NULL_KEYS,
            COALESCE(COUNT_IF(EMAIL IS NULL OR TRIM(EMAIL) = ''), 0) AS BAD_EMAILS,
            COALESCE(COUNT_IF(STATUS IS NULL OR STATUS NOT IN
                ('ACTIVE','INACTIVE','SUSPENDED')), 0) AS BAD_STATUS,
            COALESCE(COUNT_IF(CREDIT_LIMIT IS NULL OR CREDIT_LIMIT < 0), 0) AS BAD_LIMITS,
            MAX(UPDATED_AT) AS LAST_UPDATE
        FROM CURATED.CUSTOMERS
    ),
    DUPLICATES AS (
        SELECT COALESCE(SUM(N - 1), 0) AS EXCESS_ROWS
        FROM (
            SELECT CUSTOMER_ID, COUNT(*) AS N
            FROM CURATED.CUSTOMERS
            WHERE CUSTOMER_ID IS NOT NULL
            GROUP BY CUSTOMER_ID HAVING COUNT(*) > 1
        )
    ),
    INVALID_COUNTRY AS (
        SELECT COUNT(*) AS N
        FROM CURATED.CUSTOMERS C
        WHERE NOT EXISTS (
            SELECT 1 FROM CURATED.COUNTRY_REFERENCE R
            WHERE R.COUNTRY_CODE = C.COUNTRY_CODE
        )
    ),
    SOURCE_CONTRACT AS (
        SELECT
            (SELECT COUNT(*) FROM RAW.CUSTOMER_EVENTS
             WHERE CUSTOMER_ID IS NULL OR EVENT_ID IS NULL OR UPDATED_AT IS NULL)
            + (SELECT COALESCE(SUM(N - 1), 0)
               FROM (SELECT EVENT_ID, COUNT(*) AS N
                     FROM RAW.CUSTOMER_EVENTS
                     WHERE EVENT_ID IS NOT NULL
                     GROUP BY EVENT_ID HAVING COUNT(*) > 1)) AS N
    ),
    MISMATCH AS (
        SELECT COUNT(*) AS N
        FROM EXPECTED S
        FULL OUTER JOIN CURATED.CUSTOMERS T ON S.CUSTOMER_ID = T.CUSTOMER_ID
        WHERE S.CUSTOMER_ID IS NULL OR T.CUSTOMER_ID IS NULL
           OR S.EMAIL IS DISTINCT FROM T.EMAIL
           OR S.COUNTRY_CODE IS DISTINCT FROM T.COUNTRY_CODE
           OR S.STATUS IS DISTINCT FROM T.STATUS
           OR S.CREDIT_LIMIT IS DISTINCT FROM T.CREDIT_LIMIT
           OR S.UPDATED_AT IS DISTINCT FROM T.UPDATED_AT
    ),
    CHECKS AS (
        SELECT 'customer_id_not_null' AS RULE_NAME, 'CURATED' AS SCHEMA_NAME,
               'CUSTOMERS' AS TABLE_NAME, 'CUSTOMER_ID' AS COLUMN_NAME,
               'NOT_NULL' AS RULE_TYPE, 'CRITICAL' AS SEVERITY,
               NULL_KEYS AS VIOLATIONS, '0' AS EXPECTED_VALUE,
               NULL_KEYS::VARCHAR AS ACTUAL_VALUE, NULL_KEYS AS FAILED_ROW_COUNT
        FROM TARGET_METRICS
        UNION ALL SELECT 'customer_id_unique','CURATED','CUSTOMERS','CUSTOMER_ID',
            'UNIQUE','CRITICAL',EXCESS_ROWS,'0',EXCESS_ROWS::VARCHAR,EXCESS_ROWS
        FROM DUPLICATES
        UNION ALL SELECT 'email_not_null','CURATED','CUSTOMERS','EMAIL',
            'NOT_NULL','HIGH',BAD_EMAILS,'0',BAD_EMAILS::VARCHAR,BAD_EMAILS
        FROM TARGET_METRICS
        UNION ALL SELECT 'valid_status','CURATED','CUSTOMERS','STATUS',
            'ACCEPTED_VALUES','HIGH',BAD_STATUS,'0',BAD_STATUS::VARCHAR,BAD_STATUS
        FROM TARGET_METRICS
        UNION ALL SELECT 'credit_limit_non_negative','CURATED','CUSTOMERS','CREDIT_LIMIT',
            'MIN_VALUE','HIGH',BAD_LIMITS,'0',BAD_LIMITS::VARCHAR,BAD_LIMITS
        FROM TARGET_METRICS
        UNION ALL SELECT 'valid_country','CURATED','CUSTOMERS','COUNTRY_CODE',
            'REFERENTIAL_INTEGRITY','HIGH',N,'0',N::VARCHAR,N
        FROM INVALID_COUNTRY
        UNION ALL SELECT 'credit_source_contract','RAW','CUSTOMER_EVENTS','EVENT_ID',
            'CUSTOM_SQL','CRITICAL',N,'0',N::VARCHAR,NULL
        FROM SOURCE_CONTRACT
        UNION ALL SELECT 'customer_freshness','CURATED','CUSTOMERS','UPDATED_AT',
            'FRESHNESS','HIGH',
            IFF(LAST_UPDATE BETWEEN DATEADD('second', -1800, CURRENT_TIMESTAMP())
                               AND CURRENT_TIMESTAMP(), 0, 1),
            '0-1800 seconds',
            COALESCE(DATEDIFF('second', LAST_UPDATE, CURRENT_TIMESTAMP())::VARCHAR, 'NO DATA'),
            NULL
        FROM TARGET_METRICS
        UNION ALL SELECT 'customer_reconciliation','CURATED','CUSTOMERS',NULL,
            'CUSTOM_SQL','CRITICAL',N,'0',N::VARCHAR,NULL
        FROM MISMATCH
    )
    SELECT :V_RUN_ID, RULE_NAME, CURRENT_DATABASE(), SCHEMA_NAME, TABLE_NAME,
           COLUMN_NAME, RULE_TYPE, SEVERITY,
           IFF(VIOLATIONS = 0, 'PASS', 'FAIL'), EXPECTED_VALUE,
           ACTUAL_VALUE, FAILED_ROW_COUNT, 'Fixed lab rule contract v1'
    FROM CHECKS;

    SELECT COUNT(*), COALESCE(COUNT_IF(STATUS <> 'PASS' OR STATUS IS NULL), 0)
      INTO :V_TOTAL, :V_FAILED
    FROM DQ.VALIDATION_RESULTS
    WHERE RUN_ID = :V_RUN_ID;

    IF (V_TOTAL <> 9) THEN
        RAISE E_COVERAGE;
    END IF;

    INSERT INTO DQ.VALIDATION_RUNS (
        RUN_ID, PIPELINE_NAME, STARTED_AT, COMPLETED_AT, STATUS,
        TOTAL_CHECKS, PASSED_CHECKS, FAILED_CHECKS
    ) VALUES (
        :V_RUN_ID, 'CUSTOMER_PIPELINE', :V_STARTED_AT, CURRENT_TIMESTAMP(),
        IFF(:V_FAILED = 0, 'PASSED', 'FAILED'), :V_TOTAL,
        :V_TOTAL - :V_FAILED, :V_FAILED
    );

    COMMIT;
    V_TX_OPEN := FALSE;
    RETURN V_RUN_ID;
EXCEPTION
    WHEN OTHER THEN
        V_ERROR_CODE := SQLCODE;
        IF (V_TX_OPEN) THEN
            ROLLBACK;
            V_TX_OPEN := FALSE;
        END IF;
        BEGIN TRANSACTION;
        INSERT INTO DQ.VALIDATION_RUNS (
            RUN_ID, PIPELINE_NAME, STARTED_AT, COMPLETED_AT, STATUS, ERROR_MESSAGE
        ) VALUES (
            :V_RUN_ID, 'CUSTOMER_PIPELINE', :V_STARTED_AT, CURRENT_TIMESTAMP(),
            'ERROR', 'DQ execution error; SQLCODE=' || TO_VARCHAR(:V_ERROR_CODE)
        );
        COMMIT;
        RAISE;
END;
$$;
```

Run the framework after preparing the reference table in Section 13:

```sql
CALL DQ.RUN_CUSTOMER_VALIDATION();
SELECT * FROM DQ.VALIDATION_RUNS ORDER BY STARTED_AT DESC;
SELECT * FROM DQ.VALIDATION_RESULTS WHERE STATUS = 'FAIL' ORDER BY CHECKED_AT DESC;
```

Initial fixture expected (run promptly): 9 checks, 5 PASS, 4 FAIL (email, country, status and credit limit), overall FAILED. If data is older than 30 minutes, freshness also fails. Duplicate injection, missing keys and attribute mismatches must fail. The procedure records failures but returns the run ID; a successful CALL is not a policy PASS. A caller must retrieve the exact returned RUN_ID, require PASSED with TOTAL_CHECKS = 9, nine distinct approved rule names and no failed/error/missing results, and separately verify required schema and release gates. Treat an exception, missing audit, unknown commit outcome or unsupported rule as NOT VERIFIED and block publication. Do not query the latest global run for a release decision.

This is a static lab implementation; source-contract violation counts may overlap and reconciliation counts may be inflated by duplicate keys, which have separate blocking checks. It is not a general metadata engine or per-row quarantine procedure. Production requires a durable candidate/version and rule-set identity, actual release/alert integration and acceptance testing. Restrict procedure owner privileges to read the three candidate/source/reference objects and write only DQ metadata/results; grant USAGE only to the controlled orchestrator. Check source, candidate, reference and DQ data access separately.

---

# Part VI — Integrating Data Quality with CDC

## 21. Recommended CDC Processing Flow

For critical CDC pipelines, a failed validation must prevent publishing or committing invalid current state.

```text
CDC changes -> stable candidate or transactional work set
            -> DQ checks against source boundary
            -> PASS: approved target/offset commit or controlled publish
            -> FAIL/ERROR/unknown: preserve evidence, block publish, alert
```

When adapting Chapter 87, execute required checks inside the same target/stream consumption transaction, without DDL or an independently committing DQ procedure. If validation fails, roll back target changes and stream offset; record failure evidence in a separate transaction afterward. Alternatively consume into a durable replayable candidate and keep consumers on the prior approved version until all release checks pass. Do not CALL the self-committing procedure in Section 20 from inside the Chapter 87 transaction as if its results and outer DML would be atomic; scoped transactions have separate boundaries. For this lab, validation runs against an unpublished frozen candidate, and publication is conceptual. Production must bind approval to the exact immutable candidate version and prevent any mutation between validation and publish.

---

## 22. Batch-Level Validation

A large table should not always be rescanned after every incremental load.

If the CDC process records a batch or run identifier, validate the changed population when possible.

Example:

```sql
SELECT COUNT(*)
FROM CURATED.CUSTOMERS
WHERE LOAD_TS >= DATEADD('minute', -10, CURRENT_TIMESTAMP())
  AND EMAIL IS NULL;
```

Better production designs maintain an explicit pipeline run identifier such as:

```text
PIPELINE_RUN_ID
CDC_BATCH_ID
SOURCE_BATCH_ID
```

This allows validations to target exactly the records associated with a load.

LOAD_TS is an insertion timestamp in this sample; updates may not set it and deletes disappear. A time-window check can miss updates, late events or replays. Use exact changed keys/run identity and include delete reconciliation and target uniqueness against unchanged rows, then execute periodic full checks.

---

## 23. Idempotent Validation

Each validation attempt uses a new RUN_ID; preserve historical failures and never overwrite a result simply to turn it green. For a durable production orchestrator, persist a separate batch/candidate version and rule-set version alongside the attempt ID. An ambiguous response after COMMIT must be reconciled by that stable identity before deciding whether to launch another evaluation.

The lab procedure writes one row per fixed rule per run atomically. Check for unexpected duplicate rows:

```sql
SELECT RUN_ID, RULE_NAME, COUNT(*) AS copies
FROM DQ.VALIDATION_RESULTS
GROUP BY RUN_ID, RULE_NAME
HAVING COUNT(*) <> 1;
```

Expected zero rows. This alone does not detect missing rules; validate the exact approved rule set and count. Standard table uniqueness is not enforced, so serialize retries and enforce logical result identity in the orchestrator. A retry gets a new auditable run; an old PASS never authorizes a changed candidate.

---

# Part VII — Schema Validation

## 24. Validate Expected Columns

Query Snowflake metadata to verify that required columns exist.

```sql
SELECT
    COLUMN_NAME,
    DATA_TYPE,
    IS_NULLABLE
FROM SNOWFLAKE_DQ_PROJECT.INFORMATION_SCHEMA.COLUMNS
WHERE TABLE_SCHEMA = 'CURATED'
  AND TABLE_NAME = 'CUSTOMERS'
ORDER BY ORDINAL_POSITION;
```

Find a required column.

```sql
SELECT COUNT(*) AS COLUMN_EXISTS
FROM SNOWFLAKE_DQ_PROJECT.INFORMATION_SCHEMA.COLUMNS
WHERE TABLE_SCHEMA = 'CURATED'
  AND TABLE_NAME = 'CUSTOMERS'
  AND COLUMN_NAME = 'CUSTOMER_ID';
```

Expected:

```text
1
```

Schema validation can detect:

- missing columns
- unexpected columns
- changed data types
- changed nullability expectations
- incompatible schema evolution

This is especially useful when upstream systems evolve independently from the Snowflake pipeline.

The displayed existence query does not validate types, precision/scale, or nullability. Compare all expected definitions in an approved schema contract, including timestamps and NUMBER(12,2). Missing visibility or insufficient privileges are NOT VERIFIED, not PASS. This schema checklist is a separate gate from the nine-rule procedure.

---

# Part VIII — Monitoring

## 25. Data Quality Dashboard Queries

### Latest Validation Runs

```sql
SELECT
    RUN_ID,
    PIPELINE_NAME,
    STARTED_AT,
    COMPLETED_AT,
    STATUS,
    TOTAL_CHECKS,
    PASSED_CHECKS,
    FAILED_CHECKS
FROM DQ.VALIDATION_RUNS
ORDER BY STARTED_AT DESC
LIMIT 20;
```

### Failure Rate by Rule

```sql
SELECT
    RULE_NAME,
    COUNT(*) AS EXECUTIONS,
    COALESCE(COUNT_IF(STATUS = 'FAIL'), 0) AS FAILURES,
    ROUND(
        100.0 * COALESCE(COUNT_IF(STATUS = 'FAIL'), 0) / NULLIF(COUNT(*), 0),
        2
    ) AS FAILURE_PERCENT
FROM DQ.VALIDATION_RESULTS
GROUP BY RULE_NAME
ORDER BY FAILURE_PERCENT DESC;
```

### Recent Critical Failures

```sql
SELECT *
FROM DQ.VALIDATION_RESULTS
WHERE STATUS = 'FAIL'
  AND SEVERITY = 'CRITICAL'
  AND CHECKED_AT >= DATEADD('hour', -24, CURRENT_TIMESTAMP())
ORDER BY CHECKED_AT DESC;
```

### Failed Rows Over Time

```sql
SELECT
    DATE_TRUNC('hour', CHECKED_AT) AS HOUR,
    SUM(FAILED_ROW_COUNT) AS FAILED_ROWS
FROM DQ.VALIDATION_RESULTS
WHERE CHECKED_AT >= DATEADD('day', -7, CURRENT_TIMESTAMP())
GROUP BY 1
ORDER BY 1;
```

A rule failure percentage counts rule executions, not bad-row percentage. Summing failed row counts across rules double-counts customers with multiple violations; dataset-level metrics with NULL counts are excluded. Monitor ERROR runs, absent runs and incomplete rule coverage from VALIDATION_RUNS, not just FAIL rows. In production alert on failure of the gate itself.

---

## 26. Suggested Alert Conditions

Useful alert conditions include:

| Condition | Suggested Severity |
|---|---|
| Business key contains NULL | Critical |
| Business key duplicates detected | Critical |
| Source/target reconciliation mismatch | Critical |
| CDC freshness SLA exceeded | Critical/High |
| Required business attribute missing | High |
| Invalid reference value | High |
| Invalid numeric range | High |
| Optional attribute quality issue | Medium/Low |
| Quality failure rate suddenly increases | High |

Severity should reflect business impact rather than simply the technical type of check.

Thresholds must be documented and approved by data/business owners, with critical mandatory checks fail-closed. The lab implements zero tolerance; any optional percentage-based rule needs an explicit denominator, null/empty policy, minimum sample size and approved severity/action. Native Snowflake Data Quality Monitoring (data metric functions and expectations) requires Enterprise Edition; it can supplement monitoring but must be integrated with an actual publication gate.

---

# Part IX — Failure Injection Lab

## 27. Inject a Duplicate

```sql
INSERT INTO CURATED.CUSTOMERS
(
    CUSTOMER_ID,
    EMAIL,
    COUNTRY_CODE,
    STATUS,
    CREDIT_LIMIT,
    UPDATED_AT
)
SELECT
    CUSTOMER_ID,
    EMAIL,
    COUNTRY_CODE,
    STATUS,
    CREDIT_LIMIT,
    UPDATED_AT
FROM CURATED.CUSTOMERS
WHERE CUSTOMER_ID = 1001
LIMIT 1;
```

Detect it.

```sql
SELECT
    CUSTOMER_ID,
    COUNT(*) AS RECORD_COUNT
FROM CURATED.CUSTOMERS
GROUP BY CUSTOMER_ID
HAVING COUNT(*) > 1;
```

Expected:

```text
CUSTOMER_ID 1001 is returned.
```

Failure injection modifies only the dedicated lab candidate. Run Section 20 and verify the uniqueness rule fails and publication is blocked. Keep this result for history; restore by the controlled rebuild in Section 31 before any clean baseline test. Do not use broad DELETE to remove duplicates in production.

---

## 28. Inject a Freshness Failure

```sql
UPDATE CURATED.CUSTOMERS
SET UPDATED_AT = DATEADD('hour', -5, CURRENT_TIMESTAMP());
```

Run:

```sql
SELECT
    MAX(UPDATED_AT),
    DATEDIFF('minute', MAX(UPDATED_AT), CURRENT_TIMESTAMP()) AS AGE_MINUTES
FROM CURATED.CUSTOMERS;
```

If the freshness SLA is 30 minutes, the check should fail.

Rerun the validation procedure and expect the freshness rule to fail (and reconciliation may fail because source timestamps are unchanged). This mutation must never be performed on a shared/production dataset.

---

## 29. Inject a Source/Target Mismatch

Delete one target record.

```sql
DELETE FROM CURATED.CUSTOMERS
WHERE CUSTOMER_ID = 1003;
```

Run the missing-key reconciliation query.

Expected:

```text
1003
```

The validation framework should detect the mismatch even though the target table itself remains queryable.

Rerun the procedure; the reconciliation rule must fail. These three injections can be cumulative and may yield multiple failed rules. Keep evidence and rebuild the lab candidate to reset it.

---

# Part X — Recovery and Remediation

## 30. Failure Response Workflow

Use the following operational sequence when a quality gate fails.

```text
1. Identify the failed pipeline run.
2. Identify the failed rule.
3. Determine affected row count.
4. Inspect representative failed records.
5. Determine whether the problem originated upstream or in Snowflake processing.
6. Stop downstream publication when business correctness requires it.
7. Quarantine affected records when appropriate.
8. Correct source data or transformation logic.
9. Replay or reprocess the affected batch.
10. Rerun validation.
11. Reconcile source and target.
12. Resume downstream processing.
13. Record the operational outcome.
```

Do not treat rerunning the pipeline as sufficient remediation unless the underlying defect has been identified.

---

## 31. Replay Validation

For the synthetic fixture only, append corrected versions of the four invalid source events, preserving the original history. Give all corrections distinct EVENT_IDs and a later timestamp, and rebuild the **unpublished sandbox candidate** under an exclusive writer policy. Run once in a fresh exercise; if re-running, allocate new event IDs or reset the entire disposable lab. This is not a production repair script.

```sql
INSERT INTO RAW.CUSTOMER_EVENTS
    (EVENT_ID, CUSTOMER_ID, EMAIL, COUNTRY_CODE, STATUS, CREDIT_LIMIT, UPDATED_AT)
VALUES
    (8,1003,'customer3@example.com','CA','ACTIVE',4000,CURRENT_TIMESTAMP()),
    (9,1004,'customer4@example.com','US','ACTIVE',3000,CURRENT_TIMESTAMP()),
    (10,1005,'customer5@example.com','US','ACTIVE',1500,CURRENT_TIMESTAMP()),
    (11,1006,'customer6@example.com','US','ACTIVE',500,CURRENT_TIMESTAMP());

BEGIN TRANSACTION;
DELETE FROM CURATED.CUSTOMERS;
INSERT INTO CURATED.CUSTOMERS
    (CUSTOMER_ID, EMAIL, COUNTRY_CODE, STATUS, CREDIT_LIMIT, UPDATED_AT)
SELECT CUSTOMER_ID, EMAIL, COUNTRY_CODE, STATUS, CREDIT_LIMIT, UPDATED_AT
FROM RAW.CUSTOMER_EVENTS
QUALIFY ROW_NUMBER() OVER (
    PARTITION BY CUSTOMER_ID ORDER BY UPDATED_AT DESC, EVENT_ID DESC
) = 1;
-- Commit only if both DML statements succeed; otherwise ROLLBACK.
COMMIT;
```

The client must stop and roll back on any failed statement; a SQL script can otherwise continue to COMMIT. This rebuild deliberately resets all candidate mutations from Sections 27–29. The source correction values are fabricated for the lab, not a rule for fixing real customers.

```sql
CALL DQ.RUN_CUSTOMER_VALIDATION();
SELECT * FROM DQ.VALIDATION_RUNS ORDER BY STARTED_AT DESC LIMIT 1;
```

Expected for a prompt, isolated lab run: 6 target rows, 9 checks, 9 PASS, 0 FAIL, overall PASSED. For release use the exact returned RUN_ID, not the latest-row demonstration. Verify schema and exact source/target reconciliation separately. In production repair source data through its owner and replay the controlled affected scope rather than deleting/rebuilding an exposed table.

---

# Part XI — Production Engineering Considerations

## 32. Avoid Full-Table Validation for Every CDC Batch

Repeatedly scanning multi-terabyte tables can create unnecessary compute consumption.

Prefer:

- batch-scoped validation
- partition/date-scoped validation
- changed-key validation
- incremental aggregate reconciliation
- scheduled full reconciliation

A common pattern is:

```text
Every CDC batch
    -> lightweight incremental checks

Hourly / Daily
    -> broader reconciliation

Weekly / Scheduled
    -> deep full-table validation
```

The exact cadence should be based on business risk, pipeline volume, and cost.

---

## 33. Separate Pipeline Success from Data Success

These states are not equivalent:

```text
Task succeeded
MERGE succeeded
Data is correct
```

A technically successful SQL statement can still load:

- duplicates
- stale data
- invalid codes
- incomplete records
- incorrect transformations
- missing source records

Production observability should therefore track both pipeline execution and data-quality outcomes.

---

## 34. Preserve Validation History

Do not overwrite historical failures.

Historical data helps identify:

- recurring source defects
- unstable pipelines
- worsening quality trends
- SLA violations
- high-failure attributes
- repeated operational incidents

Retention can be controlled separately from current-state dashboards.

Preserve attempt history and rule-set/candidate versions; distinguish remediation from retroactive change to a result. Protect operational tables with appropriate retention and masking. Never record raw exception messages containing customer data or secrets.

---

## 35. Avoid Logging Sensitive Data Unnecessarily

Quality tables often become operational datasets containing copies of failed records.

Do not automatically copy every source column into a failure table.

Prefer storing:

```text
business key
rule name
failure reason
batch/run ID
safe diagnostic attributes
```

Sensitive fields should only be retained when operationally necessary and protected using the same governance controls as the source data.

---

## 36. Make Rules Observable

A rule should have operational ownership.

Useful metadata includes:

```text
RULE_ID
RULE_NAME
OWNER
SEVERITY
PIPELINE
OBJECT
BUSINESS_DESCRIPTION
THRESHOLD
ACTIVE_FLAG
CREATED_AT
UPDATED_AT
```

For mature environments, also track:

```text
notification destination
runbook link
SLA
allowed failure percentage
last successful execution
```

---

# Part XII — Troubleshooting Runbook

## 37. Validation Suddenly Starts Failing

Check recent failures.

```sql
SELECT *
FROM DQ.VALIDATION_RESULTS
WHERE STATUS = 'FAIL'
ORDER BY CHECKED_AT DESC;
```

Then determine:

```text
Did source data change?
Did the schema change?
Did transformation logic change?
Did a reference table change?
Did a new code/value appear?
Did CDC processing skip records?
Is the validation threshold still correct?
```

Do not immediately disable the rule simply because new production data violates it.

---

## 38. Source Count and Target Count Differ

Investigate in this order:

```text
1. Confirm the counts are logically comparable.
2. Check CDC inserts, updates, and deletes separately.
3. Compare distinct business keys.
4. Find missing target keys.
5. Find unexpected target keys.
6. Compare aggregates.
7. Inspect failed/rejected/quarantined records.
8. Check pipeline execution history.
9. Check replay/backfill activity.
```

Raw CDC event counts should generally not be compared directly with current-state target counts.

---

## 39. Validation Query Is Too Expensive

Inspect query history and profile the validation SQL.

Common causes include:

- full scans of very large tables
- repeated `COUNT(DISTINCT ...)`
- large joins
- validation of unchanged historical data
- too many overlapping validation jobs

Possible improvements:

```text
validate only changed keys
validate by batch ID
validate recent partitions
persist reconciliation metrics
run deep checks less frequently
combine compatible scans
right-size the validation warehouse
```

Do not remove critical correctness checks solely to reduce compute cost.

---

## 40. False Positive Quality Failure

Confirm:

```text
rule definition
business expectation
NULL semantics
timezone handling
late-arriving data allowance
freshness threshold
reference-table version
CDC ordering assumptions
```

If the business rule changed, version or update the rule intentionally and document why.

---

# Part XIII — Production Acceptance Test

## 41. Acceptance Checklist

The project is complete when all of the following have been demonstrated.

### Framework

- [ ] Dedicated DQ schema exists.
- [ ] Rule configuration exists.
- [ ] Validation run history exists.
- [ ] Rule-level results are persisted.
- [ ] Validation can be rerun safely.

### Quality Checks

- [ ] NOT NULL validation works.
- [ ] uniqueness validation works.
- [ ] accepted-value validation works.
- [ ] range validation works.
- [ ] reference validation works.
- [ ] freshness validation works.
- [ ] schema validation works.

### Reconciliation

- [ ] source/target expected row counts can be compared.
- [ ] missing business keys can be identified.
- [ ] unexpected target keys can be identified.
- [ ] aggregate reconciliation works.
- [ ] row-level mismatch detection is available where required.

### Operations

- [ ] bad data can be quarantined.
- [ ] failed rules have severity.
- [ ] recent failures can be queried quickly.
- [ ] quality history can be trended.
- [ ] failure injection produces expected alerts/results.
- [ ] remediation and replay can return the pipeline to a passing state.

Do not mark requirements complete without observed results. Test execution errors (e.g. deliberately unavailable lab reference object) and missing-required-rule behavior in a disposable setup; verify ERROR/missing evidence blocks release. Test empty data, NULL/blank fields, future timestamps, duplicated events, exact reconciliation mismatch and old PASS reuse. Actual deployment must demonstrate consumers cannot see a failed candidate.

---

## 42. Final End-to-End Test

Perform the following sequence:

```text
1. Load valid source data.
2. Process it into the curated target.
3. Run the DQ framework.
4. Confirm all expected rules pass.
5. Insert an invalid record.
6. Rerun validation.
7. Confirm the appropriate rule fails.
8. Confirm the failed row can be identified or quarantined.
9. Correct the bad data.
10. Replay/reprocess the affected record.
11. Rerun validation.
12. Confirm all critical rules pass.
13. Run source-to-target reconciliation.
14. Confirm there are no unexplained mismatches.
```

This verifies not only detection, but also operational recoverability.

Use a bounded synthetic sandbox, no production data or failure injection against real consumers. Record expected and actual counts, rule results, alert delivery, rejection/recovery and exact run/candidate identities. Perform cleanup only on the verified lab-owned database/warehouse after confirming no active work and approval.

---

# 43. Production Design Summary

A production Snowflake data quality framework should provide five capabilities:

```text
DETECT
RECORD
ISOLATE
RECONCILE
RECOVER
```

The resulting architecture becomes:

```text
                 +-------------------+
                 | Source Systems    |
                 +---------+---------+
                           |
                           v
                 +-------------------+
                 | Raw / Landing     |
                 +---------+---------+
                           |
                           | CDC / Incremental Load
                           v
                 +-------------------+
                 | Curated Target    |
                 +---------+---------+
                           |
                           v
              +--------------------------+
              | Data Quality Framework   |
              |                          |
              | Completeness             |
              | Uniqueness               |
              | Validity                 |
              | Referential Integrity    |
              | Freshness                |
              | Reconciliation           |
              | Schema Validation        |
              +------------+-------------+
                           |
             +-------------+-------------+
             |                           |
             v                           v
     +---------------+           +---------------+
     | PASS          |           | FAIL          |
     | Publish       |           | Quarantine    |
     | Continue      |           | Alert         |
     +---------------+           +-------+-------+
                                         |
                                         v
                                 +---------------+
                                 | Remediate     |
                                 | Replay        |
                                 | Revalidate    |
                                 +---------------+
```

The key operational principle is simple:

> A successful pipeline execution does not prove that the resulting data is correct.

Data quality must therefore be observable, testable, repeatable, and recoverable just like the pipeline itself.

---

# 44. What You Built

In this project you created:

- a Snowflake data quality metadata model
- validation run tracking
- persistent rule-level results
- NOT NULL validation
- uniqueness checks
- accepted-value checks
- numeric range validation
- reference-data validation
- freshness monitoring
- source-to-target reconciliation
- aggregate reconciliation
- hash-based comparisons
- quarantine handling
- a reusable validation procedure
- CDC quality-gate patterns
- schema validation
- monitoring queries
- failure injection tests
- recovery and replay procedures
- production acceptance criteria

This framework can be extended for application-specific tables and integrated with Chapter 87 only after the appropriate atomic commit or immutable candidate publication design is implemented and tested.

**Chapter 88 status: Documentation validation complete; live SQL, publication, remediation and failure-injection tests pending.**

### Official references

- [Constraints](https://docs.snowflake.com/en/sql-reference/constraints)
- [COUNT_IF](https://docs.snowflake.com/en/sql-reference/functions/count_if)
- [NULL-safe comparisons](https://docs.snowflake.com/en/sql-reference/functions/is-distinct-from)
- [HASH](https://docs.snowflake.com/en/sql-reference/functions/hash)
- [Transactions](https://docs.snowflake.com/en/sql-reference/transactions)
- [Snowflake Scripting procedures](https://docs.snowflake.com/en/developer-guide/stored-procedure/stored-procedures-snowflake-scripting)
- [Owner and caller rights](https://docs.snowflake.com/en/developer-guide/stored-procedure/stored-procedures-rights)
- [Information Schema](https://docs.snowflake.com/en/sql-reference/info-schema)
- [Data quality expectations](https://docs.snowflake.com/en/user-guide/data-quality-expectations)
- [Data quality notifications](https://docs.snowflake.com/en/user-guide/data-quality-notifications)

---

## Next Chapter

**Chapter 89 — Snowflake Pipeline Observability & Monitoring Project**

The next project builds operational observability around Snowflake pipelines, including task execution, stream state, query history, load failures, pipeline SLAs, data freshness, warehouse behavior, failure diagnostics, and operational dashboards.
