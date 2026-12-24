# Chapter 61 — Redis Enterprise Kubernetes Operator Architecture & Reconciliation

[← Previous · 60](60-redis-enterprise-auto-tiering-flex-architecture-operations.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 62 →](62-redis-enterprise-rec-redb-rerc-reaadb-resource-administration.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 11 — Advanced Kubernetes, Active-Active & Platform Engineering\
**Level:** Advanced → Production Kubernetes Operator Engineering\
**Audience:** SREs, DBREs, Platform Engineers, Kubernetes
Administrators, Redis Administrators, Cloud Engineers, GitOps Engineers\
**Lab type:** Operator architecture, CRDs, reconciliation, REC/REDB
relationships, RBAC, scheduling, storage, networking, GitOps, upgrades,
observability, failure injection, troubleshooting, runbooks, and
production acceptance

---

# 1. Objective

A cluster administrator installs cluster-wide API definitions. A team then
submits namespaced resources to the Kubernetes API. After admission and
persistence, the Operator can observe the request. An accepted write alone
does not establish database readiness.

| Intent | What to trace |
| --- | --- |
| RedisEnterpriseCluster (REC) | StatefulSet, Redis node pods, storage and Redis cluster state |
| RedisEnterpriseDatabase (REDB) | Database controller, Redis cluster API, database state and service exposure through the service rigger |
| Application connectivity | Service, EndpointSlices, DNS, network path and authenticated client response |

Several databases can share the same Redis nodes. Adding a database does
not imply provisioning another StatefulSet or a dedicated PVC.

The Operator continuously reconciles declared state with observed state:

``` text
observe -> compare -> act -> observe again
```

By the end of this chapter, you should be able to:

-   explain Redis Enterprise Kubernetes Operator architecture.
-   explain reconciliation and eventual convergence.
-   discover installed Redis CRDs and API resources.
-   understand REC and REDB relationships.
-   inspect spec, status, conditions, events, owner references, and
    finalizers.
-   understand Operator RBAC and namespace scope.
-   diagnose scheduling, storage, networking, and secret dependencies.
-   operate safely with GitOps.
-   plan Operator and Kubernetes upgrades.
-   troubleshoot failed reconciliation.
-   monitor control-plane and Redis data-plane health separately.
-   execute production runbooks and acceptance checks.

---

# 2. Core Production Principle

Do not manage Operator-owned Redis resources as ordinary hand-maintained
Kubernetes objects.

Use:

``` text
supported desired-state change
        |
Operator reconciliation
        |
observe resulting state
```

Direct edits to generated resources may be overwritten, reverted, or
unsupported.

---

# Part 1 — Operator Control Loop

## 3. Desired State

A custom resource can declare intent such as:

``` text
cluster size
resources
storage
security
database configuration
```

## 4. Observed State

Actual state can include:

``` text
pods
services
PVCs
secrets
Redis Enterprise processes
database state
```

## 5. Reconciliation

Conceptually:

``` text
watch resource/event
       |
read desired state
       |
read actual state
       |
difference?
  |          |
 no         yes
  |          |
status    perform supported action
              |
           update status
```

## 6. Idempotency

Reconciliation may run repeatedly. Repeated execution should converge
rather than create uncontrolled duplicate state.

## 7. Eventual Convergence

A requested state can require time for:

``` text
scheduling
image pulls
volume provisioning
Redis cluster operations
database placement
service changes
```

Use status and events to understand progress.

---

# Part 2 — CRDs and Redis Resources

## 8. CRD

Use one Bash session with a trusted kubeconfig and read-only access.
Verify the approved context, API server and namespaces against inventory.
Set CTX, OP_NS, REC_NS and DB_NS before running setup. Set OP, DB, REC,
POD, SC and SVC from discovery as needed. Stop on any unexpected target,
missing variable or command failure. The helper pins the context and bounds
each request. CRD and StorageClass inspection require cluster-scoped read
access. Ask an authorized administrator for that evidence if restricted.
Keep logs, events and descriptions private. Redact credentials, client
identifiers and infrastructure details before sharing excerpts.

A CustomResourceDefinition extends the Kubernetes API.

```bash
# Bash session setup. Set these variables from an approved inventory first.
: "${CTX:?approved kubeconfig context}" "${OP_NS:?operator namespace}"
: "${REC_NS:?cluster namespace}" "${DB_NS:?database namespace}"
k() { kubectl --context="${CTX:?}" --request-timeout=20s "$@"; }
REC_TYPE=redisenterpriseclusters.app.redislabs.com
DB_TYPE=redisenterprisedatabases.app.redislabs.com
k get crd "$REC_TYPE" "$DB_TYPE"
```

## 9. API Discovery

Never guess installed resource names:

```bash
k api-resources --api-group=app.redislabs.com
```

## 10. REC

`RedisEnterpriseCluster` commonly represents the Redis Enterprise
cluster managed through the Operator.

## 11. REDB

`RedisEnterpriseDatabase` commonly represents a database managed within
that cluster.

Conceptually:

``` text
REC
 |
 +-- Redis Enterprise cluster
      |
      +-- REDB A
      +-- REDB B
```

Additional CRDs can support other capabilities. Chapter 62 covers REC,
REDB, RERC, and REAADB administration in depth.

## 12. Explain Installed Schema

These examples use the documented REC `v1` and REDB `v1alpha1` APIs. Check served versions in section 9 first and substitute the installed version where necessary.

```bash
k explain redisenterpriseclusters.spec --api-version=app.redislabs.com/v1
k explain redisenterprisedatabases.status --api-version=app.redislabs.com/v1alpha1
```

Use fields supported by the installed Operator release.

---

# Part 3 — Operator Deployment

## 13. Locate the Operator

```bash
k get deployment,pods -n "$OP_NS"
k get deployment "${OP:?operator deployment}" -n "$OP_NS" -o 'custom-columns=SA:.spec.template.spec.serviceAccountName,IMAGES:.spec.template.spec.containers[*].image,READY:.status.readyReplicas'
```

Record actual namespace, deployment, image, and version.

## 14. Pod Health

Do not stop at `Running`.

Check:

``` text
Ready
restarts
events
logs
```

## 15. Logs

Deployment log selection may cover only one pod. Inspect the affected pod and container directly and include previous container logs when available after a restart.

```bash
k logs -n "$OP_NS" "deployment/${OP:?}" --all-containers=true --since=15m --tail=150 --timestamps
```

Useful patterns:

``` text
reconcile
error
forbidden
timeout
conflict
validation
```

## 16. Namespace Scope

In a multi-namespace installation, verify that the database namespace is managed by the intended REC. Check access for both the Operator and REC identities there. For a REDB outside the REC namespace, set `spec.redisEnterpriseCluster.name` to the target REC name. A binding alone does not establish that the controller watches the namespace.

Record:

``` text
Operator namespace
watched namespaces
Redis resource namespaces
```

Exact watch behavior depends on installation/version.

---

# Part 4 — RBAC

## 17. Service Account

Inspect:

```bash
k get serviceaccount,role,rolebinding -n "$OP_NS"
k get rolebinding -n "$DB_NS"
```

Identify the actual Operator identity.

## 18. Least Privilege

Use vendor-supported permissions. Do not arbitrarily remove required
Operator access or grant unrelated privileges.

## 19. Forbidden Error

Match the denied identity, API group, resource or subresource, verb and namespace to the installed release’s binding subjects and role rules. A successful read by your own account says nothing about the controller’s permission to update `status`.

If logs show:

``` text
forbidden
```

check:

``` text
service account
role/clusterrole
binding
verb
resource
namespace
```

---

# Part 5 — Spec, Status and Conditions

## 20. Inspect Resource

```bash
k get "$DB_TYPE" "${DB:?database CR name}" -n "$DB_NS" -o 'custom-columns=NAME:.metadata.name,REC:.spec.redisEnterpriseCluster.name,GEN:.metadata.generation,SEEN:.status.observedGeneration,STATE:.status.status'
```

## 21. Spec

``` text
spec = requested desired state
```

## 22. Status

``` text
status = controller-reported state/progress
```

Do not manually edit status.

## 23. Conditions

Check the schema first. A missing conditions array is inconclusive. For REC inspect `status.state` and `status.specStatus`. For REDB inspect `status.status`, `status.specStatus` and `status.lastActionStatus` where available.

Record:

``` text
type
status
reason
message
transition time
```

Exact condition names vary by version.

## 24. Generation

Treat `resourceVersion` as an opaque concurrency token. Compare
`metadata.generation` with `status.observedGeneration` on the same REDB UID.
For example, generation 12 with observed generation 11 and status `active`
can describe an available database with an outstanding update. Check
validation, watch scope and controller logs before retrying.

For REDB, a match indicates the controller handled the generation and sent
the request to Redis. Verify the last action, actual target setting,
database status and a TLS-verified application probe independently. A blank
field may reflect the installed schema. Never interpret it as success.

---

# Part 6 — Events and Ownership

## 25. Events

Creation time orders event objects, which may aggregate repeated occurrences. Correlate last occurrence and resource UID with timestamped logs. Events expire.

```bash
for ns in "$OP_NS" "$REC_NS" "$DB_NS"; do
  k get events -n "$ns" --sort-by=.metadata.creationTimestamp
done
```

Events can reveal:

``` text
scheduling
storage
image
admission
reconciliation
```

problems.

## 26. Owner References

Trace each immediate owner by kind, name and UID. A namespaced owner
cannot own a dependent across namespaces. A REDB reference to a REC is
a logical association.

```bash
k get pod "${POD:?}" -n "$REC_NS" -o 'custom-columns=OWNER:.metadata.ownerReferences[*].name,UID:.metadata.ownerReferences[*].uid,CLAIMS:.spec.volumes[*].persistentVolumeClaim.claimName'
```

## 27. Finalizers

```bash
k get "$DB_TYPE" "${DB:?}" -n "$DB_NS" -o 'custom-columns=DELETING:.metadata.deletionTimestamp,FINALIZERS:.metadata.finalizers'
```

Finalizers can prevent deletion until cleanup completes.

Do not remove finalizers blindly to force deletion.

---

# Part 7 — Scheduling Dependencies

## 28. Scheduler Boundary

The Operator requests workloads, but Kubernetes scheduling still depends
on:

``` text
CPU/memory requests
node capacity
taints/tolerations
affinity
anti-affinity
topology
```

## 29. Pending Pod

```bash
k describe pod "${POD:?REC pod name}" -n "$REC_NS"
```

Read scheduler events before changing anything.

## 30. Taints

A pod can remain Pending if eligible nodes are tainted without matching
tolerations.

## 31. Affinity

Strong anti-affinity can protect resilience while also making placement
impossible if insufficient nodes/failure domains exist.

## 32. Failure Domains

Design supported placement across:

``` text
nodes
zones
racks
```

according to Redis Enterprise guidance.

---

# Part 8 — Storage Dependencies

## 33. Inventory

```bash
k get pvc -n "$REC_NS"
k get storageclass "${SC:?storage class name}"
```

## 34. PVC Pending

Investigate:

``` text
StorageClass
CSI driver
quota
capacity
access mode
topology
```

## 35. Storage/Scheduling Interaction

With `WaitForFirstConsumer`, a claim may wait for a schedulable consumer before provisioning. Compare scheduling events with the StorageClass binding mode and allowed zones before changing storage. Never delete a claim to retry placement.

Volume topology can constrain pod placement.

A scheduling problem can originate in storage binding.

## 36. Performance

`Bound` does not mean fast enough.

Production storage must satisfy required:

``` text
IOPS
throughput
P95/P99 latency
```

---

# Part 9 — Networking

## 37. Services

```bash
k get svc -n "$DB_NS"
k get endpointslices.discovery.k8s.io -n "$DB_NS" -l "kubernetes.io/service-name=${SVC:?database service name}" -o 'custom-columns=SLICE:.metadata.name,READY:.endpoints[*].conditions.ready,PORT:.ports[*].port'
```

Check the actual Service namespace and type first. For a selector-based Service, compare selectors with pod labels and inspect all matching slices, ports and readiness. An ExternalName Service uses DNS indirection and can legitimately lack slices.

## 38. DNS

From an approved diagnostic workload:

```bash
getent hosts "${SERVICE_DNS:?approved service DNS name}"
```

## 39. NetworkPolicy

For isolated workloads, verify source egress and destination ingress, including DNS access and CNI enforcement. Test from the application’s network context using its TLS hostname and trusted CA.

```bash
k get networkpolicy -n "$DB_NS"
k get networkpolicy -n "$REC_NS"
```

A healthy service can still be unreachable because of policy.

## 40. Load Balancers / Routes

Where used, validate:

``` text
service type
cloud load balancer
DNS
firewall/security groups
TLS
```

---

# Part 10 — Secrets and Certificates

## 41. Secrets

Never:

``` text
commit secrets to Git
paste decoded secrets into tickets
log credentials
```

## 42. Rotation

Determine whether a secret/certificate update:

``` text
is watched automatically
requires resource reconciliation
requires restart
requires explicit Redis operation
```

Test exact version behavior.

## 43. Certificate Expiry

Monitor expiration and rehearse rotation before production expiry
events.

---

# Part 11 — Safe Changes

## 44. Change the Supported Control Surface

A CR spec change can trigger:

``` text
scale
pod changes
storage/configuration work
database operations
security changes
```

Understand expected reconciliation before applying.

## 45. One Change at a Time

For high-impact operations, isolate variables where practical.

Capture:

``` text
before state
change
events
status transition
after state
```

## 46. Manual Generated-Resource Edits

Avoid direct edits to Operator-generated workloads unless vendor
guidance explicitly calls for them.

---

# Part 12 — GitOps

## 47. Nested Controllers

``` text
Git
 |
GitOps controller
 |
Redis custom resource
 |
Redis Operator
 |
generated state
```

Two controllers are reconciling different layers.

## 48. Ownership

Review prune previews before sync. Deleting a managed REDB can delete the backing database and its services. Protect database resources from unintended pruning and require a recovery plan before renames, moves or removal.

A clean model is:

``` text
GitOps owns declared custom resources
Redis Operator owns supported generated resources
```

## 49. Drift

Expected status/runtime fields should not cause constant GitOps
conflict.

But do not suppress meaningful desired-state drift.

## 50. Manual Change

If Git is authoritative, a manual `kubectl edit` can be reverted.

Emergency changes need a break-glass process and subsequent
source-control reconciliation.

## 51. Git Revert

A Git revert changes desired configuration.

It does not guarantee reversal of a completed data migration or
destructive database action.

---

# Part 13 — Reconciliation Troubleshooting

## 52. Correct Order

When a CR does not converge:

``` text
1. inspect spec/status
2. inspect conditions
3. inspect events
4. inspect generated objects
5. inspect Operator logs
6. inspect scheduler/storage/network/RBAC dependencies
```

Do not start by deleting random pods.

## 53. Operator Restart

Restarting the Operator does not repair:

``` text
invalid spec
missing permission
missing storage
unschedulable workload
network policy
unsupported configuration
```

Find the root cause first.

---

# Part 14 — Control Plane vs Data Plane

## 54. Distinguish

``` text
Operator = control plane
Redis Enterprise database = data plane
```

Temporary Operator unavailability may stop reconciliation while existing
Redis traffic continues, depending on the failure.

Monitor both independently.

## 55. Operator Availability

Use only the supported Operator availability model. Do not manually
create competing active controllers.

---

# Part 15 — Image Management

## 56. Pull Failures

Symptoms:

``` text
ErrImagePull
ImagePullBackOff
```

Investigate:

``` text
image/tag
registry
imagePullSecret
network
registry policy
```

## 57. Version Pinning

Track and review:

``` text
Operator image/version
Redis Enterprise image/version
```

Avoid unreviewed floating-version behavior.

---

# Part 16 — Operator Upgrade

## 58. Pre-Upgrade

Review:

``` text
release notes
CRD changes
Kubernetes compatibility
Redis Enterprise compatibility
upgrade order
known issues
rollback/recovery
```

## 59. CRD Changes

CRD upgrades can affect:

``` text
validation
new/deprecated fields
stored objects
conversion behavior
```

Follow vendor procedure.

## 60. Upgrade Order

Identify the installation method and supported intermediate versions. Use the corresponding Redis upgrade procedure for each hop. Stop if CRDs are unavailable, admission fails, or existing databases degrade. Do not assume a controller downgrade restores stored objects.

Do not guess the order among:

``` text
CRDs
Operator
Redis Enterprise cluster
databases
```

Use documentation for the exact source and target versions.

## 61. Capture Evidence

Before change, capture non-secret state such as:

```bash
k get crd "$REC_TYPE" "$DB_TYPE"
k get "$REC_TYPE" -n "$REC_NS"
k get "$DB_TYPE" -n "$DB_NS"
k get pods,pvc -n "$REC_NS"
```

## 62. Post-Upgrade

Validate:

``` text
Operator ready
CRDs established
CRs readable
reconciliation healthy
REC healthy
REDB healthy
pods ready
PVCs healthy
services/endpoints healthy
application tests pass
```

---

# Part 17 — Kubernetes Upgrade

## 63. Compatibility Gate

Before Kubernetes upgrade, verify compatibility across:

``` text
Kubernetes
Redis Enterprise Operator
Redis Enterprise
CNI
CSI
```

## 64. Node Drain

Node maintenance can evict Redis workloads.

Validate:

``` text
redundancy
capacity
PDB
placement
recovery
```

## 65. PDB

```bash
k get pdb -n "$REC_NS"
```

Check `disruptionsAllowed` and selector coverage. A PDB constrains voluntary eviction through the eviction API. It cannot guarantee quorum, protect against node loss or prevent direct pod deletion. Stop a blocked drain and restore redundancy before proceeding.

---

# Part 18 — Cluster Autoscaling and Quotas

## 66. Autoscaler

Stateful databases require explicit disruption/capacity design.

Do not assume generic scale-down behavior is automatically safe.

## 67. ResourceQuota

```bash
k get resourcequota -n "$REC_NS"
```

Quota can block:

``` text
pods
CPU
memory
PVCs
```

## 68. LimitRange

```bash
k get limitrange -n "$REC_NS"
```

Defaults/limits can alter requested resources.

---

# Part 19 — Security Policies

## 69. Pod Security

Admission/security policies can reject Operator-created pods because of:

``` text
user/group
capabilities
volume permissions
seccomp
```

Use supported security requirements.

## 70. Audit

Use Kubernetes audit history and Git history to determine:

``` text
who changed desired state
what changed
when
through which controller
```

---

# Part 20 — Observability

## 71. Operator Layer

Where supported, monitor:

``` text
controller availability
reconciliation errors
work queue/controller metrics
```

## 72. Kubernetes Layer

Monitor:

``` text
pod readiness
restarts
Pending pods
PVC status
node pressure
events
```

## 73. Redis Layer

Monitor:

``` text
database availability
latency
CPU
memory
connections
replication
persistence
```

## 74. Correlate

Example:

``` text
REDB degraded
+ pod Pending
+ PVC Pending
```

points toward a different cause than:

``` text
REDB degraded
+ all pods Ready
+ Redis memory pressure
```

---

# Part 21 — Hands-On Discovery Lab

## 75. Discover

Complete section 8 setup before running these commands.

```bash
k api-resources --api-group=app.redislabs.com
k get deployment,pods -n "$OP_NS"
k get "$REC_TYPE" -n "$REC_NS"
k get "$DB_TYPE" -n "$DB_NS"
```

Record actual names and namespaces.

## 76. Inspect REC

```bash
k get "$REC_TYPE" "${REC:?cluster CR name}" -n "$REC_NS" -o 'custom-columns=UID:.metadata.uid,NODES:.spec.nodes,STATE:.status.state,SPEC:.status.specStatus,GEN:.metadata.generation'
k get statefulsets,pods,pvc -n "$REC_NS"
```

Record:

``` text
spec
status
conditions
events
```

## 77. Inspect REDB

```bash
k get "$DB_TYPE" "${DB:?}" -n "$DB_NS" -o 'custom-columns=UID:.metadata.uid,REC:.status.redisEnterpriseCluster,GEN:.metadata.generation,SEEN:.status.observedGeneration,SPEC:.status.specStatus,ACTION:.status.lastActionStatus,STATE:.status.status'
k get services -n "$DB_NS"
```

## 78. Map Ownership

Use sections 26–27 to trace the pod back to the StatefulSet and check
the StatefulSet owner. Match pod claim names to PVCs. Separately trace
the REDB cluster reference and the application Service to its endpoints.
Record missing links and explain any selectorless Services.

## 79. Observe Reconciliation

Start with section 8 setup, then run sections 75–78. Observe an approved
nonproduction change through the authoritative workflow. Capture a baseline
and agree on a deadline, error budget and recovery owner before any change.
Compare the same resource UID before and after, using section 24. Verify
the intended setting and an authenticated read of a known test key.
Stop on unexpected replacement, client errors or stalled progress.
Restore the approved baseline through the same workflow and repeat the checks.

For sections 80–89, start with a tabletop exercise. Live drills require an
isolated disposable environment, verified blast radius, explicit approval
and a tested recovery path. Record simulated and executed results separately.
For each drill, capture timestamps, symptom, causal evidence, recovery and
post-recovery client health. Restore baseline before the next drill.

---

# Part 22 — Failure Scenario 1: Invalid Spec

## 80. Test

In a disposable namespace, submit a new test REDB with an incorrect
field type using server-side dry-run and strict validation. Compare with
a valid control. Identify whether the client, API schema or webhook
rejected the request. Separately check the Redis admission controller’s
scope, certificate trust and failure policy using the release-specific
negative example. A schema error alone cannot verify webhook operation.

If dry-run succeeds unexpectedly, stop and review validation coverage.
Some semantic errors only surface during reconciliation. Dry-run never
persists a resource for the Operator to reconcile.

---

# Part 23 — Failure Scenario 2: Unschedulable Workload

## 81. Test

In an isolated lab, use an impossible scheduling constraint where safe.

Observe:

``` text
Pending
scheduler events
CR status
```

Restore baseline.

---

# Part 24 — Failure Scenario 3: Missing StorageClass

## 82. Test

Use a disposable manifest referencing a nonexistent StorageClass.

Observe PVC and events.

Do not alter production database storage.

---

# Part 25 — Failure Scenario 4: RBAC Denial

## 83. Test

Use a tabletop or isolated service account.

Validate:

``` text
forbidden
```

is visible and diagnosable.

Do not break production Operator RBAC.

---

# Part 26 — Failure Scenario 5: Image Pull

## 84. Test

Use a disposable workload with an invalid image tag.

Observe:

``` text
ErrImagePull
ImagePullBackOff
events
```

---

# Part 27 — Failure Scenario 6: NetworkPolicy

## 85. Test

Use a dedicated lab namespace and disposable diagnostic workloads.

Validate blocked traffic and policy troubleshooting.

Do not isolate production Redis resources.

---

# Part 28 — Failure Scenario 7: GitOps Conflict

## 86. Test

Use a disposable Git-managed ConfigMap and a harmless declared annotation. Check the sync and self-heal policy first. With self-heal enabled, observe restoration. Otherwise record drift and perform the approved sync. Confirm the final value against Git.

---

# Part 29 — Failure Scenario 8: Operator Restart

## 87. Test

Restart only an approved nonproduction Operator using the supported
procedure.

Observe:

``` text
existing data plane
controller recovery
reconciliation resume
```

---

# Part 30 — Failure Scenario 9: Node Drain

## 88. Test

Check the entire node for unrelated tenants and follow sections 64–65 and 97. In a dedicated lab, test one node at a time. Stop on blocked eviction, reduced redundancy beyond plan, or breached client limits. Restore capacity, uncordon the node when safe and verify Redis replication and placement before continuing.

---

# Part 31 — Failure Scenario 10: Deletion Tabletop

## 89. Test

Trace a proposed REDB removal through GitOps pruning, API deletion, finalizers, database removal and Service cleanup. Separately review REC deletion, PVC retention and PV reclaim policy. Record the backup identifier and evidence of a successful isolated restore. Keep this exercise on paper.

---

# Part 32 — Troubleshooting Matrix

## 90. Common Problems

| Symptom | Investigate |
| --- | --- |
| CR rejected | CRD/schema/admission |
| CR exists, no progress | status, conditions, events, Operator logs |
| Operator forbidden | service account/RBAC |
| pod Pending | capacity, taints, affinity, PVC |
| PVC Pending | StorageClass, CSI, quota, topology |
| ImagePullBackOff | image, registry, secret, network |
| service has no endpoints | selectors, readiness, pods |
| Git change reverts | GitOps/controller ownership |
| resource stuck Terminating | finalizer, Operator, dependencies |
| Operator healthy/app unhealthy | Redis data plane |

---

# Part 33 — Runbook 1: Operator Health

## 91. Procedure

``` text
1. locate Operator deployment.
2. check readiness/restarts.
3. inspect deployment conditions.
4. inspect events.
5. inspect Operator logs.
6. inspect CR status.
7. validate Redis data plane separately.
8. escalate with evidence.
```

---

# Part 34 — Runbook 2: CR Not Reconciling

## 92. Procedure

``` text
1. record redacted intent, UID, generation and status.
2. inspect available conditions and validation fields.
3. inspect events.
4. inspect Operator logs.
5. inspect generated objects.
6. inspect scheduling/storage/network/RBAC.
7. correct supported desired state.
8. confirm convergence.
```

---

# Part 35 — Runbook 3: Pending Redis Pod

## 93. Procedure

``` text
1. describe pod.
2. read scheduler events.
3. check CPU/memory.
4. check taints/tolerations.
5. check affinity/topology.
6. check PVC binding.
7. correct capacity/constraint.
8. validate Redis health.
```

---

# Part 36 — Runbook 4: PVC Failure

## 94. Procedure

``` text
1. inspect PVC.
2. inspect events.
3. inspect StorageClass.
4. inspect CSI.
5. inspect quota/capacity.
6. inspect topology.
7. remediate through supported storage path.
8. validate Redis recovery.
```

---

# Part 37 — Runbook 5: GitOps Drift

## 95. Procedure

``` text
1. identify source of truth.
2. identify differing field/resource.
3. identify owning controller.
4. classify expected vs real drift.
5. correct Git/controller configuration.
6. avoid generated-resource edits.
7. sync.
8. validate Redis state.
```

---

# Part 38 — Runbook 6: Operator Upgrade

## 96. Procedure

``` text
1. review release/support documentation.
2. verify Kubernetes/Redis compatibility.
3. capture inventory/status.
4. validate backup/recovery.
5. test in nonproduction.
6. execute supported upgrade order.
7. run reconciliation validation.
8. validate applications/data plane.
```

---

# Part 39 — Runbook 7: Node Maintenance

## 97. Procedure

``` text
1. validate Redis redundancy.
2. validate capacity.
3. inspect PDB/placement.
4. enable enhanced monitoring.
5. cordon/drain using approved procedure.
6. monitor Redis/pod recovery.
7. restore node/capacity.
8. validate steady state.
```

---

# Part 40 — Runbook 8: Stuck Termination

## 98. Procedure

``` text
1. inspect deletion timestamp.
2. inspect finalizers.
3. inspect Operator health/logs.
4. inspect dependent resources.
5. identify failed cleanup.
6. follow vendor-supported recovery.
7. never remove finalizer blindly.
8. validate cleanup/data state.
```

---

# Part 41 — Operator Inventory Template

## 99. Record

``` text
Cluster:
Kubernetes version:
Operator version:
Operator namespace:
Operator image:
Service account:
Watch scope:
Redis Enterprise version:
CRDs:
REC resources:
REDB resources:
StorageClass:
Node pools:
CNI:
CSI:
GitOps controller:
```

---

# Part 42 — Reconciliation Incident Template

## 100. Record

``` text
Time (UTC):
Context and UID:
Resource:
Namespace:
Generation:
Desired change:
Current status:
Conditions:
Events:
Operator error:
Pod state:
PVC state:
Network state:
Recent Git/change:
Impact:
Remediation:
Prevention:
```

---

# Part 43 — Change Template

## 101. Record

``` text
Custom resource:
Current spec (redacted):
Target spec (redacted):
Expected reconciliation:
Generated resources affected:
Data impact:
Capacity impact:
Storage impact:
Network impact:
Rollback:
Validation:
Approval:
```

---

# Part 44 — Production Acceptance

## 102. Operator/API

-   [ ] Operator version documented.
-   [ ] Kubernetes compatibility verified.
-   [ ] Redis Enterprise compatibility verified.
-   [ ] CRDs inventoried.
-   [ ] watch scope documented.
-   [ ] RBAC reviewed.
-   [ ] image/version management documented.

## 103. Reconciliation

-   [ ] spec/status model understood.
-   [ ] conditions included in troubleshooting.
-   [ ] events included in troubleshooting.
-   [ ] owner references understood.
-   [ ] finalizer behavior reviewed.
-   [ ] supported change workflow documented.
-   [ ] generated-resource ownership documented.

## 104. Kubernetes Dependencies

-   [ ] node capacity validated.
-   [ ] taints/tolerations validated.
-   [ ] affinity/topology validated.
-   [ ] StorageClass/CSI validated.
-   [ ] storage performance validated.
-   [ ] CNI/DNS validated.
-   [ ] NetworkPolicy requirements documented.
-   [ ] secret/certificate process reviewed.

## 105. Operations

-   [ ] GitOps ownership defined.
-   [ ] drift policy reviewed.
-   [ ] emergency-change procedure defined.
-   [ ] Operator upgrade tested.
-   [ ] Kubernetes upgrade compatibility process defined.
-   [ ] node-drain procedure tested.
-   [ ] monitoring/alerts defined.
-   [ ] ten failure scenarios completed.
-   [ ] eight runbooks reviewed.

---

# 106. Knowledge Validation

1.  What problem does a Kubernetes Operator solve?
2.  What is desired state?
3.  What is observed state?
4.  What is reconciliation?
5.  Why should reconciliation be idempotent?
6.  What is a CRD?
7.  What is a custom resource?
8.  What does REC commonly represent?
9.  What does REDB commonly represent?
10. Why discover installed API resources rather than guess?
11. Why is `spec` different from `status`?
12. What can conditions communicate?
13. Why are Kubernetes events important?
14. What do owner references indicate?
15. Why are finalizers operationally important?
16. Why avoid casual edits to Operator-generated resources?
17. Why can a Redis pod remain Pending?
18. How can storage topology affect scheduling?
19. Why does a Bound PVC not prove adequate storage performance?
20. How can NetworkPolicy affect Redis?
21. Why can GitOps and an Operator fight?
22. Why does reverting Git not always reverse a data operation?
23. Why is restarting the Operator not the first troubleshooting step?
24. Why distinguish control-plane health from data-plane health?
25. Why are CRD upgrades significant?
26. Why must upgrade order come from vendor documentation?
27. Why qualify Kubernetes upgrades for Operator compatibility?
28. Why are PDBs important?
29. Why should finalizers not be removed blindly?
30. What must pass before production readiness?

---

# 107. Hands-On Acceptance Checklist

-   [ ] Discovered Redis API resources.
-   [ ] Listed Redis CRDs.
-   [ ] Located Operator deployment/pods.
-   [ ] Recorded Operator image/version.
-   [ ] Inspected service account/RBAC.
-   [ ] Listed REC resources.
-   [ ] Inspected REC spec/status/conditions.
-   [ ] Listed REDB resources.
-   [ ] Inspected REDB spec/status/conditions.
-   [ ] Reviewed events.
-   [ ] Mapped owner references.
-   [ ] Reviewed finalizers.
-   [ ] Mapped workloads/services/PVCs.
-   [ ] Reviewed scheduling constraints.
-   [ ] Reviewed storage/CSI.
-   [ ] Reviewed services/DNS/NetworkPolicy.
-   [ ] Reviewed secret/certificate handling.
-   [ ] Documented GitOps ownership.
-   [ ] Observed one safe reconciliation.
-   [ ] Tested invalid-spec rejection.
-   [ ] Tested isolated scheduling failure.
-   [ ] Tested isolated storage failure.
-   [ ] Tested scoped RBAC denial and NetworkPolicy enforcement.
-   [ ] Tested image-pull failure.
-   [ ] Tested GitOps drift.
-   [ ] Tested approved Operator restart.
-   [ ] Tested approved node maintenance.
-   [ ] Reviewed deletion semantics.
-   [ ] Completed ten failure scenarios.
-   [ ] Completed eight runbooks.
-   [ ] Completed production acceptance.

---

# 108. Cleanup

Read-only discovery needs no rollback. Restore all Chapter 61 nonproduction lab changes.

Remove only disposable test resources created for this chapter.

Verify:

```bash
k get pods,pvc -n "$REC_NS"
k get pods -n "$OP_NS"
k get events -n "$DB_NS" --sort-by=.metadata.creationTimestamp
```

Confirm:

``` text
Operator healthy
Redis CRs converged
Redis data plane healthy
temporary policies removed
temporary scheduling constraints removed
temporary workloads removed
GitOps synchronized
```

Do not delete REC/REDB resources as cleanup unless they were isolated
disposable lab resources and deletion semantics were explicitly
reviewed.

Do not manually remove finalizers merely to accelerate cleanup.

---

# 109. Key Takeaways

1.  The Redis Enterprise Operator is a Kubernetes control plane for
    Redis desired state.
2.  Reconciliation continuously compares desired and observed state.
3.  CRDs define Redis-specific Kubernetes APIs.
4.  REC commonly represents the Redis Enterprise cluster; REDB
    represents a managed database.
5.  Discover installed APIs instead of assuming names or fields.
6.  `spec` expresses intent; `status` reports observed state.
7.  Conditions and events are primary troubleshooting evidence.
8.  Owner references and finalizers expose lifecycle relationships.
9.  Operator-generated resources should not be edited casually.
10. Reconciliation depends on scheduling, storage, networking, RBAC, and
    security.
11. Pending pods often indicate placement/capacity issues rather than
    Operator defects.
12. Bound storage does not prove adequate storage performance.
13. Network policies can block healthy services.
14. Secret and certificate rotation must be tested.
15. GitOps and the Redis Operator create nested reconciliation loops.
16. GitOps should own declared CRs while the Operator owns supported
    generated state.
17. A Git revert does not necessarily reverse data operations.
18. Restarting the Operator does not fix invalid desired state.
19. Operator health and Redis data-plane health are distinct.
20. CRD/Operator upgrades require compatibility review.
21. Kubernetes upgrades must be qualified against Redis support.
22. Node maintenance requires redundancy, capacity, placement, and PDB
    awareness.
23. Monitoring should correlate CR, Kubernetes, and Redis layers.
24. Finalizers should not be removed blindly.
25. Production readiness requires reconciliation, infrastructure
    dependencies, GitOps ownership, upgrade, resilience, observability,
    and runbook evidence.

---

# 110. References

Validate CRD names, API versions, fields, RBAC, upgrade sequencing,
Kubernetes compatibility, storage requirements, and operational
procedures against the exact deployed Redis Enterprise Kubernetes
Operator version and current official Redis documentation.

- [Redis Enterprise for Kubernetes architecture](https://redis.io/docs/latest/operate/kubernetes/architecture/)
- [Database controller and REDB lifecycle](https://redis.io/docs/latest/operate/kubernetes/re-databases/db-controller/)
- [Multi-namespace management](https://redis.io/docs/latest/operate/kubernetes/re-clusters/multi-namespace/)
- [Upgrade procedures](https://redis.io/docs/latest/operate/kubernetes/upgrade/)
- [REC API reference](https://redis.io/docs/latest/operate/kubernetes/reference/api/redis_enterprise_cluster_api/)
- [REDB API reference](https://redis.io/docs/latest/operate/kubernetes/reference/api/redis_enterprise_database_api/)
- [Deployment and admission validation](https://redis.io/docs/latest/operate/kubernetes/deployment/quick-start/)
- [Kubernetes ownership and garbage collection](https://kubernetes.io/docs/concepts/architecture/garbage-collection/)
- [Finalizers](https://kubernetes.io/docs/concepts/overview/working-with-objects/finalizers/)
- [Disruptions and budgets](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)
- [EndpointSlices](https://kubernetes.io/docs/concepts/services-networking/endpoint-slices/)
- [StorageClasses and binding modes](https://kubernetes.io/docs/concepts/storage/storage-classes/)
- [Network policies](https://kubernetes.io/docs/concepts/services-networking/network-policies/)
- [API concepts and resource versions](https://kubernetes.io/docs/reference/using-api/api-concepts/)
- [RBAC authorization](https://kubernetes.io/docs/reference/access-authn-authz/rbac/)

---

[Previous chapter — Auto Tiering and Flex](60-redis-enterprise-auto-tiering-flex-architecture-operations.md)

# Next Chapter

[Chapter 62 — Redis Enterprise REC, REDB, RERC & REAADB Resource Administration](62-redis-enterprise-rec-redb-rerc-reaadb-resource-administration.md)

Chapter 62 will move from Operator architecture into hands-on
custom-resource administration: REC lifecycle, REDB
provisioning/configuration, remote-cluster relationships, Active-Active
database resources, references, status/conditions, safe spec changes,
scaling, persistence, security, deletion behavior, GitOps patterns,
failure scenarios, troubleshooting, runbooks, and production acceptance.
