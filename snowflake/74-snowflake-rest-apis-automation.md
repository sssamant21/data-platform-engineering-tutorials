# Chapter 74 — Snowflake REST APIs & Automation

## 74.1 Follow a SQL API request

This chapter covers the Snowflake SQL API for executing SQL over HTTPS. Object-management REST APIs have separate contracts. The lab uses the synthetic events from [Chapter 72](72-snowflake-python-connector-snowpark.md).

| Exercise | Sections | Expected evidence |
| --- | --- | --- |
| Offline rehearsal | 74.94–98 | Simulated submission, polling and partition checks without credentials |
| Optional sandbox read | 74.20–24 and 74.94–97 | Events 101 and 102, totaling 2,000 cents |
| Incident review | 74.128–136 | Decision to poll, reconcile, cancel or escalate |

A workflow starts with a client-generated request ID. Snowflake supplies a statement handle for tracking execution. A completed statement can still require additional requests to obtain all rows. Keep these three stages separate. Run the offline exercise first. Live requests require an approved development account and can incur charges.

## 74.2 Common Use Cases

Typical use cases include serverless applications, microservices, CI/CD
pipelines, automation platforms, administrative workflows, event-driven
processing, operational health checks, and infrastructure orchestration.

## 74.3 API vs Python Connector

Use the Python Connector for Python applications, longer database
interaction, connector-native features, or applications already using
Python.

Use the SQL API when REST integration, language-independent integration,
serverless workflows, HTTP automation, or external orchestration is
required.

## 74.4 API vs Snowflake CLI

Snowflake CLI is generally better for human operators, shell automation,
administrative scripts, and CI/CD SQL files. The SQL API is better when
software needs a REST interface.

## 74.5 Core SQL API Operations

```text
POST /api/v2/statements
GET  /api/v2/statements/{statementHandle}
POST /api/v2/statements/{statementHandle}/cancel
```

## 74.6 Submit Statement

`POST /api/v2/statements` submits SQL statements.

## 74.7 Check Statement

`GET /api/v2/statements/{statementHandle}` checks execution status and
retrieves results when available.

## 74.8 Cancel Statement

`POST /api/v2/statements/{statementHandle}/cancel` requests cancellation
of a running statement.

## 74.9 Trust the destination before sending credentials

Use the exact hostname supplied by the account administrator, including the correct private endpoint when required. Keep an independent environment allowlist. Reject redirects, unexpected ports, user information, paths and lookalike domains. The examples use a reserved `.invalid` placeholder that must be replaced in reviewed configuration.

## 74.10 Environment Isolation

Maintain explicit Development, Staging, and Production
endpoints/configuration. Never allow production automation to infer its
target account from an unsafe default.

## 74.11 Authentication Is Mandatory

Every request must use an approved Snowflake authentication mechanism.

## 74.12 Supported SQL API Authentication

Production integrations can use supported authentication such as OAuth
or key-pair authentication (signed JWT), workload identity federation, or programmatic access tokens where permitted. Use the method approved by your organization.

## 74.13 Do Not Use Embedded Credentials

Never store passwords, private keys, OAuth tokens, or refresh tokens
directly in application source code.

## 74.14 Secrets Management

Use an approved secrets-management or workload-identity architecture
such as AWS Secrets Manager, Azure Key Vault, HashiCorp Vault, an
approved CI/CD secret store, or workload identity where appropriate.

## 74.15 Dedicated API Identity

Example:

```text
SVC_SNOWFLAKE_API
```

## 74.16 Dedicated Role

Example:

```text
SNOWFLAKE_API_ROLE
```

## 74.17 Least Privilege

Grant the API role only the privileges required by the application.
Avoid `ACCOUNTADMIN` for routine API integrations.

## 74.18 Send the correct headers

For this lab use an approved short-lived OAuth access token. The request carries these headers.

```http
Authorization: Bearer <access-token>
X-Snowflake-Authorization-Token-Type: OAUTH
User-Agent: chapter74-lab/1.0
Accept: application/json
Content-Type: application/json
```

Other integrations use their corresponding type, such as `KEYPAIR_JWT` or `PROGRAMMATIC_ACCESS_TOKEN`. Workload identity federation uses `WORKLOAD_IDENTITY_FEDERATION` with the documented `WIF.<provider>.<token>` bearer value. Keep tokens out of command arguments and logs.

## 74.19 Token Lifecycle

Automation must safely handle token creation, expiration, rotation,
renewal, and revocation.

## 74.20 Save the synthetic request as request.json

The bound integer limits the result to two ordered rows. Adjust only the account-specific context for your sandbox. The SQL references no persistent table. The role needs permission to use the named warehouse, database and schema.

```json
{
  "statement": "SELECT column1 AS EVENT_ID, column2 AS AMOUNT_CENTS FROM VALUES (101, 1250), (102, 750), (103, 500) WHERE column1 <= ? ORDER BY column1",
  "bindings": {
    "1": {
      "type": "FIXED",
      "value": "102"
    }
  },
  "timeout": 30,
  "warehouse": "DEV_API_WH",
  "database": "DEV_LAB_DB",
  "schema": "PUBLIC",
  "role": "DEV_API_READER",
  "parameters": {
    "QUERY_TAG": "chapter74_dev_read"
  }
}
```

