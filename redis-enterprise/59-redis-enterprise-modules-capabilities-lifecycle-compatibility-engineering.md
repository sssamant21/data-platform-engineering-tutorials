# Chapter 59 — Redis Enterprise Modules / Capabilities Lifecycle & Compatibility Engineering

[← Previous · 58](58-redis-enterprise-vector-search-performance-capacity-retrieval-quality-engineering.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 60 →](60-redis-enterprise-auto-tiering-flex-architecture-operations.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 10 — Migration, Data Services & Advanced Capabilities\
**Level:** Advanced → Production Platform Engineering\
**Audience:** SREs, DBREs, Platform Engineers, Redis Administrators,
Developers, Application Architects, Change Managers\
**Lab type:** Capability inventory, dependency mapping, compatibility
matrices, enablement, upgrade qualification, mixed-version testing,
backup/restore validation, migration portability, deprecation
management, rollback, observability, failure injection, troubleshooting,
runbooks, and production acceptance

------------------------------------------------------------------------

# 1. Objective

Redis applications can depend on more than core key/value commands.

A production workload may rely on capabilities such as:

``` text
JSON
Search / Query
Vector Search
probabilistic structures
time-series capabilities
other product/version-specific features
```

The important operational question is not only:

``` text
Does the feature work?
```

It is:

``` text
Is the entire dependency chain compatible,
recoverable, observable, upgradeable, and supportable?
```

A useful model is:

``` text
application
   |
client SDK
   |
commands / data structures
   |
Redis capability
   |
Redis database version
   |
Redis Enterprise software
   |
backup / restore / replication / migration
   |
infrastructure
```

By the end of this chapter, you should be able to:

-   inventory application Redis capabilities.
-   distinguish core-command and advanced-capability dependencies.
-   create a compatibility matrix.
-   map client and server dependencies.
-   qualify feature enablement.
-   test upgrades and mixed-version states.
-   validate persistence and backup/restore behavior.
-   validate HA/DR behavior.
-   assess migration portability.
-   manage deprecations.
-   design rollback.
-   create capability regression suites.
-   troubleshoot compatibility incidents.
-   define production runbooks and acceptance gates.

------------------------------------------------------------------------

# 2. Core Production Principle

Record the Redis Software cluster build separately from the Redis version running each database. The cluster provides a set of database versions. Each database has its own data types, enabled capabilities, configuration and clients. A cluster upgrade and a database upgrade require separate checks.

For databases before Redis 8, capture separately versioned modules, including versions installed on the cluster and enabled on each database. For Redis 8 and later, the bundled Search, JSON, time series and probabilistic capabilities follow the Redis database release. Verify availability on the actual database type. Vector fields and KNN queries depend on Search. They also require a compatible index and client encoder.

This chapter covers self-managed Redis Software. Check the relevant service or operator documentation for Redis Cloud or Kubernetes deployments.

------------------------------------------------------------------------

# Part 1 --- Capability Inventory

## 3. Start With Usage

Inventory what applications actually use.

Examples:

``` text
GET / SET
HASH
LIST
SET / ZSET
Streams
Pub/Sub
JSON
Search
Vector Search
transactions
Lua / functions where applicable
```

------------------------------------------------------------------------

# Part 2 --- Why Inventory Matters

## 4. Hidden Dependency

An application may appear to use "Redis" but actually require:

``` text
JSON.SET
FT.SEARCH
vector index support
```

A target environment supporting only the application's simple cache
commands would be insufficient.

------------------------------------------------------------------------

# Part 3 --- Command Discovery

## 5. Sources

Build inventory from:

``` text
application code
client wrappers
APM/tracing
command statistics
runbooks
deployment manifests
integration tests
developer interviews
```

No single source is always complete.

In Cluster Manager, record the cluster build, database ID, actual Redis version, topology and enabled capabilities. Under Cluster → Configuration, check available Redis database versions. An authorized operator can also inspect `supported_database_versions` on each node in the management API response to `GET /nodes`. This lists available versions. Confirm the running version on the database itself. Reconcile the inventory with application traces and configuration, including infrequent recovery jobs. Redact credentials, customer data and query payloads.

------------------------------------------------------------------------

# Part 4 --- Data Structure Inventory

## 6. Record

``` text
STRING
HASH
LIST
SET
ZSET
STREAM
JSON
other supported structures
```

Also record whether the application can rebuild the data.

------------------------------------------------------------------------

# Part 5 --- Capability Classification

## 7. Example

| Capability | Application use | Example criticality | Evidence to collect |
| --- | --- | --- | --- |
| Core strings | Session lookup | Critical | Value and expiration behavior |
| Streams | Event processing | Critical | Pending ownership, redelivery and acknowledgement |
| JSON | Profile documents | High | Expected path and decoded shape |
| Search | Product lookup | High | Schema and known result IDs |
| Vector search | Semantic retrieval | High | Scoped KNN results and recall |

------------------------------------------------------------------------

# Part 6 --- Ownership

## 8. Assign

For each capability define:

``` text
application owner
platform owner
operational owner
upgrade approver
```

Avoid dependencies with no clear owner.

------------------------------------------------------------------------

# Part 7 --- Compatibility Matrix

## 9. Minimum

Track:

``` text
Redis Enterprise version
Redis database/version compatibility
capability
client SDK
application version
```

------------------------------------------------------------------------

# Part 8 --- Example Matrix

## 10. Template

Use a separate row per deployment state and capability. These examples have no deployment evidence yet.

| Consumer | State | Required behavior | Support evidence | Lab evidence | Decision |
| --- | --- | --- | --- | --- | --- |
| Profile API | Current client on target DB | JSONPath scalar decoded from an array | Pending | Pending | Hold |
| Catalog | New client on target DB | Search returns expected IDs | Pending | Pending | Hold |
| Retrieval | Recovery site | Authorized KNN results | Pending | Pending | Hold |

Attach the exact versions in section 98, database type, enabled capability versions, protocol, ACL identity, support URL with review date and reproducible test record. Mark an unsupported combination blocked. Missing evidence stays pending. Only approve the tested combination when every required check passes.

------------------------------------------------------------------------

# Part 9 --- Do Not Infer Compatibility

## 11. Rule

Do not assume:

``` text
newer server
=
all old application behavior unchanged
```

or:

``` text
new client
=
compatible with every server feature
```

Validate supported combinations.

------------------------------------------------------------------------

# Part 10 --- Official Support Matrix

## 12. Source of Truth

Use current official Redis/Redis Enterprise documentation for:

``` text
supported versions
feature availability
upgrade paths
known limitations
deprecations
```

Do not use tutorial examples as a substitute for vendor support policy.

Consult the [module lifecycle](https://redis.io/docs/latest/operate/rs/installing-upgrading/modules-lifecycle/) and [database enablement rules](https://redis.io/docs/latest/operate/rs/installing-upgrading/modules/). For Redis 8 databases, the documented automatic defaults include Search, JSON, time series and probabilistic capabilities for RAM-only databases, and JSON and probabilistic capabilities for Flex. New Redis 8 Active-Active databases enable Search and JSON by default. Upgrading an existing Active-Active database to Redis 8 does not automatically enable them. Defaults describe initial configuration. Verify optional features, regional configuration and command restrictions against the specific release.

------------------------------------------------------------------------

# Part 11 --- Client Compatibility

## 13. More Than Connectivity

A client can connect successfully but still fail on:

``` text
command support
response parsing
cluster/topology behavior
TLS/auth
Search responses
JSON paths
vector binary encoding
```

------------------------------------------------------------------------

# Part 12 --- Client Regression Suite

## 14. Test

For each application client:

``` text
connect
authenticate
read
write
pipeline
transaction where used
JSON where used
Search where used
Vector where used
failover/reconnect
```

------------------------------------------------------------------------

# Part 13 --- Framework Abstraction

## 15. Risk

Application frameworks may wrap Redis clients.

Record both:

``` text
framework version
underlying Redis client version
```

when relevant.

------------------------------------------------------------------------

# Part 14 --- Capability Enablement

## 16. Change

Enabling or adopting a new capability is a production change.

Before enablement define:

``` text
business use case
version support
capacity
security
backup/recovery
monitoring
rollback
```

Distinguish three decisions. Establish whether the platform supports the capability, verify its database configuration, then grant the application only the required operations. Use the supported management workflow for the release. Keep installation and administration out of application startup. Check the actual configuration again before activating the application feature.

------------------------------------------------------------------------

# Part 15 --- Feature Readiness

## 17. Gate

Ask:

``` text
Is it supported?
Is the client compatible?
Is capacity sufficient?
Is it backed up?
Can it fail over?
Can it be restored?
Can it be migrated?
Can it be monitored?
```

------------------------------------------------------------------------

# Part 16 --- Lab Namespace

## 18. Safety

Use an empty, exclusively reserved, disposable lab database with synthetic data. Verify the cluster ID, database ID, endpoint and port against approved inventory. Record the server build, client version and response protocol. Use authenticated interactive redis-cli sessions with TLS, CA and hostname verification and the approved secret prompt. Apply client certificates where required. Keep credentials out of transcripts.

Reserve the prefix `tutorial:chapter59:` and index name `idx:tutorial:chapter59:profile`. Verify absence of existing keys, indexes and aliases before writing. Stop on conflicts or ambiguous ownership. Record each successful create. Run one command per line, separating the index administrator, fixture writer and application reader. Use a dedicated stream consumer identity where needed.

Only run supported tests. A missing required capability blocks the candidate. Document genuinely unused features as out of scope. Stop on unexpected replies. Reuse the same fixture IDs on isolated comparison targets. For a database upgraded in place, inspect surviving data before creating any new fixture.

------------------------------------------------------------------------

# Part 17 --- Core Baseline Test

## 19. Example

```redis
SET tutorial:chapter59:core ok NX
GET tutorial:chapter59:core
```

Require OK from the writer and the string `ok` from the reader. A null SET reply indicates a collision. Stop even if the existing value looks right. This checks basic string access.

------------------------------------------------------------------------

# Part 18 --- JSON Capability Test

## 20. Where Supported

```redis
JSON.SET tutorial:chapter59:profile:1 $ '{"status":"ok","name":"Ada"}' NX
JSON.GET tutorial:chapter59:profile:1 $.status
```

Require OK, then parse the returned JSON. The JSONPath expression selects one value and produces `["ok"]`. Test the application decoder with the actual library and protocol. A legacy path can produce a different shape. If the write succeeds but the path is empty, inspect the stored document and schema before changing permissions.

------------------------------------------------------------------------

# Part 19 --- Search Capability Test

## 21. Where Supported

This exercise requires both JSON and Search with dialect 2. For a HASH-only workload, use the independent HASH exercise in [Chapter 56](56-redis-enterprise-search-query-architecture-indexing-operations.md) in a separate lab.

```redis
FT.CREATE idx:tutorial:chapter59:profile ON JSON PREFIX 1 tutorial:chapter59:profile: SCHEMA $.status AS status TAG $.name AS name TEXT
FT.INFO idx:tutorial:chapter59:profile
```

Require OK for creation. Under the index administrator, poll FT.INFO every two seconds for up to one minute in this tiny lab. Verify source type, prefix, both aliases, completed indexing, one document and zero indexing failures. Stop if the deadline expires. Now use the application reader.

```redis
FT.SEARCH idx:tutorial:chapter59:profile "@status:{ok}" NOCONTENT LIMIT 0 2 DIALECT 2
FT.SEARCH idx:tutorial:chapter59:profile "@status:{missing}" NOCONTENT LIMIT 0 2 DIALECT 2
```

The first result must contain only `tutorial:chapter59:profile:1`. The second must be empty. Keep the index for upgrade and restore checks. A successful JSON read alone leaves this dependency untested.

------------------------------------------------------------------------

# Part 20 --- Vector Capability Test

## 22. Where Supported

Run [Chapter 57’s filtered KNN lab](57-redis-enterprise-vector-search-embeddings-semantic-retrieval-engineering.md) in a separately reserved environment. Require a 16-byte FLOAT32 query for four dimensions, IDs 1 and 2 in order, distances near 0 and 0.0061163, and exclusion of the other tenant’s exact match. Record the encoder and index generation. Use the production dimension and representative evaluation data for performance qualification. Follow that chapter’s cleanup separately.

------------------------------------------------------------------------

# Part 21 --- Streams Capability Test

## 23. Where Used

Use a new stream with a fixed ID so the expected pending and acknowledged states are reproducible. Only run this sequence once on the empty lab stream.

```redis
XADD tutorial:chapter59:events 1-0 kind created
XGROUP CREATE tutorial:chapter59:events lab 0-0
XREADGROUP GROUP lab worker1 COUNT 1 STREAMS tutorial:chapter59:events >
XPENDING tutorial:chapter59:events lab
```

Expect ID `1-0`, group creation OK, then the event and one pending entry owned by worker1. Record this checkpoint if the recovery contract includes pending work. Stop worker1. When XAUTOCLAIM is supported, wait at least one second and use worker2.

```redis
XAUTOCLAIM tutorial:chapter59:events lab worker2 1000 0-0 COUNT 1
XPENDING tutorial:chapter59:events lab
XACK tutorial:chapter59:events lab 1-0
XPENDING tutorial:chapter59:events lab
XRANGE tutorial:chapter59:events - + COUNT 1
```

Confirm transfer of `1-0` to worker2 before acknowledging. Simulate successful idempotent processing first. Require one acknowledgement, zero pending entries and the original event still in the stream. The 1,000 ms idle threshold is for this stopped-consumer exercise. For applications using another recovery mechanism, qualify that path separately. Inspect the client’s claim response shape on each version.

------------------------------------------------------------------------

# Part 22 --- Transaction Test

## 24. Where Used

Use two independent writer connections to the lab. On connection A run the first two lines and pause.

```redis
WATCH tutorial:chapter59:core
GET tutorial:chapter59:core
```

Require `ok` from GET. On B issue `SET tutorial:chapter59:core changed XX` and require OK. On the same connection A, without reconnecting, run the following.

```redis
MULTI
SET tutorial:chapter59:core queued XX
EXEC
GET tutorial:chapter59:core
```

Expect OK, QUEUED, an aborted transaction (null EXEC reply) and `changed`. A client wrapper may surface the abort as an exception. Restore the fixture on B with `SET tutorial:chapter59:core ok XX` and verify the value. WATCH detects intervening changes. Runtime command errors inside an executing transaction do not roll back earlier successful commands.

------------------------------------------------------------------------

# Part 23 --- Lua / Server-Side Logic

## 25. Where Used

Inventory:

``` text
scripts/functions
keys touched
runtime assumptions
return types
```

Test against target versions.

Distinguish cached scripts invoked by EVALSHA from deployed function libraries. Check the application’s script reload behavior after cache loss and inventory library names and versions for recovery. Use an isolated fixture to exercise recovery without flushing a shared script cache.

------------------------------------------------------------------------

# Part 24 --- Persistence Dependency

## 26. Classify

For each capability/data family define whether data is:

``` text
disposable cache
rebuildable derived data
durable application state
```

This determines recovery requirements.

------------------------------------------------------------------------

# Part 25 --- Backup Contract

## 27. Define

For durable/recovery-required data, specify:

``` text
what is backed up
frequency
retention
encryption
restore procedure
validation
```

------------------------------------------------------------------------

# Part 26 --- Restore Validation

## 28. Not Key Count Only

After restore validate capability behavior.

Examples:

``` text
JSON paths work
Search queries return expected results
vector retrieval works
Streams state is correct
```

Use a checkpoint captured before the backup. Run read-only checks before any fixture setup can hide loss. For the completed lab, expect the core string `ok`, the JSONPath result `["ok"]`, a single matching profile, the event `1-0` and the recorded consumer-group state. Inspect group existence with `XINFO GROUPS tutorial:chapter59:events`. A missing group differs from an existing group with zero pending entries. Compare TTLs against elapsed time for expiring application samples.

------------------------------------------------------------------------

# Part 27 --- Search Recovery

## 29. Validate

Recovery acceptance should include:

``` text
source documents
index definitions/state
query correctness
```

using behavior supported by the deployed version.

------------------------------------------------------------------------

# Part 28 --- Vector Recovery

## 30. Validate

Test:

``` text
vector fields
index schema
KNN query
metadata filters
quality sample
```

------------------------------------------------------------------------

# Part 29 --- Streams Recovery

## 31. Validate

Where business-critical:

``` text
stream entries
consumer groups
pending entries
acknowledgement behavior
```

must meet the recovery contract.

------------------------------------------------------------------------

# Part 30 --- HA Compatibility

## 32. Failover

A capability must work through the deployment's HA model.

Test:

``` text
core reads/writes
JSON
Search
Vector
Streams
```

that are actually production-critical.

------------------------------------------------------------------------

# Part 31 --- Client Failover

## 33. Measure

During failover record:

``` text
connection errors
retry
reconnect
P99
recovery time
duplicate effects
```

------------------------------------------------------------------------

# Part 32 --- DR Compatibility

## 34. Remote Recovery

A DR environment must support the same required capability contract.

Do not discover during disaster recovery that the target environment
lacks a required feature/version.

------------------------------------------------------------------------

# Part 33 --- Active-Active / Geo Features

## 35. Validate Separately

Not every data type or capability necessarily has identical behavior in
every geo-distributed topology/version.

Validate the exact supported matrix and application semantics.

------------------------------------------------------------------------

# Part 34 --- Upgrade Dependency Map

## 36. Before Upgrade

Record:

``` text
current platform version
target platform version
database versions
capabilities
client versions
application versions
```

------------------------------------------------------------------------

# Part 35 --- Upgrade Release Review

## 37. Read

Review official:

``` text
release notes
upgrade guidance
breaking changes
deprecations
known issues
```

for every relevant version hop.

Verify each cluster hop against the supported upgrade paths. Record required intermediate releases, per-node prerequisites and supported database versions throughout. Check the database upgrade separately. Select and document the intended Redis version explicitly where supported, since the release default can differ from the newest bundled version. Verify actual database versions and capability settings after each step. Use the dedicated Active-Active procedure for participating clusters.

------------------------------------------------------------------------

# Part 36 --- Upgrade Lab

## 38. Reproduce Production Capability Set

A useful upgrade lab should contain representative:

``` text
core keys
Streams
JSON
Search
Vector
scripts
```

only for features actually used.

------------------------------------------------------------------------

# Part 37 --- Pre-Upgrade Baseline

## 39. Record

``` text
functional test results
P99
memory
CPU
Search result set
vector recall sample
stream state
```

------------------------------------------------------------------------

# Part 38 --- Post-Upgrade Validation

## 40. Compare

Run the same suite after upgrade.

Classify differences:

``` text
expected
benign
performance regression
functional regression
data incompatibility
```

First replay non-mutating checks against the original checkpoint. Then run the write suite in a separate clean namespace. Compare decoded values, error classes and authorized result sets before comparing latency. Preserve the original failure if a rebuild or configuration repair is required.

------------------------------------------------------------------------

# Part 39 --- Mixed-Version State

## 41. Maintenance Window

During rolling changes, the environment may temporarily contain mixed
software versions where supported.

Validate only states explicitly supported by vendor guidance.

Do not intentionally create unsupported mixed-version combinations.

------------------------------------------------------------------------

# Part 40 --- Mixed Client Versions

## 42. Rolling Application Deployment

Old and new application/client versions may run simultaneously.

Test both against the target Redis environment.

------------------------------------------------------------------------

# Part 41 --- Schema Compatibility

## 43. JSON/Search

An application upgrade may change:

``` text
JSON field
JSONPath
Search field
field type
index name
```

Server compatibility alone does not guarantee application compatibility.

------------------------------------------------------------------------

# Part 42 --- Vector Model Compatibility

## 44. Separate Contract

Vector workloads also depend on:

``` text
embedding model
dimension
numeric type
distance metric
```

Treat these as application-data compatibility dependencies.

------------------------------------------------------------------------

# Part 43 --- Migration Portability

## 45. Inventory

Before moving environments/providers/clusters, determine whether the
target supports:

``` text
commands
data structures
capabilities
index definitions
persistence behavior
HA behavior
```

------------------------------------------------------------------------

# Part 44 --- Data Copy Is Not Enough

## 46. Example

Copying source keys without recreating or validating:

``` text
Search index
vector index
capability configuration
```

can leave the application nonfunctional.

------------------------------------------------------------------------

# Part 45 --- Migration Acceptance

## 47. Validate

``` text
key count/sample
data types
TTL
JSON
Search
Vector
Streams
scripts
client behavior
performance
```

as applicable.

------------------------------------------------------------------------

# Part 46 --- Downgrade / Rollback

## 48. High Risk

Separate application rollback from platform recovery. Reverting a feature flag can route traffic back only while the previous client, schema and data still work. Never assume an in-place downgrade is available. Obtain release-specific support evidence. If reversal is unavailable, rehearse a compatible clean restore or migration and reconciliation of writes since the checkpoint before approving the change.

------------------------------------------------------------------------

# Part 47 --- Rollback Gate

## 49. Before Change

Document:

``` text
rollback supported?
rollback deadline?
backup required?
restore required?
data written after upgrade?
client compatibility?
```

------------------------------------------------------------------------

# Part 48 --- Point of No Return

## 50. Explicit

Some changes may create a point after which rollback requires
restore/migration rather than simple software reversal.

Identify it before the change.

For example, before the first write readable only by the new client, either verify a backward-compatible representation or stop the rollout. After that write, fence incompatible writers and reconcile by source version before switching readers back.

------------------------------------------------------------------------

# Part 49 --- Deprecation Management

## 51. Inventory

Track:

``` text
deprecated command
deprecated API
deprecated configuration
deprecated capability/version
```

------------------------------------------------------------------------

# Part 50 --- Deprecation Lifecycle

## 52. Process

``` text
detect
assign owner
identify consumers
define replacement
test
migrate
verify
remove
```

------------------------------------------------------------------------

# Part 51 --- Client Deprecations

## 53. Watch

A client SDK may deprecate:

``` text
method
connection option
response type
API abstraction
```

even when the server command remains available.

------------------------------------------------------------------------

# Part 52 --- Feature Flags

## 54. Useful Pattern

Where application architecture allows, a feature flag can help control
adoption of a new Redis capability.

Example:

``` text
search_v2_enabled
```

This can improve canary and rollback control.

------------------------------------------------------------------------

# Part 53 --- Canary

## 55. Reduce Risk

Canary:

``` text
small application traffic
small tenant group
small workload percentage
```

before broad rollout.

------------------------------------------------------------------------

# Part 54 --- Dual Read

## 56. Validation Pattern

For selected migrations:

``` text
read old path
read new path
compare
```

without making both authoritative.

Use carefully to control extra load.

------------------------------------------------------------------------

# Part 55 --- Shadow Query

## 57. Search / Vector

Send a copy of representative queries to the new index/capability
without serving its results to users.

Compare:

``` text
correctness
latency
errors
```

Use read-only traffic under the same tenant authorization and retention rules. Cap the sample rate, redact payloads, compare sorted IDs where order matters and evaluate approximate rankings with recall. Stop on any access mismatch or resource threshold breach.

------------------------------------------------------------------------

# Part 56 --- Dual Write

## 58. Caution

Writing old and new formats simultaneously can support migration but
introduces:

``` text
consistency risk
retry complexity
rollback complexity
```

Use idempotency and reconciliation.

------------------------------------------------------------------------

# Part 57 --- Capability-Specific SLO

## 59. Define

Examples:

``` text
JSON P99
Search P99
Vector P99 + recall
Stream processing lag
```

Do not hide all behavior behind one Redis availability metric.

------------------------------------------------------------------------

# Part 58 --- Observability

## 60. Platform

Track:

``` text
CPU
memory
network
connections
replication
persistence
errors
```

------------------------------------------------------------------------

# Part 59 --- Capability Metrics

## 61. Examples

``` text
Search query P99
Search index memory
vector query P99
vector recall evaluation
ingestion lag
stream pending count
JSON document growth
```

------------------------------------------------------------------------

# Part 60 --- Application Errors

## 62. Classify

Separate:

``` text
unknown command
syntax error
unsupported option
type error
auth error
timeout
connection error
schema mismatch
```

Compatibility incidents become easier to diagnose.

Treat `NOAUTH` as a missing authentication state, `WRONGPASS` as a credential or user problem, `NOPERM` as an authorization issue and `WRONGTYPE` as a data-model mismatch. A missing index with a recognized FT.SEARCH command calls for checking the database and index inventory. Preserve sanitized errors and avoid replaying a timed-out write until its effects are known.

------------------------------------------------------------------------

# Part 61 --- Unknown Command

## 63. Signal

An `unknown command` error after migration/upgrade may indicate:

``` text
missing capability
wrong endpoint
version mismatch
feature unavailable
```

Do not retry indefinitely.

------------------------------------------------------------------------

# Part 62 --- Response Shape Change

## 64. Client Risk

Even when a command succeeds, application parsing can fail if the client
or command response assumptions changed.

Regression tests must validate parsed application behavior.

------------------------------------------------------------------------

# Part 63 --- Performance Compatibility

## 65. Functional PASS Is Not Enough

A new version may be functionally correct but have different:

``` text
latency
memory
CPU
index size
```

Qualification must include performance.

------------------------------------------------------------------------

# Part 64 --- Capacity Compatibility

## 66. New Capability

Before enabling Search/Vector/other memory-intensive capabilities,
include their overhead in capacity planning.

------------------------------------------------------------------------

# Part 65 --- Security Compatibility

## 67. Validate

Changes can affect:

``` text
authentication
ACLs
TLS
certificates
client options
permissions
```

Run security-path tests.

------------------------------------------------------------------------

# Part 66 --- ACL Command Permissions

## 68. Capability Commands

If applications use advanced commands, their ACL policy must allow
exactly the required operations.

Do not grant broad command access merely to make a new feature work.

------------------------------------------------------------------------

# Part 67 --- Backup Compatibility

## 69. Upgrade

Before major changes, confirm backups are:

``` text
current
restorable
compatible with the planned recovery path
```

A backup that has never been restore-tested is weak evidence.

------------------------------------------------------------------------

# Part 68 --- Restore Drill

## 70. Procedure

Treat a standard Redis Software import as destructive to existing target contents. Use a verified empty, isolated destination with compatible capabilities. Active-Active import has distinct merge and flush semantics, including counter behavior. Exclude it from this standard exercise and validate it separately with a dedicated recovery plan.

Record the backup timestamp, last known application checkpoint and recovery start. Restore all required files. Run sections 28–31 before allowing application writes. Measure recovery time until the application meets its acceptance criteria and assess data loss from the latest recovered business checkpoint. Compare against RTO and RPO. Record any index rebuild time and block cutover on unresolved differences.

------------------------------------------------------------------------

# Part 69 --- Test Matrix

## 71. Dimensions

A full matrix may include:

``` text
old client + old server
old client + new server
new client + old server
new client + new server
```

Only test combinations that are relevant and supported.

Use the following offline example to test a release decision. Supply a complete set of required checks for each supported combination. The sample assumes all six checks are mandatory. Build the inputs from reviewed evidence, including the exact versions and test run IDs. The function only evaluates recorded decisions.

```python
def release_gate(support, checks):
    required = ("functional", "security", "performance", "failover",
                "restore", "rollback")
    if support == "unsupported" or "fail" in checks.values():
        return "blocked"
    if support != "supported" or set(checks) != set(required):
        return "hold"
    return "ready for review" if all(checks[k] == "pass" for k in required) else "hold"

sample = dict(functional="pass", security="pass", performance="pass",
              failover="pass", restore="pending", rollback="pass")
assert release_gate("supported", sample) == "hold"
assert release_gate("unsupported", sample) == "blocked"
```

------------------------------------------------------------------------

# Part 70 --- Change Sequencing

## 72. Example

A safer sequence may be:

``` text
1. deploy clients compatible with both old/new server
2. upgrade Redis
3. validate
4. enable new capability
5. migrate application usage
6. remove old compatibility code
```

The exact sequence depends on support constraints.

------------------------------------------------------------------------

# Part 71 --- Dependency Graph

## 73. Visualize

| Dependency of application v5 | Verify before rollout |
| --- | --- |
| Framework and Redis client | Exact builds, TLS trust, protocol and parser |
| JSON schema v3 | Old and new readers decode the required paths |
| Search index idx:product:v2 | Expected prefix, aliases, field types and result IDs |
| Recovery target | Compatible capabilities, restored data and application checks |

------------------------------------------------------------------------

# Part 72 --- Configuration as Code

## 74. Prefer

Where supported, keep capability-related definitions in controlled
configuration/code:

``` text
index schemas
ACL definitions
client settings
alerts
dashboards
```

Avoid undocumented manual state.

------------------------------------------------------------------------

# Part 73 --- Drift Detection

## 75. Compare

Detect differences between:

``` text
expected index schema
actual index schema
expected ACL
actual ACL
expected version
actual version
```

------------------------------------------------------------------------

# Part 74 --- Environment Parity

## 76. Staging

Staging should reproduce the capability set needed for production
qualification.

A staging environment without Search cannot meaningfully qualify a
Search-dependent release.

------------------------------------------------------------------------

# Part 75 --- Lower-Environment Limits

## 77. Document

If staging is smaller than production, document which conclusions can
and cannot be drawn.

Functional compatibility may be validated even when full-scale capacity
cannot.

------------------------------------------------------------------------

# Part 76 --- Failure Scenario 1

## 78. Missing Capability

Point a synthetic test at an environment without the required
capability.

Validate:

``` text
clear error
no retry storm
deployment gate fails
```

------------------------------------------------------------------------

# Part 77 --- Failure Scenario 2

## 79. Old Client

Run an intentionally older supported test client against the target lab.

Validate required command behavior.

------------------------------------------------------------------------

# Part 78 --- Failure Scenario 3

## 80. Unsupported Combination

Do not intentionally deploy unsupported production combinations.

Instead, use documentation/test fixtures to verify deployment gates
reject an unsupported version matrix.

------------------------------------------------------------------------

# Part 79 --- Failure Scenario 4

## 81. JSON Schema Change

Change a synthetic JSON field/path.

Validate application/Search compatibility tests detect it.

------------------------------------------------------------------------

# Part 80 --- Failure Scenario 5

## 82. Search Index Missing

Use a test configuration referencing a reserved, confirmed absent index name. Verify the application detects the missing dependency even while GET succeeds. Restore the configuration and repeat section 21. Keep the baseline index intact.

------------------------------------------------------------------------

# Part 81 --- Failure Scenario 6

## 83. Vector Dimension Change

Change the synthetic embedding dimension.

Validate deployment/migration gates fail before production use.

------------------------------------------------------------------------

# Part 82 --- Failure Scenario 7

## 84. Restore Without Functional Validation

Simulate a restore acceptance process that checks only key count.

Show why capability queries must also be executed.

------------------------------------------------------------------------

# Part 83 --- Failure Scenario 8

## 85. ACL Missing Command

Use a preconfigured lab-only identity allowed to read the fixture but denied FT.SEARCH. Require a successful permitted read and a permission error on the query. Compare with the authorized reader on the same endpoint. Never broaden the production role for this test.

------------------------------------------------------------------------

# Part 84 --- Failure Scenario 9

## 86. Performance Regression

Introduce a controlled heavier index/query configuration.

Validate regression thresholds detect increased P99/memory.

------------------------------------------------------------------------

# Part 85 --- Failure Scenario 10

## 87. Rollback Incompatibility

Use a tabletop exercise to identify a change whose rollback would
require restore/rebuild.

Validate the point-of-no-return gate.

------------------------------------------------------------------------

# Part 86 --- Troubleshooting Matrix

## 88. Common Problems

| Symptom | Investigate |
| --- | --- |
| Unknown command | Endpoint, database version and enabled capability |
| Client parse failure | SDK, protocol and reply shape |
| JSON succeeds but Search fails | Search availability, permission, index and dialect |
| Missing search hits | Prefix, JSONPath, backfill and indexing failures |
| Vector query failure | Blob size, dimension, type, metric and model |
| Restored keys with application failure | Missing configuration, groups, libraries and indexes |
| Higher P99 after upgrade | Workload, client, configuration and resource pressure |
| Permission denial | Authenticated identity, command and key scope |
| DR application failure | Target parity, trust chain and routing |
| Blocked rollback | Data format, incompatible writes and supported recovery path |

------------------------------------------------------------------------

# Part 87 --- Runbook 1: Capability Inventory

## 89. Procedure

``` text
1. list applications.
2. inspect client dependencies.
3. inventory commands/data structures.
4. identify advanced capabilities.
5. classify criticality.
6. assign owners.
7. record versions.
8. store compatibility matrix.
```

------------------------------------------------------------------------

# Part 88 --- Runbook 2: New Capability Enablement

## 90. Procedure

``` text
1. document use case.
2. validate official support.
3. validate client.
4. estimate capacity.
5. define security.
6. define backup/recovery.
7. run lab/canary.
8. approve production enablement.
```

------------------------------------------------------------------------

# Part 89 --- Runbook 3: Upgrade Compatibility

## 91. Procedure

``` text
1. inventory dependency graph.
2. review release/support docs.
3. create representative lab.
4. capture baseline.
5. upgrade.
6. run functional/performance suite.
7. test failover/recovery.
8. approve or rollback.
```

------------------------------------------------------------------------

# Part 90 --- Runbook 4: Client Upgrade

## 92. Procedure

``` text
1. record old/new client.
2. review client release notes.
3. run command regression.
4. run TLS/auth tests.
5. run capability tests.
6. run failover test.
7. canary.
8. roll out with rollback window.
```

------------------------------------------------------------------------

# Part 91 --- Runbook 5: Backup/Restore Compatibility

## 93. Procedure

``` text
1. restore isolated backup.
2. validate key/data samples.
3. validate TTL.
4. validate JSON/Search/Vector/Streams used.
5. run client suite.
6. run query-quality sample.
7. record RTO/RPO evidence.
8. approve recovery path.
```

------------------------------------------------------------------------

# Part 92 --- Runbook 6: Migration Compatibility

## 94. Procedure

``` text
1. inventory source capabilities.
2. validate target support.
3. migrate sample.
4. recreate/validate indexes/config.
5. run client tests.
6. run performance tests.
7. run cutover rehearsal.
8. approve migration.
```

------------------------------------------------------------------------

# Part 93 --- Runbook 7: Deprecation

## 95. Procedure

``` text
1. identify deprecated dependency.
2. locate consumers.
3. assign owner/deadline.
4. implement replacement.
5. dual/shadow test if appropriate.
6. migrate.
7. verify no usage.
8. remove old dependency.
```

------------------------------------------------------------------------

# Part 94 --- Runbook 8: Compatibility Incident

## 96. Procedure

``` text
1. identify failing application/capability.
2. record versions.
3. capture exact error.
4. compare support matrix.
5. test minimal command.
6. apply supported remediation.
7. validate full capability path.
8. document RCA/prevention.
```

------------------------------------------------------------------------

# Part 95 --- Capability Inventory Template

## 97. Record

``` text
Application:
Owner:
Criticality:
Redis endpoint/database:
Redis Enterprise version:
Database/version:
Client/framework:
Data structures:
Capabilities:
Indexes:
Scripts/functions:
Persistence requirement:
Backup requirement:
DR requirement:
```

------------------------------------------------------------------------

# Part 96 --- Compatibility Matrix Template

## 98. Record

``` text
Application version:
Client version:
Redis Enterprise version:
Database version:
Capability:
Feature/schema version:
Supported by vendor:
Functional test:
Performance test:
Failover test:
Restore test:
Status:
```

------------------------------------------------------------------------

# Part 97 --- Change Template

## 99. Record

``` text
Change:
Current versions:
Target versions:
Capabilities affected:
Applications affected:
Support evidence:
Capacity impact:
Security impact:
Backup status:
Test evidence:
Canary:
Rollback:
Point of no return:
Approval:
```

------------------------------------------------------------------------

# Part 98 --- Production Acceptance

## 100. Inventory

-   [ ] applications inventoried.
-   [ ] clients/frameworks inventoried.
-   [ ] commands/data structures inventoried.
-   [ ] advanced capabilities inventoried.
-   [ ] owners assigned.
-   [ ] criticality defined.

## 101. Compatibility

-   [ ] official support matrix reviewed.
-   [ ] application/client/server matrix documented.
-   [ ] unsupported combinations blocked.
-   [ ] schema/model dependencies documented.
-   [ ] mixed-version states reviewed.
-   [ ] deprecations tracked.

## 102. Functional

-   [ ] core commands tested.
-   [ ] Streams tested where used.
-   [ ] JSON tested where used.
-   [ ] Search tested where used.
-   [ ] Vector tested where used.
-   [ ] scripts/functions tested where used.
-   [ ] ACL/TLS/auth tested.

## 103. Resilience

-   [ ] persistence contract defined.
-   [ ] backup tested.
-   [ ] restore tested.
-   [ ] capability behavior tested after restore.
-   [ ] failover tested.
-   [ ] DR parity validated.
-   [ ] migration portability validated.

## 104. Change Management

-   [ ] pre-upgrade baseline recorded.
-   [ ] post-upgrade regression completed.
-   [ ] client regression completed.
-   [ ] performance comparison completed.
-   [ ] rollback documented.
-   [ ] point of no return documented.
-   [ ] canary defined.
-   [ ] eight runbooks reviewed.
-   [ ] ten failure scenarios completed.

------------------------------------------------------------------------

# 105. Knowledge Validation

1.  Why should Redis capabilities be treated as production dependencies?
2.  Why is "Redis version" alone insufficient documentation?
3.  What sources can reveal capability usage?
4.  Why assign capability ownership?
5.  What belongs in a compatibility matrix?
6.  Why should compatibility not be inferred from version numbers?
7.  Why can a client connect yet still be incompatible?
8.  Why record framework and underlying client versions?
9.  What should be checked before enabling a new capability?
10. Why does `GET`/`SET` success not validate JSON/Search?
11. Why classify data as cache, derived, or durable?
12. Why must restore validation test capability behavior?
13. Why must DR have capability parity?
14. Why review release notes before upgrades?
15. Why capture a pre-upgrade baseline?
16. Why can mixed client versions matter?
17. Why is JSON/Search schema part of compatibility?
18. Why is embedding model/dimension part of vector compatibility?
19. Why is copying Redis keys alone insufficient for some migrations?
20. Why can rollback be more complex than reinstalling old software?
21. What is a point of no return?
22. How should deprecations be managed?
23. How can feature flags reduce rollout risk?
24. What is shadow querying?
25. Why is dual write risky?
26. Why should SLOs be capability-specific?
27. What does an unknown-command error suggest?
28. Why include performance in compatibility testing?
29. Why test ACL permissions for advanced commands?
30. What must pass before a capability/version change is
    production-ready?

------------------------------------------------------------------------

# 106. Hands-On Acceptance Checklist

-   [ ] Built application capability inventory.
-   [ ] Built client/server compatibility matrix.
-   [ ] Assigned capability owners.
-   [ ] Ran core baseline.
-   [ ] Ran JSON test where supported.
-   [ ] Ran Search test where supported.
-   [ ] Ran Vector test where supported.
-   [ ] Ran Streams test where used.
-   [ ] Ran transaction/script tests where used.
-   [ ] Classified persistence requirements.
-   [ ] Validated backup/restore path.
-   [ ] Validated capability behavior after restore.
-   [ ] Tested failover.
-   [ ] Validated DR parity.
-   [ ] Reviewed upgrade release/support docs.
-   [ ] Captured pre-upgrade baseline.
-   [ ] Ran post-upgrade regression.
-   [ ] Tested relevant mixed client versions.
-   [ ] Validated schema compatibility.
-   [ ] Validated vector model compatibility.
-   [ ] Validated migration portability.
-   [ ] Documented rollback.
-   [ ] Identified point of no return.
-   [ ] Built deprecation inventory.
-   [ ] Tested canary/shadow strategy.
-   [ ] Tested missing capability detection.
-   [ ] Tested ACL failure.
-   [ ] Tested performance-regression gate.
-   [ ] Completed ten failure scenarios.
-   [ ] Completed eight runbooks.
-   [ ] Completed production acceptance.

------------------------------------------------------------------------

# 107. Cleanup

Stop writers and consumers. Restore the original test routing, ACLs and feature flags. Recheck the disposable database identity, creation log and exclusive ownership. Inspect the physical index with FT.INFO and verify its schema, prefix and lack of external dependencies. Skip uncreated objects. Stop on unexpected state.

For the confirmed run-owned index, use `FT.DROPINDEX idx:tutorial:chapter59:profile` without `DD` to keep source keys. Require OK and verify the index is gone. Compare the string, JSON and stream against the recorded checkpoint. Confirm no consumer still needs the group or pending work. Only then issue `UNLINK` separately for each verified run-owned key, using its exact name from the manifest. Expect one removal for each. Confirm absence, revoke temporary identities and remove temporary dashboards. Retain sanitized test evidence.

------------------------------------------------------------------------

# 108. Key Takeaways

1.  Redis capabilities are application dependencies, not optional
    platform trivia.
2.  Inventory commands, structures, advanced capabilities, clients, and
    schemas.
3.  Compatibility must be validated across application, client, server,
    and feature layers.
4.  Successful connection does not prove functional compatibility.
5.  Official support documentation is the source of truth for supported
    combinations.
6.  New capability adoption requires capacity, security, recovery, and
    rollback planning.
7.  Core `GET`/`SET` tests do not validate JSON, Search, Vector, or
    Streams.
8.  Persistence requirements depend on whether data is cache, derived,
    or durable.
9.  Restore acceptance must validate application capability behavior.
10. HA and DR tests must include capabilities the application actually
    depends on.
11. Upgrade labs should reproduce the production capability set.
12. Capture pre-change functional and performance baselines.
13. Rolling deployments can create mixed client/application states.
14. JSON paths, Search schemas, and vector contracts are compatibility
    dependencies.
15. Migration must move or recreate more than keys when
    indexes/configuration are involved.
16. Rollback may require restore or rebuild after a point of no return.
17. Deprecations need owners, deadlines, replacements, and verification.
18. Feature flags, canaries, and shadow queries can reduce migration
    risk.
19. Dual writes add consistency and rollback complexity.
20. Capability-specific SLOs reveal problems hidden by generic Redis
    health.
21. Unknown-command and parsing errors should be classified rather than
    blindly retried.
22. Functional compatibility does not prove performance compatibility.
23. Advanced commands require least-privilege ACL validation.
24. Configuration as code and drift detection improve repeatability.
25. Production readiness requires compatibility, functionality,
    performance, security, recovery, migration, and rollback evidence
    together.

------------------------------------------------------------------------

# 109. References

Use version-specific release notes and verify the exact deployment against these Redis references.

- **Lifecycle** — [Database capability defaults](https://redis.io/docs/latest/operate/rs/installing-upgrading/modules/) · [Module lifecycle](https://redis.io/docs/latest/operate/rs/installing-upgrading/modules-lifecycle/) · [Redis Software lifecycle](https://redis.io/docs/latest/operate/rs/installing-upgrading/product-lifecycle/)
- **Upgrades** — [Supported upgrade paths](https://redis.io/docs/latest/operate/rs/references/upgrade-paths/) · [Cluster upgrade](https://redis.io/docs/latest/operate/rs/installing-upgrading/upgrading/upgrade-cluster/) · [Database upgrade](https://redis.io/docs/latest/operate/rs/installing-upgrading/upgrading/upgrade-database/) · [Active-Active upgrade](https://redis.io/docs/latest/operate/rs/installing-upgrading/upgrading/upgrade-active-active/)
- **Data recovery and removal** — [Import and restore](https://redis.io/docs/latest/operate/rs/databases/import-export/import-data/) · [FT.DROPINDEX](https://redis.io/docs/latest/commands/ft.dropindex/) · [UNLINK](https://redis.io/docs/latest/commands/unlink/)
- **Strings and JSON** — [SET](https://redis.io/docs/latest/commands/set/) · [GET](https://redis.io/docs/latest/commands/get/) · [JSON.SET](https://redis.io/docs/latest/commands/json.set/) · [JSON.GET](https://redis.io/docs/latest/commands/json.get/)
- **Search** — [FT.CREATE](https://redis.io/docs/latest/commands/ft.create/) · [FT.INFO](https://redis.io/docs/latest/commands/ft.info/) · [FT.SEARCH](https://redis.io/docs/latest/commands/ft.search/)
- **Streams** — [XADD](https://redis.io/docs/latest/commands/xadd/) · [XGROUP CREATE](https://redis.io/docs/latest/commands/xgroup-create/) · [XREADGROUP](https://redis.io/docs/latest/commands/xreadgroup/) · [XPENDING](https://redis.io/docs/latest/commands/xpending/) · [XAUTOCLAIM](https://redis.io/docs/latest/commands/xautoclaim/) · [XACK](https://redis.io/docs/latest/commands/xack/) · [XRANGE](https://redis.io/docs/latest/commands/xrange/) · [XINFO GROUPS](https://redis.io/docs/latest/commands/xinfo-groups/)
- **Transactions and programmability** — [Transactions](https://redis.io/docs/latest/develop/using-commands/transactions/) · [WATCH](https://redis.io/docs/latest/commands/watch/) · [MULTI](https://redis.io/docs/latest/commands/multi/) · [EXEC](https://redis.io/docs/latest/commands/exec/) · [EVALSHA](https://redis.io/docs/latest/commands/evalsha/) · [Redis functions](https://redis.io/docs/latest/develop/programmability/functions-intro/)

------------------------------------------------------------------------

# Next Chapter

[Chapter 60 — Redis Enterprise Auto Tiering / Flex Architecture & Operations](60-redis-enterprise-auto-tiering-flex-architecture-operations.md)

Chapter 60 will cover RAM/flash tiering architecture, hot/cold data
behavior, working-set engineering, flash storage requirements, latency
implications, capacity sizing, persistence interactions, shard
placement, scaling, observability, failure behavior, benchmarking,
troubleshooting, operational runbooks, and production acceptance.
