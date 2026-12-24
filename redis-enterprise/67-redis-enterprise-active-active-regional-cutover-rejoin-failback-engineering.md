# Chapter 67 — Redis Enterprise Active-Active Regional Cutover, Rejoin & Failback Engineering

[← Previous · 66](66-redis-enterprise-active-active-operations-monitoring-failure-recovery.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 68 →](68-redis-enterprise-multi-cluster-multi-environment-platform-standards.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 11 — Advanced Kubernetes, Active-Active & Platform Engineering\
**Level:** Advanced → Regional Traffic Movement, Disaster Recovery &
Failback Engineering\
**Audience:** SREs, DBREs, Platform Engineers, Redis Administrators,
Kubernetes Administrators, Cloud Engineers, Application Architects,
Incident Commanders\
**Lab type:** Planned regional cutover, emergency failover, traffic
steering, surviving-region validation, region restoration, Active-Active
synchronization, canary re-entry, failback, RTO/RPO evidence, failure
injection, troubleshooting, runbooks, and production acceptance

---

# 1. Objective

Active-Active means multiple regions can host writable Redis Enterprise
database instances according to supported product semantics.

It does not mean application traffic automatically moves safely between
regions.

Regional disaster engineering therefore has several distinct operations:

``` text
planned cutover
emergency failover / traffic evacuation
region rejoin
failback
```

These operations should not be treated as synonyms.

A safe workflow must coordinate:

``` text
Redis Enterprise
Active-Active replication
application traffic
DNS / GSLB / load balancers
Kubernetes
regional dependencies
capacity
security
business correctness
```

By the end of this chapter, you should be able to:

-   distinguish planned cutover, emergency failover, rejoin, and
    failback.
-   define regional readiness gates.
-   validate surviving-region capacity.
-   shift application traffic safely.
-   protect conflict-sensitive workflows.
-   measure RTO and application impact.
-   restore a failed region.
-   validate Active-Active synchronization before re-entry.
-   canary a returning region.
-   perform controlled failback.
-   prevent traffic flapping.
-   execute regional DR drills.
-   troubleshoot failed cutover/rejoin/failback.
-   execute production runbooks and acceptance gates.

---

# 2. Core Production Principle

A region becoming reachable is not the same as a region being ready.

Before traffic returns, validate:

``` text
infrastructure healthy
Kubernetes healthy
Redis healthy
Active-Active relationship healthy
synchronization healthy
application dependencies healthy
security valid
capacity sufficient
```

Then return traffic gradually.

---

# Part 1 — Terminology

## 3. Planned Cutover

A deliberate traffic movement performed while both regions are expected
to be healthy.

Examples:

``` text
maintenance
regional infrastructure work
DR exercise
planned application migration
```

---

# Part 2 — Emergency Failover

## 4. Definition

Traffic is moved away from a failed or severely degraded region.

The priority is:

``` text
restore acceptable service
```

while preserving data/business correctness.

---

# Part 3 — Rejoin

## 5. Definition

A previously unavailable or isolated region returns to the Active-Active
topology and synchronizes.

Rejoin is not yet failback.

---

# Part 4 — Failback

## 6. Definition

Application traffic is deliberately returned to the recovered region
after rejoin and validation.

---

# Part 5 — Why Separate Them

## 7. State Machine

| Transition | Required evidence | If evidence is missing |
| --- | --- | --- |
| Planned A to B | Both regions healthy, links current, target capacity tested | Defer the change |
| Emergency evacuation to B | B can serve approved workflows, risk owner accepts remaining exposure | Restrict affected operations |
| Rejoin A | Original identity, peer links and synchronization verified | Keep user ingress blocked |
| Failback to A | Soak, business validation and canary approved | Continue serving from B within its limits |

A planned shift with uninterrupted replication may need no database
rejoin. After an outage, the team can remain on B while A recovers.

---

# Part 6 — Regional Architecture Inventory

## 8. Record

Record the Redis Enterprise cluster (REC), each Redis Enterprise remote cluster (RERC) resource and the Redis Enterprise Active-Active database (REAADB) GUID. Map the local and remote participants to approved endpoints, Kubernetes contexts and namespaces. See [Chapter 66](66-redis-enterprise-active-active-operations-monitoring-failure-recovery.md) for read-only checks.

For every region:

``` text
Kubernetes cluster
REC
RERC
REAADB
Redis endpoint
application services
DNS/GSLB/LB
identity/auth
secrets
upstream databases
message brokers
external APIs
network dependencies
```

---

# Part 7 — Dependency Graph

## 9. Redis Is One Dependency

Map each critical workflow separately. For example, an order request
may require a regional application, identity service, inventory authority,
Redis cache and message broker. Identify which dependencies can fail
independently, where their writes commit and which functions can degrade.
Test a complete synthetic order with external side effects disabled.

---

# Part 8 — Traffic Steering Inventory

## 10. Document

``` text
DNS records
TTL
GSLB policy
LB health checks
regional weights
failover policy
manual controls
automation
```

---

# Part 9 — Data Path Inventory

## 11. Document

``` text
which region normally serves which users?
which regions write which keys?
home-region rules?
global writers?
conflict-sensitive workflows?
```

Chapter 65 provides the semantic foundation.

---

# Part 10 — Normal State

## 12. Baseline

Before DR testing, record:

``` text
traffic split
regional P99
error rate
Redis throughput
CPU
memory
connections
WAN replication
cross-region convergence
```

---

# Part 11 — Regional Readiness Gate

## 13. Before Receiving Traffic

For planned moves, require fresh evidence from both sites. For an emergency, an unreachable source can leave global status unknown. Apply the emergency policy in section 32. Never substitute an unknown dependency or unverified target for a passing check.

A region should pass:

``` text
Kubernetes health
Redis Enterprise health
REAADB health
RERC health
endpoint health
TLS/auth
application health
dependency health
capacity
```

---

# Part 12 — Surviving Region Gate

## 14. Before Evacuation

Before moving traffic from Region A to Region B, ask:

``` text
Can B safely absorb A's traffic?
```

Validate using measured data.

---

# Part 13 — Failure-State Capacity

## 15. Model

For each constrained resource, add existing B demand, transferred A
demand and concurrent recovery demand, then divide by the target maximum
utilization fraction. Use the same units and peak interval throughout.

If B needs 14 CPU cores locally, 10 for shifted demand and 6 for
synchronization, a 75% utilization ceiling requires 30 / 0.75 = 40 usable
cores. With 36 usable cores the expected utilization is 83.3%. Block
the planned shift. Repeat independently for other constraints and test
under representative load. These numbers are illustrative.

---

# Part 14 — CPU

## 16. Validate

Estimate and test CPU after traffic concentration.

Do not rely only on average CPU.

Review:

``` text
peak
P95
headroom
```

---

# Part 15 — Memory

## 17. Validate

Each participating site already stores a copy of the database. Include local replicas, CRDT metadata, tombstones, synchronization buffers and client connections. Record memory pressure and evictions before adding traffic.

Traffic shift may increase:

``` text
connections
working set
temporary buffers
application cache activity
```

Ensure memory remains safe.

---

# Part 16 — Connections

## 18. Client Surge

For example, 120 additional application pods opening 24 connections each can add 2,880 connections. With 3,200 existing connections, plan for at least 6,080 before overlapping pools or retries. Check per-endpoint limits and test connection establishment rate separately.

Regional failover can cause:

``` text
connection storm
DNS re-resolution
pool recreation
TLS handshakes
```

Test this.

---

# Part 17 — Network

## 19. Validate

Surviving region needs capacity for:

``` text
client traffic
application traffic
replication/recovery
backup/monitoring
```

---

# Part 18 — Storage

## 20. Validate

Redis recovery or persistence activity may increase storage I/O during
regional events.

Include storage headroom.

---

# Part 19 — Planned Cutover Preconditions

## 21. Require

``` text
both regions healthy
Active-Active synchronized
WAN healthy
target capacity validated
backup/recovery healthy
traffic controls tested
owners available
rollback plan ready
```

---

# Part 20 — Planned Cutover Freeze

## 22. Reduce Change

Avoid unrelated:

``` text
deployments
schema changes
Redis upgrades
network changes
certificate rotations
bulk jobs
```

during the cutover window.

---

# Part 21 — Planned Cutover Traffic Ramp

## 23. Example

All splits in this chapter use A/B order. A is the original region and B receives evacuated traffic. Treat the percentages as routing targets. Record actual requests, writes and open connections by destination. Distinguish application request routing from each application’s Redis endpoint selection.

If traffic tooling supports weighted routing:

``` text
50/50
 -> 25/75
 -> 10/90
 -> 0/100
```

or another approved progression.

The exact percentages are workload-specific.

---

# Part 22 — Cutover Observation

## 24. At Each Step

Before starting, agree on per-stage minimum duration, sample count, latency budget and critical workflow checks. Compare each region with its own baseline under comparable load. Extend the hold if the sample is too small. Stop on missing evidence.

Monitor:

``` text
source P99/errors
target P99/errors
target CPU/memory
connections
Redis health
Active-Active health
business KPIs
```

---

# Part 23 — Cutover Stop Conditions

## 25. Examples

Pause the ramp first. Restore the last safe distribution only if the receiving site still has capacity and the write policy allows it. Otherwise invoke the approved degraded-service plan. Moving traffic back cannot undo writes or downstream effects.

Pause the planned shift if any of these conditions occur.

``` text
target error rate exceeds threshold
target P99 exceeds threshold
Redis health degrades
capacity headroom becomes unsafe
Active-Active relationship degrades
business validation fails
```

---

# Part 24 — Planned Cutover Completion

## 26. Validate

Check for residual sessions, scheduled jobs and queue consumers in A. If maintenance requires quiescence, enforce it at the application or write authority and verify the absence of affected work. Preserve required replication and management connectivity.

At 100% target traffic:

``` text
source stable
target stable
Active-Active healthy
business workflows pass
no unexpected retry storm
```

---

# Part 25 — Emergency Detection

## 27. Signals

A regional incident may begin with:

``` text
application errors
high P99
regional LB failure
Kubernetes outage
Redis outage
network partition
cloud-region event
```

---

# Part 26 — Emergency Decision

## 28. Ask

``` text
Is the region failed?
Is it degraded?
Is Redis affected?
Is traffic path affected?
Is Active-Active replication affected?
Can the surviving region absorb traffic?
```

---

# Part 27 — Failover Trigger

## 29. Business SLO

Trigger should be based on:

``` text
availability
latency
error rate
dependency health
regional capacity
```

not simply one pod restart.

---

# Part 28 — Brownout

## 30. Difficult Case

A region may remain reachable but perform poorly.

Examples:

``` text
P99 10x normal
packet loss
storage latency
partial dependency failure
```

Traffic policy must handle brownouts.

---

# Part 29 — Avoid Flapping

## 31. Hold-Down

Use separate criteria for entering and leaving a failed state. For example, require sustained recovery and a minimum hold time before re-entry. Coordinate automation and manual overrides through one owner so competing controllers cannot reverse each other.

Do not repeatedly shift traffic:

``` text
A -> B -> A -> B
```

during unstable recovery.

Define a stability period.

---

# Part 30 — Emergency Traffic Shift

## 32. Sequence

1. Confirm user impact and identify affected workflows, active writers and the fault boundary.
2. Verify B’s local service, capacity, credentials and dependencies independently of A.
3. Record the last confirmed recovery point and possible missing writes. Have the designated incident owner choose the allowed service mode.
4. Restrict operations that need exclusive authority unless fencing is verified. Where safe, serve reads or defer work with an explicit client response.
5. Shift eligible traffic within tested capacity. Measure actual destinations, retries and critical business outcomes.
6. Keep A isolated from user traffic while investigating. Record service recovery separately from region repair.

---

# Part 31 — Emergency vs Planned Ramp

## 33. Tradeoff

Emergency failover may need faster movement than planned cutover.

Still use the safest feasible staged approach if the incident allows it.

---

# Part 32 — Conflict-Sensitive Writes

## 34. During Partition

If both regions are alive but disconnected, application policy may need
to restrict workflows whose invariants cannot tolerate independent
writes.

Examples:

``` text
scarce inventory
exclusive workflow transitions
coordination state
```

---

# Part 33 — Write Fencing

## 35. Application Concept

A single-writer workflow needs an authority that can reject stale
writers. For example, a reservation service may issue a monotonically
increasing ownership epoch and require the protected store to reject
requests from earlier epochs. Verify rejection before granting B exclusive
writes. If the protection cannot be verified, pause that workflow.
Neither a DNS weight nor deleting a Redis resource establishes fencing.

---

# Part 34 — Idempotency

## 36. During Failover

Preserve a stable business operation ID across attempts. Commit the
ID and result atomically with the effect at an authority that serializes
competing attempts. A timed-out operation can already have succeeded.
Check its outcome before replaying. Two independent regional checks for
an unseen ID can both succeed during a partition.

---

# Part 35 — DNS-Based Failover

## 37. Consider

For planned changes, reduce TTL early enough for the previous TTL to expire. Measure resolver behavior from representative clients, then verify pool destinations. Restore normal TTLs after stabilization.

``` text
record TTL
resolver caching
JVM/runtime DNS cache
existing TCP connections
```

DNS change does not instantly move all traffic.

---

# Part 36 — GSLB / Weighted Routing

## 38. Benefit

For example, Amazon Route 53 weights govern DNS answer selection. In a health-checked weighted group, Route 53 can consider zero-weight records if all positive-weight records are unhealthy. Test provider fallback rules. During a zero-user-traffic soak, enforce an independent application ingress restriction and check access logs.

Global traffic systems can provide controlled regional weights and
health-based routing.

Test actual behavior.

---

# Part 37 — Existing Connections

## 39. Important

Even after routing changes, existing Redis/application connections may
remain pointed at the previous region.

Understand connection lifetime.

---

# Part 38 — Connection Drain

## 40. Planned Cutover

Stop new work on the old path, allow bounded in-flight work to finish and recycle pools in batches with jitter. Track requests with unknown completion separately. Avoid a simultaneous restart of every client.

Where supported, drain old connections gracefully rather than abruptly
resetting all clients.

---

# Part 39 — TLS / Credentials

## 41. Target Region

From the target application network, use the actual service hostname, trusted CA and the intended client identity. Verify a permitted read on a known test key. Test writes only under the agreed workflow policy. Reject hostname or trust failures.

Before traffic shift validate:

``` text
certificate trust
credentials
secret versions
endpoint hostname
```

A DR endpoint is useless if clients cannot authenticate.

---

# Part 40 — Application Configuration

## 42. Validate

Ensure the target region has:

``` text
correct Redis endpoint
feature flags
secrets
dependencies
application version
```

---

# Part 41 — Regional Version Drift

## 43. Risk

If application versions differ:

``` text
Region A = v2
Region B = v1
```

failover can expose data/schema incompatibility.

Maintain compatible deployments.

---

# Part 42 — Region Failure Evidence

## 44. Preserve

Capture:

``` text
incident start
application symptoms
Redis status
RERC/REAADB status
WAN
Kubernetes
recent changes
traffic actions
```

---

# Part 43 — RTO Clock

## 45. Define

Decide when RTO measurement begins.

Example:

``` text
business-impact start -> service restored
```

Use one consistent organizational definition.

---

# Part 44 — RPO in Active-Active

## 46. Understand

For each critical workflow compare authoritative acknowledgments with the latest continuous sequence verified at B. If impact starts at 10:00 UTC and B is verified through 09:57, record three minutes of potential exposure. Reconcile outstanding IDs when A returns. A sample read cannot establish a database-wide recovery point. Record unknown exposure if continuity cannot be established.

Active-Active can reduce some regional data-loss scenarios, but RPO
depends on:

``` text
replication state
partition timing
business semantics
backup/recovery
```

Do not advertise zero RPO without validated guarantees.

---

# Part 45 — Service Restoration

## 47. RTO End

Do not stop the clock merely because DNS changed.

Service restoration should require agreed application-level success
criteria.

---

# Part 46 — Failed Region Isolation

## 48. Stabilize

Separate user traffic from replication and Operator management. Check that automation, workers and clients cannot silently resume writes. Record who owns the isolation control and when it may be released.

During severe failure, avoid uncontrolled partial return.

Keep traffic policy deliberate until the region passes recovery gates.

---

# Part 47 — Region Infrastructure Restore

## 49. Validate

Check:

``` text
cloud/datacenter health
Kubernetes control plane
nodes
storage
CNI
CSI
DNS
load balancers
```

---

# Part 48 — Redis Restore

## 50. Validate

First distinguish a returning intact participant from a rebuilt cluster, missing storage or changed database identity. Compare the recorded GUID, REC identity and membership with live evidence. If these differ, keep the site out of service and follow the supported recovery procedure. Reusing a name cannot recover the former replication history.

Check:

``` text
Operator
REC
REDB/local database
RERC
REAADB
Redis node/shard health
```

---

# Part 49 — Rejoin Gate 1: Local Health

## 51. Require

Returning region must be locally healthy before multi-region recovery is
trusted.

---

# Part 50 — Rejoin Gate 2: Remote Relationship

## 52. Require

Check each expected RERC against its REC name, namespace and local
flag. Investigate missing entries, invalid specifications or failed
remote authentication. Verify the remote API path and replication
endpoint separately in both directions.

---

# Part 51 — Rejoin Gate 3: Active-Active State

## 53. Require

On every participating cluster compare the REAADB GUID and declared
membership with inventory. Inspect `status.specStatus`, `status.status`,
`status.replicationStatus` and each entry under
`status.participatingClusters`. An active database can have a broken
replication link. Require current, healthy participant evidence and
directional visibility probes within budget. Confirm synchronization
has stabilized under load. Missing or stale evidence blocks failback.

---

# Part 52 — Rejoin Gate 4: Recovery Load

## 54. Monitor

Identify whether the site can replay retained changes or requires a full synchronization. A full copy can compete with application traffic at the surviving site. Track both sites and hold the ramp if headroom falls below the agreed margin.

During synchronization:

``` text
CPU
memory
network
storage
application P99
```

---

# Part 53 — Rejoin Gate 5: Business Validation

## 55. Require

Compare representative records and the operation history for each affected workflow. Check for duplicate effects, conflicting transitions and gaps in accepted writes. Reconcile exceptions with the data owner before reopening restricted operations.

Test representative:

``` text
reads
writes
TTL
critical workflows
conflict-sensitive entities
```

---

# Part 54 — Rejoin Gate 6: Application Dependencies

## 56. Require

Validate:

``` text
identity
upstream DB
messaging
external APIs
secrets
certificates
```

---

# Part 55 — Do Not Route Yet

## 57. Principle

A region can participate in Redis synchronization while still receiving
zero user traffic.

Use that period for validation.

---

# Part 56 — Soak

## 58. Stability

Keep synthetic test identities separate from user traffic. Confirm the measured user request rate is zero while probes reach the intended regional endpoint. Restart the stability interval if a required signal degrades or goes missing.

Observe the returning region for an approved interval.

Watch:

``` text
Redis
Active-Active
WAN
Kubernetes
application synthetic tests
```

---

# Part 57 — Canary Re-Entry

## 59. First Traffic

Illustrative lab gate for a returning site: observe at least five minutes and 1,000 requests, require p99 at or below the agreed limit, error rate below 1%, healthy replication and no incorrect business result. At 1,000 requests, 9 errors meet the error threshold and 10 fail. A single duplicate order still blocks progression. Replace these examples with approved workload objectives.

Send a small percentage or selected synthetic/internal traffic first.

Monitor before expanding.

---

# Part 58 — Failback Ramp

## 60. Example

``` text
0/100
 -> 5/95
 -> 25/75
 -> 50/50
```

or the organization's intended normal split.

Use workload-specific stages.

---

# Part 59 — Failback Stop Conditions

## 61. Examples

Hold the current stage immediately on a breach. Follow section 100 before reversing traffic. Verify that any temporary fencing remains effective through the reversal.

Pause failback on any of these conditions.

``` text
returning-region P99 rises
errors rise
Redis degrades
replication degrades
business validation fails
dependency fails
```

---

# Part 60 — Failback Completion

## 62. Require

``` text
normal traffic policy restored
both regions healthy
Active-Active healthy
business KPIs normal
capacity headroom restored
alerts clear
```

---

# Part 61 — Failback Is a Change

## 63. Important

Do not treat failback as cleanup.

It is another production traffic change with its own risk.

---

# Part 62 — Regional DR Drill

## 64. Purpose

A DR plan is not validated until tested.

A drill should exercise:

``` text
detection
decision
traffic movement
surviving capacity
application correctness
region restoration
rejoin
failback
```

---

# Part 63 — Drill Safety

## 65. Preconditions

Sections 84–93 are tabletop or isolated nonproduction drills. Require a named recovery owner, an approved blast radius, a bounded workload, automatic fault expiry and an independent reversal path. Stop on lost telemetry, an affected shared dependency or any safety threshold breach. Restore and verify the baseline between drills. Record simulated and executed evidence separately.

Define:

``` text
scope
owners
stop conditions
communication
fault boundary
recovery path
```

---

# Part 64 — Drill Types

## 66. Progressive

Start with:

``` text
tabletop
synthetic traffic
nonproduction failover
production controlled exercise
```

according to organizational risk tolerance.

---

# Part 65 — Tabletop

## 67. Questions

``` text
Who declares regional failure?
Who changes traffic?
Who validates Redis?
Who validates business?
Who authorizes failback?
```

---

# Part 66 — Synthetic Drill

## 68. Safer

Use isolated:

``` text
test users
test endpoints
test keys
```

to validate routing and Active-Active behavior.

---

# Part 67 — Production Exercise

## 69. Controlled

Only perform with:

``` text
approval
observability
capacity evidence
recovery plan
experienced owners
```

---

# Part 68 — RTO Evidence

## 70. Timeline

Example in UTC: impact starts at 10:00, detection occurs at 10:02, the decision at 10:06 and the routing change at 10:08. Critical workflows meet the agreed service criteria at 10:14. The interruption is 14 minutes against a 15-minute recovery time objective. Rejoining A at 11:10 and completing failback at 11:40 are separate milestones.

Record:

``` text
T0 impact
T1 detection
T2 failover decision
T3 traffic action
T4 service restored
T5 failed region restored
T6 rejoin complete
T7 failback complete
```

---

# Part 69 — Decision Time

## 71. Often Significant

Elapsed service interruption includes decision latency after impact begins.

Measure it.

---

# Part 70 — DNS Time

## 72. Often Significant

If DNS is involved, actual client movement may lag the record update.

Measure client-visible transition.

---

# Part 71 — Connection Recovery Time

## 73. Measure

Track:

``` text
connection errors
reconnect rate
pool recovery
```

during traffic movement.

---

# Part 72 — Business Recovery Time

## 74. Most Important

Measure when critical business operations succeed again.

---

# Part 73 — Regional Capacity Test

## 75. Before DR

Regularly test the target region at expected failover load.

A spreadsheet estimate is not enough.

---

# Part 74 — Burst Failover Load

## 76. Test

Regional failover may create a sudden step increase.

Test:

``` text
steady failover load
+
connection burst
+
retry burst
```

---

# Part 75 — Recovery + Failover Load

## 77. Worst Case

A returning region may synchronize while the surviving region still
carries concentrated application traffic.

Model this combined state.

---

# Part 76 — Data Validation

## 78. After Failover

Validate representative business data, not just key counts.

---

# Part 77 — Conflict Review

## 79. After Partition

Identify workflows that wrote in multiple disconnected regions.

Run conflict/business-correctness checks from Chapter 65.

---

# Part 78 — Audit Trail

## 80. Keep

Use UTC, record the evidence source and distinguish requested weights from measured traffic. Keep secret values, tokens, customer data and raw credentials out of drill records.

Record:

``` text
traffic changes
Redis state
operator actions
business mitigations
approvals
timestamps
```

---

# Part 79 — Automation

## 81. Safe Automation

Automate repeatable checks such as:

``` text
regional readiness
capacity
endpoint health
RERC/REAADB status
```

Do not automate destructive failover decisions without governance.

---

# Part 80 — Preflight Script

## 82. Concept

This offline Python example evaluates a planned cutover or failback.
An independent reviewer supplies current checks and their ages in
seconds. The sample freshness limit applies to this exercise only.
Use the emergency decision process in section 32 for an outage.
The function returns reasons to hold and never changes traffic.

```python
from math import isfinite

REQUIRED = ("source", "target", "replication", "capacity", "dependencies",
            "security", "write_policy", "routing", "business")

def planned_hold_reasons(checks, max_age=60):
    if type(max_age) not in (int, float) or not isfinite(max_age) or max_age < 0:
        raise ValueError("Invalid freshness limit")
    reasons = []
    for name in REQUIRED:
        evidence = checks.get(name)
        if not isinstance(evidence, dict):
            reasons.append(f"{name}: missing")
            continue
        age = evidence.get("age_seconds")
        if type(age) not in (int, float) or not isfinite(age) or not 0 <= age <= max_age:
            reasons.append(f"{name}: stale or invalid age")
        elif evidence.get("passed") is not True:
            reasons.append(f"{name}: failed or unconfirmed")
    return reasons

sample = {key: {"passed": True, "age_seconds": 12} for key in REQUIRED}
sample["replication"]["age_seconds"] = 90
print(planned_hold_reasons(sample))  # ['replication: stale or invalid age']
```

An empty list means the supplied checks passed. The operator still
needs the approved change decision, observed traffic and stage criteria.
Use actual observation times. Re-reading a stale dashboard does not
refresh the underlying measurement.

---

# Part 81 — Postflight checks

## 83. Postflight evidence

Record the intended and actual split, error rate, p99, active writers,
connection counts, link state, probe results and business outcomes at
each stage. Compare with section 59 and the approved change limits.
If traffic remains at the source, distinguish DNS caching from persistent
sessions, background jobs and routing overrides before advancing.

---

# Part 82 — Failure Scenario 1: Target Capacity Insufficient

## 84. Test

Model or load-test target region below required failover capacity.

Expected:

``` text
preflight blocks cutover
```

---

# Part 83 — Failure Scenario 2: DNS Cache Delay

## 85. Test

Change a test routing record and measure actual client movement.

Validate expected TTL/cache behavior.

---

# Part 84 — Failure Scenario 3: Connection Storm

## 86. Test

Simulate regional client reconnection in nonproduction.

Measure:

``` text
connections/sec
CPU
TLS
P99
errors
```

---

# Part 85 — Failure Scenario 4: Partial Region Brownout

## 87. Test

Degrade a test region without fully failing it.

Validate traffic policy and hold-down behavior.

---

# Part 86 — Failure Scenario 5: Network Partition

## 88. Test

Partition Active-Active test regions while both remain locally
available.

Validate conflict-sensitive write policy.

---

# Part 87 — Failure Scenario 6: Emergency Region Failover

## 89. Test

Fail one test region and move traffic.

Measure service interruption and compare it with the RTO.

---

# Part 88 — Failure Scenario 7: Region Returns but Not Synced

## 90. Test

Test the healthy-local, broken-link case. Verify that a locally active database with a down or unreported participant link blocks user re-entry. Check the observed traffic split even when the routing weight is zero.

Restore infrastructure but intentionally hold traffic at zero until
synchronization gate passes.

Validate no premature failback.

---

# Part 89 — Failure Scenario 8: Rejoin Recovery Load

## 91. Test

Measure CPU/network/P99 while a test region catches up.

Validate headroom.

---

# Part 90 — Failure Scenario 9: Failback Canary Fails

## 92. Test

Create a safe test dependency/application issue in the returning region.

Verify canary catches it and traffic ramp stops.

---

# Part 91 — Failure Scenario 10: Traffic Flapping

## 93. Test/Tabletop

Simulate alternating health signals.

Validate:

``` text
hold-down
stability gate
manual override
```

prevents repeated failover/failback.

---

# Part 92 — Troubleshooting Matrix

## 94. Common Problems

| Symptom | First checks |
| --- | --- |
| B overloads after shift | Actual demand, retries, TLS handshakes and pool count |
| DNS changed but clients remain | Resolver cache, pinned endpoint and existing connections |
| Requests reach B but orders fail | Identity, dependencies, write fencing and schema |
| A is reachable but replication is down | Participant identity, remote API, WAN, TLS and credentials |
| Rejoin stalls | Sync mode, retained history, effective throughput and CPU |
| Failback increases p99 | Recovery load, canary mix and dependency latency |
| Traffic oscillates | Competing automation, fallback rules and hold-down |
| Both sites committed conflicting writes | Operation IDs, authoritative outcomes and reconciliation |
| Recovery objective missed | Detection, decision, routing, reconnect and validation times |

---

# Part 93 — Runbook 1: Planned Regional Cutover

## 95. Procedure

``` text
1. validate both regions and Active-Active.
2. validate target failure-state capacity.
3. validate dependencies/security.
4. freeze unrelated changes.
5. shift traffic in approved stages.
6. validate each stage.
7. reach target traffic state.
8. complete soak/evidence.
```

---

# Part 94 — Runbook 2: Emergency Regional Failover

## 96. Procedure

``` text
1. confirm regional business impact.
2. validate B under section 32 and record exposure.
3. assess partition/conflict-sensitive writes.
4. shift only eligible traffic under the emergency policy.
5. monitor P99/errors/capacity.
6. validate critical business operations.
7. stabilize service.
8. preserve incident evidence.
```

---

# Part 95 — Runbook 3: Regional Brownout

## 97. Procedure

``` text
1. confirm degraded SLO.
2. identify Redis vs infrastructure vs dependency.
3. validate peer capacity.
4. reduce/shift traffic if threshold met.
5. prevent flapping.
6. repair degraded region.
7. pass stability gate.
8. reintroduce traffic deliberately.
```

---

# Part 96 — Runbook 4: Region Rejoin

## 98. Procedure

Use this path only for an intact participant matched to the original inventory. Escalate identity or storage mismatches under section 50 before continuing.

``` text
1. restore infrastructure.
2. validate Kubernetes.
3. validate Redis Enterprise.
4. validate RERC/REAADB.
5. monitor synchronization.
6. validate business/application dependencies.
7. soak at zero user traffic.
8. approve canary re-entry.
```

---

# Part 97 — Runbook 5: Failback

## 99. Procedure

``` text
1. confirm rejoin gates passed.
2. confirm stability interval.
3. confirm returning-region capacity.
4. send canary traffic.
5. validate SLO/business.
6. ramp in stages.
7. restore normal routing.
8. complete global validation.
```

---

# Part 98 — Runbook 6: Failed Failback

## 100. Procedure

1. Halt the ramp and prevent automation from advancing it.
2. Verify B’s current capacity, dependencies, synchronization exposure and write authority.
3. If B can safely absorb the load, restore the last verified distribution. Otherwise restrict affected workflows and escalate.
4. Confirm observed destinations, residual sessions and in-flight outcomes. Preserve the evidence from A.
5. Diagnose and remediate the failing layer without erasing acknowledged operations.
6. Repeat readiness and zero-user-traffic observation.
7. Obtain a new canary decision and monitor the same thresholds.
8. Document the cause, exposure and corrective action.

---

# Part 99 — Runbook 7: Network Partition with Dual Writers

## 101. Procedure

``` text
1. confirm partition.
2. identify workloads writing in both regions.
3. apply approved conflict-sensitive write policy.
4. preserve operation IDs/logs.
5. restore WAN.
6. monitor convergence.
7. validate business invariants.
8. repair business state if required.
```

---

# Part 100 — Runbook 8: DR Exercise

## 102. Procedure

``` text
1. define scenario and objectives.
2. capture healthy baseline.
3. initiate approved failure.
4. detect/declare/shift traffic.
5. measure service restoration.
6. restore/rejoin failed region.
7. fail back.
8. review RTO/RPO/gaps/actions.
```

---

# Part 101 — Cutover Checklist Template

## 103. Record

``` text
Source region:
Target region:
Reason:
Source healthy:
Target healthy:
Active-Active healthy:
Target capacity:
Dependencies:
Security:
Traffic method:
Stages:
Stop conditions:
Rollback:
Owners:
```

---

# Part 102 — Regional Readiness Template

## 104. Record

``` text
Region:
Kubernetes:
Operator:
REC:
RERC:
REAADB:
Redis:
Endpoint:
TLS:
Credentials:
Application:
Identity:
Messaging:
Upstream DB:
External APIs:
CPU headroom:
Memory headroom:
Network headroom:
Status:
```

---

# Part 103 — DR Timeline Template

## 105. Record

``` text
Impact start:
Detection:
Incident declared:
Failover decision:
Traffic change start:
Critical service restored:
Failed region infrastructure restored:
Redis restored:
Rejoin healthy:
Canary:
Failback complete:
Target RTO and measured interruption:
Target RPO and last continuous verified point:
Unconfirmed operations and owner:
RPO assessment:
```

---

# Part 104 — Failback Checklist Template

## 106. Record

``` text
Returning region:
Infrastructure healthy:
Redis healthy:
RERC healthy:
REAADB healthy:
Synchronization healthy:
Application dependencies:
Security:
Soak complete:
Canary result:
Ramp stages:
Stop conditions:
Normal routing restored:
```

---

# Part 105 — Production Acceptance

## 107. Architecture

-   [ ] regional dependency graph documented.
-   [ ] traffic steering documented.
-   [ ] normal traffic split documented.
-   [ ] regional data/write ownership documented.
-   [ ] conflict-sensitive workflows documented.
-   [ ] Active-Active resources documented.

## 108. Capacity

-   [ ] surviving-region CPU tested.
-   [ ] memory tested.
-   [ ] connection surge tested.
-   [ ] network tested.
-   [ ] storage/recovery headroom tested.
-   [ ] combined failover + recovery state modeled.

## 109. Traffic Operations

-   [ ] planned cutover tested.
-   [ ] emergency failover tested.
-   [ ] DNS/GSLB behavior measured.
-   [ ] existing connection behavior understood.
-   [ ] brownout policy tested.
-   [ ] anti-flapping/hold-down configured.
-   [ ] canary/ramp procedure tested.

## 110. Rejoin / Failback

-   [ ] local health gate documented.
-   [ ] RERC gate documented.
-   [ ] REAADB/sync gate documented.
-   [ ] business validation gate documented.
-   [ ] dependency gate documented.
-   [ ] zero-traffic soak tested.
-   [ ] failback tested.
-   [ ] failed-failback rollback tested.

## 111. DR Acceptance

-   [ ] RTO definition approved.
-   [ ] RPO assessment method approved.
-   [ ] DR timeline evidence captured.
-   [ ] business recovery measured.
-   [ ] ten failure scenarios completed.
-   [ ] eight runbooks reviewed.
-   [ ] production acceptance completed.

---

# 112. Knowledge Validation

1.  What is the difference between planned cutover and emergency
    failover?
2.  What is region rejoin?
3.  Why is rejoin not the same as failback?
4.  Why is failback a production change?
5.  Why must regional dependencies beyond Redis be inventoried?
6.  What belongs in a traffic-steering inventory?
7.  Why must the target region pass a readiness gate?
8.  How should failure-state capacity be modeled conceptually?
9.  Why can connection storms matter during failover?
10. Why should planned cutover use staged traffic movement?
11. What should cause a cutover to stop?
12. Why can a regional brownout be harder than a total outage?
13. Why should traffic flapping be prevented?
14. Why may conflict-sensitive writes need special policy during a
    partition?
15. Why is idempotency important during traffic movement?
16. Why does a DNS update not move all traffic instantly?
17. Why do existing connections matter?
18. Why must TLS and credentials be validated in the target region?
19. Why can regional application-version drift break failover?
20. When should the RTO clock stop?
21. Why should zero RPO not be assumed?
22. Why should a failed region remain isolated until recovery gates
    pass?
23. What must be validated before Active-Active rejoin is considered
    healthy?
24. Why should a returning region soak with zero user traffic?
25. Why use a canary before failback?
26. Why should DR exercises measure decision time?
27. Why must failover capacity be load-tested rather than estimated
    only?
28. Why validate business data after a partition?
29. Why is an audit trail important?
30. What must pass before regional cutover/rejoin/failback is
    production-ready?

---

# 113. Hands-On Acceptance Checklist

-   [ ] Built regional dependency graph.
-   [ ] Documented traffic steering.
-   [ ] Documented normal traffic split.
-   [ ] Documented regional write patterns.
-   [ ] Identified conflict-sensitive workflows.
-   [ ] Recorded healthy baseline.
-   [ ] Defined regional readiness gates.
-   [ ] Tested surviving-region CPU capacity.
-   [ ] Tested memory capacity.
-   [ ] Tested connection surge.
-   [ ] Tested network capacity.
-   [ ] Tested planned traffic ramp.
-   [ ] Defined cutover stop conditions.
-   [ ] Tested DNS/GSLB transition.
-   [ ] Measured existing-connection behavior.
-   [ ] Tested brownout policy.
-   [ ] Tested anti-flapping behavior.
-   [ ] Tested emergency regional failover.
-   [ ] Measured service interruption against the RTO.
-   [ ] Assessed RPO.
-   [ ] Restored failed test region.
-   [ ] Validated RERC.
-   [ ] Validated REAADB/synchronization.
-   [ ] Performed zero-traffic soak.
-   [ ] Performed canary re-entry.
-   [ ] Performed staged failback.
-   [ ] Tested failed-failback rollback.
-   [ ] Validated business state.
-   [ ] Completed ten failure scenarios.
-   [ ] Completed eight runbooks.
-   [ ] Completed production acceptance.

---

# 114. Cleanup

Remove test faults and stop synthetic writers. Restore the approved
routing state and check actual destinations. Release temporary write
restrictions only after the designated owner verifies authority and
reconciliation. Revoke temporary access after validation.

Use unique, run-specific keys with bounded expiration. Confirm absence
at all sites after synchronization. If immediate cleanup is necessary,
remove only exact keys recorded as created by the drill. Redis documents
blocking behavior for `UNLINK` in Active-Active. Avoid wildcard deletion
and database flushes.

Verify local service, all expected participants, link health, directional
visibility, application SLOs and business outcomes. Record any temporary
controls still in place with an owner and expiry.

---

# 115. Key Takeaways

1.  Planned cutover, emergency failover, rejoin, and failback are
    separate operational states.
2.  A reachable region is not automatically ready for production
    traffic.
3.  Redis is only one dependency in regional application recovery.
4.  Traffic steering must be documented and tested.
5.  Surviving-region capacity must include shifted workload, recovery
    overhead, and safety headroom.
6.  Connection storms and retries are part of regional failover
    capacity.
7.  Planned cutovers should use staged traffic movement and stop
    conditions.
8.  Brownouts require deliberate SLO-based traffic decisions.
9.  Anti-flapping controls prevent unstable repeated failover/failback.
10. Conflict-sensitive writes may need application-level controls during
    network partitions.
11. Idempotency protects business operations during ambiguous retries.
12. DNS changes do not instantly move cached clients or existing
    connections.
13. Target-region TLS, credentials, configuration, and dependencies must
    be validated before traffic movement.
14. Regional version drift can create failover incompatibility.
15. Compare elapsed time to business service restoration with the RTO.
16. Active-Active does not justify assuming zero RPO for every failure
    scenario.
17. Failed regions should pass infrastructure, Redis, Active-Active,
    dependency, and security gates before re-entry.
18. Rejoin should normally occur before failback.
19. A zero-traffic soak allows synchronization and stability validation.
20. Canary traffic should precede full failback.
21. Failback needs its own stop and reversal criteria.
22. DR exercises should measure detection, decision, routing, reconnect,
    and business recovery time.
23. Failure-state capacity should be load-tested.
24. Post-partition recovery must validate business invariants.
25. Production readiness requires tested cutover, emergency failover,
    rejoin, failback, capacity, routing, conflict controls, RTO/RPO
    evidence, and runbooks together.

---

# 116. References

Validate all Active-Active failover/rejoin/failback procedures,
synchronization indicators, supported topology behavior, mixed-version
support, traffic prerequisites, and recovery guidance against the exact
deployed Redis Enterprise version, Redis Enterprise Kubernetes Operator
version, cloud/Kubernetes platform, and current official Redis
documentation.

- [Redis disaster recovery strategies](https://redis.io/docs/latest/operate/rs/databases/active-active/disaster-recovery/)
- [Redis syncer and recovery modes](https://redis.io/docs/latest/operate/rs/databases/active-active/syncer/)
- [Active-Active planning and limitations](https://redis.io/docs/latest/operate/rs/databases/active-active/planning/)
- [REAADB status fields](https://redis.io/docs/latest/operate/kubernetes/reference/api/redis_enterprise_active_active_database_api/)
- [Participant creation and verification](https://redis.io/docs/latest/operate/kubernetes/active-active/create-reaadb/)
- [Conflict handling and synchronization](https://redis.io/docs/latest/operate/rs/databases/active-active/develop/develop-for-aa/)
- [Active-Active management](https://redis.io/docs/latest/operate/rs/databases/active-active/manage/)
- [Remote credentials](https://redis.io/docs/latest/operate/kubernetes/active-active/edit-rerc/)
- [Route 53 weighted routing and fallback](https://docs.aws.amazon.com/Route53/latest/DeveloperGuide/routing-policy-weighted.html)
- [Route 53 record TTLs](https://docs.aws.amazon.com/Route53/latest/DeveloperGuide/resource-record-sets-values-weighted.html)
- [RERC API](https://redis.io/docs/latest/operate/kubernetes/reference/api/redis_enterprise_remote_cluster_api/)
- [Active-Active architecture](https://redis.io/docs/latest/operate/rs/databases/active-active/)

---

# Next Chapter

[Chapter 68 — Redis Enterprise Multi-Cluster / Multi-Environment Platform Standards](68-redis-enterprise-multi-cluster-multi-environment-platform-standards.md)

Chapter 68 will convert the Kubernetes and Active-Active lessons from
Chapters 61-67 into a reusable platform standard: environment topology,
naming, namespaces, REC/REDB patterns, sizing tiers, storage/network
classes, security baselines, GitOps repository structure, labels,
quotas, policy-as-code, observability, backup/DR tiers, upgrade rings,
self-service controls, golden manifests, exception handling,
troubleshooting, runbooks, and platform acceptance.
