# 09 — Sequences, Identity Columns & Generated Values

**Status:** Canonical  
**Part:** 2 — Data Objects & SQL  
**Goal:** Understand sequences, NEXTVAL, identity/autoincrement, generated defaults, gaps, concurrency, UUIDs, and production surrogate-key design.

## Learning objectives and prerequisites

After this chapter, you should be able to distinguish natural/business keys from surrogate keys; create and use sequences, identity columns, defaults, and UUIDs; explain why sequence values can have gaps and are not reliable timestamps; and validate uniqueness and idempotent loading.

**Prerequisites:** Chapters 01–08, basic SQL, a dedicated non-production account, a lab-owned schema, and a role permitted to create tables/sequences and insert rows. Use an appropriately sized warehouse for DML. **Live Snowflake execution is deferred; the SQL examples receive static review only.**

**Implementation path:** Confirm account and object ownership → create an isolated sequence → insert sample rows → test identity/default/UUID generation → detect duplicate business keys → verify metadata → clean up only objects created by this lab.

## 1. Why generated values matter
Tables often need CUSTOMER_ID, CLAIM_ID, ORDER_ID, EVENT_ID, BATCH_ID, or TRANSACTION_ID. Sometimes the source supplies a business key; other times Snowflake generates a surrogate key.

## 2. Natural vs surrogate key
A natural key comes from business data (for example MEMBER_ID). A surrogate key is generated primarily for internal identity. Preserve both when both semantics matter.

## 3. Sequences
```sql
CREATE SEQUENCE CUSTOMER_SEQ;
SELECT CUSTOMER_SEQ.NEXTVAL;
```

A sequence is a schema-level object.

## 4. Qualified sequence names
```sql
SELECT SNOWFLAKE_TUTORIAL.DATA_MODEL.CUSTOMER_SEQ.NEXTVAL;
```

Qualified names reduce namespace ambiguity in production pipelines.

## 5. START and INCREMENT
```sql
CREATE SEQUENCE CUSTOMER_SEQ
    START = 100000
    INCREMENT = 1;
```

## 6. Inspect sequences
```sql
SHOW SEQUENCES;
SHOW SEQUENCES IN SCHEMA SNOWFLAKE_TUTORIAL.DATA_MODEL;
```

## 7. Sequence during INSERT
```sql
CREATE TABLE CUSTOMER (
    CUSTOMER_KEY NUMBER,
    CUSTOMER_ID VARCHAR,
    CUSTOMER_NAME VARCHAR
);

INSERT INTO CUSTOMER
VALUES (CUSTOMER_SEQ.NEXTVAL,'CUST-100','Alice');
```

## 8. Multiple rows
```sql
INSERT INTO CUSTOMER (CUSTOMER_KEY,CUSTOMER_ID,CUSTOMER_NAME)
SELECT CUSTOMER_SEQ.NEXTVAL, CUSTOMER_ID, CUSTOMER_NAME
FROM CUSTOMER_STAGE;
```

## 9. Sequences are not gap-free

**Implementation detail:** Snowflake sequences generate distinct values across concurrent statements under normal configuration, but do not guarantee consecutive values. Changing the increment from positive to negative (or vice versa) can reintroduce previously generated values; do not change a production sequence's direction without a migration review. Multiple `NEXTVAL` expressions in one SELECT can generate different values, even for the same output row. Snowflake does **not** support the `CURRVAL` syntax familiar from some other databases.

Generated sequence values prioritize uniqueness rather than gap-free numbering. Missing numeric values can be normal.

## 10. Why gaps exist
Values can be consumed or skipped due to processing behavior. Do not use a Snowflake sequence for a business requirement that mandates perfectly consecutive invoice numbers.

## 11. Concurrency
Multiple pipelines can request values from the same sequence. Do not rely on exact request ordering across concurrent workloads.

## 12. Ordering warning
A higher generated key does not prove a later commit or business event. Use an explicit timestamp/source-order field when ordering matters.

