# Chapter 49 — Redis Enterprise Incident Management, RCA & Corrective Action Engineering

[← Previous · 48](48-redis-enterprise-production-readiness-operational-acceptance-go-live-engineering.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 50 →](50-redis-enterprise-sre-runbooks-day2-production-operations-handbook.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 8 — Production Operations\
**Level:** Advanced → Production Incident & Reliability Engineering\
**Audience:** SREs, DBREs, Platform Engineers, Redis Administrators,
Application Owners, Incident Commanders, Reliability Leaders\
**Lab type:** Incident classification, command roles, evidence
preservation, timeline construction, symptom-first triage, mitigation
decision-making, communications, recovery validation, vendor escalation,
blameless RCA, contributing-factor analysis, corrective/preventive
action design, recurrence testing, incident simulation, runbooks, and
production acceptance

------------------------------------------------------------------------

# 1. Objective

A production Redis incident requires coordinated technical work and timely decisions about customer impact.

A complete incident process must answer:

```text
What is the customer impact?
Who is coordinating?
What changed?
What evidence do we have?
How do we stabilize safely?
How do we know recovery is complete?
Why did the controls fail?
How do we prevent recurrence?
```

Start coordination and impact assessment together. While one responder stabilizes service, another can preserve short-lived evidence. After recovery, use root cause analysis (RCA) to explain the failure mechanism, assign corrective actions and test them under comparable conditions.

By the end of this chapter, you should be able to:

-   classify Redis incidents consistently;
-   establish incident command roles;
-   preserve evidence before it disappears;
-   build a reliable incident timeline;
-   distinguish symptoms from causes;
-   correlate application, Redis, and infrastructure signals;
-   choose safe mitigations;
-   control changes during an incident;
-   validate complete recovery;
-   prepare a useful vendor escalation;
-   write a blameless RCA;
-   identify contributing factors;
-   design measurable corrective actions;
-   assign ownership and due dates;
-   test recurrence prevention;
-   conduct Redis incident drills.

------------------------------------------------------------------------

# 2. Core Production Principle

During an incident, priorities are:

```text
protect users
stabilize service
preserve evidence
diagnose
recover
prevent recurrence
```

------------------------------------------------------------------------

# Part 1 --- Incident Definition

## 3. What Is an Incident?

Examples include:

```text
elevated Redis latency
timeouts
connection failures
data unavailability
failover failure
memory exhaustion
unexpected eviction
replication degradation
backup/restore failure
security incident
regional impairment
```

Not every alert is an incident.

------------------------------------------------------------------------

# Part 2 --- Impact First

## 4. Start With Users

Before diving into Redis internals, determine:

```text
which users?
which applications?
which operations?
what percentage?
since when?
```

Use the affected operation as the unit of impact. Count distinct logical requests, including those that timed out, and report retries separately. State the denominator, time window and affected cohort. If only a sample is available, label the estimate. Requests, sessions and unique users are different measures.

------------------------------------------------------------------------

# Part 3 --- Severity

## 5. Classification

Use the organization's incident-severity framework.

Typical factors:

```text
customer impact
scope
duration
data risk
availability
security
business criticality
```

Do not invent a Redis-specific severity system if one already exists.

Escalate suspected data exposure, integrity loss or unauthorized access through the security response process immediately. Use a restricted channel and preserve original evidence under the applicable handling policy. The absence of observed application errors does not rule out data risk.

------------------------------------------------------------------------

# Part 4 --- Incident Commander

## 6. Role

The incident commander coordinates:

```text
priorities
owners
decisions
communications
escalation
```

The IC does not need to be the deepest Redis expert.

For a shift handoff, name the incoming incident commander (IC), summarize impact and open risks, identify the active change operator and next update time, then obtain explicit acknowledgement. Record the transfer in the incident log.

------------------------------------------------------------------------

# Part 5 --- Technical Lead

## 7. Role

The Redis/platform technical lead drives:

```text
technical investigation
hypotheses
evidence
mitigation options
recovery validation
```

------------------------------------------------------------------------

# Part 6 --- Scribe

## 8. Role

The scribe records:

```text
timestamps
observations
commands/actions
decisions
owners
results
```

This becomes critical RCA evidence.

------------------------------------------------------------------------

# Part 7 --- Communications Lead

## 9. Role

For larger incidents, separate stakeholder/customer communication from
deep technical troubleshooting.

------------------------------------------------------------------------

# Part 8 --- Single Coordination Channel

## 10. Reduce Fragmentation

Use an approved incident channel/bridge.

Avoid splitting key decisions across:

```text
private chat
multiple calls
untracked DMs
```

------------------------------------------------------------------------

# Part 9 --- Initial Incident Statement

## 11. Template

```text
Start time:
Affected service:
Environment:
User impact:
Known symptoms:
Current severity:
Incident commander:
Technical lead:
Next update:
```

------------------------------------------------------------------------

# Part 10 --- First Five Minutes

## 12. Questions

Answer:

```text
Is Redis actually implicated?
Is impact ongoing?
Is it one app or many?
Is it one database or many?
Is it one node/shard or cluster-wide?
Was there a recent change?
```

**First five minutes, illustrative sequence**

| Elapsed | Owner | Output |
|---|---|---|
| 0–1 min | First responder | Confirm alert scope against application outcomes. Start the incident record and escalate urgent safety risks. |
| 1–2 min | IC | Declare provisional severity, assign roles and establish one change coordinator. |
| 2–4 min | Technical lead and scribe | Compare affected and unaffected traffic, capture short-lived evidence and identify a reversible mitigation. |
| By 5 min | Communications lead | Send confirmed impact, current actions and a specific next update time through the approved channel. |

Adapt timing to the incident policy. Evidence capture must never delay urgent protective action.

------------------------------------------------------------------------

# Part 11 --- Symptom vs. Cause

## 13. Discipline

Example:

```text
symptom:
application Redis timeout

possible causes:
Redis CPU
hot shard
network
DNS
TLS
connection pool
storage/persistence
client retry storm
```

Do not turn the first symptom into the RCA.

------------------------------------------------------------------------

# Part 12 --- Scope

## 14. Narrow

Determine:

```text
environment
region
database
application
tenant
command
keyspace
node
shard
```

Scope reduction accelerates diagnosis.

------------------------------------------------------------------------

# Part 13 --- Known Change

## 15. Correlate

Check:

```text
application deployment
Redis change
infrastructure change
network change
certificate rotation
secret rotation
batch/data sync
maintenance
```

Correlation is evidence, not proof of causation.

------------------------------------------------------------------------

# Part 14 --- Timeline

## 16. Build Early

Use:

```text
T-30m
T-15m
T0
T+5m
T+10m
...
```

Record both observations and actions.

------------------------------------------------------------------------

# Part 15 --- Clock Consistency

## 17. Important

Normalize timestamps to one timezone.

Verify system clocks where timestamp discrepancies exist.

Record UTC event time, observation time and source separately. Retain the original timestamp and offset for conversion checks. Mark estimated onset and unresolved clock differences. A dashboard scrape can lag a client trace by an entire collection interval.

------------------------------------------------------------------------

# Part 16 --- Evidence Preservation

## 18. Capture Before Change

Before restart/failover/scale when practical, capture:

```text
Redis metrics
application metrics
logs
Redis topology
node/shard state
connections
memory
CPU
replication
persistence
infrastructure metrics
recent changes
```

------------------------------------------------------------------------

# Part 17 --- Volatile Evidence

## 19. Examples

Evidence can disappear after:

```text
restart
failover
pod replacement
autoscaling
log rotation
metric retention
```

Capture quickly.

------------------------------------------------------------------------

# Part 18 --- Do Not Collect Secrets

## 20. Hygiene

Evidence packages must not include:

```text
passwords
tokens
private keys
sensitive connection strings
```

Redact appropriately.

Key names, command arguments, client addresses, screenshots and slow logs can expose customer information. Keep required originals in restricted storage and share reviewed, redacted extracts. Record the collection window, source, access owner and retention deadline.

------------------------------------------------------------------------

# Part 19 --- Application Evidence

## 21. Collect

```text
request rate
P50/P95/P99
error rate
Redis timeout rate
pool wait
connection errors
retry rate
fallback/source latency
```

Break client latency into pool wait, connection setup, request execution and retries using traces from the same operation. A timeout during pool acquisition may occur before Redis receives a command. Compare end-to-end p99 with the successful-request count and timeouts. Do not subtract independently calculated percentiles to estimate network delay.

------------------------------------------------------------------------

# Part 20 --- Redis Evidence

## 22. Collect

As appropriate:

```text
ops/sec
latency
CPU
memory
connections
evictions
expirations
replication
persistence
node/shard distribution
```

Map the database UID to its endpoints, primary and replica shards, Redis nodes and failure domains at the incident time. Compare the busiest shard to its peers. Record metric units and whether CPU is measured per core or across a host. For cumulative counters, use interval deltas and handle resets after restart or promotion.

------------------------------------------------------------------------

# Part 21 --- Infrastructure Evidence

## 23. Collect

```text
host/VM CPU
memory
network
packet loss/errors
disk latency
IOPS
throughput
node health
Kubernetes events where applicable
```

------------------------------------------------------------------------

# Part 22 --- Safe Redis Inspection

## 24. Principle

Start with existing dashboards and sampled traces. For self-managed Redis Software, use an authorized shell on a verified cluster node. Confirm the environment, cluster identity and database UID against the incident record first. Use the installed release’s CLI guidance and collect a single snapshot. For managed services use the supported console or provider evidence.

```bash
rladmin status databases
rladmin status endpoints
```

Match the database ID and status to the intended service. Check endpoint placement and health against client failures. These commands can show other databases. Retain only the authorized, redacted rows in the shared record. A healthy endpoint cannot establish that a client acquired a pool slot or completed TLS.

**Keyspace inspection.** Avoid a full keyspace walk during initial response. A narrow SCAN MATCH pattern filters results but can still require a complete traversal. COUNT is a work hint, empty pages may precede completion and keys may repeat. A changing keyspace is not a consistent snapshot. If investigation requires a scan, use a separately approved scope, time and load budget, and confirm coverage for the deployed proxy and sharding mode.

Where supported and approved, review a bounded slow-log sample in restricted storage. Slow-log execution time excludes client network I/O. An empty sample cannot rule out client delays, a threshold set too high or older entries having rolled off.

------------------------------------------------------------------------

# Part 23 --- Evidence Window

## 25. Compare

Collect:

```text
before incident
incident
after recovery
```

This helps distinguish abnormal behavior from baseline.

------------------------------------------------------------------------

# Part 24 --- Hypothesis Table

## 26. Use

Use one row for each plausible explanation. Include evidence that could overturn the leading explanation.

| Hypothesis | Supporting evidence | Contradictory evidence | Next low-risk check | Owner |
|---|---|---|---|---|
| Client pool starvation | Pool wait increased | Other clients with independent pools also slowed | Compare acquisition spans by client | Application lead |
| Shard saturation | One shard has elevated CPU | Affected requests may use other shards | Correlate sampled request routes with shard load | Redis lead |

These rows illustrate the reasoning process. Replace them with observations from the incident.

------------------------------------------------------------------------

# Part 25 --- Layered Diagnosis

## 27. Order

Consider:

```text
application/client
DNS/network
Redis database
Redis node/shard
Redis Enterprise platform
infrastructure
```

------------------------------------------------------------------------

# Part 26 --- Application Layer

## 28. Check

```text
deployment
connection pool
timeouts
retry
serialization
traffic spike
new command pattern
```

------------------------------------------------------------------------

# Part 27 --- Network Layer

## 29. Check

```text
DNS
TCP
TLS
routing
firewall
NetworkPolicy
load balancer/proxy
packet loss
```

------------------------------------------------------------------------

# Part 28 --- Redis Layer

## 30. Check

```text
latency
CPU
memory
connections
hot key
hot shard
command mix
evictions
```

------------------------------------------------------------------------

# Part 29 --- Reliability Layer

## 31. Check

```text
replication
failover
persistence
backup
Active-Active
```

------------------------------------------------------------------------

# Part 30 --- Infrastructure Layer

## 32. Check

```text
VM/node
Kubernetes
network
storage
cloud events
```

------------------------------------------------------------------------

# Part 31 --- Change One Thing

## 33. Incident Discipline

Where possible:

```text
one mitigation
observe result
record result
```

Concurrent changes can obscure attribution. When safety requires parallel work, assign operators, isolate the scopes and log each change independently.

------------------------------------------------------------------------

# Part 32 --- Reversible Mitigation

## 34. Prefer

Examples may include:

```text
reduce abnormal traffic
pause noncritical batch
rollback recent application change
temporarily reduce retry amplification
shift traffic through approved path
```

Choose based on evidence and architecture.

Before a batch pause, verify checkpoint and replay behavior, downstream commitments and available queue space. Before redirecting writes, identify the authoritative writer and reconcile uncertain outcomes. A timed-out increment may already have taken effect. Never replay non-idempotent operations blindly.

------------------------------------------------------------------------

# Part 33 --- Scaling During Incident

## 35. Not Automatic

Scaling may help true resource saturation.

It may not fix:

```text
hot key
bad query/command
network outage
retry storm
credential issue
```

------------------------------------------------------------------------

# Part 34 --- Restart During Incident

## 36. Caution

Restart can:

```text
erase evidence
cause failover
trigger reconnect storm
increase recovery work
```

Use only when justified.

------------------------------------------------------------------------

# Part 35 --- Flush Is Not a Fix

## 37. Never Generic

Exclude FLUSHDB and FLUSHALL from routine incident mitigation. They can destroy data and trigger a surge against an upstream system. Identify the memory consumer and confirm the workload’s recovery model before considering any data change.

------------------------------------------------------------------------

# Part 36 --- Delete Carefully

## 38. Data Risk

Do not delete keys or data to "free memory" without understanding:

```text
ownership
source of truth
rebuild
application semantics
```

------------------------------------------------------------------------

# Part 37 --- Incident Change Control

## 39. Track Every Change

Record:

```text
time
operator
change
reason
expected result
actual result
rollback
```

------------------------------------------------------------------------

# Part 38 --- Freeze Unrelated Changes

## 40. Reduce Variables

During major incidents, pause unrelated changes according to
organizational incident/change policy.

------------------------------------------------------------------------

# Part 39 --- Decision Log

## 41. Template

```text
Time:
Decision:
Evidence:
Options considered:
Risk:
Owner:
Outcome:
```

------------------------------------------------------------------------

# Part 40 --- Mitigation vs. Fix

## 42. Different

```text
mitigation:
reduces current impact

fix:
removes underlying cause
```

A successful mitigation does not close the RCA.

------------------------------------------------------------------------

# Part 41 --- Recovery

## 43. Not "Graph Looks Better"

Recovery means:

```text
user impact gone
error rate normal
latency normal
Redis healthy
redundancy restored
no hidden backlog
```

Record separate timestamps for the first reduction in impact, sustained customer recovery and restoration of operational safeguards. If clients recover while a replica is rebuilding, report service restored with degraded redundancy. Continue tracking exposure until placement, synchronization and the agreed recovery checks pass.

------------------------------------------------------------------------

# Part 42 --- Recovery Validation

## 44. Check

```text
application P99
application errors
Redis P99
CPU
memory
connections
replication
persistence
infrastructure
```

------------------------------------------------------------------------

# Part 43 --- Backlog

## 45. Hidden Recovery

After an incident, check for:

```text
application retry queue
stream backlog
source backlog
replication recovery
batch backlog
```

Service can look healthy while backlog grows.

For a queue with 12,000 pending items, 500 new arrivals per second and 700 successful completions per second, the net drain rate is 200 items/s. At stable rates the queue drains in 60 seconds. If arrivals equal or exceed completions there is no finite drain estimate. Check oldest-item age, retries, duplicates and failed deliveries before declaring completion.

------------------------------------------------------------------------

# Part 44 --- Stabilization Window

## 46. Observe

Do not close immediately after one successful request.

Observe long enough to cover representative traffic.

------------------------------------------------------------------------

# Part 45 --- Incident Resolution

## 47. Criteria

Document:

```text
impact ended
service stable
redundancy restored
temporary mitigations known
follow-up owner
RCA required?
```

------------------------------------------------------------------------

# Part 46 --- Communications

## 48. Technical Update

A useful update:

```text
impact
scope
what is known
what is being tested
mitigation
next update time
```

Avoid unsupported root-cause claims.

------------------------------------------------------------------------

# Part 47 --- Blameless Language

## 49. Focus

Prefer:

```text
the system allowed...
the control did not detect...
the process lacked...
the workload exceeded...
```

rather than individual blame.

------------------------------------------------------------------------

# Part 48 --- Confidence Language

## 50. Be Precise

Use:

```text
confirmed
strong evidence
suspected
not yet verified
```

Do not present hypotheses as facts.

------------------------------------------------------------------------

# Part 49 --- Vendor Escalation

## 51. When

Escalate when:

```text
product defect suspected
internal evidence insufficient
recovery blocked
unsupported behavior observed
vendor expertise required
```

------------------------------------------------------------------------

# Part 50 --- Vendor Package

## 52. Include

```text
Redis Enterprise version
topology
environment
timeline
symptoms
user impact
metrics
logs
recent changes
actions already taken
current state
specific question
```

A Redis Software support package can include cluster configuration and logs. Treat the entire archive as sensitive. Review collection overhead and access approval before generation. Use the approved secure transfer channel and record the case identifier and shared scope. Keep raw archives out of shared incident chats.

------------------------------------------------------------------------

# Part 51 --- Good Vendor Question

## 53. Specific

Instead of:

```text
Redis is slow. Why?
```

ask:

```text
During 14:05-14:22 UTC P99 increased from X to Y while shard CPU and replication behaved as shown. Can you confirm whether metric/event Z indicates condition A?
```

------------------------------------------------------------------------

# Part 52 --- RCA Purpose

## 54. Goal

The RCA should explain:

```text
what happened
why it happened
why safeguards did not prevent it
how recurrence will be reduced
```

------------------------------------------------------------------------

# Part 53 --- RCA Is Not Incident Transcript

## 55. Distinguish

The timeline supports the RCA.

The RCA should synthesize the causal chain.

------------------------------------------------------------------------

# Part 54 --- RCA Structure

## 56. Recommended

```text
summary
impact
timeline
detection
technical analysis
root cause
contributing factors
recovery
what went well
what did not
corrective actions
```

------------------------------------------------------------------------

# Part 55 --- Impact Section

## 57. Quantify

Where possible:

```text
duration
affected users/services
error rate
latency
data impact
business impact
```

------------------------------------------------------------------------

# Part 56 --- Detection Section

## 58. Ask

```text
How was incident detected?
Did monitoring detect it?
Did a customer detect it first?
Was alert actionable?
```

------------------------------------------------------------------------

# Part 57 --- Root Cause

## 59. Evidence-Based

A root cause should connect directly to the observed failure mechanism.

Avoid:

```text
high CPU
```

if high CPU was merely another symptom.

If the evidence cannot distinguish between hypotheses, record the cause as unresolved. State what is known, the competing mechanisms and the missing measurement. Assign the next investigation step. A safe mitigation may remain useful even when causality is uncertain.

------------------------------------------------------------------------

# Part 58 --- Contributing Factors

## 60. Examples

```text
insufficient headroom
retry amplification
missing alert
weak load test
hot-key skew
runbook gap
change timing
capacity forecast gap
```

------------------------------------------------------------------------

# Part 59 --- Trigger vs. Root Cause

## 61. Distinguish

In the exercise below, a scheduled batch is the trigger. The leading explanation is that traffic concentrated on one shard and retries increased demand. A per-shard admission limit might reduce exposure. Test that explanation by holding request volume constant and varying key distribution in isolation. Verify whether retry limits reduce amplification in a separate trial.

------------------------------------------------------------------------

# Part 60 --- Five Whys

## 62. Use Carefully

Five Whys can help explore controls, but do not force every incident
into exactly five levels.

Complex incidents may have multiple causal branches.

------------------------------------------------------------------------

# Part 61 --- Causal Chain

## 63. Example

```text
new workload
   |
hot shard
   |
per-shard CPU saturation
   |
P99 increase
   |
client timeouts
   |
aggressive retries
   |
additional load
```

Each link should have evidence.

------------------------------------------------------------------------

# Part 62 --- Control Failure

## 64. Ask

Why did:

```text
capacity planning
testing
monitoring
alerting
change review
runbook
```

not prevent or reduce the incident?

------------------------------------------------------------------------

# Part 63 --- What Went Well

## 65. Capture

Examples:

```text
alert detected quickly
failover worked
runbook reduced diagnosis time
application fallback protected users
```

Keep these controls.

------------------------------------------------------------------------

# Part 64 --- What Did Not Go Well

## 66. Capture Systemically

Examples:

```text
alert lacked owner
dashboard missed shard skew
retry policy amplified load
restore process was unclear
```

------------------------------------------------------------------------

# Part 65 --- Corrective Action

## 67. Must Be Specific

Weak:

```text
monitor Redis better
```

Strong:

```text
Add per-shard CPU and P99 dashboard panels and page when sustained shard saturation violates the validated workload envelope.
```

------------------------------------------------------------------------

# Part 66 --- Action Types

## 68. Categories

```text
prevent
detect
mitigate
recover
process
documentation
```

A strong RCA usually includes more than one category.

------------------------------------------------------------------------

# Part 67 --- Preventive Action

## 69. Example

```text
redesign hot-key access pattern
```

------------------------------------------------------------------------

# Part 68 --- Detection Action

## 70. Example

```text
alert on per-shard saturation and retry amplification
```

------------------------------------------------------------------------

# Part 69 --- Mitigation Action

## 71. Example

```text
add bounded source concurrency and retry backoff
```

------------------------------------------------------------------------

# Part 70 --- Recovery Action

## 72. Example

```text
test and document node-failure recovery runbook
```

------------------------------------------------------------------------

# Part 71 --- Process Action

## 73. Example

```text
require capacity review before onboarding workloads above defined projected demand
```

------------------------------------------------------------------------

# Part 72 --- Action Owner

## 74. Required

Every corrective action needs:

```text
one accountable owner
due date
status
validation method
```

------------------------------------------------------------------------

# Part 73 --- Avoid Group Ownership

## 75. Weak

```text
Owner: Platform Team
```

Prefer one accountable owner according to organizational workflow, even
if a team performs the work.

------------------------------------------------------------------------

# Part 74 --- Due Date

## 76. Risk-Based

Higher-risk recurrence actions should have appropriate priority.

Do not leave all RCA actions open indefinitely.

------------------------------------------------------------------------

# Part 75 --- Action Validation

## 77. Definition of Done

An action is not done because code/config changed.

It is done when:

```text
implemented
tested
evidence captured
operational docs updated
```

------------------------------------------------------------------------

# Part 76 --- Recurrence Test

## 78. Essential

Reproduce the original failure condition safely.

Verify the new control:

```text
prevents
detects earlier
or
reduces impact
```

------------------------------------------------------------------------

# Part 77 --- Game Day

## 79. Use

Turn important incidents into controlled reliability exercises.

Examples:

```text
node loss
network failure
credential failure
hot shard
retry storm
```

------------------------------------------------------------------------

# Part 78 --- Trend Incidents

## 80. Learn Across Events

Track recurring themes:

```text
capacity
client retries
network
storage
change quality
monitoring gaps
```

One incident may be part of a larger systemic pattern.

------------------------------------------------------------------------

# Part 79 --- Problem Management

## 81. Chronic Issues

Repeated incidents with the same underlying mechanism require a durable
engineering problem record, not repeated temporary mitigation.

------------------------------------------------------------------------

# Part 80 --- Incident Metrics

## 82. Useful

Track:

```text
time to detect
time to engage
time to mitigate
time to recover
time to RCA
action closure
recurrence
```

Use metrics to improve the system, not punish responders.

Use explicit clocks for each incident. For example, detection delay runs from impact onset to detection, engagement delay from detection to responder acknowledgement, and customer recovery duration from onset to sustained recovery. Calculate a mean only across incidents with comparable definitions. Treat unknown onset as missing data.

------------------------------------------------------------------------

# Part 81 --- MTTD

## 83. Meaning

Mean Time to Detect can reveal monitoring gaps, but averages can hide
severe outliers.

Review individual high-impact incidents too.

------------------------------------------------------------------------

# Part 82 --- MTTR

## 84. Define Carefully

Organizations may define MTTR differently.

Be explicit whether it means:

```text
mitigation
recovery
repair
```

------------------------------------------------------------------------

# Part 83 --- Incident Review

## 85. Participants

Include appropriate representatives from:

```text
application
Redis/platform
infrastructure
network
security
incident management
```

depending on the incident.

------------------------------------------------------------------------

# Part 84 --- Review Focus

## 86. Questions

```text
What surprised us?
What evidence was missing?
What slowed mitigation?
What control should have caught this?
What will be different next time?
```

------------------------------------------------------------------------

# Part 85 --- Hands-On Lab Safety

## 87. Environment

Start with the offline exercise below. It requires no Redis connection and makes no changes. Use synthetic data only. For a separate live drill, require an isolated, disposable environment, approved boundaries, a named recovery operator, monitored safety thresholds and a time limit. Stop on unexpected impact, missing telemetry or loss of the recovery path. A tabletop result leaves live validation pending.

------------------------------------------------------------------------

# Part 86 --- Lab Scenario

## 88. Simulated Incident

A scheduled batch shares a Redis database with checkout. Review these synthetic five-minute windows in UTC. Each logical checkout makes one initial lookup. Attempts count that lookup and its retries, excluding the batch. Failures count final checkout failures after retries. Latency covers successful checkouts. CPU is normalized to one core for each shard.

| Window | Checkouts | Failures | Lookup attempts | p99 ms | Busiest shard CPU | Peer median CPU |
|---|---:|---:|---:|---:|---:|---:|
| 13:55–14:00 | 10,000 | 10 | 10,100 | 80 | 42% | 39% |
| 14:05–14:10 | 10,000 | 600 | 15,000 | 950 | 98% | 41% |
| 14:15–14:20 | 10,000 | 15 | 10,200 | 90 | 48% | 40% |

These are selected windows. Do not extrapolate the 600 failures across the whole incident. The batch rate is measured separately. Stable checkout volume can coexist with increased load on Redis.

------------------------------------------------------------------------

# Part 87 --- Lab: Open Incident

## 89. Create

Record:

```text
severity
impact
IC
technical lead
scribe
communication owner
```

------------------------------------------------------------------------

# Part 88 --- Lab: Initial Update

## 90. Write

```text
Impact:
Scope:
Start time:
Current evidence:
Mitigation:
Next update:
```

Do not claim root cause yet.

**Example update at 14:10 UTC**

> Checkout failures reached 6% between 14:05 and 14:10 UTC, compared with 0.1% in the baseline window. One Redis shard is near CPU saturation. We are checking whether the scheduled batch and client retries are contributing. The batch owner is assessing a safe pause. Next update by 14:20 UTC.

------------------------------------------------------------------------

# Part 89 --- Lab: Capture Evidence

## 91. Collect

Capture:

```text
application P99/errors
Redis P99
shard CPU
connections
retry rate
infrastructure CPU/network
```

Save the example as `impact49.py` and run it with Python 3. Decimal arithmetic keeps the example percentages reproducible. This model assumes complete counts from the same request cohort and one initial lookup per checkout.

```python
from decimal import Decimal


def impact(requests, failures, attempts):
    if any(type(x) is not int for x in (requests, failures, attempts)):
        raise ValueError("integer counts required")
    if requests <= 0 or not 0 <= failures <= requests or attempts < requests:
        raise ValueError("missing or inconsistent cohort")
    return (Decimal(100 * failures) / requests,
            Decimal(attempts) / requests,
            attempts - requests)


if __name__ == "__main__":
    for row in [(10000, 10, 10100), (10000, 600, 15000), (10000, 15, 10200)]:
        error_pct, factor, retries = impact(*row)
        print(f"{error_pct:.2f}% {factor:.2f}x {retries} retries")
```

Expected output

```text
0.10% 1.01x 100 retries
6.00% 1.50x 5000 retries
0.15% 1.02x 200 retries
```

The failure rate rose by 5.9 percentage points. The 5,000 extra attempts do not imply that 5,000 distinct customers retried. With multiple lookups per request, compare attempts with actual initial lookups instead.

------------------------------------------------------------------------

# Part 90 --- Lab: Timeline

## 92. Build

| UTC | Observation or decision | Source |
|---|---|---|
| 14:00 | Scheduled batch starts | Scheduler |
| 14:05 | Checkout impact begins and one shard approaches saturation | Request traces and shard telemetry |
| 14:07 | Checkout failure alert fires | Alert history |
| 14:08 | Responder acknowledges | Paging record |
| 14:10 | First quantified update | Incident log |
| 14:12 | Batch owner pauses dispatch at a verified checkpoint | Change record |
| 14:15 | Customer recovery window begins | Client telemetry |
| 14:20 | First five-minute recovery window passes | Dashboard and outcome checks |
| 14:25 | Second window passes and controlled backlog drain is confirmed | Application and queue evidence |

Detection took two minutes and engagement took one minute after detection. The pause occurred seven minutes after impact began. Customer impact lasted ten minutes if the 14:15 recovery holds. Confirmation came at 14:25. Record all of these times separately.

------------------------------------------------------------------------

# Part 91 --- Lab: Hypothesis Table

## 93. Build

Include at least three hypotheses and evidence for/against each.

| Candidate explanation | Evidence and limitation | Discriminating test |
|---|---|---|
| Batch concentrates work on one shard | One shard reached 98% while peers stayed near 41%. No key-level attribution yet. | Compare sanitized batch routing samples to the hot shard and replay with a balanced distribution. |
| Client retries amplify demand | Attempts rose to 1.50 per checkout. Aggregated windows cannot show which signal rose first. | Compare first-attempt and retry traces, then repeat with bounded retries. |
| Shared network degradation | Timeouts are compatible with loss. Uneven shard CPU suggests another contributor. | Compare path-specific RTT and retransmissions for affected and unaffected clients. |

------------------------------------------------------------------------

# Part 92 --- Lab: Mitigation Decision

## 94. Compare

Evaluate options:

```text
reduce load
scale
restart
change retry behavior
```

Choose the lowest-risk evidence-supported mitigation.

For this exercise, the owner verifies a durable checkpoint, bounded queue space and a safe resume path. Pause new batch dispatch at 14:12. Watch successful throughput, errors, retries and queue age. If queue safety is threatened, escalate and use the agreed workload isolation plan. Avoid a restart while the system is already processing retries.

------------------------------------------------------------------------

# Part 93 --- Lab: Recovery Validation

## 95. Confirm

Do not end when P99 falls.

Validate:

```text
errors
connections
retry rate
shard CPU
replication
backlog
```

Example exit criteria require two consecutive five-minute windows with at least 10,000 checkouts each, failure rate at most 0.2%, successful p99 at most 100 ms and attempts per checkout at most 1.05. The first recovery row passes. For 14:20–14:25, assume 10,000 checkouts, 12 failures, 10,100 attempts and p99 of 85 ms. This also passes. Verify replication, persistence, transaction correctness and queue age separately. Keep an owner on the controlled batch restart until backlog and throughput return to normal.

------------------------------------------------------------------------

# Part 94 --- Lab: RCA

## 96. Write

Include:

```text
impact
timeline
trigger
root cause
contributing factors
control gaps
recovery
```

**Example finding.** Checkout failures rose during the batch and fell after dispatch paused. One shard had much higher CPU than its peers. Retry traffic increased the number of lookup attempts. The strongest hypothesis is uneven batch routing with retry amplification. The exact triggering operation remains unverified. The next test compares identical workloads with different routing distributions. The successful pause alone does not establish causation.

------------------------------------------------------------------------

# Part 95 --- Lab: Corrective Actions

## 97. Create

At least:

```text
one prevention action
one detection action
one mitigation/recovery action
```

Each must have owner, due date, and validation.

Illustrative assignments use fictional responders and deadlines relative to the incident date.

| Action | Accountable owner | Due | Evidence required to close |
|---|---|---|---|
| Prevent overload with bounded batch concurrency | Priya | Day 7 | Replay the original skew at peak volume and meet section 95 limits while completing the batch within its service window. |
| Detect shard saturation with customer impact | Sam | Day 3 | Replay telemetry and verify an actionable page is acknowledged within two minutes of the trigger. |
| Limit retry traffic and rehearse checkpoint recovery | Lee | Day 5 | Compare attempt ratios under identical injected delays and verify no duplicate or missing batch work. |

All three actions start open. Attach the test results and review residual risk before closure.

------------------------------------------------------------------------

# Part 96 --- Lab: Recurrence Test

## 98. Repeat

Re-run the original workload after implementing the lab control.

Compare:

```text
before
after
```

Keep the dataset, command mix, offered load, client count and failure stimulus fixed. Change one control per comparison. Repeat the run and retain results even when unfavorable. If the baseline cannot reproduce the failure, mark the prevention claim inconclusive.

------------------------------------------------------------------------

# Part 97 --- Failure Injection

## 99. Ten Incident Drills

1.  Hot shard causes latency.
2.  Memory pressure causes eviction/OOM risk.
3.  Client retry storm amplifies timeouts.
4.  Redis node failure triggers failover.
5.  DNS/network failure blocks clients.
6.  TLS/credential failure blocks connections.
7.  Persistence/storage pressure increases latency.
8.  Backup failure creates recovery risk.
9.  Kubernetes/cloud node failure affects Redis.
10. Active-Active/regional impairment affects traffic.

For each drill measure:

```text
detection
engagement
mitigation
recovery
evidence quality
runbook quality
```

For each scenario, identify the suspected layer and a separate recovery signal. Distinguish key eviction from rejected writes and host out-of-memory termination. During failover verify both client recovery and replica reconstruction. During a regional drill verify routing, write ownership and eventual reconciliation before failback. A failed backup can be serious even while traffic remains healthy.

------------------------------------------------------------------------

# Part 98 --- Troubleshooting Incident Process

## 100. Too Many Responders Changing Things

Fix:

```text
assign IC
assign technical lead
route changes through decision log
```

------------------------------------------------------------------------

# Part 99 --- No Timeline

## 101. Fix

Assign a scribe immediately and reconstruct from:

```text
alerts
deployments
logs
metrics
chat
change records
```

------------------------------------------------------------------------

# Part 100 --- Conflicting Root Causes

## 102. Fix

Separate:

```text
facts
hypotheses
confidence
missing evidence
```

Use the hypothesis table.

------------------------------------------------------------------------

# Part 101 --- Recovery Unclear

## 103. Fix

Define explicit recovery criteria and compare against pre-incident
baseline.

------------------------------------------------------------------------

# Part 102 --- RCA Blames Individual

## 104. Fix

Rewrite around:

```text
system behavior
control gaps
process
automation
architecture
```

while accurately documenting actions.

------------------------------------------------------------------------

# Part 103 --- Actions Too Vague

## 105. Fix

Convert:

```text
improve monitoring
```

into:

```text
specific metric + threshold/envelope + routing + runbook + validation
```

------------------------------------------------------------------------

# Part 104 --- Runbook 1: Major Redis Incident Start

## 106. Procedure

```text
1. Confirm user impact.
2. Assign severity.
3. Assign IC/technical lead/scribe.
4. Open coordination channel.
5. Record start time.
6. Capture initial evidence.
7. Check recent changes.
8. Form first hypotheses.
9. Assign mitigation investigation.
10. Send initial update.
```

------------------------------------------------------------------------

# Part 105 --- Runbook 2: Evidence Preservation

## 107. Procedure

```text
1. Define incident time window.
2. Capture application metrics.
3. Capture Redis metrics.
4. Capture node/shard state.
5. Capture infrastructure metrics.
6. Capture relevant logs.
7. Capture recent changes.
8. Redact secrets.
9. Store evidence in approved location.
10. Record evidence links in timeline.
```

------------------------------------------------------------------------

# Part 106 --- Runbook 3: Mitigation Decision

## 108. Procedure

```text
1. State current impact.
2. State leading hypothesis.
3. List mitigation options.
4. Evaluate blast radius.
5. Prefer reversible action.
6. Define expected result.
7. Define rollback.
8. Confirm authorization and stop limits, then apply the scoped change.
9. Measure result.
10. Record decision/outcome.
```

------------------------------------------------------------------------

# Part 107 --- Runbook 4: Recovery Validation

## 109. Procedure

```text
1. Confirm application errors normal.
2. Confirm application P99 normal.
3. Confirm Redis P99 normal.
4. Confirm CPU/memory normal.
5. Confirm connections/retries normal.
6. Confirm replication healthy.
7. Confirm persistence healthy.
8. Confirm backlog cleared.
9. Observe stabilization window.
10. Declare recovery with evidence.
```

------------------------------------------------------------------------

# Part 108 --- Runbook 5: Vendor Escalation

## 110. Procedure

```text
1. Confirm escalation need.
2. Record exact product version.
3. Record topology/environment.
4. Build concise timeline.
5. Describe user impact.
6. Share only approved, redacted evidence through a secure channel.
7. List recent changes.
8. List actions already taken.
9. State current condition.
10. Ask specific technical question.
```

------------------------------------------------------------------------

# Part 109 --- Runbook 6: RCA

## 111. Procedure

```text
1. Confirm incident timeline.
2. Quantify impact.
3. Identify trigger.
4. State the supported mechanism or record uncertainty and next tests.
5. Identify contributing factors.
6. Identify failed/missing controls.
7. Document recovery.
8. Capture what went well/did not.
9. Create corrective actions.
10. Schedule recurrence validation.
```

------------------------------------------------------------------------

# Part 110 --- Runbook 7: Corrective Action Closure

## 112. Procedure

```text
1. Confirm action owner.
2. Confirm implementation.
3. Test the change.
4. Reproduce relevant failure condition.
5. Verify prevention/detection/mitigation.
6. Update monitoring.
7. Update runbook/docs.
8. Attach evidence.
9. Review residual risk.
10. Close action.
```

------------------------------------------------------------------------

# Part 111 --- Incident Timeline Template

## 113. Record

| UTC event time | Observed at | Observation or action | Owner | Evidence | Result |
|---|---|---|---|---|---|
| 14:12 | 14:12 | Pause batch at checkpoint | Batch operator | Change record | Watch checkout and queue metrics |

------------------------------------------------------------------------

# Part 112 --- Incident Evidence Template

## 114. Record

```text
Incident:
Environment:
Time window:
Application metrics:
Redis metrics:
Node/shard metrics:
Infrastructure metrics:
Logs:
Changes:
Commands/actions:
Screenshots/dashboards:
Evidence location:
```

------------------------------------------------------------------------

# Part 113 --- RCA Template

## 115. Record

```text
Title:
Date:
Severity:
Services affected:
Duration:

Summary:

Customer/business impact:

Detection:

Timeline:

Trigger:

Root cause:

Contributing factors:

Control gaps:

Mitigation:

Recovery:

What went well:

What did not go well:

Corrective actions:

Recurrence test:
```

------------------------------------------------------------------------

# Part 114 --- Corrective Action Template

## 116. Record

| Action | Type | Accountable owner | Due date | Validation and evidence | Status |
|---|---|---|---|---|---|
| Exercise safe batch pause | Mitigate | Lee | Day 5 | Verify checkpoint and replay counts | Open |

------------------------------------------------------------------------

# Part 115 --- Incident Drill Scorecard

## 117. Record

Record PASS for a demonstrated criterion, FAIL for a missed one and PENDING for absent evidence. Use separate records for tabletop and live exercises.

| Area | Result | Evidence |
|---|---|---|
| Detection | PENDING | |
| Severity | PENDING | |
| Incident command | PENDING | |
| Evidence capture | PENDING | |
| Timeline | PENDING | |
| Diagnosis | PENDING | |
| Mitigation | PENDING | |
| Communications | PENDING | |
| Recovery validation | PENDING | |
| Runbook | PENDING | |

------------------------------------------------------------------------

# Part 116 --- Production Acceptance Checklist

## 118. Incident & RCA Engineering

-   [ ] Incident severity process defined.
-   [ ] IC role understood.
-   [ ] Technical lead role understood.
-   [ ] Scribe role understood.
-   [ ] Communication ownership defined.
-   [ ] Incident channel/bridge process defined.
-   [ ] Initial incident template available.
-   [ ] First-five-minute checklist available.
-   [ ] Evidence-preservation process documented.
-   [ ] Secret-redaction process understood.
-   [ ] Application evidence dashboard available.
-   [ ] Redis evidence dashboard available.
-   [ ] Infrastructure evidence available.
-   [ ] Before/during/after comparison supported.
-   [ ] Hypothesis table used for complex incidents.
-   [ ] Incident change log process defined.
-   [ ] Reversible mitigation preferred.
-   [ ] Restart risk understood.
-   [ ] Destructive Redis commands excluded from generic mitigation.
-   [ ] Recovery criteria documented.
-   [ ] Backlog validation included.
-   [ ] Stabilization window defined.
-   [ ] Communication confidence language used.
-   [ ] Vendor escalation package defined.
-   [ ] RCA structure standardized.
-   [ ] Trigger/root-cause distinction understood.
-   [ ] Contributing factors documented.
-   [ ] Control gaps reviewed.
-   [ ] Blameless language standard adopted.
-   [ ] Corrective actions are specific.
-   [ ] Action owner/due date required.
-   [ ] Definition of done includes validation.
-   [ ] Recurrence testing required.
-   [ ] Incident trends reviewed.
-   [ ] Incident metrics tracked appropriately.
-   [ ] Seven incident runbooks reviewed.
-   [ ] Ten incident drills exercised.

------------------------------------------------------------------------

# Knowledge Validation

## 119. Questions

1.  Why is user impact the first incident question?
2.  What does an incident commander do?
3.  Why separate IC and technical lead roles?
4.  Why assign a scribe early?
5.  What is the difference between symptom and cause?
6.  Why is a recent change correlation not proof?
7.  Why build a timeline during the incident?
8.  What evidence can disappear after restart?
9.  Why compare before/during/after windows?
10. What is the purpose of a hypothesis table?
11. Why prefer reversible mitigation?
12. Why can scaling fail to fix an incident?
13. Why is restart risky during diagnosis?
14. Why should FLUSHDB/FLUSHALL not be generic mitigation?
15. What is the difference between mitigation and fix?
16. What proves recovery?
17. Why check backlog after apparent recovery?
18. Why use confidence language in communications?
19. What belongs in a vendor escalation package?
20. What is the purpose of an RCA?
21. Why is a timeline not the same as RCA?
22. What distinguishes trigger from root cause?
23. What is a contributing factor?
24. Why review failed controls?
25. What makes a corrective action strong?
26. Why must each action have one accountable owner?
27. What is a recurrence test?
28. Why track repeated incident themes?
29. Why should incident metrics improve systems rather than punish
    responders?
30. What must pass before Redis incident management is production-ready?

------------------------------------------------------------------------

# Hands-On Acceptance Checklist

## 120. Lab Completion

-   [ ] Opened simulated incident.
-   [ ] Assigned IC/technical lead/scribe.
-   [ ] Wrote initial impact statement.
-   [ ] Captured application evidence.
-   [ ] Captured Redis evidence.
-   [ ] Captured infrastructure evidence.
-   [ ] Built timeline.
-   [ ] Built hypothesis table.
-   [ ] Evaluated mitigation options.
-   [ ] Applied controlled mitigation.
-   [ ] Validated full recovery.
-   [ ] Wrote RCA.
-   [ ] Identified trigger/root cause/contributing factors.
-   [ ] Created prevention action.
-   [ ] Created detection action.
-   [ ] Created mitigation/recovery action.
-   [ ] Assigned owners/due dates.
-   [ ] Re-ran recurrence test.
-   [ ] Exercised ten incident drills.
-   [ ] Reviewed seven production runbooks.
-   [ ] Completed incident timeline template.
-   [ ] Completed evidence template.
-   [ ] Completed RCA template.
-   [ ] Completed corrective action table.
-   [ ] Completed drill scorecard.
-   [ ] Completed production acceptance checklist.

------------------------------------------------------------------------

# 121. Lab Cleanup

The offline exercise creates no Redis resources. For an approved live drill, stop synthetic workloads and restore normal routing, alert delivery and policies. Verify client outcomes and Redis health. Reconcile the exercise inventory with the deployment owner before removing dedicated test identities, dashboards or load generators.

Prefer expiring synthetic keys. Avoid broad scans, prefix-based deletion and database flushes. Investigate unexpected persistent keys with the owner. Keep redacted incident evidence according to retention policy.

------------------------------------------------------------------------

# 122. Key Takeaways

1.  Incident management starts with user impact, not Redis metrics.
2.  Clear incident roles reduce coordination overhead.
3.  A scribe preserves the timeline and decision history.
4.  Symptoms must not be mistaken for root causes.
5.  Recent changes are evidence, not automatic causation.
6.  Volatile evidence should be captured before disruptive mitigation.
7.  Application, Redis, and infrastructure evidence belong on one
    timeline.
8.  Hypothesis-driven investigation is more reliable than random
    troubleshooting.
9.  Prefer reversible, evidence-supported mitigations.
10. Scaling and restart are tools, not universal fixes.
11. Destructive Redis commands are not generic incident mitigations.
12. Every incident change should have reason, expected result, and
    observed result.
13. Mitigation and permanent fix are different.
14. Recovery requires user, Redis, redundancy, and backlog validation.
15. Communications should distinguish confirmed facts from hypotheses.
16. Vendor escalation is strongest when it contains precise evidence and
    a specific question.
17. RCA explains the causal chain and failed controls.
18. Trigger and root cause are not necessarily the same.
19. Blameless RCA focuses on system and control improvements.
20. Corrective actions should prevent, detect, mitigate, or improve
    recovery.
21. Every action requires ownership, due date, and validation.
22. Implementation alone does not prove corrective-action completion.
23. Recurrence testing proves whether the new control works.
24. Repeated incident themes should drive systemic reliability work.
25. Incident management is an engineering capability that should itself
    be tested.

------------------------------------------------------------------------

# 123. References

Validate all Redis Enterprise commands, diagnostics, support procedures,
and platform behavior against the exact deployed Redis Enterprise
version.

- [Redis Software monitoring](https://redis.io/docs/latest/operate/rs/monitoring/)
- [Database replication](https://redis.io/docs/latest/operate/rs/databases/durability-ha/replication/)
- [Database persistence](https://redis.io/docs/latest/operate/rs/databases/configure/database-persistence/)
- [rladmin status](https://redis.io/docs/latest/operate/rs/references/cli-utilities/rladmin/status/)
- [SCAN iteration semantics](https://redis.io/docs/latest/commands/scan/)
- [SLOWLOG GET](https://redis.io/docs/latest/commands/slowlog-get/)
- [Redis Software support packages](https://redis.io/docs/latest/operate/rs/installing-upgrading/creating-support-package/)
- [Google SRE — Managing incidents](https://sre.google/sre-book/managing-incidents/)
- [Google SRE — Blameless postmortems](https://sre.google/sre-book/postmortem-culture/)
- [Google SRE Workbook — Incident response](https://sre.google/workbook/incident-response/)

# Next Chapter

[Chapter 50 — Redis Enterprise SRE Runbooks, Day-2 Operations & Production Operations Handbook](./50-redis-enterprise-sre-runbooks-day2-production-operations-handbook.md)

Chapter 50 will consolidate recurring operational work into a day-2
model covering:

-   daily health checks
-   weekly operational review
-   monthly capacity review
-   database lifecycle
-   user/access review
-   backup verification
-   restore drills
-   certificate/secret review
-   shard/node health
-   failover readiness
-   infrastructure maintenance
-   change preparation
-   alert response
-   incident handoff
-   vendor escalation
-   operational evidence
-   runbook catalog
-   production acceptance
