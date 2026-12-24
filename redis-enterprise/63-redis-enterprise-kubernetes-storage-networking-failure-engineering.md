# Chapter 63 — Redis Enterprise Kubernetes Storage, Networking & Failure Engineering

[← Previous · 62](62-redis-enterprise-rec-redb-rerc-reaadb-resource-administration.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 64 →](64-redis-enterprise-kubernetes-upgrade-backup-recovery-operations.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 11 — Advanced Kubernetes, Active-Active & Platform Engineering\
**Level:** Advanced → Production Kubernetes Infrastructure & Failure
Engineering\
**Audience:** SREs, DBREs, Platform Engineers, Kubernetes
Administrators, Redis Administrators, Cloud Engineers, Network
Engineers\
**Lab type:** StorageClass/CSI/PV architecture, storage performance,
CNI/DNS/services, NetworkPolicy, failure domains,
node/zone/storage/network failures, controlled failure injection,
observability, troubleshooting, runbooks, and production acceptance

---

# 1. Objective

[Chapter 62](62-redis-enterprise-rec-redb-rerc-reaadb-resource-administration.md) covers Redis custom resources.
This chapter follows three dependencies during an incident.

- **Client access** depends on name resolution, routing, TLS, authentication and database availability.
- **Durability** depends on the database persistence policy, mounted storage and independent backups.
- **Recovery** depends on eligible workers, volume topology, Redis replication and available capacity.

By the end of this chapter, you should be able to:

-   map Redis Enterprise Kubernetes infrastructure dependencies.
-   understand StorageClass, PVC, PV, and CSI relationships.
-   reason about storage topology.
-   qualify storage IOPS, throughput, and latency.
-   identify storage saturation and degradation.
-   understand CNI, services, EndpointSlices, DNS, and load balancers.
-   troubleshoot NetworkPolicy.
-   define node and zone failure domains.
-   distinguish control-plane, Kubernetes, infrastructure, and Redis
    failures.
-   perform controlled failure testing.
-   validate recovery and N-1 behavior.
-   build infrastructure observability.
-   execute production runbooks and acceptance checks.

---

# 2. Core Production Principle

Kubernetes object health is not equivalent to application health.

For example:

``` text
PVC = Bound
pod = Running
service = present
```

does not prove:

``` text
storage latency acceptable
network path healthy
DNS reliable
Redis P99 within SLO
```

Production engineering must validate both state and performance.

---

# Part 1 — Dependency Map

## 3. Build the Map

For every production Redis Enterprise deployment, document:

``` text
Kubernetes cluster
node pools
zones
REC/REDB resources
pods
StorageClasses
PVCs/PVs
CSI driver
CNI
services
DNS
load balancers
NetworkPolicies
firewalls/security groups
```

---

# Part 2 — Storage Architecture

## 4. Kubernetes Storage Chain

A pod references a PersistentVolumeClaim (PVC). Kubernetes binds it to a
PersistentVolume (PV). For dynamic provisioning, the StorageClass selects
a provisioner and configuration. The CSI driver arranges attachment and
mounting where required. Once mounted, Redis uses the filesystem backed
by the volume.

Redis requires persistent storage for production on Kubernetes. Choose a
supported block-backed StorageClass with an ext4 or XFS filesystem. Avoid
NFS and shared multi-writer storage. Block-backed here describes the disk
under the filesystem. Keep the filesystem mount expected by Redis.

This fragment belongs in a new REC specification. Substitute an approved
class before deployment. Redis documents the class as fixed after deployment.

```yaml
spec:
  persistentSpec:
    enabled: true
    storageClassName: lab-block
```

---

# Part 3 — StorageClass

## 5. Inspect

Use one Bash session with read-only access. Verify the current inventory
against the approved kubeconfig context and API server. Set CTX, REC_NS
and SVC_NS explicitly. The database Service can be in another namespace.
Set SC from the StorageClass listing and the other named variables from
the relevant inventory before running each example. Stop on unexpected
errors. Skip checks for resources that do not exist in this deployment.

StorageClasses, PVs, CSIDrivers and nodes need cluster-scoped read access.
Ask an authorized administrator for restricted evidence. Keep descriptions,
events, addresses and provider identifiers private. Redact sensitive data
before sharing. Sections 5–60 contain read-only checks.

```bash
: "${CTX:?approved context}" "${REC_NS:?REC namespace}" "${SVC_NS:?service namespace}"
k() { kubectl --context="${CTX:?}" --request-timeout=20s "$@"; }
k get storageclass
```

Then:

```bash
k get storageclass "${SC:?storage class}" -o 'custom-columns=DRIVER:.provisioner,BINDING:.volumeBindingMode,RECLAIM:.reclaimPolicy,EXPAND:.allowVolumeExpansion'
```

Record:

``` text
provisioner
parameters
reclaimPolicy
volumeBindingMode
allowVolumeExpansion
```

---

# Part 4 — PVC

## 6. Inspect

Compare the claim with the volume mounted by the affected REC pod. `ReadWriteOnce` restricts read-write mounting to a single node. Multiple pods on that node may still access it.

```bash
k get pvc -n "${REC_NS:?}"
k describe pvc "${PVC:?claim name}" -n "$REC_NS"
```

Record:

``` text
status
requested size
actual capacity
StorageClass
access mode
bound PV
events
```

---

# Part 5 — PV

## 7. Inspect

Run only for a bound claim. Verify the claim namespace, name and UID against the PV claim reference before remediation. For a pending claim, proceed to section 10.

```bash
k get pvc "${PVC:?}" -n "${REC_NS:?}" -o 'custom-columns=CLAIM:.metadata.name,UID:.metadata.uid'
PV=$(k get pvc "${PVC:?}" -n "${REC_NS:?}" -o jsonpath='{.spec.volumeName}') &&
  k get pv "${PV:?no bound volume}" -o 'custom-columns=CLAIM:.spec.claimRef.name,UID:.spec.claimRef.uid,NS:.spec.claimRef.namespace,CLASS:.spec.storageClassName,CAPACITY:.spec.capacity.storage,RECLAIM:.spec.persistentVolumeReclaimPolicy,DRIVER:.spec.csi.driver,AFFINITY:.spec.nodeAffinity'
```

Review:

``` text
capacity
claim reference
storage class
node affinity
reclaim policy
CSI source
```

Do not expose sensitive provider identifiers unnecessarily.

---

# Part 6 — CSI

## 8. Role

Container Storage Interface components connect Kubernetes volume
operations to the underlying storage platform.

CSI problems can affect:

``` text
provisioning
attach
mount
expand
snapshot
```

---

# Part 7 — CSI Health

## 9. Inspect

Identify CSI_NS from the platform inventory. A driver object describes capabilities. Check controller availability, node plugin registration on the affected worker, and PVC or pod events separately. Managed platforms may expose these signals through provider diagnostics.

Discover the deployed CSI components:

```bash
k get csidrivers.storage.k8s.io
k get pods -n "${CSI_NS:?driver namespace}" -o wide
```

Then inspect relevant controller/node pods and events.

Do not restart CSI components casually in production.

---

# Part 8 — Volume Binding Mode

## 10. Topology

With `Immediate`, a disk can be provisioned before the scheduler knows
where the pod will run. A zonal disk may then restrict placement.
With `WaitForFirstConsumer`, binding can wait for a schedulable consumer.
A pending PVC can be expected while a pod has no eligible worker. Check
scheduler events, allowed zones, taints, affinity and resource requests
before blaming the CSI driver.

---

# Part 9 — Zone Topology

## 11. Failure Domain

A PV may have topology constraints.

Inspect:

``` text
PV node affinity
pod node
zone labels
StorageClass binding behavior
```

A volume in one zone cannot necessarily follow a pod to another zone.

---

# Part 10 — Storage Reclaim Policy

## 12. Destructive Boundary

Check the actual bound PV. `Delete` can remove the backing disk when the released volume is reclaimed. `Retain` leaves manual recovery and disposal work. The StorageClass default for dynamic provisioning is `Delete`. A retained disk alone provides no restore guarantee.

Common conceptual behaviors include:

``` text
Retain
Delete
```

Understand what happens to underlying storage after PVC/PV deletion.

Never test deletion semantics with production data.

---

# Part 11 — Volume Expansion

## 13. Preconditions

Confirm support in the deployed Redis release, StorageClass
(`allowVolumeExpansion`), CSI driver and filesystem. Follow the
release-specific REC procedure and check each PVC request, reported
capacity, resize conditions and mounted filesystem size. Plan for a
restart if required. Kubernetes does not support shrinking an existing
PVC. Never edit PV capacity to simulate a successful resize.

---

# Part 12 — Storage Capacity

## 14. Headroom

For the documented REC default, omitting `volumeSize` requests five times the configured per-node RAM. Three 32 GiB Redis nodes would request 160 GiB each, or 480 GiB total before provider rounding. Check the actual claims and available filesystem space per node. A single full filesystem can stall operations despite free capacity elsewhere.

Capacity planning must include:

``` text
current data
growth
persistence
temporary operational overhead
recovery
maintenance
```

Avoid running stateful storage near exhaustion.

---

# Part 13 — Storage Performance

## 15. Three Core Dimensions

Measure:

``` text
IOPS
throughput
latency
```

All three matter.

---

# Part 14 — IOPS

## 16. Small I/O

High operation rates can saturate IOPS before throughput.

Track:

``` text
read IOPS
write IOPS
provisioned IOPS
actual IOPS
```

where available.

---

# Part 15 — Throughput

## 17. Large I/O

At 8,000 operations/s with 8 KiB per operation, the payload rate is 62.5 MiB/s. At 256 KiB per operation, a 125 MiB/s cap limits payload throughput to 500 operations/s. These idealized examples ignore request splitting and overhead. Check both disk and worker limits.

Large persistence, backup, recovery, or data movement can saturate
bandwidth.

Track:

``` text
MB/s read
MB/s write
provisioned throughput
```

---

# Part 16 — Latency

## 18. Tail Matters

Compare distributions for the same time window and operation type. A mean latency series cannot reconstruct p99. Merge compatible histogram buckets before computing a fleet percentile.

Track:

``` text
average
P95
P99
```

when infrastructure telemetry supports it.

Averages can hide storage tail latency.

---

# Part 17 — Queue Depth

## 19. Saturation Signal

Rising queueing plus rising latency can indicate storage saturation.

Correlate with:

``` text
IOPS
throughput
Redis latency
CPU
```

---

# Part 18 — Burst Credits

## 20. Cloud Storage

Some storage classes may have burst/baseline behavior.

A benchmark can look healthy briefly and degrade after credits are
consumed.

Use sustained tests.

---

# Part 19 — Shared Storage Effects

## 21. Noisy Neighbor

Underlying shared infrastructure may create variable latency.

If Redis P99 changes without workload change, inspect infrastructure
telemetry.

---

# Part 20 — Persistence Interaction

## 22. I/O

REC persistent volumes support node storage. REDB persistence controls how database changes reach disk. Compare AOF sync and snapshot windows with write latency and disk queues. Verify backups independently.

Redis persistence can create storage activity.

Measure application latency during persistence operations.

---

# Part 21 — Backup Interaction

## 23. I/O + Network

Backup may consume:

``` text
storage throughput
CPU
network
```

Test backup under representative load.

---

# Part 22 — Recovery Interaction

## 24. Recovery load

At an effective 100 MiB/s, copying 300 GiB takes 3,072 seconds (51 minutes 12 seconds). Add detection, scheduling, attachment, loading, catch-up and validation when estimating recovery time. Measure overlapping phases on one timeline.

Recovery can combine:

``` text
storage reads/writes
network transfer
CPU
Redis synchronization
```

Size for recovery, not only steady state.

---

# Part 23 — Storage Monitoring

## 25. Dashboard

Include:

``` text
PVC usage
underlying disk usage
IOPS
throughput
latency
queueing
errors
CSI health
Redis persistence/recovery state
```

---

# Part 24 — Storage Alerts

## 26. Examples

Alert before:

``` text
capacity exhaustion
sustained high latency
I/O errors
CSI failures
volume attachment failures
```

Thresholds must match the actual storage platform.

---

# Part 25 — Networking Architecture

## 27. Path

DNS resolves names. EndpointSlices describe backends to routing and
discovery components. Neither is a forwarding hop for each command.

| Access model | What the client reaches | What to verify |
| — | — | — |
| ClusterIP | Virtual Service address routed to a backend | Service port, backend port and ready endpoints |
| Headless | Addresses returned through DNS | Record freshness and client address selection |
| External | Configured load balancer or supported TCP/TLS route | Listener, certificates, health checks and firewall rules |

Redis documents ClusterIP and headless Services as the default pair for
a database. Check the effective REC `servicesRiggerSpec.databaseServiceType`
and the actual Service in the REDB namespace. Follow the database endpoint
to the Redis proxy and the shard handling the command.

---

# Part 26 — CNI

## 28. Role

The Container Network Interface implementation provides pod networking.

CNI problems can appear as:

``` text
pod cannot get IP
pod-to-pod failure
routing failure
policy failure
```

---

# Part 27 — CNI Health

## 29. Discover

Use CNI_NS from the platform inventory. For a managed data plane, use its supported diagnostics if no plugin pods are visible.

```bash
k get pods -n "${CNI_NS:?network plugin namespace}" -o wide
```

Identify the cluster's actual CNI components.

Inspect:

``` text
readiness
restarts
logs
events
node-specific failures
```

---

# Part 28 — Service

## 30. Inspect

```bash
k get services -n "${SVC_NS:?}"
k describe service "${SVC:?database service}" -n "$SVC_NS"
```

Record:

``` text
type
cluster IP
ports
selectors
external endpoint if applicable
```

---

# Part 29 — EndpointSlice

## 31. Backend Reality

Use the label filter to include every slice for the selected Service. Compare addresses, target ports and readiness per endpoint. Inspect individual entries if flattened columns omit optional values. Check `publishNotReadyAddresses` and terminating endpoints. An ExternalName Service uses DNS indirection and can legitimately have no slices.

Inspect:

```bash
k get endpointslices.discovery.k8s.io -n "${SVC_NS:?}" \
  -l "kubernetes.io/service-name=${SVC:?}" \
  -o 'custom-columns=SLICE:.metadata.name,PORTS:.ports[*].port,ADDRESS:.endpoints[*].addresses[*],READY:.endpoints[*].conditions.ready,TERM:.endpoints[*].conditions.terminating'
```

For a selector-based ClusterIP Service, investigate missing usable backends before changing the client.

---

# Part 30 — Pod Readiness

## 32. Endpoint Eligibility

Readiness can influence whether a pod is used as a service endpoint.

Check:

```bash
k get pods -n "${REC_NS:?}" -o wide
k describe pod "${POD:?REC pod}" -n "$REC_NS"
```

---

# Part 31 — DNS

## 33. Dependency

Applications commonly depend on DNS for Redis endpoints.

DNS failures can resemble Redis connection failures.

---

# Part 32 — DNS Test

## 34. Diagnostic Pod

Run these commands inside an approved workload matching the application namespace, policy selectors and resolver configuration. Set REDIS_HOST there to the exact hostname configured in the client. Compare the runtime resolver with a fresh DNS lookup. A successful lookup alone proves neither TLS nor authentication.

From an approved diagnostic environment:

```bash
getent hosts "${REDIS_HOST:?approved database hostname}"
```

If available and approved:

```bash
nslookup "${REDIS_HOST:?approved database hostname}"
```

Do not modify production application images merely to add
troubleshooting tools.

---

# Part 33 — DNS Symptoms

## 35. Examples

``` text
temporary name resolution failure
NXDOMAIN
lookup timeout
stale client resolution
```

Correlate application logs with cluster DNS metrics.

---

# Part 34 — DNS Caching

## 36. Client Behavior

Client runtimes can cache DNS.

During endpoint changes, investigate:

``` text
JVM DNS TTL
OS resolver behavior
client library behavior
connection pooling
```

---

# Part 35 — Load Balancer

## 37. External Path

If a database endpoint uses a cloud/external load balancer, validate:

``` text
frontend health
backend health
health checks
security rules
idle timeout
connection limits
```

---

# Part 36 — Load-Balancer Health Check

## 38. Correct Target

Verify the actual database port and hostname with a trusted CA, the required client identity and a bounded read of a known lab key. Record DNS, connect, TLS and command timings separately. A successful TCP health check only establishes transport reachability.

A health check can be:

``` text
too shallow
too strict
misconfigured
```

Validate that health checks represent the intended service state without
causing false removal.

---

# Part 37 — Firewalls / Security Groups

## 39. Outside Kubernetes

Traffic may be blocked even when Kubernetes objects are correct.

Check the infrastructure path.

---

# Part 38 — NetworkPolicy

## 40. Kubernetes Policy

Set CLIENT_NS to the source workload namespace. Standard NetworkPolicy requires enforcement by the network implementation. Allowed rules combine additively within each direction. When isolated, the source must allow egress and the destination must allow ingress. Check DNS egress separately, including TCP and UDP where applicable.

Inspect:

```bash
for ns in "${CLIENT_NS:?client namespace}" "${REC_NS:?}" "${SVC_NS:?}"; do
  k get networkpolicies.networking.k8s.io -n "$ns" || break
done
```

Understand:

``` text
ingress
egress
namespace selectors
pod selectors
ports
```

---

# Part 39 — Default Deny

## 41. Design

Default-deny policies can be valuable but require explicit flows for:

``` text
Redis clients
Operator
cluster internode communication
DNS
monitoring
backup/integration paths
```

Use vendor-required connectivity.

---

# Part 40 — NetworkPolicy Test

## 42. Safe Lab

Use fresh connections from two labeled clients to the same disposable endpoint. Verify DNS for both and confirm the allowed client can authenticate. For the blocked client, correlate the failed connection with enforcement logs. An authentication error means the client reached Redis.

In a dedicated lab namespace:

``` text
allow expected client
deny unrelated client
```

Validate both positive and negative paths.

---

# Part 41 — Latency

## 43. Network P99

Client command duration can include pool waits, network round trips,
server execution and retries, depending on instrumentation. Compare it
with server-side timings for the same command mix. A high client p99
with stable server timings warrants checking the pool and network.
Subtracting unrelated p99 values cannot isolate network latency.

---

# Part 42 — Packet Loss

## 44. Impact

Packet loss can produce:

``` text
retransmissions
timeouts
connection resets
retry amplification
```

Even small loss can hurt tail latency.

---

# Part 43 — Jitter

## 45. Impact

Variable network delay can produce unstable P99 even when average
latency appears acceptable.

---

# Part 44 — MTU

## 46. Mismatch

MTU problems can cause difficult-to-diagnose connectivity or
fragmentation behavior.

Use the cluster/network platform's supported MTU configuration.

---

# Part 45 — Connection Tracking

## 47. Infrastructure

High connection churn can stress:

``` text
NAT
conntrack
load balancer
client ephemeral ports
```

Redis connection-pooling guidance from Chapter 53 applies.

---

# Part 46 — Node Failure Domain

## 48. Node Loss

A Kubernetes node failure can cause:

``` text
Redis pod loss
volume attachment implications
traffic redistribution
Redis failover/recovery
```

Test the full application impact.

---

# Part 47 — Zone Failure Domain

## 49. Zone Loss

Verify actual node zone labels and Redis rack or zone awareness. Default separation of REC pods across workers can still leave a primary and its replica in the same zone. Confirm shard placement and quorum after losing each zone.

A zone failure can simultaneously affect:

``` text
nodes
volumes
network
load balancers
```

Placement must avoid concentrating Redis redundancy in one failure
domain.

---

# Part 48 — Failure-Domain Inventory

## 50. Record

``` text
Redis pod
Kubernetes node
node pool
zone
PV zone
service/LB dependencies
```

Map replicas/shards across domains.

---

# Part 49 — N-1

## 51. Capacity

After losing one approved failure unit, remaining infrastructure must
support the degraded service.

Validate:

``` text
CPU
memory
storage
network
Redis placement
application P99
```

---

# Part 50 — N-Zone

## 52. Regional Design

Example with six workers split evenly across three zones and 40 GiB usable per worker after reserves. Losing one worker leaves 200 GiB. Losing a zone leaves 160 GiB. A recovery target of 180 GiB including replicas fits the first case and misses the second by 20 GiB. Repeat for CPU, network, volume topology and placement. Aggregate capacity alone cannot prove failover.

If the availability requirement includes zone loss, validate capacity
after losing one zone.

Do not infer this from node-level N-1.

---

# Part 51 — Node Pressure

## 53. Signals

Inspect:

```bash
k get node "${NODE:?worker name}" -L topology.kubernetes.io/zone
k describe node "$NODE"
```

Look for:

``` text
MemoryPressure
DiskPressure
PIDPressure
Ready
```

---

# Part 52 — Node Disk Pressure

## 54. Kubernetes Disk

Node filesystem pressure can affect pods even when Redis persistent
volumes have free space.

Monitor node root/runtime storage separately.

---

# Part 53 — CPU Pressure

## 55. Contention

Kubernetes node CPU contention can increase latency.

Compare:

``` text
pod CPU
node CPU
CPU throttling
application P99
```

---

# Part 54 — Memory Pressure

## 56. Risk

Memory pressure can trigger:

``` text
evictions
OOM kills
node instability
```

Redis nodes require deliberate memory capacity.

---

# Part 55 — OOMKilled

## 57. Investigate

Check the affected container by name and timestamp. `lastState` covers only the preceding termination. Compare container memory limits, peak usage, node conditions and eviction events. Exit code 137 alone cannot establish an OOM kill.

```bash
k get pod "${POD:?}" -n "${REC_NS:?}" -o 'custom-columns=CONTAINER:.status.containerStatuses[*].name,RESTARTS:.status.containerStatuses[*].restartCount,LAST:.status.containerStatuses[*].lastState.terminated.reason'
k describe pod "$POD" -n "$REC_NS"
```

Determine whether:

``` text
container limit
node pressure
unexpected memory growth
```

caused termination.

---

# Part 56 — Pod Eviction

## 58. Eviction and failover

Kubernetes eviction and Redis failover are different mechanisms.

Test their interaction.

---

# Part 57 — Graceful Termination

## 59. Shutdown

Understand supported termination behavior:

``` text
terminationGracePeriodSeconds
Redis process shutdown
failover
volume detach
```

Do not reduce grace periods blindly.

---

# Part 58 — PDB

## 60. Voluntary Disruption

Match the PDB selector to actual REC pods. Zero allowed disruptions can block an eviction. Pause and restore health or placement capacity. Never bypass the budget to finish a drain. Direct deletion, node-pressure eviction and infrastructure loss can still disrupt pods.

```bash
k get pdb -n "${REC_NS:?}" -o 'custom-columns=NAME:.metadata.name,ALLOWED:.status.disruptionsAllowed,HEALTHY:.status.currentHealthy,REQUIRED:.status.desiredHealthy,SELECTOR:.spec.selector'
```

A PDB helps protect against excessive voluntary disruption but does not
prevent all failures.

---

# Part 59 — Node Drain

## 61. Maintenance

Review other tenants on the node, replacement capacity in eligible zones and the vendor maintenance procedure. Work on one worker at a time. Stop on an unexpected eviction block, loss of quorum margin, client SLO breach or stalled volume attachment.

Before drain:

``` text
Redis healthy
replicas healthy
remaining capacity sufficient
PDB understood
storage topology understood
monitoring active
```

---

# Part 60 — Drain Observation

## 62. Monitor

During approved maintenance:

``` text
pod termination/rescheduling
Redis failover
PVC attach/mount
REC/REDB status
application errors/P99
```

---

# Part 61 — Storage Failure Scenario

## 63. Safety

Use this protocol for sections 63–94. Start with a tabletop review.
Live tests require a dedicated nonproduction environment, explicit
approval, a named recovery owner, a verified restore path and an
independent way to remove the fault. Confirm the target identity and
isolation from shared nodes, networks, storage and production accounts.

Record the baseline, expected signal, maximum duration, client error
and latency limits, and minimum redundancy before starting. Introduce
one fault at a time. Stop immediately on scope drift, exceeded limits,
loss of observability or expiry. Remove the fault, restore baseline and
complete section 75 before continuing. Label evidence as simulated or
executed and keep unexecuted acceptance checks open.

Do not detach or corrupt production volumes for testing.

Use:

``` text
nonproduction environment
provider-supported fault injection
tabletop where destructive testing is unsafe
```

---

# Part 62 — Slow Storage Scenario

## 64. Storage degradation

Storage often degrades before failing.

Simulate or benchmark controlled latency/throughput constraints only
through approved mechanisms.

Observe:

``` text
Redis P99
storage latency
queueing
Operator/REC status
```

---

# Part 63 — Full Disk Scenario

## 65. Avoid Production

Use a disposable lab volume/workload.

Validate:

``` text
alerts fire before exhaustion
failure is diagnosable
recovery procedure works
```

---

# Part 64 — CSI Failure Scenario

## 66. Tabletop/Lab

Do not disable production CSI.

In nonproduction, use supported testing to understand:

``` text
new PVC provisioning failure
attach/mount failure
existing mounted volume behavior
```

---

# Part 65 — DNS Failure Scenario

## 67. Lab

Use isolated diagnostic/application workloads.

Validate behavior when:

``` text
DNS lookup fails
DNS is slow
endpoint changes
```

Observe client retry behavior.

---

# Part 66 — Network Partition

## 68. High Risk

Network partitions can affect:

``` text
client connectivity
Redis internode communication
Operator communication
Active-Active links
```

Use only approved fault-injection environments.

---

# Part 67 — Packet Loss Scenario

## 69. Lab

Inject bounded packet loss only in a dedicated nonproduction environment
using approved platform tools.

Measure:

``` text
P50/P95/P99
timeouts
retries
connections
Redis health
```

---

# Part 68 — Latency Injection

## 70. Lab

Inject bounded network delay in nonproduction.

Measure application and Redis behavior.

Stop at predefined safety thresholds.

---

# Part 69 — Load-Balancer Failure

## 71. Scenario

Use approved test endpoints to validate:

``` text
backend removal
health-check failure
endpoint recovery
client reconnection
```

---

# Part 70 — NetworkPolicy Failure

## 72. Scenario

Apply an intentionally restrictive policy only to disposable lab
workloads.

Confirm:

``` text
failure detected
policy identified
rollback immediate
```

---

# Part 71 — Node Failure Test

## 73. Scenario

In a qualified environment, remove or stop one approved node according
to the platform procedure.

Measure:

``` text
detection time
Redis failover
pod recovery
volume behavior
application errors
P99
time to restore redundancy
```

---

# Part 72 — Zone Failure Test

## 74. Scenario

Where safe and supported, simulate a zone outage in nonproduction.

Validate:

``` text
placement
remaining capacity
volume accessibility
service routing
Redis recovery
application routing
```

---

# Part 73 — Recovery Validation

## 75. Recovery criteria

Record the first failed request, first sustained client recovery and full redundancy restoration separately. Compare acknowledged test writes against recovered records to assess data loss. Check the agreed recovery time and recovery point objectives before closing the incident.

Recovery is complete only when:

``` text
Redis redundancy restored
pods stable
volumes healthy
services/endpoints correct
application P99 normal
backlog/retries normal
alerts cleared for correct reason
```

---

# Part 74 — Observability Layers

## 76. Four Layers

Build dashboards for:

``` text
1. application/client
2. Redis Enterprise
3. Kubernetes
4. infrastructure
```

---

# Part 75 — Application Layer

## 77. Monitor

``` text
request latency
Redis command latency
timeouts
connection errors
retry rate
fallback/source load
```

---

# Part 76 — Redis Layer

## 78. Monitor

``` text
database availability
latency
CPU
memory
connections
replication
persistence
shard/node health
```

---

# Part 77 — Kubernetes Layer

## 79. Monitor

``` text
pod readiness
restarts
OOMKilled
Pending
evictions
node conditions
PVC status
events
```

---

# Part 78 — Infrastructure Layer

## 80. Monitor

``` text
disk IOPS
disk throughput
disk latency
disk queueing
network packets
drops
retransmissions
LB health
node CPU/memory
```

---

# Part 79 — Timeline Correlation

## 81. Incident Analysis

Use UTC timestamps and common aggregation windows. For example, a disk queue spike after a backup starts suggests a hypothesis. Compare unaffected nodes and repeat under a controlled workload before assigning cause.

Align:

``` text
application P99
Redis latency
pod events
node events
storage latency
network loss
change events
```

on one timeline.

Use the timeline to test competing explanations.

---

# Part 80 — Baseline

## 82. Healthy Reference

Capture during normal operation:

``` text
P50/P95/P99
ops/sec
CPU
memory
storage IOPS
storage latency
network throughput
connections
```

Without a baseline, "high" is difficult to interpret.

---

# Part 81 — Capacity Headroom

## 83. Production

Define thresholds for:

``` text
node CPU
node memory
PVC capacity
storage IOPS
storage throughput
network
pod placement
```

Include failure-state headroom.

---

# Part 82 — Failure Budget

## 84. Ask

Can the platform tolerate:

``` text
one pod?
one node?
one volume?
one zone?
one load balancer path?
```

The answer must be demonstrated, not assumed.

---

# Part 83 — Failure Scenario 1: PVC Pending

## 85. Test

Verify the test class is absent and use a disposable consumer. Admission may reject the request before a PVC exists. If accepted, compare the events with a valid delayed-binding control. Preserve the actual outcome.

In a disposable namespace, request an invalid/nonexistent StorageClass.

Observe:

``` text
PVC Pending
events
pod scheduling impact
```

---

# Part 84 — Failure Scenario 2: Storage Latency

## 86. Test

Use approved nonproduction storage-performance controls.

Observe correlation between storage latency and Redis/application P99.

---

# Part 85 — Failure Scenario 3: Storage Capacity

## 87. Test

Use a disposable volume to approach an approved alert threshold.

Do not fill a production Redis volume.

Validate alert and remediation.

---

# Part 86 — Failure Scenario 4: DNS Failure

## 88. Test

Break DNS only for an isolated test workload.

Observe:

``` text
resolution errors
connection behavior
retries
recovery
```

---

# Part 87 — Failure Scenario 5: NetworkPolicy

## 89. Test

Block an isolated test client's Redis path.

Verify policy is identified quickly.

---

# Part 88 — Failure Scenario 6: Packet Loss

## 90. Test

Inject bounded packet loss in a lab.

Measure:

``` text
retransmissions
timeouts
P99
retry amplification
```

---

# Part 89 — Failure Scenario 7: Node Failure

## 91. Test

Remove one approved nonproduction node.

Measure full Redis and application recovery.

---

# Part 90 — Failure Scenario 8: Node Drain

## 92. Test

Perform controlled maintenance.

Validate PDB, placement, storage, and Redis behavior.

---

# Part 91 — Failure Scenario 9: Zone Failure

## 93. Test

Use supported simulation/tabletop if real failure injection is unsafe.

Validate zone-level capacity and storage dependencies.

---

# Part 92 — Failure Scenario 10: Load-Balancer Path

## 94. Test

Fail an approved test backend/path.

Validate health checks, endpoint removal, client reconnection, and
recovery.

---

# Part 93 — Troubleshooting Matrix

## 95. Common Problems

| Symptom | Investigate |
| --- | --- |
| pod Pending + PVC Pending | StorageClass, CSI, quota, topology |
| pod Pending + PVC Bound | scheduler, zone affinity, attach and mount events |
| Redis P99 high + disk latency high | compare queueing, throughput, backup timing and CPU |
| Redis P99 high + disk normal | CPU, network, workload, Redis |
| service exists/no connectivity | endpoints, readiness, NetworkPolicy |
| intermittent connection timeout | packet loss, DNS, LB, client pool |
| one node unhealthy | node pressure, CNI, storage, hardware |
| failover slow | capacity, storage, network, Redis recovery |
| zone loss causes outage | placement/capacity/storage topology |
| PVC healthy but app slow | performance path, not object state |

---

# Part 94 — Runbook 1: PVC Pending

## 96. Procedure

If the claim is bound, investigate attachment and mount events on the pod instead. Confirm node affinity and CSI registration. Never delete the original PVC to force provisioning.

``` text
1. inspect PVC status/events.
2. inspect StorageClass.
3. inspect CSI health.
4. inspect quota.
5. inspect topology.
6. inspect pod scheduling.
7. correct supported storage dependency.
8. validate Redis reconciliation.
```

---

# Part 95 — Runbook 2: High Storage Latency

## 97. Procedure

``` text
1. confirm application impact.
2. inspect Redis P99.
3. inspect disk latency/queueing.
4. inspect IOPS/throughput.
5. inspect persistence/backup/recovery activity.
6. identify storage saturation or degradation.
7. reduce disruptive workload or scale/remediate storage.
8. validate return to baseline.
```

---

# Part 96 — Runbook 3: Redis Endpoint Unreachable

## 98. Procedure

Start from the affected client network. Verify the endpoint type before interpreting missing slices. Check TLS hostname and trust and differentiate connection timeouts from authentication or ACL errors.

``` text
1. test DNS.
2. inspect service.
3. inspect EndpointSlices.
4. inspect pod readiness.
5. inspect NetworkPolicy.
6. inspect LB/firewall path.
7. test approved connectivity.
8. validate client reconnection.
```

---

# Part 97 — Runbook 4: DNS Incident

## 99. Procedure

``` text
1. capture client error.
2. test resolution from approved workload.
3. inspect cluster DNS health.
4. inspect DNS service/endpoints.
5. inspect network policy/egress.
6. inspect client DNS caching.
7. restore resolver path.
8. validate new and existing connections.
```

---

# Part 98 — Runbook 5: Node Failure

## 100. Procedure

Establish whether the worker is isolated or powered off. Before replacing a stateful pod, confirm the old writer is fenced using the platform procedure. Avoid force deletion or forced volume attachment while ownership is uncertain.

``` text
1. identify failed node.
2. inspect Redis impact.
3. inspect pod/PVC state.
4. validate failover.
5. validate remaining capacity.
6. restore/replace node through platform procedure.
7. monitor Redis recovery/redundancy.
8. validate application SLO.
```

---

# Part 99 — Runbook 6: Node Maintenance

## 101. Procedure

Use the stop conditions in section 61. Return an eligible worker to service only after recovery checks. Record any pre-existing cordon and preserve it.

``` text
1. validate Redis health.
2. validate redundancy/headroom.
3. inspect PDB and placement.
4. cordon/drain using approved procedure.
5. monitor pod/volume movement.
6. monitor Redis/application SLO.
7. restore capacity.
8. validate steady state.
```

---

# Part 100 — Runbook 7: Zone Failure

## 102. Procedure

``` text
1. identify affected zone.
2. inventory lost nodes/volumes.
3. inspect Redis placement.
4. validate remaining capacity.
5. validate service/LB routing.
6. protect application traffic.
7. restore supported infrastructure/Redis redundancy.
8. validate recovery and document gaps.
```

---

# Part 101 — Runbook 8: Network Degradation

## 103. Procedure

``` text
1. confirm timeout/P99 impact.
2. inspect packet loss/retransmission/latency.
3. identify affected path/nodes.
4. inspect CNI and NetworkPolicy.
5. inspect LB/firewall.
6. control client retry amplification.
7. remediate network path.
8. validate Redis/application recovery.
```

---

# Part 102 — Storage Inventory Template

## 104. Record

``` text
Cluster:
Redis namespace:
StorageClass:
CSI driver:
Volume type:
Capacity/PVC:
IOPS:
Throughput:
Latency baseline:
Expansion supported:
Binding mode:
Reclaim policy:
Zones:
Monitoring:
Owner:
```

---

# Part 103 — Network Inventory Template

## 105. Record

``` text
CNI:
Cluster DNS:
Redis service:
Service type:
Load balancer:
Ports:
NetworkPolicies:
Firewall/security groups:
Client networks:
Cross-zone path:
Monitoring:
Owner:
```

---

# Part 104 — Failure-Domain Template

## 106. Record

``` text
Redis pod:
Redis role/shard:
Node:
Node pool:
Zone:
PVC:
PV zone:
Service path:
Failure impact:
Recovery path:
```

---

# Part 105 — Incident Evidence Template

## 107. Record

``` text
Start time:
Application symptom:
Redis symptom:
Affected pods:
Affected nodes:
Affected zone:
PVC/PV state:
Storage latency:
Storage IOPS:
Network loss:
DNS status:
LB status:
Recent changes:
Recovery time:
Root cause:
Corrective action:
```

---

# Part 106 — Production Acceptance

## 108. Storage

-   [ ] StorageClass documented.
-   [ ] CSI driver/version documented.
-   [ ] volume topology understood.
-   [ ] reclaim policy understood.
-   [ ] expansion procedure documented.
-   [ ] IOPS qualified.
-   [ ] throughput qualified.
-   [ ] P95/P99 storage latency baselined.
-   [ ] capacity alerts configured.
-   [ ] storage degradation runbook tested.

## 109. Networking

-   [ ] CNI documented.
-   [ ] Redis service/endpoints validated.
-   [ ] DNS path validated.
-   [ ] client DNS behavior understood.
-   [ ] load-balancer health checks validated.
-   [ ] firewall/security rules documented.
-   [ ] NetworkPolicies reviewed.
-   [ ] required Operator/Redis/DNS flows documented.
-   [ ] network degradation monitoring enabled.

## 110. Failure Domains

-   [ ] Redis placement mapped to nodes/zones.
-   [ ] PV topology mapped.
-   [ ] node N-1 validated.
-   [ ] zone failure requirement defined.
-   [ ] zone-loss capacity validated where required.
-   [ ] node drain tested.
-   [ ] node failure tested.
-   [ ] recovery time measured.
-   [ ] redundancy restoration validated.

## 111. Operational Acceptance

-   [ ] four-layer observability implemented.
-   [ ] healthy baseline recorded.
-   [ ] failure stop conditions documented.
-   [ ] ten failure scenarios completed.
-   [ ] eight runbooks reviewed.
-   [ ] production acceptance completed.

---

# 112. Knowledge Validation

1.  Why is Kubernetes object health not enough to prove Redis health?
2.  What is the PVC/PV/StorageClass/CSI relationship?
3.  What does a StorageClass define?
4.  Why can storage topology affect pod scheduling?
5.  Why must reclaim policy be understood?
6.  Why is storage expansion not always reversible?
7.  What are the three primary storage performance dimensions?
8.  Why can IOPS saturate before throughput?
9.  Why can throughput saturate before IOPS?
10. Why is P99 storage latency important?
11. What can queue depth indicate?
12. Why can burstable storage mislead short benchmarks?
13. Why test persistence and backup under application load?
14. Why is recovery often more resource-intensive than steady state?
15. What role does CNI play?
16. Why should EndpointSlices be inspected?
17. Why can DNS failure look like Redis failure?
18. Why does client DNS caching matter?
19. What can NetworkPolicy block?
20. Why can packet loss strongly affect P99?
21. Why is zone failure different from node failure?
22. Why should Redis/PV placement be mapped to failure domains?
23. Why must N-1 include storage and network?
24. Why can node disk pressure matter even when Redis PVC has space?
25. Why can Kubernetes eviction and Redis failover interact?
26. What does a PDB protect against?
27. Why should storage/network failure injection be isolated from
    production?
28. What four observability layers should be correlated?
29. Why is recovery not complete merely because objects are green?
30. What must pass before Kubernetes infrastructure is production-ready
    for Redis?

---

# 113. Hands-On Acceptance Checklist

-   [ ] Mapped Redis infrastructure dependencies.
-   [ ] Inspected StorageClasses.
-   [ ] Inspected Redis PVCs/PVs.
-   [ ] Recorded CSI driver.
-   [ ] Reviewed binding mode/reclaim policy.
-   [ ] Mapped PV topology.
-   [ ] Verified expansion capability.
-   [ ] Recorded storage IOPS/throughput/latency baseline.
-   [ ] Reviewed persistence I/O.
-   [ ] Reviewed backup I/O.
-   [ ] Reviewed recovery I/O.
-   [ ] Identified CNI.
-   [ ] Inspected Redis services.
-   [ ] Inspected EndpointSlices.
-   [ ] Tested DNS from approved diagnostic workload.
-   [ ] Reviewed NetworkPolicies.
-   [ ] Reviewed load-balancer/firewall path.
-   [ ] Mapped Redis pods to nodes/zones.
-   [ ] Mapped PVs to zones.
-   [ ] Reviewed node pressure signals.
-   [ ] Reviewed PDBs.
-   [ ] Tested approved node drain.
-   [ ] Tested PVC Pending failure.
-   [ ] Tested isolated DNS failure.
-   [ ] Tested isolated NetworkPolicy failure.
-   [ ] Tested bounded packet-loss scenario.
-   [ ] Tested node failure.
-   [ ] Completed zone-failure test/tabletop.
-   [ ] Validated recovery.
-   [ ] Completed ten failure scenarios.
-   [ ] Completed eight runbooks.
-   [ ] Completed production acceptance.

---

# 114. Cleanup

Read-only checks require no rollback. Remove only the faults and resources recorded for this run. Confirm reclaim policy and disposal approval before removing a test claim. Check each affected namespace and node. Event creation time orders event objects and may omit later repeated occurrences.


Restore:

``` text
temporary NetworkPolicies
fault-injection rules
test DNS overrides
temporary load-balancer changes
test workloads
test PVCs
node cordons where appropriate
```

Verify:

```bash
k get node "${NODE:?}" -L topology.kubernetes.io/zone
k get pods,pvc -n "${REC_NS:?}"
k get events -n "$REC_NS" --sort-by=.metadata.creationTimestamp
k get services -n "${SVC_NS:?}"
```

Confirm:

``` text
Redis Enterprise healthy
REC/REDB healthy
all intended nodes available
storage healthy
DNS healthy
services/endpoints correct
NetworkPolicies restored
application P99 at baseline
```

Never delete production PVCs/PVs as tutorial cleanup.

Never fill, detach, corrupt, or latency-inject production Redis storage
for a lab.

---

# 115. Key Takeaways

1.  Redis Enterprise Kubernetes availability depends on storage,
    networking, nodes, and failure-domain design.
2.  A Bound PVC does not prove acceptable storage performance.
3.  Storage must be qualified for IOPS, throughput, and tail latency.
4.  Storage topology can constrain Redis pod recovery.
5.  Reclaim and expansion behavior must be understood before incidents.
6.  Persistence, backup, and recovery can create significant I/O.
7.  Recovery capacity can be more demanding than steady state.
8.  CNI health affects pod connectivity.
9.  Inspect EndpointSlices when the Service uses backend endpoints.
10. DNS is part of the Redis application path.
11. Client DNS caching can affect endpoint transitions.
12. NetworkPolicy must permit all required Redis, Operator, DNS, and
    monitoring flows.
13. Packet loss and jitter can drive tail latency and retries.
14. Load balancers and infrastructure firewalls are outside Kubernetes
    service state but inside the application path.
15. Node failure and zone failure are different resilience tests.
16. Redis and PV placement must be mapped to failure domains.
17. N-1 must include CPU, memory, storage, network, and Redis placement.
18. Node root-disk pressure is separate from Redis PVC capacity.
19. Kubernetes eviction and Redis failover must be tested together.
20. PDBs protect voluntary disruption but cannot prevent infrastructure
    failure.
21. Failure injection must use isolated nonproduction environments and
    stop conditions.
22. Recovery is not complete until redundancy and application SLO are
    restored.
23. Application, Redis, Kubernetes, and infrastructure telemetry should
    share a timeline.
24. Healthy baselines are essential for incident comparison.
25. Production readiness requires demonstrated storage, network, node,
    zone and recovery behavior.

---

# 116. References

Validate storage classes, CSI behavior, supported volume configurations,
networking requirements, failure-domain recommendations, and operational
procedures against the exact Redis Enterprise Kubernetes Operator
version, Kubernetes platform, storage provider, and current official
documentation.

- [Redis persistent volume requirements](https://redis.io/docs/latest/operate/kubernetes/recommendations/persistent-volumes/)
- [Redis node selection](https://redis.io/docs/latest/operate/kubernetes/recommendations/node-selection/)
- [Redis database connectivity](https://redis.io/docs/latest/operate/kubernetes/networking/database-connectivity/)
- [Redis Kubernetes networking](https://redis.io/docs/latest/operate/kubernetes/networking/)
- [Kubernetes StorageClasses](https://kubernetes.io/docs/concepts/storage/storage-classes/)
- [Persistent volumes and claims](https://kubernetes.io/docs/concepts/storage/persistent-volumes/)
- [Service routing](https://kubernetes.io/docs/concepts/services-networking/service/)
- [EndpointSlices](https://kubernetes.io/docs/concepts/services-networking/endpoint-slices/)
- [DNS for Services and pods](https://kubernetes.io/docs/concepts/services-networking/dns-pod-service/)
- [Network policies](https://kubernetes.io/docs/concepts/services-networking/network-policies/)
- [Node-pressure eviction](https://kubernetes.io/docs/concepts/scheduling-eviction/node-pressure-eviction/)
- [Disruptions and budgets](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)

---

# Next Chapter

[Chapter 64 — Redis Enterprise Kubernetes Upgrade, Backup & Recovery Operations](64-redis-enterprise-kubernetes-upgrade-backup-recovery-operations.md)

Chapter 64 will combine lifecycle and resilience operations:
Operator/CRD/Redis Enterprise upgrade sequencing, Kubernetes
compatibility, preflight checks, backups, restore validation, node
maintenance, rollback boundaries, failed-upgrade recovery, disaster
recovery drills, GitOps coordination, observability, failure scenarios,
troubleshooting, runbooks, and production acceptance.