Expect rows `["101", "1250"]` and `["102", "750"]` with the default numeric representation. The server timeout is 30 seconds.

## 74.21 Context Should Be Explicit

For production automation, explicitly define required role, warehouse,
database, and schema rather than depending unnecessarily on user
defaults.

## 74.22 Submit once with curl in Bash

Optional sandbox submission only. Use a protected working directory, a trusted copy of §74.20 and a secret manager that supplies an owner-readable file containing just the Authorization header. Set `AUTH_HEADER_FILE` to its path. Do not enable shell tracing. This example creates a private operation directory and records a UUID before sending. Keep the directory for reconciliation.

```bash
set -euo pipefail
umask 077
host='approved-dev.invalid'
[[ "$host" != 'approved-dev.invalid' ]] || exit 1
: "${AUTH_HEADER_FILE:?Supply the protected OAuth header file}"
[[ -s "$AUTH_HEADER_FILE" ]] || exit 1
op=$(mktemp -d ./sqlapi.XXXXXXXX)
printf 'Operation directory: %s\n' "$op"
cp request.json "$op/request.json"
id=$(python3 -c 'import uuid; print(uuid.uuid4())')
printf '%s\n' "$id" > "$op/request-id"
curl --disable --silent --show-error --proto '=https' --max-time 40 \
  --header "@$AUTH_HEADER_FILE" \
  --header 'X-Snowflake-Authorization-Token-Type: OAUTH' \
  --header 'User-Agent: chapter74-lab/1.0' \
  --header 'Accept: application/json' \
  --header 'Content-Type: application/json' \
  --data-binary "@$op/request.json" \
  --output "$op/response.json" --write-out '%{http_code}\n' \
  "https://$host/api/v2/statements?requestId=$id"
```

Inspect the status and restricted response file. On 202 retain the handle and use GET. On 200 check §74.55 before consuming rows. If curl fails, keep the operation directory and investigate. Rerunning this script generates a new operation. The Python and PowerShell examples are alternatives for separate exercises.

## 74.23 Verify the sandbox context

Before a connected exercise, use this fixed SQL in a separate read-only request with the same approved target and context. Omit the example bindings. Compare all eight values against an independently maintained inventory.

```sql
SELECT CURRENT_ORGANIZATION_NAME(), CURRENT_ACCOUNT_NAME(),
       CURRENT_REGION(), CURRENT_USER(), CURRENT_ROLE(),
       CURRENT_WAREHOUSE(), CURRENT_DATABASE(), CURRENT_SCHEMA();
```

## 74.24 Enforce the boundary

Stop on missing or unexpected context. An earlier request cannot guarantee the context of a later one. Restrict the service identity to authorized objects and repeat explicit context on every SQL submission. Never let request callers choose the hostname, role, warehouse or SQL template.

## 74.25 What Is a Statement Handle?

Snowflake can return a unique `statementHandle` representing the
submitted statement.

## 74.26 Why It Matters

The handle is used to check execution status, retrieve results, and
cancel execution.

## 74.27 Store the Handle

Automation should retain the statement handle for the lifetime of the
operation.

## 74.28 Synchronous Execution

For a query that completes quickly, Snowflake can return the result
directly.

## 74.29 Handle pending execution

The SQL API can return HTTP 202 if execution takes longer than 45 seconds or asynchronous execution was requested. A client timeout may occur earlier. If a handle is available, check it with GET. If no handle was received, follow §74.129.

## 74.30 Explicit Async Execution

Conceptually:

```text
POST /api/v2/statements?async=true
```

## 74.31 Design for Async

Production clients should handle asynchronous completion because
warehouse queueing, large scans, contention, warehouse resume, or
network delays can extend execution.

## 74.32 Status Request

```text
GET /api/v2/statements/{statementHandle}
```

## 74.33 Do Not Poll Aggressively

Do not continuously poll without delay.

## 74.34 Polling Backoff

Use controlled intervals such as 1, 2, 4, and 8 seconds up to an
appropriate maximum.

## 74.35 Add Jitter

Add randomized delay so many workers do not poll simultaneously.

## 74.36 Interpret HTTP 200 by operation

For a single SELECT, check the response code field, SQL state, metadata, partition counts and actual values. Snowflake code `391908` signals an incomplete result. Reject it in this lab. A successful cancellation request needs a separate final-state check.

## 74.37 HTTP 202

The statement was accepted but has not completed. Save its handle and poll; never treat a 202 response as evidence of successful SQL execution.

## 74.38 Classify client and execution errors

| Status | Action |
| --- | --- |
| 400 or 403 | Review request format, policy and privileges before retrying |
| 401 | Check token expiry, audience, account and identity. Reauthenticate through the approved flow |
| SQL API 408 | The server reports a statement timeout and cancellation. Distinguish client or proxy timeouts |
| 422 | Inspect the SQL failure and any earlier statements in the request |
| 429 | Reduce concurrency. A status GET can return a pending QueryStatus. Back off and keep the same handle |

For a throttled submission, retain the original ID and payload. Do not start a second logical operation to work around throttling.

## 74.39 HTTP 5xx

