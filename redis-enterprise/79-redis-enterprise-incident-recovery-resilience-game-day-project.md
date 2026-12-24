# Chapter 79 — Redis Enterprise Incident, Recovery & Resilience Game-Day Project

[← Previous · 78](78-redis-enterprise-kubernetes-production-operations-project.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 80 →](80-redis-enterprise-final-production-readiness-acceptance-project.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 13 — Production Projects & Final Acceptance\
**Level:** Advanced → Production Incident, Recovery & Resilience
Game-Day Capstone\
**Audience:** SREs, DBREs, Redis Administrators, Platform Engineers,
Kubernetes Administrators, Application Engineers, Incident Commanders\
**Lab type:** End-to-end incident detection, triage, command structure,
evidence preservation, layered fault isolation,
latency/memory/network/storage/node/shard/security/Kubernetes failures,
backup and restore, regional recovery, controlled fault injection,
RPO/RTO measurement, communication, recovery validation, post-incident
analysis, resilience scoring, runbooks, and production game-day
acceptance

---

# 1. Objective

A resilient Redis Enterprise platform is not one that never fails.

A resilient platform is one that can:

``` text
detect
understand
contain
recover
validate
learn
```

when failure occurs.

Production incidents rarely respect component boundaries.

A user may report:

``` text
"the application is slow"
```

while the underlying cause could be:

``` text
client connection exhaustion
DNS
packet loss
TLS
proxy pressure
hot key
hot shard
memory pressure
large command
persistence
storage
node failure
Kubernetes scheduling
credential rotation
regional dependency
```

This project integrates the complete operational tutorial into a
realistic incident and resilience workflow.

By the end, you should be able to:

-   define incident severity.
-   establish incident command roles.
-   detect and scope Redis incidents.
-   preserve evidence before destructive actions.
-   build a timestamped incident timeline.
-   isolate application vs Redis vs infrastructure.
-   diagnose latency.
-   diagnose memory pressure.
-   diagnose network failures.
-   diagnose storage/persistence failures.
-   diagnose node and shard failures.
-   diagnose authentication/TLS incidents.
-   diagnose Kubernetes incidents.
-   recover from data loss.
-   execute regional recovery.
-   measure RPO and RTO.
-   run controlled game days.
-   define abort conditions.
-   validate service recovery.
-   communicate during incidents.
-   perform blameless post-incident analysis.
-   score resilience.
-   create corrective actions.
-   complete production game-day acceptance.

---

# 2. Core Production Principle

Assign incident command and stabilize the affected service. Capture volatile evidence in parallel when safe. Give each mitigation an owner, expected effect, observation window and stop condition. If urgent work must proceed concurrently, record dependencies and timestamps so teams do not undo one another's changes.

---

# Part 1 — Incident Lifecycle

## 3. Model

Use a single incident record from first impact through review. Detection and declaration trigger coordinated work. Containment, evidence capture and diagnosis can overlap. Separate the time customer service returns from the time redundancy is rebuilt, the incident is closed and corrective actions are verified.

---

# Part 2 — Detection

## 4. Sources

Incidents may be detected through:

``` text
application alerts
Redis alerts
Kubernetes alerts
synthetic probes
customer reports
business metrics
```

---

# Part 3 — User Impact

## 5. First Question

Determine:

``` text
who is affected?
what operation fails?
how many users?
which region/environment?
since when?
```

---

# Part 4 — Severity

## 6. Use Organizational Standard

Example concepts:

``` text
SEV-1
SEV-2
SEV-3
```

Do not invent a parallel severity system if one already exists.

---

# Part 5 — Severity Inputs

## 7. Consider

``` text
customer impact
business impact
scope
duration
data risk
security risk
recovery complexity
```

---

# Part 6 — Incident Commander

## 8. Role

Coordinates:

``` text
priorities
owners
decisions
communication
```

The IC should not become the only engineer troubleshooting.

---

# Part 7 — Technical Lead

## 9. Role

Coordinates technical investigation and recovery.

---

# Part 8 — Scribe

## 10. Role

Maintains:

``` text
timeline
actions
observations
decisions
```

---

# Part 9 — Communications Lead

## 11. Role

Provides stakeholder updates according to incident policy.

---

# Part 10 — Subject-Matter Experts

## 12. Examples

``` text
Redis
application
Kubernetes
network
storage
cloud
security
```

Engage based on evidence.

---

# Part 11 — Incident Channel

## 13. Establish

Use approved:

``` text
bridge
chat/channel
ticket/incident record
```

with clear ownership.

---

# Part 12 — Timestamp Standard

## 14. Choose

Use one consistent timezone, preferably the organization's incident
standard.

Avoid mixing ambiguous local timestamps.

---

# Part 13 — Timeline

## 15. Record

This synthetic recovery drill uses UTC on one date. The service targets are detection within 120 seconds, declaration within 300 seconds, a recovery point objective (RPO) of 300 seconds and a recovery time objective (RTO) of 1,800 seconds.

| UTC | Observation or action | Owner | Evidence |
| --- | --- | --- | --- |
| 09:53:00 | Last verified contiguous checkpoint | Data lead | Independent acknowledgment ledger |
| 10:00:00 | Critical workflow first unavailable | Observer | Synthetic transaction trace |
| 10:01:30 | Alert fires | On-call engineer | Alert event |
| 10:04:00 | Incident declared | Incident commander | Incident record |
| 10:09:00 | Mitigation takes effect | Application lead | Retry volume stabilizes |
| 10:18:00 | Redis responds | Redis lead | Endpoint check |
| 10:24:00 | Agreed business recovery checks pass | Application lead | Transaction results |

Service availability returns within the time objective. The recovery point misses its objective. Keep the data-loss finding open and escalate to the data owner. No production cutover is implied by this exercise.

---

# Part 14 — Evidence Before Restart

## 16. Preserve

Where feasible, capture bounded before-and-after windows from existing telemetry. Record UTC time, affected component IDs, role and placement, client errors, replication state, recent changes and evidence locations. Preserve pre-restart events and previous container logs when available. Use restricted storage for raw artifacts and share sanitized excerpts. Never delay urgent containment to complete a checklist.

---

# Part 15 — Why Restart Is Dangerous

## 17. It Can

``` text
erase evidence
temporarily hide root cause
trigger failover
cause cache cold start
increase recovery load
```

---

# Part 16 — Emergency Restart

## 18. Sometimes Necessary

If immediate stabilization requires restart, record:

``` text
why
what evidence was captured
what was restarted
time
result
```

---

# Part 17 — Known-Good Baseline

## 19. Compare

Incident data is more useful when compared with:

``` text
normal same-hour baseline
previous day/week
healthy database
healthy node
healthy region
```

---

# Part 18 — Recent Changes

## 20. Always Ask

``` text
application deploy?
Redis change?
credential rotation?
certificate?
NetworkPolicy?
node maintenance?
upgrade?
data load?
batch job?
```

---

# Part 19 — Correlation Is Not Causation

## 21. Important

A change near incident start is a lead, not automatic root cause.

Validate with evidence.

---

# Part 20 — Scope Matrix

## 22. Ask

Is the problem:

``` text
one user?
one app?
one pod?
one database?
one shard?
one node?
one zone?
one region?
all services?
```

---

# Part 21 — Healthy Control

## 23. Powerful

Compare failing path with a known-good path.

This quickly isolates shared vs local dependencies.

---

# Part 22 — End-to-End Path

## 24. Trace

Trace a request from the application pool through name resolution, routing, TCP, TLS, proxy and shard execution. Identify which phases occur only on new connections. Persistence and replication can contend for resources or affect acknowledgment timing depending on configuration. Do not assume every read synchronously waits for both.

---

# Part 23 — Application Evidence

## 25. Collect

``` text
P95/P99
errors
timeouts
pool wait
connection failures
retry count
request volume
```

---

# Part 24 — Redis Evidence

## 26. Collect

``` text
ops/sec
latency
command stats
SLOWLOG
memory
evictions
connections
shard/node CPU
network
replication
```

---

# Part 25 — Infrastructure Evidence

## 27. Collect

``` text
node CPU/memory
network
storage
Kubernetes events
pod restarts
node pressure
```

---

# Part 26 — Layered Isolation

## 28. Sequence

Use a known client path and an approved synthetic transaction. Stop at the first failed prerequisite and compare with a healthy control.

| Observation | Next check |
| --- | --- |
| DNS lookup fails | Compare namespace, resolver and configured hostname |
| TCP connects but TLS fails | Check endpoint name, trust chain, validity and protocol |
| TLS succeeds but login fails | Check the loaded identity and secret version |
| Login succeeds but an operation is denied | Inspect database role, command and key permissions |
| Redis responds but the workflow stalls | Trace pool wait, retries, payload transfer and dependencies |

Repeat from the same network and identity class after mitigation. Keep probes bounded and avoid live customer mutations.

---

# Part 27 — DNS

## 29. Failure Symptoms

``` text
name resolution errors
connect attempts to stale endpoint
intermittent region-specific failure
```

---

# Part 28 — TCP

## 30. Failure Symptoms

``` text
timeout
refused
reset
```

Each points to different investigation paths.

---

# Part 29 — TLS

## 31. Failure Symptoms

``` text
trust failure
hostname mismatch
expired certificate
protocol mismatch
```

---

# Part 30 — Authentication

## 32. Failure Symptoms

Separate a failed login from an authorization denial. WRONGPASS indicates an authentication problem. NOAUTH indicates the connection needs authentication. NOPERM indicates insufficient permission for an operation. Preserve the error class and endpoint identity without logging credential values. Check fresh connections as well as existing pools.

---

# Part 31 — Redis PING

## 33. Meaning

A successful PING confirms a response on that connection at that moment. It cannot prove write authority, replica freshness or application success. A restricted user may lack PING permission. Use an authorized representative operation without expanding access for the probe.

---

# Part 32 — Representative Command

## 34. Test

Use a safe command representative of the workload.

Do not use destructive production tests.

---

# Part 33 — Business Transaction

## 35. Final Validation

Test the actual critical application journey.

---

# Part 34 — Latency Incident

## 36. Separate

``` text
client latency
network latency
Redis execution
payload transfer
```

---

# Part 35 — SLOWLOG

## 37. Use

Where authorized and supported, inspect a small sample with `SLOWLOG GET 10` and compare two snapshots of `INFO commandstats` from the same scope. Slow log duration excludes client I/O. A quiet log does not exclude high-frequency commands below the threshold, connection delays or large replies. Protect command arguments and client details. Do not reset logs or counters during evidence collection.

For example, 300,000 additional microseconds over 100,000 additional calls gives 3 microseconds per call. This mean cannot explain the tail by itself. Discard comparisons across a restart, a counter reset or a scope change. Use traces to locate delay rather than subtracting unrelated percentiles.

---

# Part 36 — Command Mix

## 38. Compare

Has workload shifted toward:

``` text
expensive commands
large results
scripts
search
vector
batch operations
```

?

---

# Part 37 — Hot Key

## 39. Symptom

One shard/node may show high CPU/network while others remain normal.

---

# Part 38 — Big Key

## 40. Symptom

Large payload can cause:

``` text
network
serialization
client latency
deletion latency
```

---

# Part 39 — Retry Storm

## 41. Symptom

If 10,000 logical requests generate 14,000 attempts, the amplification factor is 1.4. Check whether retries rose before or after the first errors. Bound attempts by a shared deadline and retry budget with jitter. A write timeout can leave an unknown outcome. Reconcile it before replaying a non-idempotent operation.

---

# Part 40 — Connection Storm

## 42. Symptom

Large reconnect burst after:

``` text
failover
deployment
DNS change
credential rotation
```

---

# Part 41 — Memory Incident

## 43. Capture

``` text
logical Redis memory
RSS
fragmentation
container memory
node memory
```

---

# Part 42 — Eviction Incident

## 44. Ask

Is eviction:

``` text
expected cache policy
or
unexpected capacity pressure?
```

---

# Part 43 — OOM

## 45. Separate

Separate Redis write rejection or eviction at a memory limit from container termination and node-pressure eviction. Compare Redis allocated bytes, resident memory, container usage and node availability at the same time. Check termination reason, pod events and node conditions. Exit code 137 alone cannot establish an out-of-memory kill. Preserve headroom for replication and recovery.

---

# Part 44 — Fragmentation

## 46. Risk

Physical memory may remain high even after logical data decreases.

Do not assume leak immediately.

---

# Part 45 — TTL Storm

## 47. Symptom

Large synchronized expiration can cause transient CPU/latency changes.

---

# Part 46 — Network Incident

## 48. Inspect

``` text
DNS
packet loss
retransmissions
latency
bandwidth
NAT/conntrack
load balancer
NetworkPolicy
```

---

# Part 47 — Packet Loss

## 49. Effect

Even small loss can amplify tail latency and retries.

---

# Part 48 — Bandwidth Saturation

## 50. Effect

Redis execution can remain fast while responses queue on network.

---

# Part 49 — Storage Incident

## 51. Relevant To

``` text
persistence
backup
restore
recovery
data movement
```

---

# Part 50 — Storage Metrics

## 52. Inspect

``` text
IOPS
throughput
latency
queue
capacity
```

---

# Part 51 — Node Failure

## 53. Questions

Map the unavailable node to primary and replica shards. Verify quorum, promotion results and client reachability using independent evidence. Identify unprotected partitions and remaining failure domains. Pause further maintenance while redundancy is degraded. Track the busiest surviving node during rebuild and distinguish restored traffic from restored redundancy.

---

# Part 52 — Shard Failure

## 54. Questions

``` text
primary/replica state
placement
node health
data movement
application impact
```

---

# Part 53 — Rebalancing Incident

## 55. Risk

Data movement can compete with serving traffic.

Monitor:

``` text
CPU
network
storage
P99
```

---

# Part 54 — Persistence Incident

## 56. Ask

``` text
persistence mode
background activity
storage
memory
failure timing
```

---

# Part 55 — Backup Incident

## 57. Ask

``` text
repository reachable?
credentials valid?
network?
storage?
capacity?
```

---

# Part 56 — Replication Incident

## 58. Inspect

Identify local primary/replica replication, cross-cluster Replica Of or Active-Active before interpreting lag. A stopped Replica Of synchronization can flush the destination when restarted (reference 5). Preserve divergent data and verify source authority before taking action. Active-Active requires separate checks for delayed visibility, convergence and client routing.

---

# Part 57 — Security Incident

## 59. Examples

``` text
auth failure spike
credential leak
TLS failure
unexpected source
public exposure
```

---

# Part 58 — Credential Rotation Incident

## 60. Common Cause

Compare rollout cohorts by opaque secret version and test fresh sessions with the intended version only. Existing authenticated pools can hide stale consumers. For a routine rollout, pause and follow Chapter 77. If compromise is suspected, invoke security response promptly. Never restore a suspected compromised credential to clear an availability alert.

---

# Part 59 — Certificate Incident

## 61. Check

``` text
expiry
trust chain
hostname
deployment consistency
```

---

# Part 60 — Kubernetes Incident

## 62. Correlate

``` text
CR status
Operator
pod
node
PVC
Service
EndpointSlice
DNS
NetworkPolicy
events
```

---

# Part 61 — Operator Incident

## 63. Important

Operator failure may stop reconciliation without immediately stopping
the existing Redis data plane.

Distinguish control plane from data plane.

---

# Part 62 — Pending Pod

## 64. Check

If the pod is absent, inspect admission and quota events. If Pending without a node, check FailedScheduling, requests, taints, affinity and volume topology. An assigned pod may still wait for image pulls, initialization or mounts. Check conditions and events before choosing a remediation.

---

# Part 63 — CrashLoop

## 65. Check

``` text
previous logs
events
resources
configuration
probes
```

---

# Part 64 — PVC Incident

## 66. Trace

``` text
pod
PVC
PV
StorageClass
CSI
node
zone
```

---

# Part 65 — Service Incident

## 67. Trace

``` text
Service
selector
readiness
EndpointSlice
DNS
```

---

# Part 66 — Node Pressure

## 68. Check

``` text
MemoryPressure
DiskPressure
PIDPressure
```

and workload usage.

---

# Part 67 — Recovery Principle

## 69. Restore Service Safely

Recovery actions should optimize for:

``` text
user impact
data safety
stability
```

not merely fastest command execution.

---

# Part 68 — One Change at a Time

## 70. Benefit

If multiple changes are made simultaneously, causality becomes difficult
and rollback becomes dangerous.

---

# Part 69 — Recovery Stop Condition

## 71. Define

Stop the current action on unexpected errors, unsafe capacity, lost visibility, uncertain writer ownership or a failed data check. Stabilize the safest known path. Reverse only changes with verified rollback semantics. If a new region accepted writes, reconcile them before any reverse handoff. Assign an incident owner to approve resumption.

---

# Part 70 — Stabilization

## 72. Examples

``` text
reduce traffic
disable problematic batch
rate limit
scale safe capacity
restore network path
rollback recent change
```

depending on evidence.

---

# Part 71 — Load Shedding

## 73. Use

When supported by application architecture, protect critical service by
rejecting/deprioritizing noncritical work.

---

# Part 72 — Source Protection

## 74. Cache Failure

If Redis cache becomes cold/unavailable, protect backend source from
miss storm.

---

# Part 73 — Recovery Validation

## 75. Technical

Confirm:

``` text
Redis health
latency
errors
capacity
replication
```

---

# Part 74 — Recovery Validation

## 76. Application

Confirm:

``` text
critical user journey
read/write
timeouts
error rate
```

---

# Part 75 — Recovery Validation

## 77. Data

Confirm business-critical data semantics.

---

# Part 76 — Monitoring Period

## 78. Do Not Close Immediately

Observe a stable period after recovery.

Duration depends on workload and incident.

---

# Part 77 — Data Loss Incident

## 79. First

Stop actions that could overwrite/reduce recovery options.

Engage application/data owners.

---

# Part 78 — Recovery Source

## 80. Determine

``` text
replica
backup
source system
DR region
```

---

# Part 79 — Backup Restore

## 81. Measure

Preserve the original source and stop automation that could overwrite recovery candidates. Redis Software import erases the destination's existing data (reference 4). Verify the destination cluster and database IDs independently. Use an isolated empty compatible database with client traffic disabled. Verify backup completeness, access, recovery cutoff and compatibility. Recover configuration and credentials through their respective owners.

After import, check representative records, expected expirations, workflow state and business invariants. Keep divergent versions available for reconciliation. Activate customer traffic only after the approved data and write-authority checks pass.

---

# Part 80 — RPO

## 82. Measure

RPO is a target. Measure the gap between disruption and the most recent verified contiguous recovery point. Compare recovered sequence IDs with an independent ledger of acknowledged writes for each relevant partition. If 101 and 103 survive but 102 is missing, 103 cannot establish continuity. Investigate the hole and retain 101 as the last verified checkpoint for that sequence, assuming earlier records are intact.

Use the worst verified gap across required partitions and report unknown coverage separately. Record marker cadence, expiry and clock uncertainty. A missing ledger or uncertain cutoff cannot establish a pass. In section 15 the gap is seven minutes, two minutes beyond the five-minute target. This does not establish that every write during those seven minutes was lost.

---

# Part 81 — RTO

## 83. Measure

RTO is the maximum acceptable time to restore the agreed service. Measure from the beginning of service disruption through successful business validation, consistent with Chapter 75. Record fault injection, detection and declaration separately. Section 15 gives 24 minutes of disruption, including six minutes after Redis first responded. Use a range if the start time is uncertain.

---

# Part 82 — Regional Incident

## 84. Activate

Use Chapter 75:

``` text
disaster criteria
secondary readiness
traffic shift
application/data validation
rejoin
failback
```

---

# Part 83 — Regional Capacity

## 85. Validate

Secondary must handle failure-state workload.

---

# Part 84 — Write Fencing

## 86. Important

For a single-writer service, fence the old region's applications, workers and existing sessions before enabling a new writer. Verify the fence independently. DNS updates alone cannot establish it. Keep writes paused if ownership is uncertain. Never direct writes to a live Replica Of destination. For Active-Active, use the tested routing and convergence plan. Application connection failover is a separate responsibility (reference 6).

---

# Part 85 — Failback

## 87. Separate Change

Do not fail back automatically because primary region returns.

---

# Part 86 — Game Day

## 88. Purpose

A game day tests the system before an uncontrolled incident does.

---

# Part 87 — Game-Day Objectives

## 89. Define

Examples:

``` text
detect within 2 min
declare within 5 min
recover within RTO
meet RPO
validate runbook
```

Use approved service objectives.

---

# Part 88 — Scope

## 90. Define

``` text
environment
services
Redis databases
fault
duration
participants
```

---

# Part 89 — Blast Radius

## 91. Limit

Start with:

``` text
nonproduction
single component
single application
```

before larger exercises.

---

# Part 90 — Preconditions

## 92. Require

Use an isolated environment with synthetic data for these exercises. Confirm the exact cluster, database, namespaces and allowed dependencies. Assign an injection owner, an independent safety observer and a recovery owner. Rehearse the stop mechanism and verify it works without the affected component. Require a healthy baseline, accessible recovery source, telemetry, time limit and a tested return path. Use a tabletop if any prerequisite is missing.

---

# Part 91 — Abort Conditions

## 93. Define Before Injection

Any participant may call a safety stop. End injection immediately if traffic escapes scope, real customers are affected, data integrity is uncertain, monitoring fails, another incident starts or the recovery path becomes unavailable. Set service-specific numeric limits before starting. An example isolated drill stops at five minutes or after two consecutive 30-second windows above 2% failed requests, whichever comes first. Immediate safety triggers take precedence.

Confirm the fault has ended, record the last safe state, notify incident command and validate recovery. Escalate genuine impact under the real incident process. Mark the exercise aborted and preserve partial evidence. Restart only under a fresh readiness decision.

---

# Part 92 — Fault Injection

## 94. Rule

Use controlled, reversible, approved methods.

Do not improvise destructive production faults.

---

# Part 93 — Observer

## 95. Role

An observer records:

``` text
detection
decision
confusion
manual steps
tool gaps
```

without driving the incident.

---

# Part 94 — Game-Day Timeline

## 96. Record

``` text
fault injected
alert fired
engineer acknowledged
incident declared
root cause hypothesis
mitigation
recovery
validation
```

---

# Part 95 — Game-Day Metrics

## 97. Measure

For one exercise report detection delay, declaration delay and time to effective mitigation from first business impact. Record acknowledgment delay separately from alert time. Mean time to detect (MTTD) requires a defined population of incidents. Label missed alerts explicitly so they do not disappear from a mean.

The section 15 drill yields 90 seconds to detect, 240 seconds to declare, 540 seconds to mitigation and 1,440 seconds to validated service. Compare each measured interval with its own objective. Include failed requests, retries and any uncertainty about recovered data.

---

# Part 96 — Scenario 1: Latency Spike

## 98. Inject

Use a synthetic latency trace or a capped workload on a dedicated test system. Compare high application P99 with stable Redis execution, increasing client pool wait and a healthy control. Form a pool-contention hypothesis. Check whether reducing noncritical concurrency lowers both wait and end-to-end latency at comparable demand. Keep other changes fixed and record competing explanations.

---

# Part 97 — Scenario 2: Hot Key

## 99. Inject

Generate skewed access.

Expected:

``` text
identify hot shard/key
distinguish placement vs workload
mitigate
```

---

# Part 98 — Scenario 3: Memory Pressure

## 100. Inject

Use bounded synthetic growth in disposable environment.

Expected:

``` text
memory alert
logical/RSS/container separation
capacity response
```

Never force shared production OOM.

---

# Part 99 — Scenario 4: Network Failure

## 101. Inject

In nonproduction, block or impair one approved path.

Expected:

``` text
DNS/TCP/TLS isolation
network ownership engagement
recovery validation
```

---

# Part 100 — Scenario 5: Credential Failure

## 102. Inject

Use stale synthetic credential.

Expected:

``` text
auth failure detected
secret version identified
safe recovery
```

---

# Part 101 — Scenario 6: Kubernetes Node Failure

## 103. Inject

Start with a tabletop mapping one worker to Redis pods and replica placements. A voluntary eviction and an involuntary node outage exercise different safeguards. A PodDisruptionBudget constrains eviction requests and cannot prevent node loss. In an approved disposable test, record actual failover, storage eligibility, remaining capacity, client errors and time to restored redundancy. Do not infer node-loss tolerance from a successful drain.

---

# Part 102 — Scenario 7: Storage Failure

## 104. Tabletop/Test

Model unavailable/misconfigured storage path.

Expected:

``` text
PVC/PV/CSI diagnosis
Redis impact assessment
recovery
```

---

# Part 103 — Scenario 8: Backup Restore

## 105. Exercise

Keep the source intact. Restore a verified synthetic backup into the isolated target described in section 81. Compare recovered records with the independent ledger and check service behavior. Report restore duration separately from end-to-end recovery time. If only the import was timed, mark full RTO unverified.

---

# Part 104 — Scenario 9: Regional Failover

## 106. Exercise

Tabletop the decision to reroute with an uncertain checkpoint or incomplete write fence. The expected single-writer decision is to hold writes and escalate. Record estimated durations as assumptions. Only a separately approved, timed exercise with application and data evidence can demonstrate regional recovery objectives.

---

# Part 105 — Scenario 10: Multi-Fault

## 107. Advanced

Only after single-fault maturity.

Example:

``` text
node failure
+
client retry storm
```

Goal is to test cascading failure recognition.

---

# Part 106 — Hidden Dependency

## 108. Game-Day Value

Exercises often discover:

``` text
stale DNS
missing credential
wrong owner
inaccessible dashboard
outdated runbook
```

These are valuable findings.

---

# Part 107 — Runbook Quality

## 109. Measure

A good runbook should be usable by a qualified engineer who did not
write it.

---

# Part 108 — Manual Step Count

## 110. Track

Too many manual steps increase:

``` text
time
error
variance
```

Identify safe automation candidates.

---

# Part 109 — Automation Candidate

## 111. Examples

``` text
evidence collection
health snapshot
dependency checks
RPO marker
validation
```

---

# Part 110 — Dangerous Automation

## 112. Avoid Blindly Automating

``` text
mass restart
failover
credential revocation
data deletion
```

without strong safeguards.

---

# Part 111 — Incident Communication

## 113. Update Format

Example internal update for the synthetic drill

> 10:24 UTC — Exercise update. The test workflow is available again after 24 minutes. Redis began responding at 10:18. The last verified checkpoint precedes the interruption by seven minutes, exceeding our five-minute target. The data lead is reconciling acknowledged writes. The affected record count is unknown. We will update the incident channel by 10:40 UTC.

---

# Part 112 — Avoid Speculation

## 114. Communicate

Distinguish:

``` text
confirmed
suspected
unknown
```

---

# Part 113 — Blameless Language

## 115. Focus

Describe:

``` text
system conditions
controls
decisions
gaps
```

rather than personal blame.

---

# Part 114 — Root Cause

## 116. Standard

Root cause should explain why the incident occurred, not merely restate
the symptom.

---

# Part 115 — Contributing Factors

## 117. Examples

``` text
missing alert
insufficient headroom
retry amplification
stale runbook
manual dependency
```

---

# Part 116 — Detection Gap

## 118. Ask

Why was the issue not detected earlier?

---

# Part 117 — Prevention Gap

## 119. Ask

What control could prevent recurrence?

---

# Part 118 — Recovery Gap

## 120. Ask

What slowed or complicated recovery?

---

# Part 119 — Corrective Actions

## 121. Must Have

``` text
owner
priority
due date
validation
```

---

# Part 120 — Avoid Weak Actions

## 122. Weak

Replace “monitor more” with a verifiable action. For example, the backup owner will add a checkpoint-age alert before the next drill, exercise the notification path with a synthetic stale checkpoint and attach the resulting event and acknowledgment times to the incident record. Assign a specific due date and a reviewer.

---

# Part 121 — Corrective Action Types

## 123. Examples

``` text
code
capacity
alert
automation
runbook
architecture
training
test
```

---

# Part 122 — Retest

## 124. Critical

A corrective action is not fully proven until validated.

Repeat the scenario when appropriate.

---

# Part 123 — Resilience Dimensions

## 125. Score Separately

``` text
detection
diagnosis
containment
recovery
data protection
capacity
automation
runbooks
communications
```

---

# Part 124 — Avoid Single Percentage

## 126. Reason

A high average can hide a critical zero in data recovery or security.

---

# Part 125 — Maturity Levels

## 127. Example

``` text
0 - absent
1 - documented
2 - tested
3 - automated/observed
4 - repeatedly demonstrated
```

Adapt to organizational standard.

---

# Part 126 — Resilience Scorecard

## 128. Template

Example scorecard for section 15. Keep evidence maturity and the outcome of the test in separate columns. A tested control can fail.

| Dimension | Evidence | Result | Follow-up owner |
| --- | --- | --- | --- |
| Detection | 90 s against 120 s | PASS | On-call lead |
| Declaration | 240 s against 300 s | PASS | Incident commander |
| Service recovery | 1,440 s against 1,800 s | PASS | Application lead |
| Recovery point | 420 s against 300 s | FAIL | Data lead |
| Regional capacity | No load exercise | UNKNOWN | Capacity owner |

The following Python exercise evaluates the four time objectives only. Supply elapsed seconds from first impact and a separately verified recovery gap. Use None for missing evidence. Use the same units for every input. Targets are specific to the example. An aborted drill cannot pass.

```python
def score_drill(detect, declare, restore, gap, *, aborted=False):
    values = (detect, declare, restore, gap)
    if type(aborted) is not bool or any(
        x is not None and (type(x) is not int or x < 0) for x in values
    ):
        raise ValueError("Expected nonnegative integer seconds or None")
    limits = (120, 300, 1800, 300)
    labels = ("detection", "declaration", "recovery", "point")
    checks = {}
    for name, value, limit in zip(labels, values, limits):
        if value is None:
            checks[name] = "UNKNOWN"
        else:
            checks[name] = "PASS" if value <= limit else "FAIL"
    if aborted:
        outcome = "ABORTED"
    elif "FAIL" in checks.values():
        outcome = "FAIL"
    elif "UNKNOWN" in checks.values():
        outcome = "INCOMPLETE"
    else:
        outcome = "PASS"
    return outcome, checks

print(score_drill(90, 240, 1440, 420)[0])  # FAIL
```

Validate source timestamps and coverage before calling the function. A timing pass cannot certify data integrity, regional capacity, security or production readiness. Preserve the individual checks even when the overall result is blocked.

---

# Part 127 — Incident Evidence Bundle

## 129. Preserve

``` text
timeline
alerts
dashboards
logs
events
topology
changes
commands/actions
recovery validation
RPO/RTO
```

---

# Part 128 — Evidence Redaction

## 130. Security

Remove:

``` text
passwords
tokens
private keys
sensitive customer data
```

before sharing.

---

# Part 129 — Incident Template

## 131. Record

``` text
Incident:
Severity:
Start:
Detected:
Declared:
Impact:
Scope:
Redis databases:
Applications:
Recent changes:
Mitigation:
Recovery:
Validated:
RPO:
RTO:
```

---

# Part 130 — Timeline Template

## 132. Record

``` text
Time | Observation | Action | Owner | Result
```

---

# Part 131 — Hypothesis Template

## 133. Record

``` text
Hypothesis:
Evidence for:
Evidence against:
Test:
Result:
Decision:
```

---

# Part 132 — Game-Day Plan Template

## 134. Record

``` text
Scenario:
Objective:
Environment:
Blast radius:
Participants:
Fault:
Start criteria:
Abort conditions:
Expected alerts:
Expected runbook:
RPO target:
RTO target:
```

---

# Part 133 — Game-Day Result Template

## 135. Record

``` text
Detection time:
Declaration time:
Mitigation time:
Recovery time:
Measured RPO:
Measured RTO:
Unexpected behavior:
Runbook gaps:
Monitoring gaps:
Corrective actions:
Result:
```

---

# Part 134 — Post-Incident Template

## 136. Record

``` text
Summary:
Impact:
Timeline:
Root cause:
Contributing factors:
Detection:
Response:
Recovery:
What worked:
What did not:
Corrective actions:
Validation plan:
```

---

# Part 135 — Troubleshooting Matrix

## 137. Common Symptoms

| Symptom | First investigation |
| --- | --- |
| app slow, Redis execution normal | network/client/payload |
| P99 high + shard CPU high | hot key/command |
| memory high + dataset stable | fragmentation/overhead |
| authentication errors after deploy | credential/secret rollout |
| TLS failures | cert/trust/hostname |
| one zone affected | network/node/storage/placement |
| pod Pending | scheduler/resources/PVC |
| persistence latency | storage/background activity |
| failover causes more errors | reconnect/retry/capacity |
| restore misses RTO | restore throughput/dependencies |

---

# Part 136 — Runbook 1: Redis Latency Incident

## 138. Procedure

1. confirm application P95/P99.
2. compare Redis execution.
3. inspect command mix/SLOWLOG.
4. inspect hot keys/shards.
5. inspect CPU/network/payload.
6. inspect recent changes.
7. mitigate bottleneck.
8. validate business SLO.

---

# Part 137 — Runbook 2: Redis Memory Incident

## 139. Procedure

1. capture logical/RSS/container/node memory.
2. inspect growth/TTL.
3. inspect big keys.
4. inspect fragmentation.
5. inspect evictions.
6. stabilize capacity.
7. remediate root cause.
8. validate headroom.

---

# Part 138 — Runbook 3: Redis Connectivity Incident

## 140. Procedure

1. test DNS.
2. test TCP.
3. test TLS.
4. test authentication.
5. test PING if authorized.
6. test representative command.
7. inspect network/LB/proxy.
8. validate application.

---

# Part 139 — Runbook 4: Node / Shard Failure

## 141. Procedure

1. identify failed node/shards.
2. confirm failover/replicas.
3. inspect remaining capacity.
4. inspect application SLO.
5. monitor recovery/data movement.
6. restore/replace node.
7. validate placement.
8. validate N-1 headroom.

---

# Part 140 — Runbook 5: Kubernetes Redis Incident

## 142. Procedure

1. inspect CR status/conditions.
2. inspect Operator.
3. inspect pods/events.
4. inspect nodes.
5. inspect PVC/storage.
6. inspect Service/DNS/network.
7. correct owning layer.
8. validate Redis/application.

---

# Part 141 — Runbook 6: Credential / TLS Incident

## 143. Procedure

1. Distinguish TLS, authentication and authorization failures.
2. Identify impacted cohorts and capture sanitized evidence.
3. Separate a routine rollout issue from suspected compromise.
4. Follow the appropriate Chapter 77 containment or rotation workflow.
5. Validate fresh connections, intended permissions and client recovery.
6. Confirm the incident owner has reviewed residual session risk.

---

# Part 142 — Runbook 7: Data Recovery Incident

## 144. Procedure

1. Halt destructive automation and preserve the source and independent write ledger.
2. Establish the required recovery point and obtain the data owner's review.
3. Follow the isolated restore and validation procedure in section 81.
4. Measure the recovery gap, escalate uncertainty and reconcile divergent records.
5. Verify authority before any cutover. Confirm application correctness and record elapsed time.
6. Preserve evidence and track redundancy restoration separately.

---

# Part 143 — Runbook 8: Regional Incident

## 145. Procedure

1. confirm disaster criteria.
2. validate secondary readiness/capacity.
3. fence unsafe writes where required.
4. shift traffic using approved mechanism.
5. validate Redis/data/application.
6. measure RPO/RTO.
7. recover/rejoin failed region.
8. execute staged failback separately.

---

# Part 144 — Project Phase 1: Readiness

## 146. Deliverables

Before game day:

``` text
architecture
owners
SLO
RPO/RTO
dashboards
alerts
runbooks
backup/recovery
abort plan
```

---

# Part 145 — Project Phase 2: Baseline

## 147. Capture

``` text
application latency/errors
Redis health
CPU/memory/network
topology
Kubernetes health
backup/replication
```

---

# Part 146 — Project Phase 3: Fault Injection

## 148. Execute

Run one approved scenario with a known stop time. For an approved blind exercise, the safety observer and injection owner must still know the fault, scope and recovery method. Label exercise communications and protect real escalation channels. Stop if a genuine incident occurs.

---

# Part 147 — Project Phase 4: Response

## 149. Observe

``` text
alert
acknowledgment
triage
incident declaration
roles
hypotheses
actions
```

---

# Part 148 — Project Phase 5: Recovery

## 150. Validate

``` text
Redis
application
data
capacity
```

---

# Part 149 — Project Phase 6: Measurement

## 151. Calculate

Calculate the event-level intervals from section 97. Run section 128 with the original example, then with a 300-second recovery gap, a missing gap and an abort. Expect FAIL, PASS, INCOMPLETE and ABORTED respectively. Explain why the second result still leaves regional capacity unverified.

---

# Part 150 — Project Phase 7: Review

## 152. Identify

``` text
what worked
what failed
surprises
manual friction
tool gaps
runbook gaps
```

---

# Part 151 — Project Phase 8: Remediation

## 153. Assign

Every important gap:

``` text
owner
priority
due
validation
```

---

# Part 152 — Project Phase 9: Retest

## 154. Required

Repeat failed acceptance criteria after remediation.

---

# Part 153 — Production Acceptance

## 155. Incident Management

-   [ ] severity model understood.
-   [ ] IC/technical/scribe/comms roles defined.
-   [ ] incident channel/bridge process defined.
-   [ ] consistent timestamps used.
-   [ ] timeline template available.
-   [ ] communication template available.

## 156. Detection / Diagnosis

-   [ ] application alerts tested.
-   [ ] Redis alerts tested.
-   [ ] Kubernetes alerts tested where applicable.
-   [ ] healthy-control comparison available.
-   [ ] end-to-end path documented.
-   [ ] evidence capture procedure available.
-   [ ] recent-change correlation available.
-   [ ] layered DNS/TCP/TLS/auth/Redis testing practiced.

## 157. Recovery

-   [ ] latency runbook tested.
-   [ ] memory runbook tested.
-   [ ] connectivity runbook tested.
-   [ ] node/shard runbook tested.
-   [ ] Kubernetes runbook tested where applicable.
-   [ ] credential/TLS runbook tested.
-   [ ] data recovery runbook tested.
-   [ ] regional runbook tested/tabletopped.
-   [ ] application validation defined.
-   [ ] data validation defined.

## 158. Resilience

-   [ ] backup restore demonstrated.
-   [ ] RPO measured.
-   [ ] RTO measured.
-   [ ] failure-state capacity reviewed.
-   [ ] abort conditions defined.
-   [ ] ten game-day scenarios completed/tabletopped as appropriate.
-   [ ] resilience scorecard completed.
-   [ ] corrective actions assigned.
-   [ ] failed criteria retested.
-   [ ] production game-day acceptance approved.

---

# 159. Knowledge Validation

1.  What makes a Redis platform resilient?
2.  What are the main phases of an incident lifecycle?
3.  Why should user impact be established first?
4.  What is the Incident Commander's role?
5.  Why should the IC not perform all troubleshooting?
6.  Why is a consistent timestamp standard important?
7.  What evidence should be captured before restart?
8.  Why can restart hide root cause?
9.  Why is a healthy control useful?
10. What layers belong in the application-to-Redis path?
11. Why should DNS, TCP, TLS, auth, PING, and business tests be
    separated?
12. Why does successful PING not prove the application is healthy?
13. How do hot keys create shard skew?
14. What is retry amplification?
15. What memory layers should be distinguished during an incident?
16. Why can packet loss increase tail latency?
17. Why should storage metrics be checked during persistence/recovery
    incidents?
18. Why must node failure analysis include remaining capacity?
19. Why can Operator failure differ from Redis data-plane failure?
20. Why should recovery actions be changed one at a time?
21. Why should a recovery action have stop conditions?
22. How can a cold cache damage a source system?
23. Why must recovery include application and data validation?
24. What evidence demonstrates that the recovery point meets the RPO?
25. How do you measure elapsed recovery time against the RTO?
26. What is the purpose of a game day?
27. Why must abort conditions be defined before fault injection?
28. Why should post-incident analysis be blameless?
29. Why must corrective actions have owners and validation?
30. What must pass before incident/recovery resilience is
    production-ready?

---

# 160. Hands-On Acceptance Checklist

-   [ ] Defined incident roles.
-   [ ] Defined severity/escalation.
-   [ ] Built incident timeline template.
-   [ ] Built evidence-capture checklist.
-   [ ] Documented end-to-end Redis path.
-   [ ] Practiced DNS/TCP/TLS/auth/PING isolation.
-   [ ] Practiced latency investigation.
-   [ ] Practiced memory investigation.
-   [ ] Practiced network investigation.
-   [ ] Practiced storage investigation.
-   [ ] Practiced node/shard investigation.
-   [ ] Practiced credential/TLS investigation.
-   [ ] Practiced Kubernetes investigation.
-   [ ] Completed backup restore.
-   [ ] Measured RPO.
-   [ ] Measured RTO.
-   [ ] Defined regional incident procedure.
-   [ ] Defined game-day objectives.
-   [ ] Defined blast radius.
-   [ ] Defined abort conditions.
-   [ ] Completed latency scenario.
-   [ ] Completed hot-key scenario.
-   [ ] Completed memory scenario.
-   [ ] Completed network scenario.
-   [ ] Completed credential scenario.
-   [ ] Completed Kubernetes node scenario.
-   [ ] Completed storage scenario.
-   [ ] Completed restore scenario.
-   [ ] Completed regional scenario/tabletop.
-   [ ] Completed multi-fault scenario/tabletop.
-   [ ] Completed eight runbooks.
-   [ ] Completed resilience scorecard.
-   [ ] Assigned corrective actions.
-   [ ] Retested failed criteria.
-   [ ] Completed production acceptance.

---

# 161. Cleanup

End injection and test traffic first. Have each owner verify removal of test-only controls, credentials and resources. Check write authority and data synchronization before changing traffic weights. Retain the approved serving region until failback is safe. Remove only synthetic records identified by the run ledger or allow their TTLs to expire. Verify normal service, topology, replication, Kubernetes health and monitoring. Keep sanitized evidence and unresolved findings.

---

# 162. Key Takeaways

1.  Resilience is the ability to detect, understand, contain, recover,
    validate, and learn from failure.
2.  Incident response should begin with user impact, scope, severity,
    and clear ownership.
3.  Incident command separates coordination from deep technical
    troubleshooting.
4.  A timestamped timeline is essential for understanding detection,
    decisions, mitigation, RPO, and RTO.
5.  Evidence should be captured before restart or other destructive
    actions whenever feasible.
6.  A healthy control is one of the fastest ways to isolate a failing
    layer.
7.  Redis incidents should be traced across client, DNS, TCP/TLS,
    network, proxy, shard, persistence, and infrastructure.
8.  Successful PING proves only a limited path; recovery requires
    representative application validation.
9.  Tail latency requires separating client/network delay from Redis
    command execution.
10. Hot keys, big keys, retry storms, connection storms, and TTL waves
    can produce very different failure signatures.
11. Memory incidents require separating logical Redis memory,
    allocator/RSS, container memory, and node pressure.
12. Network loss and bandwidth saturation can produce poor application
    latency even when Redis execution is healthy.
13. Persistence, backup, recovery, and shard movement require storage
    and infrastructure analysis.
14. Node/shard failures must be evaluated against remaining capacity and
    recovery load.
15. Kubernetes incidents require CR, Operator, pod, node, storage,
    Service, DNS, and network correlation.
16. Recovery should prioritize user impact, data safety, and stability
    rather than arbitrary action speed.
17. One change at a time preserves causality and makes rollback safer.
18. Recovery is incomplete until Redis, application, data, and capacity
    are validated.
19. Compare observed recovery gaps and business restoration times with approved RPO and RTO targets.
20. Regional recovery requires secondary readiness, capacity, traffic
    control, data validation, rejoin, and separate failback.
21. Game days should use controlled faults, limited blast radius,
    explicit objectives, and predefined abort conditions.
22. Good game days reveal hidden dependencies, stale runbooks, ownership
    gaps, and manual friction.
23. Blameless post-incident analysis focuses on system conditions and
    controls rather than individual blame.
24. Corrective actions require owners, due dates, and validation through
    retesting.
25. Production resilience acceptance requires tested detection,
    diagnosis, recovery, data protection, capacity, communications,
    runbooks, RPO/RTO, corrective actions, and repeated demonstration.

---

# 163. References

Validate Redis Enterprise incident, monitoring, recovery, failover,
backup, security, Active-Active, Kubernetes, and operational procedures
against the exact deployed versions and current official documentation.

1. [Redis SLOWLOG GET](https://redis.io/docs/latest/commands/slowlog-get/)
2. [Redis INFO](https://redis.io/docs/latest/commands/info/)
3. [Redis PING](https://redis.io/docs/latest/commands/ping/)
4. [Redis Software database import](https://redis.io/docs/latest/operate/rs/databases/import-export/import-data/)
5. [Redis Software Replica Of](https://redis.io/docs/latest/operate/rs/databases/import-export/replica-of/)
6. [Active-Active disaster recovery strategies](https://redis.io/docs/latest/operate/rs/databases/active-active/disaster-recovery/)
7. [Redis Software password rotation](https://redis.io/docs/latest/operate/rs/security/access-control/manage-passwords/rotate-passwords/)
8. [Redis Enterprise Kubernetes architecture](https://redis.io/docs/latest/operate/kubernetes/architecture/)
9. [Redis Software resource metrics](https://redis.io/docs/latest/operate/rs/references/metrics/resource-usage/)
10. [Kubernetes disruptions](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)
11. [Kubernetes pod lifecycle](https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/)
12. [Google SRE incident management](https://sre.google/sre-book/managing-incidents/)
13. [Google SRE blameless postmortems](https://sre.google/sre-book/postmortem-culture/)

---

[Previous chapter — Kubernetes production operations](78-redis-enterprise-kubernetes-production-operations-project.md)

# Next Chapter

[Chapter 80 — Redis Enterprise Final Production Readiness & Acceptance Project](80-redis-enterprise-final-production-readiness-acceptance-project.md)

Chapter 80 is the final tutorial. It will consolidate architecture, data
modeling, client behavior, performance, capacity, memory, persistence,
backup/recovery, HA, Active-Active, Kubernetes, security, observability,
incident response, FinOps, governance, DR, runbooks, failure testing,
operational evidence, and a final go/no-go production acceptance
scorecard.
