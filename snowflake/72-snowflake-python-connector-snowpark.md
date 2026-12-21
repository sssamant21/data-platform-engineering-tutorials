# Chapter 72 — Snowflake Python Connector & Snowpark

## 72.1 Choose a client and verify a result

Use the Connector to run parameterized SQL and manage transactions. Use Snowpark to compose transformations as DataFrames. In a remote session Snowflake executes the generated SQL. Ordinary Python control flow still runs in the client.

| Path | Start here | Success criterion |
| --- | --- | --- |
| Offline Python | §§72.13–14 and 72.106 | Context tests pass without credentials |
| Connector sandbox | §§72.19–31 | Event 101 returns 1,250 cents and a query ID |
| Local Snowpark | §§72.60–74 | Two active events total 2,000 cents |
| Optional sandbox write | §§72.43–46 | A temporary fixture returns to its original state |

Use synthetic events only. Remote examples require a dedicated development profile, approved compute and a limited role. Warehouse use can incur charges. The offline exercises need no Snowflake account.

## 72.2 Python Connector

Typical use cases: execute SQL, administrative queries, automation,
load/unload data, retrieve query results, operational health checks, and
application integration.

## 72.3 Snowpark Python

Typical use cases: data engineering, transformations, DataFrame
operations, stored procedures, UDFs, feature engineering, application
logic, and ML pipelines.

## 72.4 Choosing Between Them

Use the Python Connector for SQL-oriented integration and Snowpark for
DataFrame/data-processing APIs. Many production applications use both.

## 72.5 Isolate the environment

Choose a Python version supported by both package releases. Check the interpreter with `python --version`. Create a new project directory and run the following command there. Activate using just one of §§72.6–8.

```bash
python -m venv .venv
```

## 72.6 Activate — Windows

```cmd
.venv\Scripts\activate
```

## 72.7 Activate — PowerShell

```powershell
.\.venv\Scripts\Activate.ps1
```

## 72.8 Activate — Linux/macOS

```bash
source .venv/bin/activate
```

## 72.9 Install Python Connector

```bash
python -m pip install snowflake-connector-python
```

## 72.10 Install Snowpark with local test support

```bash
python -m pip install "snowflake-snowpark-python[localtest]"
```

The extra dependencies support the offline DataFrame exercise. Use a separate development environment for these tests.

## 72.11 Verify the resolved environment

```bash
python -m pip show snowflake-connector-python snowflake-snowpark-python
python -m pip check
```

## 72.12 Import Connector

```python
import snowflake.connector
```

## 72.13 Define a trusted context

Create `lab72.py` with the following block. Append only the blocks marked **Module** in §§72.14, 19, 21, 29, 43, 46, 62, 64, 71, 73, 77 and 121. Run the other examples separately after assembling the file. Imports for the clients are inside functions so pure Python checks can run without either SDK.

Use an independently approved inventory for the expected tuple. Replace the illustrative values before remote use. Use the exact case and region returned by the intended account.

```python
CONTEXT_SQL = """
SELECT CURRENT_ORGANIZATION_NAME(), CURRENT_ACCOUNT_NAME(), CURRENT_REGION(),
       CURRENT_USER(), CURRENT_ROLE(), CURRENT_WAREHOUSE(),
       CURRENT_DATABASE(), CURRENT_SCHEMA()
"""
EXPECTED = ("EXAMPLEORG", "EXAMPLEDEV", "AWS_US_WEST_2",
            "LAB_READER", "LAB_READ_ROLE", "LAB_WH", "LAB_DB", "PUBLIC")
EVENTS = [(101, "ACTIVE", 1250), (102, "ACTIVE", 750), (103, "VOID", 500)]
```

## 72.14 Reject missing or unexpected context

**Module** — Compare the whole row and reject null fields. Keep the expected values independent of the connection settings.

```python
def require_context(row):
    if row is None or any(v is None for v in row) or tuple(row) != EXPECTED:
        raise RuntimeError("Unexpected Snowflake session context")
```

For remote examples use a protected `connections.toml` entry named `[dev]`, as described in [Chapter 71](71-snowsql-snowflake-cli.md). A CLI-only profile in `config.toml` is insufficient for these examples. Use an approved interactive authenticator for human access and separate machine credentials in automation. Keep secrets out of source code, logs and test fixtures.

