# Chapter 65 — Redis Enterprise Active-Active CRDT Semantics & Conflict Engineering

[← Previous · 64](64-redis-enterprise-kubernetes-upgrade-backup-recovery-operations.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 66 →](66-redis-enterprise-active-active-operations-monitoring-failure-recovery.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 11 — Advanced Kubernetes, Active-Active & Platform Engineering\
**Level:** Advanced → Multi-Region Data Semantics & Conflict
Engineering\
**Audience:** SREs, DBREs, Platform Engineers, Redis Administrators,
Application Architects, Developers, Cloud Engineers\
**Lab type:** Active-Active architecture, CRDT semantics, concurrent
writes, convergence, partitions, application invariants, conflict
testing, observability, troubleshooting, runbooks, and production
acceptance

---

# 1. Objective

[Chapter 64](64-redis-enterprise-kubernetes-upgrade-backup-recovery-operations.md) covers recovery operations.
Here the starting question is what happens when two healthy regions
accept changes to the same data before they can synchronize.

Redis Enterprise Active-Active applies conflict rules specific to each
data type and operation. The lab compares what each client sees locally,
what survives synchronization and whether the outcome satisfies the
application’s business rule.

By the end of this chapter, you should be able to:

-   explain Active-Active architecture.
-   explain CRDT concepts.
-   distinguish replication lag from semantic conflict.
-   understand concurrent writes.
-   reason about convergence.
-   understand network-partition behavior.
-   identify application invariants that CRDT convergence does not
    automatically protect.
-   classify safe and unsafe workload patterns.
-   test conflicting operations.
-   define regional traffic behavior.
-   monitor convergence and replication health.
-   troubleshoot multi-region anomalies.
-   execute production runbooks and acceptance gates.

---

# 2. Core Production Principle

Ask two questions for every write. What may a client observe before
synchronization? What must remain true after all updates arrive?
For example, regional increments can merge correctly even when two
customers have already been promised the same seat.

---

# Part 1 — Why Active-Active

## 3. Regional Availability

Active-Active can help applications continue serving writes when one
participating region is unavailable, subject to the deployed
architecture and supported failure mode.

## 4. Locality

Clients can often use a geographically closer database endpoint,
reducing wide-area request latency.

## 5. Multi-Region Writes

Multiple sites can accept writes.

That is the capability that creates both value and semantic complexity.

---

# Part 2 — Traditional Primary/Replica Model

## 6. Simplified

``` text
Region A
  |
primary
  |
replication
  v
Region B replica
```

Writes are normally directed to one authority.

Conflict handling is simpler because concurrent independent writers are
limited.

---

# Part 3 — Active-Active Model

## 7. Simplified

Each region has a writable instance of the same logical database.
Local replication and failover protect availability inside each cluster.
Cross-region synchronization distributes changes between instances.
A local acknowledgment alone cannot prove that another region has received
the write. Treat application routing as a separate responsibility.

---

# Part 4 — The Distributed Systems Problem

## 8. Concurrent Operations

Imagine:

``` text
Region A writes X
Region B writes Y
```

before either region receives the other's operation.

The system must reconcile those operations.

---

# Part 5 — CRDT

## 9. Definition

CRDT stands for:

``` text
Conflict-Free Replicated Data Type
```

CRDT designs allow distributed replicas to process updates and converge
according to deterministic semantics without requiring every write to
synchronously coordinate with every region.

---

# Part 6 — Convergence

## 10. Desired Property

Compare the logical value after all participants have incorporated the same updates. For a repeatable test, stop writers, exclude eviction and unintended expiration, let outstanding changes drain and compare using type-aware reads. A set can have different enumeration orders at two sites and still be equal.

After communication is restored and all relevant operations propagate:

``` text
Region A state == Region B state
```

according to the data type's defined semantics.

---

# Part 7 — Eventual Convergence

## 11. Time Window

During propagation:

``` text
Region A may temporarily observe state A
Region B may temporarily observe state B
```

After synchronization:

``` text
both converge
```

Applications must tolerate the expected convergence window.

---

# Part 8 — Strong Consistency vs Active-Active

## 12. Different Goal

Redis documents **strong eventual consistency** for Active-Active.
Replicas that have processed the same updates agree on the logical state
under the data type’s rules. This provides neither a fixed replication
deadline nor immediate read-after-write visibility after a region switch.
For an operation requiring current global state, route it to an authority
that can enforce that requirement or defer it during a partition.

---

# Part 9 — Replication Delay

## 13. Not Automatically Conflict

If Region A writes a key and Region B has not received it yet:

``` text
temporary difference
```

may simply be replication delay.

A conflict involves concurrent or competing operations whose combination
must follow defined semantics.

---

# Part 10 — Causality

## 14. Concept

Redis offers an optional causal consistency setting for ordering related operations on a given key. Record its value before testing. Changes affect subsequent operations. Budget for extra replication traffic and memory. This option provides no global transaction order across unrelated keys.

If operation B is based on seeing operation A:

``` text
A -> B
```

they have a causal relationship.

If two operations occur independently without seeing one another, they
may be concurrent.

---

# Part 11 — Concurrent Writes

## 15. Example

Assume two ordinary string `SET` operations on the same key. Redis resolves concurrent assignments using the rule in section 23. A workflow that requires a unique approval must authorize that transition before sending notifications or executing other side effects.

Starting state:

``` text
status = pending
```

During partition:

``` text
Region A -> status = approved
Region B -> status = rejected
```

The eventual result depends on the exact data type and conflict
semantics.

Do not invent business meaning from the final technical value.

---

# Part 12 — Business Conflict

## 16. Important

Even if the database converges deterministically:

``` text
technical conflict resolved
```

does not necessarily mean:

``` text
business conflict resolved correctly
```

The application must decide whether concurrent `approved` and `rejected`
updates are allowed.

---

# Part 13 — Application Invariant

## 17. Definition

An invariant is a business rule that must remain true.

Examples:

``` text
inventory cannot be negative
one seat cannot be sold twice
a workflow cannot be both approved and rejected
balance must obey accounting rules
```

CRDT convergence does not automatically preserve arbitrary application
invariants.

---

# Part 14 — Workload Classification

## 18. Before Active-Active

Classify each key/data model:

``` text
cache
session
counter
set membership
profile/document
workflow state
lock/coordination
financial state
inventory
queue/event stream
```

Then validate semantics.

---

# Part 15 — Cache Workloads

## 19. Often Easier

Derived/rebuildable cache data may tolerate temporary regional
differences better than authoritative transactional state.

Still validate:

``` text
TTL
invalidation
staleness
source load
```

---

# Part 16 — Session Workloads

## 20. Questions

A logout accepted in A might not yet be visible in B. If immediate revocation is required, check a trusted authority on each protected request or refuse access when that check is unavailable.

Ask:

``` text
Can user traffic move regions?
Can concurrent session updates occur?
What happens to logout/revocation?
What is acceptable staleness?
```

---

# Part 17 — Counters

## 21. Semantics Matter

On an absent key, A runs `INCRBY visits 8` and B independently runs
`INCRBY visits 5`. With both increments accepted once, the converged
value is 13. If A issues the increment again after an ambiguous timeout
and both attempts execute, the result is 21. Replication convergence
cannot identify a retried business request.

Redis documents a 59-bit limit for Active-Active counters. Check the
deployed release and expected range. Keep this experiment free of
`SET`, resets, expiration and deletion. Two assignments of computed totals
use different conflict rules.

---

# Part 18 — Sets

## 22. Add/Remove Concurrency

Redis sets use observed-remove semantics. A removal can cancel only
additions that the removing site has observed. An unseen concurrent
addition survives. To exercise a real remove and re-add, first replicate
a member to both sites, then use the sequence in section 62. An
`SREM` returning zero for an absent member is a useful control but
does not demonstrate the removal of an existing addition.

---

# Part 19 — Registers / Scalar Values

## 23. Concurrent Assignment

For ordinary string assignments, when replication cannot establish
their order, Redis compares the server wall-clock timestamps recorded
with the writes. The later timestamp wins. Without that evidence, either
submitted value is a possible winner. Request launch times on two clients
cannot predict it. Never use that winner to decide which authorization
was legitimate.

---

# Part 20 — Hashes / Documents

## 24. Field-Level Design

A hash can preserve independent updates. If A runs `HSET prefs lang en`
and B runs `HSET prefs theme dark`, both fields should survive. Compare
fields by name. Competing assignments to one string field use string
semantics. A concurrent field update unseen by an `HDEL` survives that
removal. A serialized JSON string written with `SET` has a single
assignment boundary.

---

# Part 21 — Whole-Object Rewrite

## 25. Risk

Application pattern:

``` text
GET entire object
modify one field locally
SET entire object
```

can overwrite unrelated concurrent changes.

This is risky even outside Active-Active and deserves extra scrutiny in
multi-region designs.

---

# Part 22 — Partial Updates

## 26. Better Conflict Isolation

Where data type semantics support it, updating only the intended field
can reduce accidental conflict surface.

---

# Part 23 — Read-Modify-Write

## 27. Race

Even a locally atomic check and update can succeed independently in two regions. Lua or transaction boundaries at one site do not establish a global lock. Check command and slot restrictions before choosing a multi-key design.

Pattern:

``` text
read X
calculate new X
write X
```

may be unsafe under concurrent regional writers.

Prefer atomic operations whose Active-Active semantics are explicitly
supported.

---

# Part 24 — Distributed Locks

## 28. Caution

Suppose a lock key is absent in both regions. During isolation each
site can accept a conditional create locally. Both clients could enter
the critical section before the lock value converges. Use a coordination
service with the necessary consistency guarantees and enforce fencing
at the protected resource.

---

# Part 25 — Leader Election

## 29. Caution

Leader election requires stronger coordination properties than ordinary
convergent data.

Use an appropriate coordination system/design when uniqueness is
required.

---

# Part 26 — Inventory

## 30. Example Invariant

Start with a synchronized counter of 1. Two sites independently see 1, accept different orders and each issue `DECRBY stock 1`. Both local replies can be 0. The merged counter is −1. A single fenced reservation authority or disjoint regional quotas with a controlled transfer protocol can prevent overselling.

``` text
stock >= 0
```

Two regions independently selling the last item can violate the business
invariant even if Redis later converges.

Use application architecture designed for scarce-resource coordination.

---

# Part 27 — Financial Balance

## 31. High Risk

A balance often requires:

``` text
ordering
auditability
atomic business transactions
invariant protection
```

Do not treat a generic Active-Active key as a replacement for a ledger
design.

---

# Part 28 — Idempotency

## 32. Essential

A UUID identifies a request. To enforce one effect, commit the ID and outcome together under an authority that serializes competing attempts. Two disconnected regions can each accept the same previously unseen ID. A converged set of IDs cannot undo two shipments.

Cross-region retries can duplicate application operations unless
requests have idempotency semantics.

Example:

``` text
operation_id = globally unique request identifier
```

Track business operations, not only network attempts.

---

# Part 29 — Retry Behavior

## 33. Ambiguous Outcome

If a client times out after sending a write:

``` text
write may have succeeded
```

A blind retry can duplicate non-idempotent business behavior.

Chapter 53 retry engineering applies.

---

# Part 30 — Regional Affinity

## 34. Useful Pattern

Where practical:

``` text
Region A users -> Region A endpoint
Region B users -> Region B endpoint
```

reduces cross-region client latency.

Replication still distributes updates.

---

# Part 31 — Traffic Failover

## 35. Separate Layer

Active-Active database availability does not automatically redirect
applications.

Traffic systems may include:

``` text
DNS
GSLB
service mesh
load balancer
application routing
```

---

# Part 32 — Failover vs Active-Active

## 36. Terminology

In Active-Active:

``` text
database may already be writable in surviving region
```

Application traffic still needs to move there.

This differs from promoting a passive database replica.

---

# Part 33 — Network Partition

## 37. Scenario

``` text
Region A  X  Region B
```

Both regions may continue local operations according to the supported
Active-Active design.

Updates accumulate until connectivity returns.

---

# Part 34 — Partition Duration

## 38. Operational Risk

Longer partition can mean:

``` text
more divergent operations
larger synchronization work
greater business-semantic exposure
```

Monitor partition duration.

---

# Part 35 — Partition Healing

## 39. Convergence

Check whether the link resumed with partial synchronization or required a full copy. Exhausted backlog, incompatible configuration or insufficient memory can delay or prevent convergence. Restored connectivity alone cannot establish that missing operations have arrived.

When connectivity returns:

``` text
replication resumes
operations propagate
CRDT semantics merge state
replicas converge
```

Do not immediately declare recovery complete.

---

# Part 36 — Post-Partition Validation

## 40. Check

``` text
replication healthy
regions converged
application invariants validated
backlog cleared
latency normal
traffic routing normal
```

---

# Part 37 — Conflict Domain

## 41. Design

The more unrelated business state packed into one conflict unit, the
larger the risk of concurrent updates interfering.

Use key/data modeling deliberately.

---

# Part 38 — Key Ownership

## 42. Optional Strategy

Some applications reduce conflict by assigning natural ownership:

``` text
tenant home region
user home region
entity home region
```

while retaining Active-Active availability for failure.

---

# Part 39 — Home-Region Pattern

## 43. Normal Operation

Routing preference alone cannot fence a stale writer. Before transferring ownership, prevent the old writer from committing, verify the authoritative state and activate the new owner under a fresh ownership epoch that the protected resource enforces.

``` text
entity A writes primarily in Region A
entity B writes primarily in Region B
```

During disaster, ownership can move through an explicit procedure.

This reduces routine concurrent conflicts.

---

# Part 40 — Global Writers

## 44. Higher Complexity

If every entity is actively written from every region, conflict testing
must be much more comprehensive.

---

# Part 41 — Timestamps

## 45. Dangerous Assumption

Do not use application wall-clock timestamps as a universal
conflict-resolution mechanism.

Clocks can differ, and product CRDT semantics may not use application
timestamps the way you expect.

---

# Part 42 — Clock Skew

## 46. Operational

Server clock skew matters for concurrent string assignments. Monitor time synchronization at each participant. A timestamp stored by the client inside a value is application data and does not select the Redis winner.

Maintain accurate time synchronization for:

``` text
logs
incident correlation
certificates
application behavior
```

But do not assume clock synchronization turns distributed operations
into globally ordered transactions.

---

# Part 43 — TTL

## 47. Expiration

When two sites concurrently extend the same key’s expiration, Redis
preserves the longer expiration. A successful concurrent `PERSIST` can
win over a finite deadline. Start with an expiring key when testing
`PERSIST` so it can actually remove a TTL. Compare remaining lifetimes
with elapsed time and clock tolerance. Do not generalize this rule to
every combination of replacement, deletion and expiration.

---

# Part 44 — Delete vs Update

## 48. Critical Conflict

For an existing stream, a `DEL` at A removes entries A observed.
A concurrent `XADD` at B that A could not see survives synchronization.
Use the same principle for the hash-field exercise in section 63.
Check the command pair and data type before predicting any other result.

---

# Part 45 — Recreate After Delete

## 49. Scenario

Logical deletion can leave a tombstone until all participants have observed the removal. During isolation, heavy churn can retain metadata. Monitor memory and garbage collection. For entities that must never inherit an old update, include an immutable generation in the key and protect selection of the current generation.

``` text
delete
then recreate
```

can be semantically different from:

``` text
update existing
```

Test lifecycle workflows.

---

# Part 46 — Schema Version

## 50. Multi-Region Deployment

If application versions differ temporarily across regions:

``` text
Region A writes schema v2
Region B still expects v1
```

Active-Active can expose compatibility problems quickly.

Use backward-compatible deployment patterns.

---

# Part 47 — Rolling Application Deployments

## 51. Contract

During rolling/multi-region deployment:

``` text
old reader must tolerate new data
new reader must tolerate old data
```

until all regions are upgraded.

---

# Part 48 — JSON / Search / Vector

## 52. Capability Semantics

For supported Redis JSON deployments, concurrent `JSON.SET` operations creating different documents at the same previously absent root use the smaller instance ID to select the winner. This specific rule cannot be generalized to every JSON path operation. Qualify indexing and query visibility separately.

Advanced capabilities can have additional Active-Active support
constraints and semantics.

Validate exact support for:

``` text
JSON
Search
vector
other modules/capabilities
```

against current product documentation.

---

# Part 49 — Streams / Messaging

## 53. Semantics

With multiple regional producers, `XREAD` can skip entries that arrive
behind an advanced cursor. Redis recommends `XREADGROUP` for iteration
in this situation. After traffic moves, consumers may receive entries
again, including acknowledged ones. Make processing idempotent. Ordering
within one reply does not guarantee increasing IDs across successive
replies. Prefer server-generated IDs and use a business event ID for
deduplication.

---

# Part 50 — Pub/Sub

## 54. Ephemeral Messaging

Redis Pub/Sub uses at-most-once delivery. A disconnected subscriber can miss messages permanently.

Do not use Active-Active database assumptions to infer cross-region
Pub/Sub guarantees.

---

# Part 51 — Consistency Requirement Matrix

## 55. Template

| Data | Required property | Decision before enabling regional writes |
| --- | --- | --- |
| Rebuildable cache | Bounded staleness | Define invalidation and source fallback |
| Session | Revocation honored | Enforce the security deadline independently |
| Usage counter | Count each event once | Coordinate retries or accept documented error |
| Inventory | No oversell | Serialize reservations or allocate disjoint rights |
| Ledger | Auditable, ordered postings | Keep the authoritative transaction in a ledger |

---

# Part 52 — Conflict Matrix

## 56. Test Every Important Pair

| Initial state on both sites | A | B | Expected after synchronization |
| --- | --- | --- | --- |
| String pending | Assign approved | Assign rejected | One submitted string under section 23 |
| Counter absent | Increment by 8 | Increment by 5 | 13, once per accepted operation |
| Member present | Remove | Remove then re-add | Member present |
| Hash field present | Delete field | Update field | Updated field survives |
| Key with ample lifetime | Expire in 300 s | Expire in 900 s | Later deadline, adjusted for elapsed time |
| Existing stream | Delete stream | Append entry | Unobserved appended entry survives |

These predictions assume each site has completed its local sequence before
receiving the other site's changes. Record command replies and the exact
server version alongside the final reads.

### Offline exercise

This small Python model represents individual accepted operations with
unique tags. Combining histories by event identity prevents counting the same recorded event twice.
A client retry accepted as a second command gets another tag. The model
illustrates the reasoning for counters and observed removals only. It
does not implement the Redis replication protocol or predict timestamps.

```python
def total(initial, *histories):
    deltas = {}
    for history in histories:
        for tag, delta in history:
            if tag in deltas and deltas[tag] != delta:
                raise ValueError("Conflicting event identity")
            deltas[tag] = delta
    return initial + sum(deltas.values())


def visible(adds, removed_tags):
    return {member for tag, member in adds if tag not in removed_tags}


east = {("east-1", 8)}
west = {("west-1", 5)}
print(total(0, east, west, east))                 # 13
print(total(0, east, west, {("east-2", 8)}))     # 21
print(total(1, {("sale-A", -1)}, {("sale-B", -1)}))  # -1
print(visible({("old", "blue"), ("new", "blue")}, {"old"}))  # {'blue'}
```

---

# Part 53 — Lab Environment

## 57. Requirements

Use a dedicated disposable Active-Active lab with two verified regional
endpoints. Record versions, database identity, participating sites, causal
consistency setting, memory headroom and supported commands. Use scoped
credentials over TLS with hostname and CA verification. Disable automatic
write retries for these experiments and exclude other writers.

For each test, synchronize the initial state, then run the two regional
sequences with evidence that neither side observed the other’s operation.
An approved isolation exercise under sections 65–66 can establish this.
Near-simultaneous client requests alone are inconclusive. If isolation is
unavailable, run the sequential control and label the conflict unverified.
After healing, stop test writes, check link recovery, and compare every
site over an agreed observation period. Record timeouts as failures or
unresolved observations, never as passes.

---

# Part 54 — Lab Namespace

## 58. Isolate

Reserve a unique prefix such as `tutorial:chapter65:RUN_ID:` and replace
RUN_ID with a new random identifier. In sections 59–64, each short key
name stands for a distinct key under that prefix. Expand it before use.
Confirm absence at all sites and record exact keys created in this run.
Abort on a collision. The commands below are lab instructions for two
authenticated regional clients.

---

# Part 55 — Baseline Replication Test

## 59. Test

Use a fresh probe key. In A run `SET probe marker-a NX` and require
success. Read it locally with `GET probe`. Poll B with a bounded deadline
until it returns the same marker. Record the timing as in section 71.
Repeat from B with another fresh key and marker. Run this control before
introducing any fault.

---

# Part 56 — Concurrent String Assignment Test

## 60. Test

Initialize `SET status pending` and verify both sites. Under the section
57 concurrency conditions, run `SET status approved` in A and
`SET status rejected` in B. Record local replies and reads. After healing,
both `GET status` results must agree on a submitted value. This verifies
agreement only. To test causal order separately, let B read A’s change
before B writes and check that the subsequent assignment propagates.

---

# Part 57 — Increment Test

## 61. Test

Use an absent key. Run `INCRBY visits 8` in A and `INCRBY visits 5` in B.
With complete isolation the local replies are 8 and 5. After healing,
require `GET visits` to return 13 at each site. A timeout creates an
unknown outcome. Record it and repeat on a fresh key without replaying
the uncertain command.

---

# Part 58 — Add/Remove Test

## 62. Test

Seed `SADD colors blue anchor` and confirm both members at both sites.
The anchor keeps the set present during removal. Under
isolation, A runs `SREM colors blue`. B runs `SREM colors blue` followed
by `SADD colors blue`. Require all three replies to be 1. B created a new
addition that A could not observe. After healing, `SISMEMBER colors blue`
should return 1 at both sites. As a control, remove it after synchronization
and verify that both sites eventually return 0.

---

# Part 59 — Delete/Update Test

## 63. Test

Seed `HSET profile name old keep yes` and wait for both fields at both
sites. A runs `HDEL profile name` while B runs `HSET profile name new`.
On an existing field, an HSET reply of 0 means no new field was added.
After synchronization, verify `HGET profile name` returns `new` and
`HGET profile keep` returns `yes`. Record whether this is acceptable for
the application’s deletion policy.

---

# Part 60 — TTL Test

## 64. Test

Seed a fresh key using `SET deadline sample EX 1800` and verify at both
sites. Under isolation apply `EXPIRE deadline 300` in A and
`EXPIRE deadline 900` in B. Require both replies to be 1 and heal well
before the earlier deadline. Check that `TTL deadline` tracks the longer
deadline with elapsed time deducted. Repeat on another expiring key with
`PERSIST` in B instead. Require a successful removal and eventually TTL
−1 for a persistent key. TTL −2 indicates an absent key.

---

# Part 61 — Partition Lab

## 65. High Risk

Use only a platform-approved nonproduction mechanism with a named
recovery owner, independent access to reverse the fault and automatic
expiry. Confirm that no production or shared path is affected. Establish
duration, backlog, memory and error limits before starting.

Record healthy bidirectional probes. Isolate the approved test link and
confirm loss of propagation in both directions while local reads and writes
remain available. Run one bounded case. Remove the fault at the deadline
or immediately on any stop condition. Verify both link directions, drain
or resynchronization, expected values and business invariants before
starting another test.

---

# Part 62 — Partition Stop Conditions

## 66. Define

Stop the lab if:

``` text
unexpected database degradation
resource saturation
uncontrolled replication backlog
unrelated workload affected
recovery exceeds approved limit
```

---

# Part 63 — Conflict Logging

## 67. Application Evidence

Use pseudonymous entity IDs. Keep credentials, full customer values and session tokens out of logs. Record both a stable business operation ID and distinct attempt IDs so a client retry is distinguishable from replication.

Log business operation IDs and region identity.

Example fields:

``` text
operation_id
entity_id
region
application_version
operation_type
timestamp
result
```

Do not log sensitive values unnecessarily.

---

# Part 64 — Region Tagging

## 68. Observability

Include region in:

``` text
metrics
logs
traces
alerts
```

Without region labels, multi-region incidents are difficult to
reconstruct.

---

# Part 65 — Replication Monitoring

## 69. Monitor

For Redis Enterprise Active-Active Database (REAADB) resources, compare `status.status` with `status.replicationStatus` and the individual site links. An active local database can have a broken replication path. Where supported, inspect shard-level `INFO CRDT` telemetry for peers, backlog, full and partial synchronization, and tombstone collection.

Use supported Redis Enterprise metrics/status for:

``` text
Active-Active connectivity
replication health
sync state
lag/backlog where exposed
database state
```

Exact metrics depend on version.

---

# Part 66 — Application Monitoring

## 70. Per Region

Track:

``` text
request rate
P50/P95/P99
errors
Redis timeouts
retry rate
fallback
```

by region.

---

# Part 67 — Convergence SLO

## 71. Define

For a single-writer probe, measure from local acknowledgment to the first remote observation with one monotonic clock. Report the polling interval, sample count, p95, p99 and timeouts separately for each direction. A timed-out sample is a lower bound on delay. After a partition, time recovery from link restoration separately.

If the business depends on cross-region visibility, define an acceptable
convergence expectation.

Do not promise a number without measuring the deployed architecture.

---

# Part 68 — WAN Monitoring

## 72. Track

``` text
latency
packet loss
jitter
availability
bandwidth
```

between participating regions.

---

# Part 69 — Replication Bandwidth

## 73. Capacity

Replication traffic depends on workload.

Estimate:

``` text
write rate
average replicated operation/data size
number of participating sites
recovery/backlog traffic
```

Benchmark rather than relying only on estimates.

---

# Part 70 — Partition Backlog

## 74. Recovery Capacity

At 2 MiB/s of replicated changes on one path, 120 seconds of isolation produces about 240 MiB of work. With 8 MiB/s effective replay and 2 MiB/s ongoing writes, catch-up takes at least 40 seconds under ideal conditions. If replay cannot exceed new writes, the queue cannot drain. This estimate assumes retained history and excludes full synchronization.

After a partition, synchronization can create additional:

``` text
network
CPU
storage
```

load.

Reserve headroom.

---

# Part 71 — Hot Keys

## 75. Multi-Region

A hot key written concurrently from several regions can create:

``` text
high replication traffic
contention at application semantic level
large conflict surface
```

Review Chapter 18 hot-key principles.

---

# Part 72 — Large Values

## 76. WAN Cost

Large replicated values increase:

``` text
bandwidth
convergence time
recovery traffic
```

Use bounded values and partial updates where appropriate.

---

# Part 73 — Region Count

## 77. Complexity

More participating regions can increase:

``` text
network paths
failure combinations
operational complexity
conflict opportunities
```

Do not add regions without a business requirement.

---

# Part 74 — Two-Region Caveat

## 78. Availability Architecture

Two regions may satisfy some business designs, but resilience decisions
must account for the exact Active-Active product architecture and
external dependencies.

Do not reduce distributed-system design to "two is always enough."

---

# Part 75 — Three-Region Considerations

## 79. Tradeoff

Three sites create three unordered site pairs and six directed propagation checks. Include a test where two sites communicate while the third is isolated. Record settings and link health for all three.

An additional region can improve some resilience options but increases:

``` text
cost
network
testing
traffic routing
operational complexity
```

Evaluate deliberately.

---

# Part 76 — Security

## 80. Cross-Region Trust

Protect:

``` text
remote cluster credentials
TLS
certificates
network paths
RBAC
secret rotation
```

Active-Active expands the trust boundary.

---

# Part 77 — Certificate Expiry

## 81. Failure Mode

A certificate problem can break cross-region communication even when
local Redis remains healthy.

Monitor expiration and test rotation.

---

# Part 78 — Credential Rotation

## 82. Multi-Site

Coordinate rotation so participating regions do not lose
trust/connectivity.

Use supported procedures.

---

# Part 79 — Application Failover Test

## 83. Beyond Database

If the failed site is unavailable, a complete synchronization check may be impossible. Quantify the last confirmed visibility point, get approval for any exposure and block operations requiring stronger guarantees. Verify TLS hostname and CA trust at the destination.

Test:

``` text
client traffic moves to surviving region
endpoint resolves
credentials work
capacity sufficient
business operations succeed
```

---

# Part 80 — Region Return

## 84. Rejoin

When a failed region returns:

``` text
do not immediately send full traffic
```

First validate:

``` text
Redis health
Active-Active sync
capacity
application version
network
```

---

# Part 81 — Traffic Ramp

## 85. Controlled

A useful pattern:

``` text
0% -> small canary -> partial -> full
```

while monitoring:

``` text
errors
P99
replication
business correctness
```

---

# Part 82 — Failure Scenario 1: Concurrent Scalar Writes

## 86. Test

For scenarios 86–95, follow the isolation, evidence and stop rules in sections 57–66. Keep simulations, inconclusive races and verified live outcomes separate. Use a new run ID for every repetition.

Write conflicting scalar values from two regions.

Record documented final semantics and convergence.

---

# Part 83 — Failure Scenario 2: Concurrent Increments

## 87. Test

Perform increments from both regions using a supported operation.

Validate final result.

---

# Part 84 — Failure Scenario 3: Add vs Remove

## 88. Test

Perform concurrent membership add/remove.

Validate documented result.

---

# Part 85 — Failure Scenario 4: Delete vs Update

## 89. Test

Delete in one region and update in another.

Validate final state and application expectation.

---

# Part 86 — Failure Scenario 5: TTL vs Update

## 90. Test

On a separate synchronized hash, issue `EXPIRE` in A and `HSET` on a field in B. Record field presence, TTL and later disappearance against the release-specific rule. This pair differs from the competing deadlines in section 64.

Exercise expiration and update concurrency.

Validate whether application freshness assumptions remain safe.

---

# Part 87 — Failure Scenario 6: Network Partition

## 91. Test

Partition only the approved lab.

Continue local writes, restore connectivity, measure convergence.

---

# Part 88 — Failure Scenario 7: Replication Backlog

## 92. Test

Generate bounded writes during a short approved partition.

Measure recovery load and time.

---

# Part 89 — Failure Scenario 8: Application Retry

## 93. Test

Force an ambiguous client timeout in a lab.

Verify idempotency prevents duplicate business effect.

---

# Part 90 — Failure Scenario 9: Region Traffic Shift

## 94. Test

Move test traffic from one region to another.

Validate endpoint, capacity, credentials, latency, and correctness.

---

# Part 91 — Failure Scenario 10: Region Rejoin

## 95. Test

Restore a previously isolated lab region.

Validate synchronization before traffic ramp.

---

# Part 92 — Troubleshooting Matrix

## 96. Common Problems

| Symptom | First checks |
| --- | --- |
| Briefly different values | Directional propagation delay and operation order |
| Persistent difference | Link state, lag, memory, full sync and continuing writes |
| Unexpected converged value | Command pair, type, clock evidence and expiry |
| Duplicate action | Attempt IDs, timeout and deduplication boundary |
| Invariant violated | Write ownership and concurrency control |
| Local writes succeed but remote reads stay stale | Peer connectivity and backlog |
| Rejoin causes a spike | Replay rate, full sync, CPU and memory |
| Site cannot join | RERC identity, TLS, network and compatible versions |
| Traffic shift fails | DNS, authentication, routing and surviving capacity |

---

# Part 93 — Runbook 1: Cross-Region Divergence

## 97. Procedure

``` text
1. identify key/data type.
2. identify operation history/regions.
3. inspect Active-Active health.
4. inspect WAN.
5. determine replication delay vs conflict.
6. consult documented data-type semantics.
7. validate eventual convergence.
8. assess business correctness.
```

---

# Part 94 — Runbook 2: Network Partition

## 98. Procedure

``` text
1. identify affected regional path.
2. confirm local database health.
3. protect application traffic.
4. monitor replication state/backlog.
5. control write/retry amplification if needed.
6. restore network.
7. monitor convergence.
8. validate business invariants.
```

---

# Part 95 — Runbook 3: Unexpected Conflict Result

## 99. Procedure

``` text
1. capture operation sequence.
2. identify data type/commands.
3. identify concurrent regions.
4. verify product semantics.
5. reproduce in isolated lab.
6. determine application-design mismatch.
7. redesign conflict domain/operation.
8. add regression test.
```

---

# Part 96 — Runbook 4: Duplicate Operation

## 100. Procedure

``` text
1. identify operation ID.
2. inspect client timeout/retry.
3. inspect both regional logs.
4. determine whether write succeeded before retry.
5. apply idempotency control.
6. correct duplicate business state if required.
7. update client retry policy.
8. add failure test.
```

---

# Part 97 — Runbook 5: Region Traffic Shift

## 101. Procedure

For planned shifts, require healthy synchronization. During an outage, use the degraded-service decision in section 83. Never infer a zero-loss cutover from the destination accepting writes.

``` text
1. validate target-region Redis health.
2. validate Active-Active sync.
3. validate capacity.
4. validate DNS/LB/security.
5. shift canary traffic.
6. monitor P99/errors/business operations.
7. ramp gradually.
8. record steady state.
```

---

# Part 98 — Runbook 6: Region Rejoin

## 102. Procedure

``` text
1. restore regional infrastructure.
2. validate Redis/Operator health.
3. validate remote-cluster connectivity.
4. monitor synchronization.
5. wait for supported healthy/converged state.
6. validate application version/security.
7. ramp traffic gradually.
8. confirm global steady state.
```

---

# Part 99 — Runbook 7: Replication Recovery Load

## 103. Procedure

``` text
1. confirm partition healed.
2. monitor WAN throughput.
3. monitor Redis CPU/memory.
4. monitor application P99.
5. identify backlog/recovery pressure.
6. reduce nonessential load if required.
7. wait for healthy convergence.
8. validate headroom and update capacity model.
```

---

# Part 100 — Runbook 8: Business Invariant Violation

## 104. Procedure

``` text
1. stop/limit affected workflow if required.
2. preserve operation history.
3. identify concurrent regional writes.
4. separate CRDT correctness from business correctness.
5. repair business state using approved process.
6. redesign invariant protection.
7. add multi-region concurrency tests.
8. document corrective action.
```

---

# Part 101 — Data Semantics Template

## 105. Record

``` text
Key/data model:
Business owner:
Data type:
Commands:
Regions writing:
Staleness allowed:
Concurrent writes expected:
Conflict pairs:
Documented CRDT behavior:
Business invariant:
Idempotency:
TTL:
Delete semantics:
Test evidence:
```

---

# Part 102 — Regional Architecture Template

## 106. Record

``` text
Region A:
Region B:
Additional regions:
Redis versions:
Operator versions:
RERC resources:
REAADB:
WAN:
Expected latency:
Traffic routing:
Home-region strategy:
Failover strategy:
Rejoin strategy:
Capacity/site:
Security:
```

---

# Part 103 — Conflict Test Template

## 107. Record

``` text
Test:
Initial state:
Region A operation:
Region B operation:
Database build and causal setting:
Run ID and attempt IDs:
Evidence of concurrency:
Fault start and end (UTC):
Immediate A result:
Immediate B result:
Final A result:
Final B result:
Convergence time:
Expected semantics:
Business expectation:
Outcome (pass, fail, inconclusive or unexecuted):
```

---

# Part 104 — Production Acceptance

## 108. Architecture

-   [ ] participating regions documented.
-   [ ] Active-Active resources documented.
-   [ ] joint version compatibility verified.
-   [ ] WAN path documented.
-   [ ] traffic routing documented.
-   [ ] per-region capacity validated.
-   [ ] security/trust documented.

## 109. Data Semantics

-   [ ] every critical data model classified.
-   [ ] commands inventoried.
-   [ ] concurrent-write patterns documented.
-   [ ] conflict semantics verified.
-   [ ] TTL semantics tested.
-   [ ] delete/update semantics tested.
-   [ ] application invariants documented.
-   [ ] unsafe coordination workloads identified.
-   [ ] idempotency implemented where required.

## 110. Failure / Recovery

-   [ ] network partition tested/tabletopped.
-   [ ] backlog recovery measured.
-   [ ] region traffic shift tested.
-   [ ] region rejoin tested.
-   [ ] convergence validated.
-   [ ] business correctness validated.
-   [ ] WAN monitoring configured.
-   [ ] Active-Active monitoring configured.

## 111. Operational Acceptance

-   [ ] conflict regression suite exists.
-   [ ] region labels present in observability.
-   [ ] stop conditions documented.
-   [ ] ten failure scenarios completed.
-   [ ] eight runbooks reviewed.
-   [ ] production acceptance completed.

---

# 112. Knowledge Validation

1.  Why does Active-Active create semantic complexity?
2.  What is a CRDT?
3.  What does convergence mean?
4.  Why can regions temporarily show different values?
5.  What is the difference between replication delay and conflict?
6.  What is causality?
7.  What is a concurrent operation?
8.  Why can technical convergence still produce a business problem?
9.  What is an application invariant?
10. Why should workloads be classified before Active-Active adoption?
11. Why are cache workloads often easier than scarce inventory?
12. Why must counter operations use documented semantics?
13. Why are add/remove conflicts important?
14. Why are whole-object rewrites risky?
15. Why can read-modify-write be unsafe across regions?
16. Why are distributed locks a special concern?
17. Why can inventory invariants fail under independent regional writes?
18. Why is idempotency important?
19. Why does Active-Active not automatically route application traffic?
20. What happens conceptually during a network partition?
21. Why should recovery include post-partition business validation?
22. What is a conflict domain?
23. How can home-region ownership reduce conflicts?
24. Why should application timestamps not be treated as universal
    conflict resolution?
25. Why must TTL and delete/update concurrency be tested?
26. Why must application versions be backward compatible across regions?
27. Why should WAN and replication be monitored together?
28. Why does partition recovery require resource headroom?
29. Why should a returning region not immediately receive full traffic?
30. What must pass before Active-Active data semantics are
    production-ready?

---

# 113. Hands-On Acceptance Checklist

-   [ ] Documented participating regions.
-   [ ] Documented RERC/REAADB resources.
-   [ ] Verified version compatibility.
-   [ ] Classified critical data models.
-   [ ] Inventoried Redis commands.
-   [ ] Documented business invariants.
-   [ ] Documented idempotency requirements.
-   [ ] Established isolated Chapter 65 namespace/database.
-   [ ] Tested A-to-B propagation.
-   [ ] Tested B-to-A propagation.
-   [ ] Measured convergence.
-   [ ] Tested concurrent scalar writes.
-   [ ] Tested concurrent increments where supported.
-   [ ] Tested add/remove where supported.
-   [ ] Tested delete/update.
-   [ ] Tested TTL/update.
-   [ ] Tested approved network partition.
-   [ ] Measured backlog recovery.
-   [ ] Tested ambiguous retry/idempotency.
-   [ ] Tested regional traffic shift.
-   [ ] Tested region rejoin.
-   [ ] Validated application business state.
-   [ ] Added region labels to telemetry.
-   [ ] Reviewed WAN monitoring.
-   [ ] Reviewed Active-Active monitoring.
-   [ ] Completed conflict regression suite.
-   [ ] Completed ten failure scenarios.
-   [ ] Completed eight runbooks.
-   [ ] Completed production acceptance.

---

# 114. Cleanup

First remove the fault, restore routing and stop all lab writers. Confirm
synchronization and capture the final evidence. Delete only the small,
disposable keys recorded as created by this run, one exact key at a time
from one healthy participant using the approved cleanup identity.
Confirm absence at every site and investigate any reappearance.

Redis documents blocking behavior for `UNLINK` on Active-Active databases.
Avoid wildcard deletion, bulk flushes and unbounded cleanup. If ownership
or convergence is uncertain, preserve the keys for review. Restore any
temporary policies and revoke test credentials. Verify link health,
application latency and the normal traffic split.

---

# 115. Key Takeaways

1.  Active-Active enables local multi-region writes but changes
    application consistency semantics.
2.  CRDTs provide deterministic distributed convergence for supported
    data types/operations.
3.  Convergence does not mean every region sees every write immediately.
4.  Replication delay and semantic conflict are different problems.
5.  Two writes are concurrent when neither causally precedes the other.
6.  Technical conflict resolution does not guarantee business
    correctness.
7.  Application invariants must be explicitly identified and protected.
8.  Cache data is often easier to distribute than scarce inventory or
    financial state.
9.  Whole-object read-modify-write patterns can enlarge conflict
    domains.
10. Atomic supported operations are preferable to client-side
    read-modify-write where semantics fit.
11. Distributed locks and leader election require careful coordination
    guarantees.
12. Idempotency protects business operations from ambiguous retries.
13. Active-Active database availability does not automatically perform
    application traffic failover.
14. Network partitions are normal distributed-systems scenarios that
    must be designed and tested.
15. Partition recovery is not complete until regions converge and
    business invariants are validated.
16. Home-region ownership can reduce routine conflict frequency.
17. Application wall-clock timestamps are not a universal distributed
    conflict solution.
18. TTL, delete/update, and recreate behavior must be explicitly tested.
19. Multi-region application versions require backward-compatible data
    contracts.
20. Advanced Redis capabilities require their own Active-Active
    compatibility validation.
21. WAN health is part of database health in Active-Active
    architectures.
22. Backlog recovery needs CPU, network, and operational headroom.
23. More regions increase both resilience options and operational
    complexity.
24. A returning region should synchronize and pass validation before
    receiving full traffic.
25. Production readiness requires proven data semantics, application
    invariants, idempotency, partition behavior, convergence, traffic
    routing, observability, and runbooks together.

---

# 116. References

Validate all command-level conflict semantics, supported data types,
CRDT behavior, TTL/delete behavior, advanced capability support,
topology limits, and operational procedures against the exact deployed
Redis Enterprise version and current official Redis documentation.

- [Redis Active-Active architecture](https://redis.io/docs/latest/operate/rs/databases/active-active/)
- [Causal consistency](https://redis.io/docs/latest/operate/rs/databases/active-active/causal-consistency/)
- [Expiration, tombstones and CRDT telemetry](https://redis.io/docs/latest/operate/rs/databases/active-active/develop/develop-for-aa/)
- [Planning and command limitations](https://redis.io/docs/latest/operate/rs/databases/active-active/planning/)
- [Active-Active data types](https://redis.io/docs/latest/operate/rs/databases/active-active/develop/data-types/)
- [Strings and counters](https://redis.io/docs/latest/operate/rs/databases/active-active/develop/data-types/strings/)
- [Observed-remove sets](https://redis.io/docs/latest/operate/rs/databases/active-active/develop/data-types/sets/)
- [Hash fields](https://redis.io/docs/latest/operate/rs/databases/active-active/develop/data-types/hashes/)
- [Stream iteration and consumer groups](https://redis.io/docs/latest/operate/rs/databases/active-active/develop/data-types/streams/)
- [JSON conflict rules](https://redis.io/docs/latest/operate/rs/databases/active-active/develop/data-types/json/)
- [REAADB status and replication](https://redis.io/docs/latest/operate/kubernetes/reference/api/redis_enterprise_active_active_database_api/)
- [TTL replies](https://redis.io/docs/latest/commands/ttl/)
- [HSET replies](https://redis.io/docs/latest/commands/hset/)
- [Pub/Sub delivery](https://redis.io/docs/latest/develop/pubsub/)

---

# Next Chapter

[Chapter 66 — Redis Enterprise Active-Active Operations, Monitoring & Failure Recovery](66-redis-enterprise-active-active-operations-monitoring-failure-recovery.md)

Chapter 66 will build on CRDT semantics and focus on operating
Active-Active in production: topology health, RERC/REAADB status,
regional observability, WAN monitoring, replication degradation,
partitions, backlog recovery, regional capacity, certificates and
credentials, maintenance, incident response, failure injection,
troubleshooting, runbooks, and production acceptance.
