# Chapter 88 — Snowflake Data Quality & Validation Project

## 88.1 Project goal

Build a Snowflake data quality (DQ) check for a customer dataset. Seven synthetic events produce six current customers. The first candidate has the expected number of customers and the correct aggregate credit limit, yet four quality rules fail. You will isolate those failures, rebuild the candidate and verify the exact validation attempt before considering publication.

Use sections 88.3–88.20 for setup and the initial failure. Sections 88.21–88.26 cover integration, release checks and monitoring. Run the fault injections in sections 88.27–88.29 only on this disposable candidate, followed by the recovery in section 88.31. Section 88.42 gives the expected results.

## 88.2 Architecture and release boundary

| Layer | Purpose | Evidence |
| --- | --- | --- |
| RAW.CUSTOMER_EVENTS | Preserve upsert events | Unique event IDs and source boundary |
| CURATED.CUSTOMERS | Hold the unpublished candidate | Frozen revision and current business keys |
| CURATED.COUNTRY_REFERENCE | Define permitted codes | Approved reference version |
| DQ.VALIDATION_RUNS | Record each attempt | Run ID, candidate ID, contract version and terminal status |
| DQ.VALIDATION_RESULTS | Explain the outcome | One result per required rule |
| QUARANTINE.CUSTOMER_FAILURES | Restrict investigation details | Run-scoped failure references |

Keep consumers on the previously approved dataset. Freeze the candidate, source and reference snapshot until the decision is complete. A changed input requires a new candidate ID. The lab records the supplied label and relies on a single writer to enforce that freeze. A production orchestrator must bind it to an immutable snapshot and prevent a change between validation and publication. This chapter does not publish data.

## 88.3 Create an isolated training environment

Use an approved setup role and unique unused names for CH88_LAB and CH88_LAB_WH throughout, including catalog strings and metadata queries. Use synthetic data only. Verify the connection before issuing DDL.

```sql
SELECT CURRENT_ORGANIZATION_NAME(), CURRENT_ACCOUNT_NAME(), CURRENT_REGION(),
       CURRENT_ROLE(), CURRENT_DATABASE(), CURRENT_TRANSACTION();
SHOW PARAMETERS LIKE 'AUTOCOMMIT' IN SESSION;
```

Stop if the environment is wrong, any object already exists or a transaction is open. Use a fresh session with AUTOCOMMIT enabled, a credit budget and a test deadline. Stop on the first setup error. DDL can commit an open transaction.

```sql
CREATE DATABASE CH88_LAB;
CREATE SCHEMA CH88_LAB.RAW;
CREATE SCHEMA CH88_LAB.CURATED;
CREATE SCHEMA CH88_LAB.DQ;
CREATE SCHEMA CH88_LAB.QUARANTINE;

CREATE WAREHOUSE CH88_LAB_WH
    WAREHOUSE_SIZE = 'XSMALL'
    AUTO_SUSPEND = 60
    AUTO_RESUME = TRUE
    INITIALLY_SUSPENDED = TRUE;

USE WAREHOUSE CH88_LAB_WH;
USE DATABASE CH88_LAB;
SELECT CURRENT_DATABASE(), CURRENT_WAREHOUSE(), CURRENT_ROLE();
```

Recheck context after reconnecting. Two-part names in this chapter depend on the selected database. Keep the setup role separate from the procedure owner and operational caller. Grant the procedure owner parent access, SELECT on all three input tables and on DQ.VALIDATION_RESULTS, and INSERT on the two audit tables. Restrict procedure invocation and audit reads to authorized roles. Grant no candidate write privilege to consumers.

## 88.4 Create the Source Dataset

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