## 72.15 Production Authentication

Depending on workload and organizational requirements, use key-pair
authentication, OAuth, workload identity, SSO, or an approved secrets
manager rather than static passwords where appropriate.

## 72.16 Service Accounts

Automation should normally use a dedicated identity such as
`SVC_PATIENT360_SNOWFLAKE`.

## 72.17 Least-Privilege Role

Use a role such as `PATIENT360_APP_ROLE` with only required privileges.
Avoid broad administrative roles for applications.

## 72.18 Scope connection ownership

The function that opens a connection owns cleanup. A helper receiving an open cursor should leave it open for the caller. Use one connection per independent transaction and close it on exceptions.

## 72.19 Open a sandbox connection

**Module** — This factory returns a new connection. Use it in a context manager as in §72.23. The server statement timeout and client login timeout control different phases.

```python
def open_dev():
    import snowflake.connector
    return snowflake.connector.connect(
        connection_name="dev",
        login_timeout=30,
        session_parameters={"STATEMENT_TIMEOUT_IN_SECONDS": 60,
                            "QUERY_TAG": "chapter72_lab"},
    )
```

## 72.20 Scope a cursor

Use `with conn.cursor() as cur` inside the connection scope. Each new execution replaces the current result on that cursor. Consume rows and capture the query ID before issuing another statement.

## 72.21 Verify the current session

**Module** — Call this on the same connection that will run the workload.

```python
def verify_cursor(cur):
    cur.execute(CONTEXT_SQL)
    require_context(cur.fetchone())
```

## 72.22 Limit what a check can prove

The comparison verifies the current session at one point in time. Enforce least privilege independently. Recheck after any role or namespace change and never let another worker change this session concurrently.

## 72.23 Run a scoped read

```python
from lab72 import open_dev, verify_cursor

with open_dev() as conn:
    with conn.cursor() as cur:
        verify_cursor(cur)
        cur.execute("SELECT CURRENT_TIMESTAMP()")
        print(cur.fetchone()[0])
```

## 72.24 Read a bounded result

```python
from lab72 import open_dev, verify_cursor

with open_dev() as conn:
    with conn.cursor() as cur:
        verify_cursor(cur)
        cur.execute("""
            SELECT column1, column2 FROM VALUES (101, 1250), (102, 750)
            ORDER BY column1
        """)
        while batch := cur.fetchmany(1):
            for event_id, cents in batch:
                print(event_id, cents)
```

## 72.25 fetchone()

Returns the next row or `None` at exhaustion. A single returned row can contain SQL NULL values. Check for a missing row before indexing it.

## 72.26 fetchmany()

Each call advances the cursor. Stop at an empty sequence. The example uses one row per batch to make iteration visible. Choose a practical batch size based on row width and client memory.

## 72.27 fetchall()

This materializes all remaining rows in the client. Reserve it for small, bounded results. Use deterministic ordering if the order matters.

## 72.28 Do Not Build SQL With String Concatenation

Avoid constructing SQL with uncontrolled values using f-strings or
concatenation.

## 72.29 Bind a lookup value

**Module** — The default Connector parameter style accepts `%s` with a separate tuple. The trailing comma creates a one-element tuple. Keep SQL structure fixed and use an approved mapping for dynamic object names.

```python
LOOKUP_SQL = """
SELECT column3 AS amount_cents
FROM VALUES (101, 'ACTIVE', 1250), (102, 'ACTIVE', 750), (103, 'VOID', 500)
WHERE column1 = %s AND column2 = 'ACTIVE'
LIMIT 2
"""

def lookup(cur, event_id):
    if type(event_id) is not int or event_id <= 0:
        raise ValueError("Expected a positive integer event ID")
    cur.execute(LOOKUP_SQL, (event_id,))
    query_id = cur.sfqid
    rows = cur.fetchmany(2)
    if len(rows) > 1:
        raise RuntimeError("Duplicate active event")
    return (rows[0][0] if rows else None), query_id
```

The synthetic amounts are non-null. Missing or void events return `None`. Reading at most two rows detects an unexpected duplicate without loading the entire result.

## 72.30 Parameterization Benefits