May indicate transient service/server-side failure. Apply controlled
retry logic only when appropriate. A lost response can hide a completed write: use the original request ID with `retry=true` for safe resubmission where applicable, and reconcile actual data state.

## 74.40 Never Retry Everything

Do not blindly retry invalid SQL, permission failures, invalid objects,
bad requests, or authentication failures.

## 74.41 HTTP Success Is Not the Entire Story

Inspect the Snowflake response body, including fields such as `code`,
`sqlState`, `message`, and `statementHandle`.

## 74.42 Log Error Metadata

Log HTTP status, Snowflake error code, SQLSTATE, statement handle,
request ID, timestamp, and operation without exposing sensitive data.

## 74.43 requestId

The SQL API supports a unique `requestId`. Use a UUID.

## 74.44 Why requestId Matters

Request IDs distinguish API requests and help with safe resubmission.

## 74.45 Network Failure Problem

A write may execute in Snowflake even if the client loses the response.
Blindly resending the write can duplicate effects.

## 74.46 Retry Support

Snowflake supports resubmission using the same request ID with retry
behavior.

Conceptually:

```text
POST /api/v2/statements?requestId=<same-uuid>&retry=true
```

## 74.47 Do Not Generate a New ID During Retry

Persist the original UUID and exact request payload before submission. Reuse both for a retry of the same operation; add `retry=true` only to the resubmission. This avoids repeating a previously successful statement, not an unconditional exactly-once guarantee for the entire application workflow.

## 74.48 New Operation

A genuinely new operation should receive a new request ID.

## 74.49 API Retry Is Only One Layer

Application workflows should still be designed for idempotency.

## 74.50 Safer Data Patterns

Depending on the use case, use `MERGE`, unique business keys,
idempotency keys, control tables, or processed-event tracking. Standard Snowflake table UNIQUE/PRIMARY KEY constraints generally do not enforce uniqueness; design and test deduplication and concurrency controls rather than relying on those constraints.

## 74.51 Non-Idempotent DML

Be especially careful with `INSERT`, `UPDATE`, and `DELETE` during
ambiguous network failures.

## 74.52 Query Results

Completed queries can return result-set metadata and data.

## 74.53 Large Results

Do not assume an entire large result set will always arrive in a single
response.

## 74.54 Partitioned Results

Large query results can be divided into partitions.

## 74.55 Inspect partition zero

Read `resultSetMetaData.numRows`, `rowType` and `partitionInfo` from the first completed response. Partition zero is already included. Request each additional index using `GET /api/v2/statements/{statementHandle}?partition=1` and so on. Later responses can carry gzip-compressed JSON without the initial metadata. Decode once, checking whether the HTTP library has already decompressed the body.

## 74.56 Retrieve Required Partitions

Retrieve partitions according to response metadata/links rather than
assuming a fixed partition count. Decode values using `rowType` metadata: numeric and timestamp values are commonly represented as strings; preserve nulls and numeric precision.

## 74.57 Do Not Load Everything Into Memory

Process large results incrementally where possible.

## 74.58 Prevent partial delivery

Check every partition against its declared rowCount and verify the sum against numRows. For large exports use a durable staging destination with a unique key per statement and partition. Publish only after reconciliation. If a partition fetch fails, retry that GET within budget instead of repeating the SQL.

## 74.59 Reduce the result at the source

When only a summary is needed, compute it in Snowflake. The following query should return two events and 2,000 cents.

```sql
SELECT COUNT(*) AS event_count, SUM(column2) AS total_cents
FROM VALUES (101, 1250), (102, 750), (103, 500)
WHERE column1 <= 102;
```

## 74.60 Multiple SQL Statements

The SQL API can execute multiple statements in supported request
patterns. Supply semicolon-separated SQL and set `parameters.MULTI_STATEMENT_COUNT` to the statement count as a string, such as `"2"`; a valid warehouse is required. Bind variables are not supported in multi-statement requests. Use single-statement binds or another approved execution mechanism for dynamic inputs.

## 74.61 Retrieve each statement result

A successful multi-statement response contains a parent `statementHandle` and a `statementHandles` array for the individual statements. Retrieve the child results with GET. The single-result decoder in §74.96 deliberately accepts only the lab SELECT.

## 74.62 Production Recommendation

For critical changes, separate precheck, change, and validation unless
multi-statement execution provides a deliberate advantage.

## 74.63 Explicit Transactions

The SQL API supports workflows involving explicit Snowflake
transactions only when BEGIN, SQL and COMMIT (or ROLLBACK) are included in a single multi-statement HTTP request. Do not assume a transaction or session survives separate requests. The SQL API requires AUTOCOMMIT = TRUE at statement/query level; explicit transactions still work within the single request.

## 74.64 Trace an explicit transaction

Read-only illustration. All three statements belong to a single request. The final rollback demonstrates the boundary without modifying a table.

```json
{
  "statement": "BEGIN; SELECT 101 AS EVENT_ID; ROLLBACK;",
  "timeout": 30,
  "warehouse": "DEV_API_WH",
  "database": "DEV_LAB_DB",
  "schema": "PUBLIC",
  "role": "DEV_API_READER",
  "parameters": {
    "MULTI_STATEMENT_COUNT": "3"
  }
}
```

