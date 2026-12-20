# 07 — Snowflake Data Types & Semi-Structured Data

**Status:** Canonical  
**Part:** 2 — Data Objects & SQL  
**Goal:** Understand scalar and semi-structured data types, conversions, VARIANT, JSON, ARRAY, OBJECT, FLATTEN, and production modeling.

## Learning objectives and prerequisites

After completing this chapter, you should be able to choose numeric, string, date/time, and semi-structured types based on business meaning; parse and validate JSON safely; distinguish SQL NULL from JSON null; extract typed attributes from VARIANT; and use LATERAL FLATTEN without accidentally multiplying rows.

**Prerequisites:** Chapters 01–06, basic SQL, an isolated non-production Snowflake account, a lab-owned database/schema, a role with CREATE TABLE and INSERT privileges, and an available warehouse. Lab queries use synthetic data. **Live execution is deferred; SQL has been reviewed statically.**

**Implementation sequence:** Check session and object ownership → create typed and VARIANT tables → insert synthetic records → inspect TYPEOF and extracted attributes → FLATTEN arrays → validate row counts and malformed data → clean up only lab-created objects.

## 1. Why data types matter
Data types affect validation, query behavior, comparisons, arithmetic, storage, transformations, and application compatibility.

```sql
CREATE TABLE CLAIM (
    CLAIM_ID NUMBER,
    MEMBER_ID VARCHAR,
    SERVICE_DATE DATE,
    CLAIM_AMOUNT NUMBER(12,2),
    IS_ACTIVE BOOLEAN,
    CREATED_AT TIMESTAMP_NTZ
);
```

## 2. Major type families
Snowflake supports numeric, string/binary, Boolean, date/time, semi-structured (VARIANT/OBJECT/ARRAY), geospatial, and vector types.

## 3. Numeric types
Common declarations include NUMBER, DECIMAL, NUMERIC, INTEGER, INT, BIGINT, SMALLINT, FLOAT, DOUBLE, and REAL. NUMBER/DECIMAL/NUMERIC are fixed-point synonyms; integer-style types map to NUMBER with scale 0.

```sql
CREATE TABLE PAYMENT (
    PAYMENT_ID NUMBER,
    AMOUNT NUMBER(12,2),
    TAX NUMBER(12,2)
);
```

## 4. Precision and scale

**Why:** Fixed-point precision and scale are a data contract. A value exceeding the declared precision can fail to load, and scale can cause rounding; test realistic extremes before selecting a financial column type.

`NUMBER(12,2)` has precision 12 and scale 2. Exact fixed-point numbers are generally appropriate for financial amounts.

## 5. Floating point
FLOAT/DOUBLE/REAL are approximate numeric types. Use them when approximation is acceptable; do not treat floating-point values as exact financial decimals.

## 6. Character types
Common declarations include VARCHAR, CHAR, CHARACTER, STRING, and TEXT.

```sql
CREATE TABLE CUSTOMER (
    CUSTOMER_ID NUMBER,
    FIRST_NAME VARCHAR,
    LAST_NAME VARCHAR,
    EMAIL VARCHAR
);
```

## 7. Boolean
```sql
CREATE TABLE CUSTOMER_STATUS (
    CUSTOMER_ID NUMBER,
    IS_ACTIVE BOOLEAN
);

INSERT INTO CUSTOMER_STATUS VALUES (1, TRUE), (2, FALSE);

SELECT * FROM CUSTOMER_STATUS WHERE IS_ACTIVE = TRUE;
```

## 8. Date and time
Important types include DATE, TIME, TIMESTAMP_NTZ, TIMESTAMP_LTZ, and TIMESTAMP_TZ.

## 9. DATE
Use DATE when only a calendar date matters.

```sql
CREATE TABLE CLAIM_DATE (
    CLAIM_ID NUMBER,
    SERVICE_DATE DATE
);
```

## 10. TIME
Use TIME for a time of day without a date.

```sql
CREATE TABLE BUSINESS_HOURS (
    LOCATION_ID NUMBER,
    OPEN_TIME TIME,
    CLOSE_TIME TIME
);
```

