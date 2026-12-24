# Chapter 50 — Redis Enterprise SRE Runbooks, Day-2 Operations & Production Operations Handbook

[← Previous · 49](49-redis-enterprise-incident-management-rca-corrective-action-engineering.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 51 →](51-redis-enterprise-end-to-end-production-engineering-project.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 8 — Production Operations\
**Level:** Advanced → Production SRE & Day-2 Operations\
**Audience:** SREs, DBREs, Platform Engineers, Redis Administrators,
Application Owners, Operations Engineers, Incident Responders\
**Lab type:** Daily health checks, weekly operational reviews, monthly
capacity reviews, database lifecycle operations, backup verification,
restore drills, HA/failover readiness, access reviews, certificate and
secret lifecycle checks, infrastructure maintenance, alert response,
incident handoff, vendor escalation, operational evidence, runbook
exercises, failure scenarios, and production acceptance

------------------------------------------------------------------------

# 1. Objective

Building Redis Enterprise is only the beginning.

Production reliability depends on what happens every day after go-live.

Day-2 operations must answer:

```text
Is Redis healthy today?
What changed?
What is approaching capacity?
Can we fail over?
Can we restore?
Are backups current?
Are certificates and secrets healthy?
Are alerts actionable?
Are operational risks being closed?
```

Use this handbook for routine operations after the [Chapter 48 launch review](./48-redis-enterprise-production-readiness-operational-acceptance-go-live-engineering.md). If a check reveals active customer impact or an urgent data risk, switch to the [Chapter 49 incident process](./49-redis-enterprise-incident-management-rca-corrective-action-engineering.md) immediately. Keep one person accountable for each action.

By the end of this chapter, you should be able to:

-   establish daily Redis health checks;
-   conduct weekly operational reviews;
-   conduct monthly capacity and reliability reviews;
-   manage Redis database lifecycle operations;
-   verify backups and restore readiness;
-   maintain HA/failover readiness;
-   review access, secrets, and certificates;
-   prepare infrastructure maintenance safely;
-   respond consistently to alerts;
-   perform operational handoffs;
-   prepare vendor escalation evidence;
-   maintain an SRE runbook catalog;
-   track operational risk and technical debt;
-   define day-2 service acceptance criteria.

------------------------------------------------------------------------

# 2. Core Production Principle

Each check needs a scope, evidence source, expected result, response to failure and owner. Record the cluster identity, database UID, release, UTC window and sampling interval. Use the following decisions throughout the checklists.

| Result | Meaning | Next step |
|---|---|---|
| PASS | Current evidence meets the approved criterion. | Record the value and evidence link. |
| FAIL | A limit or required control was breached. | Assess impact, notify the owner and track recovery. |
| UNKNOWN | Evidence is missing, stale or contradictory. | Restore visibility or obtain independent evidence. Hold dependent maintenance. |
| N/A | The control is outside the approved service design. | Link the reviewed rationale and any replacement control. |

A checklist tick records that a task was performed. Keep its measured outcome alongside it. Do not count an unknown result as a pass.

------------------------------------------------------------------------

# Part 1 --- Operating Model

## 3. Operational Cadence

Use an explicit cadence such as:

```text
continuous monitoring
daily health check
weekly operational review
monthly capacity/reliability review
quarterly recovery/access review
scheduled game days
```

Adjust frequency to service criticality and organizational requirements.

Continuous checks should detect urgent problems between reviews. For example, a one-hour recovery point objective (RPO) requires detection and escalation within that window. A daily review alone could leave nearly a full day of exposure. Define the recovery time objective (RTO) separately as the time allowed from disruption to validated service recovery.

------------------------------------------------------------------------

# Part 2 --- Service Inventory

## 4. Maintain

For each production database record:

```text
name
environment
owner
business service
endpoint
Redis Enterprise version
persistence
replication
backup
RPO
RTO
criticality
```

Track the Redis Software release and database compatibility version separately. Include cluster ID, database UID, hosting model, primary and replica placement, change owner and inventory timestamp. For secrets record a reference to the approved store only.

------------------------------------------------------------------------

# Part 3 --- Ownership

## 5. Required

Every database should have:

```text
application owner
Redis/platform owner
operational escalation owner
```

Critical dependencies should also have named ownership.

------------------------------------------------------------------------

# Part 4 --- Operational Metadata

## 6. Keep Current

Useful metadata includes:

```text
service tier
cost center
data classification
maintenance window
support hours
documentation
runbook location
dashboard location
```

------------------------------------------------------------------------

# Part 5 --- Daily Health Check

## 7. Purpose

The daily check answers:

```text
Did anything degrade overnight?
Is anything trending toward incident?
Did backup complete?
Did replication remain healthy?
```

------------------------------------------------------------------------

# Part 6 --- Daily: Availability

## 8. Review

Check:

```text
database availability
endpoint reachability
application errors
Redis errors
```

Do not rely on a successful PING alone.

**Read-only snapshot for self-managed Redis Software.** Use an authorized shell on a verified cluster node. Confirm the environment and intended database UID before collecting output. For managed services, use the corresponding provider health views.

```bash
rladmin status databases
rladmin status endpoints
```

Match the database and endpoint IDs against inventory. Compare reported status and endpoint placement with a fresh connection from the application network. A healthy status with failing application requests calls for client, DNS, TLS and access checks. These commands can list unrelated services. Restrict and redact captured rows.

------------------------------------------------------------------------

# Part 7 --- Daily: Latency

## 9. Review

Compare:

```text
P50
P95
P99
```

against normal baseline.

Look for both sustained and transient degradation.

Compare equivalent time windows, request types and traffic levels. Check sample counts and timeout rates beside successful-request latency. An apparent p99 improvement can occur when slow requests time out and disappear from the histogram. Do not average shard percentiles.

------------------------------------------------------------------------

# Part 8 --- Daily: Traffic

## 10. Review

Check:

```text
ops/sec
read/write ratio
unexpected spikes
unexpected drops
```

A sudden traffic drop can indicate an application problem.

------------------------------------------------------------------------

# Part 9 --- Daily: CPU

## 11. Review

Inspect:

```text
cluster/node CPU
per-shard CPU where available
```

Cluster average can hide a hot shard.

------------------------------------------------------------------------

# Part 10 --- Daily: Memory

## 12. Review

Check:

```text
used memory
headroom
growth
fragmentation indicators
evictions
```

For a replicated Redis Software database, the memory limit includes primary and replica shards. Compare like-for-like totals. Check host memory independently for background work and recovery. Separate expected TTL expiration, policy eviction and rejected writes at the memory limit.

------------------------------------------------------------------------

# Part 11 --- Daily: Connections

## 13. Review

Look for:

```text
unexpected growth
connection churn
reconnect spikes
connection errors
```

------------------------------------------------------------------------

# Part 12 --- Daily: Network

## 14. Review

Check:

```text
throughput
errors/drops where available
unexpected replication traffic
```

------------------------------------------------------------------------

# Part 13 --- Daily: Replication

## 15. Review

Validate:

```text
replica health
lag indicators
unexpected synchronization
repeated full synchronization
```

Map each affected shard to its node and replica. Check placement, synchronization progress, recent promotions and available recovery bandwidth. If a required copy is unhealthy, hold additional planned disruption and involve the platform owner.

------------------------------------------------------------------------

# Part 14 --- Daily: Persistence

## 16. Review

If enabled, verify:

```text
persistence health
background operation failures
storage pressure
```

------------------------------------------------------------------------

# Part 15 --- Daily: Backup

## 17. Review

Check:

```text
last successful backup
backup age
failure
duration
size anomaly
```

For backup-dependent recovery, track the latest complete, accessible backup set and its verified data cutoff. A clustered Redis Software backup produces a file per shard. Match the required files to the same backup operation and its topology. A recent file from one shard cannot establish whole-database coverage.

------------------------------------------------------------------------

# Part 16 --- Daily: Alerts

## 18. Review

Look for:

```text
active alerts
overnight alerts
flapping alerts
suppressed alerts
alerts without action
```

------------------------------------------------------------------------

# Part 17 --- Daily: Infrastructure

## 19. Review

As applicable:

```text
VM/node health
Kubernetes pods
storage
network
cloud events
```

------------------------------------------------------------------------

# Part 18 --- Daily: Recent Changes

## 20. Correlate

Review:

```text
Redis configuration
application deployment
infrastructure
network
security
maintenance
```

against metric changes.

------------------------------------------------------------------------

# Part 19 --- Daily Health Record

## 21. Template

```text
UTC review window:
Cluster / database UID:
Source / last sample time:
Per check record result, value, threshold and evidence link.
Engineer:
Availability:
Latency:
Traffic:
CPU:
Memory:
Connections:
Network:
Replication:
Persistence:
Backup:
Alerts:
Infrastructure:
Recent changes:
Risks:
Actions / owner / deadline / next check:
```

------------------------------------------------------------------------

# Part 20 --- Weekly Operational Review

## 22. Purpose

Daily checks find immediate problems.

Weekly review identifies patterns.

------------------------------------------------------------------------

# Part 21 --- Weekly: SLO

## 23. Review

Check:

```text
availability
latency
error rate
error-budget consumption
```

where applicable.

For a request-based service level objective (SLO) of 99.9% over 30 days and 2,000,000 eligible requests in that window, the allowance is 2,000 bad requests. If 1,500 failed the criterion, 75% of that budget has been used. Count each logical request once. Keep weekly trends distinct from the full SLO window.

------------------------------------------------------------------------

# Part 22 --- Weekly: Capacity Trend

## 24. Review

Compare:

```text
peak CPU
peak memory
peak connections
peak network
dataset growth
```

against previous weeks.

------------------------------------------------------------------------

# Part 23 --- Weekly: Shard Skew

## 25. Review

Look for:

```text
hot shard
hot key
uneven memory
uneven ops/sec
```

Compare the busiest primary with peer primaries over the same interval. Confirm CPU units and compare command rates and value sizes. A single primary near its limit with idle peers warrants a routing and workload review before a general scale-out.

------------------------------------------------------------------------

# Part 24 --- Weekly: Evictions

## 26. Review

Determine whether eviction behavior is:

```text
expected
stable
increasing
unexpected
```

For a cumulative eviction counter increasing from 120 to 420 over five minutes, the rate is one eviction per second. A lower second reading may indicate a reset or a different shard after promotion. Re-establish the series identity before computing a rate. Compare cache hit rate and origin load to judge impact.

------------------------------------------------------------------------

# Part 25 --- Weekly: Client Behavior

## 27. Review

Check:

```text
timeouts
retry rate
pool wait
connection churn
fallback/source amplification
```

------------------------------------------------------------------------

# Part 26 --- Weekly: Replication Events

## 28. Review

Investigate:

```text
failover
resync
full synchronization
lag
```

------------------------------------------------------------------------

# Part 27 --- Weekly: Backup Trend

## 29. Review

Compare:

```text
success
duration
size
retention
```

------------------------------------------------------------------------

# Part 28 --- Weekly: Incidents

## 30. Review

Ask:

```text
What happened?
Are actions assigned?
Is recurrence possible?
```

------------------------------------------------------------------------

# Part 29 --- Weekly: Changes

## 31. Review

Evaluate whether changes produced:

```text
latency regression
memory growth
connection growth
new alerts
```

------------------------------------------------------------------------

# Part 30 --- Weekly: Open Risks

## 32. Review

Track:

```text
capacity
security
recovery
monitoring
technical debt
```

------------------------------------------------------------------------

# Part 31 --- Weekly Review Template

## 33. Record

```text
Week:
SLO:
Peak traffic:
P99:
Capacity trend:
Shard skew:
Evictions:
Connections:
Replication events:
Backup:
Incidents:
Changes:
Open risks:
Actions:
```

------------------------------------------------------------------------

# Part 32 --- Monthly Capacity Review

## 34. Purpose

Determine whether current infrastructure remains sufficient for:

```text
growth
peak
failure
recovery
maintenance
```

------------------------------------------------------------------------

# Part 33 --- Monthly: Growth

## 35. Calculate

Review:

```text
30-day dataset growth
90-day forecast
traffic growth
connection growth
```

------------------------------------------------------------------------

# Part 34 --- Monthly: Failure Capacity

## 36. Confirm

Re-evaluate required:

```text
N-1
zone-failure
selected N-2
```

capacity where applicable.

------------------------------------------------------------------------

# Part 35 --- Monthly: Forecast

## 37. Record

Use consistent units and a documented failure scenario. The first row uses section 88’s synthetic dataset. Replace the remaining entries with measured values and forecasts for the actual workload.

| Metric | Current | Day 30 | Day 90 | Approved limit | Decision |
|---|---:|---:|---:|---:|---|
| Primary dataset (GiB) | 120 | 150 | 210 | 180 | Start expansion planning |
| Busiest shard CPU | — | — | — | — | UNKNOWN |
| Total database memory including replicas | — | — | — | — | UNKNOWN |
| Peak connections | — | — | — | — | UNKNOWN |
| Network ingress and egress | — | — | — | — | UNKNOWN |

The dataset ceiling is an illustrative planning limit after accounting for replicas and failure reserves. It is separate from the configured database memory limit. Estimate CPU and network from workload tests instead of assuming they grow proportionally to stored bytes.

------------------------------------------------------------------------

# Part 36 --- Monthly: Business Events

## 38. Include

Look ahead for:

```text
launches
migrations
seasonality
batch changes
new customers
retention changes
```

------------------------------------------------------------------------

# Part 37 --- Quarterly Reliability Review

## 39. Recommended Areas

Depending on service criticality:

```text
restore evidence
failover test
access review
certificate lifecycle
secret lifecycle
DR readiness
runbook exercises
```

Use organizational policy for exact cadence.

------------------------------------------------------------------------

# Part 38 --- Database Lifecycle

## 40. Stages

Manage:

```text
request
design
provision
validate
operate
change
retire
```

------------------------------------------------------------------------

# Part 39 --- Database Provisioning

## 41. Runbook Inputs

Require:

```text
owner
use case
environment
capacity
persistence
replication
backup
security
RPO/RTO
monitoring
```

------------------------------------------------------------------------

# Part 40 --- Database Provisioning Runbook

## 42. Procedure

```text
1. Validate request.
2. Confirm use case.
3. Review capacity.
4. Confirm topology and create the approved database with traffic disabled.
5. Configure security.
6. Configure persistence/backup.
7. Configure monitoring.
8. Validate application connectivity.
9. Complete readiness checks.
10. Record ownership/evidence.
```

------------------------------------------------------------------------

# Part 41 --- Configuration Change

## 43. Before Change

Check:

```text
current health
backup/recovery readiness
capacity
expected impact
rollback
monitoring
```

Identify the authoritative configuration source and outstanding changes. Record who can stop the change, the observed limits that trigger a stop and whether recovery requires data reconciliation. Refresh the baseline if any precondition changes.

------------------------------------------------------------------------

# Part 42 --- Database Retirement

## 44. Do Not Delete Immediately

Confirm:

```text
application no longer uses it
traffic is zero/understood
owner approval
retention requirements
backup requirements
dependency removal
```

------------------------------------------------------------------------

# Part 43 --- Retirement Runbook

## 45. Procedure

Use this procedure and the detailed [Chapter 47 retirement controls](./47-redis-enterprise-database-lifecycle-provisioning-configuration-engineering.md) for the summary in section 110.

1. Match cluster, UID, name and endpoint to the approved request. Confirm service, data and change approvals. Stop for unresolved retention requirements or legal holds.
2. Inventory live clients, scheduled jobs, standby paths, automation and shared resources. Route clients away or stop them under the approved plan.
3. Keep monitoring active through a representative business cycle. Investigate failed connection attempts and unexpected traffic before proceeding.
4. Verify required recovery evidence after final writes. Confirm the configuration record and any retained backup remain accessible. Check controller ownership to avoid accidental deletion or recreation.
5. Have a second operator verify the target immediately before the authorized removal. Redis Software deletion removes configuration and data. Use the owning platform’s supported process.
6. Confirm the intended database is absent and neighboring services remain healthy. Retire only dedicated monitoring, credentials, automation and routes. Update inventory, cost records and evidence retention deadlines.

------------------------------------------------------------------------

# Part 44 --- Backup Operations

## 46. Daily

Verify the most recent backup.

Do not wait for a restore emergency to discover backups have been
failing.

------------------------------------------------------------------------

# Part 45 --- Backup Failure Runbook

## 47. Procedure

1. Confirm the affected service and failed operation. Check for an overlapping job before considering a retry.
2. Identify the most recent complete recovery point. Calculate exposure using the data cutoff. If the RPO is at risk or coverage is unknown, escalate immediately while investigation continues.
3. Check authentication, destination permissions, storage capacity, network access and failed shard tasks. Preserve redacted errors.
4. Correct the verified cause through the approved change process. Retry only through the supported mechanism with enough resource headroom.
5. Verify the new backup set, cutoff, retention and alert recovery. Record the period of exposure and assign follow-up work. Keep any unresolved restore concern open.

------------------------------------------------------------------------

# Part 46 --- Restore Drill

## 48. Purpose

A restore drill demonstrates the tested backup and recovery path for a particular release, topology and dataset. Measure data loss and elapsed service recovery independently. For a rebuild-only cache, test refill time, origin load and correctness under the approved recovery design.

------------------------------------------------------------------------

# Part 47 --- Restore Drill Runbook

## 49. Procedure

1. Select a complete approved recovery point. Record the expected checkpoint, required files, release compatibility and recovery criteria.
2. Create a new, isolated, empty target with no application routing. Verify the target cluster and UID independently. Redis Software import erases existing destination contents. Stop on ambiguity.
3. Restore using the supported workflow. Record retrieval, import, reconnection and validation times. Preserve source backups.
4. Verify representative values, application invariants and remaining TTLs after elapsed time. Check access and routing separately. Reject unexpected missing data.
5. Measure recovery through validated application behavior. Include detection and decision time for an end-to-end RTO claim. Label an import-only timing as a partial test.
6. Store evidence and unresolved gaps. Apply section 45 before disposing of the isolated target.

------------------------------------------------------------------------

# Part 48 --- HA Readiness

## 50. Review

Check:

```text
replication
failure-domain placement
promotion capacity
client reconnect
```

------------------------------------------------------------------------

# Part 49 --- Failover Drill

## 51. Runbook

```text
1. Confirm approved window.
2. Capture baseline.
3. Run representative traffic.
4. Initiate supported failover.
5. Measure errors/P99.
6. Measure reconnect.
7. Validate promoted service.
8. Validate redundancy recovery.
9. Compare RTO/SLO.
10. Record evidence.
```

Use an isolated test environment for training. Define a maximum duration and stop thresholds for errors, latency, replication and resource saturation. Stop the load on a breach, invoke the recovery plan and track time to application recovery separately from time to restored redundancy.

------------------------------------------------------------------------

# Part 50 --- Node Maintenance

## 52. Before

Validate:

```text
cluster health
N-1 capacity
replication
backup
application health
```

------------------------------------------------------------------------

# Part 51 --- Node Maintenance Runbook

## 53. Procedure

```text
1. Review change.
2. Confirm healthy baseline.
3. Confirm failure capacity.
4. Confirm monitoring.
5. Drain/remove capacity through supported procedure.
6. Perform maintenance.
7. Restore capacity.
8. Validate Redis.
9. Validate application.
10. Observe stabilization window.
```

After each node, check placement, healthy copies, client errors, latency and recovery workload. Hold the next node if evidence is stale, a replica is rebuilding, traffic exceeds the approved range or clients have not recovered.

------------------------------------------------------------------------

# Part 52 --- Kubernetes Maintenance

## 54. If Applicable

Review:

```text
operator health
pod placement
PDB
node drain
PVC
zone placement
```

Follow the exact supported Redis Enterprise Kubernetes procedure.

Check actual PodDisruptionBudget status and replacement placement, including volume topology. A permitted eviction alone cannot guarantee replacement capacity. Preserve an existing cordon owned by another operator.

------------------------------------------------------------------------

# Part 53 --- Cloud Maintenance

## 55. If Applicable

Check:

```text
VM replacement
disk changes
network
quotas
zones
```

Do not assume cloud maintenance is transparent to Redis.

------------------------------------------------------------------------

# Part 54 --- Access Operations

## 56. Maintain

Review:

```text
human users
service identities
automation identities
admin roles
stale access
```

------------------------------------------------------------------------

# Part 55 --- Access Review Runbook

## 57. Procedure

```text
1. Collect authorized identity and role metadata without secrets.
2. Map identity to owner.
3. Verify business need.
4. Verify dependencies and approvals before revoking stale access.
5. Validate least privilege.
6. Review admin access.
7. Review automation credentials.
8. Test required service access.
9. Record approval/evidence.
10. Schedule next review.
```

------------------------------------------------------------------------

# Part 56 --- Secret Lifecycle

## 58. Track

For each credential:

```text
owner
storage
rotation cadence
expiry if applicable
consumers
last rotation
```

------------------------------------------------------------------------

# Part 57 --- Secret Rotation Runbook

## 59. Procedure

```text
1. Identify consumers.
2. Generate/obtain new credential.
3. Update approved secret store.
4. Deploy/reload consumers safely.
5. Verify new credential.
6. Monitor errors.
7. Revoke old credential.
8. Revalidate.
9. Record evidence.
10. Update lifecycle record.
```

When supported, stage the replacement alongside the old identity and test a fresh canary connection. Existing pools can conceal a failed rotation. Before revocation confirm all consumers have moved. Afterwards verify that the retired credential fails on a new connection. If overlap is unavailable, use a tested coordinated cutover.

------------------------------------------------------------------------

# Part 58 --- Certificate Lifecycle

## 60. Track

Monitor:

```text
issuer
subject/SAN
expiry
trust chain
owner
rotation process
```

------------------------------------------------------------------------

# Part 59 --- Certificate Rotation Runbook

## 61. Procedure

```text
1. Confirm certificate scope.
2. Validate new certificate.
3. Confirm client trust.
4. Deploy using supported procedure.
5. Verify TLS.
6. Verify application reconnect.
7. Monitor auth/TLS errors.
8. Retire old certificate.
9. Validate monitoring.
10. Record evidence.
```

Map client-facing, management and internode certificates separately. Verify the full trust chain and expected DNS name on a fresh connection to each affected listener. For a CA change, coordinate client trust rollout before switching the server chain. Retire old trust only after validating all consumers.

------------------------------------------------------------------------

# Part 60 --- Monitoring Operations

## 62. Maintain the Monitoring

Monitor:

```text
scrape/collection health
dashboard freshness
alert delivery
notification routing
```

Monitoring failure is itself an operational risk.

Compare the latest sample timestamp with the expected scrape cadence. Check an independent application signal if the collector stops. Verify a controlled test alert reaches its owner and resolves. A flat dashboard without new samples is UNKNOWN.

------------------------------------------------------------------------

# Part 61 --- Alert Hygiene

## 63. Review

Classify alerts as:

```text
actionable
noisy
duplicate
stale
missing
```

Do not normalize permanent alert noise.

------------------------------------------------------------------------

# Part 62 --- Alert Response

## 64. Runbook

```text
1. Confirm alert validity.
2. Confirm user impact.
3. Check baseline.
4. Identify affected scope.
5. Follow linked runbook.
6. Escalate if needed.
7. Validate recovery.
8. Record action.
9. Tune alert only with evidence.
10. Close.
```

------------------------------------------------------------------------

# Part 63 --- SLO Review

## 65. Track

Where defined:

```text
availability
latency
error rate
error budget
```

Use SLOs to prioritize reliability work.

------------------------------------------------------------------------

# Part 64 --- Performance Baseline

## 66. Maintain

Keep a known-good baseline:

```text
normal ops/sec
normal P99
normal CPU
normal memory
normal connections
normal network
```

------------------------------------------------------------------------

# Part 65 --- Known Workload Windows

## 67. Document

Examples:

```text
batch
data sync
reporting
month end
campaign
```

Known high-load windows should be visible in operations documentation.

------------------------------------------------------------------------

# Part 66 --- Change Calendar

## 68. Maintain

Record planned:

```text
Redis changes
application deployments
infrastructure maintenance
security rotations
load events
```

This accelerates incident correlation.

------------------------------------------------------------------------

# Part 67 --- Pre-Change Checklist

## 69. Validate

```text
health
capacity
backup
replication
monitoring
rollback
owner
communication
```

------------------------------------------------------------------------

# Part 68 --- Post-Change Checklist

## 70. Validate

```text
application
P99
errors
CPU
memory
connections
replication
persistence
alerts
```

------------------------------------------------------------------------

# Part 69 --- Shift Handoff

## 71. Required for 24x7 Operations

Handoff:

```text
active incidents
degraded conditions
recent changes
open alerts
planned maintenance
capacity risks
vendor cases
```

------------------------------------------------------------------------

# Part 70 --- Handoff Template

## 72. Record

```text
Time:
Outgoing:
Incoming:
Service health:
Active incidents:
Open alerts:
Recent changes:
Planned changes:
Capacity risks:
Backup/recovery:
Vendor cases:
Actions due:
```

------------------------------------------------------------------------

# Part 71 --- Incident Handoff

## 73. Never Transfer Only the Ticket

Transfer:

```text
impact
timeline
current hypothesis
mitigations
current metrics
next action
decision owner
```

Record the incoming operator’s explicit acknowledgement and UTC transfer time. Keep the current owner responsible until acceptance. If no one accepts, invoke the on-call escalation route. Carry over any temporary mitigation with its expiry and reversal conditions.

------------------------------------------------------------------------

# Part 72 --- Vendor Case Operations

## 74. Track

For every active vendor case:

```text
case ID
severity
owner
current state
evidence sent
vendor response
next action
```

------------------------------------------------------------------------

# Part 73 --- Vendor Escalation Runbook

## 75. Procedure

```text
1. Confirm internal evidence.
2. Capture version/topology.
3. Build timeline.
4. Capture metrics/logs.
5. Redact secrets.
6. State actions already taken.
7. State current impact.
8. Ask specific question.
9. Assign internal owner.
10. Track response/action.
```

A Redis Software support package may include cluster configuration and logs. Treat it as sensitive. Share only approved evidence via the authorized support channel. Exclude passwords, tokens, key contents and customer identifiers from routine tickets.

------------------------------------------------------------------------

# Part 74 --- Operational Evidence

## 76. Retain

As required:

```text
health reviews
capacity reviews
restore tests
failover tests
access reviews
certificate rotations
changes
incidents
RCA actions
```

------------------------------------------------------------------------

# Part 75 --- Risk Register

## 77. Track

Examples:

```text
capacity shortfall
untested restore
unsupported version
certificate expiry
monitoring gap
runbook gap
```

------------------------------------------------------------------------

# Part 76 --- Risk Record

## 78. Template

```text
Risk:
Impact:
Likelihood:
Evidence:
Mitigation:
Owner:
Due date:
Residual risk:
Status:
```

------------------------------------------------------------------------

# Part 77 --- Technical Debt

## 79. Separate but Visible

Operational debt may include:

```text
manual process
missing automation
outdated client
weak dashboard
old topology
temporary workaround
```

------------------------------------------------------------------------

# Part 78 --- Operational Automation

## 80. Good Candidates

Automate repetitive evidence collection such as:

```text
inventory
backup-age check
certificate-expiry check
capacity trend
health report
```

Keep destructive actions gated.

------------------------------------------------------------------------

# Part 79 --- Automation Failure

## 81. Principle

Automation must fail safely.

A failed health-report job must not modify production Redis.

Use a read-only identity, fixed target allowlist, bounded request timeouts and an independent job heartbeat. Publish the last successful sample time. If a check fails, retain the prior result with its original timestamp and display UNKNOWN for the current observation. Keep known unresolved failures open.

------------------------------------------------------------------------

# Part 80 --- Documentation Lifecycle

## 82. Review

Update runbooks after:

```text
incident
platform upgrade
topology change
client change
failed drill
```

------------------------------------------------------------------------

# Part 81 --- Runbook Catalog

## 83. Minimum Catalog

Maintain runbooks for:

```text
01 health check
02 high latency
03 high CPU
04 memory pressure
05 connection exhaustion
06 hot key/shard
07 replication issue
08 failover
09 node failure
10 backup failure
11 restore
12 persistence issue
13 network/DNS
14 TLS/auth
15 certificate rotation
16 secret rotation
17 scaling
18 maintenance
19 incident start
20 vendor escalation
```

Add workload-specific runbooks as needed.

Use section 105 for routine review, sections 47 and 49 for backup failure and restore, sections 51–55 for failover and maintenance, and sections 57–61 for identity and TLS operations. For an active incident use Chapter 49. The twenty entries above are a coverage inventory. Link each one to its deployment-specific procedure, owner, tested release and latest exercise record.

------------------------------------------------------------------------

# Part 82 --- Runbook Metadata

## 84. Each Runbook

Include:

```text
owner
last reviewed
scope
risk
prerequisites
procedure
validation
rollback
escalation
```

------------------------------------------------------------------------

# Part 83 --- Runbook Test Cadence

## 85. Exercise

High-risk recovery runbooks should be exercised periodically based on
service criticality.

A stale runbook is an untested assumption.

------------------------------------------------------------------------

# Part 84 --- Daily Operations Lab

## 86. Perform

Start with the synthetic evidence below. No connection is required. Record the UTC review time, database UID, criterion, result, owner and next action.

| Evidence at 12:00 UTC | Example criterion | Decision |
|---|---|---|
| Client p99 of 75 ms over 12,000 requests | At most 100 ms over at least 10,000 requests | PASS for this latency check |
| Last shard sample at 11:40 | At most five minutes old | UNKNOWN. Investigate collection and hold maintenance. |
| Latest complete recovery point at 10:50 | Backup-based RPO of 60 minutes | FAIL. Escalate under section 47. |

For live exercises use only an approved isolated test environment with synthetic data, a recovery owner, agreed stop limits and a reset plan. Mark unperformed drills pending. An offline result cannot establish production readiness.

------------------------------------------------------------------------

# Part 85 --- Lab: Weekly Review

## 87. Compare

Use at least seven days of available test/representative metrics.

Identify:

```text
one trend
one risk
one action
```

------------------------------------------------------------------------

# Part 86 --- Lab: Capacity Review

## 88. Calculate

Produce:

```text
current dataset
growth
30-day forecast
90-day forecast
failure headroom
```

**Worked example.** The primary dataset rose from 90 GiB to 120 GiB over 30 days. With constant linear growth of 1 GiB/day, the 30-day projection is 150 GiB and the 90-day projection is 210 GiB. Suppose Chapter 41 sizing establishes a safe primary dataset ceiling of 180 GiB after the required node loss. Remaining margin is 60 GiB today and 30 GiB at day 30. At day 90 the forecast exceeds the limit by 30 GiB.

The limit is reached on day 60. With 21 days for procurement and validation plus seven days of contingency, initiate the change by day 32 at the latest. A new customer launch could move this deadline earlier. Review the assumption weekly and record an accountable owner now.

------------------------------------------------------------------------

# Part 87 --- Lab: Backup Verification

## 89. Record

```text
last successful backup
age
duration
size
destination
```

**Offline exercise.** Suppose a job completed at 11:50 UTC but the latest verified recoverable data cutoff is 10:50. At noon the job completed ten minutes ago, yet the data is 70 minutes old. With a 60-minute backup-based RPO, escalate immediately. This measures potential loss if recovery were needed now. It does not establish that any data has already been lost.

Save the following as `backup50.py` and run it with Python 3. Use synthetic metadata only. The completeness flag represents independent verification of the expected shard files, database identity, accessibility and same-job membership. The timestamps must describe that same verified set. If the latest job is incomplete, report its failure separately and evaluate the last complete set if available.

```python
from datetime import datetime, timedelta, timezone


def recovery_check(now, cutoff, finished, *, complete, rpo_minutes):
    times = (now, cutoff, finished)
    if complete is not True or type(rpo_minutes) is not int or rpo_minutes <= 0:
        return "UNKNOWN"
    if any(type(t) is not datetime or t.utcoffset() is None for t in times):
        return "UNKNOWN"
    now, cutoff, finished = (t.astimezone(timezone.utc) for t in times)
    if not cutoff <= finished <= now:
        return "UNKNOWN"
    age = now - cutoff
    if age.total_seconds() > rpo_minutes * 60:
        return "FAIL"
    return "PASS"


if __name__ == "__main__":
    now = datetime(2026, 1, 15, 12, tzinfo=timezone.utc)
    finished = now - timedelta(minutes=10)
    for minutes, complete in [(70, True), (60, True), (20, False)]:
        cutoff = now - timedelta(minutes=minutes)
        print(recovery_check(now, cutoff, finished,
                             complete=complete, rpo_minutes=60))
```

Expected results in order are FAIL, PASS and UNKNOWN. Exactly 60 minutes meets the inclusive age limit at that instant but leaves no margin. Alert early enough to complete remediation before the limit. A PASS covers only age and the supplied metadata. A restore test is still required.

------------------------------------------------------------------------

# Part 88 --- Lab: Restore Drill

## 90. Execute

Restore into an isolated environment and record:

```text
duration
validation
RTO result
```

Use section 49. For example, if disruption begins at 09:00, import finishes at 09:18 and the application passes validation at 09:27, service recovery takes 27 minutes. An RTO of 25 minutes was missed by two minutes.

------------------------------------------------------------------------

# Part 89 --- Lab: Failover Drill

## 91. Execute

Apply the safety limits in section 51 during an approved isolated failover drill.

Measure:

```text
errors
P99
reconnect
recovery
```

------------------------------------------------------------------------

# Part 90 --- Lab: Access Review

## 92. Perform

Use a pre-created disposable lab identity with confirmed ownership and no application dependencies. Record the approved revocation, confirm a fresh connection is denied and verify that the intended control client still works. Stop on any unexpected dependency.

------------------------------------------------------------------------

# Part 91 --- Lab: Secret Rotation

## 93. Perform

Rotate a disposable lab credential and verify the application reconnects
successfully.

------------------------------------------------------------------------

# Part 92 --- Lab: Certificate Check

## 94. Inspect

Record:

```text
expiry
issuer
SAN
trust
```

Do not disable verification to make the test pass.

------------------------------------------------------------------------

# Part 93 --- Lab: Alert Exercise

## 95. Trigger

Use a safe test condition.

Verify:

```text
alert
routing
owner
runbook
recovery
```

------------------------------------------------------------------------

# Part 94 --- Lab: Shift Handoff

## 96. Simulate

Create a handoff containing:

```text
one open alert
one recent change
one planned maintenance
one capacity risk
```

Have another engineer follow it without verbal context.

**Example handoff at 12:00 UTC.** Database 50 has a recovery point 70 minutes old against a 60-minute objective. The backup alert remains open. The monitoring collector changed at 11:35 and shard samples stopped at 11:40. The cause is under investigation. Hold the 13:00 maintenance window. The recovery owner will verify backup coverage and the monitoring owner will check collection by 12:15. The primary dataset reaches its forecast limit on day 60. The capacity owner must start expansion by day 32. Record who accepts each action and when.

------------------------------------------------------------------------

# Part 95 --- Lab: Runbook Exercise

## 97. Test

Walk through one recovery procedure against a disposable target with a second responder. Stop at a missing prerequisite, an unsafe instruction or a mismatch between the runbook and installed version. Correct the procedure, have another responder retest it and attach the results.

------------------------------------------------------------------------

# Part 96 --- Failure Injection

## 98. Ten Day-2 Scenarios

1.  Backup has not succeeded within expected window.
2.  Memory growth accelerates unexpectedly.
3.  One shard becomes CPU hot.
4.  Connection count doubles after application autoscaling.
5.  Replica synchronization repeatedly restarts.
6.  Certificate approaches expiry.
7.  Stale privileged account is discovered.
8.  Planned node maintenance occurs during elevated traffic.
9.  Monitoring stops collecting Redis metrics.
10. Shift handoff misses an active capacity risk.

For each record:

```text
detection
owner
runbook
mitigation
validation
preventive action
```

Start with a tabletop review. Simulate missing telemetry, an expiry warning or a failed backup with synthetic records. For high load, resynchronization or maintenance use a recorded trace unless the approved isolated environment can enforce resource and time limits. Never impair production monitoring or remove a real account to create a drill.

------------------------------------------------------------------------

# Part 97 --- Troubleshooting Day-2 Operations

## 99. Daily Check Always Green

Question whether the check is measuring real health or simply recording
status.

------------------------------------------------------------------------

# Part 98 --- Backup Alert Repeats

## 100. Do Not Normalize

Find the underlying failure.

Repeated acknowledgment is not remediation.

------------------------------------------------------------------------

# Part 99 --- Capacity Review Has No Actions

## 101. Improve

Every forecasted risk should have:

```text
owner
decision date
scaling lead time
```

------------------------------------------------------------------------

# Part 100 --- Runbook Does Not Match Reality

## 102. Fix Immediately

Update it after the exercise/change.

Do not leave known-bad instructions in the operational handbook.

------------------------------------------------------------------------

# Part 101 --- Too Many Manual Checks

## 103. Automate Evidence

Automate read-only checks first.

Keep risky mutation behind explicit approval.

------------------------------------------------------------------------

# Part 102 --- No Clear Owner

## 104. Escalate Governance Gap

An unowned production database is an operational risk.

------------------------------------------------------------------------

# Part 103 --- Runbook 1: Daily Redis Health Check

## 105. Procedure

```text
1. Check availability/errors.
2. Check P95/P99.
3. Check traffic.
4. Check CPU/shards.
5. Check memory/evictions.
6. Check connections/network.
7. Check replication/persistence.
8. Check backup.
9. Check alerts/infrastructure.
10. Record risks/actions.
```

------------------------------------------------------------------------

# Part 104 --- Runbook 2: Weekly Operational Review

## 106. Procedure

```text
1. Review SLO.
2. Review peak workload.
3. Review capacity trend.
4. Review shard skew.
5. Review client behavior.
6. Review replication events.
7. Review backup.
8. Review incidents/changes.
9. Review open risks.
10. Assign actions.
```

------------------------------------------------------------------------

# Part 105 --- Runbook 3: Monthly Capacity Review

## 107. Procedure

```text
1. Capture current peak.
2. Calculate growth.
3. Build 30/90-day forecast.
4. Review N-1 capacity.
5. Review zone/selected N-2 where required.
6. Review planned workload.
7. Compare scale options.
8. Confirm lead time.
9. Assign action.
10. Store evidence.
```

------------------------------------------------------------------------

# Part 106 --- Runbook 4: Operational Handoff

## 108. Procedure

```text
1. State current health.
2. List active incidents.
3. List open alerts.
4. List recent changes.
5. List planned changes.
6. List capacity risks.
7. State backup/recovery status.
8. List vendor cases.
9. Assign next actions.
10. Confirm incoming owner.
```

------------------------------------------------------------------------

# Part 107 --- Runbook 5: Quarterly Reliability Review

## 109. Procedure

```text
1. Review restore evidence.
2. Review failover evidence.
3. Review access.
4. Review secret lifecycle.
5. Review certificate lifecycle.
6. Review DR readiness.
7. Review runbook exercises.
8. Review recurring incidents.
9. Review technical debt.
10. Assign reliability actions.
```

------------------------------------------------------------------------

# Part 108 --- Runbook 6: Production Database Retirement

## 110. Procedure

```text
1. Apply section 45 target, approval and ownership checks.
2. Verify application dependencies.
3. Verify traffic/use.
4. Confirm retention requirements.
5. Stop clients safely.
6. Observe for unexpected access.
7. Capture required recovery evidence.
8. Recheck the cluster and UID independently before approved removal.
9. Verify removal and service health before retiring dedicated integrations.
10. Update inventory.
```

------------------------------------------------------------------------

# Part 109 --- Runbook 7: Day-2 Risk Escalation

## 111. Procedure

```text
1. Describe risk.
2. Capture evidence.
3. Quantify impact.
4. Identify deadline.
5. Identify owner.
6. Define mitigation.
7. Escalate based on criticality.
8. Track decision.
9. Validate remediation.
10. Close with evidence.
```

------------------------------------------------------------------------

# Part 110 --- Daily Checklist

## 112. Production

-   [ ] Availability healthy.
-   [ ] P95/P99 reviewed.
-   [ ] Error rate reviewed.
-   [ ] Traffic reviewed.
-   [ ] CPU reviewed.
-   [ ] Per-shard behavior reviewed.
-   [ ] Memory/headroom reviewed.
-   [ ] Evictions reviewed.
-   [ ] Connections reviewed.
-   [ ] Network reviewed.
-   [ ] Replication healthy.
-   [ ] Persistence healthy.
-   [ ] Backup current.
-   [ ] Alerts reviewed.
-   [ ] Infrastructure healthy.
-   [ ] Recent changes reviewed.
-   [ ] Risks/actions recorded.

------------------------------------------------------------------------

# Part 111 --- Weekly Checklist

## 113. Production

-   [ ] SLO reviewed.
-   [ ] Peak workload reviewed.
-   [ ] Capacity trend reviewed.
-   [ ] Dataset growth reviewed.
-   [ ] Shard skew reviewed.
-   [ ] Hot keys reviewed where applicable.
-   [ ] Eviction trend reviewed.
-   [ ] Client retry/timeout trend reviewed.
-   [ ] Replication events reviewed.
-   [ ] Backup trend reviewed.
-   [ ] Incidents reviewed.
-   [ ] Changes reviewed.
-   [ ] Open risks reviewed.
-   [ ] Actions assigned.

------------------------------------------------------------------------

# Part 112 --- Monthly Checklist

## 114. Production

-   [ ] 30-day growth calculated.
-   [ ] 90-day forecast updated.
-   [ ] CPU capacity reviewed.
-   [ ] Memory capacity reviewed.
-   [ ] Connection capacity reviewed.
-   [ ] Network capacity reviewed.
-   [ ] N-1 reviewed.
-   [ ] Zone-failure requirement reviewed.
-   [ ] Selected N-2 requirement reviewed.
-   [ ] Upcoming business events reviewed.
-   [ ] Scaling lead time reviewed.
-   [ ] Cost/capacity tradeoff reviewed.
-   [ ] Risk register updated.

------------------------------------------------------------------------

# Part 113 --- Quarterly Checklist

## 115. Production

-   [ ] Restore evidence reviewed.
-   [ ] Failover evidence reviewed.
-   [ ] Access reviewed.
-   [ ] Privileged access reviewed.
-   [ ] Secret lifecycle reviewed.
-   [ ] Certificate expiry/rotation reviewed.
-   [ ] DR readiness reviewed where required.
-   [ ] Runbooks exercised.
-   [ ] Vendor/support readiness reviewed.
-   [ ] Incident trends reviewed.
-   [ ] Technical debt reviewed.
-   [ ] Documentation reviewed.

------------------------------------------------------------------------

# Part 114 --- Production Acceptance Checklist

## 116. Day-2 Operations

-   [ ] Production inventory exists.
-   [ ] Owners assigned.
-   [ ] Service criticality recorded.
-   [ ] RPO/RTO recorded.
-   [ ] Dashboards linked.
-   [ ] Runbooks linked.
-   [ ] Daily health process defined.
-   [ ] Weekly review defined.
-   [ ] Monthly capacity review defined.
-   [ ] Quarterly reliability review defined.
-   [ ] Availability checked.
-   [ ] P95/P99 checked.
-   [ ] CPU/shard health checked.
-   [ ] Memory/evictions checked.
-   [ ] Connections/network checked.
-   [ ] Replication checked.
-   [ ] Persistence checked.
-   [ ] Backup checked.
-   [ ] Infrastructure checked.
-   [ ] Capacity forecast maintained.
-   [ ] Business events included.
-   [ ] Database provisioning process defined.
-   [ ] Database retirement process defined.
-   [ ] Backup failure runbook tested.
-   [ ] Restore drill completed.
-   [ ] Failover drill completed.
-   [ ] Node maintenance runbook tested.
-   [ ] Kubernetes/cloud procedures documented where applicable.
-   [ ] Access review performed.
-   [ ] Secret rotation tested.
-   [ ] Certificate rotation tested.
-   [ ] Monitoring health monitored.
-   [ ] Alert hygiene reviewed.
-   [ ] SLO review established.
-   [ ] Performance baseline maintained.
-   [ ] Change calendar maintained.
-   [ ] Pre/post-change checks defined.
-   [ ] Shift handoff defined.
-   [ ] Incident handoff defined.
-   [ ] Vendor cases tracked.
-   [ ] Operational evidence retained.
-   [ ] Risk register maintained.
-   [ ] Technical debt visible.
-   [ ] Safe automation used.
-   [ ] Runbook catalog maintained.
-   [ ] Runbook metadata current.
-   [ ] Runbooks exercised.
-   [ ] Ten day-2 failure scenarios exercised.
-   [ ] Seven day-2 runbooks reviewed.

------------------------------------------------------------------------

# Knowledge Validation

## 117. Questions

1.  Why is day-2 operations as important as initial deployment?
2.  What belongs in a production Redis inventory?
3.  Why must every database have owners?
4.  What should a daily health check cover?
5.  Why review P99 rather than only average latency?
6.  Why can cluster CPU hide a hot shard?
7.  What does increasing eviction rate indicate?
8.  Why review connection churn?
9.  Why verify backup every day?
10. What is the purpose of weekly operational review?
11. Why review client retries and pool wait?
12. What belongs in monthly capacity review?
13. Why include failure capacity in monthly review?
14. Why look ahead for business events?
15. Why test restore periodically?
16. Why run failover under load?
17. What should be checked before node maintenance?
18. Why review stale access?
19. Why test secret rotation before an emergency?
20. Why monitor certificate expiry?
21. Why monitor the monitoring system itself?
22. What is alert hygiene?
23. Why maintain a known-good performance baseline?
24. Why maintain a change calendar?
25. What belongs in a shift handoff?
26. Why retain operational evidence?
27. What belongs in an operational risk record?
28. Why should read-only checks be automated before risky changes?
29. Why must runbooks be exercised periodically?
30. What must pass before Redis day-2 operations are considered
    production-ready?

------------------------------------------------------------------------

# Hands-On Acceptance Checklist

## 118. Lab Completion

-   [ ] Completed daily health record.
-   [ ] Completed weekly operational review.
-   [ ] Completed monthly capacity review.
-   [ ] Created 30/90-day forecast.
-   [ ] Verified backup.
-   [ ] Completed restore drill.
-   [ ] Completed failover drill.
-   [ ] Reviewed HA readiness.
-   [ ] Completed access review.
-   [ ] Rotated lab secret.
-   [ ] Inspected certificate lifecycle.
-   [ ] Triggered and handled test alert.
-   [ ] Completed shift handoff.
-   [ ] Exercised a recovery runbook.
-   [ ] Reviewed operational risk.
-   [ ] Exercised ten day-2 scenarios.
-   [ ] Reviewed seven operational runbooks.
-   [ ] Completed daily checklist.
-   [ ] Completed weekly checklist.
-   [ ] Completed monthly checklist.
-   [ ] Completed quarterly checklist.
-   [ ] Completed production acceptance checklist.

------------------------------------------------------------------------

# 119. Lab Cleanup

The offline exercises create no Redis resources. After a live drill, stop test loads, reverse temporary fault conditions and verify normal routing, alert delivery and replica health. Compare the resource inventory with the approved lab manifest.

Let expiring synthetic markers age out. Investigate unexpected persistent keys with their owner. Avoid unscoped key discovery and bulk deletion. Remove only approved disposable identities, secrets, alerts and dashboards. Apply section 45 before retiring a restore target. Preserve redacted evidence and document unresolved risks.

------------------------------------------------------------------------

# 120. Key Takeaways

1.  Redis reliability depends on disciplined day-2 operations after
    deployment.
2.  Operational health should be measured, not assumed.
3.  Daily checks detect immediate degradation.
4.  Weekly reviews identify patterns and recurring risks.
5.  Monthly reviews connect growth with capacity and change lead time.
6.  Periodic reliability reviews validate restore, failover, access,
    secrets, and certificates.
7.  Every production database requires clear ownership.
8.  Backups should be checked continuously and restores tested
    periodically.
9.  HA readiness includes failure-domain placement, capacity, and client
    reconnect behavior.
10. Maintenance requires prechecks, failure headroom, and
    post-validation.
11. Access reviews reduce stale privilege.
12. Secret and certificate rotation should be rehearsed before
    emergencies.
13. Monitoring itself must be monitored.
14. Noisy alerts should be corrected rather than normalized.
15. Known-good baselines accelerate incident diagnosis.
16. A change calendar improves correlation during incidents.
17. Operational handoffs must transfer context, not only tickets.
18. Vendor escalations require evidence and internal ownership.
19. Operational evidence supports audits, RCA, and reliability
    decisions.
20. Capacity, recovery, security, and monitoring risks belong in a
    visible risk register.
21. Safe read-only operational checks are good automation candidates.
22. Destructive automation should remain strongly gated.
23. Runbooks require owners, validation, rollback, and escalation paths.
24. A runbook that has never been exercised is an assumption.
25. Day-2 operations should be a repeatable production engineering
    system rather than tribal knowledge.

------------------------------------------------------------------------

# 121. References

Validate exact Redis Enterprise operational commands and procedures
against the deployed Redis Enterprise version and official vendor
documentation.

- [Redis Software monitoring](https://redis.io/docs/latest/operate/rs/monitoring/)
- [rladmin status](https://redis.io/docs/latest/operate/rs/references/cli-utilities/rladmin/status/)
- [Database memory limits](https://redis.io/docs/latest/operate/rs/databases/memory-performance/memory-limit/)
- [Database replication](https://redis.io/docs/latest/operate/rs/databases/durability-ha/replication/)
- [Scheduled backups and shard files](https://redis.io/docs/latest/operate/rs/databases/import-export/schedule-backups/)
- [Import and destination data loss](https://redis.io/docs/latest/operate/rs/databases/import-export/import-data/)
- [Database deletion](https://redis.io/docs/latest/operate/rs/databases/delete/)
- [Database-only roles](https://redis.io/docs/latest/operate/rs/security/access-control/create-db-roles/)
- [Encryption in Redis Software](https://redis.io/docs/latest/operate/rs/security/encryption/)
- [Support package contents](https://redis.io/docs/latest/operate/rs/installing-upgrading/creating-support-package/)
- [Kubernetes node drain](https://kubernetes.io/docs/tasks/administer-cluster/safely-drain-node/)
- [Google SRE Workbook — Implementing SLOs](https://sre.google/workbook/implementing-slos/)

# Next Chapter

[Chapter 51 — Redis Enterprise End-to-End Production Engineering Project](./51-redis-enterprise-end-to-end-production-engineering-project.md)

Chapter 51 will combine the full tutorial track into a single capstone
project:

-   architecture
-   database design
-   caching/application patterns
-   Streams/event workloads
-   persistence
-   HA
-   backup/restore
-   security
-   observability
-   capacity
-   Kubernetes/cloud infrastructure
-   automation/IaC
-   production readiness
-   incident simulation
-   day-2 operations
-   final acceptance