## 88.5 Create the Curated Target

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
    ORDER BY UPDATED_AT DESC NULLS LAST, EVENT_ID DESC NULLS LAST
) = 1;
```

This target intentionally contains the bad source values so the validation framework can detect them.

Expected initial candidate: 6 current-state rows from 7 events; customer 1002 has the latest email and limit 2700. There are four deliberately invalid current rows (null email, invalid country, invalid status, negative limit). Target key uniqueness should initially pass. The candidate must not be published.

## 88.6 Create the Rule Configuration Table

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
     'CH88_LAB', 'CURATED', 'CUSTOMERS',
     'CUSTOMER_ID', 'NOT_NULL', NULL, 'CRITICAL'),

    ('customer_id_unique',
     'CH88_LAB', 'CURATED', 'CUSTOMERS',
     'CUSTOMER_ID', 'UNIQUE', NULL, 'CRITICAL'),

    ('email_not_null',
     'CH88_LAB', 'CURATED', 'CUSTOMERS',
     'EMAIL', 'NOT_NULL', NULL, 'HIGH'),

    ('valid_status',
     'CH88_LAB', 'CURATED', 'CUSTOMERS',
     'STATUS', 'ACCEPTED_VALUES', 'ACTIVE,INACTIVE,SUSPENDED', 'HIGH'),

    ('credit_limit_non_negative',
     'CH88_LAB', 'CURATED', 'CUSTOMERS',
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
    ('valid_country', 'CH88_LAB', 'CURATED', 'CUSTOMERS',
     'COUNTRY_CODE', 'REFERENTIAL_INTEGRITY', '0', 'HIGH'),
    ('credit_source_contract', 'CH88_LAB', 'RAW', 'CUSTOMER_EVENTS',
     'EVENT_ID', 'CUSTOM_SQL', '0', 'CRITICAL'),
    ('customer_freshness', 'CH88_LAB', 'CURATED', 'CUSTOMERS',
     'UPDATED_AT', 'FRESHNESS', '0-1800 seconds', 'HIGH'),
    ('customer_reconciliation', 'CH88_LAB', 'CURATED', 'CUSTOMERS',
     NULL, 'CUSTOM_SQL', '0', 'CRITICAL');
```

For this lab, all nine rules are blocking at zero tolerance. Catalogue names must match the static implementation. The country list covers only the four approved lab codes.

## 88.7 Create the Validation Run Table

Each execution should have a unique run identifier.

```sql
CREATE TABLE DQ.VALIDATION_RUNS (
    RUN_ID          VARCHAR,
    CANDIDATE_ID    VARCHAR,
    RULESET_VERSION VARCHAR,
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

The procedure writes a terminal PASSED or FAILED record after evaluating all rules. ERROR signals an execution problem if the failure handler can record it. Use scheduler history for active attempts. Missing or ambiguous evidence blocks release.

Each attempt has a new run ID. The same frozen candidate can be rechecked under a new run. A different candidate requires a new label even when the source row count stays the same.

## 88.8 Create the Validation Result Table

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

## 88.9 Required-Column Validation

Check whether required values are missing or blank:

```sql
SELECT COUNT(*) AS FAILED_ROWS
FROM CURATED.CUSTOMERS
WHERE EMAIL IS NULL OR TRIM(EMAIL) = '';
```

Expected result: 1 for the initial fixture. This is a read-only diagnostic; the procedure in Section 88.20 persists the result with the associated validation run ID. Do not insert standalone result rows with unrelated UUIDs. This rule checks presence only, not address format, deliverability or consent.

## 88.10 Uniqueness Validation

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

## 88.11 Accepted values

Use an explicit NULL test because NOT IN alone leaves missing values unknown. The lab accepts three uppercase status codes.

```sql
SELECT COUNT(*) AS failed_rows
FROM CURATED.CUSTOMERS
WHERE status IS NULL OR status NOT IN ('ACTIVE','INACTIVE','SUSPENDED');
```

Expect one failure for UNKNOWN. Report the count and keep customer records in the restricted environment.

## 88.12 Numeric range

A credit limit of zero is valid. A missing or negative value fails. Only the first count below belongs to the fixed contract. The second demonstrates how a proposed upper limit would change the rule.

```sql
SELECT COALESCE(COUNT_IF(credit_limit IS NULL OR credit_limit < 0), 0) AS failed_rows,
       COALESCE(COUNT_IF(credit_limit > 1000000), 0) AS above_proposed_limit