## 11. TIMESTAMP_NTZ
TIMESTAMP_NTZ represents a timestamp without time-zone semantics. Use it when the value is intentionally a wall-clock timestamp without conversion semantics.

## 12. TIMESTAMP_LTZ
TIMESTAMP_LTZ represents an instant and displays it using the session time zone.

```sql
SHOW PARAMETERS LIKE 'TIMEZONE';
```

## 13. TIMESTAMP_TZ
TIMESTAMP_TZ retains offset information associated with the value. Timestamp selection should be part of the application/data contract.

## 14. Timestamp production rule

**Implementation caution:** `TIMESTAMP_TZ` stores an offset, not the original named time zone; an offset alone cannot reproduce future daylight-saving rules. `TIMESTAMP_NTZ` has no timezone conversion semantics. Define source-zone, UTC normalization, and display requirements explicitly.

Before choosing a timestamp type, decide whether it represents a real instant, whether timezone conversion matters, whether display should follow session timezone, whether an offset must be retained, or whether it is only a local wall-clock value.

## 15. Type conversion
```sql
SELECT CAST('123' AS NUMBER);
SELECT '123'::NUMBER;
SELECT '2026-10-04'::DATE;
SELECT '125.50'::NUMBER(10,2);
SELECT 'TRUE'::BOOLEAN;
```

## 16. TRY conversion functions
Defensive conversion functions return SQL NULL rather than raising conversion errors on malformed values. **However, an invalid non-NULL source and an actual NULL can both produce NULL output**; preserve the raw input and separately count rejected non-NULL records.

```sql
SELECT TRY_TO_NUMBER('ABC');
SELECT TRY_TO_DATE('not-a-date');
```

## 17. Data-quality pattern
```sql
SELECT
    RAW_AMOUNT,
    TRY_TO_NUMBER(RAW_AMOUNT, 18, 2) AS PARSED_AMOUNT
FROM STAGING_PAYMENTS;

SELECT *
FROM STAGING_PAYMENTS
WHERE RAW_AMOUNT IS NOT NULL
  AND TRY_TO_NUMBER(RAW_AMOUNT, 18, 2) IS NULL;
```

## 18. Semi-structured data
Snowflake provides VARIANT, OBJECT, and ARRAY for JSON, API payloads, event messages, nested records, and changing schemas.

## 19. VARIANT
```sql
CREATE TABLE API_EVENTS (
    EVENT_ID NUMBER,
    PAYLOAD VARIANT
);

INSERT INTO API_EVENTS
SELECT 1, PARSE_JSON(
'{"patient_id":1001,"status":"ACTIVE","address":{"city":"Charlotte","state":"NC"}}'
);
```

## 20. PARSE_JSON
PARSE_JSON converts a valid JSON-formatted string to a semi-structured value.

```sql
SELECT PARSE_JSON('{"name":"Alice","department":"Engineering"}');
```

## 21. TRY_PARSE_JSON
Use TRY_PARSE_JSON to validate potentially malformed JSON without failing the validation query.

```sql
SELECT TRY_PARSE_JSON('{"name":"Alice"');
```

Invalid input returns NULL.

## 22. Practical mixed-type problem

**External dataset example (not part of the lab):** The `DAP.L2.EMPI` examples in this section and the JSON validation section below assume an existing application dataset and appropriate read privileges. They are illustrative production-diagnostics queries, not self-contained lab steps. Skip them if the database is unavailable; use the `API_EVENTS` and `PATIENT_EVENT` examples for the runnable exercises.
A semi-structured column can contain different runtime types. Inspect them rather than assuming consistency.

```sql
SELECT
    TYPEOF(VERATO_MULTIPLE_ADDRESSES),
    COUNT(*)
FROM DAP.L2.EMPI
GROUP BY 1;
```

A result containing both ARRAY and VARCHAR indicates an inconsistent data contract.

## 23. TYPEOF
```sql
SELECT TYPEOF(PAYLOAD) FROM API_EVENTS;
SELECT TYPEOF(PAYLOAD:address) FROM API_EVENTS;
```

TYPEOF is invaluable when troubleshooting VARIANT content.

