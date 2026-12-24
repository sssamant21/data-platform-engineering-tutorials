# Chapter 52 — Redis Enterprise Data Migration, Import/Export & Cutover Engineering

[← Previous · 51](51-redis-enterprise-end-to-end-production-engineering-project.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 53 →](53-redis-enterprise-client-sdk-compatibility-application-integration-engineering.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 10 — Migration, Data Services & Advanced Capabilities\
**Level:** Advanced → Production Migration Engineering\
**Audience:** SREs, DBREs, Platform Engineers, Redis Administrators,
Application Owners, Migration Engineers\
**Lab type:** Discovery, compatibility, sizing, offline/online
migration, TTL preservation, validation, cutover, rollback, failure
injection, runbooks, and acceptance

------------------------------------------------------------------------

# 1. Objective

A production Redis migration is not simply copying keys. It must
preserve application behavior while controlling data loss, downtime,
capacity risk, security risk, and rollback complexity.

```text
discover -> classify -> compatibility -> capacity/network sizing
-> migration method -> freeze or capture boundary -> initial copy -> reconciliation
-> validation -> cutover -> stabilization -> source retirement
```

By the end, you should be able to inventory source/target environments,
select a migration strategy, estimate transfer duration, preserve data
types and TTL semantics, validate migrated data, execute controlled
cutover/rollback, troubleshoot failures, and decommission the source
safely.

# 2. Core Production Principle

A copy is not a successful migration until the application uses the
target, required data and TTL behavior are correct, performance/capacity
are acceptable, writes are safe, rollback risk is understood, and the
old source can be retired.

------------------------------------------------------------------------

# Part 1 --- Discovery & Classification

## 3. Migration Drivers

Examples include cluster replacement, Redis/version modernization, cloud
or region migration, Kubernetes migration, capacity redesign, database
split/consolidation, security redesign, Active-Active adoption, or
end-of-life infrastructure.

## 4. Scope

Record:

```text
source cluster/database
target cluster/database
environment
applications
key count
dataset size
peak workload
migration window
downtime allowance
RPO/RTO
owners
```

Record the immutable source and target cluster identifiers and database UIDs alongside the assigned endpoints. Verify both independently. A matching database name or DNS alias is insufficient. Define the recovery point objective (RPO), recovery time objective (RTO) and planned write interruption separately. For example, an approved ten-minute write pause does not authorize ten minutes of data loss.

## 5. Source-of-Truth Classification

Classify the Redis workload:

```text
rebuildable cache
session/state
rate-limit state
Streams/queues
durable application state
derived data
mixed workload
```

A rebuildable cache may be safer to repopulate than to copy.

| Workload | Preferred starting point | Acceptance question |
|---|---|---|
| Rebuildable profile cache | Warm from the authoritative store | Can the origin sustain the refill within its budget? |
| Sessions | Preserve absolute expiry or require reauthentication | Can an expired or revoked session become valid again? |
| Rate counters | Keep each client on one authority through its window | Could routing changes grant another quota? |
| Streams | Coordinate producer and consumer checkpoints | Can pending work be recovered without duplicate effects? |
| Authoritative state | Consistent snapshot plus a proven write boundary | Can every required committed mutation be accounted for? |

## 6. Consumer Inventory

Find services, pods, VMs, workers, batch jobs, scheduled jobs, scripts,
monitoring, backup, automation, CI/CD, and support tools. Unknown
consumers create cutover failures.

------------------------------------------------------------------------

# Part 2 --- Source & Target Inventory

## 7. Source

Capture version, database configuration, endpoint, memory, shards,
replication, persistence, eviction, TLS/authentication,
modules/features, backup, key count, ops/sec, connections, and network.

## 8. Target

Capture the same information before migration. Equal nominal memory does
not prove equal usable capacity.

## 9. Compatibility Matrix

| Area | Source | Target | Evidence required | Result |
|---|---|---|---|---|
| Engine and database version | — | — | Supported direction and import format | PENDING |
| Data types | — | — | Round-trip values and expiry | PENDING |
| Modules and indexes | — | — | Feature compatibility and query parity | PENDING |
| Persistence | — | — | Recovery test | PENDING |
| Eviction | — | — | Pressure and policy checks | PENDING |
| TLS and access | — | — | Verified certificate and permissions | PENDING |
| Clients | — | — | Reconnect and routing tests | PENDING |
| Commands | — | — | Product support and ACLs | PENDING |

## 10. Version Compatibility

Validate exact source/target releases, supported migration mechanisms,
commands, modules, security behavior, and client compatibility against
official documentation.

------------------------------------------------------------------------

# Part 3 --- Data Semantics

## 11. Data Types

Inventory strings, hashes, lists, sets, sorted sets, Streams,
JSON/document data, and Search/index capabilities where used.

## 12. TTL Distribution

Classify persistent, short-, medium-, and long-TTL keys. A migration can
accidentally remove, reset, extend, or prematurely expire TTLs.

Classify TTLs using a common observation time. PTTL reports remaining milliseconds, −1 for a persistent key and −2 for an absent key. A zero or near-zero remaining lifetime is a boundary case. Passing zero as a relative RESTORE TTL creates a persistent key. Skip expired records and investigate unexpected absence.

## 13. Remaining TTL

If a source key has 300 seconds remaining and copying takes 240 seconds,
assigning a fresh 300-second TTL at the target changes business
behavior. Preserve remaining TTL semantics where required.

With synchronized clocks and no intervening update, the example leaves roughly 60 seconds. On supported versions use PEXPIRETIME to obtain the Unix deadline in milliseconds and RESTORE with ABSTTL to preserve that deadline. Validate clock synchronization before transfer. A separate read of the payload and expiry is safe only under the exercise’s write freeze or an equivalent consistency mechanism.

## 14. Streams

Review entries, consumer groups, last-delivered IDs, pending entries,
consumers, and retention. Copying entries alone may not reproduce all
operational state.

Pause or coordinate both producers and consumers. Group acknowledgements and claims mutate state even when producers are idle. Compare stream IDs, last-delivered positions, pending IDs, ownership, oldest pending age and downstream effects. Reconcile missing entries from an authoritative log. Never acknowledge work solely to make pending counts match.

## 15. Search / Index Metadata

Inventory index definitions, schema, prefixes, field types, options, and
indexing state. Copying underlying data does not necessarily recreate
target-side index configuration.

Where supported, use FT.INFO to inspect index definitions, document counts and indexing progress. Compare representative queries, filters and ordering after indexing completes. Confirm that the selected method preserves the required metadata or schedule a rebuild.

------------------------------------------------------------------------

# Part 4 --- Connectivity & Security

## 16. Migration Identity

Define source identity, target identity, least privilege, secret
storage, credential lifetime, and auditability.

## 17. TLS

Validate CA trust, hostname, certificate chain, and expiry. Never
disable TLS verification as a migration workaround.

## 18. Network Path

Pre-test DNS, routing, firewalls/security groups, NetworkPolicy,
latency, packet loss, and bandwidth.

------------------------------------------------------------------------

# Part 5 --- Migration Sizing

## 19. Dataset

Measure logical data, Redis memory, key count, largest key families, and
growth.

## 20. Transfer Estimate

```text
migration time ≈ bytes to transfer / effective throughput
```

This is only a starting point. Small-key overhead, TLS, CPU, target
writes, retries, persistence, and validation matter.

Assume 120 GiB of actual transfer bytes at a sustained 80 MiB/s. The copy takes 120 × 1,024 ÷ 80 = 1,536 seconds, or 25 minutes 36 seconds. This already exceeds a ten-minute offline write window. Budget separately for serial export, import, recovery, validation and reconnect steps. Do not double-count phases that overlap.

## 21. Small-Key Effect

A 100 GB database with hundreds of millions of tiny keys can migrate
much more slowly than 100 GB stored in fewer large keys.

## 22. Target Ingestion Capacity

Migration competes for CPU, memory, network, connections, replication,
persistence, and storage.

## 23. Source Impact

Monitor source P99, CPU, network, connections, replication,
persistence/storage, and application errors. Define throttling and stop
conditions.

------------------------------------------------------------------------

# Part 6 --- Migration Strategies

## 24. Offline

```text
stop writes -> final state -> copy/import -> validate -> switch
```

Simpler consistency model, but requires downtime.

**Redis Software file-based rehearsal**

1. Confirm release and data-type compatibility. Record both cluster IDs and database UIDs. Take the required recovery copy and verify access. Disable application routing to a fresh, empty destination.
2. Stop writers, scheduled jobs and consumer-group mutations. Drain in-flight requests and establish the final source checkpoint. Expiration continues while writes are stopped.
3. In Cluster Manager, select the verified source database and use its export action to write to an approved storage location. Track the operation to completion. For a clustered database, collect the complete set of shard files from that export. Record file names, sizes, operation ID and access controls.
4. **Import erases all existing destination data.** Have a second operator verify the isolated target and complete file set. Stop on ambiguity. Use the target database’s import action with all required files from the same export. Do not mix snapshots or submit one replacement import per shard.
5. Check terminal status, application invariants, TTLs and target configuration. Database permissions, endpoint certificates, eviction settings and backup schedules require their own validation. Keep target writes disabled until section 48 passes.

## 25. Online

```text
establish capture and snapshot boundary -> copy while recording changes
-> replay -> fence source writes -> final checkpoint -> verify -> switch
```

Lower downtime, greater consistency complexity.

## 26. Dual Write Caution

Naive source+target writes can partially succeed, time out ambiguously,
reorder, or duplicate under retries. Do not introduce dual write
casually.

A successful source write followed by a target timeout is ambiguous. Blindly repeating an increment can overcount. Reconcile using stable operation IDs, explicit ordering and an authoritative log. Keep one writer per mutable record throughout this standard migration.

## 27. Change Capture

Use product-supported migration/replication, application-mediated
capture, or an approved event/replay mechanism appropriate to the exact
platform.

Record the snapshot’s relationship to the change log before accepting the initial copy. Changes must cover deletes, expiry updates and any state changes relevant to the workload. Keep the capture history longer than the worst-case copy, outage and replay duration. If a required interval is missing, stop and obtain a new consistent baseline. A scan alone cannot reconstruct deleted keys.

## 28. Rebuildable Cache

A cache may be migrated by provisioning the target, warming selected
keys, switching traffic, and allowing safe repopulation---provided the
source system is protected from a miss storm.

## 29. Migration Waves

Where possible, migrate by service, tenant, prefix, database, region, or
traffic percentage.

Use waves only for independently routable ownership units. Preserve multi-key invariants and transactions. Randomly splitting writes for the same session or counter between two databases can create inconsistent state.

## 30. Canary

Move a representative reversible subset first and validate correctness,
latency, errors, and capacity.

------------------------------------------------------------------------

# Part 7 --- Redis Command Awareness

## 31. Safe Enumeration

Do not use `KEYS *` for large production migration discovery. Prefer
supported migration tooling and bounded `SCAN` where appropriate.

SCAN can repeat keys and can return an empty batch before the cursor reaches zero. COUNT is a hint. MATCH filters returned keys without guaranteeing a bounded total scan. Check the proxy and topology scope and impose time, load and retry limits.

## 32. DUMP / RESTORE

Redis `DUMP` and `RESTORE` can support controlled key-level exercises,
but are not automatically the correct large-scale Redis Enterprise
migration solution. Validate compatibility, binary handling, TTL,
throughput, and topology behavior.

DUMP returns opaque binary data without the expiration deadline. A single-key RESTORE normally rejects an existing destination key unless replacement is requested. This differs from whole-database import. Avoid replacement during this exercise. Check the target release’s serialized format and feature support. The current command matrix limits Active-Active RESTORE to module keys. Use the supported Active-Active workflow for regional data.

## 33. MIGRATE

The Redis command compatibility table marks `MIGRATE` unsupported for both standard and Active-Active databases in Redis Software and Redis Cloud. Exclude it from this project. Select an approved export/import or online migration mechanism for the deployed versions.

------------------------------------------------------------------------

# Part 8 --- Hands-On Lab

## 34. Synthetic Source Keys

Use two distinct, disposable, standard Redis Software databases with Redis 7 or later compatible commands and synchronized clocks. Independently verify cluster identities and database UIDs. Confirm the exact keys below are absent at both endpoints. Keep other writers and eviction out of this exercise. The names are reserved for this run only.

Enter these commands in the authenticated, TLS-verified **source** console. Stop on any unexpected result. Expect OK, 2, 3 and 2 respectively.

```redis
SET tutorial:chapter52:run01:string migration-test NX EX 600
HSET tutorial:chapter52:run01:hash name lab version 1
SADD tutorial:chapter52:run01:set a b c
ZADD tutorial:chapter52:run01:zset 10 a 20 b
```

Only the string expires. The three persistent collections must appear in the lab manifest. The Python exercise below copies only the string. Use a separate, fresh destination for the full file-based rehearsal in section 24 to validate all four keys.

## 35. TTL

```redis
PTTL tutorial:chapter52:run01:string
PEXPIRETIME tutorial:chapter52:run01:string
```

Expect a positive remaining duration of at most 600,000 ms and an absolute Unix deadline in milliseconds. Record the latter. If the key expires, stop this trial. Never recreate it from an old payload with a new lifetime.

## 36. Binary Export Awareness

Save this as `copy52.py` in the [Chapter 11 TLS helper](./11-ttl-expiration-cache-freshness-engineering.md) environment. The helper uses binary responses and requires interactive authorization. Restrict the migration identities to PING and the exact lab key. Permit PEXPIRETIME and GET on both sides, DUMP on the source, and EXISTS and RESTORE on the destination. Use the separate fixture identity for section 34.

```python
import os
from time import time_ns

KEY = "tutorial:chapter52:run01:string"
EXPECTED = b"migration-test"


def copy_fixture(source, target, clock=time_ns):
    if source is target or target.exists(KEY) != 0:
        raise RuntimeError("target conflict")
    deadline = source.execute_command("PEXPIRETIME", KEY)
    if type(deadline) is not int or deadline <= 0:
        raise RuntimeError("expected an expiring source key")
    if source.get(KEY) != EXPECTED:
        raise RuntimeError("unexpected source value")
    payload = source.dump(KEY)
    if type(payload) is not bytes or not payload:
        raise RuntimeError("missing binary payload")
    if source.execute_command("PEXPIRETIME", KEY) != deadline:
        raise RuntimeError("source changed")
    if deadline - clock() // 1_000_000 <= 5000:
        raise RuntimeError("insufficient lifetime")
    target.execute_command("RESTORE", KEY, deadline, payload, "ABSTTL")
    if (target.execute_command("PEXPIRETIME", KEY) != deadline
            or target.get(KEY) != EXPECTED):
        raise RuntimeError("target verification failed")


def connect(side):
    from ttl_connection import connect_approved
    for field in ("HOST", "PORT", "CA", "USER"):
        os.environ["REDIS_" + field] = os.environ[side + "_" + field]
    return connect_approved("DISPOSABLE CH52 " + side)


if __name__ == "__main__":
    from contextlib import closing
    with closing(connect("SOURCE")) as src, closing(connect("TARGET")) as dst:
        copy_fixture(src, dst)
    print("Verified the synthetic string and original expiry")
```

## 37. Restore Principle

Set SOURCE_HOST, SOURCE_PORT, SOURCE_CA and SOURCE_USER and the corresponding TARGET variables in a dedicated shell. Use actual database endpoints and trusted CA files. Run `python3 copy52.py` interactively and verify each prompt. The object identity check cannot detect two different clients pointing to the same database. Verify the endpoint mapping separately.

This lab uses a five-second margin for a tiny synthetic record. Rechecking the deadline cannot detect a value change that preserves the deadline. Keep the source frozen. The script deliberately omits REPLACE. A competing target write should cause a collision. If a timeout leaves the result uncertain, inspect the target value and deadline before any retry. Treat missing output or partial completion as unverified.

------------------------------------------------------------------------

# Part 9 --- Validation

## 38. Inventory Validation

Compare key count, memory, key families, types, and TTL distribution.

## 39. Representative Samples

Validate type, value/cardinality, and TTL for important key families.

## 40. Application Validation

Run application-level reads and writes against the target.

Before cutover, confine test writes to disposable keys outside the migrated business set. Keep background jobs and external side effects disabled. A successful application write to live target state changes the rollback decision.

## 41. Business Validation

Where appropriate, validate meaningful outcomes such as session loading,
cache behavior, rate limiting, and Stream consumer recovery.

## 42. Bounded Collection Checks

After the whole-database exercise, run these commands on both verified consoles. Restrict reads to the small synthetic fixtures.

```redis
HLEN tutorial:chapter52:run01:hash
HGET tutorial:chapter52:run01:hash version
SCARD tutorial:chapter52:run01:set
SISMEMBER tutorial:chapter52:run01:set b
ZCARD tutorial:chapter52:run01:zset
ZSCORE tutorial:chapter52:run01:zset b
```

Expect 2, the string 1, 3, membership 1, 2 and score 20. Repeat PEXPIRETIME for the string if it is still live. Compare original deadlines and account for elapsed time.

## 43. Stream Validation

Use bounded `XLEN`, `XRANGE`, and consumer-group inspection where
Streams are migrated.

## 44. Large-Scale Validation

Prefer counts, type distributions, key-family counts, bounded samples,
application tests, and safely designed checksums/hashes rather than
reading every value.

For authoritative data, agree on a complete reconciliation mechanism such as a durable per-partition ledger. Equal counts and passing samples cannot prove that every write was applied. Record permitted differences and obtain approval for each one.

## 45. Reconciliation

| Check | Source | Target | Decision |
|---|---|---|---|
| Persistent fixtures | Three | Three | Verify type and contents |
| Expiring string | Deadline D | Same D or absent after D | Reject a renewed lifetime |
| Memory | Measured bytes | Measured bytes | Explain differences in layout and overhead |
| Stream state if used | Group and pending IDs | Matched or reconciled | Require downstream evidence |

A zero difference in key counts can hide a missing key and an unexpected extra key. Record both exceptions.

------------------------------------------------------------------------

# Part 10 --- Cutover Engineering

## 46. Preconditions

-   [ ] initial copy complete;
-   [ ] delta/catch-up complete where required;
-   [ ] compatibility PASS;
-   [ ] validation PASS;
-   [ ] target capacity PASS;
-   [ ] HA healthy;
-   [ ] recovery ready;
-   [ ] monitoring active;
-   [ ] application target config ready;
-   [ ] rollback defined;
-   [ ] owners available.

## 47. Change Freeze

Consider freezing unrelated application, schema/index, client, Redis,
network, and security changes.

## 48. Final Delta

For the standard single-writer migration, prevent source mutations using the tested application or platform control. Drain in-flight requests and stop automatic retries, background jobs and consumer mutations. Verify that a stale client cannot write to the source. Record the final committed position for every partition. Apply and verify changes through those positions before granting target write access.

Example — partition A is complete through 104 and B through 208. The target reports A=104 and B=209, but B lacks operation 207. Hold the switch. A high observed position cannot establish contiguous application. Investigate the extra operation and reconcile both discrepancies. Never use a low lag reading alone as the release decision.

## 49. DNS

Plan DNS TTL, client caching, connection pools, old connections, and
rollback. DNS change does not instantly reconnect every client.

Drain or recycle old pools in controlled groups. Verify actual connections by cluster and UID. Keep the old write path fenced even when a stale client can still resolve its address.

## 50. Endpoint / Credential

Stage target host, port, TLS trust, and credential. Where supported,
validate the new credential before retiring the old one.

## 51. Traffic Ramp

Example:

```text
5% -> 25% -> 50% -> 100%
```

At each stage inspect application P99/errors and target CPU, memory,
connections, network, evictions, and replication.

Apply percentages to reads with proven consistency or to independent ownership units. Route all writes for a given unit to its designated writer. After new writes, do not serve stale source reads unless the service contract explicitly allows them.

## 52. Stop Conditions

Define data mismatch, excessive P99/errors, target pressure, unhealthy
replication, connection failure, or source overload thresholds before
the window.

On an unexplained value mismatch, a capture gap, competing writers or lost telemetry, stop expansion and protect both copies. Record the checkpoint, current writer, observed impact and decision owner. Recheck the [Chapter 48 release gates](./48-redis-enterprise-production-readiness-operational-acceptance-go-live-engineering.md) before resuming.

------------------------------------------------------------------------

# Part 11 --- Rollback

## 53. Required Questions

```text
Can clients return to source?
Did target accept writes?
How are target-only writes reconciled?
How long is rollback safe?
Who decides?
```

## 54. Write Divergence

After target writes begin, source and target can diverge. Rollback
becomes a data-consistency problem rather than only an endpoint
reversal.

## 55. Point of No Return

Document when rollback changes into roll-forward or explicit data
reconciliation.

| State | Safe next decision |
|---|---|
| Source still authoritative, target only staged | Stop the migration worker, isolate the target and verify the source path. |
| Source fenced, no target business write possible | Confirm both sides are quiescent and checkpoints match before restoring source ownership. |
| Target writes occurred or their outcome is unknown | Hold reversal. Preserve both histories and fence writers before reconciliation or use the approved forward recovery plan. |
| Target writes reconciled and validated | Reconfirm single-writer ownership, obtain approval and restore traffic in stages. |

------------------------------------------------------------------------

# Part 12 --- Hypercare & Retirement

## 56. Hypercare

Monitor application latency/errors, Redis latency, CPU, memory,
connections, network, evictions, replication, persistence, Streams
backlog, and source/target traffic.

## 57. Observation Window

Do not delete the source immediately. Keep an approved observation
period when policy and architecture allow it, while preventing
unintended writes.

## 58. Decommission Preconditions

All clients migrated, no unexpected traffic, retention satisfied,
rollback window closed, required backup retained, and owner approval
obtained.

## 59. Dependency Cleanup

Remove obsolete DNS, secrets, certificates where appropriate, network
rules, monitoring, backup jobs, automation, CI/CD references, inventory,
and cost allocation.

------------------------------------------------------------------------

# Part 13 --- Migration Tool Engineering

## 60. Logging

Record phase, start/end, items/bytes, errors, retries, throttling,
checkpoint, and operator. Never log sensitive values.

## 61. Checkpoints

Long migrations should resume safely where the migration mechanism
supports checkpointing.

Persist a checkpoint only after confirmed application of its changes. Store migration ID, partition, last contiguous position, source snapshot ID and observed target outcome. If the worker fails after applying a change but before saving progress, replay must be safe.

## 62. Idempotency

Design for safe retry, duplicate handling, replace/conflict policy, and
checkpoint semantics.

## 63. Throttling

Safe speed is bounded by source headroom, target headroom, network, and
application SLO---not maximum possible throughput.

## 64. Parallelism

Increase workers only while source/target CPU, network, connections,
latency, and errors remain within the approved envelope.

------------------------------------------------------------------------

# Part 14 --- Special Risks

## 65. Large Keys

Large objects can cause latency spikes, network bursts, worker
imbalance, memory spikes, and expensive retries.

## 66. Hot Keys

Mutable hot keys can change while being copied. Define consistency
semantics.

## 67. Eviction

Target eviction during migration can invalidate the copy even when the
migration tool reports success.

## 68. Persistence

Target ingestion can amplify AOF, snapshot/rewrite, storage, and
replication pressure.

## 69. Backup

Coordinate backup and migration workloads according to recovery
requirements.

## 70. Active-Active

Review CRDT/data-type support, conflict semantics, regional routing,
catch-up, bandwidth, and convergence using vendor-supported procedures.

## 71. Kubernetes

Validate operator/CRDs, storage, services, DNS, NetworkPolicy, secrets,
scheduling, and failure domains.

## 72. Cloud

Validate routing, private connectivity, security controls, DNS,
cross-region bandwidth/egress, quotas, and storage.

## 73. Catch-Up Condition

For online migration, effective copy/change-transfer rate must exceed
ongoing source change rate to reduce lag.

Use the same units and count only committed, useful replay work. With a backlog of 900,000 operations, 4,000 incoming changes/s and 5,500 applied changes/s, net drain is 1,500/s. At steady rates catch-up takes 600 seconds. If apply capacity drops to 4,000/s, backlog cannot shrink while writes continue. After fencing writes, measure the actual final drain time separately.

------------------------------------------------------------------------

# Part 15 --- Failure Injection

## 74. Ten Scenarios

Begin with a tabletop review. Use only an isolated lab with synthetic data, a recovery owner, a time limit and explicit stop conditions for live drills. Record detection, data impact, mitigation and recovery evidence for each row.

| Scenario | Expected response and verification |
|---|---|
| Network interruption | Pause transfer and reconcile the last attempted operation before resuming. |
| Target memory pressure | Throttle ingestion. Hold on eviction or rejected writes and verify affected keys. |
| Migration credential failure | Stop repeated authentication attempts and verify a fresh authorized connection. |
| TLS trust failure | Fail closed. Check the CA chain and hostname before reconnecting. |
| Short TTL | Skip expired keys and verify that no persistent copy appears. |
| Concurrent source writes | Check capture coverage and replay ordering, including deletion. |
| Large key | Bound concurrency and compare transfer duration with the worker deadline. |
| Worker failure | Resume from the confirmed checkpoint and test duplicate handling. |
| Invalid endpoint | Stop the ramp and verify database identity, DNS and client pool refresh. |
| Target failure after writes | Preserve both histories and apply section 55 before any routing reversal. |

------------------------------------------------------------------------

# Part 16 --- Troubleshooting Matrix

## 75. Common Problems

| Symptom | First checks |
|---|---|
| Slow copy | Effective bandwidth, key sizes, TLS CPU and target ingestion |
| Missing keys | Expiration deadlines, filters, eviction and rejected writes |
| TTL mismatch | Unit conversion, clock skew and persistent-key handling |
| Application errors | Endpoint identity, certificate, credentials and command support |
| High target latency | Replication, persistence, connection churn and hot shards |
| Flat lag | Compare committed apply rate with incoming mutations |
| Memory pressure | Replica accounting, large objects and operational reserve |
| Incorrect stream behavior | Pending IDs, consumer offsets and delivery history |
| Incomplete search | Index schema, prefixes, progress and query parity |
| Unsafe rollback | Uncertain commits, target-only writes and competing writers |

------------------------------------------------------------------------

# Part 17 --- Production Runbooks

## 76. Migration Discovery

Inventory source/target, owners, workload, clients, versions, types/TTL,
dataset/workload, compatibility, RPO/RTO, and candidate strategy.

## 77. Qualification

Test network/TLS/auth, benchmark transfer, validate target capacity,
client/data compatibility, TTL, failure/resume, and validation
procedure.

## 78. Offline Migration

Announce the approved window. Verify recovery access, stop and drain source writes, then export the final state. Follow section 24 for the destructive import safeguards. Validate data and clients before enabling the target writer. Monitor both endpoints.

## 79. Online Migration

Establish change capture and a consistent snapshot boundary before copying. Transfer the baseline while retaining changes. Replay in order, validate and fence the source. Confirm the final positions under section 48 before designating the target writer. Stop if history or evidence is incomplete.

## 80. Cutover

The release owner reviews the final checkpoint, safety thresholds and recovery options. Verify that the previous writer is fenced, switch routing under the approved plan and confirm fresh connections to the target. Verify writes and reads, application errors, replication and source traffic before increasing the cohort.

## 81. Rollback

Freeze the ramp. Verify writer ownership and preserve both histories. If any target-only writes are possible, reconcile them before authorizing source writes. If reconciliation is unsafe, keep the old path fenced and escalate to the recovery owner. Verify application invariants and a single writer after recovery.

## 82. Post-Cutover

Validate application, data/TTL, capacity, HA/persistence,
Streams/Search, alerts, and source traffic.

## 83. Source Decommission

Use the [Chapter 47 retirement controls](./47-redis-enterprise-database-lifecycle-provisioning-configuration-engineering.md). Verify observation and rollback windows have closed, clients have moved, required backups are usable and approvals are current. Verify source identity again before removal. Keep monitoring active until removal and dependent service health are confirmed.

------------------------------------------------------------------------

# Part 18 --- Templates

## 84. Migration Plan

```text
Migration:
Owner:
Source:
Target:
Application:
Driver:
Workload type:
Dataset/key count:
Peak ops/sec:
Connections:
RPO/RTO:
Downtime:
Migration method:
Snapshot boundary and capture start:
Delta method:
Final contiguous position per partition:
Writer fencing mechanism and verification:
Reconciliation owner:
Validation:
Cutover:
Stop conditions:
Rollback:
Observation period:
Decommission:
```

## 85. Compatibility

```text
Source version:
Target version:
Client versions:
Data types:
Modules:
Persistence:
Eviction:
TLS/auth:
Streams:
Search:
Incompatibilities:
Remediation:
```

## 86. Rollback

```text
Trigger:
Decision owner:
Source writable state:
Target writable state:
Target-only writes possible?:
Reconciliation:
Endpoint reversal:
Validation:
Maximum safe rollback window:
Point of no return:
```

------------------------------------------------------------------------

# Part 19 --- Production Acceptance

## 87. Architecture & Compatibility

-   [ ] source/target documented;
-   [ ] workload classified;
-   [ ] consumers inventoried;
-   [ ] RPO/RTO/downtime defined;
-   [ ] versions/clients/types/features compatible;
-   [ ] TTL/Streams/Search behavior reviewed;
-   [ ] TLS/auth validated.

## 88. Capacity

-   [ ] dataset/key count measured;
-   [ ] large-key risk reviewed;
-   [ ] source impact tested;
-   [ ] target ingestion tested;
-   [ ] network throughput measured;
-   [ ] duration estimated;
-   [ ] failure headroom retained.

## 89. Migration & Cutover

-   [ ] initial copy tested;
-   [ ] delta handling tested where required;
-   [ ] checkpoint/retry tested;
-   [ ] throttling tested;
-   [ ] validation tested;
-   [ ] ten failure scenarios completed;
-   [ ] go/no-go complete;
-   [ ] traffic ramp/stop conditions defined;
-   [ ] rollback and point of no return defined.

## 90. Closure

-   [ ] post-cutover validation PASS;
-   [ ] observation period complete;
-   [ ] no unexpected source clients;
-   [ ] required backup retained;
-   [ ] source retirement approved;
-   [ ] dependencies cleaned up;
-   [ ] evidence retained.

------------------------------------------------------------------------

# 91. Knowledge Validation

1.  Why is copying keys not enough?
2.  Why classify the Redis workload first?
3.  Why inventory every consumer?
4.  Why compare source and target configuration?
5.  Why do versions matter?
6.  Why inventory data types?
7.  Why are TTLs part of correctness?
8.  Why can resetting TTL be wrong?
9.  Why do Streams need additional review?
10. Why can Search/index configuration need separate handling?
11. Why pre-test network/TLS?
12. Why does key count affect duration?
13. Why test target ingestion capacity?
14. How can migration affect source production?
15. What is the advantage of offline migration?
16. What complexity does online migration add?
17. Why is naive dual write dangerous?
18. When can cache rebuild be preferable?
19. What risk does a cold target create?
20. Why use canaries/waves?
21. Why avoid `KEYS *`?
22. Why is command-level migration not automatically a production
    strategy?
23. Why validate application behavior?
24. Why can key counts legitimately differ?
25. Why does DNS not move every client immediately?
26. Why does rollback become harder after target writes?
27. What is the point of no return?
28. Why retain an observation window?
29. Why need checkpoint/idempotency?
30. What must pass before source retirement?

------------------------------------------------------------------------

# 92. Hands-On Acceptance Checklist

-   [ ] Created synthetic Chapter 52 keys.
-   [ ] Recorded types and TTLs.
-   [ ] Built source/target inventories.
-   [ ] Completed compatibility matrix.
-   [ ] Measured dataset/key count/network.
-   [ ] Benchmarked migration throughput.
-   [ ] Tested source impact and target capacity.
-   [ ] Tested key-level migration safely.
-   [ ] Validated remaining TTL.
-   [ ] Validated representative data types.
-   [ ] Validated Streams/Search if used.
-   [ ] Completed application smoke test.
-   [ ] Completed canary migration.
-   [ ] Tested throttling and worker recovery.
-   [ ] Tested authentication/TLS failures.
-   [ ] Tested concurrent writes and large-key behavior.
-   [ ] Completed ten failure scenarios.
-   [ ] Completed cutover/rollback templates.
-   [ ] Completed post-cutover validation.
-   [ ] Completed source-retirement checklist.

------------------------------------------------------------------------

# 93. Cleanup

Stop lab workers and confirm no outstanding operations. Let expiring fixtures age out. After the approved observation period, verify the cluster, database UID and exact manifest-owned persistent keys on each disposable endpoint. Remove only the approved fixtures or retire the isolated lab database through section 83. A prefix match alone cannot establish ownership.

Remove dedicated credentials, temporary network changes, endpoints and restore targets after dependent checks. Preserve required backups and redacted evidence. Keep source retirement separate from test cleanup.

------------------------------------------------------------------------

# 94. Key Takeaways

1.  Migration is an application and data-consistency change, not just a
    copy.
2.  Workload classification determines strategy.
3.  All consumers must be discovered.
4.  Versions, features, security, and configuration require
    compatibility review.
5.  Data types and TTL semantics are correctness requirements.
6.  Streams and Search need additional validation.
7.  Key count and workload affect duration as much as bytes.
8.  Source headroom limits safe migration speed.
9.  Target capacity must include replication/persistence overhead.
10. Offline migration is simpler but costs downtime.
11. Online migration lowers downtime but increases consistency
    complexity.
12. Naive dual writes create ambiguous states.
13. Rebuilding cache can be safer than copying it.
14. Cold-cache cutover can overload the source.
15. Canary migration reduces blast radius.
16. Validation should include application behavior.
17. Accepted differences must be explained.
18. DNS changes do not immediately reconnect all clients.
19. Rollback becomes a data problem after target writes.
20. Define the point of no return before cutover.
21. Tooling should be observable, retry-safe, checkpointed, and
    throttled.
22. Large/hot keys can dominate migration behavior.
23. Target eviction can invalidate a migration.
24. Hypercare is part of migration.
25. Source retirement requires traffic, retention, rollback, and
    ownership gates.

------------------------------------------------------------------------

# 95. References

Check support against the deployed product and release. The following Redis documentation covers the commands and workflows used in this chapter.

- [DUMP](https://redis.io/docs/latest/commands/dump/)
- [RESTORE and ABSTTL](https://redis.io/docs/latest/commands/restore/)
- [MIGRATE compatibility](https://redis.io/docs/latest/commands/migrate/)
- [PEXPIRETIME](https://redis.io/docs/latest/commands/pexpiretime/)
- [PTTL](https://redis.io/docs/latest/commands/pttl/)
- [SCAN](https://redis.io/docs/latest/commands/scan/)
- [XPENDING](https://redis.io/docs/latest/commands/xpending/)
- [FT.INFO](https://redis.io/docs/latest/commands/ft.info/)
- [Import data and destination replacement](https://redis.io/docs/latest/operate/rs/databases/import-export/import-data/)
- [Export data and shard files](https://redis.io/docs/latest/operate/rs/databases/import-export/export-data/)
- [Scheduled backups](https://redis.io/docs/latest/operate/rs/databases/import-export/schedule-backups/)
- [Database replication](https://redis.io/docs/latest/operate/rs/databases/durability-ha/replication/)
- [Redis Software command compatibility](https://redis.io/docs/latest/operate/rs/references/compatibility/commands/)

# Next Chapter

[Chapter 53 — Redis Enterprise Client SDK Compatibility & Application Integration Engineering](./53-redis-enterprise-client-sdk-compatibility-application-integration-engineering.md)

Chapter 53 will cover client selection/versioning, connection lifecycle,
TLS/authentication, pooling, timeouts, retry safety, topology/failover
awareness, serialization, graceful shutdown, framework integration,
observability, compatibility testing, and client upgrades.