## 13. Keys are not timestamps
Do not assume `ORDER BY CUSTOMER_KEY DESC` means newest customer. Store and order by `CREATED_AT` when that is the actual requirement.

## 14. Identity columns
```sql
CREATE TABLE CUSTOMER_IDENTITY (
    CUSTOMER_KEY NUMBER AUTOINCREMENT START 1 INCREMENT 1,
    CUSTOMER_ID VARCHAR,
    CUSTOMER_NAME VARCHAR
);
```

IDENTITY is synonymous for this purpose.

## 15. Insert without identity value
```sql
INSERT INTO CUSTOMER_IDENTITY (CUSTOMER_ID,CUSTOMER_NAME)
VALUES ('CUST-300','Alice');
```

Snowflake generates CUSTOMER_KEY.

## 16. Multiple rows
```sql
INSERT INTO CUSTOMER_IDENTITY (CUSTOMER_ID,CUSTOMER_NAME)
VALUES
('CUST-301','Bob'),
('CUST-302','Carol'),
('CUST-303','David');
```

## 17. Identity gaps
Identity/autoincrement values are not guaranteed to be gap-free.

## 18. Sequence vs identity
A sequence is an independent schema object with explicit NEXTVAL and can be referenced by multiple statements/tables. Identity/autoincrement is a table-column property and automatically generates values for that table.

## 19. Sequence example
```sql
CREATE SEQUENCE ORDER_SEQ;

CREATE TABLE ORDERS (
    ORDER_KEY NUMBER,
    ORDER_ID VARCHAR,
    ORDER_DATE DATE
);

INSERT INTO ORDERS
VALUES (ORDER_SEQ.NEXTVAL,'ORD-1001',CURRENT_DATE());
```

## 20. Identity example
```sql
CREATE TABLE ORDERS_IDENTITY (
    ORDER_KEY NUMBER AUTOINCREMENT,
    ORDER_ID VARCHAR,
    ORDER_DATE DATE
);

INSERT INTO ORDERS_IDENTITY (ORDER_ID,ORDER_DATE)
VALUES ('ORD-1001',CURRENT_DATE());
```

## 21. When to use sequence
Use sequences when key generation should be explicit in transformation SQL or shared generation logic.

## 22. When to use identity
Use identity/autoincrement when automatic per-table generation is simpler and callers should not explicitly request sequence values.

## 23. Production dimension example
```sql
CREATE TABLE DIM_CUSTOMER (
    CUSTOMER_KEY NUMBER AUTOINCREMENT,
    CUSTOMER_ID VARCHAR,
    CUSTOMER_NAME VARCHAR,
    REGION VARCHAR,
    CREATED_AT TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP()
);
```

## 24. Surrogate vs business key
CUSTOMER_KEY might be 100002 while CUSTOMER_ID is CUST-84552. The former supports internal warehouse relationships; the latter preserves source/business identity.

## 25. Do not generate a new key on every reload
If CUST-100 already exists, a routine reload should not blindly create a new surrogate identity for the same logical entity.

## 26. Upsert design
Determine whether the business key exists. Update/reuse the existing entity when matched; generate a new surrogate key only for a genuinely new entity. Tutorial 22 covers MERGE deeply.

## 27. Generated values and data quality
Unique surrogate keys do not prevent duplicate business entities.

## 28. Key generation does not replace validation
Still enforce or test business-key uniqueness, source duplication, referential logic, reconciliation, deduplication, and pipeline idempotency.

## 29. Constraint consideration

**Production implication:** For standard Snowflake tables, declaring a PRIMARY KEY or UNIQUE constraint generally does not enforce uniqueness. The application or pipeline must detect duplicates and implement idempotency. Hybrid tables differ; do not generalize these semantics to every Snowflake table type.

For standard Snowflake tables, most PRIMARY KEY, UNIQUE, and FOREIGN KEY constraints are informational rather than enforced; NOT NULL is enforced. Do not assume a declared primary key prevents duplicates. Hybrid tables have different semantics and are outside this chapter.