## 24. Validate JSON strings
```sql
SELECT
    VERATO_MULTIPLE_ADDRESSES,
    TRY_PARSE_JSON(VERATO_MULTIPLE_ADDRESSES::VARCHAR)
FROM DAP.L2.EMPI
WHERE TYPEOF(VERATO_MULTIPLE_ADDRESSES) = 'VARCHAR';

SELECT *
FROM DAP.L2.EMPI
WHERE TYPEOF(VERATO_MULTIPLE_ADDRESSES) = 'VARCHAR'
  AND TRY_PARSE_JSON(VERATO_MULTIPLE_ADDRESSES::VARCHAR) IS NULL;
```

## 25. Query JSON attributes
```sql
SELECT
    PAYLOAD:patient_id,
    PAYLOAD:name,
    PAYLOAD:status
FROM API_EVENTS;
```

## 26. Cast extracted values
```sql
SELECT
    PAYLOAD:patient_id::NUMBER AS PATIENT_ID,
    PAYLOAD:name::VARCHAR AS NAME,
    PAYLOAD:status::VARCHAR AS STATUS
FROM API_EVENTS;
```

## 27. Nested JSON
```sql
SELECT
    PAYLOAD:patient_id::NUMBER AS PATIENT_ID,
    PAYLOAD:address.city::VARCHAR AS CITY,
    PAYLOAD:address.state::VARCHAR AS STATE,
    PAYLOAD:address.zip::VARCHAR AS ZIP
FROM API_EVENTS;
```

## 28. ARRAY
```sql
SELECT ARRAY_CONSTRUCT('Charlotte','Atlanta','New York');

CREATE TABLE CUSTOMER_CONTACT (
    CUSTOMER_ID NUMBER,
    PHONE_NUMBERS ARRAY
);
```

## 29. Array elements
Array positions are zero-based.

```sql
SELECT PHONE_NUMBERS[0]::VARCHAR AS PRIMARY_PHONE
FROM CUSTOMER_CONTACT;
```

## 30. OBJECT
```sql
SELECT OBJECT_CONSTRUCT(
    'city','Charlotte',
    'state','NC',
    'zip','28202'
);
```

## 31. FLATTEN

**Why:** `FLATTEN` is a table function that expands array/object elements into rows. A lateral join preserves access to columns from the parent row. An inner lateral flatten produces no output row for an empty/missing array by default; use `OUTER => TRUE` if retaining the parent is required, and interpret NULL expansion rows carefully.

**Standalone example note:** `PATIENT_EVENTS` below is a conceptual upstream table. The runnable lab creates `PATIENT_EVENT` (singular) in Section 44; use the Section 46 query for executable SQL in this repository.

```sql
SELECT
    PAYLOAD:patient_id::NUMBER AS PATIENT_ID,
    A.VALUE:city::VARCHAR AS CITY,
    A.VALUE:state::VARCHAR AS STATE
FROM PATIENT_EVENTS,
LATERAL FLATTEN(INPUT => PAYLOAD:addresses) A;
```

FLATTEN bridges nested arrays and relational rows.

## 32. FLATTEN behavior
One parent row with three array elements can become three relational rows while preserving parent context.

## 33. FLATTEN metadata
FLATTEN exposes SEQ, KEY, PATH, INDEX, VALUE, and THIS.

```sql
SELECT F.INDEX, F.VALUE, TYPEOF(F.VALUE)
FROM PATIENT_EVENTS,
LATERAL FLATTEN(INPUT => PAYLOAD:addresses) F;
```

## 34. Semi-structured modeling
A common production pattern is RAW VARIANT → STAGING validation/normalization → CURATED strongly typed columns. Flexible ingestion should not eliminate downstream contracts.

## 35. Good VARIANT use cases
Raw API payloads, Kafka events, changing source JSON, sparse attributes, nested structures, audit payloads, and landing zones are common candidates.

## 36. When relational columns are better
Frequently filtered or joined business fields such as PATIENT_ID, CLAIM_ID, SERVICE_DATE, STATUS, and CUSTOMER_ID often benefit from explicit typed columns.

## 37. Avoid inconsistent representation
A column containing ARRAY, VARCHAR-encoded JSON, OBJECT, and NULL may be technically legal in VARIANT but expensive for consumers to reason about. Define an expected contract.

## 38. Normalize mixed JSON types