Security, correct quoting, cleaner code, and reduced injection risk.

## 72.31 Capture the lookup query ID

```python
from lab72 import open_dev, verify_cursor, lookup

with open_dev() as conn:
    with conn.cursor() as cur:
        verify_cursor(cur)
        cents, query_id = lookup(cur, 101)
        if cents != 1250 or not query_id:
            raise RuntimeError("Lookup validation failed")
        print("Validated synthetic event", query_id)
```

## 72.32 Why Capture Query IDs?

They help with query history, performance troubleshooting, incident
investigation, auditability, and support cases.

## 72.33 Production Logging

Log timestamp, application, environment, query ID, operation, duration,
and status without unnecessarily logging sensitive data.

## 72.34 Report a sanitized failure

Run this as a standalone script. Preserve a nonzero exit status and avoid printing raw exceptions or the SQL payload.

```python
from snowflake.connector.errors import Error
from lab72 import open_dev, verify_cursor

try:
    with open_dev() as conn:
        with conn.cursor() as cur:
            verify_cursor(cur)
except Error as exc:
    raise SystemExit(f"Connector failure code={exc.errno} query_id={exc.sfqid}") from None
```

## 72.35 Distinguish failure stages

A failed login may have no query ID. A statement error can have its own ID. Capture the exception metadata for that operation instead of attributing an earlier successful cursor ID to the failure.

## 72.36 Do Not Swallow Errors

Operational failures should be visible. Avoid broad exception handlers
that silently ignore failures.

## 72.37 Capture Error Context

Where safe, capture error type, error code, SQLSTATE, query ID,
operation, and timestamp without exposing secrets.

## 72.38 Not Every Failure Should Be Retried

Do not blindly retry syntax errors, permission denied, invalid objects,
bad SQL, or incorrect data.

## 72.39 Retry Transient Failures

Transient failures may be retried with controlled backoff depending on
application requirements.

## 72.40 Bound the retry budget

For a retryable read, one example permits three attempts within a total deadline. Before retries 1 and 2 sample a random delay from zero to one and two seconds respectively. Cap each request by the remaining budget and account for driver retries.

## 72.41 Add Jitter

Jitter prevents many application instances from retrying simultaneously.

## 72.42 Retry Limits

Define maximum attempts, maximum elapsed time, retryable errors, and
non-retryable errors.

## 72.43 Rehearse rollback on synthetic data

**Module** — Optional sandbox exercise only. Use a fresh dedicated connection, a separate training schema with permission to create a temporary table and the corresponding approved context in §72.13. Skip the exercise if the role lacks access. The temporary object exists for this session. Use a dedicated name with no existing permanent counterpart.

```python
def rehearse_rollback(conn):
    with conn.cursor() as cur:
        verify_cursor(cur)
        cur.execute("""
            CREATE TEMPORARY TABLE CH72_EVENT_LAB (
                event_id INTEGER, status VARCHAR, amount_cents INTEGER
            )
        """)
        cur.execute("BEGIN")
        try:
            insert_fixture(cur)
            cur.execute("SELECT COUNT(*), SUM(amount_cents) FROM CH72_EVENT_LAB")
            if cur.fetchone() != (3, 2500):
                raise RuntimeError("Fixture mismatch")
        finally:
            conn.rollback()
        cur.execute("SELECT COUNT(*) FROM CH72_EVENT_LAB")
        if cur.fetchone() != (0,):
            raise RuntimeError("Rollback verification failed")
```

This deliberately rolls back even on success. A rollback error requires investigation. Never use a pooled session with unrelated pending work for the exercise.

## 72.44 Keep DDL outside the transaction

DDL implicitly commits an active transaction and runs separately. The temporary table is created before BEGIN, so rollback removes the inserted rows while leaving the table available for verification. Closing the session ends its lifetime.

## 72.45 Idempotency

Automation should be designed so retries do not create unintended duplicate changes. **A connection or client timeout does not prove the server-side transaction failed.** Before retrying a write, inspect the original query ID and committed state, use stable business keys and deduplication/merge logic, and avoid blindly replaying non-idempotent DML. DDL may implicitly commit an active transaction; do not mix DDL into this transactional example.

## 72.46 Insert a small batch