## 30. Duplicate detection
```sql
SELECT CUSTOMER_ID, COUNT(*) AS ROW_COUNT
FROM CUSTOMER
GROUP BY CUSTOMER_ID
HAVING COUNT(*) > 1;
```

## 31. Defaults
```sql
CREATE TABLE CUSTOMER_AUDIT (
    CUSTOMER_ID VARCHAR,
    STATUS VARCHAR DEFAULT 'ACTIVE',
    CREATED_AT TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP()
);
```

## 32. Useful defaults
Defaults can supply statuses, ingestion timestamps, and generated expressions, but distinguish source event time from Snowflake ingestion time.

## 33. Source vs ingestion time
```sql
CREATE TABLE EVENTS (
    EVENT_ID VARCHAR,
    EVENT_TIMESTAMP TIMESTAMP_TZ,
    INGESTED_AT TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP()
);
```

This preserves when the event occurred separately from when Snowflake received it.

## 34. UUID identifiers
```sql
SELECT UUID_STRING();

CREATE TABLE API_REQUEST (
    REQUEST_ID VARCHAR DEFAULT UUID_STRING(),
    REQUEST_TYPE VARCHAR,
    CREATED_AT TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP()
);
```

## 35. Sequence vs UUID
Numeric sequences are compact and convenient surrogate keys; UUIDs are useful for distributed uniqueness patterns without sequential numbering. Choose by architecture.

## 36. Avoid MAX(ID)+1

**Anti-pattern illustration only — not part of the runnable lab.** The `CUSTOMER` table in this example is conceptual; do not execute it unless you have explicitly created a suitable test table.

```sql
SELECT MAX(CUSTOMER_KEY) + 1 FROM CUSTOMER;
```

This is unsafe under concurrency because multiple sessions can calculate the same next value. Use sequence or identity/autoincrement.

## 37. Sequence troubleshooting
If a key jumps from 10050 to 10100, check whether a sequence is used, whether gap-free numbering is actually required, whether values were generated but not retained, whether multiple workloads use it, and whether configuration changed.

## 38. Inspect sequence configuration
```sql
SHOW SEQUENCES LIKE 'CUSTOMER_SEQ';
SELECT GET_DDL('SEQUENCE','SNOWFLAKE_TUTORIAL.DATA_MODEL.CUSTOMER_SEQ');
```

## 39. Identity troubleshooting
```sql
DESC TABLE CUSTOMER_IDENTITY;
SELECT GET_DDL('TABLE','SNOWFLAKE_TUTORIAL.DATA_MODEL.CUSTOMER_IDENTITY');
```

Verify the expected AUTOINCREMENT/IDENTITY configuration.

## 40. Production design questions
Ask whether a source key exists, whether a surrogate is needed, whether it must be numeric/globally unique/gap-free, whether ordering matters, whether inserts are concurrent, whether identity must survive reloads, and how duplicates are detected.

## 41. Lab setup

### Why this exercise matters

The sample separates a **stable business identifier** (`CUSTOMER_ID`) from a generated internal key (`CUSTOMER_KEY`). A retry that inserts the same business identifier again is a duplicate even when a new sequence or identity value is generated. The lab deliberately creates duplicates to demonstrate that risk.

**Preflight after the lab schema exists:**

```sql
SELECT CURRENT_ACCOUNT_NAME(), CURRENT_ROLE(), CURRENT_DATABASE(), CURRENT_SCHEMA();
SHOW SEQUENCES IN SCHEMA SNOWFLAKE_TUTORIAL.DATA_MODEL;
SHOW TABLES IN SCHEMA SNOWFLAKE_TUTORIAL.DATA_MODEL;
```

If any of the names used below already belongs to another process or learner, stop and choose a different namespace. Do not replace or reset existing sequences.


**Prerequisites:** Use a dedicated training account. Confirm that `SNOWFLAKE_TUTORIAL.DATA_MODEL` is lab-owned and that the sequence and table names below are not already in use. Generated numeric values can have gaps and are not guaranteed to represent insertion chronology; do not assert exact sequential IDs in automated tests. Snowflake `IDENTITY`/`AUTOINCREMENT` columns use sequence semantics. Manually supplying a generated-key value can collide with a later automatically generated value; do not treat the column alone as business-key deduplication.

