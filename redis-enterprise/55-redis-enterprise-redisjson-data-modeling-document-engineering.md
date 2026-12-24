# Chapter 55 — Redis Enterprise RedisJSON Data Modeling & Document Engineering

[← Previous · 54](54-redis-enterprise-benchmarking-load-testing-performance-qualification-engineering.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 56 →](56-redis-enterprise-search-query-architecture-indexing-operations.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 10 — Migration, Data Services & Advanced Capabilities\
**Level:** Intermediate → Advanced Production Data Engineering\
**Audience:** Developers, SREs, DBREs, Platform Engineers, Redis
Administrators, Application Architects\
**Lab type:** JSON document modeling, JSONPath CRUD, partial updates,
arrays/objects, TTL, schema evolution, concurrency, memory engineering,
Search integration, client integration, benchmarking, observability,
failure injection, troubleshooting, runbooks, and production acceptance

------------------------------------------------------------------------

# 1. Objective

RedisJSON allows applications to store and manipulate structured JSON
documents directly in Redis.

A serialized string is useful when readers always need the entire value. A Redis JSON document lets a client select or change a nested field and enables Search indexing over selected paths. Compare the cost of those operations with the cost of storing and rewriting a string.

This lab assumes a standard Redis Software database with JSONPath support, a Redis 7 or later compatible engine for PEXPIRETIME, and optional Search with JSON indexing. Record the actual feature versions, client, protocol and topology. Verify each required command on the selected release. Active-Active conflict behavior needs separate qualification.

Design these elements together.

```text
key boundaries
document size
schema evolution
TTL
concurrency
memory
indexing
security
capacity
observability
```

By the end of this chapter, you should be able to:

-   determine when RedisJSON is appropriate;
-   design JSON document boundaries;
-   use JSONPath safely;
-   create/read/update/delete documents;
-   perform partial updates;
-   work with arrays and nested objects;
-   design TTL and invalidation behavior;
-   evolve schemas safely;
-   reason about concurrent updates;
-   measure document memory and payload size;
-   understand RedisJSON and Search boundaries;
-   integrate application clients;
-   benchmark document workloads;
-   monitor production behavior;
-   troubleshoot common failures;
-   define production acceptance gates.

------------------------------------------------------------------------

# 2. Core Production Principle

Do not choose RedisJSON merely because the source data is JSON.

Choose it when structured document operations provide meaningful value.

Ask:

```text
Do we need path-level access?
Do we need partial updates?
Do we need Search indexing over document fields?
Do we need atomic document operations?
Is Redis the correct system for this data?
```

------------------------------------------------------------------------

# Part 1 --- RedisJSON Use Cases

## 3. Good Candidates

Examples:

```text
profile cache
product/catalog cache
configuration documents
feature metadata
session documents
API response cache
searchable application objects
```

## 4. Poor Candidates

RedisJSON may not be appropriate when:

```text
the value is tiny and opaque
the application always replaces the whole object
the data is huge
the service requires relational constraints across documents
another structure is simpler
the workload is primarily relational
```

------------------------------------------------------------------------

# Part 2 --- RedisJSON vs JSON String

## 5. Opaque String

In a plain Redis string, the application parses the whole value. Compare these examples only after reading section 8. Each uses a different key so the second exercise cannot collide with a string.

```redis
SET tutorial:chapter55:opaque:1001 '{"name":"Ava","status":"active"}' NX EX 600
GET tutorial:chapter55:opaque:1001
```

## 6. RedisJSON

A JSON document supports field selection. The single quotes here are console quoting. The embedded double quotes belong to the JSON value.

```redis
JSON.SET tutorial:chapter55:demo:1001 '$' '{"name":"Ava","status":"active"}' NX
```

Only after OK, apply the following expiry and verify EXPIRE returns 1.

```redis
EXPIRE tutorial:chapter55:demo:1001 600
JSON.GET tutorial:chapter55:demo:1001 '$.status'
```

Expect the decoded JSON array `["active"]`. Sending JSON commands against the opaque string can produce a wrong-type error.

------------------------------------------------------------------------

# Part 3 --- Key Boundary

## 7. One Document per Entity

A common design:

```text
profile:<id>
product:<id>
session:<id>
```

Avoid putting an entire application's dataset into one giant JSON
document.

Large shared documents increase:

```text
contention
payload size
memory impact
update blast radius
```

------------------------------------------------------------------------

# Part 4 --- Lab Namespace

## 8. Safety

Use an isolated, disposable database and synthetic records only. Verify the cluster identity, database UID, assigned port, CA trust, hostname and lab identity. Enter Redis commands individually in an authenticated, TLS-verified redis-cli session. These are Redis console commands. Never paste them into a shell.

Reserve the exact keys in sections 5, 6 and 10 and the index in section 48 in a run manifest. Verify they are unused. Stop if a create returns anything other than OK. Never apply an expiry or subsequent write to a pre-existing fixture. The creation and expiry commands are separate. If interrupted, check the manifest for a key that still needs cleanup.

Use a restricted document identity and a separate authorized operator for index management. Sections 10–30 modify one profile in order. If the fixture expires, start again in a clean lab. Do not blindly repeat increments or appends after a lost response.

------------------------------------------------------------------------

# Part 5 --- Basic Document

## 9. Example

```json
{
  "id": "1001",
  "name": "Ava",
  "status": "active",
  "address": {
    "city": "Charlotte",
    "state": "NC"
  },
  "tags": ["premium", "mobile"],
  "version": 1
}
```

------------------------------------------------------------------------

# Part 6 --- Create

## 10. JSON.SET

Example:

```redis
JSON.SET tutorial:chapter55:profile:1001 '$' '{"id":"1001","name":"Ava","status":"active","address":{"city":"Charlotte","state":"NC"},"tags":["premium","mobile"],"version":1}' NX
```

Expect OK. A missing key can be created at the root. To add a nested member later, its parent object must already exist. NX tests absence and XX tests existence at the selected location. Neither compares a revision number.

After successful creation, set a one-hour lab expiry immediately. Require EXPIRE to return 1. Record the absolute expiry in Unix milliseconds for section 30.

```redis
EXPIRE tutorial:chapter55:profile:1001 3600
PEXPIRETIME tutorial:chapter55:profile:1001
```

------------------------------------------------------------------------

# Part 7 --- Read Whole Document

## 11. JSON.GET

```redis
JSON.GET tutorial:chapter55:profile:1001
```

Whole-document reads can be convenient but may transfer unnecessary
data.

For this object, omitting the path returns a serialized JSON object. With an explicit `$` JSONPath, the result is an array containing the root object. Compare parsed values without depending on object property order.

------------------------------------------------------------------------

# Part 8 --- Read a Path

## 12. Selective Access

```redis
JSON.GET tutorial:chapter55:profile:1001 '$.name'
```

and:

```redis
JSON.GET tutorial:chapter55:profile:1001 '$.address.city'
```

Selective reads can reduce application-side parsing and payload
transfer.

Expect `["Ava"]` and `["Charlotte"]` after decoding. A single JSONPath returns an array of matches even when only one value matches. Legacy paths and SDK helpers can expose a different shape. Treat recursive descent and wildcards carefully because a write may affect several locations.

------------------------------------------------------------------------

# Part 9 --- Partial Update

## 13. Update One Field

```redis
JSON.SET tutorial:chapter55:profile:1001 '$.status' '"inactive"'
```

The application does not need to fetch, modify, and rewrite the entire
document.

The value argument must encode a JSON string. Expect OK, then read `$.status` and verify `["inactive"]`. A successful write does not automatically advance an application revision field.

------------------------------------------------------------------------

# Part 10 --- Nested Object

## 14. Update

```redis
JSON.SET tutorial:chapter55:profile:1001 '$.address.city' '"Raleigh"'
```

Document paths should be treated as part of the application data
contract.

Read the same path again and expect `["Raleigh"]`. Confirm that the untouched state field is still NC before section 18.

------------------------------------------------------------------------

# Part 11 --- Numbers

## 15. Numeric Operations

Where supported, RedisJSON provides numeric operations.

Example concept:

```redis
JSON.NUMINCRBY tutorial:chapter55:profile:1001 '$.version' 1
```

This avoids a client read-modify-write cycle for simple numeric changes.

For this fixture the decoded result is `[2]`. A numeric increment is atomic for this command. A separate status write followed by an increment can interleave with another writer. Use section 42 when the change and revision must be checked together.

------------------------------------------------------------------------

# Part 12 --- Arrays

## 16. Append

Example:

```redis
JSON.ARRAPPEND tutorial:chapter55:profile:1001 '$.tags' '"web"'
```

Validate:

```redis
JSON.GET tutorial:chapter55:profile:1001 '$.tags'
```

The append reply contains the new array length, 3. The read returns `[["premium","mobile","web"]]`. The outer array contains the matches and the inner array is the stored value. Retrying the append can add another web entry.

------------------------------------------------------------------------

# Part 13 --- Array Length

## 17. Inspect

```redis
JSON.ARRLEN tutorial:chapter55:profile:1001 '$.tags'
```

Do not allow arrays to grow without bounds.

Expect one length of 3. A client-side length check followed by an append can race. Where a hard maximum is required, protect the check and append with an approved atomic mechanism or use a different data model.

------------------------------------------------------------------------

# Part 14 --- Delete a Path

## 18. JSON.DEL

Example:

```redis
JSON.DEL tutorial:chapter55:profile:1001 '$.address.state'
```

Path deletion can be safer than replacing an entire document when only
one field must be removed.

Expect a deletion count of 1. Verify the removed path returns an empty matches array and the remaining city still reads Raleigh. A second deletion of the same absent member returns 0. Deleting the root would remove the whole key.

------------------------------------------------------------------------

# Part 15 --- Delete Document

## 19. Key Removal

Keep the profile through the remaining exercises. Deleting an object member leaves other fields available. Removing the root or allowing the key to expire removes the document. Use section 103 for final cleanup.

------------------------------------------------------------------------

# Part 16 --- JSON.TYPE

## 20. Inspect

```redis
JSON.TYPE tutorial:chapter55:profile:1001 '$.address'
JSON.TYPE tutorial:chapter55:profile:1001 '$.tags'
JSON.GET tutorial:chapter55:profile:1001 '$.address.state'
```

Expect one object type, one array type and an empty matches array for the deleted field. Record the exact response shapes returned by your client.

------------------------------------------------------------------------

# Part 17 --- JSON.OBJKEYS / Object Inspection

## 21. Controlled Use

Object inspection can help understand a document during development and
troubleshooting.

Avoid repeatedly enumerating very large objects in hot production paths.

------------------------------------------------------------------------

# Part 18 --- Document Modeling

## 22. Embed vs Separate

Suppose a profile has 1,000 activity records.

Option A:

```text
one giant profile JSON
```

Option B:

```text
profile:<id>
activity:<id>:<event>
```

Consider:

```text
read pattern
update pattern
TTL
size
contention
Search indexing
lifecycle
```

------------------------------------------------------------------------

# Part 19 --- Bounded Documents

## 23. Avoid Unlimited Growth

Risky pattern:

```text
document.events += forever
```

This can create a giant key.

Use:

```text
bounded arrays
separate keys
Streams
source database
```

depending on the workload.

------------------------------------------------------------------------

# Part 20 --- Document Size

## 24. Measure

Track:

```text
P50
P95
P99
maximum
```

document size.

Large documents affect:

```text
memory
network
serialization
replication
backup
migration
latency
```

------------------------------------------------------------------------

# Part 21 --- Memory Usage

## 25. Measure Actual Redis Memory

For controlled keys:

```redis
MEMORY USAGE tutorial:chapter55:profile:1001
```

Do not estimate Redis memory only from raw JSON text size.

Record the integer byte count and the payload bytes separately. Sample keys across document sizes and update patterns. Measure index memory independently using index statistics and whole-database deltas. A single key sample cannot establish total capacity.

------------------------------------------------------------------------

# Part 22 --- Path Read vs Whole Read

## 26. Benchmark

Compare:

```text
whole JSON.GET
selected field JSON.GET
```

for representative documents.

Measure:

```text
response bytes
P99
client CPU
```

------------------------------------------------------------------------

# Part 23 --- Path Update vs Whole Rewrite

## 27. Benchmark

Compare:

```text
replace entire document
```

with:

```text
update one path
```

for representative workloads.

------------------------------------------------------------------------

# Part 24 --- TTL

## 28. TTL Is Key-Level

Redis expiration is associated with the key.

Conceptually:

```text
document key -> TTL
```

not independently with each JSON field.

Design field lifecycles accordingly.

------------------------------------------------------------------------

# Part 25 --- Set TTL

## 29. Example

Inspect the original deadline from section 10 without refreshing it.

```redis
TTL tutorial:chapter55:profile:1001
PEXPIRETIME tutorial:chapter55:profile:1001
```

Expect a positive remaining lifetime when checked promptly. TTL returns −1 for a persistent key and −2 for an absent key. Investigate either result before continuing.

------------------------------------------------------------------------

# Part 26 --- TTL Reset Risk

## 30. Application Behavior

Compare the absolute deadline after each update with the original value. For this fixed-lifetime cache example, any change to the original deadline fails the application contract.

```redis
PEXPIRETIME tutorial:chapter55:profile:1001
JSON.SET tutorial:chapter55:profile:1001 '$.status' '"inactive"' XX
PEXPIRETIME tutorial:chapter55:profile:1001
```

Require a successful write and two equal positive deadlines. Repeat independently for a whole-document replacement on a disposable copy. A delete followed by recreation requires explicit expiry handling. Do not extend a fixed business deadline by reapplying the full TTL after every write.

------------------------------------------------------------------------

# Part 27 --- Different Field Lifetimes

## 31. Model Separately

If fields need radically different lifetimes:

```text
profile identity = hours
temporary token = minutes
history = days
```

one document may be the wrong boundary.

Separate keys can provide independent TTLs.

------------------------------------------------------------------------

# Part 28 --- Cache Invalidation

## 32. Document Cache

If RedisJSON stores cached source data, define:

```text
TTL
explicit invalidation
change propagation
source-of-truth behavior
stale tolerance
```

RedisJSON does not solve cache invalidation automatically.

------------------------------------------------------------------------

# Part 29 --- Source of Truth

## 33. Explicit

Document whether RedisJSON is:

```text
cache
derived store
session store
authoritative state
```

Recovery and persistence requirements depend on this classification.

------------------------------------------------------------------------

# Part 30 --- Schema Evolution

## 34. Documents Change

Example version 1:

```json
{
  "name": "Ava"
}
```

Version 2:

```json
{
  "name": {
    "first": "Ava",
    "last": "Smith"
  }
}
```

This can break:

```text
clients
JSONPath
Search indexes
serialization
```

------------------------------------------------------------------------

# Part 31 --- Schema Version

## 35. Optional Pattern

Include:

```json
{
  "schema_version": 2
}
```

when explicit document-version handling is useful.

Do not add versioning without a migration strategy.

Use schema_version to select a decoder and a separate revision for write conflicts. A revision can change many times while the schema stays the same. The fixture’s version field is a numeric command demonstration only.

------------------------------------------------------------------------

# Part 32 --- Additive Evolution

## 36. Safer Pattern

Adding optional fields is often easier than changing a field's type.

Example:

```text
old client ignores new field
new client understands new field
```

Validate actual client behavior.

------------------------------------------------------------------------

# Part 33 --- Type Change

## 37. High Risk

Changing:

```text
status: "1"
```

to:

```text
status: 1
```

can affect:

```text
JSONPath behavior
application deserialization
Search schema
queries
```

Treat type changes as migrations.

------------------------------------------------------------------------

# Part 34 --- Backward Compatibility

## 38. Rolling Deployment

During deployment, old and new application versions may run
simultaneously.

Documents must be compatible with both versions during the overlap
window or the rollout must explicitly control access.

------------------------------------------------------------------------

# Part 35 --- Schema Migration

## 39. Pattern

1. Inventory client versions and index definitions. Introduce a new optional field such as display_name while preserving the old name.
2. Deploy readers that understand both formats. Confirm old writers preserve the new field or retire those writers before backfill.
3. Deploy compatible writers, then backfill in bounded batches using revision checks. Preserve original expiry deadlines and skip expired records.
4. Validate reads, writes, Search results and rollback with both versions during overlap. Retire the old format only after the observation window and consumer review.

------------------------------------------------------------------------

# Part 36 --- Concurrency

## 40. Lost Update

Application A:

```text
JSON.GET document
```

Application B:

```text
JSON.GET document
```

A modifies field X and writes whole document.

B modifies field Y and writes its stale whole document.

B may overwrite A's update.

------------------------------------------------------------------------

# Part 37 --- Partial Update Advantage

## 41. Reduce Blast Radius

Path-level updates can reduce lost-update risk when independent fields
are changed.

They do not solve every concurrency problem.

------------------------------------------------------------------------

# Part 38 --- Version Field

## 42. Optimistic Concurrency

On a standard database supporting WATCH on the chosen endpoint, use two independent connections and a fresh disposable fixture. Give every participating writer the same revision contract.

1. Worker A watches the key and reads its current JSON document and revision on the same connection.
2. Worker B updates the key before A commits. A queues its proposed replacement, including the incremented revision, inside MULTI and calls EXEC.
3. Expect A’s watched transaction to abort. Re-read and recompute using a bounded conflict policy. If the expected business revision is stale, return a conflict to the caller.
4. Repeat without B. Require a completed EXEC, a successful inner JSON.SET result and the expected revision, value and expiry. Use XX at the root to avoid recreating a missing document.

WATCH observes the entire key. Release the connection and clear watch state on every exit. A timeout after EXEC leaves the outcome uncertain. Reconcile before retrying. Redis transactions do not roll back commands that succeeded before another command failed at execution time.

------------------------------------------------------------------------

# Part 39 --- Transactions / Lua

## 43. Complex Atomic Logic

Where a document update depends on multiple conditions or keys, consider
supported transaction or server-side scripting patterns.

Keep scripts bounded and observable.

------------------------------------------------------------------------

# Part 40 --- Multi-Key Atomicity

## 44. Design

A JSON document is one Redis key.

If a business operation spans multiple keys, document-level operations
alone do not make the entire business operation atomic.

Check multi-key placement rules for the exact database and client mode. Colocate related keys only when required by the supported operation and measure the resulting skew.

------------------------------------------------------------------------

# Part 41 --- Search Integration

## 45. Boundary

Redis Search can index fields from JSON documents where supported.

Think of:

```text
JSON document
   |
indexed fields
   |
Search index
```

Document storage and Search indexing are related but distinct
operational concerns.

------------------------------------------------------------------------

# Part 42 --- Index Only Needed Fields

## 46. Avoid Over-Indexing

Indexing every field can increase:

```text
memory
write cost
indexing work
complexity
```

Index fields required by real queries.

------------------------------------------------------------------------

# Part 43 --- Schema and Index Coordination

## 47. Important

A JSON schema change can require Search schema/index changes.

Coordinate:

```text
document rollout
index rollout
query rollout
```

------------------------------------------------------------------------

# Part 44 --- Search Consistency

## 48. Validate

**Optional Search lab.** Use the same disposable database. Require Search with JSON indexing and query dialect 2. Confirm that only the section 10 fixture uses this prefix and that the index name is unused. An existing index is a stop condition. Never drop it to make this example run.

```redis
FT.CREATE idx:chapter55:profiles ON JSON PREFIX 1 tutorial:chapter55:profile: SCHEMA $.status AS status TAG $.address.city AS city TAG $.version AS revision NUMERIC
FT.INFO idx:chapter55:profiles
```

Inspect indexing progress and errors. Existing documents can be indexed asynchronously. Wait for completion within the approved test window and verify the profile is still present. Query the aliases declared in the schema.

```redis
FT.SEARCH idx:chapter55:profiles '@status:{inactive} @city:{Raleigh} @revision:[2 2]' NOCONTENT LIMIT 0 10 DIALECT 2
```

Expect exactly one matching ID, `tutorial:chapter55:profile:1001`. NOCONTENT suppresses document payloads. Repeat with active instead of inactive and require zero matches. If results differ, check the direct JSON value, expiry, prefix, alias, field type and indexing errors before changing the schema.

------------------------------------------------------------------------

# Part 45 --- Key Prefix

## 49. Search Scope

The index prefix ends with a colon so it excludes the comparison keys in section 6. A prefix limits which documents the index considers. Enforce access separately with database roles and key permissions. For a schema migration, qualify the new index and query results before switching callers.

------------------------------------------------------------------------

# Part 46 --- Client Integration

## 50. SDK Support

Validate that the selected client version supports the required
RedisJSON commands and response formats.

Do not assume framework abstractions expose every capability correctly.

For a binary redis-py connection, a raw JSON.GET may return serialized bytes while a JSON-aware helper may already have decoded them. Record the client API and response type in the compatibility matrix. Decode once at the boundary. The next exercise assumes raw bytes or text.

------------------------------------------------------------------------

# Part 47 --- Raw Command Escape Hatch

## 51. Caution

Some clients allow direct command execution.

If used:

```text
centralize it
test response types
handle errors
pin compatibility
```

Avoid scattering raw RedisJSON command strings throughout application
code.

------------------------------------------------------------------------

# Part 48 --- Serialization Boundary

## 52. Avoid Double Encoding

Risky design:

```text
RedisJSON document
contains
string field holding another entire JSON document
```

unless this is intentional.

Prefer native structured fields where useful.

------------------------------------------------------------------------

# Part 49 --- Null vs Missing

## 53. Semantics

For a single explicit JSONPath, distinguish a missing key from a path matching no values and from a field containing JSON null. For example, `{"field": null}` and `{}` are different documents.

| Condition | Raw JSON.GET result for one dollar-prefixed path | Client action |
|---|---|---|
| Key absent | Redis null reply | Handle a missing document |
| Existing document, no match | `[]` | Apply the missing-field policy |
| One stored null | `[null]` | Preserve explicit null |
| One false value | `[false]` | Preserve the Boolean |
| One empty array | `[[]]` | Preserve the empty collection |
| Multiple matches | Several elements | Reject for a single-value contract |

Save as `decode55.py` and run with Python 3. This offline exercise accepts raw replies for one path only. It deliberately rejects scalar legacy responses and multiple matches.

```python
import json


def one_match(reply):
    if reply is None:
        return "NO_KEY", None
    if not isinstance(reply, (bytes, str)):
        raise TypeError("expected a raw JSON.GET reply")
    matches = json.loads(reply)
    if not isinstance(matches, list) or len(matches) > 1:
        raise ValueError("expected zero or one JSONPath match")
    if not matches:
        return "NO_MATCH", None
    if matches[0] is None:
        return "NULL", None
    return "VALUE", matches[0]


if __name__ == "__main__":
    for raw in (None, b"[]", b"[null]", b"[false]", b"[[]]"):
        print(one_match(raw))
```

Expected classifications in order are NO_KEY, NO_MATCH, NULL, VALUE and VALUE. Never use a truthiness test on the returned value to infer absence.

------------------------------------------------------------------------

# Part 50 --- Numbers

## 54. Precision

Validate numeric behavior for the application's range and language
runtime.

Do not silently assume all languages represent every numeric value
identically.

For identifiers that can exceed a client’s exact integer range, use strings across all writers. Test round trips at the largest supported values. Keep monetary units and rounding rules explicit.

------------------------------------------------------------------------

# Part 51 --- Dates

## 55. Explicit Representation

JSON has no universal native date type.

Choose a documented representation such as:

```text
ISO-8601 string
epoch timestamp
```

according to application/query requirements.

------------------------------------------------------------------------

# Part 52 --- Binary Data

## 56. Avoid Casual Embedding

Base64-encoding large binary objects inside JSON increases size.

Large binaries may belong in object storage with Redis storing
metadata/reference information.

------------------------------------------------------------------------

# Part 53 --- Sensitive Data

## 57. Minimize

Do not store sensitive fields merely because RedisJSON can store them.

Apply:

```text
data classification
least privilege
encryption in transit
retention
logging controls
```

Permission to read a document can expose its whole contents. A client selecting only one path does not enforce field-level authorization. Separate data with different access requirements into independently protected keys or services.

------------------------------------------------------------------------

# Part 54 --- Observability

## 58. Track

Useful metrics:

```text
JSON command latency
ops/sec
errors
document size
memory
key count
evictions
network
CPU
Search indexing/query metrics where used
```

------------------------------------------------------------------------

# Part 55 --- Application Metrics

## 59. Track

```text
whole-document reads
path reads
whole rewrites
partial updates
serialization time
payload bytes
cache hit/miss
schema version
```

------------------------------------------------------------------------

# Part 56 --- Slow Operation Investigation

## 60. Ask

```text
Is the document large?
Is the path complex?
Is the network response large?
Is the client deserializing slowly?
Is Search indexing involved?
Is the shard hot?
```

------------------------------------------------------------------------

# Part 57 --- Capacity Model

## 61. Approximation

Measure a representative sample across size classes. Suppose 100,000 documents average 4,096 bytes of Redis key memory. The primary key estimate is 409,600,000 bytes, or 390.625 MiB. With one equally sized replica the key estimate becomes 781.25 MiB. If measured index memory across all copies adds 120 MiB, the subtotal is 901.25 MiB before buffers, fragmentation, growth and recovery reserve.

Record whether each measurement already includes replicas or indexes. Check host and database headroom independently. Reconcile the estimate against measured changes in an isolated database. A small sample from a single tenant may miss the largest documents.

------------------------------------------------------------------------

# Part 58 --- Growth Model

## 62. Forecast

Track:

```text
new documents/day
average document growth
TTL expiration
retention
index growth
```

------------------------------------------------------------------------

# Part 59 --- Benchmark Plan

## 63. Test

At minimum compare:

```text
whole read
path read
whole rewrite
path update
array append
numeric update
Search-indexed write where used
```

across representative document sizes.

Follow [Chapter 54](./54-redis-enterprise-benchmarking-load-testing-performance-qualification-engineering.md). Use synthetic data and agreed limits on document size, operation count, duration and concurrency. Stop on incorrect results, unplanned evictions, lost telemetry or threatened memory reserves. Record client-visible timing and verify each operation produced the intended state.

------------------------------------------------------------------------

# Part 60 --- Small Document Test

## 64. Example

Use a compact profile document.

Measure:

```text
ops/sec
P99
memory
response bytes
```

------------------------------------------------------------------------

# Part 61 --- Medium Document Test

## 65. Example

Add nested objects and arrays.

Repeat the same measurements.

------------------------------------------------------------------------

# Part 62 --- Large Document Test

## 66. Controlled

Use a bounded large synthetic document.

Observe:

```text
P99
network
memory
client CPU
```

Stop at predefined safety limits.

------------------------------------------------------------------------

# Part 63 --- Partial vs Whole Update Test

## 67. Compare

For the same document:

```text
replace entire document
update one path
```

Record latency and network/application cost.

Start each trial from equivalent fixtures. If comparing a path change to a whole-document rewrite, account for the application read, parse and serialization needed to construct the replacement. Verify both variants preserve unrelated fields and the intended deadline.

------------------------------------------------------------------------

# Part 64 --- Search-Indexed Write Test

## 68. Where Used

Compare write behavior:

```text
without Search index
with required Search index
```

Do not interpret the difference as a RedisJSON defect; indexing adds
work.

------------------------------------------------------------------------

# Part 65 --- TTL Test

## 69. Validate

Create a document with a short lab TTL.

Update paths.

Verify expected TTL behavior after each operation.

------------------------------------------------------------------------

# Part 66 --- Schema Compatibility Lab

## 70. Test

Create:

```text
schema v1
schema v2
```

Run old and new synthetic readers.

Document compatibility failures.

------------------------------------------------------------------------

# Part 67 --- Concurrent Update Lab

## 71. Test

Run two workers updating different fields.

Compare:

```text
whole-document rewrite
path-level update
```

Observe lost-update behavior.

Use a barrier so both workers read the same version before either writes. Have A change status and B change city. With stale whole replacements, the last writer can discard the first change. With independent path updates, verify both values survive. Repeat the test with both workers updating the same path to demonstrate why revision checks remain necessary.

------------------------------------------------------------------------

# Part 68 --- Memory Lab

## 72. Measure

For 100, 1,000, and 10,000 representative lab documents, record:

```text
Redis memory
average per document
growth
```

Use an isolated environment.

------------------------------------------------------------------------

# Part 69 --- Hot Document Lab

## 73. Test

Concentrate requests on one synthetic document.

Observe:

```text
shard CPU
P99
network
```

------------------------------------------------------------------------

# Part 70 --- Failure Scenario 1

## 74. Invalid JSON

Send malformed JSON.

Expected:

```text
command fails
application classifies validation error
no retry storm
```

------------------------------------------------------------------------

# Part 71 --- Failure Scenario 2

## 75. Missing Path

On the section 10 document after section 18, read `$.address.state`. Expect an empty matches array. Then try to read an unused key and distinguish its null reply. A missing intermediate parent is different from a missing leaf when setting a path. Check the returned status and re-read before reporting success.

------------------------------------------------------------------------

# Part 72 --- Failure Scenario 3

## 76. Type Mismatch

Use the existing string field to test numeric mismatch on an isolated fixture.

```redis
JSON.NUMINCRBY tutorial:chapter55:profile:1001 '$.name' 1
JSON.GET tutorial:chapter55:profile:1001 '$.name'
```

For this JSONPath, expect a decoded numeric-operation result of `[null]` and an unchanged name of `["Ava"]`. A command can return successfully even though no number changed. For paths matching multiple values, inspect every result because valid numeric locations can change alongside nonnumeric matches.

------------------------------------------------------------------------

# Part 73 --- Failure Scenario 4

## 77. Oversized Document

Create a bounded large synthetic document.

Validate latency, memory, and alerting.

------------------------------------------------------------------------

# Part 74 --- Failure Scenario 5

## 78. Unbounded Array

Simulate growth in a lab.

Validate detection and size controls.

------------------------------------------------------------------------

# Part 75 --- Failure Scenario 6

## 79. Schema Change

Change a field type.

Run an old client.

Validate compatibility controls.

------------------------------------------------------------------------

# Part 76 --- Failure Scenario 7

## 80. Concurrent Whole Rewrite

Use two workers.

Demonstrate lost-update risk.

------------------------------------------------------------------------

# Part 77 --- Failure Scenario 8

## 81. TTL Surprise

Update a short-lived document and verify whether the intended TTL
remains.

------------------------------------------------------------------------

# Part 78 --- Failure Scenario 9

## 82. Search Schema Mismatch

Where Search is available, create a controlled mismatch between document
field assumptions and index/query expectations.

Validate detection.

------------------------------------------------------------------------

# Part 79 --- Failure Scenario 10

## 83. Memory Pressure

Load bounded synthetic JSON documents until an approved lab threshold.

Validate alerts and stop conditions before unsafe exhaustion.

------------------------------------------------------------------------

# Part 80 --- Troubleshooting Matrix

## 84. Common Problems

| Symptom | Check first |
|---|---|
| Slow JSON command | Document size, path matches, serialization and shard CPU |
| High memory | Key samples, indexes, replicas and allocator overhead |
| Lost fields | Stale whole-object writes, schema versions and conflicts |
| Wrong expiry | Compare absolute deadlines before and after each write |
| Old reader fails | Field types and response shape |
| Search misses | Key presence, prefix, path, alias, schema and indexing status |
| Slow writes | Match count, indexing and persistence overlap |
| Growing array | Append retries, bounds and retention |
| High application CPU | Deserialization, validation and compression |
| One busy shard | Hot document and key distribution |

------------------------------------------------------------------------

# Part 81 --- Runbook 1: Document Design Review

## 85. Procedure

```text
1. Identify use case.
2. Classify source of truth.
3. Define key boundary.
4. Define document schema.
5. Define size limit.
6. Define TTL.
7. Define update pattern.
8. Define Search fields.
9. Define concurrency.
10. Approve.
```

------------------------------------------------------------------------

# Part 82 --- Runbook 2: Large Document

## 86. Procedure

```text
1. Measure document size.
2. Measure MEMORY USAGE.
3. Identify growing fields.
4. Identify read/write pattern.
5. Split unbounded data if needed.
6. Validate Search impact.
7. Benchmark revised model.
8. Monitor recurrence.
```

------------------------------------------------------------------------

# Part 83 --- Runbook 3: Schema Change

## 87. Procedure

```text
1. Inventory current versions.
2. Identify client compatibility.
3. Identify Search impact.
4. Deploy compatible readers.
5. Migrate documents.
6. Validate.
7. Deploy new writers.
8. Retire old schema support.
```

------------------------------------------------------------------------

# Part 84 --- Runbook 4: TTL Issue

## 88. Procedure

```text
1. Record expected TTL.
2. Inspect actual TTL.
3. Identify write/update path.
4. Reproduce in lab.
5. Correct TTL logic.
6. Validate invalidation.
7. Test expiration.
8. Monitor.
```

------------------------------------------------------------------------

# Part 85 --- Runbook 5: Lost Update

## 89. Procedure

```text
1. Identify conflicting writers.
2. Determine whole vs path update.
3. Inspect stale read-modify-write.
4. Define atomicity requirement.
5. Implement version/atomic pattern.
6. Load test.
7. Validate correctness.
8. Monitor conflicts.
```

------------------------------------------------------------------------

# Part 86 --- Runbook 6: Search Integration Failure

## 90. Procedure

```text
1. Validate document exists.
2. Validate key prefix.
3. Validate JSON field/path.
4. Validate Search schema.
5. Validate field type.
6. Inspect indexing/query state.
7. Test representative query.
8. Record fix.
```

------------------------------------------------------------------------

# Part 87 --- Runbook 7: Memory Growth

## 91. Procedure

```text
1. Measure key count.
2. Measure document sizes.
3. Measure TTL distribution.
4. Inspect unbounded arrays/objects.
5. Inspect Search index growth.
6. Calculate growth rate.
7. Apply retention/model fix.
8. Validate headroom.
```

------------------------------------------------------------------------

# Part 88 --- Runbook 8: RedisJSON Performance

## 92. Procedure

```text
1. Classify operation.
2. Measure P99.
3. Measure document size.
4. Compare path vs whole access.
5. Inspect shard CPU/network.
6. Inspect client serialization.
7. Inspect Search/persistence impact.
8. Benchmark remediation.
```

------------------------------------------------------------------------

# Part 89 --- Data Model Template

## 93. Record

```text
Document:
Key pattern:
Owner:
Source of truth:
Schema version:
Expected count:
Average size:
P99 size:
Maximum size:
TTL:
Update pattern:
Concurrency:
Search indexes:
Sensitive fields:
Growth:
```

------------------------------------------------------------------------

# Part 90 --- Schema Change Template

## 94. Record

```text
Current schema:
Target schema:
Field changes:
Type changes:
Old-client compatibility:
New-client compatibility:
Search impact:
Migration:
Rollback:
Validation:
```

------------------------------------------------------------------------

# Part 91 --- Production Acceptance

## 95. Data Model

-   [ ] RedisJSON use case justified;
-   [ ] key/document boundary defined;
-   [ ] source-of-truth role defined;
-   [ ] schema documented;
-   [ ] size limits defined;
-   [ ] unbounded arrays avoided;
-   [ ] sensitive data reviewed.

## 96. Lifecycle

-   [ ] TTL documented;
-   [ ] TTL update behavior tested;
-   [ ] invalidation defined;
-   [ ] schema evolution defined;
-   [ ] rolling compatibility tested;
-   [ ] migration/rollback defined.

## 97. Concurrency

-   [ ] writers identified;
-   [ ] whole-rewrite risk reviewed;
-   [ ] path updates used where appropriate;
-   [ ] version/atomicity strategy defined where needed;
-   [ ] multi-key atomicity requirements documented.

## 98. Search

-   [ ] only required fields indexed;
-   [ ] prefixes defined;
-   [ ] schema coordinated with documents;
-   [ ] indexed write cost tested;
-   [ ] Search validation completed.

## 99. Performance

-   [ ] P50/P95/P99 document sizes measured;
-   [ ] `MEMORY USAGE` sampled;
-   [ ] path vs whole read tested;
-   [ ] partial vs whole update tested;
-   [ ] large document tested;
-   [ ] hot document tested;
-   [ ] memory growth forecasted.

## 100. Operations

-   [ ] RedisJSON metrics monitored;
-   [ ] application metrics monitored;
-   [ ] ten failure scenarios completed;
-   [ ] eight runbooks reviewed;
-   [ ] capacity headroom validated;
-   [ ] cleanup tested.

------------------------------------------------------------------------

# 101. Knowledge Validation

1.  When is RedisJSON preferable to an opaque JSON string?
2.  Why should one giant JSON document usually be avoided?
3.  What does `JSON.SET` do?
4.  Why use path-level reads?
5.  Why use partial updates?
6.  Why should arrays be bounded?
7.  Why measure actual Redis memory?
8.  How can whole-document reads affect network cost?
9.  At what level does Redis TTL apply?
10. Why can different field lifetimes require separate keys?
11. Does RedisJSON solve cache invalidation?
12. Why classify Redis as cache vs authoritative state?
13. Why can schema evolution break clients?
14. Why are field type changes risky?
15. Why must rolling deployments consider old and new clients?
16. What is a lost update?
17. How can path updates reduce lost-update risk?
18. When is a version field useful?
19. Does one JSON document make a multi-key business operation atomic?
20. How does Redis Search relate to JSON?
21. Why avoid indexing every field?
22. Why coordinate Search and document schema changes?
23. Why centralize raw RedisJSON commands?
24. What is double encoding?
25. Why distinguish missing from null?
26. Why define date representation explicitly?
27. Why avoid large binary blobs in JSON?
28. Which RedisJSON metrics should be monitored?
29. Why benchmark Search-indexed writes separately?
30. What must pass before a RedisJSON model is production-ready?

------------------------------------------------------------------------

# 102. Hands-On Acceptance Checklist

-   [ ] Created Chapter 55 JSON document.
-   [ ] Read whole document.
-   [ ] Read nested path.
-   [ ] Updated one path.
-   [ ] Updated nested object.
-   [ ] Performed numeric operation.
-   [ ] Appended array value.
-   [ ] Measured array length.
-   [ ] Deleted a path.
-   [ ] Measured `MEMORY USAGE`.
-   [ ] Applied and validated TTL.
-   [ ] Tested TTL after updates.
-   [ ] Compared whole vs path reads.
-   [ ] Compared whole rewrite vs path update.
-   [ ] Created small/medium/large documents.
-   [ ] Tested schema v1/v2.
-   [ ] Tested old/new client compatibility.
-   [ ] Tested concurrent updates.
-   [ ] Tested hot document.
-   [ ] Tested invalid JSON.
-   [ ] Tested missing path.
-   [ ] Tested type mismatch.
-   [ ] Tested bounded large document.
-   [ ] Tested unbounded-growth detection.
-   [ ] Tested schema type change.
-   [ ] Tested TTL surprise.
-   [ ] Tested Search integration where available.
-   [ ] Tested memory-pressure stop conditions.
-   [ ] Completed ten failure scenarios.
-   [ ] Completed eight production runbooks.
-   [ ] Completed production acceptance.

------------------------------------------------------------------------

# 103. Cleanup

Stop load generators and test clients. Verify the cluster, database UID and manifest before any cleanup. If this run created the section 48 index, use its authorized operator to remove only that index.

```redis
FT.DROPINDEX idx:chapter55:profiles
```

Omit DD so that dropping the index leaves underlying documents intact. Skip this command if ownership is uncertain or the Search lab was skipped. Let expiring document fixtures expire. Reconcile any remaining persistent keys against the manifest and use the approved cleanup process. Do not infer ownership from a prefix alone. Retire dedicated test credentials and dashboards after verifying normal service health.

------------------------------------------------------------------------

# 104. Key Takeaways

1.  RedisJSON is useful when structured document operations add value.
2.  JSON source data alone is not a reason to use RedisJSON.
3.  Document boundaries should match lifecycle and access patterns.
4.  Avoid giant shared documents.
5.  Path-level reads can reduce unnecessary transfer.
6.  Partial updates can reduce application work and overwrite risk.
7.  Arrays and nested objects must remain bounded.
8.  Measure actual Redis memory, not only raw JSON bytes.
9.  TTL applies to the Redis key/document rather than independently to
    each field.
10. Different field lifetimes may require separate keys.
11. RedisJSON does not solve cache invalidation.
12. Source-of-truth classification determines durability and recovery
    requirements.
13. Schema changes require application compatibility planning.
14. Field type changes should be treated as migrations.
15. Rolling deployments can expose old and new clients simultaneously.
16. Whole-document read-modify-write can create lost updates.
17. Path updates reduce but do not eliminate concurrency concerns.
18. Multi-key operations require separate atomicity design.
19. Redis Search indexing adds memory and write work.
20. Index only fields needed by actual queries.
21. Search schema and JSON schema must evolve together.
22. Serialization, payload size, and client CPU are part of performance.
23. Large documents affect network, replication, backup, and migration.
24. Production monitoring should include document-size and schema
    behavior.
25. RedisJSON production readiness requires correctness, compatibility,
    capacity, observability, and failure testing together.

------------------------------------------------------------------------

# 105. References

Validate commands, JSONPath behavior, indexing integration, and client
APIs against the exact deployed Redis/Redis Enterprise version and
current official Redis documentation.

- [JSON.SET](https://redis.io/docs/latest/commands/json.set/)
- [JSON.GET](https://redis.io/docs/latest/commands/json.get/)
- [JSON.DEL](https://redis.io/docs/latest/commands/json.del/)
- [JSON.NUMINCRBY](https://redis.io/docs/latest/commands/json.numincrby/)
- [JSON.ARRAPPEND](https://redis.io/docs/latest/commands/json.arrappend/)
- [JSON.ARRLEN](https://redis.io/docs/latest/commands/json.arrlen/)
- [JSON.TYPE](https://redis.io/docs/latest/commands/json.type/)
- [MEMORY USAGE](https://redis.io/docs/latest/commands/memory-usage/)
- [PEXPIRETIME](https://redis.io/docs/latest/commands/pexpiretime/)
- [EXPIRE](https://redis.io/docs/latest/commands/expire/)
- [FT.CREATE](https://redis.io/docs/latest/commands/ft.create/)
- [FT.SEARCH](https://redis.io/docs/latest/commands/ft.search/)
- [FT.DROPINDEX](https://redis.io/docs/latest/commands/ft.dropindex/)
- [FT.INFO](https://redis.io/docs/latest/commands/ft.info/)
- [JSONPath syntax](https://redis.io/docs/latest/develop/data-types/json/path/)
- [Redis transactions](https://redis.io/docs/latest/develop/using-commands/transactions/)
- [Indexing JSON documents](https://redis.io/docs/latest/develop/ai/search-and-query/indexing/)
- [redis-py pipelines and transactions](https://redis.io/docs/latest/develop/clients/redis-py/transpipe/)

# Next Chapter

[Chapter 56 — Redis Enterprise Search & Query Architecture, Indexing & Operations](./56-redis-enterprise-search-query-architecture-indexing-operations.md)

Chapter 56 will cover Search architecture, JSON/hash indexing, schema
design, prefixes, field types, text/tag/numeric/geo fields, query
patterns, index creation and lifecycle, write amplification, memory,
query correctness, index rebuilds, client integration, observability,
failure scenarios, troubleshooting, runbooks, and production acceptance.