Use the second child handle to retrieve event 101. This example cannot establish write recovery or DML rollback behavior.

## 74.65 Failure Handling

Determine which statements executed and whether the changes committed. A multi-statement request that fails can leave earlier successful statements committed (especially outside explicit transactions); later statements are not executed. Avoid DDL within a DML transaction because DDL can implicitly commit. Reconcile using handles/query history and data checks rather than sending a separate ROLLBACK request and assuming it targets the same session.

## 74.66 Cancel Endpoint

```text
POST /api/v2/statements/{statementHandle}/cancel
```

## 74.67 When to Cancel

Examples include application timeout, user cancellation, runaway query,
deployment rollback, and operational incidents.

## 74.68 Client Timeout vs Query Cancellation

A client-side timeout does not automatically mean the Snowflake query
has stopped.

## 74.69 Verify Cancellation

Verify final query state after requesting cancellation; the query may already have completed or committed. Cancellation does not undo committed DML.

## 74.70 Timeout Layers

A REST integration can contain HTTP client, API gateway, load balancer,
application, and Snowflake statement timeouts. Set `timeout` (seconds) in the SQL API request body for statement execution; HTTP client connect/read timeouts are distinct from the SQL execution timeout and do not guarantee cancellation.

## 74.71 Align Timeouts

Poorly aligned timeouts can create orphaned queries, duplicate retries,
unexpected cost, and confusing incidents.

## 74.72 Retry Decision

Classify failures as permanent or transient. Retry only when safe, using
bounded backoff.

## 74.73 Retry Limits

Define maximum attempts, maximum elapsed time, retryable HTTP
codes/errors, backoff, and jitter.

## 74.74 Retry Budget

Do not let retries continue indefinitely.

## 74.75 Application Concurrency

Snowflake workload capacity still depends on warehouse size,
concurrency, query complexity, queueing, and cloud-services activity.

## 74.76 API Concurrency Is Not Warehouse Capacity

HTTP request capacity is not equivalent to SQL workload capacity.

## 74.77 Protect Snowflake

Use controlled worker/concurrency limits.

## 74.78 Dedicated API Warehouse

For important API workloads, consider a dedicated warehouse such as
`PATIENT360_API_WH`.

## 74.79 Workload Isolation

Separate API queries, ETL, BI, and ad-hoc administration when workload
characteristics justify it.

## 74.80 Auto-Suspend

Use appropriate auto-suspend to control cost.

## 74.81 Auto-Resume

Enable where the API workload requires automatic warehouse availability.

## 74.82 Tag the operation

The `parameters.QUERY_TAG` value in §74.20 identifies the synthetic read in query history. Use a bounded set of operation labels. Exclude tokens, patient IDs and free-form caller input.

## 74.83 Why Query Tags?

They improve troubleshooting, cost attribution, workload analysis, and
incident investigation.

## 74.84 Application Metrics

Monitor API request count, success/failure rate, latency, retries,
timeouts, cancellations, and active statements.

## 74.85 Snowflake Metrics

Correlate with query history, warehouse load, queueing, query latency,
credits, and errors.

## 74.86 Statement Handle Correlation

Store application request ID, Snowflake request ID, and statement handle
together where practical.

## 74.87 Distributed Tracing

Propagate a safe correlation identifier through the workflow when
distributed tracing is used.

## 74.88 Structured Log

Example:

```text
timestamp=<timestamp>
service=patient360-api
environment=prod
operation=get_patient
request_id=<uuid>
statement_handle=<handle>
http_status=200
duration_ms=325
status=success
```

## 74.89 Never Log Authentication Tokens

Never log Authorization headers, OAuth tokens, private keys, refresh
tokens, or secrets.

## 74.90 Protect Query Data

Avoid logging PHI/PII or complete SQL result sets.

## 74.91 Minimal Health Query

```sql
SELECT
    CURRENT_TIMESTAMP(),
    CURRENT_ACCOUNT_NAME(),
    CURRENT_REGION(),
    CURRENT_ROLE();
```

## 74.92 Health Check Should Be Lightweight

Do not use a large production query merely to test connectivity.

## 74.93 Health Check Layers

Separate API reachability, authentication, SQL execution, warehouse
availability, and application dependency checks.

## 74.94 Build a small Python client

Save the Python blocks in §§74.94–97 in order as `lab74.py`. Use Python 3.11 or later. The offline tests in §74.98 need only the standard library. The live path is restricted to the reviewed §74.20 fixture. Keep the input file under operator control.