```sql
CREATE DATABASE IF NOT EXISTS SNOWFLAKE_TUTORIAL;
CREATE SCHEMA IF NOT EXISTS SNOWFLAKE_TUTORIAL.DATA_MODEL;
USE DATABASE SNOWFLAKE_TUTORIAL;
USE SCHEMA DATA_MODEL;
```

## 42. Sequence lab

**First-run only:** The sequence is a persistent schema object. If `CUSTOMER_SEQ` already exists, stop and verify ownership rather than replacing or resetting it. `NEXTVAL` advances sequence state, so rerunning these queries changes subsequent generated values.

```sql
CREATE SEQUENCE CUSTOMER_SEQ START=1000 INCREMENT=1;
SELECT CUSTOMER_SEQ.NEXTVAL;
SELECT CUSTOMER_SEQ.NEXTVAL;
SELECT CUSTOMER_SEQ.NEXTVAL;
SHOW SEQUENCES LIKE 'CUSTOMER_SEQ';
```

## 43. Sequence + table

**First-run only:** The table and insert examples below persist data. Confirm the object name is unused before creating it; rerunning the inserts can duplicate business keys and consume additional sequence values.

```sql
CREATE TABLE CUSTOMER_SEQUENCE (
    CUSTOMER_KEY NUMBER,
    CUSTOMER_ID VARCHAR,
    CUSTOMER_NAME VARCHAR,
    CREATED_AT TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP()
);

INSERT INTO CUSTOMER_SEQUENCE
(CUSTOMER_KEY,CUSTOMER_ID,CUSTOMER_NAME)
VALUES (CUSTOMER_SEQ.NEXTVAL,'CUST-100','Alice');

INSERT INTO CUSTOMER_SEQUENCE
(CUSTOMER_KEY,CUSTOMER_ID,CUSTOMER_NAME)
SELECT CUSTOMER_SEQ.NEXTVAL, COLUMN1, COLUMN2
FROM VALUES
('CUST-101','Bob'),
('CUST-102','Carol'),
('CUST-103','David');
```

## 44. Identity lab

**First-run only:** Verify that `CUSTOMER_IDENTITY` does not already exist. Rerunning the inserts adds duplicate business-key rows even when generated surrogate keys differ.

```sql
CREATE TABLE CUSTOMER_IDENTITY (
    CUSTOMER_KEY NUMBER AUTOINCREMENT START 1 INCREMENT 1,
    CUSTOMER_ID VARCHAR,
    CUSTOMER_NAME VARCHAR,
    CREATED_AT TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP()
);

INSERT INTO CUSTOMER_IDENTITY (CUSTOMER_ID,CUSTOMER_NAME)
VALUES
('CUST-200','Emma'),
('CUST-201','Frank'),
('CUST-202','Grace');
```

## 45. Default lab
```sql
CREATE TABLE CUSTOMER_DEFAULT (
    CUSTOMER_ID VARCHAR,
    STATUS VARCHAR DEFAULT 'ACTIVE',
    CREATED_AT TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP()
);

INSERT INTO CUSTOMER_DEFAULT (CUSTOMER_ID) VALUES ('CUST-300');
```

## 46. UUID lab
```sql
CREATE TABLE REQUEST_LOG (
    REQUEST_ID VARCHAR DEFAULT UUID_STRING(),
    REQUEST_TYPE VARCHAR,
    CREATED_AT TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP()
);

INSERT INTO REQUEST_LOG (REQUEST_TYPE)
VALUES ('CREATE_CUSTOMER'),('UPDATE_CUSTOMER');
```

## 47. Duplicate business-key lab

**Run once after the identity lab.** Repeating this insert will increase the duplicate count beyond the expected two rows; this example intentionally demonstrates missing business-key enforcement.