**Module** — This helper uses the existing cursor inside §72.43. It does not commit.

```python
def insert_fixture(cur):
    cur.executemany(
        "INSERT INTO CH72_EVENT_LAB (event_id, status, amount_cents) VALUES (%s, %s, %s)",
        EVENTS,
    )
```

After reviewing the prerequisites in §72.43, run this optional exercise separately.

```python
from lab72 import open_dev, rehearse_rollback

with open_dev() as conn:
    rehearse_rollback(conn)
```

## 72.47 Avoid Row-by-Row for Large Loads

Do not use thousands or millions of individual INSERT calls when
Snowflake bulk-loading mechanisms are more appropriate.

## 72.48 Large Data Loads

For large ingestion use Snowflake-native patterns such as stages, PUT,
COPY INTO, Snowpipe, or supported streaming/ingestion architecture.

## 72.49 Connector Is Not a Replacement for Pipeline Architecture

A Python loop inserting millions of rows is usually not an optimal
production ingestion design.

## 72.50 Large Result Sets

Avoid loading enormous results entirely into application memory.

## 72.51 Process Incrementally

Use `fetchmany()` or another appropriate result-handling mechanism.

## 72.52 Push Processing to Snowflake

Prefer filter, aggregate, join, and transform operations inside
Snowflake rather than transferring unnecessary data to Python.

## 72.53 Performance Responsibility

Performance depends on SQL quality, warehouse sizing, concurrency,
network, result size, connection management, and application logic.

## 72.54 Avoid SELECT \*

Select only required columns.

## 72.55 Limit Results

For operational checks use `LIMIT` where appropriate.

## 72.56 Filter Early

Push restrictive predicates into Snowflake.

## 72.57 Avoid Connection Per Row

Do not connect/query/close for every individual row.

## 72.58 Isolate pooled connections

One borrower should own a session at a time. Finish or roll back open transactions before returning it. Reset roles, warehouse, database, schema, session parameters and temporary state. Discard a connection whose state cannot be proven safe.

## 72.59 Connection Health

Long-running services should handle stale or failed connections safely.

## 72.60 Choose local or remote Snowpark

Start with the local DataFrame exercise in §72.74. The local testing framework emulates supported operations. It cannot establish remote permissions, SQL behavior, execution plans or credit consumption.

## 72.61 Import Session

```python
from snowflake.snowpark import Session
```

## 72.62 Create a local session

**Module** — Require the local test package from §72.10. Keep remote session creation separate to avoid unintended connections during testing.

```python
def local_session():
    from snowflake.snowpark import Session
    return Session.builder.config("local_testing", True).create()
```

## 72.63 Close the session

Wrap actions in `try` and `finally` as in §72.74. Closing the session before an action makes its pending plan unusable.

## 72.64 Build the event DataFrame

**Module** — Use the small fixture in memory. For an existing authorized remote table, use `session.table` with its approved fully qualified name and matching schema.

```python
def event_frame(session):
    return session.create_dataframe(
        EVENTS, schema=["EVENT_ID", "STATUS", "AMOUNT_CENTS"]
    )
```

## 72.65 Select columns

In §72.71 the projection keeps only EVENT_ID and AMOUNT_CENTS. Apply the status filter before discarding STATUS. A later transformation can reference only columns still in its input.

## 72.66 Filter rows

The active filter retains events 101 and 102. Event 103 is void. The two retained amounts add up to 2,000 cents.

## 72.67 Preview safely

Use `df.limit(5).show()` only on approved fields in a private console. A row limit does not redact values or establish a scan budget.

## 72.68 Collect bounded results

`collect()` brings the result into Python. The exercise collects a tiny synthetic result. Aggregate large production inputs remotely and bound the output before collecting.

## 72.69 Lazy Evaluation

Snowpark DataFrame transformations are generally built as a logical plan
and executed when an action requires results.

## 72.70 Pushdown

A major Snowpark advantage is executing data processing in Snowflake
rather than moving the dataset to the Python client.

## 72.71 Filter and project

**Module** — Return a new DataFrame so the original remains available for the all-status summary.

```python
def active_events(frame):
    from snowflake.snowpark.functions import col
    return frame.filter(col("STATUS") == "ACTIVE").select("EVENT_ID", "AMOUNT_CENTS")
```