```python
import gzip
import http.client
import io
import json
import os
import random
import time
import uuid
from pathlib import Path

HOST = "approved-dev.invalid"
ROOT = "/api/v2/statements"
LIMIT = 1024 * 1024

def decode(raw, encoding):
    if len(raw) > LIMIT:
        raise ValueError("Response too large")
    if encoding == "gzip":
        with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
            raw = stream.read(LIMIT + 1)
    elif encoding not in ("", "identity"):
        raise ValueError("Unexpected encoding")
    if len(raw) > LIMIT:
        raise ValueError("Decoded response too large")
    return json.loads(raw)

def send(method, path, body, seconds):
    if HOST.endswith(".invalid"):
        raise ValueError("Configure the reviewed DEV hostname first")
    token = os.environ["SNOWFLAKE_TOKEN"]
    if not token or any(c.isspace() for c in token):
        raise ValueError("Invalid token format")
    headers = {
        "Authorization": "Bearer " + token,
        "X-Snowflake-Authorization-Token-Type": "OAUTH",
        "Accept": "application/json",
        "Content-Type": "application/json",
        "User-Agent": "chapter74-lab/1.0",
    }
    conn = http.client.HTTPSConnection(HOST, timeout=seconds)
    try:
        conn.request(method, path, body=body, headers=headers)
        response = conn.getresponse()
        if response.status not in (200, 202):
            return response.status, {}
        raw = response.read(LIMIT + 1)
        return response.status, decode(raw, response.getheader("Content-Encoding", ""))
    finally:
        conn.close()
```

The transport uses certificate verification and follows no redirects. The size limit suits this two-row lab. It discards HTTP error bodies to keep the teaching example small. A production adapter should extract sanitized error codes, SQL state and retry guidance into restricted telemetry.

## 74.95 Submit once and poll by handle

Append this function. The caller supplies the UUID before submission. The POST is never repeated automatically. A pending result switches the next request to GET. The eight-GET budget is shared across polling and partition retrieval.

```python
def run(payload, request_id, remember, call=send, pause=time.sleep):
    deadline = time.monotonic() + 60
    remaining_gets = 8

    def request(method, path, body=None):
        left = deadline - time.monotonic()
        if left <= 0:
            raise TimeoutError("Reconcile operation")
        result = call(method, path, body, min(10, left))
        return result

    def fetch(path, wait=False):
        nonlocal remaining_gets
        delay = 1
        while remaining_gets:
            if wait:
                pause(random.uniform(delay / 2, delay))
                delay = min(8, delay * 2)
            remaining_gets -= 1
            status, part = request("GET", path)
            if status == 200:
                return part
            if status not in (202, 429, 502, 503, 504):
                raise RuntimeError(f"GET failed: HTTP {status}")
            wait = True
        raise TimeoutError("GET budget exhausted")

    rid = str(uuid.UUID(request_id))
    status, first = request("POST", ROOT + "?async=true&requestId=" + rid, payload)
    if status not in (200, 202):
        raise RuntimeError(f"POST returned HTTP {status}, reconcile request")
    handle = str(uuid.UUID(first["statementHandle"]))
    remember(handle)
    path = ROOT + "/" + handle
    if status == 202:
        first = fetch(path, wait=True)
    rows = read_rows(first, handle, fetch)
    if time.monotonic() >= deadline:
        raise TimeoutError("Late result, reconcile operation")
    return rows
```

Socket timeouts limit individual blocking operations. The monotonic deadline stops new requests and rejects late results. Use an external job deadline for a hard wall-clock limit. Network exceptions propagate to the caller. A failed status read does not authorize another POST.

## 74.96 Validate the complete two-row result

Append this fixture-specific decoder. Fail on unfamiliar response shapes, including multi-statement envelopes. Validate all rows before releasing them to a consumer.

```python
def read_rows(first, handle, fetch):
    if (first.get("code") != "090001" or first.get("sqlState") != "00000"
            or first.get("statementHandle") != handle or "statementHandles" in first):
        raise ValueError("Unexpected or incomplete SQL result")
    meta = first["resultSetMetaData"]
    parts = meta["partitionInfo"]
    names = [field["name"] for field in meta["rowType"]]
    if names != ["EVENT_ID", "AMOUNT_CENTS"] or meta["numRows"] != 2:
        raise ValueError("Unexpected result schema or count")
    if not isinstance(parts, list) or not 1 <= len(parts) <= 2:
        raise ValueError("Unexpected partition layout")
    rows = []
    for i, info in enumerate(parts):
        page = first if i == 0 else fetch(f"{ROOT}/{handle}?partition={i}")
        if (page.get("statementHandle", handle) != handle
                or page.get("code", "090001") != "090001"
                or page.get("sqlState", "00000") != "00000"):
            raise ValueError("Unexpected partition response")
        data = page["data"]
        if not isinstance(data, list) or len(data) != info["rowCount"]:
            raise ValueError("Incomplete partition")
        rows.extend(data)
    if rows != [["101", "1250"], ["102", "750"]]:
        raise ValueError("Missing, duplicate or unexpected event")
    return rows
```

The two-partition cap is a lab constraint. For general results derive partition counts and type conversions from metadata, preserve nulls and avoid accumulating arbitrary datasets in memory.

## 74.97 Optional connected run

Append this entry point. Replace HOST only with an independently verified account hostname. Review `request.json`, complete §74.23 and supply a short-lived OAuth token through the approved runner. Use a restricted working directory. Execute `python lab74.py` once for a new operation.

```python
def main():
    payload = Path("request.json").read_bytes()
    request_id = str(uuid.uuid4())
    directory = Path("operation-" + request_id)
    directory.mkdir(mode=0o700)
    (directory / "request.json").write_bytes(payload)
    print("Operation:", request_id, flush=True)

    def remember(handle):
        (directory / "handle.txt").write_text(handle, encoding="ascii")

    rows = run(payload, request_id, remember)
    print("Validated events:", len(rows), "Total cents:", sum(int(r[1]) for r in rows))

if __name__ == "__main__":
    main()
```