FROM CURATED.CUSTOMERS;
```

Expect one failure and zero above the proposed limit. Empty input must still fail freshness.

## 88.13 Reference Data Validation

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

## 88.14 Freshness Validation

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

## 88.15 Row Count Reconciliation

For append-only pipelines, source and target counts may sometimes be directly comparable.

For CDC pipelines, raw event count and target row count usually are not equivalent because multiple events can represent the same business key.

Instead compare the expected current-state population.

```sql
WITH EXPECTED AS (
    SELECT CUSTOMER_ID
    FROM RAW.CUSTOMER_EVENTS
    QUALIFY ROW_NUMBER() OVER (
        PARTITION BY CUSTOMER_ID
        ORDER BY UPDATED_AT DESC NULLS LAST, EVENT_ID DESC NULLS LAST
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
        ORDER BY UPDATED_AT DESC NULLS LAST, EVENT_ID DESC NULLS LAST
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

## 88.16 Missing-Key Reconciliation

Find records expected from the source but missing from the target.

```sql
WITH EXPECTED AS (
    SELECT CUSTOMER_ID
    FROM RAW.CUSTOMER_EVENTS
    QUALIFY ROW_NUMBER() OVER (
        PARTITION BY CUSTOMER_ID
        ORDER BY UPDATED_AT DESC NULLS LAST, EVENT_ID DESC NULLS LAST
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
        ORDER BY UPDATED_AT DESC NULLS LAST, EVENT_ID DESC NULLS LAST
    ) = 1
)
SELECT t.CUSTOMER_ID
FROM CURATED.CUSTOMERS t
LEFT JOIN EXPECTED e
    ON t.CUSTOMER_ID = e.CUSTOMER_ID
WHERE e.CUSTOMER_ID IS NULL;
```

Check null/duplicate keys independently, using a stable candidate. Unexpected and missing keys can offset each other in counts; both must be tested.

## 88.17 Aggregate Reconciliation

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
        ORDER BY UPDATED_AT DESC NULLS LAST, EVENT_ID DESC NULLS LAST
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

## 88.18 Hash-Based Reconciliation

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
        ORDER BY UPDATED_AT DESC NULLS LAST, EVENT_ID DESC NULLS LAST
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

## 88.19 Create a Quarantine Table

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

After running Section 88.20, use the returned failed run ID, while the associated candidate is still frozen. Set the session variable to the actual ID before executing (the example is intentionally commented).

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

Use one approved capture per run and scope to the immutable candidate; retries require a serialized idempotency policy or distinct audit attempt. This example records evidence for one rule only. Customer identifiers remain sensitive and require restricted access, appropriate masking and retention. If operationally necessary, store an access-controlled source record/version reference for replay. Quarantine is not equivalent to removing a row from a production dataset: approved actions include WARN, BLOCK_BATCH, BLOCK_PUBLISH or controlled correction/replay. The worked project blocks publication on any of the nine failures and never deletes production data automatically.

## 88.20 Create a Simple Validation Procedure

### Fixed nine-rule validation engine

The procedure implements reviewed rules explicitly rather than executing rule-config strings as SQL. All checks evaluate in a single INSERT ... SELECT statement, using a consistent statement snapshot of the frozen candidate, source and reference tables. It commits results and the terminal run state together. Invoke with no outer transaction and only under an exclusive candidate validation/publication workflow.

```sql
CREATE PROCEDURE DQ.RUN_CUSTOMER_VALIDATION(P_CANDIDATE_ID VARCHAR)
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
    V_APPROVED NUMBER DEFAULT 0;
    E_CANDIDATE EXCEPTION (-20002, 'Missing candidate identity');
    V_ERROR_CODE NUMBER;
    V_TX_OPEN BOOLEAN DEFAULT FALSE;
    E_COVERAGE EXCEPTION (-20001, 'Incomplete DQ rule coverage');
BEGIN
    IF (P_CANDIDATE_ID IS NULL OR TRIM(P_CANDIDATE_ID) = '') THEN
        RAISE E_CANDIDATE;
    END IF;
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

    SELECT COUNT(*), COALESCE(COUNT_IF(STATUS <> 'PASS' OR STATUS IS NULL), 0),
           COUNT(DISTINCT CASE WHEN RULE_NAME IN (
               'customer_id_not_null',
               'customer_id_unique',
               'email_not_null',
               'valid_status',
               'credit_limit_non_negative',
               'valid_country',
               'credit_source_contract',
               'customer_freshness',
               'customer_reconciliation'
           ) THEN RULE_NAME END)
      INTO :V_TOTAL, :V_FAILED, :V_APPROVED
    FROM DQ.VALIDATION_RESULTS
    WHERE RUN_ID = :V_RUN_ID;

    IF (V_TOTAL <> 9 OR V_APPROVED <> 9) THEN
        RAISE E_COVERAGE;
    END IF;

    INSERT INTO DQ.VALIDATION_RUNS (
        RUN_ID, CANDIDATE_ID, RULESET_VERSION, PIPELINE_NAME, STARTED_AT, COMPLETED_AT, STATUS,
        TOTAL_CHECKS, PASSED_CHECKS, FAILED_CHECKS
    ) VALUES (
        :V_RUN_ID, :P_CANDIDATE_ID, 'v1', 'CUSTOMER_PIPELINE', :V_STARTED_AT, CURRENT_TIMESTAMP(),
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
            RUN_ID, CANDIDATE_ID, RULESET_VERSION, PIPELINE_NAME, STARTED_AT, COMPLETED_AT, STATUS, ERROR_MESSAGE
        ) VALUES (
            :V_RUN_ID, :P_CANDIDATE_ID, 'v1', 'CUSTOMER_PIPELINE', :V_STARTED_AT, CURRENT_TIMESTAMP(),
            'ERROR', 'DQ execution error; SQLCODE=' || TO_VARCHAR(:V_ERROR_CODE)
        );
        COMMIT;
        RAISE;
END;
$$;
```

### Evaluate the first frozen candidate

Create the country reference in section 88.13 first. Verify that the session has no outer transaction. Call the procedure once and save its returned UUID.

```sql
CALL DQ.RUN_CUSTOMER_VALIDATION('lab-initial');
```

Substitute that exact UUID for the placeholder below. The session variable is also used in sections 88.19 and 88.23. A missing run is an unresolved outcome.

```sql
SET DQ_RUN_ID = '<returned-uuid>';
SET DQ_CANDIDATE_ID = 'lab-initial';

SELECT run_id, candidate_id, ruleset_version, status,
       total_checks, passed_checks, failed_checks
FROM DQ.VALIDATION_RUNS
WHERE run_id = $DQ_RUN_ID;

SELECT rule_name, status, actual_value, failed_row_count
FROM DQ.VALIDATION_RESULTS
WHERE run_id = $DQ_RUN_ID
ORDER BY rule_name;
```

A prompt run yields nine results, five PASS and four FAIL. The failing checks are email, country, status and credit limit. The run is FAILED even though the procedure returned normally. After 30 minutes freshness can also fail. Count rules and affected customers separately because violations can overlap.

Missing, duplicate or unapproved rule names raise a coverage exception. The handler rolls back partial results and attempts to record ERROR in a separate transaction before raising the original error. If a connection drops, inspect query history and durable audit records before retrying. Do not infer success from an empty failure list. The rule catalog documents intent and cannot dynamically change this procedure.

## 88.21 Integrate validation with CDC

Chapter 87 commits the stream offset and target changes together. To block invalid changes in that design, run the mandatory checks inside its transaction and raise an error before commit. Record sanitized failure evidence after rollback. A separate procedure that commits its own transaction cannot provide that guarantee.

This chapter uses the alternative of a durable unpublished candidate. Consumers retain the last approved version while the orchestrator checks the candidate. If the stream has already advanced, preserve the candidate and its source boundary so the failed version can be repaired or replayed. Keep DDL outside the promotion transaction.

## 88.22 Validate changed keys

For a large CDC dataset, retain the exact key set for each batch, including deleted keys. Compare the expected final state with the candidate and include unchanged target rows when checking uniqueness. A time filter on LOAD_TS can miss updates, deletes and late delivery.

Try this self-contained fixture. Customer 1001 should exist once, customer 1002 should be absent after deletion, and customer 1003 should exist once.

```sql
WITH changes AS (
    SELECT 1001 AS customer_id, 1 AS expected_rows
    UNION ALL SELECT 1002, 0
    UNION ALL SELECT 1003, 1
), candidate AS (
    SELECT 1001 AS customer_id
    UNION ALL SELECT 1001
    UNION ALL SELECT 1002
)
SELECT c.customer_id, c.expected_rows, COUNT(t.customer_id) AS actual_rows
FROM changes c
LEFT JOIN candidate t ON t.customer_id = c.customer_id
GROUP BY c.customer_id, c.expected_rows
HAVING COUNT(t.customer_id) <> c.expected_rows
ORDER BY c.customer_id;
```

Expect three exceptions. The first key appears twice, the deleted key remains and the last key is missing. Extend the check to compare the payload for each surviving key. Schedule broader reconciliation to detect unrelated drift.

## 88.23 Verify the exact validation attempt

Set DQ_RUN_ID to the UUID returned by the specific call and DQ_CANDIDATE_ID to the revision independently recorded by the orchestrator. Use the same session as the SET statements in section 88.20. The following query returns one decision even when the audit or result rows are absent.

```sql
WITH attempts AS (
    SELECT COUNT(*) AS run_rows,
           COUNT(CASE WHEN candidate_id = $DQ_CANDIDATE_ID
                       AND pipeline_name = 'CUSTOMER_PIPELINE'
                       AND ruleset_version = 'v1'
                       AND completed_at IS NOT NULL
                       AND status = 'PASSED' AND total_checks = 9
                       AND passed_checks = 9 AND failed_checks = 0
                      THEN 1 END) AS valid_runs
    FROM DQ.VALIDATION_RUNS
    WHERE run_id = $DQ_RUN_ID
), evidence AS (
    SELECT COUNT(*) AS result_rows,
           COUNT(DISTINCT CASE WHEN status = 'PASS' AND rule_name IN (
               'customer_id_not_null',
               'customer_id_unique',
               'email_not_null',
               'valid_status',
               'credit_limit_non_negative',
               'valid_country',
               'credit_source_contract',
               'customer_freshness',
               'customer_reconciliation'
           ) THEN rule_name END) AS approved_passes
    FROM DQ.VALIDATION_RESULTS
    WHERE run_id = $DQ_RUN_ID
)
SELECT run_rows, valid_runs, result_rows, approved_passes,
       CASE WHEN run_rows = 1 AND valid_runs = 1
                  AND result_rows = 9 AND approved_passes = 9
            THEN 'CHECK SCHEMA AND RELEASE CONDITIONS'
            ELSE 'BLOCK' END AS next_action
FROM attempts CROSS JOIN evidence;
```

Nine rows alone could include a repeated rule and omit another. Checking distinct approved passes also rejects an unknown rule or a NULL status. A duplicate run header blocks the decision. Stop on query errors or missing variables. A favorable result still requires the same frozen snapshot, an unexpired evaluation, reference integrity, schema compatibility and release authorization. Never use the most recent global run to approve a candidate.

## 88.24 Verify the candidate schema and reference keys

This separate check compares all seven candidate columns by name, position, type and nullability. It also checks numeric precision and scale. The training table permits NULLs so defects can be injected and measured. The data rules still require valid values.

```sql
WITH expected AS (
    SELECT 1 AS pos, 'CUSTOMER_ID' AS col, 'NUMBER' AS kind, 38 AS digits, 0 AS decimals
    UNION ALL SELECT 2, 'EMAIL', 'TEXT', NULL, NULL
    UNION ALL SELECT 3, 'COUNTRY_CODE', 'TEXT', NULL, NULL
    UNION ALL SELECT 4, 'STATUS', 'TEXT', NULL, NULL
    UNION ALL SELECT 5, 'CREDIT_LIMIT', 'NUMBER', 12, 2
    UNION ALL SELECT 6, 'UPDATED_AT', 'TIMESTAMP_LTZ', NULL, NULL
    UNION ALL SELECT 7, 'LOAD_TS', 'TIMESTAMP_LTZ', NULL, NULL
), actual AS (
    SELECT column_name, ordinal_position, is_nullable,
           CASE WHEN data_type = 'VARCHAR' THEN 'TEXT' ELSE data_type END AS kind,
           numeric_precision, numeric_scale
    FROM CH88_LAB.INFORMATION_SCHEMA.COLUMNS
    WHERE table_schema = 'CURATED' AND table_name = 'CUSTOMERS'
)
SELECT COALESCE(e.col, a.column_name) AS checked_column,
       e.kind AS expected_type, a.kind AS observed_type
FROM expected e FULL OUTER JOIN actual a ON e.col = a.column_name
WHERE e.col IS NULL OR a.column_name IS NULL
   OR e.pos IS DISTINCT FROM a.ordinal_position
   OR e.kind IS DISTINCT FROM a.kind
   OR a.is_nullable IS DISTINCT FROM 'YES'
   OR (e.kind = 'NUMBER' AND
       (e.digits IS DISTINCT FROM a.numeric_precision
        OR e.decimals IS DISTINCT FROM a.numeric_scale))
ORDER BY 1;
```

Expect zero differences. A missing metadata grant can make every column appear absent. Verify visibility before diagnosing drift. Add default, string length and timestamp precision checks if required by the deployed contract.

```sql
SELECT COUNT(*) AS reference_rows,
       COUNT(DISTINCT country_code) AS distinct_codes,
       COUNT(CASE WHEN country_code IN ('US','CA','GB','AU') THEN 1 END) AS approved_rows
FROM CURATED.COUNTRY_REFERENCE;
```

Require 4, 4 and 4 for this fixture. This detects duplicate, unexpected and missing codes even if the candidate has no customers in the affected country.

## 88.25 Data Quality Dashboard Queries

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

### Row violations by rule and hour

```sql
SELECT
    DATE_TRUNC('hour', CHECKED_AT) AS HOUR_START, RULE_NAME,
    SUM(FAILED_ROW_COUNT) AS ROW_VIOLATIONS
FROM DQ.VALIDATION_RESULTS
WHERE CHECKED_AT >= DATEADD('day', -7, CURRENT_TIMESTAMP())
GROUP BY 1, 2
ORDER BY 1, 2;
```

A rule failure percentage counts rule executions, not bad-row percentage. Summing failed row counts across rules double-counts customers with multiple violations; dataset-level metrics with NULL counts are excluded. Monitor ERROR runs, absent runs and incomplete rule coverage from VALIDATION_RUNS, not just FAIL rows. In production alert on failure of the gate itself.

## 88.26 Suggested Alert Conditions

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

## 88.27 Inject a duplicate

Recheck the database and role before any mutation. Run sections 88.27–88.29 once each in the isolated sandbox. Save each call’s UUID and repeat section 88.23 with the matching label.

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

Failure injection modifies only the dedicated lab candidate. Use the call below and verify the uniqueness rule fails and publication is blocked. Keep this result for history; restore by the controlled rebuild in Section 88.31 before any clean baseline test. Do not use broad DELETE to remove duplicates in production.

```sql
CALL DQ.RUN_CUSTOMER_VALIDATION('lab-duplicate');
```

## 88.28 Inject a Freshness Failure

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

Use the call below and expect the freshness rule to fail (and reconciliation may fail because source timestamps are unchanged). This mutation must never be performed on a shared/production dataset.

```sql
CALL DQ.RUN_CUSTOMER_VALIDATION('lab-stale');
```

## 88.29 Inject a Source/Target Mismatch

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

The call below must report a failed reconciliation rule. These three injections can be cumulative and may yield multiple failed rules. Keep evidence and rebuild the lab candidate to reset it.

```sql
CALL DQ.RUN_CUSTOMER_VALIDATION('lab-missing');
```

## 88.30 Respond to a failed check

1. Hold publication and retain the last approved consumer version.
2. Locate the exact run, candidate, source boundary and rule revision. Separate a measured defect from a procedure error.
3. Reproduce the discrepancy using restricted evidence. Follow the trace from ingestion through transformation and reference data.
4. Ask the responsible owner to correct the input or code. Preserve the failed result and record the remediation.
5. Rebuild the affected scope as a new version. Repeat validation, reconciliation, schema and reference checks.
6. Confirm evidence and approval before resuming delivery. Verify consumer freshness after publication.

## 88.31 Recover the synthetic candidate

Run only against the disposable lab with the original seven-row source from section 88.4. First confirm events 1–7 are present once each and no correction IDs already exist. Hold exclusive access. The following transaction stages the corrections and rebuilds the unpublished candidate together. Execute one statement at a time and roll back immediately on error.

```sql
BEGIN TRANSACTION;

INSERT INTO RAW.CUSTOMER_EVENTS
    (EVENT_ID, CUSTOMER_ID, EMAIL, COUNTRY_CODE, STATUS, CREDIT_LIMIT, UPDATED_AT)
VALUES
    (8,1003,'customer3@example.com','CA','ACTIVE',4000,CURRENT_TIMESTAMP()),
    (9,1004,'customer4@example.com','US','ACTIVE',3000,CURRENT_TIMESTAMP()),
    (10,1005,'customer5@example.com','US','ACTIVE',1500,CURRENT_TIMESTAMP()),
    (11,1006,'customer6@example.com','US','ACTIVE',500,CURRENT_TIMESTAMP());

DELETE FROM CURATED.CUSTOMERS;

INSERT INTO CURATED.CUSTOMERS
    (CUSTOMER_ID, EMAIL, COUNTRY_CODE, STATUS, CREDIT_LIMIT, UPDATED_AT)
SELECT CUSTOMER_ID, EMAIL, COUNTRY_CODE, STATUS, CREDIT_LIMIT, UPDATED_AT
FROM RAW.CUSTOMER_EVENTS
QUALIFY ROW_NUMBER() OVER (
    PARTITION BY CUSTOMER_ID ORDER BY UPDATED_AT DESC NULLS LAST, EVENT_ID DESC NULLS LAST
) = 1;

SELECT COUNT(*) AS events_seen, COUNT(DISTINCT event_id) AS unique_events
FROM RAW.CUSTOMER_EVENTS;
SELECT COUNT(*) AS candidate_rows, COUNT(DISTINCT customer_id) AS unique_customers,
       SUM(credit_limit) AS total_limit
FROM CURATED.CUSTOMERS;
```

Expect 11 events with 11 unique IDs, six customers with six unique keys and a total of 16,700. The negative limit changed from −500 to 500. Run the two missing-key checks in section 88.16 in this session. Require zero rows from each. If any statement or check fails, issue `ROLLBACK;`. Only if every check succeeds, issue `COMMIT;` to preserve the unpublished lab candidate. Verify the transaction ended before calling the procedure. Resolve any unknown commit outcome before retrying.

```sql
CALL DQ.RUN_CUSTOMER_VALIDATION('lab-recovered');

-- Substitute the UUID returned by the preceding call.
SET DQ_RUN_ID = '<recovery-run-uuid>';
SET DQ_CANDIDATE_ID = 'lab-recovered';
```

Repeat sections 88.23 and 88.24. Expect nine distinct passes, zero failures and PASSED when run within the freshness window. The original failure remains in history. These correction values are synthetic. Production repairs require source-owner agreement and a controlled rebuild of the affected scope.

## 88.32 Avoid Full-Table Validation for Every CDC Batch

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

## 88.33 Separate Pipeline Success from Data Success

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

## 88.34 Preserve Validation History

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

## 88.35 Avoid Logging Sensitive Data Unnecessarily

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

## 88.36 Make Rules Observable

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

## 88.37 Validation Suddenly Starts Failing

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

## 88.38 Source Count and Target Count Differ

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

## 88.39 Validation Query Is Too Expensive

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

## 88.40 False Positive Quality Failure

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

## 88.41 Acceptance Checklist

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

## 88.42 End-to-end acceptance test

Run the steps in order with a single writer. Keep each candidate frozen during its checks. After each change call the procedure with the new label and retain its UUID. Record expected and observed outcomes separately.

| Candidate | Action | Required observation |
| --- | --- | --- |
| lab-initial | Load seven events and evaluate promptly | Six customers, 15,700 total, four failing rules and BLOCK |
| lab-duplicate | Repeat key 1001 | One excess row and a failed uniqueness check |
| lab-stale | Age the candidate timestamps | Freshness and reconciliation fail |
| lab-missing | Remove key 1003 | Missing-key check returns 1003 and release remains blocked |
| lab-recovered | Append four corrections and rebuild | Eleven events, six customers, 16,700 total and nine passing rules |
| Different revision | Pair the recovery UUID with a different expected candidate ID | Section 88.23 returns BLOCK |

The injections are cumulative. Removing the row with a missing email can make that one rule pass while reconciliation still fails. Confirm alert delivery and access isolation independently. Keep the lab unpublished and remove only verified lab-owned resources after collecting evidence and confirming no active work.

## 88.43 Production design summary

| Outcome | Action |
| --- | --- |
| A rule fails | Hold delivery, preserve evidence and route the issue to its owner |
| Execution fails or evidence is incomplete | Keep the prior approved version and reconcile the attempt |
| All nine rules pass | Verify the candidate, reference snapshot, schema, freshness deadline and approvals |
| Any input changes after evaluation | Invalidate the decision and run again under the new revision |

The framework records evidence. Publication requires a separate controlled operation that exposes only the reviewed version.

## 88.44 What You Built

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

Live Snowflake execution, alert delivery and actual publication remain unverified. This framework can be extended for application-specific tables and integrated with Chapter 87 only after the appropriate atomic commit or immutable candidate publication design is implemented and tested.

## Official references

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
- [Column metadata](https://docs.snowflake.com/en/sql-reference/info-schema/columns)
- [QUALIFY](https://docs.snowflake.com/en/sql-reference/constructs/qualify)

## Chapter navigation

[Previous — CDC and incremental pipeline](87-snowflake-cdc-incremental-pipeline-project.md) · [Next — Pipeline observability and monitoring](89-snowflake-pipeline-observability-monitoring-project.md)

The next project builds operational observability around Snowflake pipelines, including task execution, stream state, query history, load failures, pipeline SLAs, data freshness, warehouse behavior, failure diagnostics, and operational dashboards.