## 72.72 Choose the aggregation input

Grouping the active projection would lose the VOID group and the status column. Use the original frame for §72.73. Use the filtered projection only for the active event detail.

## 72.73 Group and sort by retained fields

**Module** — Each output row represents one status. Sort by its surviving group key.

```python
def totals_by_status(frame):
    from snowflake.snowpark.functions import col, count, sum as sum_
    return (
        frame.group_by("STATUS")
        .agg(count(col("EVENT_ID")).alias("EVENT_COUNT"),
             sum_(col("AMOUNT_CENTS")).alias("TOTAL_CENTS"))
        .sort("STATUS")
    )
```

## 72.74 Run the offline Snowpark check

Save as `check_frames.py` beside the assembled module. Run `python check_frames.py` with the local test dependencies installed.

```python
from lab72 import local_session, event_frame, active_events, totals_by_status

session = local_session()
try:
    frame = event_frame(session)
    active = active_events(frame).sort("EVENT_ID").collect()
    totals = totals_by_status(frame).collect()
    if [tuple(row) for row in active] != [(101, 1250), (102, 750)]:
        raise RuntimeError("Active event mismatch")
    if [tuple(row) for row in totals] != [("ACTIVE", 2, 2000), ("VOID", 1, 500)]:
        raise RuntimeError("Status summary mismatch")
    print("Synthetic DataFrame checks passed")
finally:
    session.close()
```

## 72.75 Choose a write mode

Before using `DataFrameWriter.save_as_table`, record the intended target, expected schema and row count. For a new isolated output, use `mode="errorifexists"` to stop on an existing table. Append can duplicate rows on reruns. Test the recovery plan before enabling overwrite.

## 72.76 Avoid Accidental Overwrite

Before overwrite semantics, verify target table, environment, recovery
path, expected data volume, and downstream impact.

## 72.77 Verify a remote Snowpark session

**Module** — The local testing framework does not support arbitrary `Session.sql` execution. This helper is for a real sandbox only. SQL must be materialized before the result can be checked.

```python
def verify_remote(session):
    rows = session.sql(CONTEXT_SQL).collect()
    if len(rows) != 1:
        raise RuntimeError("Expected one context row")
    require_context(rows[0])
```

## 72.78 Run a remote read-only smoke test

Optional sandbox step. The SQL is constant and uses synthetic values. Session creation can trigger authentication.

```python
from snowflake.snowpark import Session
from lab72 import verify_remote

session = Session.builder.config("connection_name", "dev").create()
try:
    verify_remote(session)
    rows = session.sql("SELECT SUM(column1) FROM VALUES (1250), (750)").collect()
    if len(rows) != 1 or rows[0][0] != 2000:
        raise RuntimeError("Remote total mismatch")
finally:
    session.close()
```

## 72.79 Snowpark Does Not Eliminate SQL

Production Snowpark developers should still understand Snowflake SQL and
query execution.

## 72.80 Snowpark Stored Procedures

Python logic can run inside Snowflake using supported stored-procedure
capabilities.

## 72.81 Typical Use Cases

Administrative workflow, data transformation, pipeline orchestration,
metadata processing, and controlled application logic.

## 72.82 Keep Procedures Focused

Avoid enormous stored procedures that become difficult to test, deploy,
troubleshoot, version, and observe.

## 72.83 Python UDFs

Python UDFs allow supported Python logic to participate in Snowflake
query processing.

## 72.84 UDF Use Cases

Examples include custom parsing, normalization, and domain-specific
transformation.

## 72.85 Avoid UDF When SQL Is Simpler

Prefer native SQL functions when they solve the problem efficiently.

## 72.86 Dependency Management

Snowpark applications should explicitly manage package dependencies.

## 72.87 Version Control

Track Python version, Snowflake Connector version, Snowpark version, and
application dependencies.

## 72.88 Pin Production Dependencies

Use an approved dependency-management process; uncontrolled package
upgrades can introduce unexpected behavior.

## 72.89 Application Metrics

Monitor connection failures, query failures, query latency, retry count,
rows processed, and pipeline duration.

## 72.90 Snowflake Metrics

Correlate application behavior with query history, warehouse load,
queueing, credits, errors, and query profile.

