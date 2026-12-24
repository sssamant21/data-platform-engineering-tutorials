# Chapter 66 — Redis Enterprise Active-Active Operations, Monitoring & Failure Recovery

[← Previous · 65](65-redis-enterprise-active-active-crdt-semantics-conflict-engineering.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 67 →](67-redis-enterprise-active-active-regional-cutover-rejoin-failback-engineering.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 11 — Advanced Kubernetes, Active-Active & Platform Engineering\
**Level:** Advanced → Production Multi-Region Operations & Recovery
Engineering\
**Audience:** SREs, DBREs, Platform Engineers, Redis Administrators,
Kubernetes Administrators, Cloud Engineers, Network Engineers\
**Lab type:** Active-Active topology operations, regional monitoring,
RERC/REAADB health, WAN degradation, replication recovery, capacity,
maintenance, certificates, credentials, incident response, failure
injection, troubleshooting, runbooks, and production acceptance

---

# 1. Objective

[Chapter 65](65-redis-enterprise-active-active-crdt-semantics-conflict-engineering.md) explains conflict resolution.
Here the incident begins with two responsive regional databases and a
missing update. Trace three independent signals before changing routing.
Can clients use their local instance? Are the participating instances
synchronizing? Can an application observe the expected changes across sites?

By the end of this chapter, you should be able to:

-   inventory Active-Active topology.
-   monitor RERC and REAADB resources.
-   establish regional health dashboards.
-   detect WAN and replication degradation.
-   distinguish local health from global health.
-   manage replication backlog recovery.
-   validate regional capacity.
-   coordinate maintenance safely.
-   troubleshoot certificates and credentials.
-   operate through region/network failures.
-   recover and validate a returning region.
-   perform controlled failure drills.
-   execute production runbooks and acceptance gates.

---

# 2. Core Production Principle

An Active-Active database can be:

``` text
locally healthy
```

while the multi-region system is:

``` text
globally degraded
```

For example:

``` text
Region A local reads/writes = healthy
Region B local reads/writes = healthy
A <-> B replication path = broken
```

Both applications may appear healthy while divergence grows.

Therefore monitor local and global state separately.

---

# Part 1 — Operational Topology

## 3. Inventory

Map each Redis Enterprise cluster (REC) to its Kubernetes context and namespace. Record every Redis Enterprise remote cluster (RERC) object, including the one representing the local REC. A Redis Enterprise Active-Active database (REAADB) references participating RERC names. Record the expected membership and database GUID before an incident.

Document:

``` text
participating regions
Kubernetes clusters
REC resources
RERC resources
REAADB resources
Redis versions
Operator versions
regional endpoints
WAN paths
traffic routing
security/trust
```

---

# Part 2 — Topology Diagram

## 4. Maintain

| Path | Evidence to collect | Responsible team |
| --- | --- | --- |
| Application to regional database | DNS, pool destination, verified TLS, command latency | Application and network teams |
| Operator to participating REC | RERC identity, status, access and events | Platform team |
| Database instance to peer | Replication status, syncer metrics, WAN path and visibility | DBRE and network teams |
| Traffic steering | Regional weights, health checks and fallback capacity | Service owner |

Confirm local ownership. Each path can fail independently.

---

# Part 3 — Resource Discovery

## 5. Kubernetes

Use one read-only Bash session per site. Verify the approved kubeconfig
context, API server and namespace inventory first. Set CTX, RERC_NS,
AA_NS and AA_NAME to the actual context, RERC namespace, REAADB namespace
and database resource name. Stop on unexpected errors. Repeat discovery
in each cluster and record any scope or permission gaps.

```bash
: "${CTX:?approved context}" "${RERC_NS:?RERC namespace}"
: "${AA_NS:?REAADB namespace}" "${AA_NAME:?REAADB name}"
k() { kubectl --context="${CTX:?}" --request-timeout=20s "$@"; }
rerc=redisenterpriseremoteclusters.app.redislabs.com
aa=redisenterpriseactiveactivedatabases.app.redislabs.com
k api-resources --api-group=app.redislabs.com
k explain redisenterpriseremoteclusters.status --api-version=app.redislabs.com/v1alpha1
k explain redisenterpriseactiveactivedatabases.status --api-version=app.redislabs.com/v1alpha1
```

The examples use the documented v1alpha1 schema. Substitute the served
version where necessary and verify the fields before interpreting them.

---

# Part 4 — RERC Health

## 6. Inspect

```bash
k get "$rerc" -n "${RERC_NS:?}" -o 'custom-columns=NAME:.metadata.name,REC:.spec.recName,NS:.spec.recNamespace,LOCAL:.status.local,SPEC:.status.specStatus,STATE:.status.status'
```

Match each row against the expected REC identity and the local flag.
The documented healthy example shows `Active` and `Valid`. A missing
row or blank field is inconclusive. Investigate namespace scope, Operator
health, remote API reachability and authentication before changing trust.

---

# Part 5 — REAADB Health

## 7. Inspect

```bash
k get "$aa" "${AA_NAME:?}" -n "${AA_NS:?}" -o 'custom-columns=GUID:.status.guid,EXPECTED:.spec.participatingClusters[*].name,SPEC:.status.specStatus,DB:.status.status,LINK:.status.replicationStatus'
k get "$aa" "$AA_NAME" -n "$AA_NS" -o 'jsonpath={range .status.participatingClusters[*]}{.name}{" "}{.replicationStatus}{"\n"}{end}'
k get events -n "$AA_NS" --sort-by=.metadata.creationTimestamp
```

Compare the declared and reported participants with the inventory.
The documented database state `active` excludes replication link health.
Inspect overall and per-participant `replicationStatus` (`up` or `down`).
A missing participant or stale status requires investigation. Even an
`up` link needs visibility checks. Event creation times order event
objects, which can aggregate later occurrences. Redact event details.

---

# Part 6 — Local Database Health

## 8. Per Region

Monitor:

``` text
availability
latency
CPU
memory
connections
shard/node state
persistence
local errors
```

---

# Part 7 — Global Health

## 9. Across Regions

Compare both directions for each site pair. With three regions there are six directed visibility checks. A successful A-to-B observation says nothing about B-to-A or the paths to C.

Monitor:

``` text
remote relationship state
Active-Active state
replication connectivity
sync/convergence indicators
WAN
regional application health
```

---

# Part 8 — Health Matrix

## 10. Example

| Region A | Region B | Replication | Decision |
| --- | --- | --- | --- |
| Healthy | Healthy | Up | Verify visibility and application checks |
| Healthy | Healthy | Down | Assess write conflicts and investigate both directions |
| Healthy | Down | Unavailable | Apply the regional outage policy |
| Degraded | Healthy | Up | Investigate local load and dependencies |
| Healthy | Healthy | Recovering | Hold further maintenance and traffic increases |
| Healthy | Healthy | Unknown | Restore telemetry and verify independently |

---

# Part 9 — Regional Labels

## 11. Observability

Keep the source and destination distinct. Prefer stable, bounded labels for site, database and environment. Keep unique probe IDs in restricted logs to avoid unbounded metric cardinality.

Every metric/log/trace should identify:

``` text
region
cluster
database
application
environment
```

where practical.

---

# Part 10 — Dashboard Layers

## 12. Build Four Views

``` text
1. application per region
2. Redis per region
3. Active-Active replication
4. WAN/infrastructure
```

---

# Part 11 — Application Dashboard

## 13. Track

Per region:

``` text
request rate
P50/P95/P99
error rate
Redis timeout rate
retry rate
connection errors
business success rate
```

---

# Part 12 — Redis Dashboard

## 14. Track

Per participating database:

``` text
database availability
command latency
CPU
memory
connections
throughput
persistence
node/shard health
```

---

# Part 13 — Active-Active Dashboard

## 15. Track

Verify the metrics endpoint version and actual series on each deployment.
Use these Prometheus selectors as starting points. Filter by the real job,
cluster and database labels on your scrape targets. Keep each series visible.

```promql
database_syncer_current_status{syncer_type="crdt"} != 0
```

For a legacy v1 endpoint, the equivalent investigation filter is:

```promql
bdb_crdt_syncer_status != 0
```

Both references use zero for in-sync. The Redis v2 metric reference
describes 1 as out of sync, while the migration guide maps 1 to syncing
and 2 to out of sync. Check the exporter HELP text and a controlled
transition for the installed build before assigning severity by code.
The queries return only nonzero samples. Empty results can also mean a
missing scrape or an incorrect selector. Verify scrape health and compare
expected series against inventory before declaring success.

For deeper diagnosis, use supported shard-level `INFO CRDT` telemetry.
Compare changes in `crdt_sync_full` and `crdt_sync_partial_ok` with
connection events. Account for restarts. These are synchronization counts
and cannot measure the number of outstanding business writes.

---

# Part 14 — WAN Dashboard

## 16. Track

Between each participating region pair:

``` text
latency
packet loss
jitter
bandwidth
availability
retransmissions where available
```

---

# Part 15 — Normal Baseline

## 17. Capture

During healthy operation:

``` text
local P99
cross-region network RTT
write throughput
replication traffic
CPU
memory
network bandwidth
```

A baseline helps identify abnormal recovery.

---

# Part 16 — Alerting Strategy

## 18. Avoid One Alert

For each alert define the owner, scope, evaluation window and recovery condition. Page immediately on confirmed critical workflow failure. For sustained nonzero syncer status, inspect the affected link and visibility budget. Alert separately on scrape failure or missing expected participants. Suppress duplicate notifications without suppressing underlying evidence.

Separate alerts for:

``` text
local Redis outage
remote relationship failure
Active-Active degradation
WAN degradation
replication recovery
capacity pressure
certificate expiry
```

---

# Part 17 — Local Healthy / Global Broken

## 19. Dangerous Case

If local reads pass but only A-to-B probes time out, verify probe routing, ACLs and timeouts, then compare the receiving site’s link and syncer evidence. Test the reverse direction separately. Avoid shifting all traffic merely because one monitoring path is broken.

This condition can be quiet:

``` text
applications succeed locally
replication is broken
```

It requires direct monitoring of Active-Active health.

---

# Part 18 — WAN Latency Increase

## 20. Effect

Higher WAN latency can increase cross-region propagation time and
recovery time.

Local command latency may remain normal.

---

# Part 19 — Packet Loss

## 21. Effect

Packet loss can cause:

``` text
retransmissions
reduced effective throughput
connection instability
slower replication recovery
```

---

# Part 20 — WAN Bandwidth Saturation

## 22. Effect

If write/replication traffic approaches available WAN bandwidth:

``` text
replication recovery slows
backlog may grow
application cross-region visibility degrades
```

---

# Part 21 — Replication Backlog

## 23. Concept

Distinguish **retained replication history** from **unapplied work**.
The backlog buffer retains operations that may already have reached the
peer. Buffer capacity or utilization alone cannot tell you how much
work that peer still needs.

A compatible replication history and offset can allow partial replay.
When the needed history is unavailable, a full synchronization may be
necessary. Budget for bulk data transfer and subsequent changes. Check
the actual synchronization mode before estimating recovery.

---

# Part 22 — Recovery Headroom

## 24. Reserve

Each region should have headroom for:

``` text
local application traffic
replication recovery
Redis processing
network transfer
```

Do not size only for normal replication.

---

# Part 23 — Recovery Rate

## 25. Measure

For one direction, compare gross replay throughput with the incoming
rate of new changes on the same basis, for example uncompressed MiB/s.
Subtract new changes once. If measuring the decline of unapplied work
directly, that decline already represents the net drain rate. Avoid
combining compressed WAN bytes, logical dataset size and operation counts.

---

# Part 24 — Recovery ETA

## 26. Estimate

For partial replay, divide estimated outstanding work by net drain
rate. Suppose one path accumulates 3 MiB/s for 120 seconds with no
delivery. Outstanding work is about 360 MiB. After reconnection the
receiver applies 9 MiB/s while new writes continue at 3 MiB/s. The
estimated drain time is 360 / (9 − 3) = 60 seconds.

```python
from math import isfinite

def replay_seconds(pending_mib, applied_mib_s, incoming_mib_s):
    """Estimate partial replay time at constant rates."""
    values = (pending_mib, applied_mib_s, incoming_mib_s)
    if any(not isfinite(x) or x < 0 for x in values):
        raise ValueError("Expected finite nonnegative measurements")
    if pending_mib == 0:
        return 0.0
    drain = applied_mib_s - incoming_mib_s
    return pending_mib / drain if drain > 0 else None

print(replay_seconds(360, 9, 3))  # 60.0
print(replay_seconds(360, 3, 3))  # None
```

`None` means no finite catch-up time at these rates with outstanding
work. Zero means no work pending at this instant. If work is unknown,
report the estimate as unavailable. Recalculate over successive windows.
Exclude full resync, reconnect time and application validation from this
estimate and record them separately.

---

# Part 25 — Application Load During Recovery

## 27. Tradeoff

Heavy local writes can compete with synchronization.

If recovery threatens SLO or convergence objectives, consider approved
traffic/load controls.

---

# Part 26 — Retry Amplification

## 28. Risk

After a write timeout, distinguish the unknown outcome from a confirmed failure. Avoid replaying non-idempotent commands across regions unless a shared authority can enforce a single business effect.

WAN or endpoint instability can trigger client retries.

Uncontrolled retries can add load exactly when capacity is reduced.

Use:

``` text
bounded retries
backoff
jitter
idempotency
```

---

# Part 27 — Regional Capacity

## 29. Normal State

Record per region:

``` text
CPU
memory
storage
network
connections
database capacity
```

---

# Part 28 — Failure-State Capacity

## 30. More Important

Ask:

``` text
Can Region B handle traffic from Region A?
```

if the traffic design shifts application load after a regional outage.

---

# Part 29 — Capacity Formula

## 31. Conceptual

Calculate each constrained resource independently. Suppose the surviving
region needs 12 CPU cores for local demand, 8 for shifted traffic and 4
for recovery. At a maximum planned utilization of 75%, it needs at least
(12 + 8 + 4) / 0.75 = 32 usable cores. The 75% ceiling is an example.
Verify representative command mix, peak concurrency and tail latency.

Check memory separately. Each participant already holds its regional
copy of the database. Include local replicas, CRDT metadata, tombstones,
buffers and recovery overhead. Check eviction pressure and write failures
before relying on spare CPU. Model total site loss and a returning peer
catching up under load as separate scenarios.

---

# Part 30 — Traffic Routing

## 32. Inventory

Redis Active-Active does not redirect existing application connections between regions. Test new connection routing and existing pools independently. DNS changes alone may leave long-lived connections pinned to a failed or stale site.

Document:

``` text
DNS/GSLB
load balancers
health checks
routing policy
TTL
regional weights
manual/automatic failover
```

---

# Part 31 — Traffic Health Check

## 33. Design

A health check should reflect the service decision.

Do not route traffic merely because:

``` text
TCP port opens
```

if the application requires more complete health.

Avoid health checks that are so strict they cause unnecessary flapping.

---

# Part 32 — Automatic Failover

## 34. Risk

Automatic regional traffic movement can be fast but can also amplify
transient faults.

Define:

``` text
failure threshold
hold-down
capacity check
recovery policy
```

---

# Part 33 — Manual Failover

## 35. Tradeoff

Manual decisions may reduce false failover but increase response time.

Use the approach aligned with business RTO.

---

# Part 34 — Regional Maintenance

## 36. Before Start

Validate:

``` text
peer regions healthy
Active-Active synchronized
WAN healthy
surviving capacity sufficient
backup/recovery ready
traffic plan ready
```

---

# Part 35 — Maintenance Sequence

## 37. Conceptual

``` text
validate global health
 -> reduce/shift traffic if required
 -> perform regional maintenance
 -> validate local Redis
 -> validate Active-Active synchronization
 -> canary traffic
 -> restore traffic
```

Use exact vendor procedures.

---

# Part 36 — Do Not Maintain Two Regions Simultaneously

## 38. Rule

Avoid overlapping maintenance that removes redundancy unless explicitly
designed and approved.

---

# Part 37 — Version Compatibility

## 39. Multi-Site

Record the approved intermediate combinations for Redis Software, database engine, modules and Operator. Check the release-specific upgrade procedure for every participant. A site-by-site traffic plan does not determine the order of a distributed database upgrade.

Before upgrading one region, verify supported mixed-version state.

Do not assume a rolling regional upgrade is supported simply because
each version is supported individually.

---

# Part 38 — Operator Compatibility

## 40. Kubernetes

Active-Active resources depend on compatible Operator/API behavior
across participating Kubernetes clusters.

Track versions together.

---

# Part 39 — Certificates

## 41. Cross-Region Trust

Certificate problems can break replication relationships.

Inventory:

``` text
certificate
issuer
expiry
trust chain
rotation owner
```

---

# Part 40 — Certificate Expiry Monitoring

## 42. Alert Early

Do not wait until the day of expiry.

Use enough lead time to:

``` text
approve
rotate
validate
rollback/recover
```

---

# Part 41 — Certificate Rotation

## 43. Rehearse

For supported Kubernetes deployments, the Operator propagates updated proxy or syncer certificates from a participating REC to the other clusters. Confirm the installed release supports this behavior and verify the result at every peer. Check client CA trust separately. Never bypass verification to restore a green status.

Test rotation in nonproduction.

Validate:

``` text
local service
remote trust
Active-Active relationship
application connectivity
```

---

# Part 42 — Credentials

## 44. Remote Relationships

Remote-cluster configuration may depend on secrets/credentials.

Monitor and rotate using supported procedures.

---

# Part 43 — Secret Rotation

## 45. Avoid Split Trust

For the documented RERC Secret workflow, changing a participating REC credential requires updating its `redis-enterprise-<rerc-name>` Secret on every participating cluster. Use the approved secret manager, verify each relationship and retire old access according to the supported rotation plan. Keep secret values out of tickets and logs.

A poorly sequenced rotation can leave:

``` text
Region A trusts new credential
Region B still uses old credential
```

Coordinate the transition.

---

# Part 44 — Firewall Changes

## 46. Change Risk

Check the remote management API and database replication paths independently in both directions. Verify advertised hostnames, permitted ports, certificate identity and network policy against the actual deployment. A successful API check cannot establish replication health.

Cross-region replication can break because of:

``` text
firewall
security group
route
NetworkPolicy
load balancer
```

Include Active-Active tests in network changes.

---

# Part 45 — DNS Changes

## 47. Change Risk

If remote endpoints or application routing depend on DNS:

``` text
TTL
resolver cache
record propagation
client behavior
```

must be considered.

---

# Part 46 — Regional Network Partition

## 48. Detection

Indicators may include:

``` text
remote relationship degraded
WAN alarm
replication state change
regional data divergence
```

while local traffic remains healthy.

---

# Part 47 — Partition Incident Priority

## 49. First Question

Determine:

``` text
Are both regions still accepting writes?
```

Then assess business risk based on Chapter 65 conflict semantics.

---

# Part 48 — Write Control During Partition

## 50. Application Decision

If a single writer is required, fence the previous authority at the protected resource before granting ownership elsewhere. A routing preference cannot prevent an isolated writer from committing. When fencing cannot be confirmed, pause the affected workflow under the approved policy.

For some workloads, continuing writes in both regions is correct.

For others, the business may choose to:

``` text
restrict certain operations
assign temporary home region
disable conflict-sensitive workflow
```

This is an application policy, not a generic Redis rule.

---

# Part 49 — Partition Duration

## 51. Track

Record:

``` text
partition start
detection time
business mitigation
network restoration
convergence completion
```

---

# Part 50 — Partition Healing

## 52. Do Not Rush

After network restoration:

``` text
replication recovering
```

is not the same as:

``` text
fully converged and ready
```

---

# Part 51 — Recovery Validation

## 53. Require

1. Match all expected RERC and REAADB identities and check fresh status.
2. Verify links in each direction. Confirm that synchronization completes and lag returns to the agreed baseline under continuing writes.
3. Run fresh directional probes and compare representative business records. Confirm any conflict-sensitive operations with the authoritative system.
4. Verify regional error rates, latency and resource headroom over the agreed observation window.
5. Record the recovery decision and unresolved exposure before resuming traffic or maintenance.

A passing probe covers a sample. It cannot certify every shard or key.
Do not require the retained replication history buffer to empty.

---

# Part 52 — Region Outage

## 54. Scenario

Identify the last confirmed remote visibility point and any acknowledged writes that may still exist only at the failed site. Report unknown exposure explicitly. Compare against the recovery point objective and obtain the designated decision owner’s approval for degraded operation.

If Region A is unavailable:

``` text
Region B database may remain writable
```

but application continuity depends on:

``` text
traffic routing
Region B capacity
credentials
dependencies
```

---

# Part 53 — Dependency Inventory

## 55. Beyond Redis

A region failover can fail because another dependency is regional:

``` text
application service
identity
API
database
message broker
secret system
DNS
```

Include dependency mapping in DR design.

---

# Part 54 — Region Return

## 56. Validate First

Distinguish a returning intact member from a lost or rebuilt cluster. Verify the recorded GUID, membership and data state. If identity or persistent state has changed, keep traffic off and use the release-specific recovery procedure. Do not recreate a participant with the old name and assume its history is intact.

Before returning application traffic:

``` text
Kubernetes healthy
Redis Enterprise healthy
RERC healthy
REAADB healthy
sync complete/healthy
application version correct
certificates correct
capacity healthy
```

---

# Part 55 — Traffic Reintroduction

## 57. Ramp

Use agreed hold times and compare the canary with the surviving region at similar load. If errors, replication health or business checks regress, halt the ramp and return to the last safe weight when capacity permits. Check for residual writes at both sites.

Use:

``` text
canary
partial
full
```

instead of instant full restoration where the traffic system permits.

---

# Part 56 — Flapping Region

## 58. Risk

Repeated:

``` text
up -> down -> up
```

can cause traffic and connection churn.

Use hold-down/stability criteria before restoring full traffic.

---

# Part 57 — Regional Degradation

## 59. Not Full Outage

Examples:

``` text
high P99
packet loss
storage degradation
CPU saturation
```

A degraded region may be worse than a clearly failed one because health
checks may still pass.

---

# Part 58 — Brownout Policy

## 60. Define

Decide when to:

``` text
reduce regional traffic
stop expensive operations
shift traffic
```

based on measured SLOs.

---

# Part 59 — Split Observability

## 61. Avoid

Do not keep each region's dashboards isolated with no global view.

Operators need:

``` text
regional detail
+
global comparison
```

---

# Part 60 — Clock Alignment

## 62. Incident Timelines

Ensure reliable time synchronization so:

``` text
Region A logs
Region B logs
network telemetry
Redis events
```

can be correlated.

---

# Part 61 — Synthetic Probes

## 63. Useful

Where safe, run synthetic checks per region:

``` text
local write/read
cross-region visibility
endpoint TLS
DNS
```

Use isolated keys and low frequency.

---

# Part 62 — Synthetic Key

## 64. Example

Use a dedicated test database and a scoped identity with verified TLS.
Generate a new random run ID for each attempt. Reserve an exact key such
as `tutorial:chapter66:probe:A:RUN_ID` and an independent random marker.
Use no customer data. The following is a command template for the selected
source client, with both placeholders replaced before use.

```text
SET tutorial:chapter66:probe:A:RUN_ID MARKER NX EX 120
```

Require an OK reply. On collision, discard the attempt. On timeout, record
an unknown outcome and avoid replaying the write. The illustrative 120 s
expiry exceeds the 10 s observation window below. Avoid automatic retries
and use a separate key for each direction.

---

# Part 63 — Cross-Region Probe

## 65. Measure

From one runner with a monotonic clock, confirm the actual site behind
each client. Disable transparent regional fallback for these probes.

1. Record the time of the source acknowledgment. Check the local marker and read the exact key with `GET` from the intended remote endpoint.
2. Poll with bounded request timeouts until the marker matches or the deadline expires. For a lab example, poll every 250 ms for at most 10 s. Keep the deadline inclusive of network waits.
3. Record the first matching response time minus the acknowledgment time. A missing key can mean pending propagation or expiry. Classify a wrong marker, a TLS error or a routing error separately.
4. Report timeouts alongside successful samples. A 10 s timeout means visibility was unconfirmed by the deadline. Never replace it with a zero or a successful 10 s sample.
5. Repeat in reverse. Compare changes with the normal distribution for that direction and with product telemetry.

This is observed client visibility. Polling, network transit and local
validation all affect the measurement.

---

# Part 64 — Alert Correlation

## 66. Example

``` text
WAN packet loss
+
RERC degraded
+
cross-region probe slow
+
local Redis healthy
```

strongly suggests a replication-path issue.

---

# Part 65 — Incident Severity

## 67. Context

Severity depends on:

``` text
local availability
number of affected regions
whether both regions accept writes
business conflict exposure
traffic impact
duration
```

---

# Part 66 — Evidence Collection

## 68. Capture

Capture UTC timestamps, last good observation, source and destination, expected membership, observed GUID, synchronization mode and first verified recovery. Redact addresses, credentials, customer data and probe payloads. Preserve the pre-change state before any remediation.

``` text
RERC status
REAADB status
REC/REDB status
Operator logs
Redis health
WAN metrics
application metrics
recent changes
traffic routing
```

---

# Part 67 — Avoid Destructive Troubleshooting

## 69. Never Start With

``` text
delete RERC
delete REAADB
delete Redis pods
delete PVCs
remove finalizers
```

Use evidence and supported recovery procedures.

---

# Part 68 — Backlog Recovery Load

## 70. Monitor

After partition:

``` text
WAN throughput
CPU
memory
storage
Redis latency
application P99
```

Recovery can create a second incident if capacity is insufficient.

---

# Part 69 — Throttling Application Load

## 71. Optional Mitigation

If approved by the application/business, temporarily reduce noncritical
write load so replication recovery can catch up.

Do not improvise data-loss behavior.

---

# Part 70 — Capacity Trend

## 72. Forecast

Track:

``` text
regional growth
write rate
replication bandwidth
peak failover traffic
recovery rate
```

Scale before the failure-state model becomes unsafe.

---

# Part 71 — Active-Active Change Management

## 73. Changes Requiring Cross-Region Review

Examples:

``` text
Redis upgrade
Operator upgrade
network change
certificate rotation
credential rotation
capacity change
traffic routing change
application schema change
```

---

# Part 72 — One Region at a Time

## 74. Preferred Pattern

Where supported:

``` text
change one region
validate
restore steady state
continue
```

Do not create simultaneous uncertainty across all sites.

---

# Part 73 — Change Stop Conditions

## 75. Define

Stop if:

``` text
unexpected replication degradation
peer region unhealthy
application error exceeds threshold
P99 exceeds threshold
convergence does not recover
capacity headroom becomes unsafe
```

---

# Part 74 — Post-Change Soak

## 76. Observe

After regional maintenance:

``` text
local Redis
Active-Active health
WAN
application
cross-region probe
capacity
```

before moving to another region.

---

# Part 75 — Failure Scenario 1: WAN Latency

## 77. Lab

Apply these controls to sections 77–86. Begin with a tabletop review. Live testing requires an approved, isolated environment, disposable data and a recovery owner. Verify that no shared network, credentials or production endpoint can be affected. Limit duration and write volume, arrange automatic fault expiry and retain an independent reversal path. Stop on scope drift, lost telemetry or a section 75 threshold. Remove each fault and satisfy section 53 before continuing. Record simulated and executed outcomes separately.

Inject bounded latency in an isolated nonproduction path.

Measure:

``` text
local P99
cross-region visibility
replication state
```

---

# Part 76 — Failure Scenario 2: Packet Loss

## 78. Lab

Inject bounded packet loss.

Measure:

``` text
retransmissions
replication degradation
recovery time
```

---

# Part 77 — Failure Scenario 3: Full Partition

## 79. Lab

Partition the test regions.

Continue approved local operations.

Restore and measure convergence.

---

# Part 78 — Failure Scenario 4: Backlog Recovery

## 80. Lab

Record whether the run used partial or full synchronization. Compare the section 26 estimate only to a partial replay with comparable units and stable rates. Capture the first sustained healthy observation separately from the first successful connection.

Generate bounded writes during a partition.

After healing, measure:

``` text
recovery throughput
application P99
time to convergence
```

---

# Part 79 — Failure Scenario 5: Region Outage

## 81. Lab/Tabletop

Make one test region unavailable using supported mechanisms.

Validate traffic movement and surviving capacity.

---

# Part 80 — Failure Scenario 6: Region Rejoin

## 82. Lab

Restore the region.

Do not send full traffic until synchronization and health gates pass.

---

# Part 81 — Failure Scenario 7: Certificate Failure

## 83. Lab

Use an isolated invalid/expired test certificate or trust configuration.

Verify:

``` text
clear alert
relationship degradation visible
no silent insecure fallback
```

---

# Part 82 — Failure Scenario 8: Credential Failure

## 84. Lab

Use invalid test credentials for a disposable remote relationship.

Validate diagnosis and supported rotation/recovery.

---

# Part 83 — Failure Scenario 9: Capacity During Traffic Shift

## 85. Test

Shift representative test traffic to one region.

Validate:

``` text
CPU
memory
connections
P99
errors
```

---

# Part 84 — Failure Scenario 10: Regional Brownout

## 86. Test

Create bounded latency/resource degradation in a test region.

Validate health checks and traffic policy do not flap dangerously.

---

# Part 85 — Troubleshooting Matrix

## 87. Common Problems

| Symptom | First checks |
| --- | --- |
| Local success and remote stale reads | Destination identity, directional probes and peer link |
| Active REAADB with replication down | Participant status, syncer, network and TLS |
| Recovery never catches up | Sync mode, application rate, incoming changes and memory |
| High p99 after healing | Replay load, CPU, disk and retries |
| Region cannot rejoin | Identity, versions, credentials and advertised endpoints |
| Traffic shift fails | DNS, pools, dependencies and surviving capacity |
| Repeated failover | Hold-down, load and health-check thresholds |
| Failure after rotation | Secret distribution, CA trust and certificate generation |
| Dashboard green but application stale | Missing series, client routing and semantic validation |
| Maintenance degrades multiple sites | Shared dependencies and lost redundancy |

---

# Part 86 — Runbook 1: Active-Active Health Check

## 88. Procedure

``` text
1. inspect each region's local Redis health.
2. inspect RERC resources.
3. inspect REAADB.
4. inspect WAN.
5. inspect regional application SLO.
6. inspect traffic routing.
7. inspect cross-region visibility/probe.
8. classify local vs global health.
```

---

# Part 87 — Runbook 2: Replication Degradation

## 89. Procedure

``` text
1. confirm local database health.
2. inspect RERC/REAADB status.
3. inspect WAN latency/loss/bandwidth.
4. inspect TLS/credentials.
5. identify recent network/security changes.
6. protect conflict-sensitive workflows if required.
7. restore replication path.
8. validate convergence.
```

---

# Part 88 — Runbook 3: Network Partition

## 90. Procedure

``` text
1. timestamp partition.
2. identify affected regions.
3. confirm local write behavior.
4. assess business conflict exposure.
5. apply approved write/traffic policy.
6. restore network.
7. monitor backlog/convergence.
8. validate business state.
```

---

# Part 89 — Runbook 4: Backlog Recovery

## 91. Procedure

``` text
1. confirm connectivity restored.
2. monitor replication recovery.
3. monitor WAN throughput.
4. monitor Redis CPU/memory.
5. monitor application P99.
6. control noncritical load if approved.
7. wait for healthy convergence.
8. record recovery rate/time.
```

---

# Part 90 — Runbook 5: Region Outage

## 92. Procedure

Before shifting writes, apply sections 49–50 and 54. Check non-Redis dependencies and enforce any required write restrictions. Preserve the outage start, restoration of usable service and eventual return to normal redundancy as separate times.

``` text
1. confirm regional failure.
2. validate surviving region Redis health.
3. validate surviving capacity.
4. shift/confirm application traffic.
5. monitor errors/P99.
6. preserve failed-region evidence.
7. restore region through platform procedure.
8. follow region-rejoin runbook.
```

---

# Part 91 — Runbook 6: Region Rejoin

## 93. Procedure

Use this runbook for a verified returning member. For lost storage, stale identity or changed membership, follow section 56 before any rejoin attempt.

``` text
1. validate Kubernetes/infrastructure.
2. validate Redis Enterprise.
3. validate RERC.
4. validate REAADB.
5. wait for synchronization/recovery.
6. validate application/security.
7. canary and ramp traffic.
8. confirm global steady state.
```

---

# Part 92 — Runbook 7: Certificate / Credential Incident

## 94. Procedure

``` text
1. identify failed trust/auth path.
2. inspect expiry/secret version.
3. confirm affected regions.
4. preserve local service availability.
5. rotate/restore using supported sequence.
6. validate remote relationship.
7. validate Active-Active convergence.
8. document rotation prevention.
```

---

# Part 93 — Runbook 8: Regional Maintenance

## 95. Procedure

``` text
1. validate all regions healthy.
2. validate synchronization.
3. validate peer capacity.
4. coordinate traffic/GitOps.
5. perform one-region maintenance.
6. validate local and global health.
7. complete soak.
8. proceed to next region only after steady state.
```

---

# Part 94 — Topology Inventory Template

## 96. Record

``` text
REAADB:
Region A:
  Kubernetes:
  REC:
  RERC:
  Endpoint:
  Redis version:
  Operator version:
Region B:
  Kubernetes:
  REC:
  RERC:
  Endpoint:
  Redis version:
  Operator version:
WAN:
Traffic routing:
Security:
Owner:
```

---

# Part 95 — Monitoring Template

## 97. Record

``` text
Local Redis metrics:
RERC metrics/status:
REAADB metrics/status:
WAN metrics:
Cross-region probe:
Regional application SLO:
Certificate alert:
Capacity alert:
Replication alert:
Dashboard:
On-call:
```

---

# Part 96 — Partition Incident Template

## 98. Record

``` text
Partition start:
Detection:
Regions:
Local DB health:
Application impact:
Both regions writing?:
Conflict-sensitive workloads:
WAN evidence:
Mitigation:
Connectivity restored:
Sync mode and measured rates:
Directional visibility results:
Convergence evidence and time:
Business validation:
Corrective action:
```

---

# Part 97 — Region Recovery Template

## 99. Record

``` text
Region:
Outage start:
Infrastructure restored:
Redis restored:
RERC healthy:
REAADB healthy:
Sync healthy:
Application validation:
Canary start:
Full traffic:
Target RTO:
Service restored (UTC):
Measured service interruption:
Unconfirmed writes and reconciliation owner:
Issues:
```

---

# Part 98 — Production Acceptance

## 100. Topology

-   [ ] all participating regions inventoried.
-   [ ] REC/RERC/REAADB mappings documented.
-   [ ] Redis/Operator versions documented.
-   [ ] WAN paths documented.
-   [ ] traffic routing documented.
-   [ ] trust/security relationships documented.

## 101. Monitoring

-   [ ] local Redis dashboards per region.
-   [ ] global Active-Active dashboard.
-   [ ] RERC/REAADB health monitored.
-   [ ] WAN latency monitored.
-   [ ] packet loss monitored.
-   [ ] bandwidth monitored.
-   [ ] regional application SLOs monitored.
-   [ ] certificate expiry monitored.
-   [ ] cross-region probe implemented where appropriate.

## 102. Capacity

-   [ ] normal regional capacity validated.
-   [ ] failure-state capacity validated.
-   [ ] traffic-shift capacity tested.
-   [ ] replication recovery headroom validated.
-   [ ] WAN recovery bandwidth validated.
-   [ ] growth forecast documented.

## 103. Recovery

-   [ ] partition response tested.
-   [ ] backlog recovery measured.
-   [ ] region outage tested/tabletopped.
-   [ ] region rejoin tested.
-   [ ] traffic canary/ramp tested.
-   [ ] certificate rotation tested.
-   [ ] credential rotation tested.
-   [ ] business validation included.

## 104. Operational Acceptance

-   [ ] change stop conditions documented.
-   [ ] one-region-at-a-time maintenance process documented.
-   [ ] ten failure scenarios completed.
-   [ ] eight runbooks reviewed.
-   [ ] production acceptance completed.

---

# 105. Knowledge Validation

1.  Why can Active-Active be locally healthy but globally degraded?
2.  What resources should be included in the topology inventory?
3.  Why should RERC and REAADB be monitored directly?
4.  Why are regional labels important?
5.  What four dashboard views are useful?
6.  Why is WAN telemetry part of Active-Active observability?
7.  Why is local Redis availability insufficient?
8.  How can WAN latency affect convergence?
9.  How can packet loss affect replication?
10. Why can bandwidth saturation slow recovery?
11. Why does replication recovery require headroom?
12. What does it mean if recovery rate is below new change rate?
13. Why can application retries worsen a degraded event?
14. How should surviving-region capacity be calculated conceptually?
15. Why is traffic routing separate from Redis Active-Active?
16. What risk exists with automatic regional failover?
17. Why should regional maintenance begin only when peers are healthy?
18. Why should mixed-version support be verified?
19. Why can certificate expiry break Active-Active while local Redis
    remains healthy?
20. Why must credential rotation be coordinated?
21. Why is a partition operationally important even if both regions
    serve traffic?
22. Why might an application restrict some writes during a partition?
23. Why is restored network connectivity not the end of recovery?
24. What dependencies beyond Redis can break regional failover?
25. Why should a returning region be canaried before full traffic?
26. What is a regional brownout?
27. Why is clock alignment useful for incident response?
28. Why can synthetic cross-region probes add value?
29. Why should destructive resource deletion not be the first
    troubleshooting action?
30. What must pass before Active-Active operations are production-ready?

---

# 106. Hands-On Acceptance Checklist

-   [ ] Built Active-Active topology inventory.
-   [ ] Mapped REC/RERC/REAADB resources.
-   [ ] Recorded Redis/Operator versions.
-   [ ] Documented regional endpoints.
-   [ ] Documented traffic routing.
-   [ ] Built per-region application dashboard.
-   [ ] Built per-region Redis dashboard.
-   [ ] Built Active-Active health dashboard.
-   [ ] Built WAN dashboard.
-   [ ] Recorded healthy baseline.
-   [ ] Defined Active-Active alerts.
-   [ ] Monitored certificate expiry.
-   [ ] Validated regional capacity.
-   [ ] Validated failure-state capacity.
-   [ ] Tested traffic-shift capacity.
-   [ ] Implemented safe cross-region probe where appropriate.
-   [ ] Tested WAN latency degradation.
-   [ ] Tested bounded packet loss.
-   [ ] Tested network partition.
-   [ ] Measured backlog recovery.
-   [ ] Tested region outage.
-   [ ] Tested region rejoin.
-   [ ] Tested certificate failure/rotation.
-   [ ] Tested credential failure/rotation.
-   [ ] Tested regional brownout.
-   [ ] Validated business state after recovery.
-   [ ] Completed ten failure scenarios.
-   [ ] Completed eight runbooks.
-   [ ] Completed production acceptance.

---

# 107. Cleanup

Remove the injected fault first. Restore the recorded routing weights,
trust settings and lab access through their approved procedures. Stop
probe writers. Allow the unique keys to expire and verify absence in
each region after synchronization. If immediate cleanup is necessary,
remove only exact keys whose creation and ownership were confirmed.
Redis documents blocking `UNLINK` behavior in Active-Active. Avoid
wildcard deletion and database flushes.

Retire temporary credentials and remove only recorded disposable
resources. Confirm the expected membership, healthy replication,
normal WAN usage, application latency and business checks. Preserve
redacted evidence of any unresolved discrepancy.

---

# 108. Key Takeaways

1.  Active-Active operations require separate local and global health
    views.
2.  Both regions can look healthy while replication is broken.
3.  RERC and REAADB status are important operational evidence.
4.  Regional labels make multi-region incidents diagnosable.
5.  Application, Redis, Active-Active, and WAN dashboards should be
    correlated.
6.  WAN latency, loss, and bandwidth directly influence replication
    health and recovery.
7.  Recovery capacity must exceed ongoing change pressure.
8.  Regional sizing must account for shifted traffic and synchronization
    overhead.
9.  Traffic routing is a separate system from Redis Active-Active.
10. Automatic regional failover needs anti-flapping and capacity
    safeguards.
11. Regional maintenance should start only from globally healthy state.
12. Mixed-version support must be verified before regional upgrades.
13. Certificates and credentials are part of the replication path.
14. Network/security changes must include Active-Active validation.
15. A network partition can create business risk even when local
    databases stay available.
16. Some applications may intentionally restrict conflict-sensitive
    operations during partitions.
17. Verify synchronization and business state after connectivity returns.
18. Region failover depends on application and platform dependencies
    beyond Redis.
19. Returning regions must synchronize before full traffic resumes.
20. Regional brownouts require SLO-based traffic decisions.
21. Synthetic cross-region probes can expose user-visible convergence
    issues.
22. Recovery traffic can itself create CPU/network/P99 pressure.
23. Active-Active changes should normally be introduced one region at a
    time where supported.
24. Failure drills must validate application correctness, not only Redis
    health.
25. Production readiness requires topology, observability, failure-state
    capacity, partition recovery, region rejoin, security rotation,
    traffic management, and tested runbooks together.

---

# 109. References

Validate Active-Active status fields, metrics, replication behavior,
remote-cluster configuration, certificate/credential procedures,
mixed-version support, maintenance procedures, and recovery behavior
against the exact deployed Redis Enterprise version, Redis Enterprise
Kubernetes Operator version, and current official Redis documentation.

- [Redis syncer and replication history](https://redis.io/docs/latest/operate/rs/databases/active-active/syncer/)
- [Disaster recovery and traffic routing](https://redis.io/docs/latest/operate/rs/databases/active-active/disaster-recovery/)
- [Monitoring Redis Software](https://redis.io/docs/latest/operate/rs/monitoring/get-started/)
- [Kubernetes Active-Active architecture](https://redis.io/docs/latest/operate/kubernetes/active-active/)
- [RERC and REAADB creation and health](https://redis.io/docs/latest/operate/kubernetes/active-active/create-reaadb/)
- [RERC API](https://redis.io/docs/latest/operate/kubernetes/reference/api/redis_enterprise_remote_cluster_api/)
- [REAADB API](https://redis.io/docs/latest/operate/kubernetes/reference/api/redis_enterprise_active_active_database_api/)
- [CRDT synchronization counters and tombstones](https://redis.io/docs/latest/operate/rs/databases/active-active/develop/develop-for-aa/)
- [Capacity planning and operational limitations](https://redis.io/docs/latest/operate/rs/databases/active-active/planning/)
- [RERC credential updates](https://redis.io/docs/latest/operate/kubernetes/active-active/edit-rerc/)
- [Prometheus v1 to v2 mapping](https://redis.io/docs/latest/operate/rs/monitoring/metrics_stream_engine/prometheus-metrics-v1-to-v2/)
- [Prometheus v1 metrics](https://redis.io/docs/latest/operate/rs/references/metrics/prometheus-metrics-v1/)
- [SET options](https://redis.io/docs/latest/commands/set/)
- [GET replies](https://redis.io/docs/latest/commands/get/)
- [Prometheus v2 metrics](https://redis.io/docs/latest/operate/rs/references/metrics/prometheus-metrics-v2/)

---

# Next Chapter

[Chapter 67 — Redis Enterprise Active-Active Regional Cutover, Rejoin & Failback Engineering](67-redis-enterprise-active-active-regional-cutover-rejoin-failback-engineering.md)

Chapter 67 will focus on controlled regional traffic movement and
disaster operations: planned cutover, emergency failover,
surviving-region validation, traffic steering, application dependencies,
region restoration, synchronization gates, canary re-entry, failback,
split-brain/business-conflict prevention, RTO evidence, failure
scenarios, troubleshooting, runbooks, and production acceptance.