Expect two events totaling 2,000 cents. On failure retain the operation directory and inspect the existing handle. Restarting the program creates a different request ID. This lab has no automatic write replay, cancellation or token refresh.

## 74.98 Run offline regression tests

Save as `test_lab74.py` beside the module. Run `python -m unittest -v test_lab74`. The fake transport records method and path without opening a network connection. The partition split is simulated.

```python
import unittest
from lab74 import run, ROOT

RID = "11111111-1111-4111-8111-111111111111"
H = "22222222-2222-4222-8222-222222222222"
PENDING = (202, {"statementHandle": H})
ROWS = [["101", "1250"], ["102", "750"]]

def result(split=False):
    return {"statementHandle": H, "code": "090001", "sqlState": "00000",
            "resultSetMetaData": {
                "numRows": 2,
                "rowType": [{"name": "EVENT_ID"}, {"name": "AMOUNT_CENTS"}],
                "partitionInfo": [{"rowCount": 1}, {"rowCount": 1}]
                                 if split else [{"rowCount": 2}]},
            "data": ROWS[:1] if split else ROWS}

class ApiTests(unittest.TestCase):
    def simulate(self, replies):
        self.calls, self.saved = [], []
        def fake(method, path, body, seconds):
            self.calls.append((method, path))
            return replies.pop(0)
        return run(b"{}", RID, self.saved.append, fake, lambda _: None)

    def test_direct(self):
        self.assertEqual(self.simulate([(200, result())]), ROWS)
        self.assertEqual(self.saved, [H])

    def test_poll_and_partition(self):
        replies = [PENDING, (429, {}), PENDING, (200, result(True)),
                   (200, {"data": ROWS[1:]})]
        self.assertEqual(self.simulate(replies), ROWS)
        self.assertEqual([m for m, p in self.calls], ["POST"] + ["GET"] * 4)
        self.assertEqual(self.calls[-1][1], ROOT + "/" + H + "?partition=1")

    def test_incomplete(self):
        with self.assertRaises(ValueError):
            self.simulate([(200, result(True)), (200, {"data": []})])

    def test_terminal_error(self):
        with self.assertRaises(RuntimeError):
            self.simulate([(422, {})])
        self.assertEqual(len(self.calls), 1)

    def test_deadline_budget(self):
        with self.assertRaises(TimeoutError):
            self.simulate([PENDING] * 9)
        self.assertEqual(len(self.calls), 9)
```

## 74.99 Submit a read in PowerShell 7

Alternative one-shot submission. Use a restricted working directory and approved OAuth token. Replace the reserved hostname in reviewed configuration.

```powershell
$ErrorActionPreference = 'Stop'
$accountHost = 'approved-dev.invalid'
if ($accountHost.EndsWith('.invalid') -or [string]::IsNullOrWhiteSpace($env:SNOWFLAKE_TOKEN)) {
    throw 'Configure the approved DEV host and OAuth token first'
}
$id = [guid]::NewGuid().ToString()
$folder = New-Item -ItemType Directory -Path "./operation-$id"
$file = Join-Path $folder.FullName 'request.json'
Copy-Item -LiteralPath './request.json' -Destination $file
$params = @{
    Method = 'Post'
    Uri = "https://$accountHost/api/v2/statements?requestId=$id"
    Headers = @{
        Authorization = "Bearer $env:SNOWFLAKE_TOKEN"
        'X-Snowflake-Authorization-Token-Type' = 'OAUTH'
        Accept = 'application/json'
    }
    UserAgent = 'chapter74-lab/1.0'
    ContentType = 'application/json'
    InFile = $file
    MaximumRedirection = 0
    TimeoutSec = 40
    SkipHttpErrorCheck = $true
}
Write-Output "Operation $id"
$response = Invoke-WebRequest @params
if ($response.StatusCode -notin 200, 202) {
    throw "Reconcile HTTP $($response.StatusCode)"
}
$result = $response.Content | ConvertFrom-Json
$handle = [guid]::Parse($result.statementHandle).ToString()
Set-Content -LiteralPath (Join-Path $folder.FullName 'handle.txt') -Value $handle
if ($response.StatusCode -eq 202) {
    Write-Output 'Pending. Poll the saved handle.'
} else {
    Write-Output 'Validate the result and all partitions before use.'
}
```

Do not log the parameter dictionary or raw response. Use §§74.55–58 for completion checks. A rerun creates a new request.

## 74.100 Pipeline Architecture

Git → Pipeline → Secure Identity → SQL API → Snowflake.

## 74.101 Deployment Operations

The API can support controlled DDL deployment, validation queries,
administrative checks, and post-deployment verification.

## 74.102 Prefer Purpose-Built Tooling Where Appropriate

Use Terraform for infrastructure lifecycle, the Python Connector for
Python database applications, and Snowflake CLI for command-line
administration where those tools fit better.

## 74.103 API Security Layers

Protect identity, authentication material, network path, Snowflake role,
warehouse, database objects, and application logs.

## 74.104 Network Policies

Snowflake network policies can affect SQL API access and should be
considered in architecture and troubleshooting.

## 74.105 Private Connectivity