## 72.91 Query IDs Are the Bridge

Application query IDs connect application logs to Snowflake query
history.

## 72.92 Structured Logging

Example fields: timestamp, service, environment, operation, query_id,
duration_ms, status.

## 72.93 Do Not Log Sensitive Data

Avoid passwords, private keys, tokens, PHI, PII, and full query results
unless explicitly required and protected.

## 72.94 Queries Should Not Run Forever

Define application expectations for query duration.

## 72.95 Align deadlines

A login budget limits connection establishment. A server statement timeout limits statement execution. A client deadline can expire while work continues. Leave time for status checks and cleanup before the job deadline. The values in §72.19 are lab settings.

## 72.96 Query Cancellation

Applications should understand how long-running or abandoned Snowflake
queries are handled.

## 72.97 Client Timeout Is Not Always Query Cancellation

Do not assume an application timeout means the Snowflake query stopped.
Verify behavior for the implementation.

## 72.98 Why Idempotency Matters

A Snowflake operation may succeed, followed by a network failure that
causes the application to retry and create duplicate effects.

## 72.99 Handle duplicate events

For an ingestion retry, reconcile the previous attempt by batch ID and business key. Deduplicate the source deterministically before MERGE and serialize conflicting writers. Standard Snowflake tables do not enforce PRIMARY KEY or UNIQUE constraints. Multiple unmatched source rows with the same key can all be inserted. Check the target for duplicates after replay.

## 72.100 Security Checklist

Use dedicated identity, least privilege, secure authentication, secret
rotation, network controls, no embedded secrets, safe logging, and
dependency scanning.

## 72.101 Key Rotation

If key-pair authentication is used, implement controlled key rotation
without application outage.

## 72.102 Credential Failure

Applications should fail safely when credentials expire or
authentication fails.

## 72.103 Deployment Pipeline

Git → Pull Request → Tests → Security Scan → Build → Deploy → Smoke Test
→ Monitor.

## 72.104 Development to Production

Use Development, Staging, and Production with separate credentials and
configuration.

## 72.105 Do Not Share Production Credentials

Each environment should have independent authentication.

## 72.106 Run offline unit tests

Save as `test_lab72.py` beside the module and run `python -m unittest -v test_lab72`. These tests exercise Python decisions with a simulated cursor. The driver and Snowflake are not involved.

```python
import unittest
from unittest.mock import Mock
from lab72 import EXPECTED, LOOKUP_SQL, lookup, require_context

class LabTests(unittest.TestCase):
    def test_context(self):
        require_context(EXPECTED)
        for bad in (None, (), ("WRONG",) + EXPECTED[1:], EXPECTED[:-1] + (None,)):
            with self.subTest(row=bad), self.assertRaises(RuntimeError):
                require_context(bad)

    def test_lookup(self):
        cur = Mock(sfqid="demo")
        cur.fetchmany.return_value = [(1250,)]
        self.assertEqual(lookup(cur, 101), (1250, "demo"))
        cur.execute.assert_called_once_with(LOOKUP_SQL, (101,))
        cur.fetchmany.assert_called_once_with(2)

    def test_missing(self):
        cur = Mock(sfqid="demo")
        cur.fetchmany.return_value = []
        self.assertEqual(lookup(cur, 103), (None, "demo"))

    def test_duplicate(self):
        cur = Mock()
        cur.fetchmany.return_value = [(1,), (2,)]
        with self.assertRaises(RuntimeError):
            lookup(cur, 101)

    def test_bad_id(self):
        cur = Mock()
        for value in (None, 0, -1, True, "101"):
            with self.assertRaises(ValueError):
                lookup(cur, value)
        cur.execute.assert_not_called()
```

## 72.107 Integration Testing

Use controlled non-production Snowflake to test authentication, SQL,
permissions, transactions, and Snowpark transformations.

## 72.108 Production Smoke Test

After deployment: connect, verify context, run a minimal query, validate
application operation, and monitor errors.

## 72.109 Connection Failure

Check account, username, authentication, secret/key, network, proxy,
private connectivity, and network policy.

## 72.110 Permission Failure

```sql
SELECT CURRENT_USER(), CURRENT_ROLE();
```

Then inspect required grants.

