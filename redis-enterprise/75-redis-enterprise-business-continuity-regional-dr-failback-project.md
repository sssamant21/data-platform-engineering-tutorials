# Chapter 75 — Redis Enterprise Business Continuity, Regional DR & Failback Project

[← Previous · 74](74-redis-enterprise-configuration-drift-compliance-audit-automation.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 76 →](76-redis-enterprise-performance-capacity-engineering-project.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 12 — Advanced Operations, FinOps & Resilience\
**Level:** Advanced → Production Business Continuity & Regional Disaster
Recovery Project\
**Audience:** SREs, DBREs, Redis Administrators, Platform Engineers,
Application Engineers, Incident Commanders, Business Continuity
Engineers\
**Lab type:** End-to-end business continuity architecture, dependency
inventory, failure classification, RPO/RTO engineering, backup and
restore, regional recovery, traffic cutover, capacity qualification,
application/data validation, rejoin, failback, DR game day, runbooks,
evidence, and production acceptance

---

# 1. Objective

A Redis Enterprise disaster recovery plan is not complete because a
secondary cluster exists.

Production recovery requires the complete service path:

``` text
users
  |
application
  |
DNS / traffic management
  |
network
  |
credentials / TLS
  |
Redis Enterprise
  |
data protection / replication
  |
application validation
```

A DR design can fail even when Redis itself is healthy because:

``` text
DNS does not switch
credentials are missing
firewalls block traffic
applications still use the failed endpoint
secondary capacity is too small
backups cannot restore fast enough
data is inconsistent with business expectations
operators do not know who declares disaster
```

This chapter is a production project that integrates the operational
concepts from the preceding Redis Enterprise chapters.

By the end, you should be able to:

-   classify Redis workloads by business criticality.
-   define business continuity requirements.
-   create a dependency map.
-   define and measure RPO.
-   define and measure RTO.
-   choose an appropriate DR pattern.
-   qualify secondary-region capacity.
-   validate backup and restore.
-   validate replication-based recovery.
-   build regional traffic failover.
-   define disaster declaration gates.
-   execute emergency failover.
-   validate application and data after recovery.
-   rejoin a recovered region safely.
-   execute staged failback.
-   run a DR exercise.
-   collect audit evidence.
-   measure actual recovery timelines.
-   complete production acceptance.

---

# 2. Core Production Principle

A disaster recovery design is valid only when the organization can
demonstrate that the service can recover within the required business
objectives.

---

# Part 1 — Business Service Definition

## 3. Start Above Redis

Document:

``` text
business service
application
Redis use case
users/customers
business impact
```

Do not begin only with infrastructure.

---

# Part 2 — Redis Data Classification

## 4. Categories

A useful classification is:

``` text
disposable cache
rebuildable state
durable state
coordination state
event/workflow state
```

Recovery requirements differ.

---

# Part 3 — Disposable Cache

## 5. Characteristics

Data can be recreated from an authoritative source.

Recovery may focus on:

``` text
service availability
source protection
cache warming
```

rather than zero data loss.

---

# Part 4 — Rebuildable State

## 6. Characteristics

Redis data is important to performance or workflow but can be
reconstructed.

Document:

``` text
rebuild source
rebuild duration
source-system capacity
```

---

# Part 5 — Durable State

## 7. Characteristics

Loss may affect business correctness.

Require explicit:

``` text
persistence
backup
replication
RPO
RTO
validation
```

---

# Part 6 — Coordination State

## 8. Examples

Treat locks, leases and leader elections separately from cached values. An old worker may still be running after its lease expires. Require the protected downstream service to reject stale ownership tokens using a durable authority that cannot roll back with the restored dataset. If exclusive ownership cannot be proved, pause coordination-dependent jobs and reconcile outstanding work before resuming.

---

# Part 7 — Event / Workflow State

## 9. Examples

Redis Streams or application workflow state may require:

``` text
pending work validation
consumer recovery
idempotency
duplicate handling
```

---

# Part 8 — Business Impact Analysis

## 10. Record

For each service:

``` text
impact after 5 minutes
impact after 30 minutes
impact after 1 hour
impact after 4 hours
data-loss tolerance
```

---

# Part 9 — Criticality Tier

## 11. Example

Organizations may define:

``` text
Tier 0
Tier 1
Tier 2
Tier 3
```

Use your actual standard.

---

# Part 10 — RPO

## 12. Definition

Recovery Point Objective:

``` text
maximum acceptable data loss measured in time
```

Example:

``` text
RPO = 5 minutes
```

does not mean backups merely run every five minutes.

The recovery mechanism must demonstrate that objective.

---

# Part 11 — RTO

## 13. Definition

Recovery Time Objective:

``` text
maximum acceptable time to restore required service
```

---

# Part 12 — RTO Clock

## 14. Define Start

For this project T0 is the start of business service disruption. Record detection and declaration separately. Starting the clock at declaration hides earlier downtime. If the onset is uncertain, report the last known good and first known bad times and show the resulting range. Use synchronized UTC clocks and record clock uncertainty.

---

# Part 13 — Recovery Timeline

## 15. Model

``` text
T0 failure
T1 detection
T2 incident declared
T3 DR decision
T4 recovery action starts
T5 Redis available
T6 application connected
T7 business validation complete
```

Business RTO should normally end at meaningful service restoration, not
merely Redis process startup.

---

# Part 14 — Detection Time

## 16. Component

Detection delay for this event is T1 minus T0. Mean time to detect (MTTD) averages multiple events. Track individual delays as well as averages to expose outliers.

---

# Part 15 — Decision Time

## 17. Component

Human uncertainty can dominate recovery.

Define:

``` text
who can declare disaster
what evidence is required
who owns traffic cutover
```

---

# Part 16 — Dependency Map

## 18. Build

``` text
application
Redis endpoint
DNS
load balancer
network
firewall/security group
Kubernetes
Redis Enterprise cluster
storage
backup repository
secret manager
certificate authority
monitoring
```

---

# Part 17 — External Dependencies

## 19. Include

Redis recovery may depend on:

``` text
cloud control plane
identity provider
secret manager
DNS provider
artifact registry
Kubernetes control plane
```

---

# Part 18 — Dependency Failure

## 20. Question

Can DR still execute if the primary region's control plane is
unavailable?

If the answer is no, the DR design may contain a hidden dependency.

---

# Part 19 — DR Patterns

## 21. Common Concepts

Depending on product and workload:

``` text
backup/restore
warm standby
hot standby
Active-Active
rebuild-from-source
```

---

# Part 20 — Backup / Restore

## 22. Characteristics

Usually lower steady-state cost, but RTO may include:

``` text
provision
restore
validate
route traffic
```

---

# Part 21 — Warm Standby

## 23. Characteristics

Some secondary capacity exists but may need:

``` text
scale-up
restore/sync
application activation
```

---

# Part 22 — Hot Standby

## 24. Characteristics

Secondary environment is closer to production readiness.

Higher cost, potentially lower RTO.

---

# Part 23 — Active-Active

## 25. Characteristics

Redis Active-Active permits writes at multiple participating databases and uses conflict-free replicated data types for eventual convergence. Application connections need a separately designed failover and failback path (reference 2). Test how clients handle stale reads, concurrent changes and reconnects. Convergence alone cannot enforce an application invariant such as a single redemption across regions.

---

# Part 24 — Rebuild From Source

## 26. Cache Pattern

For disposable cache:

``` text
create Redis
connect application
warm gradually
protect source
```

may be safer than restoring old cache contents.

---

# Part 25 — Pattern Selection

## 27. Inputs

| Workload | Candidate strategy | Deciding test |
| --- | --- | --- |
| Rebuildable catalog cache | Rebuild from the authoritative store | Can the source tolerate a cold start? |
| Durable state with a long recovery window | Backup and isolated import | Can a verified recovery point be restored and validated in time? |
| Single-writer regional service | Replica Of with a tested authority transfer | Can old writers be fenced and replication lag bounded? |
| Concurrent regional updates | Active-Active for supported data types | Can the application tolerate concurrent updates and delayed visibility? |

Local shard high availability handles a different failure scope. Verify independent regional dependencies and keep recoverable backups for logical corruption that can propagate to another region.

---

# Part 26 — Recovery Architecture Record

## 28. Document

``` text
primary region
secondary region
DR pattern
Redis topology
application topology
traffic manager
data protection
RPO
RTO
```

---

# Part 27 — Secondary Capacity

## 29. Requirement

The recovery environment must handle the expected failed-region
workload.

---

# Part 28 — Full-Capacity Standby

## 30. Benefit

Fast recovery because capacity already exists.

Cost is higher.

---

# Part 29 — Reduced-Capacity Standby

## 31. Risk

Requires scale-up during incident.

RTO now depends on:

``` text
instance availability
Kubernetes scheduling
storage provisioning
Redis scaling
```

---

# Part 30 — Failure-State Capacity

## 32. Formula Concept

Add the surviving region's own peak, displaced traffic, recovery work and reserve on a common time basis. For example, 30,000 local requests/s plus 50,000 redirected requests/s requires 80,000 requests/s. With an illustrative reserve of 20% of demand, require 96,000 requests/s at the agreed latency and error targets during synchronization. A measured 90,000 requests/s under those conditions fails. Repeat after losing the largest required failure domain. Measure CPU, memory, storage and network separately.

---

# Part 31 — Capacity Dimensions

## 33. Validate

``` text
CPU
RAM
network
storage
connections
shard placement
```

---

# Part 32 — N-1 Capacity

## 34. Stronger Test

After regional failover, can the surviving environment tolerate another
node failure?

Business requirement determines whether this is mandatory.

---

# Part 33 — Data Protection Inventory

## 35. Record

``` text
replication
persistence
backup
backup frequency
retention
repository
encryption
last restore test
```

---

# Part 34 — Backup Is Not DR

## 36. Important

Backup is one component.

DR also requires:

``` text
infrastructure
network
credentials
routing
application
people
runbooks
```

---

# Part 35 — Backup RPO

## 37. Measure

If backups run every 60 minutes, practical data-loss exposure may be
near that interval or greater depending on completion and recovery
point.

Measure actual successful recovery points.

---

# Part 36 — Restore RTO

## 38. Measure

Compare measured elapsed time against the recovery time objective. Budget the longest dependent path through provisioning, retrieval, import, service readiness, routing and business checks. Parallel activities overlap. Include detection and declaration once. Record each phase's start and end so that a slow restore can be distinguished from a delayed traffic decision.

---

# Part 37 — Restore Throughput

## 39. Formula

At 250 decimal MB/s, importing 600 decimal GB takes approximately 600,000 / 250 = 2,400 seconds, or 40 minutes. Use measured effective throughput for the same data representation. If detection and provisioning take 12 minutes and subsequent validation and routing take 11 minutes, the serial path takes 63 minutes and misses a 60-minute target. Include index readiness and client recovery in the measured timeline.

---

# Part 38 — Large Dataset

## 40. Concern

A backup strategy may meet RPO but fail RTO because restore takes too
long.

Test realistic dataset size.

---

# Part 39 — Backup Repository

## 41. DR Dependency

Ask:

``` text
is repository available during primary-region outage?
are credentials available?
is network path available?
```

---

# Part 40 — Backup Encryption

## 42. Security

Recovery operators must be able to decrypt through approved mechanisms
without embedding secrets in runbooks.

---

# Part 41 — Restore Validation

## 43. Verify

**Redis Software database import erases existing destination content** (reference 1). Use a new, isolated, compatible database with no application traffic. Verify cluster and database IDs independently, check the backup manifest and all required shard files, and confirm repository access from the recovery region. Reject an ambiguous target or incomplete set. Preserve the source and any divergent data.

After import completes, verify configuration, access controls, TLS, representative records, expiry, application reads and isolated synthetic writes. Exercise Search, vector and Streams behavior where used. A data import does not establish that the entire service configuration has been restored.

---

# Part 42 — Key Count

## 44. Caution

Key count alone is not proof of correct recovery.

Validate business-critical behavior.

---

# Part 43 — TTL Recovery

## 45. Validate

Redis expiry uses absolute timestamps. Create test records that should expire before and after recovery, plus a persistent control. Record expected deadlines and clock offsets. Verify that expired records do not reappear, live records have the expected remaining lifetime within clock tolerance and the persistent control remains. Separate these tests from recovery markers.

---

# Part 44 — Search Recovery

## 46. Validate

For Redis Search:

``` text
index exists
queries work
expected documents searchable
latency acceptable
```

---

# Part 45 — Vector Recovery

## 47. Validate

For vector workloads:

``` text
index available
dimension/schema correct
representative KNN works
retrieval quality acceptable
```

---

# Part 46 — Streams Recovery

## 48. Validate

In an isolated restored database, compare stream IDs, group position and the pending entries list against the producer and consumer ledger. Example read-only checks for a pre-created lab stream and group follow.

```redis
XINFO GROUPS tutorial:chapter75:run42:orders
XPENDING tutorial:chapter75:run42:orders workers
```

A zero pending count does not prove that all events were processed. Check undelivered work and external side effects. Reconcile missing groups and ambiguous acknowledgments before replay, using application idempotency keys to prevent duplicate effects.

---

# Part 47 — Replication-Based DR

## 49. Measure

For Redis Software Replica Of, record the source, destination, synchronization state, lag and last verified marker. Treat the destination as read-only and enforce that restriction. Never send application writes to a database that is still a Replica Of destination. A Synced state can still have lag.

**Data replacement hazard.** Configuring a destination replaces existing data. Restarting a stopped Replica Of synchronization flushes the destination and starts over (reference 3). Preserve divergent writes first. Do not use restart as a generic recovery step. A stopped sync is insufficient evidence of a safe writable role.

---

# Part 48 — RPO and Replication

## 50. Important

Do not automatically claim:

``` text
RPO = 0
```

because replication exists.

Failure timing, network partition, application semantics, and product
guarantees matter.

---

# Part 49 — Active-Active RPO

## 51. Semantics

Evaluate each originating region separately. Record acknowledged operations in an independent ledger. During isolation compare the surviving region's view with that ledger, then repeat after synchronization. Distinguish temporarily invisible writes from confirmed loss. Test application invariants and the data type's conflict semantics. Do not apply a single-writer promotion procedure to Active-Active members.

---

# Part 50 — Traffic Management

## 52. Inventory

Document:

``` text
DNS
GSLB
load balancer
service discovery
application configuration
```

---

# Part 51 — DNS TTL

## 53. Impact

DNS failover speed is influenced by:

``` text
TTL
resolver caching
application DNS behavior
existing connections
```

---

# Part 52 — Existing Connections

## 54. Important

Changing DNS does not instantly move already-established TCP
connections.

Client reconnect behavior is part of RTO.

---

# Part 53 — Client Configuration

## 55. Validate

``` text
endpoint
TLS
credentials
connect timeout
command timeout
retry
backoff
jitter
DNS refresh
```

---

# Part 54 — Secret Availability

## 56. DR

Secondary region must have approved access to required credentials.

Do not depend on an inaccessible primary-region secret path.

---

# Part 55 — Certificate Availability

## 57. DR

Validate:

``` text
certificate
trust chain
hostname
expiry
rotation
```

in secondary environment.

---

# Part 56 — Network Readiness

## 58. Validate

``` text
routing
firewall
security group
NetworkPolicy
load balancer
DNS
```

before disaster.

---

# Part 57 — Synthetic DR Probe

## 59. Recommended

Continuously or periodically validate non-destructive secondary
readiness:

``` text
DNS resolve
TCP connect
TLS handshake
authenticated PING/test
```

according to security policy.

---

# Part 58 — Disaster Declaration

## 60. Define Authority

Record:

``` text
incident commander
technical approver
business approver if required
traffic owner
Redis owner
```

---

# Part 59 — Declaration Criteria

## 61. Examples

``` text
primary region unavailable
estimated repair > RTO budget
data path unavailable
critical dependency unavailable
```

Use service-specific criteria.

---

# Part 60 — Avoid Premature Failover

## 62. Risk

Failing over during a transient issue can create:

``` text
traffic flapping
dual writers
conflicts
operational confusion
```

---

# Part 61 — Avoid Late Failover

## 63. Risk

For a 60-minute objective, a tested 35-minute recovery path and a 5-minute contingency, the latest planned decision is 20 minutes after T0. Begin readiness checks immediately. Escalate if the remaining budget becomes inadequate. An approaching deadline never proves that a stale copy is safe to serve.

---

# Part 62 — Failover Gate

## 64. Check

``` text
secondary Redis healthy
capacity ready
network ready
credentials ready
application ready
traffic mechanism ready
data state understood
```

---

# Part 63 — Emergency Failover Sequence

## 65. Concept

For a single-writer service, label the original region A and the recovery region B.

1. Start the timeline, declare through the incident authority and freeze conflicting automation.
2. Verify B's capacity, dependencies and recovery point. Escalate unknown or excessive loss to the business owner.
3. Fence A, including workers, scheduled jobs, direct clients and pooled connections. Verify enforcement independently.
4. Use a tested, release-specific procedure to establish B as the sole writable authority. For Replica Of, verify B is no longer a replication destination before enabling writes. If this transition has not been qualified, use a tested alternative or keep writes paused.
5. Validate a synthetic transaction on B. Ramp traffic to B while A remains fenced. Confirm acknowledgments, error rates and business outcomes.
6. Record restoration time and residual risk. Rebuild protection for B before declaring normal redundancy.

For Active-Active, follow sections 25, 51 and 109 instead of transferring exclusive write authority.

---

# Part 64 — Write Fencing

## 66. Important

A DNS change affects future lookups. Existing sockets, cached addresses and background processes can bypass it. Use a pretested control independent of the failed region, such as an enforced writer lease or network isolation covering existing and new connections. Check from independent client paths and retain control-plane evidence. A timeout from the recovery region cannot prove isolation. If the old writer might still accept mutations, keep new writes blocked and invoke the approved degraded-service plan.

---

# Part 65 — Partial Failover

## 67. Option

Some services may move independently.

Dependency mapping must prove whether partial failover is safe.

---

# Part 66 — Full Regional Failover

## 68. Complexity

May involve:

``` text
multiple applications
multiple Redis databases
shared dependencies
traffic management
```

Sequence matters.

---

# Part 67 — Application Startup

## 69. Avoid Storm

Failover can create simultaneous:

``` text
pod starts
connection creation
cache misses
retries
```

Use backoff/jitter and controlled scaling.

---

# Part 68 — Cache Cold Start

## 70. Risk

For rebuilt cache, failover may shift massive load to source systems.

Use:

``` text
warming
request coalescing
rate limiting
staged traffic
```

---

# Part 69 — Traffic Ramp

## 71. Safer

Where architecture allows:

``` text
synthetic
canary
partial traffic
full traffic
```

rather than immediate 100%.

---

# Part 70 — Failover Stop Conditions

## 72. Define

Stop increasing traffic on any data mismatch, uncertain write ownership, breached service threshold or unsafe source load. Record the active writer and last acknowledged operation. Preserve evidence and stabilize the current safe path. Follow section 90 before reversing traffic. Define thresholds and observation periods before the exercise.

---

# Part 71 — Business Validation

## 73. Required

Recovery is not complete until critical user journeys work.

Examples:

``` text
login/session
read
write
workflow
search
event processing
```

depending on service.

---

# Part 72 — Technical Validation

## 74. Redis

Confirm:

``` text
cluster/database healthy
replication state expected
CPU/memory/network safe
connections stable
P99 acceptable
errors normal
```

---

# Part 73 — Data Validation

## 75. Define Before Disaster

Use:

``` text
known records
synthetic records
counts where meaningful
business invariants
recent write checks
```

---

# Part 74 — RPO Measurement

## 76. Synthetic Marker

Write sequential markers on representative partitions. Keep an independent log of acknowledgments, sequence numbers and UTC times outside the failed region. For each series, verify the contiguous recovered prefix against the ledger. If 101 and 103 survive but 102 is missing, investigate the gap before accepting 103. Check actual business records too. Marker cadence and clock uncertainty limit precision.

The offline Python example uses integer UTC epoch seconds. Supply the last verified contiguous checkpoint at or before disruption. A missing checkpoint produces UNKNOWN. The gap is a proxy for the tested series, not proof of loss across the whole database.

```python
def recovery(failure, checkpoint, validated, rpo, rto):
    values = (failure, validated, rpo, rto)
    if any(type(x) is not int or x < 0 for x in values):
        raise ValueError("Use nonnegative integer seconds")
    if validated < failure:
        raise ValueError("Validation precedes disruption")
    if checkpoint is not None and (
        type(checkpoint) is not int or not 0 <= checkpoint <= failure
    ):
        raise ValueError("Invalid checkpoint")
    gap = None if checkpoint is None else failure - checkpoint
    elapsed = validated - failure
    point = "UNKNOWN" if gap is None else ("PASS" if gap <= rpo else "FAIL")
    return gap, elapsed, point, "PASS" if elapsed <= rto else "FAIL"

print(recovery(3600, 3180, 6120, 300, 3600))
# (420, 2520, 'FAIL', 'PASS')
```

In the example the marker gap is seven minutes against a five-minute target. Business recovery takes 42 minutes against a 60-minute target. The time objective passes while the recovery point check fails. Treat missing evidence or uncertainty spanning a threshold as unresolved.

---

# Part 75 — RTO Measurement

## 77. Record Timestamps

``` text
T0 failure injected
T1 detected
T2 incident declared
T3 DR declared
T4 recovery started
T5 Redis ready
T6 application ready
T7 business validation passed
```

---

# Part 76 — Recovery Evidence

## 78. Preserve

``` text
timeline
metrics
logs
commands/actions
approvals
screenshots where useful
validation results
RPO result
RTO result
```

---

# Part 77 — Incident Communication

## 79. Cadence

Define update frequency based on incident policy.

Communicate:

``` text
impact
current state
recovery action
risk
next checkpoint
```

---

# Part 78 — Stakeholders

## 80. Include

``` text
incident management
application owner
Redis/platform owner
network/cloud
security
business owner
support/customer communication
```

as applicable.

---

# Part 79 — Region Recovery

## 81. After Outage

Do not send traffic back merely because infrastructure is reachable.

Requalification is required.

---

# Part 80 — Rejoin Gate

## 82. Validate

Keep A isolated from application traffic. Preserve its historical data for reconciliation. For a single writer, identify B as authoritative and rebuild A from B using a supported, tested path. Never point a newly configured replica at stale A to refresh B. For Active-Active, verify membership and synchronization through the product's recovery workflow. In either case check dependencies, authentication, capacity, data and health before routing clients.

---

# Part 81 — Zero-Traffic Soak

## 83. Recommended

Where possible, allow recovered region to remain synchronized and
observed before user traffic returns.

---

# Part 82 — Rejoin Data Validation

## 84. Validate

Confirm expected:

``` text
replication/convergence
business records
TTL
Search/Vector/Streams behavior
```

---

# Part 83 — Failback

## 85. Definition

Failback is a separate production change.

Do not treat it as automatic cleanup after incident.

---

# Part 84 — Why Fail Back?

## 86. Reasons

``` text
regional design
cost
data locality
capacity
compliance
operational standard
```

Sometimes remaining in the recovered region temporarily is safer.

---

# Part 85 — Failback Gate

## 87. Require

``` text
original region fully healthy
data synchronized
capacity qualified
application validated
network/DNS ready
change approved
rollback defined
```

---

# Part 86 — Staged Failback

## 88. Pattern

For a single writer, test A without customer mutations. Keep all writes on B during read-only canaries if the consistency model allows them. To transfer authority, pause writes, drain in-flight work, verify the final acknowledged checkpoint on A and fence B. Establish A as the only writable endpoint using the tested procedure. Track the first accepted write. Ramp clients while keeping all mutations on A. For Active-Active, stage routing by cohort and check convergence and application invariants.

---

# Part 87 — Failback Stop Conditions

## 89. Examples

``` text
P99 regression
error increase
data mismatch
connection storm
replication degradation
capacity issue
```

---

# Part 88 — Failback Rollback

## 90. Plan

Before A accepts any new writes, a failed read-only canary can return to B if B remains healthy and authoritative. If authority has already changed, verify fencing and restore one writer through the approved transition first.

After A accepts writes, assume B may be stale. Stop the ramp, preserve A's acknowledged writes, reconcile uncertain requests and verify B has caught up before any reverse handoff. If uncertain, keep one safe writer or pause writes. For Active-Active, verify the destination's visibility and conflict behavior before redirecting a cohort.

---

# Part 89 — Post-Failback

## 91. Validate

``` text
business journeys
Redis health
replication
traffic
latency
errors
capacity
```

---

# Part 90 — DR Exercise Types

## 92. Progression

``` text
tabletop
component test
backup restore
synthetic regional test
controlled traffic failover
full game day
```

---

# Part 91 — Tabletop

## 93. Purpose

Validate:

``` text
people
decisions
dependencies
runbooks
communication
```

without production disruption.

---

# Part 92 — Component Test

## 94. Examples

``` text
restore backup
resolve secondary DNS
validate TLS
test secondary endpoint
```

---

# Part 93 — Controlled Failover

## 95. Purpose

Test real traffic mechanics with bounded blast radius.

Requires approval.

---

# Part 94 — Game Day

## 96. Goal

Exercise:

``` text
detection
incident command
decision
failover
validation
recovery
failback
```

end to end.

---

# Part 95 — Game-Day Safety

## 97. Define

``` text
scope
blast radius
abort conditions
observers
rollback
communications
```

---

# Part 96 — Fault Injection

## 98. Never Improvise

Use approved nonproduction or controlled production methods.

Do not create uncontrolled destructive regional failures.

---

# Part 97 — DR Test Data

## 99. Namespace

Use:

``` text
tutorial:chapter75:*
```

for synthetic validation where appropriate.

---

# Part 98 — Synthetic Marker

## 100. Example

Use a unique run ID and sequence, for example `tutorial:chapter75:run42:east:000101`. Create each marker once, with an expiry beyond the entire drill and evidence collection period. Record uncertain write outcomes separately. Verify marker placement across the intended shards and avoid a common hash tag that would concentrate all markers on one slot.

---

# Part 99 — Synthetic Business Transaction

## 101. Better

Test a complete non-sensitive transaction:

``` text
write
read
update
expire
```

according to workload semantics.

---

# Part 100 — Capacity Exercise

## 102. Test

During controlled failover, measure:

``` text
CPU
memory
network
connections
P95/P99
```

on secondary.

---

# Part 101 — Source Protection Exercise

## 103. Cache DR

Test cold-cache behavior.

Confirm source system does not overload.

---

# Part 102 — Connection Storm Exercise

## 104. Test

Observe clients reconnecting during traffic shift.

Validate:

``` text
pool limits
backoff
jitter
```

---

# Part 103 — DNS Exercise

## 105. Measure

Record:

``` text
DNS update time
resolver behavior
application refresh time
existing connection drain
```

---

# Part 104 — Secret Recovery Exercise

## 106. Test

Confirm secondary application can retrieve approved credentials without
primary-region dependency.

---

# Part 105 — Certificate Exercise

## 107. Test

Validate TLS from application path to secondary endpoint.

---

# Part 106 — Backup Restore Exercise

## 108. Measure

``` text
backup selected
restore start
restore complete
Redis ready
application validation
```

---

# Part 107 — Active-Active Exercise

## 109. Where Applicable

In an isolated exercise, redirect clients from one Active-Active member to another. Measure connection recovery, stale reads and visibility of writes from each origin. Restore connectivity, monitor synchronization and verify business outcomes before moving a small client cohort back. Stop on unresolved divergence or saturation. Use the supported member recovery procedure if a region must be rebuilt.

---

# Part 108 — Failure Scenario 1: Primary Region Unavailable

## 110. Exercise

Validate:

``` text
detection
declaration
secondary readiness
traffic shift
business validation
```

---

# Part 109 — Failure Scenario 2: Redis Healthy, DNS Broken

## 111. Exercise

Show why infrastructure health alone does not equal service recovery.

---

# Part 110 — Failure Scenario 3: Secondary Under-Sized

## 112. Tabletop/Test

Model or generate approved failover load.

Validate capacity gate prevents unsafe cutover.

---

# Part 111 — Failure Scenario 4: Backup Repository Unreachable

## 113. Exercise

Determine alternate recovery path and whether RTO can still be met.

---

# Part 112 — Failure Scenario 5: Credentials Missing

## 114. Exercise

Validate secret-management dependency and escalation.

---

# Part 113 — Failure Scenario 6: Cold Cache Overloads Source

## 115. Test

Use controlled traffic.

Validate:

``` text
warming
rate limit
source protection
```

---

# Part 114 — Failure Scenario 7: Dual Writers

## 116. Tabletop

Model old region returning while clients still write there.

Validate fencing/conflict strategy.

---

# Part 115 — Failure Scenario 8: Region Rejoins Unsynchronized

## 117. Exercise

Ensure traffic remains blocked until rejoin gate passes.

---

# Part 116 — Failure Scenario 9: Failback Canary Fails

## 118. Exercise

Exercise two branches. First, fail a read-only canary while B is authoritative and return the cohort to B. Then simulate a write acknowledged only in A. Demonstrate that rollback is blocked until the write is reconciled and the authority transfer is safe.

---

# Part 117 — Failure Scenario 10: DR Runbook Has Stale Dependency

## 119. Exercise

Discover a changed:

``` text
endpoint
secret path
DNS name
owner
```

during tabletop.

Update runbook and automate validation where possible.

---

# Part 118 — Troubleshooting Matrix

## 120. Common Problems

| Symptom | Investigate |
| --- | --- |
| secondary Redis healthy but app down | DNS/network/TLS/credentials |
| failover slow | detection/decision/DNS/connections |
| RPO missed | backup/replication lag/recovery point |
| RTO missed | restore/capacity/dependencies/decision |
| secondary overloaded | insufficient failure-state capacity |
| app cannot authenticate | secret/cert/ACL |
| cache recovery overloads source | cold start/warming/rate limit |
| data mismatch | recovery point/replication/application semantics |
| region rejoin unstable | synchronization/capacity/network |
| failback causes errors | traffic ramp/client/data/dependencies |

---

# Part 119 — Runbook 1: Regional Disaster Declaration

## 121. Procedure

1. Start the timeline at the earliest evidenced service impact.
2. Identify affected dependencies and estimate repair time.
3. Compare remaining time with the tested recovery path.
4. Validate the secondary and report recovery point uncertainty.
5. Obtain the required declaration decision and record its time.
6. Assign the traffic and write-authority owners before cutover.

---

# Part 120 — Runbook 2: Backup / Restore Recovery

## 122. Procedure

1. Validate the recovery point, file set and repository access.
2. Verify an empty isolated target and perform section 43 checks.
3. Validate recovered records, configuration and application behavior.
4. Enforce write ownership before customer activation using section 65 where applicable.
5. Ramp traffic and record the recovery gap and elapsed time.

---

# Part 121 — Runbook 3: Regional Traffic Failover

## 123. Procedure

1. Identify the topology and confirm capacity, connectivity and credentials.
2. Execute the appropriate section 65 or 109 procedure.
3. Monitor old connections, data correctness, latency and errors at every stage.
4. Hold or stop under section 72. Communicate verified business restoration and remaining risk.

---

# Part 122 — Runbook 4: Cold Cache Recovery

## 124. Procedure

1. validate source capacity.
2. enable request coalescing/rate limits.
3. warm critical keys.
4. start canary traffic.
5. monitor cache hit ratio/source load.
6. increase traffic gradually.
7. stop if source overloads.
8. reach steady state.

---

# Part 123 — Runbook 5: Rejoin Recovered Region

## 125. Procedure

1. Keep user traffic disabled in the returning region.
2. Preserve divergent data and identify the authoritative recovery path.
3. Follow section 82 and verify synchronization, dependencies and business invariants.
4. Observe under synthetic traffic before approving failback readiness.

---

# Part 124 — Runbook 6: Failback

## 126. Procedure

1. Confirm the section 87 gate and assign a decision owner.
2. Follow section 88 for the deployed topology. Record write authority at every stage.
3. Stop on section 89 conditions and apply the appropriate section 90 branch.
4. Verify traffic distribution, replication, business journeys and protection before closing.

---

# Part 125 — Runbook 7: DR Test

## 127. Procedure

1. define scenario.
2. define expected RPO/RTO.
3. approve scope/blast radius.
4. capture baseline.
5. inject approved failure.
6. execute runbooks.
7. collect evidence.
8. document gaps/actions.

---

# Part 126 — Runbook 8: RPO/RTO Miss

## 128. Procedure

1. preserve timeline.
2. identify delay/data-loss component.
3. classify detection/decision/technical gap.
4. identify root cause.
5. create corrective action.
6. update architecture/runbook.
7. retest.
8. update demonstrated capability.

---

# Part 127 — Business Continuity Template

## 129. Record

``` text
Business service:
Redis use case:
Data classification:
Criticality:
Primary region:
Secondary region:
DR pattern:
RPO:
RTO:
Disaster authority:
Application owner:
Redis owner:
Network owner:
```

---

# Part 128 — Dependency Template

## 130. Record

``` text
Dependency:
Primary:
Secondary:
Owner:
Required for failover?:
Health check:
Recovery method:
Primary-region dependency?:
```

---

# Part 129 — DR Readiness Template

## 131. Record

``` text
Secondary Redis:
Capacity:
Replication/backup:
Network:
DNS:
TLS:
Credentials:
Application:
Monitoring:
Runbook:
Last test:
Result:
```

---

# Part 130 — DR Timeline Template

## 132. Record

``` text
T0 failure:
T1 detected:
T2 incident declared:
T3 DR declared:
T4 recovery started:
T5 Redis ready:
T6 application ready:
T7 business validation:
Measured RTO:
Recovered data point:
Measured RPO:
```

---

# Part 131 — Failback Template

## 133. Record

``` text
Recovered region:
Synchronization complete:
Capacity validated:
Application validated:
Canary percentage:
Observation period:
Stop conditions:
Rollback:
Approver:
Completion:
```

---

# Part 132 — Project Phase 1: Discovery

## 134. Deliverables

Create:

``` text
business-service inventory
Redis data classification
dependency map
RPO/RTO matrix
ownership matrix
```

---

# Part 133 — Project Phase 2: Architecture

## 135. Deliverables

Create:

``` text
DR pattern
primary/secondary topology
data protection design
traffic design
security design
capacity design
```

---

# Part 134 — Project Phase 3: Recovery Engineering

## 136. Deliverables

Create:

``` text
backup/restore procedure
regional failover procedure
application activation
data validation
traffic cutover
```

---

# Part 135 — Project Phase 4: Rejoin / Failback

## 137. Deliverables

Create:

``` text
region recovery
synchronization validation
zero-traffic soak
canary failback
full failback
rollback
```

---

# Part 136 — Project Phase 5: Exercise

## 138. Deliverables

Execute:

``` text
tabletop
component tests
restore test
controlled failover where approved
failback
```

---

# Part 137 — Project Phase 6: Evidence

## 139. Deliverables

Produce:

``` text
timeline
RPO result
RTO result
capacity evidence
application validation
data validation
issues
corrective actions
```

---

# Part 138 — Project Phase 7: Remediation

## 140. Prioritize

Gaps should have:

``` text
severity
owner
due date
business risk
remediation
retest
```

---

# Part 139 — DR Scorecard

## 141. Avoid Single Green

Track separately:

``` text
RPO
RTO
capacity
network
security
application
data
runbook
people
```

A green Redis cluster does not make the entire DR system green.

---

# Part 140 — Production Acceptance

## 142. Business Requirements

-   [ ] business service identified.
-   [ ] Redis data classified.
-   [ ] criticality defined.
-   [ ] RPO approved.
-   [ ] RTO approved.
-   [ ] disaster authority defined.
-   [ ] application/Redis/network owners identified.

## 143. Architecture

-   [ ] primary region documented.
-   [ ] secondary region documented.
-   [ ] DR pattern documented.
-   [ ] dependency map complete.
-   [ ] traffic mechanism documented.
-   [ ] secret/certificate dependencies documented.
-   [ ] failure-state capacity qualified.
-   [ ] data protection documented.

## 144. Recovery

-   [ ] backup success monitored where used.
-   [ ] restore tested where used.
-   [ ] replication monitored where used.
-   [ ] secondary endpoint tested.
-   [ ] DNS/traffic failover tested.
-   [ ] client reconnect tested.
-   [ ] application validation defined.
-   [ ] data validation defined.
-   [ ] synthetic RPO marker tested.

## 145. Rejoin / Failback

-   [ ] recovered-region gate defined.
-   [ ] zero-traffic soak defined.
-   [ ] synchronization validation defined.
-   [ ] failback canary defined.
-   [ ] failback stop conditions defined.
-   [ ] failback rollback defined.

## 146. Operational Readiness

-   [ ] eight runbooks reviewed.
-   [ ] ten failure scenarios completed.
-   [ ] tabletop completed.
-   [ ] restore exercise completed.
-   [ ] regional exercise completed where approved.
-   [ ] measured RPO documented.
-   [ ] measured RTO documented.
-   [ ] gaps assigned owners.
-   [ ] corrective actions retested.
-   [ ] final production acceptance completed.

---

# 147. Knowledge Validation

1.  Why is a secondary Redis cluster alone not a complete DR plan?
2.  How does disposable cache recovery differ from durable-state
    recovery?
3.  What is RPO?
4.  What is RTO?
5.  Why must the RTO clock start point be defined?
6.  Why should business RTO end after business validation rather than
    Redis startup?
7.  What dependencies belong in a Redis DR map?
8.  Why can primary-region control-plane dependency be dangerous?
9.  What are common DR patterns?
10. When might rebuild-from-source be better than restoring cache?
11. Why must secondary capacity be qualified before disaster?
12. Why can reduced-capacity standby increase RTO?
13. Why is backup not equivalent to DR?
14. Why can a backup meet RPO but fail RTO?
15. Why should backup repository availability be tested from the DR
    region?
16. Why is key count insufficient restore validation?
17. Why should TTL behavior be tested after restore?
18. Why should replication not automatically be described as zero RPO?
19. How does DNS caching affect failover?
20. Why do existing TCP connections matter during DNS failover?
21. Why must credentials and certificates exist in the secondary path?
22. Why should disaster declaration criteria be predefined?
23. What risk comes from premature failover?
24. What is write fencing?
25. Why can cold-cache recovery overload source systems?
26. How can synthetic markers measure RPO?
27. What should be measured for RTO?
28. Why must a recovered region pass a rejoin gate?
29. Why is failback a separate production change?
30. What must pass before Redis business continuity is production-ready?

---

# 148. Hands-On Acceptance Checklist

-   [ ] Classified Redis data.
-   [ ] Completed business impact analysis.
-   [ ] Defined RPO.
-   [ ] Defined RTO.
-   [ ] Defined RTO clock start/end.
-   [ ] Built dependency map.
-   [ ] Selected DR pattern.
-   [ ] Documented primary/secondary topology.
-   [ ] Qualified secondary CPU/RAM/network/storage.
-   [ ] Reviewed N-1 requirement.
-   [ ] Inventoried backups/replication.
-   [ ] Performed restore test.
-   [ ] Measured restore throughput.
-   [ ] Validated TTL/data semantics.
-   [ ] Validated Search/Vector/Streams where applicable.
-   [ ] Validated DNS/traffic mechanism.
-   [ ] Tested client reconnect.
-   [ ] Validated secondary secrets.
-   [ ] Validated secondary TLS.
-   [ ] Defined disaster authority.
-   [ ] Defined failover gate.
-   [ ] Defined write-fencing strategy where required.
-   [ ] Defined application validation.
-   [ ] Defined data validation.
-   [ ] Implemented synthetic RPO markers.
-   [ ] Captured RTO timeline.
-   [ ] Defined rejoin gate.
-   [ ] Defined zero-traffic soak.
-   [ ] Tested staged failback.
-   [ ] Completed ten failure scenarios.
-   [ ] Completed eight runbooks.
-   [ ] Completed DR project evidence.
-   [ ] Completed production acceptance.

---

# 149. Cleanup

Stop test traffic and fault injection. Verify which region is authoritative before changing routes. Keep the approved serving path until failback is authorized. Revoke temporary access and retire only disposable infrastructure through its owner. Expire markers or remove exact keys from the verified run ledger in the isolated test database. Never delete a shared prefix. Preserve sanitized evidence and confirm service health, replication, capacity and write ownership.

---

# 150. Key Takeaways

1.  Business continuity must be designed around the complete service,
    not only the Redis cluster.
2.  Redis data classification determines the appropriate recovery
    mechanism.
3.  RPO defines acceptable data-loss exposure. RTO defines acceptable
    recovery time.
4.  RTO measurement needs explicit start and business-service completion
    points.
5.  Detection and decision time consume real RTO budget.
6.  Dependency mapping must include DNS, network, identity, secrets,
    certificates, Kubernetes, storage, monitoring, and application
    dependencies.
7.  DR patterns include backup/restore, warm standby, hot standby,
    Active-Active, and rebuild-from-source.
8.  Secondary capacity must be qualified for actual failure-state load.
9.  Backup is a data-protection component, not a complete DR system.
10. Backup frequency alone does not prove RPO.
11. Restore throughput and dataset size can determine whether RTO is
    achievable.
12. Recovery validation must include application and business semantics,
    not only key counts.
13. Replication does not automatically justify a zero-RPO claim.
14. DNS TTL, resolver caching, existing connections, and client
    reconnect behavior affect traffic recovery.
15. Secondary-region credentials and TLS dependencies must be validated
    before disaster.
16. Disaster declaration authority and criteria should be predefined.
17. Premature failover can create dual writers and traffic flapping.
    late failover can consume the RTO budget.
18. Cold-cache recovery requires source-system protection.
19. Synthetic markers provide empirical RPO evidence.
20. A detailed T0--T7 timeline reveals where RTO is actually spent.
21. Recovered regions must be requalified before accepting traffic.
22. A zero-traffic synchronization/soak period can reduce rejoin risk.
23. Failback is a separate production change requiring gates, canary,
    stop conditions, and rollback.
24. DR capability should progress from tabletop through component
    testing to controlled game days.
25. Production acceptance requires demonstrated RPO/RTO, qualified
    capacity, tested dependencies, validated data/application behavior,
    practiced runbooks, and corrective-action retesting.

---

# 151. References

Validate all Redis Enterprise recovery, backup, replication,
Active-Active, cluster, database, Kubernetes, and traffic-management
procedures against the exact deployed versions and current official
documentation.

1. [Import data into a database](https://redis.io/docs/latest/operate/rs/databases/import-export/import-data/)
2. [Active-Active disaster recovery strategies](https://redis.io/docs/latest/operate/rs/databases/active-active/disaster-recovery/)
3. [Replica Of synchronization and restart behavior](https://redis.io/docs/latest/operate/rs/databases/import-export/replica-of/)
4. [Active-Active geo-distribution](https://redis.io/docs/latest/operate/rs/databases/active-active/)
5. [Active-Active syncer](https://redis.io/docs/latest/operate/rs/databases/active-active/syncer/)
6. [Create a Replica Of database](https://redis.io/docs/latest/operate/rs/databases/import-export/replica-of/create/)
7. [Export database data](https://redis.io/docs/latest/operate/rs/databases/import-export/export-data/)
8. [Redis expiration semantics](https://redis.io/docs/latest/commands/expire/)
9. [XPENDING](https://redis.io/docs/latest/commands/xpending/)
10. [XINFO GROUPS](https://redis.io/docs/latest/commands/xinfo-groups/)

---

[Previous chapter — Configuration drift and audit automation](74-redis-enterprise-configuration-drift-compliance-audit-automation.md)

# Next Chapter

[Chapter 76 — Redis Enterprise Performance & Capacity Engineering Project](76-redis-enterprise-performance-capacity-engineering-project.md)

Chapter 76 begins Part 13 and will integrate workload characterization,
baselines, latency distributions, throughput, command complexity,
memory, fragmentation, hot keys, network, shards, persistence, failover
capacity, load generation, saturation testing, growth forecasting,
right-sizing, scaling thresholds, regression gates, production runbooks,
and final performance/capacity acceptance.