Where required, design API access around approved Snowflake
private-connectivity architecture.

## 74.106 TLS

Use HTTPS and never disable certificate validation as a production
troubleshooting shortcut.

## 74.107 Never Accept Arbitrary SQL

Do not expose an unrestricted endpoint that executes arbitrary
caller-provided SQL.

## 74.108 Expose a limited application interface

Use operations such as `POST /event-lookup` and `GET /health`. Authorize each resource and tenant before executing predefined SQL. Keep sensitive identifiers out of URLs, tags and access logs.

## 74.109 Parameter Binding

Use supported SQL API binding capabilities rather than concatenating
uncontrolled input into SQL.

## 74.110 Separate input from SQL

Interpolating caller values can alter the statement. Reject unknown operation names and unexpected types. The application owns the SQL template, object names and session context.

## 74.111 Bind a synthetic lookup

This independent sandbox request should return one ACTIVE status. Authorize the requested resource first.

```json
{
  "statement": "SELECT column2 AS STATUS FROM VALUES ('SYNTHETIC-001', 'ACTIVE'), ('SYNTHETIC-002', 'VOID') WHERE column1 = ?",
  "bindings": {
    "1": {
      "type": "TEXT",
      "value": "SYNTHETIC-001"
    }
  },
  "warehouse": "DEV_API_WH",
  "database": "DEV_LAB_DB",
  "schema": "PUBLIC",
  "role": "DEV_API_READER",
  "timeout": 30
}
```

Distinguish an authorized empty result from a SQL error or duplicate match. The decoder in §74.96 is specific to §74.20.

## 74.112 Administrative API Operations

The SQL API can execute supported DDL operations such as CREATE, ALTER,
and DROP.

## 74.113 Destructive DDL Guardrails

Before DROP, TRUNCATE, or destructive ALTER operations, verify account,
environment, role, object, dependencies, recovery path, and approval.

## 74.114 DML Operations

The API can execute supported INSERT, UPDATE, DELETE, and MERGE
operations.

## 74.115 Recovery Planning

Before destructive DML, understand Time Travel, clone, transaction
rollback, and backup/recovery strategy.

## 74.116 API Versioning

Track API documentation, authentication requirements, deprecated
behavior, client implementation, and Snowflake release changes.

## 74.117 Automated Regression Testing

Critical integrations should test authentication, submit, status,
results, cancellation, error handling, and retry after meaningful
platform/client changes.

## 74.118 Authentication Failure

Check token/key validity, expiration, service identity, account
identifier, authentication method, clock synchronization, and network.

## 74.119 Authorization Failure

Verify current user/role and inspect required grants.

## 74.120 Warehouse Failure

Check warehouse existence, USAGE privilege, resource monitor, warehouse
state, and environment.

## 74.121 HTTP 202 Forever

Investigate query history, warehouse queueing/capacity, query profile,
contention, and SQL design.

## 74.122 API Timeout

Determine whether the HTTP request timed out, the query is still
running, the query failed, or an intermediary gateway timed out. Do not
immediately resubmit destructive SQL.

## 74.123 Duplicate Data After Retry

Investigate request-ID handling, retry behavior, application
idempotency, write design, and network failures.

## 74.124 Large API Response

Review result partitioning, selected columns, filters, LIMIT,
aggregation, and application memory.

## 74.125 Unexpected Cost Increase

Check API request volume, query frequency, retry storms, polling
frequency, warehouse size/uptime, and expensive SQL.

## 74.126 Retry Storm

Symptoms include request spikes, repeated SQL, warehouse queueing,
higher credits, and application latency. Stop uncontrolled retries and
restore bounded backoff.

## 74.127 Production API Setup Runbook

1.  Identify application and environment.
2.  Select SQL API use case.
3.  Create dedicated service identity and least-privilege role.
4.  Select authentication and secure key/token lifecycle.
5.  Configure network access.
6.  Select warehouse and cost controls.
7.  Configure database/schema access.
8.  Test authentication and lightweight health query.
9.  Verify account, region, role, and warehouse.
10. Test statement handle, async execution, polling, results,
    cancellation, errors, and retries.
11. Configure secure logging, metrics, and alerts.
12. Document ownership.
13. Test in staging.
14. Approve production deployment.

## 74.128 API Failure Investigation Runbook

1.  Identify application, environment, and incident start.
2.  Check application health, request rate, HTTP errors, and latency.
3.  Check authentication/token expiration/network.
4.  Check Snowflake account, role, warehouse, and queueing.
5.  Capture request IDs and statement handles.
6.  Inspect query history and failed SQL.
7.  Check retry/polling behavior and duplicate-execution risk.
8.  Check resource monitor and service status where appropriate.
9.  Remediate, validate, monitor recovery, document root cause, and add
    preventive controls.

## 74.129 Ambiguous Request Runbook

If a write request times out:

1.  Stop blind retry.
2.  Capture original request ID, operation, and timestamp.
3.  Check for a statement handle and query-history evidence.
4.  Determine whether SQL executed and committed.
5.  Use supported resubmission semantics when appropriate.
6.  Reuse the same request ID for the same logical retry.
7.  Validate data state.
8.  Resume automation only when safe.
9.  Document the incident.

## 74.130 Async Query Runbook

