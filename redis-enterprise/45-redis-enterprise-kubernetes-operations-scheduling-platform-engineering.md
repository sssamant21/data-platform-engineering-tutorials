# Chapter 45 — Redis Enterprise Kubernetes Operations, Scheduling & Platform Engineering

[← Previous · 44](44-redis-enterprise-governance-standards-operational-readiness-engineering.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 46 →](46-redis-enterprise-cloud-infrastructure-networking-storage-engineering.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 7 — Platform, Cloud & Database Service Operations\
**Level:** Advanced → Production Kubernetes Platform Engineering\
**Audience:** SREs, DBREs, Platform Engineers, Kubernetes
Administrators, Redis Administrators\
**Lab type:** Operator and CRD discovery, topology inspection,
scheduling, node labels, affinity/anti-affinity, taints/tolerations,
resource requests and limits, storage, disruption controls, node drains,
failure domains, monitoring, backup integration, controlled failure
injection, troubleshooting, runbooks, and production acceptance

------------------------------------------------------------------------

# 1. Objective

Running Redis Enterprise on Kubernetes introduces an additional control
plane between Redis and the infrastructure.

Separate two paths when investigating an outage.

- **Data path.** Clients resolve a database endpoint and connect to a Redis proxy that routes requests to shards. Check the actual Service, external routing and TLS configuration.
- **Control path.** The operator watches custom resources, reconciles desired state and manages dependent objects. Kubernetes schedules pods and coordinates networking and storage. An operator outage can delay repairs while existing client traffic continues.

A Redis incident can therefore originate from:

```text
Redis
Kubernetes
node
storage
network
operator
configuration
application
```

By the end of this chapter, you should be able to:

-   understand the Redis Enterprise Kubernetes architecture;
-   inventory operator and CRD versions;
-   validate version compatibility;
-   inspect Redis Enterprise custom resources;
-   understand scheduling and placement;
-   use labels, affinity, anti-affinity, taints, and tolerations safely;
-   design failure-domain placement;
-   size CPU and memory resources;
-   understand persistent storage dependencies;
-   plan PodDisruptionBudgets;
-   perform safe node maintenance;
-   troubleshoot Pending, restarting, and unhealthy Redis pods;
-   analyze node pressure and eviction;
-   validate networking and DNS;
-   integrate monitoring and backup;
-   rehearse Kubernetes failures;
-   operate production Kubernetes runbooks.

------------------------------------------------------------------------

# 2. Core Production Principle

Do not troubleshoot Redis on Kubernetes as if Kubernetes does not exist.

Always consider both layers:

```text
Redis health
+
Kubernetes health
```

------------------------------------------------------------------------

# Part 1 --- Architecture

## 3. Components

A Redis Enterprise Kubernetes deployment can include:

```text
Redis Enterprise operator
Redis Enterprise cluster resources
Redis Enterprise database resources
pods
services
persistent volumes
secrets
configuration
Kubernetes nodes
```

Exact resource names and schemas depend on the deployed Redis Enterprise
operator/version.

------------------------------------------------------------------------

# Part 2 --- Operator

## 4. Responsibility

The operator reconciles declared Redis Enterprise state with Kubernetes
resources.

Conceptually:

```text
desired custom resource
       |
       v
operator reconciliation
       |
       v
Redis Enterprise resources
```

------------------------------------------------------------------------

# Part 3 --- Reconciliation

## 5. Important

Manual changes to operator-managed resources may be reverted.

Before modifying a generated Kubernetes object, determine whether:

```text
operator owns it
GitOps owns it
platform automation owns it
```

Change the authoritative source instead of fighting reconciliation.

A RedisEnterpriseCluster (REC) describes the Redis cluster. A RedisEnterpriseDatabase (REDB) describes a database managed through the database controller. A Redis node pod can host multiple shards. Map the pod to its Kubernetes worker and map shards to Redis nodes separately. Deleting a managed REDB can delete its database. Exclude these objects from routine lab cleanup and unreviewed GitOps pruning.

------------------------------------------------------------------------

# Part 4 --- Version Inventory

## 6. Record

Maintain:

```text
Kubernetes version
Redis Enterprise operator version
Redis Enterprise version
CRD versions
container images
storage driver/CSI version
monitoring integration
```

------------------------------------------------------------------------

# Part 5 --- Compatibility

## 7. Validate

Before upgrade or platform maintenance, validate the exact supported
compatibility matrix for:

```text
Kubernetes
operator
Redis Enterprise
CRDs
```

Do not assume the newest versions are mutually compatible.

Distinguish Kubernetes API versions served by the custom resource definition (CRD) from its storage version and the operator image release. Compare the installed operator image digest and CRD schema to the release bundle. A resource short name alone cannot establish support.

------------------------------------------------------------------------

# Part 6 --- CRD Discovery

## 8. Lab Commands

Use a fresh Bash shell with a trusted kubeconfig. Replace the sample values with approved lab identifiers. Confirm the context, cluster server and user against the lab inventory before querying. Run each block separately and stop on errors. Cluster-wide listings require additional authorization. If restricted, use a platform-provided inventory and namespace-scoped queries. Never paste raw logs, events or descriptions into a ticket without redaction.

```bash
set -o pipefail
ctx=redis-training
ns=redis-lab
opns=redis-lab
appns=app-lab
kubectl config get-contexts "$ctx"
k() { kubectl --context="${ctx:?}" --request-timeout=15s "$@"; }
k config view --minify -o jsonpath='{.clusters[0].cluster.server}{"\n"}'
```

After confirmation, discover CRDs and use the exact names returned. The following examples assume standard Redis resource names.

```bash
k get crd | grep -i redis
```

```bash
crd=redisenterpriseclusters.app.redislabs.com
k get crd "$crd" -o 'custom-columns=NAME:.metadata.name,VERSIONS:.spec.versions[*].name,SERVED:.spec.versions[*].served,STORAGE:.spec.versions[*].storage'
```

Set the following example names as you identify objects. Refresh them whenever a pod or volume changes. Use the application-facing Service and its actual namespace.

```bash
pod=rec-lab-0
container=redis-enterprise-node
node=lab-worker-1
pvc=lab-claim
pv=lab-volume
pdb=lab-budget
service=lab-db
svcns=redis-lab
```

------------------------------------------------------------------------

# Part 7 --- Operator Discovery

## 9. Locate

Use the operator installation record to identify its namespace. Verify the deployment image, available replicas and recent events. A name filter may miss a renamed deployment.

```bash
k get deployments -n "$opns" -o wide
k get pods -n "$opns" -o wide
```

------------------------------------------------------------------------

# Part 8 --- Resource Inventory

## 10. Inspect

Use:

```bash
k api-resources | grep -i redis
```

Then inspect the exact custom resources installed by your Redis
Enterprise operator.

Where discovery lists the REC and REDB aliases, check each resource in its own watched namespace. Use the fully qualified resource names if aliases are ambiguous.

```bash
dbns=redis-lab
k get rec -n "$ns"
k get redb -n "$dbns"
k explain redisenterprisecluster.spec
```

Compare desired and reported state, conditions where exposed, and operator events. A missing resource can indicate a wrong namespace, disabled controller or uninstalled CRD. Treat Forbidden as an access issue.

------------------------------------------------------------------------

# Part 9 --- Namespaces

## 11. Boundary

Document:

```text
operator namespace
Redis Enterprise namespace
application namespaces
monitoring namespace
backup integration
```

Namespace boundaries affect RBAC, secrets, policies, and
troubleshooting.

------------------------------------------------------------------------

# Part 10 --- Pod Inventory

## 12. Commands

```bash
k get pods -n "$ns" -o wide
```

Record:

```text
pod
node
status
restarts
IP
age
```

------------------------------------------------------------------------

# Part 11 --- Node Inventory

## 13. Commands

```bash
k get nodes -o wide
k describe node "$node"
```

Inspect:

```text
capacity
allocatable
conditions
labels
taints
```

------------------------------------------------------------------------

# Part 12 --- Scheduling

## 14. Scheduler Inputs

Pod placement can depend on:

```text
resource requests
node selectors
node affinity
pod anti-affinity
taints/tolerations
topology constraints
volume topology
```

------------------------------------------------------------------------

# Part 13 --- Node Labels

## 15. Purpose

Labels can identify:

```text
node pool
zone
instance class
storage capability
dedicated workload
```

Example inspection:

```bash
k get nodes --show-labels
```

------------------------------------------------------------------------

# Part 14 --- Node Selectors

## 16. Use Carefully

A selector can ensure Redis runs only on approved nodes.

Too-restrictive selectors can leave pods Pending.

------------------------------------------------------------------------

# Part 15 --- Node Affinity

## 17. Flexible Placement

Affinity can express:

```text
required placement
preferred placement
```

Use required rules only when the cluster has enough matching capacity.

------------------------------------------------------------------------

# Part 16 --- Pod Anti-Affinity

## 18. Failure Isolation

Anti-affinity can reduce the chance that redundant Redis components
share the same failure domain.

But overly strict anti-affinity can block scheduling during maintenance.

For versions following the linked Redis node selection guide, REC node pods from the same cluster normally occupy different workers. Inspect the effective pod rules. A three-pod cluster on three workers may need a fourth eligible worker to replace a pod during a drain.

------------------------------------------------------------------------

# Part 17 --- Topology Spread

## 19. Goal

Spread critical pods across:

```text
nodes
zones
failure domains
```

where supported by the Redis Enterprise architecture and Kubernetes
design.

For REC rack awareness, check the installed schema for `spec.rackAwarenessNodeLabel`. Every eligible worker needs the selected label, commonly `topology.kubernetes.io/zone`. Missing labels can prevent reconciliation. Verify any explicit anti-affinity topology key matches the rack label. Check actual primary and replica shard distribution again after restarts. Pod spread alone cannot prove shard separation.

------------------------------------------------------------------------

# Part 18 --- Taints

## 20. Dedicated Nodes

```bash
k get node "$node" -o jsonpath='{.spec.taints}{"\n"}'
```

An unmatched NoSchedule taint blocks ordinary new scheduling. PreferNoSchedule is a soft preference. NoExecute can also evict existing pods that lack a matching toleration or whose toleration expires. Verify the deployed REC schema before configuring `spec.podTolerations`.

------------------------------------------------------------------------

# Part 19 --- Tolerations

## 21. Not Placement by Themselves

A toleration permits scheduling onto a tainted node.

It does not necessarily force the pod onto that node.

Combine with appropriate placement rules when required.

------------------------------------------------------------------------

# Part 20 --- Dedicated Redis Node Pool

## 22. Benefits

Possible advantages:

```text
resource isolation
predictable CPU/memory
controlled maintenance
failure-domain planning
```

Evaluate cost and operational complexity.

------------------------------------------------------------------------

# Part 21 --- Resource Requests

## 23. Scheduler

CPU/memory requests influence scheduling.

If requests exceed available allocatable capacity:

```text
pod -> Pending
```

Check each eligible worker separately. Subtract existing scheduled requests from allocatable resources and compare with the incoming pod’s effective requests, including applicable init containers, sidecars and overhead. Current utilization alone is insufficient.

| Candidate worker | Free requested CPU capacity | Free requested memory capacity | Volume zone | Result for 4 CPU and 12 GiB, zone A only |
|---|---:|---:|---|---|
| A1 | 6 | 8 GiB | A | Insufficient memory |
| A2 | 2 | 16 GiB | A | Insufficient CPU |
| B1 | 8 | 32 GiB | B | Volume cannot attach here |

Even though zone A has 8 CPU and 24 GiB free in aggregate, no single worker fits. Provide a matching worker in zone A and recheck affinity, taints, attachment limits and Redis redundancy before maintenance.

------------------------------------------------------------------------

# Part 22 --- CPU Limits

## 24. Caution

CPU limits can cause throttling.

For latency-sensitive Redis workloads, understand the platform and Redis
Enterprise vendor guidance before applying restrictive CPU limits.

Monitor throttling when limits are used.

------------------------------------------------------------------------

# Part 23 --- Memory Limits

## 25. Critical

Memory limits can trigger container termination if usage exceeds the
limit.

Redis memory planning must include:

```text
dataset
process overhead
buffers
replication
persistence
operational headroom
```

------------------------------------------------------------------------

# Part 24 --- OOMKilled

## 26. Diagnose

Check:

```bash
k describe pod "$pod" -n "$ns"
```

and:

```bash
k get pod "$pod" -n "$ns" \
  -o jsonpath='{.status.containerStatuses[*].lastState}'
```

Correlate with memory metrics.

Check the affected container’s current and previous termination reason, node kernel events and memory usage near the failure. Exit code 137 alone cannot identify an out-of-memory kill. A kubelet node-pressure eviction can instead terminate the whole pod.

------------------------------------------------------------------------

# Part 25 --- Node Memory Pressure

## 27. Condition

Inspect:

```bash
k describe node "$node"
```

Look for:

```text
MemoryPressure
DiskPressure
PIDPressure
```

Node pressure can affect Redis even when Redis itself is correctly
configured.

------------------------------------------------------------------------

# Part 26 --- Kubernetes Eviction

## 28. Distinguish

Kubernetes pod eviction is not Redis key eviction.

```text
Redis eviction      -> keys removed due to Redis memory policy
Kubernetes eviction -> pod removed during disruption or under pressure
```

Do not confuse the two during incidents.

------------------------------------------------------------------------

# Part 27 --- Persistent Storage

## 29. Dependency

Where persistent volumes are used, inventory:

```text
StorageClass
PVC
PV
CSI driver
capacity
IOPS/throughput
zone
reclaim policy
```

------------------------------------------------------------------------

# Part 28 --- PVC Inspection

## 30. Commands

```bash
k get pvc -n "$ns"
k describe pvc "$pvc" -n "$ns"
```

------------------------------------------------------------------------

# Part 29 --- PV Inspection

## 31. Commands

```bash
k get pv
k describe pv "$pv"
```

Understand the relationship between Redis data, PVCs, and infrastructure
disks.

------------------------------------------------------------------------

# Part 30 --- Storage Performance

## 32. Watch

Persistence, backup, restore, and recovery can expose storage
bottlenecks.

Monitor:

```text
latency
IOPS
throughput
queueing
capacity
```

at the infrastructure layer.

------------------------------------------------------------------------

# Part 31 --- Volume Topology

## 33. Scheduling

A volume may constrain which zone/node can host a pod.

During rescheduling, check volume topology before assuming scheduler
failure.

Check the bound PV’s node affinity. For supported drivers, a StorageClass using WaitForFirstConsumer can delay binding until pod placement constraints are known. A Pending claim may therefore be expected. This setting does not relocate an existing bound volume.

------------------------------------------------------------------------

# Part 32 --- Reclaim Policy

## 34. Understand

Know whether the StorageClass/PV policy is:

```text
Retain
Delete
```

or another supported behavior.

Never discover data-destruction semantics during an incident.

Read the actual PV reclaim policy before changing a claim. Delete can remove the backing disk. Retain leaves manual recovery and disposal work. Never delete a claim to clear a mount error.

------------------------------------------------------------------------

# Part 33 --- PodDisruptionBudget

## 35. Purpose

PDBs can limit simultaneous voluntary disruption.

They do not guarantee application availability by themselves.

A PodDisruptionBudget (PDB) constrains voluntary evictions through the Eviction API. Direct deletion, workload-controller rollouts and kubelet pressure evictions can bypass this protection. A PDB cannot prevent a worker crash. An [involuntary outage](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/) still counts against the budget. Check `status.disruptionsAllowed` before a drain and verify Redis redundancy separately. Check every affected workload on the node.

------------------------------------------------------------------------

# Part 34 --- PDB Inspection

## 36. Command

```bash
k get pdb -n "$ns"
k describe pdb "$pdb" -n "$ns"
```

Understand:

```text
minAvailable
maxUnavailable
disruptionsAllowed
```

Match the selector to pod labels. A budget specifies either minAvailable or maxUnavailable. Compare status.observedGeneration with metadata.generation and check currentHealthy, desiredHealthy and disruptionsAllowed. For three healthy pods and minAvailable of two, one healthy eviction may be allowed. With one already unavailable, expect no further healthy eviction. Use live status and inspect unhealthyPodEvictionPolicy for unhealthy pods. Missing or stale status requires investigation.

------------------------------------------------------------------------

# Part 35 --- PDB vs. Drain

## 37. Expected

A node drain may block because disruption would violate the PDB.

That can be correct protection, not an error.

------------------------------------------------------------------------

# Part 36 --- Node Drain

## 38. Prechecks

Before maintenance:

```text
Redis health
replication/redundancy
capacity
pod placement
PDB
volume topology
other node availability
```

------------------------------------------------------------------------

# Part 37 --- Drain Safety

## 39. Do Not Force Blindly

Avoid overriding disruption protections merely to make a drain complete.

Understand Redis Enterprise maintenance guidance first.

Do not bypass the Eviction API with --disable-eviction. The --force flag concerns unmanaged pods and does not override a PDB. Review DaemonSets and local storage separately. Stop on a blocked eviction, lost redundancy, failed volume attachment or breach of the approved client error or latency limit. Keep the next node untouched.

------------------------------------------------------------------------

# Part 38 --- Cordon

## 40. Purpose

Cordon marks a node unschedulable for ordinary placements. Existing pods stay in place. DaemonSets, pods tolerating the unschedulable taint and direct node bindings can be exceptions. Record the node UID and initial scheduling state before maintenance.

------------------------------------------------------------------------

# Part 39 --- Uncordon

## 41. After Maintenance

Only the responsible maintenance owner should restore scheduling after checking node readiness, storage, networking and concurrent work. Keep any pre-existing cordon intact. Verify Redis health, placement, replication and client signals before advancing.

------------------------------------------------------------------------

# Part 40 --- Node Failure

## 42. Unplanned

When a node fails, investigate:

```text
Redis failover
pod rescheduling
volume availability
remaining capacity
PDB/topology
client recovery
```

------------------------------------------------------------------------

# Part 41 --- Failure Domains

## 43. Node

Do not place all redundant Redis components on one Kubernetes node.

------------------------------------------------------------------------

# Part 42 --- Zone

## 44. AZ/Zone

Where architecture supports multi-zone placement, verify Redis
redundancy is actually distributed across intended zones.

------------------------------------------------------------------------

# Part 43 --- Capacity After Failure

## 45. N-1

The remaining nodes must have enough:

```text
CPU
memory
network
storage
```

to handle the workload and recovery.

------------------------------------------------------------------------

# Part 44 --- Cluster Autoscaler

## 46. Interaction

Autoscaling can add/remove Kubernetes nodes, but Redis Enterprise
placement and persistent storage may impose constraints.

Do not assume autoscaler behavior alone guarantees Redis availability.

------------------------------------------------------------------------

# Part 45 --- Scale Down Risk

## 47. Important

Node-pool scale-down can cause disruption.

Validate:

```text
PDB
Redis topology
persistent volume placement
minimum node count
failure domains
```

------------------------------------------------------------------------

# Part 46 --- HPA

## 48. Application Side

Application HPA can dramatically increase Redis:

```text
connections
ops/sec
network
```

Redis capacity planning must include maximum application scale.

------------------------------------------------------------------------

# Part 47 --- Redis Scaling

## 49. Product-Specific

Scale Redis Enterprise using supported Redis Enterprise/operator
procedures.

Do not treat Redis pods like a generic stateless Deployment.

------------------------------------------------------------------------

# Part 48 --- Services

## 50. Inspect

```bash
k get svc -n "$svcns"
k describe svc "$service" -n "$svcns"
```

Check:

```text
type
cluster IP
ports
selectors
endpoints
```

------------------------------------------------------------------------

# Part 49 --- Endpoint Discovery

## 51. Validate

For a Service backed by EndpointSlices, inspect all slices and compare the Service port, target port, address type, ready and terminating conditions with the expected backends.

```bash
k get endpointslices.discovery.k8s.io -n "$svcns" \
  -l "kubernetes.io/service-name=$service" -o wide
k describe endpointslices.discovery.k8s.io -n "$svcns" \
  -l "kubernetes.io/service-name=$service"
```

Missing ready addresses can indicate a selector mismatch or failed readiness checks. Inspect publishNotReadyAddresses before interpreting readiness. ExternalName Services rely on DNS aliases and normally have no backing slices.

------------------------------------------------------------------------

# Part 50 --- DNS

## 52. Troubleshooting

Inside an approved diagnostic container with the same DNS settings and relevant policy labels as the application, set the actual Service name and namespace. This example assumes the cluster DNS search path.

```bash
nslookup lab-db.redis-lab
```

For failures, inspect the resolver search list, cluster domain, DNS service and permitted DNS traffic. A successful lookup does not verify the destination port, TLS certificate or authentication.

------------------------------------------------------------------------

# Part 51 --- NetworkPolicy

## 53. Security

```bash
k get networkpolicy -n "$appns"
k get networkpolicy -n "$ns"
```

Confirm the network plugin enforces NetworkPolicy. Inspect policies selecting the source pod for egress and destination pod for ingress in their actual namespaces. Both directions must permit the flow when isolated. Within each direction, matching allow rules combine. Adding a default-deny policy cannot cancel an existing allow. Include DNS and any proxy path in the investigation.

------------------------------------------------------------------------

# Part 52 --- Connectivity Test

## 54. From Application Namespace

Use an approved diagnostic container and test:

```text
DNS
TCP connection
TLS
Redis authentication
```

in that order.

Use the actual database endpoint, expected hostname, trusted CA and a least-privilege test identity. Keep credentials out of shell arguments and logs. Separate a TLS validation error, failed authentication and an authenticated ACL denial. A successful PING only verifies that operation.

------------------------------------------------------------------------

# Part 53 --- TLS Secrets

## 55. Rotation

When Kubernetes Secrets or external secret controllers deliver TLS
material, validate:

```text
secret updated
pod/operator reload behavior
client trust
certificate actually served
```

------------------------------------------------------------------------

# Part 54 --- External Secret Integration

## 56. Failure Mode

If an external secret provider fails:

```text
existing secret may remain
new pod may fail
rotation may fail
```

Understand controller behavior.

------------------------------------------------------------------------

# Part 55 --- RBAC

## 57. Kubernetes Access

Operator and administrators require Kubernetes permissions.

Use least privilege and validate ServiceAccount/Role/RoleBinding or
ClusterRole bindings according to product requirements.

------------------------------------------------------------------------

# Part 56 --- Operator Service Account

## 58. Do Not Arbitrarily Restrict

Changing operator RBAC without understanding required permissions can
break reconciliation.

Validate against official operator documentation.

------------------------------------------------------------------------

# Part 57 --- Admission Policies

## 59. Compatibility

Admission controllers/policies can reject Redis Enterprise resources.

Check events when creation/update unexpectedly fails.

Capture the API rejection and parent controller events. A rejected creation may leave no pod object to describe.

------------------------------------------------------------------------

# Part 58 --- Pod Security

## 60. Policies

Pod-security controls can affect:

```text
user/group
capabilities
volumes
host access
```

Validate operator compatibility before enforcement changes.

------------------------------------------------------------------------

# Part 59 --- Kubernetes Events

## 61. Essential

```bash
k get events -n "$ns" \
  --sort-by='.metadata.creationTimestamp'
```

Events can reveal:

```text
FailedScheduling
FailedMount
BackOff
Unhealthy
Evicted
```

Sorting by creation time helps locate initial events. Repeated events may be aggregated. Check the latest observation and count against timestamped logs. Events expire, so absence of an event cannot rule out failure.

------------------------------------------------------------------------

# Part 60 --- Describe Pod

## 62. First-Line Tool

```bash
k describe pod "$pod" -n "$ns"
```

Review:

```text
state
last state
readiness
conditions
volumes
node
events
```

------------------------------------------------------------------------

# Part 61 --- Logs

## 63. Current

```bash
k logs "$pod" -n "$ns" -c "$container" --timestamps --since=15m --tail=200
```

For a restarted container:

```bash
k logs "$pod" -n "$ns" \
  -c "$container" --timestamps --since=15m --tail=200 --previous
```

Previous logs cover the previous instance of that container in the same pod if retained. Use centralized logs for replaced pods, older failures or a longer incident window.

------------------------------------------------------------------------

# Part 62 --- Operator Logs

## 64. Reconciliation

When custom resources do not converge, inspect operator logs using the
discovered operator pod/deployment.

Correlate by timestamp and resource.

------------------------------------------------------------------------

# Part 63 --- Pending Pod

## 65. Decision Tree

1. If the pod does not exist, check its parent controller, API rejection, quota, admission and operator reconciliation.
2. If PodScheduled is false, inspect FailedScheduling events for requests, affinity, taints and volume binding. Check the individual candidate workers.
3. If a node is assigned but the pod remains Pending, inspect init containers, sandbox creation, image pulls, secret references and mount events.
4. During maintenance, separately inspect whether a PDB is blocking eviction of an existing pod. A PDB does not reserve capacity for a replacement.

------------------------------------------------------------------------

# Part 64 --- CrashLoopBackOff

## 66. Decision Tree

```text
CrashLoopBackOff
  |
  +-- application/process error?
  +-- config/secret?
  +-- TLS?
  +-- storage?
  +-- memory/OOM?
  +-- version incompatibility?
```

Check current and previous logs.

------------------------------------------------------------------------

# Part 65 --- ImagePullBackOff

## 67. Check

```text
image name/tag
registry connectivity
imagePullSecret
registry permissions
DNS
```

------------------------------------------------------------------------

# Part 66 --- FailedMount

## 68. Check

```text
PVC/PV
CSI driver
zone
attachment
permissions
storage service
```

------------------------------------------------------------------------

# Part 67 --- Readiness Failure

## 69. Important

A Running pod is not necessarily ready.

Inspect readiness conditions and Redis Enterprise health.

------------------------------------------------------------------------

# Part 68 --- Liveness

## 70. Caution

Do not modify liveness/readiness probes casually to suppress failures.

Fix the underlying issue or follow vendor guidance.

Failed readiness normally removes a pod from ready Service traffic. Repeated startup or liveness probe failures reaching the configured threshold can trigger container restarts. Review probe timing alongside storage recovery and startup logs.

------------------------------------------------------------------------

# Part 69 --- Restart Count

## 71. Trend

```bash
k get pods -n "$ns"
```

A rising restart count can indicate instability even if pods are
currently Running.

------------------------------------------------------------------------

# Part 70 --- Node CPU Contention

## 72. Investigate

Check:

```text
node CPU
pod CPU
requests
limits
CPU throttling
other workloads
```

Dedicated nodes may reduce noisy-neighbor risk.

------------------------------------------------------------------------

# Part 71 --- Node Memory Pressure

## 73. Investigate

Check:

```text
Redis memory
container memory
node memory
requests/limits
eviction events
other workloads
```

------------------------------------------------------------------------

# Part 72 --- Disk Pressure

## 74. Node

`DiskPressure` can disrupt scheduling and workloads.

Investigate:

```text
node filesystem
container images
logs
ephemeral storage
free bytes and inodes on node or image filesystems
```

------------------------------------------------------------------------

# Part 73 --- Ephemeral Storage

## 75. Often Missed

Logs and temporary files can consume node ephemeral storage even when
Redis persistent volumes are healthy.

------------------------------------------------------------------------

# Part 74 --- Monitoring

## 76. Layers

Monitor:

```text
Redis database
Redis node/shard
Redis Enterprise
operator
pod/container
Kubernetes node
PVC/storage
network
```

------------------------------------------------------------------------

# Part 75 --- Dashboard Correlation

## 77. Same Timeline

Correlate:

```text
Redis P99
pod restart
node pressure
Kubernetes event
storage latency
operator reconciliation
```

on one incident timeline.

------------------------------------------------------------------------

# Part 76 --- Alerting

## 78. Useful Kubernetes Alerts

Examples:

```text
Redis pod not ready
restart spike
Pending pod
node not ready
memory pressure
disk pressure
PVC capacity
operator unavailable
reconciliation failure
```

Tune alerts to architecture.

------------------------------------------------------------------------

# Part 77 --- Monitoring the Operator

## 79. Important

If the operator is unhealthy, Redis may continue serving while
lifecycle/reconciliation operations fail.

Alert separately on operator health.

------------------------------------------------------------------------

# Part 78 --- Backup Integration

## 80. Validate

Understand:

```text
Redis Enterprise backup mechanism
object storage/network dependency
credentials
Kubernetes secret dependency
restore workflow
```

Perform an isolated restore with a new target and verify application data, expiry behavior, credentials and recovery time. Never import over a serving database during a drill.

------------------------------------------------------------------------

# Part 79 --- Backup Is Not PVC Snapshot by Default

## 81. Caution

Do not assume an arbitrary Kubernetes volume snapshot is a supported
Redis Enterprise backup.

Use supported Redis Enterprise backup/recovery procedures.

------------------------------------------------------------------------

# Part 80 --- Disaster Recovery

## 82. Include Kubernetes Dependencies

DR must account for:

```text
operator
CRDs/manifests
secrets
certificates
storage
network
DNS
Redis backup
application routing
```

------------------------------------------------------------------------

# Part 81 --- GitOps

## 83. Desired State

If GitOps manages Redis Enterprise resources:

```text
Git
  |
controller
  |
Kubernetes CR
  |
Redis operator
  |
Redis Enterprise
```

Know which controller owns which layer.

------------------------------------------------------------------------

# Part 82 --- GitOps During Incident

## 84. Avoid Configuration Fight

An emergency manual fix may be reverted by GitOps.

Use the approved incident procedure for reconciliation control.

------------------------------------------------------------------------

# Part 83 --- Change Management

## 85. Kubernetes Changes

Treat changes to:

```text
node pool
storage class
network policy
operator
CRD
resources
affinity
PDB
```

as Redis-impacting production changes.

------------------------------------------------------------------------

# Part 84 --- Node Pool Upgrade

## 86. Plan

Before upgrading Kubernetes nodes:

```text
verify Redis health
verify N-1 capacity
verify PDB
verify placement
verify storage
cordon/drain according to supported process
validate after each node
```

------------------------------------------------------------------------

# Part 85 --- Kubernetes Upgrade

## 87. Compatibility First

Before Kubernetes control-plane/node upgrade:

```text
check Redis operator support
check Redis Enterprise support
check CRD compatibility
check CSI/network plugin compatibility
```

------------------------------------------------------------------------

# Part 86 --- Operator Upgrade

## 88. Separate Change

Treat operator upgrades as controlled production changes.

Validate:

```text
supported source/target
CRD changes
Redis Enterprise compatibility
rollback/recovery
```

------------------------------------------------------------------------

# Part 87 --- Redis Enterprise Upgrade

## 89. Use Chapter 42

Apply the upgrade/change engineering principles from Chapter 42 plus
Kubernetes-specific compatibility and scheduling checks.

------------------------------------------------------------------------

# Part 88 --- Hands-On Lab

## 90. Safety

Use a disposable or approved nonproduction Kubernetes environment.

Do not deliberately evict production Redis pods for training.

Complete the context and variable setup in section 8 first. Keep observation separate from fault injection. For sections 99–106 use tabletop analysis unless you have a fully isolated, disposable environment with approved limits, a recovery owner and a tested reset path. Record the starting state and stop at the first unexpected impact. Mark skipped live exercises pending.

------------------------------------------------------------------------

# Part 89 --- Lab: Discover Environment

## 91. Commands

```bash
k version
k get nodes -o wide
k get crd | grep -i redis
k api-resources | grep -i redis
k get pods -n "$ns" -o wide
```

Record the actual operator and resource names.

------------------------------------------------------------------------

# Part 90 --- Lab: Pod Placement

## 92. Inspect

```bash
k get pods -n "$ns" -o wide
k get nodes --show-labels
```

Map each Redis Enterprise pod to:

```text
node
zone
node pool
```

------------------------------------------------------------------------

# Part 91 --- Lab: Resource Requests

## 93. Inspect

```bash
k get pod "$pod" -n "$ns" -o 'custom-columns=CONTAINER:.spec.containers[*].name,REQUESTS:.spec.containers[*].resources.requests,LIMITS:.spec.containers[*].resources.limits'
```

Review container:

```text
requests
limits
```

Compare with node allocatable capacity.

------------------------------------------------------------------------

# Part 92 --- Lab: PDB

## 94. Inspect

```bash
k get pdb -n "$ns"
k describe pdb "$pdb" -n "$ns"
```

Record:

```text
desired healthy
current healthy
disruptions allowed
```

------------------------------------------------------------------------

# Part 93 --- Lab: PVC/PV

## 95. Inspect

```bash
k get pvc -n "$ns"
k get pv
```

Trace:

```text
pod -> PVC -> PV -> StorageClass
```

------------------------------------------------------------------------

# Part 94 --- Lab: Events

## 96. Inspect

```bash
k get events -n "$ns" \
  --sort-by='.metadata.creationTimestamp'
```

Identify normal and abnormal scheduling/storage events.

------------------------------------------------------------------------

# Part 95 --- Lab: DNS

## 97. Test

From an approved disposable diagnostic pod in the application namespace,
resolve the Redis endpoint.

Verify:

```text
DNS name
IP
port
TLS hostname
```

------------------------------------------------------------------------

# Part 96 --- Lab: Connectivity

## 98. Layers

Test in order:

```text
DNS
TCP
TLS
Redis authentication
Redis PING/smoke operation
```

This isolates failures quickly.

------------------------------------------------------------------------

# Part 97 --- Lab: Cordon

## 99. Disposable Node

Observe scheduling state without changing it.

```bash
k get node "$node" -o 'custom-columns=NAME:.metadata.name,UID:.metadata.uid,UNSCHEDULABLE:.spec.unschedulable'
```

An absent unschedulable flag normally means false. If already cordoned or ownership is unclear, stop. In an authorized exercise have the maintenance owner cordon the disposable worker, repeat the query and verify the same UID with the flag true. Existing pods should remain. Restore the original scheduling state under section 41 after the exercise.

------------------------------------------------------------------------

# Part 98 --- Lab: Drain Rehearsal

## 100. Controlled

Using the supported Redis Enterprise/Kubernetes maintenance procedure,
rehearse a node drain.

Record:

```text
PDB behavior
pod movement
Redis health
application P99
replication
recovery time
```

Do not force the drain through failed safety gates.

Tabletop case — three REC pods occupy three eligible workers, one per worker under required anti-affinity. One eviction is allowed, but no spare worker can attach the volume. Hold the drain until replacement placement is proven. After each move, wait for healthy shards, replication, placement and client metrics before any further eviction.

------------------------------------------------------------------------

# Part 99 --- Lab: Node Failure

## 101. Disposable

Simulate a lab node failure through an approved mechanism.

Measure:

```text
detection
Redis failover
pod recovery
application errors
reconnect
redundancy restoration
```

------------------------------------------------------------------------

# Part 100 --- Lab: Pending Pod

## 102. Failure Injection

Use the three-worker fixture in section 23. Predict the rejected workers and identify the limiting resource on each. If using an existing disposable Pending pod, assign its name and namespace below.

```bash
testpod=placement-demo
testns=placement-lab
k describe pod "$testpod" -n "$testns"
```

Compare PodScheduled and scheduler messages to the fixture. A scheduled pod waiting for an image belongs to the startup branch in section 65.

------------------------------------------------------------------------

# Part 101 --- Lab: Memory Pressure

## 103. Disposable

Use a recorded node-pressure incident or synthetic event timeline. Compare a container that restarts with last reason OOMKilled against a pod marked Failed with reason Evicted and a node reporting MemoryPressure. Identify the affected scope, surviving replicas and first recovery check. Avoid exhausting a shared worker.

------------------------------------------------------------------------

# Part 102 --- Lab: NetworkPolicy

## 104. Controlled

In a dedicated isolated namespace, baseline a disposable client and a separate healthy control. Verify policy enforcement and all existing allows before using an approved test policy that isolates only the test client while preserving DNS. Expect DNS success and a failed Redis TCP connection. Stop if the control fails. Restore the baseline policy, verify both clients and retain the before/after results.

------------------------------------------------------------------------

# Part 103 --- Lab: Secret Failure

## 105. Disposable Client

Provide an invalid lab Redis credential to a test client.

Confirm:

```text
pod runs
network works
Redis authentication fails
```

This distinguishes platform health from credential failure.

------------------------------------------------------------------------

# Part 104 --- Failure Injection

## 106. Ten Scenarios

1.  Redis pod Pending due to insufficient CPU.
2.  Redis/test pod Pending due to affinity/taint mismatch.
3.  PVC mount failure.
4.  Pod OOMKilled.
5.  Kubernetes node MemoryPressure.
6.  Node drain blocked by PDB.
7.  Node failure triggers Redis recovery.
8.  NetworkPolicy blocks application traffic.
9.  Secret/credential error breaks Redis authentication.
10. Operator reconciliation becomes unavailable.

For each record:

```text
detection
Redis impact
application impact
Kubernetes evidence
mitigation
recovery
prevention
```

------------------------------------------------------------------------

# Part 105 --- Troubleshooting Matrix

## 107. Symptoms

| Symptom | Kubernetes evidence | Redis or application evidence |
|---|---|---|
| Pending | PodScheduled, requests, affinity, taints, PVC | Replacement capacity |
| CrashLoopBackOff | Previous logs, termination reason, probes | Startup and recovery logs |
| Timeout | DNS, EndpointSlices, policy, routing | Latency, connection pool |
| Authentication failure | Secret delivery and reload | Identity and authentication error |
| High latency | CPU throttling, storage, network | Shard CPU and client p99 |
| Failover delay | Node events and placement | Promotion and reconnection times |
| Backup failure | Storage access and network | Backup job result |
| Evicted | Pod reason and node pressure | Remaining redundancy |
| Drain blocked | Eviction response and PDB | Maintenance state |
| CR diverges | Operator logs, admission, RBAC | Actual database state |

------------------------------------------------------------------------

# Part 106 --- Runbook 1: Redis Pod Pending

## 108. Procedure

```text
1. Describe pod.
2. Read FailedScheduling events.
3. Check CPU/memory availability.
4. Check node selector/affinity.
5. Check taints/tolerations.
6. Check PVC/volume topology.
7. For assigned pods check startup events. For missing pods check admission.
8. Correct authoritative configuration.
9. Verify scheduling.
10. Validate Redis health.
```

------------------------------------------------------------------------

# Part 107 --- Runbook 2: Redis Pod Restart / CrashLoop

## 109. Procedure

```text
1. Confirm restart count.
2. Describe pod.
3. Check last termination reason.
4. Read current/previous logs.
5. Check OOM/resources.
6. Check secrets/config/TLS.
7. Check storage.
8. Correct root cause.
9. Validate Redis replication/health.
10. Validate application recovery.
```

------------------------------------------------------------------------

# Part 108 --- Runbook 3: Node Drain

## 110. Procedure

```text
1. Confirm approved maintenance.
2. Check Redis health/redundancy.
3. Check N-1 capacity.
4. Check PDB/disruptions allowed.
5. Check storage topology.
6. Check UID, prior scheduling state and ownership before cordon.
7. Drain using supported procedure.
8. Monitor Redis/application.
9. Check node readiness and restore scheduling only under section 41.
10. Verify placement/redundancy.
```

Apply the stop conditions in section 39. On failure, pause maintenance and engage the Redis and Kubernetes owners. Recheck volume ownership, replacement capacity and client recovery before resuming.

------------------------------------------------------------------------

# Part 109 --- Runbook 4: Kubernetes Node Failure

## 111. Procedure

```text
1. Confirm node failure.
2. Confirm affected Redis pods.
3. Check Redis failover.
4. Check application errors/P99.
5. Check pod rescheduling.
6. Check PVC/volume attachment.
7. Check remaining capacity.
8. Restore/replace node as appropriate.
9. Restore Redis redundancy.
10. Record RTO/evidence.
```

If a partitioned worker may still be running, confirm it is fenced before any forced replacement or storage reattachment. Escalate uncertain ownership to the storage and platform teams.

------------------------------------------------------------------------

# Part 110 --- Runbook 5: Application Cannot Reach Redis

## 112. Procedure

```text
1. Confirm application scope.
2. Resolve Redis DNS.
3. Test TCP path.
4. Test TLS.
5. Test Redis authentication.
6. Check Service/endpoints.
7. Check NetworkPolicy/firewall.
8. Check Redis health.
9. Restore failing layer.
10. Validate application.
```

------------------------------------------------------------------------

# Part 111 --- Runbook 6: PVC / Storage Failure

## 113. Procedure

```text
1. Identify affected pod/PVC.
2. Describe pod and PVC.
3. Check PV/StorageClass.
4. Check CSI events.
5. Check zone/node attachment.
6. Check storage platform health.
7. Protect Redis redundancy.
8. Follow supported storage recovery.
9. Validate Redis data/replication.
10. Validate application and backup.
```

------------------------------------------------------------------------

# Part 112 --- Kubernetes Inventory Template

## 114. Record

```text
Cluster:
Kubernetes version:
Redis operator version:
Redis Enterprise version:
Namespaces:
Node pools:
Zones:
StorageClass:
CSI:
Network plugin:
GitOps controller:
Monitoring:
Backup integration:
```

------------------------------------------------------------------------

# Part 113 --- Redis Pod Placement Template

## 115. Record

| Pod UID | Redis node | Shards and roles | Worker | Zone | Pool | PVC | Ready |
|---|---|---|---|---|---|---|---|
| example-uid | node-1 | shard 1 primary | worker-a | A | redis | data-a | yes |

------------------------------------------------------------------------

# Part 114 --- Node Maintenance Checklist

## 116. Before

-   [ ] Redis healthy.
-   [ ] Replication healthy.
-   [ ] No active incident.
-   [ ] N-1 capacity sufficient.
-   [ ] PDB reviewed.
-   [ ] Pod placement reviewed.
-   [ ] PVC topology reviewed.
-   [ ] Application monitoring active.
-   [ ] Rollback/recovery understood.
-   [ ] Change approved.

## 117. After

-   [ ] Node Ready.
-   [ ] Redis pods healthy.
-   [ ] Redis databases healthy.
-   [ ] Replication restored.
-   [ ] P99 normal.
-   [ ] Error rate normal.
-   [ ] PVCs healthy.
-   [ ] PDB healthy.
-   [ ] Node placement acceptable.
-   [ ] Change evidence recorded.

------------------------------------------------------------------------

# Part 115 --- Production Acceptance Checklist

## 118. Kubernetes Platform Engineering

-   [ ] Kubernetes version inventoried.
-   [ ] Redis Enterprise operator version inventoried.
-   [ ] Redis Enterprise version inventoried.
-   [ ] CRDs inventoried.
-   [ ] Compatibility matrix validated.
-   [ ] Operator namespace/health documented.
-   [ ] Redis custom resources documented.
-   [ ] Pod placement documented.
-   [ ] Node labels documented.
-   [ ] Affinity/anti-affinity reviewed.
-   [ ] Taints/tolerations reviewed.
-   [ ] Failure-domain placement validated.
-   [ ] CPU requests reviewed.
-   [ ] CPU throttling monitored where applicable.
-   [ ] Memory requests/limits reviewed.
-   [ ] OOM monitoring active.
-   [ ] Node pressure alerts active.
-   [ ] PVC/PV/StorageClass documented.
-   [ ] Storage performance monitored.
-   [ ] Reclaim policy understood.
-   [ ] PDB reviewed and tested.
-   [ ] Node drain procedure rehearsed.
-   [ ] N-1 node capacity validated.
-   [ ] Services/endpoints documented.
-   [ ] DNS tested.
-   [ ] NetworkPolicy reviewed.
-   [ ] TLS/secret delivery validated.
-   [ ] Kubernetes RBAC reviewed.
-   [ ] Operator monitoring active.
-   [ ] Backup integration validated.
-   [ ] DR includes Kubernetes dependencies.
-   [ ] GitOps ownership documented.
-   [ ] Six production runbooks validated.
-   [ ] Ten failure scenarios exercised.

------------------------------------------------------------------------

# Knowledge Validation

## 119. Questions

1.  Why does Kubernetes add another troubleshooting layer for Redis?
2.  What does the Redis Enterprise operator do?
3.  Why can manual changes be reverted?
4.  Which versions belong in the platform inventory?
5.  Why must operator/Kubernetes/Redis compatibility be validated?
6.  What can cause a pod to remain Pending?
7.  What is the difference between node affinity and toleration?
8.  Why use pod anti-affinity?
9.  Why can strict anti-affinity hurt maintenance?
10. What is the purpose of CPU requests?
11. Why can CPU limits affect latency?
12. What can cause OOMKilled?
13. What is the difference between Redis eviction and Kubernetes
    eviction?
14. Why does volume topology affect scheduling?
15. Why must PV reclaim policy be understood?
16. What does a PodDisruptionBudget protect?
17. Why can a drain legitimately block?
18. Why should drain protections not be bypassed blindly?
19. Why is N-1 capacity important for Kubernetes maintenance?
20. How can application HPA affect Redis?
21. Why should Redis not be scaled like a generic stateless Deployment?
22. How can NetworkPolicy mimic a Redis outage?
23. Why are Kubernetes events valuable?
24. Why should previous container logs be checked after restart?
25. What can cause FailedMount?
26. Why monitor the operator separately from Redis?
27. Why is an arbitrary PVC snapshot not automatically a Redis backup?
28. Why must GitOps ownership be understood during incidents?
29. What should be validated before a Kubernetes node upgrade?
30. What must pass before Redis Enterprise Kubernetes operations are
    production-ready?

------------------------------------------------------------------------

# Hands-On Acceptance Checklist

## 120. Lab Completion

-   [ ] Discovered Kubernetes/Redis versions.
-   [ ] Discovered Redis CRDs.
-   [ ] Located operator.
-   [ ] Mapped Redis pods to nodes/zones.
-   [ ] Reviewed resource requests/limits.
-   [ ] Reviewed PDB.
-   [ ] Traced pod to PVC/PV/StorageClass.
-   [ ] Reviewed Kubernetes events.
-   [ ] Tested DNS.
-   [ ] Tested layered connectivity.
-   [ ] Rehearsed cordon/uncordon.
-   [ ] Rehearsed supported node drain.
-   [ ] Tested disposable node failure.
-   [ ] Diagnosed Pending pod.
-   [ ] Observed controlled node pressure.
-   [ ] Tested NetworkPolicy denial.
-   [ ] Tested invalid Redis secret.
-   [ ] Exercised ten failure scenarios.
-   [ ] Used troubleshooting matrix.
-   [ ] Reviewed six production runbooks.
-   [ ] Completed Kubernetes inventory.
-   [ ] Completed pod-placement table.
-   [ ] Completed node-maintenance checklist.
-   [ ] Completed production acceptance checklist.

------------------------------------------------------------------------

# 121. Lab Cleanup

Remove only disposable Chapter 45 resources:

```text
diagnostic pods
test workloads
lab NetworkPolicies
temporary secrets
temporary labels/taints
failure-injection objects
```

Restore only the scheduling changes owned by this exercise. Verify the original node UID, prior state and approval under section 41. Remove only test policies after checking that baseline protections remain in effect.

Verify:

```text
nodes Ready
Redis pods healthy
Redis databases healthy
PDB healthy
PVCs healthy
```

Do not delete REC, REDB, PVC or PV objects as part of this cleanup.

------------------------------------------------------------------------

# 122. Key Takeaways

1.  Redis Enterprise on Kubernetes must be operated as both a Redis and
    Kubernetes system.
2.  The operator is a reconciliation control plane; change authoritative
    desired state.
3.  Kubernetes, operator, Redis Enterprise, and CRD versions must be
    compatible.
4.  Pod scheduling depends on resources, affinity, taints, topology, and
    storage.
5.  Anti-affinity improves failure isolation but can reduce
    schedulability.
6.  Resource requests influence placement; limits can influence runtime
    behavior.
7.  Kubernetes OOM and eviction are distinct from Redis key eviction.
8.  Persistent storage topology can determine where Redis pods can
    recover.
9.  PDBs constrain Eviction API requests but do not guarantee application
    availability.
10. Node drains require Redis health, redundancy, capacity, PDB, and
    storage prechecks.
11. Stop when eviction protections block maintenance and investigate.
12. N-1 capacity is essential for maintenance and node failure.
13. Application autoscaling can multiply Redis connections and traffic.
14. Redis Enterprise should be scaled using supported product/operator
    procedures.
15. DNS, Services, NetworkPolicy, TLS, and secrets can all cause
    apparent Redis outages.
16. Kubernetes events and previous container logs are core incident
    evidence.
17. Running does not mean Ready or healthy.
18. Monitor Redis, operator, pods, nodes, storage, and network together.
19. Redis backup must use supported Redis Enterprise recovery
    mechanisms.
20. DR includes operator, CRDs, secrets, PKI, storage, network, and
    Redis data.
21. GitOps can revert emergency manual changes if ownership is not
    understood.
22. Kubernetes node and operator upgrades are Redis-impacting changes.
23. Failure drills should cover scheduling, storage, memory, network,
    node, and operator failures.
24. Node maintenance needs before-and-after acceptance checks.
25. Production readiness requires Kubernetes failure testing in addition
    to Redis testing.

------------------------------------------------------------------------

# 123. References

Validate exact Redis Enterprise Kubernetes resource names, schemas,
compatibility, scheduling recommendations, storage requirements, and
maintenance procedures against the deployed product/operator versions.

- [Redis Enterprise for Kubernetes architecture](https://redis.io/docs/latest/operate/kubernetes/architecture/)
- [Supported Kubernetes distributions](https://redis.io/docs/latest/operate/kubernetes/reference/supported_k8s_distributions/)
- [REC placement and rack awareness](https://redis.io/docs/latest/operate/kubernetes/recommendations/node-selection/)
- [REDB lifecycle](https://redis.io/docs/latest/operate/kubernetes/re-databases/db-controller/)
- [Deployment and operator checks](https://redis.io/docs/latest/operate/kubernetes/deployment/quick-start/)
- [Disruptions and budgets](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)
- [Safe node drain](https://kubernetes.io/docs/tasks/administer-cluster/safely-drain-node/)
- [Taints and tolerations](https://kubernetes.io/docs/concepts/scheduling-eviction/taint-and-toleration/)
- [Node-pressure eviction](https://kubernetes.io/docs/concepts/scheduling-eviction/node-pressure-eviction/)
- [StorageClass binding modes](https://kubernetes.io/docs/concepts/storage/storage-classes/)
- [NetworkPolicy semantics](https://kubernetes.io/docs/concepts/services-networking/network-policies/)
- [EndpointSlices](https://kubernetes.io/docs/concepts/services-networking/endpoint-slices/)
- [Resource requests and limits](https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/)
- [Pod placement](https://kubernetes.io/docs/concepts/scheduling-eviction/assign-pod-node/)
- [Persistent volumes and reclaim policies](https://kubernetes.io/docs/concepts/storage/persistent-volumes/)

# Next Chapter

[Chapter 46 — Redis Enterprise Cloud Infrastructure, Networking & Storage Engineering](./46-redis-enterprise-cloud-infrastructure-networking-storage-engineering.md)

Chapter 46 will cover:

-   cloud architecture
-   VM/node sizing
-   availability zones
-   private networking
-   DNS
-   load balancers
-   security groups/firewalls
-   network throughput
-   latency
-   persistent disks
-   IOPS/throughput
-   storage failure
-   cloud maintenance
-   capacity
-   multi-zone design
-   failure injection
-   troubleshooting
-   cloud infrastructure runbooks
-   production acceptance
