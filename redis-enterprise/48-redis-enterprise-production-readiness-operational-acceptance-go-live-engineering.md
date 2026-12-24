# Chapter 48 — Redis Enterprise Production Readiness, Operational Acceptance & Go-Live Engineering

[← Previous · 47](47-redis-enterprise-database-lifecycle-provisioning-configuration-engineering.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 49 →](49-redis-enterprise-incident-management-rca-corrective-action-engineering.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 8 — Production Operations\
**Level:** Advanced → Production Readiness & Operational Acceptance
Engineering\
**Audience:** SREs, DBREs, Platform Engineers, Redis Administrators,
Application Owners, Security Engineers, Release Managers, Incident
Responders\
**Lab type:** Architecture review, workload validation, capacity
acceptance, HA/failover validation, backup/restore evidence review,
security review, observability validation, client reliability testing,
infrastructure acceptance, failure injection, go-live rehearsal,
rollback validation, hypercare planning, runbook verification, evidence
collection, and production sign-off

------------------------------------------------------------------------

# 1. Objective

A successful PING confirms a basic exchange on one connection. It leaves unanswered whether the application can serve peak traffic, survive a failure and recover the right data.

This chapter applies the [Chapter 44 operational readiness review](./44-redis-enterprise-governance-standards-operational-readiness-engineering.md) to the service provisioned in [Chapter 47](./47-redis-enterprise-database-lifecycle-provisioning-configuration-engineering.md). Separate three decisions.

| Decision | Decision owner in this example | Evidence |
|---|---|---|
| Ready for a launch review | Technical reviewer | Current acceptance results for the proposed release |
| Authorized to move traffic | Change authority | Approved window, named operators, stop rules and recovery plan |
| Accepted into normal operations | Service and on-call owners | Stable service through the agreed observation period and completed handoff |

By the end of this chapter, you should be able to:

-   define a formal Redis production-readiness process;
-   collect evidence instead of relying on verbal confirmation;
-   validate architecture and ownership;
-   validate workload and data model;
-   validate capacity and growth;
-   validate HA and failover;
-   validate backup and restore evidence;
-   validate security and access controls;
-   validate observability and alert routing;
-   validate application client behavior;
-   validate Kubernetes/cloud dependencies;
-   execute controlled failure testing;
-   define launch blockers;
-   establish go/no-go criteria;
-   rehearse rollback and recovery;
-   plan launch hypercare;
-   create final operational acceptance records.

------------------------------------------------------------------------

# 2. Core Production Principle

Bind evidence to the application build, Redis Software version, cluster identity, database UID, topology, client configuration and workload. Record the test date, expected threshold, observed result, evidence link and reviewer. If any material assumption changes, reopen the affected checks. All thresholds below are illustrative service policies.

------------------------------------------------------------------------

# Part 1 --- Readiness Scope

## 3. Define the Service

Document:

```text
Redis cluster/platform
Redis database
applications
clients
network
DNS
TLS
secrets
monitoring
backup
infrastructure
support ownership
```

The production service includes every dependency required to serve
users.

------------------------------------------------------------------------

# Part 2 --- Ownership

## 4. Required Owners

Identify:

```text
Redis/platform owner
application owner
infrastructure owner
network owner
security owner
backup/recovery owner
monitoring owner
incident escalation owner
```

Do not launch an unowned dependency.

------------------------------------------------------------------------

# Part 3 --- Service Criticality

## 5. Classify

Record:

```text
business criticality
user impact
data criticality
availability target
RPO
RTO
support hours
```

Readiness depth should reflect service criticality.

Define the recovery point objective (RPO) as the maximum acceptable window of lost data. Define the recovery time objective (RTO) as the maximum time from disruption to validated service recovery. Specify each per failure scenario and assign an owner to confirm application correctness.

------------------------------------------------------------------------

# Part 4 --- Architecture Diagram

## 6. Required

The diagram should show:

```text
applications
Redis endpoints
Redis topology
failure domains
network path
DNS
TLS termination
backup destination
monitoring
external dependencies
```

------------------------------------------------------------------------

# Part 5 --- Data Flow

## 7. Document

For each workload:

```text
source
Redis operation
key pattern
TTL
read/write path
fallback/source of truth
```

------------------------------------------------------------------------

# Part 6 --- Workload Inventory

## 8. Record

```text
application/service
command mix
ops/sec
read/write ratio
connections
value sizes
TTL
critical keys
batch windows
```

------------------------------------------------------------------------

# Part 7 --- Redis Role

## 9. Classify

Is Redis used as:

```text
cache
session store
queue/stream
coordination
rate limiter
primary/authoritative data
mixed workload
```

Recovery and data-loss expectations differ by use case.

------------------------------------------------------------------------

# Part 8 --- Source of Truth

## 10. Define

For cache workloads:

```text
What system can rebuild Redis?
How long does rebuild take?
What happens during cache loss?
```

For authoritative workloads, recovery requirements are stricter.

For a cache, measure origin saturation during a cold start and bound refill concurrency. For sessions, verify expiry and revocation following a restore. For Streams, exercise pending message recovery and duplicate processing. For a rate limiter, test the agreed behavior when counters are unavailable.

------------------------------------------------------------------------

# Part 9 --- Key Design

## 11. Review

Validate:

```text
key naming
namespace
tenant isolation
hot-key risk
hash-tag use where applicable
TTL
large-key risk
```

------------------------------------------------------------------------

# Part 10 --- Value Design

## 12. Review

Measure:

```text
P50
P95
P99
largest values
serialization
compression where used
```

Large values affect memory, network, and latency.

------------------------------------------------------------------------

# Part 11 --- TTL Strategy

## 13. Validate

Check:

```text
which keys expire
TTL distribution
jitter where appropriate
non-expiring keys
expiration storms
retention requirements
```

------------------------------------------------------------------------

# Part 12 --- Cache Stampede Protection

## 14. For Cache Workloads

Validate appropriate protections such as:

```text
TTL jitter
single-flight
refresh-ahead
bounded source concurrency
stale serving where appropriate
```

------------------------------------------------------------------------

# Part 13 --- Cache Invalidation

## 15. Validate

Document:

```text
who invalidates
when
failure behavior
event/change propagation
recovery from missed invalidation
```

------------------------------------------------------------------------

# Part 14 --- Application Client

## 16. Inventory

Record:

```text
client library
version
TLS configuration
authentication
pool size
timeouts
retry policy
backoff
jitter
```

------------------------------------------------------------------------

# Part 15 --- Timeout Policy

## 17. Required

Clients should have bounded:

```text
connect timeout
command/read timeout
```

Avoid indefinite waits.

------------------------------------------------------------------------

# Part 16 --- Retry Policy

## 18. Validate

Retries should be:

```text
bounded
operation-aware
backed off
jittered
observable
```

Unlimited immediate retries can amplify incidents.

A timed-out write might already have succeeded. For example, repeating an increment can double a counter. Reconcile the outcome or use an approved deduplication design before replay. Fit pool wait, connection establishment, attempts and backoff inside the caller’s overall deadline.

------------------------------------------------------------------------

# Part 17 --- Connection Pool

## 19. Capacity

Calculate:

```text
maximum application instances
×
workers
×
pool size
```

Include autoscaling.

Count independently instantiated pools. If 30 instances each run four workers with one 12-connection pool per worker, the ceiling is 1,440. Six extra instances during deployment raise it to 1,728. Adding 72 monitoring and operational connections yields 1,800. A shared process-wide pool should be counted once per process. Recalculate for clients with additional per-node pools.

------------------------------------------------------------------------

# Part 18 --- Reconnect Behavior

## 20. Test

During failover or endpoint disruption, verify clients do not create an
uncontrolled reconnect storm.

------------------------------------------------------------------------

# Part 19 --- Authentication

## 21. Validate

Confirm:

```text
service identity
least privilege
secret source
rotation process
ownership
```

------------------------------------------------------------------------

# Part 20 --- TLS

## 22. Validate

Confirm:

```text
TLS enabled where required
certificate trusted
hostname verified
expiry monitored
rotation process tested
```

------------------------------------------------------------------------

# Part 21 --- Network

## 23. Validate

Document:

```text
application subnet/network
Redis subnet/network
routes
firewalls/security groups
NetworkPolicy where applicable
private connectivity
```

------------------------------------------------------------------------

# Part 22 --- DNS

## 24. Validate

Check:

```text
hostname
resolver path
TTL
client caching
failover behavior
```

A DNS update affects future lookups. Existing connections may remain pinned to an old backend. Measure the interval through a fresh lookup, verified TLS handshake, authentication and successful application request.

------------------------------------------------------------------------

# Part 23 --- Capacity Baseline

## 25. Required

Capture:

```text
peak ops/sec
P95/P99
CPU
memory
connections
network
dataset
shard distribution
```

------------------------------------------------------------------------

# Part 24 --- Growth Forecast

## 26. Required

Document:

```text
30-day forecast
90-day forecast
growth assumptions
seasonality
new workload
```

------------------------------------------------------------------------

# Part 25 --- Failure Capacity

## 27. Validate

Define the failed unit explicitly. Test the loss of one node (N−1) and any required whole-zone or multiple-node loss separately. Document which shards and endpoints are affected, whether quorum survives and whether a replacement can be placed. A node test cannot establish zone resilience.

------------------------------------------------------------------------

# Part 26 --- Recovery Capacity

## 28. Required

Measure the time to restore service and the time to restore full redundancy separately. Validate client traffic during promotion, reconnect and replica rebuild. If replacement infrastructure is required, include provisioning and attachment time in the redundancy target. Do not start the next disruption while redundancy is degraded.

------------------------------------------------------------------------

# Part 27 --- Shard Review

## 29. Validate

Check:

```text
memory
CPU
traffic distribution
hot shards
hot keys
recovery behavior
```

Use Redis Enterprise guidance appropriate to the deployment.

------------------------------------------------------------------------

# Part 28 --- Load Test

## 30. Acceptance

The test should reproduce:

```text
command mix
value sizes
connections
TLS
read/write ratio
TTL
persistence
replication
```

------------------------------------------------------------------------

# Part 29 --- Soak Test

## 31. Acceptance

Run long enough to expose:

```text
memory growth
connection leaks
fragmentation
background cycles
backup interaction
```

------------------------------------------------------------------------

# Part 30 --- Failover Under Load

## 32. Required

Measure:

```text
errors
P99
reconnect
time to service recovery
time to redundancy recovery
```

Compare the same request classes and rates before, during and after failure. A drop in successful traffic can make latency look better while customers are seeing more errors. Retain attempted, completed and failed request counts together.

------------------------------------------------------------------------

# Part 31 --- High Availability

## 33. Validate

Confirm:

```text
replication healthy
failure domains correct
promotion capacity sufficient
client recovery works
```

------------------------------------------------------------------------

# Part 32 --- Failure-Domain Placement

## 34. Verify Actual Placement

Do not accept:

```text
configured for multi-zone
```

without verifying actual component placement.

Map each primary shard, its replica, the Redis nodes, physical failure domains and database endpoints. Check actual placement again after recovery. Verify that the surviving nodes can carry the busiest shard and that application clients can reconnect.

------------------------------------------------------------------------

# Part 33 --- Persistence

## 35. If Enabled

Validate:

```text
policy
performance impact
storage capacity
failure behavior
restart recovery
```

------------------------------------------------------------------------

# Part 34 --- Backup

## 36. Validate Evidence

Do not accept only:

```text
backup configured
```

Require evidence of:

```text
successful recent backup
backup age
retention
monitoring
ownership
```

------------------------------------------------------------------------

# Part 35 --- Restore

## 37. Strong Evidence

A backup is not operationally proven until restore has been tested.

Record:

```text
backup selected
restore target
restore duration
validation
RTO
```

Redis Software import erases existing destination contents. Use a new isolated target, verify both cluster and database identities independently and keep production routes disconnected. Confirm the complete backup set, expected expiry behavior, representative records and application invariants before recording success.

------------------------------------------------------------------------

# Part 36 --- DR

## 38. Validate

For workloads requiring DR, document:

```text
DR location
data availability
network
DNS
secrets
certificates
application routing
cutover
failback
```

------------------------------------------------------------------------

# Part 37 --- RPO

## 39. Acceptance

The documented RPO must match:

```text
persistence
backup
replication
application behavior
```

Do not publish an RPO unsupported by the architecture.

------------------------------------------------------------------------

# Part 38 --- RTO

## 40. Acceptance

Measure:

```text
detection
decision
restore/failover
routing
application recovery
validation
```

End-to-end RTO is more than Redis startup time.

**Worked drill.** A failure occurs at 10:00 UTC. The latest contiguous recovered write checkpoint is 09:57, Redis responds at 10:06, the application meets the recovery criteria at 10:12 and redundancy returns at 10:22. With verified one-minute checkpoints and no later recovered writes, the loss window is three minutes. Service recovery takes 12 minutes and redundancy recovery takes 22 minutes. Against limits of five, ten and thirty minutes respectively, the service recovery check fails. A successful early PING cannot close it.

------------------------------------------------------------------------

# Part 39 --- Security Baseline

## 41. Validate

Confirm:

```text
identities
roles
least privilege
TLS
secret management
network exposure
audit
break-glass
```

------------------------------------------------------------------------

# Part 40 --- Access Review

## 42. Before Launch

Review:

```text
human users
service identities
automation identities
admin access
stale/test identities
```

Remove unnecessary test access.

------------------------------------------------------------------------

# Part 41 --- Secret Rotation

## 43. Test

Verify the service can rotate Redis credentials without unacceptable
outage.

Test a fresh connection using the new credential. After authorized retirement, confirm the old credential is denied on a fresh connection. Inspect long-lived pools separately. Never record credentials or full connection strings in evidence.

------------------------------------------------------------------------

# Part 42 --- Certificate Rotation

## 44. Test

Verify:

```text
new trust
deployment
application reload/reconnect
old certificate retirement
```

------------------------------------------------------------------------

# Part 43 --- Observability

## 45. Required Layers

Monitor:

```text
application
client
Redis database
Redis shard/node
Redis Enterprise
infrastructure
network
storage
```

------------------------------------------------------------------------

# Part 44 --- Latency

## 46. Required

Track at least:

```text
P50
P95
P99
```

Do not rely on averages.

Measure client-visible time from request start through retries. Compute percentiles from the underlying observations or compatible histogram buckets. Averaging pod p99 values can hide a slow cohort. Capture timeout counts separately when the histogram covers successful calls only.

------------------------------------------------------------------------

# Part 45 --- Error Metrics

## 47. Required

Track:

```text
timeouts
connection errors
authentication errors
command errors
retry rate
```

------------------------------------------------------------------------

# Part 46 --- Capacity Metrics

## 48. Required

Track:

```text
CPU
memory
connections
network
dataset
shard distribution
```

------------------------------------------------------------------------

# Part 47 --- Reliability Metrics

## 49. Required

Track as applicable:

```text
replication
failover
persistence
backup
Active-Active
```

------------------------------------------------------------------------

# Part 48 --- Alerts

## 50. Validate Delivery

For every critical alert:

```text
condition
severity
owner
destination
runbook
```

Test that the alert reaches the intended responder.

------------------------------------------------------------------------

# Part 49 --- SLO

## 51. Define

Examples:

```text
availability
latency
error rate
```

SLOs should reflect user experience.

Example service level indicator (SLI) — the fraction of eligible logical requests completed correctly within 100 ms. Count a timeout once as a bad request, even if several attempts occurred. A 99.9% service level objective (SLO) over 30 days allows 1,000 bad requests out of 1,000,000. A short rollout window supports a stage decision only. It cannot establish compliance over 30 days.

------------------------------------------------------------------------

# Part 50 --- Dashboard

## 52. Launch Dashboard

Create a go-live dashboard containing:

```text
application traffic
P99
errors
Redis CPU
memory
connections
network
replication
infrastructure
```

------------------------------------------------------------------------

# Part 51 --- Kubernetes Readiness

## 53. If Applicable

Validate:

```text
operator/version compatibility
CRDs
pod placement
resources
PDB
PVC/storage
node failure domains
NetworkPolicy
secrets
monitoring
```

For operator-managed databases, compare the intended resource revision with actual reconciliation and shard placement. A PodDisruptionBudget can restrict voluntary evictions through the Eviction API. It cannot prevent worker loss or prove Redis recovery. Use Chapter 45 for the platform drills.

------------------------------------------------------------------------

# Part 52 --- Cloud Infrastructure Readiness

## 54. Validate

Confirm:

```text
VM sizing
zones
network
DNS
firewalls
storage performance
quotas
replacement capacity
```

------------------------------------------------------------------------

# Part 53 --- Storage

## 55. Validate

For persistence/recovery paths measure:

```text
capacity
IOPS
throughput
latency
```

------------------------------------------------------------------------

# Part 54 --- Cloud Quotas

## 56. Check

Verify quotas will not block:

```text
node replacement
scale-out
disk expansion
network allocation
```

------------------------------------------------------------------------

# Part 55 --- Automation

## 57. Validate

Production automation should have:

```text
least privilege
idempotency
timeouts
bounded retries
environment guards
destructive-change protection
post-checks
audit evidence
```

------------------------------------------------------------------------

# Part 56 --- IaC

## 58. Validate

Confirm:

```text
state protected
plan reviewed
drift understood
destructive changes gated
```

------------------------------------------------------------------------

# Part 57 --- GitOps

## 59. Ownership

Document which controller owns Redis-related desired state and how
emergency changes are handled.

------------------------------------------------------------------------

# Part 58 --- Runbook Inventory

## 60. Required

At minimum, have runbooks for:

```text
high latency
connection failure
memory pressure
CPU pressure
failover
node failure
backup failure
restore
credential rotation
certificate issue
```

Adapt to the architecture.

------------------------------------------------------------------------

# Part 59 --- Runbook Quality

## 61. A Runbook Must Answer

```text
symptom
impact
checks
safe mitigation
recovery
validation
escalation
```

------------------------------------------------------------------------

# Part 60 --- Runbook Test

## 62. Required

Do not mark a runbook complete merely because it exists.

Exercise it in a safe environment.

------------------------------------------------------------------------

# Part 61 --- Escalation

## 63. Define

Document:

```text
application team
Redis/platform
cloud/platform
network
security
vendor
incident management
```

with current contact mechanisms.

------------------------------------------------------------------------

# Part 62 --- Vendor Escalation Package

## 64. Prepare

Know how to collect:

```text
version
topology
timeline
symptoms
metrics
logs
recent changes
diagnostic evidence
```

without leaking secrets.

------------------------------------------------------------------------

# Part 63 --- Change Freeze

## 65. Launch Window

Avoid unrelated high-risk changes around the go-live window.

Reduce the number of moving variables.

------------------------------------------------------------------------

# Part 64 --- Go-Live Plan

## 66. Required

Document:

```text
date/time
owners
steps
traffic strategy
validation
stop conditions
rollback
communications
```

------------------------------------------------------------------------

# Part 65 --- Traffic Ramp

## 67. Prefer Controlled Ramp

Where architecture allows:

```text
small traffic
validate
increase
validate
full traffic
```

This reduces blast radius.

For a canary, route a small, representative cohort to the candidate and retain a comparable control group on the current release. An example ramp is 1%, 10%, 50% and 100%. Define sample minimums and observation windows before launch. Check candidate results separately from fleet totals. At full rollout compare against the recorded baseline. Shared Redis saturation can affect both groups. Monitor absolute service limits throughout.

------------------------------------------------------------------------

# Part 66 --- Stop Conditions

## 68. Define Before Launch

Examples:

```text
P99 exceeds approved limit
error rate exceeds limit
replication unhealthy
memory headroom falls below safe envelope
unexpected data behavior
```

Use service-specific thresholds.

Stop immediately on suspected data corruption, unauthorized access or a critical availability breach. Pause expansion on missing evidence, a stale dashboard or an inconclusive sample. A hold never authorizes another traffic increase. Section 107 provides an offline decision exercise.

------------------------------------------------------------------------

# Part 67 --- Rollback

## 69. Must Be Real

Rollback must specify:

```text
trigger
owner
steps
data implications
traffic routing
validation
```

"Rollback if needed" is not a plan.

------------------------------------------------------------------------

# Part 68 --- Rollback Data Semantics

## 70. Critical

If Redis receives writes after cutover, understand what rollback means
for:

```text
data consistency
sessions
cache
queues/streams
source of truth
```

If the target has accepted writes, identify the authoritative writer and last confirmed synchronization boundary. Control writes using the approved application procedure, reconcile changes and verify sessions, counters or stream positions before routing back. If consistency cannot be established, keep the ramp stopped and escalate. Do not create two independent writers by reversing DNS alone.

------------------------------------------------------------------------

# Part 69 --- Forward Fix

## 71. Alternative

Sometimes roll-forward is safer than rollback.

Document decision criteria.

------------------------------------------------------------------------

# Part 70 --- Hypercare

## 72. Post-Launch

Define a period of increased observation.

Monitor:

```text
traffic
P99
errors
CPU
memory
connections
replication
application fallback
```

------------------------------------------------------------------------

# Part 71 --- Hypercare Ownership

## 73. Schedule

Assign responders and handoff times.

Avoid ambiguous:

```text
someone will watch it
```

------------------------------------------------------------------------

# Part 72 --- Hypercare Exit

## 74. Criteria

Examples:

```text
stable SLO
no critical alerts
capacity within expected range
no unexplained errors
runbooks proven
```

Agree on a minimum observation period covering the relevant peak and scheduled background activity. If a critical incident occurs, reassess the observation window. Record a handoff to the receiving on-call team with active risks, alert routes and owners before ending hypercare.

------------------------------------------------------------------------

# Part 73 --- Evidence Repository

## 75. Store

Keep:

```text
architecture
test results
capacity report
failover evidence
restore evidence
security review
dashboards
runbooks
go-live plan
sign-offs
```

in the approved documentation system.

------------------------------------------------------------------------

# Part 74 --- Exceptions

## 76. Track

If a requirement is not met, document:

```text
gap
risk
business impact
mitigation
owner
due date
approval
```

Follow the Chapter 44 example policy. Missing ownership, unresolved data handling restrictions, insufficient failure capacity and missed recovery objectives block launch. For eligible deviations, require an independent approver, tested compensating control, responsible owner, remediation deadline and expiry. Recheck at launch and at handoff. An expired exception reopens the gap.

------------------------------------------------------------------------

# Part 75 --- Blocker vs. Follow-Up

## 77. Classify

A blocker prevents production launch.

A follow-up is accepted risk with a committed remediation plan.

Do not silently downgrade blockers.

------------------------------------------------------------------------

# Part 76 --- Example Blockers

## 78. Possible

Depending on workload criticality:

```text
no tested restore
no failover validation
insufficient N-1 capacity
unknown owner
critical security exposure
no production monitoring
unbounded client retries
unsupported platform/version
```

------------------------------------------------------------------------

# Part 77 --- Go/No-Go Meeting

## 79. Evidence-Based

Review:

```text
blockers
exceptions
test results
capacity
recovery
security
monitoring
rollback
```

Do not make the meeting a status-only discussion.

------------------------------------------------------------------------

# Part 78 --- Sign-Off Roles

## 80. Example

```text
application owner
Redis/platform owner
SRE/operations
security where required
infrastructure/platform
release/change owner
```

Use organizational policy.

------------------------------------------------------------------------

# Part 79 --- Production Readiness Scorecard

## 81. Categories

Use the eleven areas in section 121. Record each underlying control separately before summarizing the area.

| Status | Required interpretation |
|---|---|
| PASS | Current, scoped evidence meets the criterion. |
| PASS WITH EXCEPTION | An eligible deviation has valid risk acceptance under section 76. Preserve the original test result. |
| FAIL | Evidence demonstrates a missed requirement without a valid exception. |
| PENDING | Evidence is missing, stale, inconclusive or outside the proposed scope. |
| N/A | A reviewer documented why the control does not apply. |

A required FAIL or PENDING means NO-GO. A blank row is PENDING. An N/A without an approved rationale is also PENDING. Record exceptions separately in the Chapter 44 review. Only the change authority can issue GO after all required checks and approvals are current.

------------------------------------------------------------------------

# Part 80 --- No Percentage Theater

## 82. Important

Avoid declaring:

```text
92% ready
```

if the missing 8% is:

```text
restore testing
or
failover capacity
```

Critical controls should be gates, not averaged scores.

------------------------------------------------------------------------

# Part 81 --- Failure Injection Program

## 83. Required

Test representative failures before production or through an approved
game-day program.

Sections 84–95 describe twelve separate drills. Start with tabletop review. Run live faults only in an authorized, isolated environment using synthetic data, a recovery owner, a maximum duration, an independent recovery path and explicit stop limits. Verify baseline health before each exercise. Stop on unexpected impact and restore normal conditions before continuing. A tabletop result cannot close a required live test.

------------------------------------------------------------------------

# Part 82 --- Failure 1: Redis Node Failure

## 84. Validate

Measure:

```text
detection
failover
application errors
reconnect
recovery
```

------------------------------------------------------------------------

# Part 83 --- Failure 2: Application Reconnect Storm

## 85. Validate

Confirm retry/backoff/jitter prevent amplification.

------------------------------------------------------------------------

# Part 84 --- Failure 3: Memory Pressure

## 86. Validate

Observe:

```text
eviction/OOM behavior
alerts
application impact
runbook
```

Use a bounded disposable dataset. Distinguish keys evicted by policy, a write rejected at the database memory limit and a host process terminated by the operating system. Do not intentionally exhaust shared host memory.

------------------------------------------------------------------------

# Part 85 --- Failure 4: Hot Key / Hot Shard

## 87. Validate

Confirm monitoring detects skew and the team knows the mitigation path.

------------------------------------------------------------------------

# Part 86 --- Failure 5: Network Denial

## 88. Validate

Block a disposable client's path in nonproduction.

Confirm layered troubleshooting.

Restrict the fault to the disposable client and preserve administrative access. Use an unaffected control client, restore the rule at the time limit and verify recovery with a new connection.

------------------------------------------------------------------------

# Part 87 --- Failure 6: Credential Failure

## 89. Validate

Use an invalid lab credential.

Confirm clear detection and safe recovery.

------------------------------------------------------------------------

# Part 88 --- Failure 7: Certificate Trust Failure

## 90. Validate

Use wrong CA/hostname in a lab client.

Confirm TLS fails closed.

------------------------------------------------------------------------

# Part 89 --- Failure 8: Backup Failure

## 91. Validate

Simulate an approved backup failure condition and verify
alert/runbook/escalation.

------------------------------------------------------------------------

# Part 90 --- Failure 9: Restore Exercise

## 92. Validate

Restore a known recovery point into isolation and validate
data/application behavior.

------------------------------------------------------------------------

# Part 91 --- Failure 10: Infrastructure Failure

## 93. Validate

Simulate an approved node/VM/Kubernetes failure and verify Redis and
application recovery.

------------------------------------------------------------------------

# Part 92 --- Failure 11: DNS Failure

## 94. Validate

Use a disposable client with invalid DNS and confirm detection.

------------------------------------------------------------------------

# Part 93 --- Failure 12: Monitoring Failure

## 95. Validate

Confirm the team can identify and respond when telemetry itself is
unavailable.

------------------------------------------------------------------------

# Part 94 --- Production Readiness Lab

## 96. Build a Candidate Service

Use an approved nonproduction Redis Enterprise database and application
client.

Collect:

```text
architecture
workload
capacity
HA
backup
security
monitoring
runbooks
```

------------------------------------------------------------------------

# Part 95 --- Lab: Architecture Review

## 97. Produce

Create a diagram showing:

```text
client
DNS
network
Redis
failure domains
backup
monitoring
```

Identify every dependency owner.

------------------------------------------------------------------------

# Part 96 --- Lab: Client Validation

## 98. Test

Verify:

```text
TLS
authentication
pooling
timeouts
retry
jitter
```

Trigger one controlled connection failure.

------------------------------------------------------------------------

# Part 97 --- Lab: Load Acceptance

## 99. Test

Run representative peak load.

Record:

```text
ops/sec
P95
P99
CPU
memory
connections
network
errors
```

------------------------------------------------------------------------

# Part 98 --- Lab: N-1

## 100. Test

Use a preapproved simulation of the required component loss in an isolated environment. Confirm current backups or the approved rebuild path, quorum, redundant placement and spare capacity before starting. Observe client outcomes against the drill thresholds. Do not delete a database, volume or operator resource to demonstrate failover.

------------------------------------------------------------------------

# Part 99 --- Lab: Recovery

## 101. Continue

Continue representative traffic only while the approved safety limits hold. If the time or impact limit is reached, stop the test load, initiate recovery and record the failed or incomplete result. Track client recovery and restoration of redundancy independently.

------------------------------------------------------------------------

# Part 100 --- Lab: Backup Evidence

## 102. Verify

Record:

```text
last successful backup
age
size
destination
retention
alert
```

------------------------------------------------------------------------

# Part 101 --- Lab: Restore

## 103. Test

Restore into an isolated target.

Validate:

```text
data
TTL where relevant
application smoke
duration
```

------------------------------------------------------------------------

# Part 102 --- Lab: Security

## 104. Verify

Test:

```text
least privilege
TLS trust
wrong credential failure
secret redaction
```

------------------------------------------------------------------------

# Part 103 --- Lab: Alert Delivery

## 105. Trigger Safe Alert

Verify:

```text
alert fires
notification arrives
owner recognizes it
runbook link works
```

------------------------------------------------------------------------

# Part 104 --- Lab: Runbook Exercise

## 106. Choose One

Execute a full operational runbook from symptom through validation.

Record missing steps.

------------------------------------------------------------------------

# Part 105 --- Lab: Go-Live Rehearsal

## 107. Simulate

Run:

```text
prechecks
traffic ramp
validation
stop-condition check
rollback decision
hypercare
```

without production users.

**Offline canary exercise.** Assume an approved launch and a healthy control group. Review one candidate cohort over a continuous window. The sample policy requires at least ten minutes and 10,000 eligible logical requests, with no more than 0.5% failures and successful-request p99 at most 100 ms. Count timeouts as failures. A critical incident takes priority over all other inputs.

Save as `canary48.py` and run with Python 3. The function checks only these illustrative stage limits. It has no access to Redis or traffic controls.

```python
from math import isfinite


def stage(minutes, requests, failures, p99_ms, *, fresh, critical):
    if critical is True:
        return "STOP"
    if critical is not False or fresh is not True:
        return "HOLD"
    if any(type(x) is not int or x < 0 for x in (minutes, requests, failures)):
        return "HOLD"
    if requests == 0 or failures > requests:
        return "HOLD"
    if failures * 200 > requests:
        return "STOP"
    if type(p99_ms) not in (int, float) or p99_ms < 0:
        return "HOLD"
    if type(p99_ms) is float and not isfinite(p99_ms):
        return "HOLD"
    if p99_ms > 100:
        return "STOP"
    if minutes < 10 or requests < 10000:
        return "HOLD"
    return "REVIEW"


if __name__ == "__main__":
    for row in [(10, 10000, 50, 100), (10, 10000, 51, 90),
                (10, 9000, 10, 90), (10, 10000, 20, 101)]:
        print(stage(*row, fresh=True, critical=False))
```

| Expected result in order | Interpretation |
|---|---|
| REVIEW | Both limits are met exactly. Review the control group, Redis health and all remaining gates before any increase. |
| STOP | 51 of 10,000 requests failed, or 0.51%. Freeze the ramp and assess impact. |
| HOLD | Too few requests. Keep the stage unchanged and gather evidence within the approved window. |
| STOP | The p99 exceeds the limit despite a low error rate. |

The exercise stops on an observed breach even during sampling. HOLD pauses expansion. If visibility is lost, use the approved telemetry-loss procedure and time limit. Never keep an unobservable canary running indefinitely. Record the decision, evidence, operator and next review time. No output grants production authorization.

------------------------------------------------------------------------

# Part 106 --- Troubleshooting Readiness Gaps

## 108. No Baseline

If peak workload is unknown:

```text
do not guess
```

collect representative load evidence before sign-off.

------------------------------------------------------------------------

# Part 107 --- No Restore Test

## 109. Gap

If recovery depends on backups, mark the restore control PENDING until an isolated restore is verified. A missed objective is FAIL. If all required state can be rebuilt, record the approved backup exclusion and test the rebuild against the service recovery objective.

------------------------------------------------------------------------

# Part 108 --- No N-1 Capacity

## 110. Gap

Under the Chapter 44 example policy, insufficient capacity after a required loss blocks launch. Add capacity, change placement or formally revise the supported workload with the service owner. Retest the approved scope under failure and recovery load. An untested workaround cannot close the blocker.

------------------------------------------------------------------------

# Part 109 --- Client Retries Unbounded

## 111. Gap

Fix before launch when they can amplify Redis incidents.

------------------------------------------------------------------------

# Part 110 --- Alert Has No Owner

## 112. Gap

An alert without a responder is telemetry, not an operational control.

------------------------------------------------------------------------

# Part 111 --- Unknown Secret Rotation

## 113. Gap

Document and test rotation before a credential-expiry incident forces
the exercise.

------------------------------------------------------------------------

# Part 112 --- Unsupported Version

## 114. Gap

Do not normalize unsupported platform/operator/client combinations.

Resolve compatibility before production where required.

------------------------------------------------------------------------

# Part 113 --- Runbook 1: Go-Live Go/No-Go

## 115. Procedure

```text
1. Confirm release identity, change scope, window and decision authority.
2. Record NO-GO for any blocker or pending required evidence.
3. Review accepted exceptions.
4. Confirm Redis health.
5. Confirm capacity/N-1.
6. Confirm restore or approved rebuild evidence.
7. Confirm security.
8. Confirm dashboards/alerts.
9. Confirm rollback and owners.
10. Record GO or NO-GO.
```

------------------------------------------------------------------------

# Part 114 --- Runbook 2: Launch Traffic Ramp

## 116. Procedure

```text
1. Capture pre-launch baseline.
2. Enable first traffic stage.
3. Check P99/errors.
4. Check Redis CPU/memory/connections.
5. Check replication.
6. Compare stop conditions.
7. Require sufficient samples, current telemetry and explicit stage approval.
8. Repeat validation.
9. Reach full traffic.
10. Enter hypercare.
```

------------------------------------------------------------------------

# Part 115 --- Runbook 3: Launch Rollback

## 117. Procedure

```text
1. Confirm rollback trigger.
2. Stop traffic increase.
3. Preserve evidence.
4. Assess Redis writes/data implications.
5. Stop if write ownership is uncertain. Reconcile before routing back.
6. Verify the previous path and execute only the authorized recovery plan.
7. Validate data consistency.
8. Monitor errors/P99.
9. Communicate status.
10. Open corrective action.
```

------------------------------------------------------------------------

# Part 116 --- Runbook 4: Hypercare Incident

## 118. Procedure

```text
1. Confirm user impact.
2. Freeze unrelated changes.
3. Capture launch timeline.
4. Compare against pre-launch baseline.
5. Identify application/Redis/infrastructure layer.
6. Apply safe mitigation.
7. Validate recovery.
8. Decide continue vs rollback.
9. Preserve evidence.
10. Update readiness findings.
```

------------------------------------------------------------------------

# Part 117 --- Runbook 5: Readiness Exception

## 119. Procedure

```text
1. Check eligibility under section 76. Reject nonwaivable gaps.
2. Quantify impact/risk.
3. Test the compensating control and record the result.
4. Assign owner.
5. Set remediation deadline, expiry and escalation reminder.
6. Obtain required approval.
7. Track evidence.
8. Revalidate after remediation.
9. Close exception.
10. Update readiness record.
```

------------------------------------------------------------------------

# Part 118 --- Runbook 6: Post-Launch Acceptance

## 120. Procedure

```text
1. Review hypercare metrics.
2. Review incidents/alerts.
3. Confirm capacity assumptions.
4. Confirm backup success.
5. Confirm replication/HA.
6. Confirm no security drift.
7. Review client behavior.
8. Capture lessons.
9. Assign follow-ups.
10. Close launch only when exit criteria pass.
```

------------------------------------------------------------------------

# Part 119 --- Production Readiness Scorecard

## 121. Template

Use one copy for each release. Expand each area into its required controls using section 125. Apply the status definitions in section 81. Keep evidence for failures and excluded controls as well as successful tests.

| Area | Status | Evidence or criterion | Exception or rationale | Owner |
|---|---|---|---|---|
| Architecture | PENDING | Placement and dependency map | | |
| Workload | PENDING | Peak and value distribution | | |
| Client | PENDING | Timeout, retry and reconnect results | | |
| Capacity | PENDING | Required loss and rebuild margins | | |
| HA | PENDING | Promotion and redundancy timings | | |
| Recovery | PENDING | Data checks and recovery objectives | | |
| Security | PENDING | Access, trust and rotation tests | | |
| Observability | PENDING | Alert receipt and acknowledgement | | |
| Infrastructure | PENDING | Placement, storage and quota evidence | | |
| Operations | PENDING | Runbook rehearsal and escalation | | |
| Go-Live | PENDING | Rollout and recovery rehearsal | | |

Replace each criterion with a link to reviewed evidence and record the reviewer and UTC timestamp. Keep the final release authorization separate from this technical scorecard.

------------------------------------------------------------------------

# Part 120 --- Go-Live Checklist

## 122. Before Launch

Apply section 81 to every checklist. Leave untested items open. Record approved exclusions and deviations in the scorecard. Use the checklists as prompts, with the scorecard as the decision record.

-   [ ] Architecture approved.
-   [ ] Owners confirmed.
-   [ ] Workload baseline captured.
-   [ ] Key/value/TTL design reviewed.
-   [ ] Client version supported.
-   [ ] Timeouts configured.
-   [ ] Retry/backoff/jitter validated.
-   [ ] Connection budget validated.
-   [ ] TLS/authentication validated.
-   [ ] Capacity baseline passed.
-   [ ] Growth forecast reviewed.
-   [ ] N-1 passed.
-   [ ] Failover under load passed.
-   [ ] Recovery under load passed.
-   [ ] Backup current where required.
-   [ ] Restore or approved rebuild tested.
-   [ ] RPO/RTO evidence available.
-   [ ] Security review passed.
-   [ ] Access review completed.
-   [ ] Dashboards ready.
-   [ ] Alerts tested.
-   [ ] Runbooks tested.
-   [ ] Escalations current.
-   [ ] Stop conditions defined.
-   [ ] Rollback rehearsed.
-   [ ] Hypercare staffed.
-   [ ] Blockers closed.
-   [ ] Exceptions approved.
-   [ ] Change approved.
-   [ ] Evidence repository updated.
-   [ ] GO decision recorded.

------------------------------------------------------------------------

# Part 121 --- Hypercare Checklist

## 123. During

-   [ ] Traffic within expected range.
-   [ ] P95/P99 within SLO.
-   [ ] Error rate normal.
-   [ ] CPU normal.
-   [ ] Memory/headroom normal.
-   [ ] Connections normal.
-   [ ] Network normal.
-   [ ] Replication healthy.
-   [ ] Persistence healthy.
-   [ ] Backup healthy.
-   [ ] No unexpected evictions.
-   [ ] No reconnect storm.
-   [ ] No security/auth spike.
-   [ ] No infrastructure pressure.
-   [ ] Alerts routed correctly.
-   [ ] Incidents documented.
-   [ ] Capacity assumptions confirmed.
-   [ ] No unexplained drift.
-   [ ] Follow-ups assigned.
-   [ ] Exit criteria reviewed.

------------------------------------------------------------------------

# Part 122 --- Final Operational Acceptance

## 124. Sign-Off Record

```text
Service:
Environment:
Release / configuration revision:
Cluster / database UID:
Evidence revision and UTC review time:
Business owner:
Application owner:
Redis/platform owner:
SRE owner:
Security reviewer:
Infrastructure reviewer:
Change reference:
Go-live date:
RPO:
RTO:
Availability/SLO:
Readiness result:
Decision authority / GO or NO-GO / time:
Open exceptions and expiries:
Stage decisions and stop events:
Post-cutover write ownership:
Hypercare window:
Exit criteria and observed results:
Receiving owner / remaining actions:
Final acceptance decision and date:
```

------------------------------------------------------------------------

# Part 123 --- Production Acceptance Checklist

## 125. Complete Readiness

-   [ ] Service scope documented.
-   [ ] Ownership complete.
-   [ ] Criticality documented.
-   [ ] Architecture diagram current.
-   [ ] Data flow documented.
-   [ ] Redis use case classified.
-   [ ] Source-of-truth behavior documented.
-   [ ] Key design reviewed.
-   [ ] Value sizes measured.
-   [ ] TTL strategy reviewed.
-   [ ] Cache protection reviewed where applicable.
-   [ ] Invalidation reviewed where applicable.
-   [ ] Client library/version documented.
-   [ ] Timeouts validated.
-   [ ] Retry/backoff/jitter validated.
-   [ ] Connection pool validated.
-   [ ] Maximum autoscale included.
-   [ ] Reconnect behavior tested.
-   [ ] Authentication/least privilege validated.
-   [ ] TLS/certificate validation passed.
-   [ ] Network path documented.
-   [ ] DNS behavior tested.
-   [ ] Peak workload baseline captured.
-   [ ] 30/90-day forecast reviewed.
-   [ ] N-1 passed.
-   [ ] Required failure-domain scenario passed.
-   [ ] Recovery capacity passed.
-   [ ] Shard skew reviewed.
-   [ ] Load test passed.
-   [ ] Soak test passed.
-   [ ] Failover-under-load passed.
-   [ ] Persistence validated where used.
-   [ ] Backup evidence current where required.
-   [ ] Restore or approved rebuild test passed.
-   [ ] DR tested where required.
-   [ ] RPO evidence passed.
-   [ ] RTO evidence passed.
-   [ ] Security baseline passed.
-   [ ] Access review passed.
-   [ ] Credential rotation tested.
-   [ ] Certificate rotation tested.
-   [ ] Monitoring layers complete.
-   [ ] P95/P99 dashboards available.
-   [ ] Error metrics available.
-   [ ] Capacity metrics available.
-   [ ] Reliability metrics available.
-   [ ] Critical alert delivery tested.
-   [ ] SLO defined.
-   [ ] Kubernetes readiness passed where applicable.
-   [ ] Cloud infrastructure readiness passed.
-   [ ] Storage capacity/performance validated.
-   [ ] Cloud quotas reviewed.
-   [ ] Automation safety controls passed.
-   [ ] IaC/GitOps ownership documented.
-   [ ] Required runbooks exist and are tested.
-   [ ] Escalation paths current.
-   [ ] Vendor escalation evidence process known.
-   [ ] Go-live plan approved.
-   [ ] Stop conditions defined.
-   [ ] Rollback plan tested.
-   [ ] Hypercare plan staffed.
-   [ ] Twelve failure scenarios exercised.
-   [ ] Blockers closed.
-   [ ] Exceptions approved.
-   [ ] Final go/no-go recorded.

------------------------------------------------------------------------

# Knowledge Validation

## 126. Questions

1.  Why is a successful Redis PING insufficient for production
    readiness?
2.  What dependencies belong in the Redis service scope?
3.  Why must every dependency have an owner?
4.  Why classify Redis as cache/session/stream/authoritative data?
5.  Why document the source of truth?
6.  What client settings belong in readiness review?
7.  Why are unbounded retries dangerous?
8.  Why must maximum application autoscaling be included in connection
    capacity?
9.  Why test reconnect behavior?
10. Why must actual failure-domain placement be verified?
11. What does N-1 acceptance prove?
12. Why test recovery after failover, not only failover?
13. Why must load tests reproduce command mix and value sizes?
14. Why run a soak test?
15. Why is backup configuration insufficient without restore testing?
16. What makes end-to-end RTO larger than Redis recovery time?
17. Why test credential rotation before production?
18. Why test certificate rotation?
19. Which monitoring layers belong in readiness?
20. Why should critical alerts have runbooks and owners?
21. Why are Kubernetes/cloud dependencies part of Redis readiness?
22. Why should cloud quotas be reviewed?
23. Why must operational runbooks be exercised?
24. What belongs in a go-live stop condition?
25. Why must rollback consider Redis writes/data semantics?
26. When might roll-forward be safer?
27. What is hypercare?
28. Why should critical readiness controls be gates rather than averaged
    scores?
29. What should happen to an unresolved readiness exception?
30. What evidence is required before final operational acceptance?

------------------------------------------------------------------------

# Hands-On Acceptance Checklist

## 127. Lab Completion

-   [ ] Built service architecture diagram.
-   [ ] Assigned dependency owners.
-   [ ] Documented workload/data flow.
-   [ ] Validated client reliability settings.
-   [ ] Captured peak load baseline.
-   [ ] Validated N-1.
-   [ ] Tested failover under load.
-   [ ] Tested recovery under load.
-   [ ] Verified backup evidence.
-   [ ] Completed isolated restore.
-   [ ] Validated least privilege/TLS.
-   [ ] Tested alert delivery.
-   [ ] Exercised one complete runbook.
-   [ ] Rehearsed go-live.
-   [ ] Rehearsed rollback decision.
-   [ ] Defined hypercare.
-   [ ] Exercised twelve failure scenarios.
-   [ ] Completed readiness scorecard.
-   [ ] Completed go-live checklist.
-   [ ] Completed hypercare checklist.
-   [ ] Completed final acceptance record.
-   [ ] Reviewed six production-readiness runbooks.
-   [ ] Closed or approved all gaps.
-   [ ] Recorded final GO/NO-GO.

------------------------------------------------------------------------

# 128. Lab Cleanup

Inventory disposable Chapter 48 resources before cleanup.

```text
test database
test application
test identities
test alerts
temporary dashboards
failure-injection rules
temporary network policies
test backup/restore targets
```

Prefer expiring synthetic markers and let them expire. Avoid unscoped scans and deletion by prefix. Reconcile any unexpected persistent key with the test owner. Apply Chapter 47 retirement checks before removing a database or restore target. Verify the cluster identity, database UID, dependencies and retention decision. Remove only resources documented as created by the exercise.

Restore normal network policies and alert routes. Confirm healthy client traffic, redundancy and monitoring. Record cleanup evidence and any remaining owner actions.

Retain readiness evidence required by organizational policy.

------------------------------------------------------------------------

# 129. Key Takeaways

1.  Redis is production-ready only when the complete service is
    operationally ready.
2.  Readiness requires evidence, not verbal confirmation.
3.  Ownership is a production dependency.
4.  Redis use-case classification determines recovery and data-loss
    expectations.
5.  Client behavior is part of Redis reliability.
6.  Timeouts, bounded retries, backoff, and jitter must be validated.
7.  Connection capacity must include maximum application autoscaling.
8.  Production capacity must include failure and recovery headroom.
9.  Failover must be tested under realistic traffic.
10. Recovery must be observed until redundancy is restored.
11. Backups are not proven until restore is tested.
12. RPO and RTO must be supported by measured architecture behavior.
13. Security includes identities, TLS, secrets, networks, and rotation.
14. Monitoring must cover applications, clients, Redis, and
    infrastructure.
15. Critical alerts require tested routing and runbooks.
16. Kubernetes and cloud dependencies are part of Redis production
    readiness.
17. Runbooks should be exercised, not merely written.
18. Go-live stop conditions must be defined before traffic moves.
19. Rollback must account for data written after cutover.
20. Hypercare needs named owners and measurable exit criteria.
21. Failure injection reveals operational gaps before customers do.
22. Critical readiness controls should be gates, not averaged into a
    percentage.
23. Exceptions require explicit risk, mitigation, owner, due date, and
    approval.
24. Final acceptance should leave an auditable evidence record.
25. Production readiness is a repeatable engineering process, not a
    one-time meeting.

------------------------------------------------------------------------

# 130. References

Validate all Redis Enterprise behavior, supported architectures, client
requirements, HA, backup, security, Kubernetes, cloud, and operational
procedures against the exact deployed product versions.

- [Redis Software replication](https://redis.io/docs/latest/operate/rs/databases/durability-ha/replication/)
- [Rack-zone awareness](https://redis.io/docs/latest/operate/rs/clusters/configure/rack-zone-awareness/)
- [Database persistence](https://redis.io/docs/latest/operate/rs/databases/configure/database-persistence/)
- [Scheduled backups](https://redis.io/docs/latest/operate/rs/databases/import-export/schedule-backups/)
- [Import and destination data loss](https://redis.io/docs/latest/operate/rs/databases/import-export/import-data/)
- [Database-only access](https://redis.io/docs/latest/operate/rs/security/access-control/create-db-roles/)
- [Google SRE Workbook — Implementing SLOs](https://sre.google/workbook/implementing-slos/)
- [Google SRE Workbook — Canarying Releases](https://sre.google/workbook/canarying-releases/)
- [Redis Software monitoring](https://redis.io/docs/latest/operate/rs/monitoring/)
- [Encryption in Redis Software](https://redis.io/docs/latest/operate/rs/security/encryption/)
- [Redis PING](https://redis.io/docs/latest/commands/ping/)

# Next Chapter

[Chapter 49 — Redis Enterprise Incident Management, RCA & Corrective Action Engineering](./49-redis-enterprise-incident-management-rca-corrective-action-engineering.md)

Chapter 49 will cover:

-   incident classification
-   symptom-first triage
-   incident command
-   Redis evidence collection
-   timeline construction
-   application/Redis/infrastructure correlation
-   mitigation selection
-   change control during incidents
-   recovery validation
-   stakeholder communication
-   vendor escalation
-   blameless RCA
-   contributing factors
-   corrective/preventive actions
-   action ownership
-   recurrence prevention
-   incident drills
-   operational runbooks
-   production acceptance