```sql
INSERT INTO CUSTOMER_IDENTITY (CUSTOMER_ID,CUSTOMER_NAME)
VALUES ('CUST-500','Test A'),('CUST-500','Test B');

SELECT CUSTOMER_ID, COUNT(*) AS ROW_COUNT
FROM CUSTOMER_IDENTITY
GROUP BY CUSTOMER_ID
HAVING COUNT(*) > 1;
```

Different surrogate keys do not make the business duplicate disappear. On standard Snowflake tables, declared primary/unique key constraints generally are not enforced; enforce business-key uniqueness in the pipeline or with validated reconciliation checks. See the official Snowflake constraints documentation before relying on database enforcement.

## 48. Operational validation
```sql
SHOW SEQUENCES IN SCHEMA SNOWFLAKE_TUTORIAL.DATA_MODEL;
SHOW TABLES IN SCHEMA SNOWFLAKE_TUTORIAL.DATA_MODEL;
DESC TABLE SNOWFLAKE_TUTORIAL.DATA_MODEL.CUSTOMER_IDENTITY;
SELECT GET_DDL('TABLE','SNOWFLAKE_TUTORIAL.DATA_MODEL.CUSTOMER_IDENTITY');
```

**Expected results:** Three calls to `CUSTOMER_SEQ.NEXTVAL` return generated numbers; subsequent inserts use additional generated values. Do not assert that the values are contiguous, or that a subsequent run starts at 1000. The identity table assigns keys automatically. The default table receives `ACTIVE` status, and request-log rows receive UUID strings. The duplicate business-key query returns `CUST-500` with a count of 2, illustrating that surrogate keys do not enforce business-key uniqueness.

## 49. Cleanup

**Safety:** These statements are destructive. Run them only after verifying that every named table and the sequence were created by this exercise and have no downstream consumers. `IF EXISTS` prevents a missing-object error; it does not prove an object is safe to drop.


Verify object ownership and the current account before cleanup. Use fully qualified names to avoid dropping objects from another schema. Leave the shared tutorial database and schema intact.

```sql
SELECT CURRENT_DATABASE(), CURRENT_SCHEMA(), CURRENT_ROLE();
DROP TABLE IF EXISTS SNOWFLAKE_TUTORIAL.DATA_MODEL.CUSTOMER_SEQUENCE;
DROP TABLE IF EXISTS SNOWFLAKE_TUTORIAL.DATA_MODEL.CUSTOMER_IDENTITY;
DROP TABLE IF EXISTS SNOWFLAKE_TUTORIAL.DATA_MODEL.CUSTOMER_DEFAULT;
DROP TABLE IF EXISTS SNOWFLAKE_TUTORIAL.DATA_MODEL.REQUEST_LOG;
DROP SEQUENCE IF EXISTS SNOWFLAKE_TUTORIAL.DATA_MODEL.CUSTOMER_SEQ;
```

## 50. Decision guide
Preserve a stable source business key. If Snowflake also needs a numeric surrogate, use a sequence when generation should be explicit or identity when automatic per-table generation is appropriate. Use UUIDs when that identifier model better fits the architecture. Always separately define duplicate detection.

## Practical explanation: stable surrogate keys

A sequence returns a generated value when `NEXTVAL` is requested; an `IDENTITY` column generates values as rows are inserted. These keys are useful for warehouse dimensions, but they are not guaranteed to be gap-free or chronological. Retried loads can consume additional values.

**Expected behavior:** Assigning fresh surrogate keys on every reload can break fact-to-dimension relationships. **Production practice:** match records on stable business identifiers, preserve existing surrogate keys during incremental merges, validate uniqueness independently, and avoid `MAX(id)+1` under concurrency.

## Worked validation and expected evidence

After the sequence, identity, default, and UUID labs, run these read-only checks:

```sql
SELECT COUNT(*) AS ROW_COUNT,
       COUNT(DISTINCT CUSTOMER_KEY) AS DISTINCT_KEYS,
       COUNT(DISTINCT CUSTOMER_ID) AS DISTINCT_BUSINESS_IDS
FROM SNOWFLAKE_TUTORIAL.DATA_MODEL.CUSTOMER_SEQUENCE;

SELECT COUNT(*) AS ROW_COUNT,
       COUNT(DISTINCT CUSTOMER_KEY) AS DISTINCT_KEYS
FROM SNOWFLAKE_TUTORIAL.DATA_MODEL.CUSTOMER_IDENTITY;

SELECT CUSTOMER_ID, STATUS, CREATED_AT
FROM SNOWFLAKE_TUTORIAL.DATA_MODEL.CUSTOMER_DEFAULT;

SELECT REQUEST_ID, REQUEST_TYPE, CREATED_AT
FROM SNOWFLAKE_TUTORIAL.DATA_MODEL.REQUEST_LOG
ORDER BY REQUEST_TYPE;
```

**Expected if run once:** The sequence table has four rows and four distinct generated keys. The identity table has three rows before Section 47 and five rows after the intentional duplicate insert. The default table shows `STATUS = 'ACTIVE'`; the request log has two non-NULL UUID values. Do not assert exact generated numeric values or consecutive numbering.

### Validate business-key duplicates independently

```sql
SELECT CUSTOMER_ID, COUNT(*) AS ROW_COUNT
FROM SNOWFLAKE_TUTORIAL.DATA_MODEL.CUSTOMER_IDENTITY
GROUP BY CUSTOMER_ID
HAVING COUNT(*) > 1
ORDER BY CUSTOMER_ID;
```

**Expected after Section 47:** One row, `CUST-500` with count 2. If this query finds duplicates in a production dimension, investigate the load's matching logic before generating additional keys.

### Safe incremental-load design (conceptual)

A production dimension load should first deduplicate the source by its **business key**, match existing dimension rows by that key, preserve the existing surrogate key on matches, and generate a new surrogate key only for unmatched rows. Do not copy an unqualified `MERGE` into production without defining deterministic source precedence and testing concurrent load behavior. Chapter 22 covers `MERGE` implementation.

### Troubleshooting and production checklist

- **Unexpected key gaps:** Normal sequence behavior; investigate retries and consumed values, but do not attempt to renumber existing keys.
- **Duplicate generated values:** Review whether a sequence was altered or restarted, whether keys were manually supplied, and whether multiple independent generators are being combined.
- **Duplicate business records:** Check source deduplication, merge predicates, replay/retry logic, and validation queries.
- **Key order differs from event order:** Use an explicit source event timestamp or ordering field; surrogate IDs are not chronology.
- **Permission failures:** Verify active role and CREATE/USAGE privileges on the schema/sequence; do not use a high-privilege role as a routine workaround.
- **Operations:** Version sequence/identity DDL, track data-quality failures, protect stable business keys, and review downstream foreign-key mapping before changes.

## Review and execution status

- **Concepts and references:** Expanded with official Snowflake sequence, identity, constraint, and UUID guidance.
- **SQL:** Static review only; no live Snowflake lab execution or concurrency test performed.
- **Production certification:** Requires account-specific security, data-quality, concurrency, and recovery validation.

## 51. Production takeaways
Do not assume sequence/identity values are gap-free. Do not use generated keys as event timestamps or guaranteed processing order. Never use MAX(ID)+1 for concurrent generation. Preserve business keys, validate duplicates, understand Snowflake constraint semantics, and store explicit event/ingestion timestamps when needed.

## Technical references

Official Snowflake documentation directly supporting this chapter:

- Sequence behavior, concurrency, gaps, NEXTVAL, and absence of CURRVAL: https://docs.snowflake.com/en/user-guide/querying-sequences
- CREATE SEQUENCE syntax: https://docs.snowflake.com/en/sql-reference/sql/create-sequence
- CREATE TABLE, IDENTITY/AUTOINCREMENT, and column defaults: https://docs.snowflake.com/en/sql-reference/sql/create-table
- Constraint enforcement differences: https://docs.snowflake.com/en/sql-reference/constraints-overview
- UUID_STRING function: https://docs.snowflake.com/en/sql-reference/functions/uuid_string