## 72.111 Warehouse Failure

```sql
SELECT CURRENT_WAREHOUSE();
```

Validate USAGE privilege, warehouse state, resource monitor, and
capacity.

## 72.112 Query Slow

Capture query ID and investigate query profile, warehouse, queueing,
spill, partitions scanned, and SQL design.

## 72.113 High Memory in Python

Check whether the application uses `fetchall()` or `collect()` on very
large datasets.

## 72.114 Retry Storm

Symptoms include many connection attempts, repeated queries, warehouse
pressure, and API pressure. Fix with bounded exponential backoff and
jitter.

## 72.115 Snowpark Performance Issue

Investigate generated SQL, query profile, warehouse sizing, data volume,
filters, joins, and `collect()` usage.

## 72.116 Python Connector Setup Runbook

1.  Create virtual environment.
2.  Install connector.
3.  Pin approved version.
4.  Create service identity.
5.  Create least-privilege role.
6.  Configure authentication.
7.  Configure secrets.
8.  Configure warehouse.
9.  Configure database/schema.
10. Test connection.
11. Verify account.
12. Verify region.
13. Verify role.
14. Execute test query.
15. Capture query ID.
16. Configure logging.
17. Configure error handling.
18. Configure retry policy.
19. Configure monitoring.
20. Document owner.

## 72.117 Snowpark Setup Runbook

1.  Create Python environment.
2.  Install Snowpark.
3.  Pin version.
4.  Configure authentication.
5.  Configure role.
6.  Configure warehouse.
7.  Configure database/schema.
8.  Create Session.
9.  Verify context.
10. Read test table.
11. Execute filter.
12. Execute transformation.
13. Validate generated workload.
14. Test result handling.
15. Configure logging.
16. Configure monitoring.
17. Test in staging.
18. Document deployment.
19. Define rollback.
20. Promote through approved pipeline.

## 72.118 Application Troubleshooting Runbook

1.  Identify application.
2.  Identify environment.
3.  Record connector/Snowpark version.
4.  Record error.
5.  Test network.
6.  Test authentication.
7.  Verify account.
8.  Verify region.
9.  Verify role.
10. Verify warehouse.
11. Verify database/schema.
12. Run minimal query.
13. Capture query ID.
14. Check Snowflake query history.
15. Check warehouse state.
16. Check permissions.
17. Check retry behavior.
18. Check timeout behavior.
19. Check application logs.
20. Remediate.
21. Retest.
22. Monitor.

## 72.119 Patient360 service boundary

A request handler authenticates the caller and checks tenant authorization before a database lookup. This teaching example uses the synthetic event fixture. It cannot establish access to any patient record. A real implementation must enforce tenant isolation in its authorized view or policy and access path.

## 72.120 Service Identity

Service identity: `SVC_PATIENT360`

Role: `PATIENT360_APP_ROLE`

Warehouse: `PATIENT360_WH`

## 72.121 Enforce the lookup contract

**Module** — Accept an already authorized synthetic event ID. Use a distinct missing-result path and propagate all integrity or session failures.

```python
def service_lookup(conn, event_id):
    with conn.cursor() as cur:
        verify_cursor(cur)
        cents, query_id = lookup(cur, event_id)
        if cents is None:
            raise LookupError("No active event")
        return cents, query_id
```

The caller owns the connection. Use event 101 for success and 103 for absence. Avoid exposing an internal query ID or the existence of another tenant’s records in client errors.

## 72.122 Protect service logs

Record operation, environment, duration, outcome and query ID in restricted telemetry. Exclude patient identifiers, request bodies, credentials, SQL text and returned values.

## 72.123 Failure Handling

Classify the error. Permanent failures should fail; transient failures
may use bounded backoff, jitter, and limited retry.

## 72.124 Performance Incident

If Patient360 becomes slow:

1.  Capture application latency.
2.  Capture Snowflake query ID.
3.  Check Snowflake query history.
4.  Check warehouse queueing.
5.  Inspect query profile.
6.  Check application connection behavior.
7.  Check result size.
8.  Check retries.
9.  Check network latency.
10. Remediate the actual bottleneck.

## 72.125 Common Mistakes