**Caution:** This illustration returns an ARRAY for existing array values, but `TRY_PARSE_JSON` can return an OBJECT, scalar, or ARRAY. Production normalization must **validate that the parsed result is an ARRAY** before publishing it as an array contract; reject or quarantine other types.

```sql
SELECT
    CASE
        WHEN TYPEOF(ADDRESS_DATA) = 'ARRAY' THEN ADDRESS_DATA
        WHEN TYPEOF(ADDRESS_DATA) = 'VARCHAR'
            THEN TRY_PARSE_JSON(ADDRESS_DATA::VARCHAR)
        ELSE NULL
    END AS NORMALIZED_ADDRESS
FROM SOURCE_TABLE;
```

Then validate TYPEOF on the normalized result.

## 39. SQL NULL vs JSON null

**Concept:** A missing path typically produces SQL NULL, whereas a JSON `null` stored in VARIANT is a distinct value. Use `IS_NULL_VALUE` to test JSON null and `IS NULL` for SQL NULL. Consumers must define whether missing, JSON null, and malformed inputs are equivalent.

Do not assume all visually null values have identical semantics. Inspect the value and TYPEOF when debugging semi-structured data.

## 40. Schema-on-read still needs governance
Flexible ingestion still needs a data contract, validation, normalization, and a curated schema.

## 41. Type troubleshooting
For conversion errors, identify actual source values, expected types, and where conversion occurs. Use TRY_TO_* to isolate invalid rows.

## 42. Semi-structured troubleshooting
Check valid JSON, TYPEOF, string vs VARIANT, OBJECT vs ARRAY, path existence, FLATTEN target, and cross-row type consistency.

## 43. Hands-on structured lab

**Preflight — read-only checks (run after the schema exists):**

```sql
SELECT CURRENT_ACCOUNT_NAME(), CURRENT_ROLE(), CURRENT_DATABASE(), CURRENT_SCHEMA();
SHOW TABLES IN SCHEMA SNOWFLAKE_TUTORIAL.DATA_TYPES;
```

Stop if `CLAIM` or `PATIENT_EVENT` already exists and is not exclusively owned by this exercise. Avoid `CREATE OR REPLACE` against existing tables. The DDL below is for first-time setup only.


**Prerequisites:** Run in a dedicated lab account with a role authorized to create objects. Confirm that `SNOWFLAKE_TUTORIAL.DATA_TYPES` is a lab-owned schema and does not already contain `CLAIM` or `PATIENT_EVENT`. These exercises use synthetic data and do not require the external `DAP.L2.EMPI` dataset discussed earlier.

```sql
CREATE DATABASE IF NOT EXISTS SNOWFLAKE_TUTORIAL;
CREATE SCHEMA IF NOT EXISTS SNOWFLAKE_TUTORIAL.DATA_TYPES;
USE DATABASE SNOWFLAKE_TUTORIAL;
USE SCHEMA DATA_TYPES;

CREATE TABLE CLAIM (
    CLAIM_ID NUMBER,
    MEMBER_ID VARCHAR,
    SERVICE_DATE DATE,
    CLAIM_AMOUNT NUMBER(12,2),
    IS_ACTIVE BOOLEAN,
    CREATED_AT TIMESTAMP_NTZ
);

INSERT INTO CLAIM
VALUES (1001,'M100','2026-10-04',125.75,TRUE,CURRENT_TIMESTAMP());

SELECT * FROM CLAIM;
```

## 44. JSON lab
```sql
CREATE TABLE PATIENT_EVENT (
    EVENT_ID NUMBER,
    PAYLOAD VARIANT
);

INSERT INTO PATIENT_EVENT
SELECT 1, PARSE_JSON(
'{"patient_id":1001,"name":"Alice","addresses":[{"city":"Charlotte","state":"NC"},{"city":"Atlanta","state":"GA"}]}'
);

SELECT PAYLOAD, TYPEOF(PAYLOAD) FROM PATIENT_EVENT;
```

## 45. Extract fields
```sql
SELECT
    PAYLOAD:patient_id::NUMBER AS PATIENT_ID,
    PAYLOAD:name::VARCHAR AS PATIENT_NAME,
    PAYLOAD:addresses,
    TYPEOF(PAYLOAD:addresses)
FROM PATIENT_EVENT;
```