1.  Submit query.
2.  Capture request ID and statement handle.
3.  If still running, start controlled polling.
4.  Apply backoff/jitter and track elapsed time.
5.  Check Snowflake status, warehouse queueing, and query profile.
6.  Cancel if operational thresholds are exceeded.
7.  Verify cancellation/final status.
8.  Alert if SLA is exceeded.

## 74.131 Patient360 service boundary

Patient360 authenticates the caller and checks tenant access. The backend selects an approved operation and returns only authorized fields. Restricted telemetry links the application correlation ID to the Snowflake request ID and handle.

## 74.132 Identity

Service identity: `SVC_PATIENT360_API`

Role: `PATIENT360_API_ROLE`

Warehouse: `PATIENT360_API_WH`

## 74.133 Rehearse a lookup without patient data

Use §74.111 with the lab identity. Test denied access without submitting SQL. Verify that the application returns no record details on denial and that logs contain no patient identifiers.

## 74.134 Correlation

Record application request ID, Snowflake request ID, statement handle,
duration, and status without logging patient data.

## 74.135 Slow Query

Capture statement handle → check Snowflake status → check warehouse →
inspect query history/profile → determine bottleneck.

## 74.136 Network Timeout During Write

If a MERGE executes but the HTTP response is lost, do not blindly issue
a new logical MERGE. Use original correlation/request information to
determine execution state and apply safe retry semantics.

## 74.137 Common Mistakes

Avoid hard-coded tokens, personal identities, ACCOUNTADMIN API roles,
unrestricted arbitrary-SQL endpoints, SQL concatenation, missing request
IDs/statement handles, blind or infinite retries, aggressive polling, no
jitter/timeouts, assuming client timeout cancels the query, ignoring
202/partitions, huge in-memory results, missing query tags/workload
isolation/cost controls, sensitive logs, missing token rotation, no
staging tests, and no incident runbook.

## 74.138 Production Standards

Use dedicated service identity, least privilege, approved OAuth/key-pair
authentication, secure key/token management, explicit environment and
SQL context, parameterized SQL, request IDs, statement-handle
correlation, idempotent design, safe resubmission, bounded retries,
exponential backoff/jitter, controlled polling, timeouts, explicit
cancellation, partition handling, controlled result sizes, query tags,
structured secure logging, PHI/PII protection, workload isolation, cost
controls, metrics/alerts, staging validation, and incident runbooks.

## 74.139 SRE/DBRE API Checklist

-   [ ] Dedicated service identity
-   [ ] Least-privilege role
-   [ ] Approved authentication
-   [ ] No token in source code
-   [ ] Token/key rotation defined
-   [ ] Network access validated
-   [ ] DEV/STAGING/PROD endpoints separated
-   [ ] Account/region/role/warehouse/database/schema validated
-   [ ] Parameter binding used
-   [ ] Request ID generated
-   [ ] Statement handle captured
-   [ ] HTTP/Snowflake errors handled
-   [ ] HTTP 202 handled
-   [ ] Async polling with backoff/jitter implemented
-   [ ] Retry limits configured
-   [ ] Idempotency reviewed
-   [ ] Ambiguous writes handled safely
-   [ ] Cancellation implemented where needed
-   [ ] Result partitions/large results handled
-   [ ] Query tagging configured
-   [ ] Structured logging configured
-   [ ] Tokens excluded from logs
-   [ ] PHI/PII protected
-   [ ] Warehouse cost controls configured
-   [ ] Monitoring/alerts configured
-   [ ] Incident runbook documented

## 74.140 Operational quick reference

Record the request ID before submission. Poll the handle for pending work. Check all partitions and business expectations. Reconcile an interrupted operation before deciding whether to resubmit.

## 74.141 Key takeaways

A request ID identifies a submission, a handle tracks execution and partition metadata describes result delivery. Preserve evidence for each stage.

## 74.142 Chapter completion checklist

- [ ] Run the five offline tests and explain the single POST in the polling test.
- [ ] Distinguish pending execution, server timeout and a lost response.
- [ ] Reject incomplete partitions and unexpected rows.
- [ ] Explain how to reconcile an ambiguous write.
- [ ] Record live authentication, cancellation and integration results separately.

## Official references

- [SQL API overview and limitations](https://docs.snowflake.com/en/developer-guide/sql-api/intro)
- [Authentication](https://docs.snowflake.com/en/developer-guide/sql-api/authenticating)
- [Submit requests and safe resubmission](https://docs.snowflake.com/en/developer-guide/sql-api/submitting-requests)
- [SQL API reference](https://docs.snowflake.com/en/developer-guide/sql-api/reference)
- [Handling responses](https://docs.snowflake.com/en/developer-guide/sql-api/handling-responses) and [errors](https://docs.snowflake.com/en/developer-guide/sql-api/handling-errors)
- [Multiple statements](https://docs.snowflake.com/en/developer-guide/sql-api/submitting-multiple-statements) and [explicit transactions](https://docs.snowflake.com/en/developer-guide/sql-api/using-transactions)

[Previous — Terraform and infrastructure as code](73-snowflake-terraform-infrastructure-as-code.md) · [Next — Production administration runbook](75-snowflake-production-administration-runbook.md)