Avoid hard-coded credentials, personal accounts, ACCOUNTADMIN
applications, string-concatenated SQL, no query IDs/timeouts, infinite
retries, retries without jitter, connection-per-row, huge
`fetchall()`/`collect()`, row-by-row massive ingestion, no environment
separation/dependency pinning/monitoring/recovery strategy, sensitive
data in logs, and ignored warehouse capacity.

## 72.126 Production Standards

Use dedicated service identities, least-privilege roles, secure
authentication, secrets outside source code, separate environment
credentials, parameterized SQL, explicit connection lifecycle, bounded
retries, exponential backoff, jitter, query IDs, structured logging,
PHI/PII protection, Snowflake-side processing, bulk loading for large
ingestion, controlled result sizes, careful `collect()`, pinned
dependencies, defined timeouts, idempotency, warehouse monitoring,
integration tests, and production smoke tests.

## 72.127 SRE/DBRE Python Checklist

-   [ ] Python environment isolated
-   [ ] Connector/Snowpark version pinned
-   [ ] Dedicated service identity
-   [ ] Least-privilege role
-   [ ] Secure authentication
-   [ ] Secrets outside code
-   [ ] Dev credentials separate
-   [ ] Staging credentials separate
-   [ ] Prod credentials separate
-   [ ] Account verified
-   [ ] Region verified
-   [ ] Role verified
-   [ ] Warehouse verified
-   [ ] Database/schema verified
-   [ ] Parameterized SQL
-   [ ] Connections closed correctly
-   [ ] Cursors closed correctly
-   [ ] Query IDs captured
-   [ ] Errors handled
-   [ ] Retryable errors classified
-   [ ] Retry limit configured
-   [ ] Backoff configured
-   [ ] Jitter configured
-   [ ] Timeouts defined
-   [ ] Idempotency reviewed
-   [ ] Result sizes controlled
-   [ ] Bulk ingestion used where appropriate
-   [ ] Logging structured
-   [ ] PHI/PII protected
-   [ ] Monitoring configured
-   [ ] Integration tests complete
-   [ ] Production smoke test defined

## 72.128 Operational Quick Reference

Create Python Environment → Install Connector/Snowpark → Configure
Secure Auth → Apply Least Privilege → Verify Context → Execute
Parameterized Workload → Capture Query ID → Handle Errors → Retry
Transient Failures Safely → Monitor Application + Snowflake.

## 72.129 Key takeaways

Use the same synthetic cases to compare SQL and DataFrame behavior. Keep writes isolated, preserve query IDs and investigate uncertain outcomes before retrying. Test local business logic, remote privileges and recovery separately.

## 72.130 Chapter completion checklist

- [ ] Run the five offline unit tests and explain why duplicate rows fail.
- [ ] Verify the active detail and all-status summary in local Snowpark.
- [ ] Distinguish a failed context comparison from an empty result.
- [ ] Explain the transaction boundary and the expected zero rows after rollback.
- [ ] Track remote tests separately with the account, role, package versions and query IDs.

### Snowflake references

- [Connector examples](https://docs.snowflake.com/en/developer-guide/python-connector/python-connector-example)
- [Connector Python API](https://docs.snowflake.com/en/developer-guide/python-connector/python-connector-api)
- [Connector authentication and profiles](https://docs.snowflake.com/en/developer-guide/python-connector/python-connector-connect)
- [Creating a Snowpark session](https://docs.snowflake.com/en/developer-guide/snowpark/python/creating-session)
- [Working with DataFrames](https://docs.snowflake.com/en/developer-guide/snowpark/python/working-with-dataframes)
- [Transactions](https://docs.snowflake.com/en/sql-reference/transactions)
- [Constraint enforcement](https://docs.snowflake.com/en/sql-reference/constraints-overview)
- [MERGE behavior](https://docs.snowflake.com/en/sql-reference/sql/merge)
- [Snowpark local testing](https://docs.snowflake.com/en/developer-guide/snowpark/python/testing-locally)
- [Connector installation](https://docs.snowflake.com/en/developer-guide/python-connector/python-connector-install)

[Previous — SnowSQL and Snowflake CLI](71-snowsql-snowflake-cli.md) · [Next — Terraform infrastructure as code](73-snowflake-terraform-infrastructure-as-code.md)