## 46. Flatten addresses
```sql
SELECT
    PAYLOAD:patient_id::NUMBER AS PATIENT_ID,
    F.INDEX AS ADDRESS_INDEX,
    F.VALUE:city::VARCHAR AS CITY,
    F.VALUE:state::VARCHAR AS STATE
FROM PATIENT_EVENT,
LATERAL FLATTEN(INPUT => PAYLOAD:addresses) F
ORDER BY ADDRESS_INDEX;
```

## 47. Invalid JSON lab
```sql
SELECT TRY_PARSE_JSON('{"patient_id":1001');
SELECT TRY_PARSE_JSON('{"patient_id":1001}');
```

## 48. Production validation
```sql
SELECT TYPEOF(PAYLOAD) AS VALUE_TYPE, COUNT(*) AS ROW_COUNT
FROM PATIENT_EVENT
GROUP BY 1;

SELECT TYPEOF(PAYLOAD:addresses) AS ADDRESS_TYPE, COUNT(*) AS ROW_COUNT
FROM PATIENT_EVENT
GROUP BY 1;
```

**Expected results:** The `CLAIM` query returns one claim for member M100. The JSON payload reports `OBJECT`; extracting fields returns patient 1001 and Alice. `FLATTEN` returns two addresses (Charlotte and Atlanta). The malformed JSON example returns SQL `NULL`, while the valid JSON example returns a `VARIANT` object. The production validation queries report one row with an object payload and an array-valued addresses field.

## 49. Cleanup

**Guardrail:** These DROP statements are destructive and are **optional**. Run them only in an isolated lab after confirming both tables were created by this chapter, are not shared, and have no downstream dependencies.


Only drop the two synthetic tables after verifying that this chapter created them. Preserve the database and schema for other chapters.

```sql
DROP TABLE IF EXISTS SNOWFLAKE_TUTORIAL.DATA_TYPES.CLAIM;
DROP TABLE IF EXISTS SNOWFLAKE_TUTORIAL.DATA_TYPES.PATIENT_EVENT;
```

## Practical explanation: validating semi-structured records

A `VARIANT` field can contain an array in one row and a string in another. Use `TYPEOF` to inspect the runtime representation before applying `FLATTEN`. `PARSE_JSON` requires valid JSON; `TRY_PARSE_JSON` returns SQL `NULL` when parsing fails, which should be counted and investigated rather than ignored.

**Expected behavior:** `FLATTEN` can produce multiple rows for each input record and therefore change join cardinality. SQL `NULL`, JSON null, and absent fields require careful handling. **Production practice:** use typed columns for stable business attributes, validate ingestion contracts, and keep explicit data-quality checks for evolving JSON payloads.

## Worked validation: JSON contracts and array cardinality

After Sections 43–46, use read-only queries to check the result rather than relying only on a successful INSERT:

```sql
SELECT COUNT(*) AS CLAIM_ROWS,
       COUNT_IF(CLAIM_AMOUNT IS NULL) AS NULL_AMOUNTS
FROM SNOWFLAKE_TUTORIAL.DATA_TYPES.CLAIM;

SELECT
    EVENT_ID,
    TYPEOF(PAYLOAD) AS PAYLOAD_TYPE,
    TYPEOF(PAYLOAD:addresses) AS ADDRESSES_TYPE,
    ARRAY_SIZE(PAYLOAD:addresses) AS ADDRESS_COUNT
FROM SNOWFLAKE_TUTORIAL.DATA_TYPES.PATIENT_EVENT;
```

**Expected:** One claim with a non-NULL amount; one event with `PAYLOAD_TYPE = 'OBJECT'`, `ADDRESSES_TYPE = 'ARRAY'`, and `ADDRESS_COUNT = 2`.

```sql
SELECT
    E.EVENT_ID,
    F.INDEX AS ADDRESS_INDEX,
    F.VALUE:city::VARCHAR AS CITY
FROM SNOWFLAKE_TUTORIAL.DATA_TYPES.PATIENT_EVENT AS E,
LATERAL FLATTEN(INPUT => E.PAYLOAD:addresses) AS F
ORDER BY E.EVENT_ID, F.INDEX;
```

**Expected:** Two rows for the one parent event. In real pipelines, compare input event counts to flattened output counts and account for empty or missing arrays before joining to other datasets.

### Validate malformed JSON without silently losing records

```sql
WITH RAW_INPUT AS (
    SELECT 1 AS ID, '{"status":"ACTIVE"}' AS JSON_TEXT
    UNION ALL
    SELECT 2, '{"status":'
    UNION ALL
    SELECT 3, NULL
)
SELECT
    ID,
    JSON_TEXT,
    TRY_PARSE_JSON(JSON_TEXT) AS PARSED,
    CASE
        WHEN JSON_TEXT IS NULL THEN 'SOURCE_NULL'
        WHEN TRY_PARSE_JSON(JSON_TEXT) IS NULL THEN 'INVALID_JSON'
        ELSE 'VALID_JSON'
    END AS QUALITY_STATUS
FROM RAW_INPUT
ORDER BY ID;
```

**Expected:** `VALID_JSON`, `INVALID_JSON`, and `SOURCE_NULL` in that order. In production, preserve raw data and error counts, route invalid records to a quarantine workflow, and define explicit thresholds for alerting.

### SQL NULL versus JSON null

```sql
SELECT
    PARSE_JSON('{"present":null}'):present AS JSON_NULL_VALUE,
    IS_NULL_VALUE(PARSE_JSON('{"present":null}'):present) AS IS_JSON_NULL,
    PARSE_JSON('{"present":null}'):missing IS NULL AS IS_MISSING_SQL_NULL;
```

**Expected:** `IS_JSON_NULL = TRUE` and `IS_MISSING_SQL_NULL = TRUE`, demonstrating two different conditions.

### Production checklist and troubleshooting

- **Schema contract:** Specify mandatory keys, types, decimal precision, timestamp semantics, and whether nulls are allowed.
- **Data quality:** Count invalid conversions and malformed JSON; do not mistake `TRY_*` NULL output for successful validation.
- **Performance:** Extract frequently filtered or joined attributes into typed curated columns; check Query Profile and FLATTEN row multiplication.
- **Security:** Do not use real patient or customer identifiers in tutorials. Apply classification, masking, and least-privilege controls to sensitive payloads.
- **Operations:** Monitor schema drift, unexpected `TYPEOF` values, malformed payload rates, and consumer compatibility.
- **Troubleshooting:** Check path spelling/case, actual `TYPEOF`, ARRAY versus OBJECT, missing fields, and the session's database/schema context.
- **Change safety:** Version schema changes and validate consumer compatibility before publishing curated contracts.

## Review and execution status

- **Documentation:** Expanded concepts, guided implementation, expected results, and production practices.
- **SQL:** Static review only; no live Snowflake lab execution.
- **Production certification:** Requires account-specific privilege, performance, governance, and data-quality validation.

## 50. Production takeaways
Choose types by business meaning. Use exact numeric types when exact decimal arithmetic is required. Define timestamp semantics deliberately. Use TRY_TO_* for malformed source values, VARIANT for flexible/nested raw ingestion, TYPEOF for troubleshooting, TRY_PARSE_JSON for validation, and FLATTEN for arrays. Do not publish an uncontrolled mixture of ARRAY, OBJECT, and VARCHAR-encoded JSON as a curated contract.

## Technical references

Official Snowflake documentation supporting the type definitions, SQL examples, and implementation considerations:

- Data types and conversion semantics: https://docs.snowflake.com/en/sql-reference/data-types
- Semi-structured data types: https://docs.snowflake.com/en/sql-reference/data-types-semistructured
- PARSE_JSON: https://docs.snowflake.com/en/sql-reference/functions/parse_json
- TRY_PARSE_JSON and invalid-input behavior: https://docs.snowflake.com/en/sql-reference/functions/try_parse_json
- TYPEOF: https://docs.snowflake.com/en/sql-reference/functions/typeof
- FLATTEN and lateral expansion: https://docs.snowflake.com/en/sql-reference/functions/flatten
- IS_NULL_VALUE: https://docs.snowflake.com/en/sql-reference/functions/is_null_value
