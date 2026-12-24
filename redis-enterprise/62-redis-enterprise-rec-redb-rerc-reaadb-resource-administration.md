# Chapter 62 — Redis Enterprise REC, REDB, RERC & REAADB Resource Administration

[← Previous · 61](61-redis-enterprise-kubernetes-operator-architecture-reconciliation.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 63 →](63-redis-enterprise-kubernetes-storage-networking-failure-engineering.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 11 — Advanced Kubernetes, Active-Active & Platform Engineering\
**Level:** Advanced → Production Kubernetes Resource Administration\
**Audience:** SREs, DBREs, Platform Engineers, Kubernetes
Administrators, Redis Administrators, GitOps Engineers\
**Lab type:** REC, REDB, RERC, REAADB discovery and administration,
manifests, lifecycle, scaling, persistence, security, status/conditions,
GitOps, deletion safety, failure injection, troubleshooting, runbooks,
and production acceptance

---

# 1. Objective

[Chapter 61](61-redis-enterprise-kubernetes-operator-architecture-reconciliation.md)
explains reconciliation. Here we follow a database from a reviewed manifest
to a verified client connection.

| Resource | What it describes | Evidence to collect |
| — | — | — |
| REC | Redis cluster and its nodes | Cluster membership and placement |
| REDB | A database on a REC | Effective settings and authenticated read |
| RERC | One participating REC, local or remote | Identity, trust and connectivity |
| REAADB | A distributed database referencing RERC names | Regional availability and replication links |

These relationships describe configuration. Check Kubernetes owner references separately.

Exact API groups, versions, fields, capabilities, and lifecycle rules
depend on the installed Redis Enterprise Kubernetes Operator version.

By the end of this chapter, you should be able to:

-   discover installed REC, REDB, RERC, and REAADB APIs.
-   inspect resource schemas.
-   understand resource relationships.
-   create safe nonproduction manifests.
-   inspect status and conditions.
-   administer database resources through supported specs.
-   plan cluster/database scaling.
-   understand persistence and storage configuration boundaries.
-   manage security references safely.
-   understand remote-cluster relationships.
-   understand Active-Active database declarations.
-   use GitOps safely.
-   plan deletion and cleanup.
-   troubleshoot failed reconciliation.
-   execute production runbooks and acceptance gates.

---

# 2. Core Production Principle

Custom resources are APIs.

Treat them with the same discipline as production infrastructure APIs:

``` text
versioned
validated
reviewed
tested
observable
recoverable
```

Do not copy a manifest from another cluster and assume its fields are
valid.

Always discover the installed schema.

---

# Part 1 — Resource Discovery

## 3. Discover Redis APIs

Verify the kubeconfig context, API server and namespace identities against
the lab inventory before running anything. Set CTX, REC_NS and DB_NS in
one Bash session. Set REC_NAME and DB_NAME after listing the resources.
The REDB exercise assumes an existing lab-rec in redis-lab. Use that
namespace for both variables. If the lab has no database yet, define
inspect_db in section 23 and defer its invocation until section 27.
For the negative control, run section 63 between sections 26 and 27.
Use read-only access for discovery. CRD reads are cluster-scoped. Ask a
platform administrator for schema evidence if access is restricted.
Stop on any unexpected error. Keep diagnostic output private and redact
sensitive values before attaching evidence.

```bash
# Use a single Bash session with an approved, isolated lab context.
: "${CTX:?lab context}" "${REC_NS:?REC namespace}" "${DB_NS:?database namespace}"
k() { kubectl --context="${CTX:?}" --request-timeout=20s "$@"; }
group=app.redislabs.com
rec=redisenterpriseclusters
redb=redisenterprisedatabases
rerc=redisenterpriseremoteclusters
aa=redisenterpriseactiveactivedatabases
k api-resources --api-group="$group"
```

Then:

```bash
k get crd "$rec.$group" "$redb.$group" -o 'custom-columns=NAME:.metadata.name,SCOPE:.spec.scope,VERSIONS:.spec.versions[*].name'
```

Record:

``` text
resource
short name
API group
namespaced/cluster-scoped
kind
CRD version
```

---

# Part 2 — Verify Resource Names

## 4. Do Not Guess

Depending on installed version, resources may expose familiar short
names or full resource names.

Use:

```bash
k api-resources --api-group="$group" -o wide
```

as the source of truth for the cluster.

---

# Part 3 — Schema Discovery

## 5. kubectl explain

The examples use REC `v1` and REDB, RERC and REAADB `v1alpha1`. Check served versions first. Repeat discovery in each participating context. Skip absent optional APIs and record the limitation.

For each installed resource:

```bash
k explain "$rec.spec" --api-version="$group/v1"
k explain "$redb.spec" --api-version="$group/v1alpha1"
k explain "$redb.status" --api-version="$group/v1alpha1"
```

Where needed:

```bash
k explain "$redb.spec.persistence" --api-version="$group/v1alpha1"
```

---

# Part 4 — Export CRD Schema

## 6. Deep Inspection

This projection shows which versions accept requests and which version stores new writes. For deeper review, inspect the selected version’s `schema.openAPIV3Schema` and `subresources` in the installed CRD.

```bash
k get crd "$redb.$group" -o 'jsonpath={range .spec.versions[*]}{.name}{" served="}{.served}{" storage="}{.storage}{"\n"}{end}'
```

Review:

``` text
versions
served
storage
schema
validation
subresources
```

Do not modify the CRD manually.

---

# Part 5 — API Version

## 7. Manifest Contract

`apiVersion` and `kind` identify the API contract. Set `metadata.name` and `metadata.namespace` explicitly for namespaced resources in Git.

Never hard-code an API version from a tutorial without verifying the
installed Operator.

---

# Part 6 — REC Purpose

## 8. RedisEnterpriseCluster

REC represents desired state for the Redis Enterprise cluster managed by
the Operator.

Conceptually it can govern cluster-level concerns such as:

``` text
node count
resource sizing
storage-related configuration
scheduling
security/integration settings
```

Exact supported fields are version-specific.

---

# Part 7 — REC Inventory

## 9. List

After discovering the actual resource name:

```bash
k get "$rec.$group" -n "$REC_NS"
```

Inspect:

```bash
k get "$rec.$group" "${REC_NAME:?REC name}" -n "$REC_NS" -o 'custom-columns=UID:.metadata.uid,NODES:.spec.nodes,STATE:.status.state,SPEC:.status.specStatus'
k get pods,pvc -n "$REC_NS"
```

---

# Part 8 — REC Baseline

## 10. Record

For every production REC, document:

``` text
name
namespace
Operator version
Redis Enterprise version
node count
CPU request/limit
memory request/limit
storage class
storage size
node placement
service configuration
security configuration
status
```

---

# Part 9 — REC Spec vs Runtime

## 11. Avoid Confusion

REC spec expresses requested cluster state.

Generated Kubernetes workloads represent implementation state.

Redis Enterprise itself has internal cluster state.

Troubleshooting may require all three layers.

---

# Part 10 — REC Status

## 12. Inspect

Check `status.state` and `status.specStatus` against the installed API. A missing conditions array is inconclusive. Correlate events with UID and timestamps so an older object with the same name cannot mislead triage.

Record:

``` text
status
conditions
reason
message
generation-related fields
```

Do not use only pod status to declare REC healthy.

---

# Part 11 — REC Node Count

## 13. Scaling

Use the REC `spec.nodes` field for supported expansion. Leave the generated StatefulSet under Operator control. After new pods become ready, verify Redis membership, shard distribution and replica placement separately.

A node-count change is not merely a Kubernetes replica-count change.

It can trigger Redis Enterprise topology/data placement operations.

Use supported REC scaling procedures.

---

# Part 12 — REC Scale-Out Preconditions

## 14. Before Change

Validate:

``` text
new node capacity
storage capacity
network
failure domains
license/subscription requirements
cluster health
backup/recovery
```

---

# Part 13 — REC Scale-Out Observation

## 15. Monitor

During an approved scale-out:

``` text
REC conditions
Operator logs
pods
PVCs
Redis Enterprise health
database placement
CPU/memory
network
application P99
```

---

# Part 14 — REC Scale-In

## 16. Higher Risk

Treat this section as a capacity exercise only. Do not lower `spec.nodes` or remove a pod to shrink a REC. Require a documented procedure for the exact release and platform. If none exists, plan a supported migration to a smaller REC with a tested cutover and recovery path.

Removing cluster capacity can require data movement.

Before scale-in verify:

``` text
remaining capacity
N-1
database placement
storage
rebalancing
failure-domain resilience
```

Never reduce nodes merely because Kubernetes nodes look underutilized.

---

# Part 15 — REC Resource Sizing

## 17. CPU and Memory

Kubernetes resource requests influence:

``` text
scheduling
node capacity
QoS behavior
```

Redis Enterprise sizing must also satisfy database workload and failure
headroom.

---

# Part 16 — REC Storage

## 18. Persistent Storage

Where configured, understand:

``` text
StorageClass
PVC behavior
capacity
topology
expansion support
performance
```

Use only supported storage changes.

---

# Part 17 — Storage Expansion

## 19. Expansion prerequisites

Check `allowVolumeExpansion` and the driver’s online expansion support. Verify the new claim capacity and usable filesystem space on each affected node. Plan recovery without relying on shrinking PVCs.

Before changing storage capacity:

``` text
verify Redis support
verify StorageClass expansion
verify CSI support
verify filesystem/device behavior
verify rollback limitations
```

---

# Part 18 — REC Scheduling

## 20. Placement

Review supported:

``` text
node selectors
affinity
anti-affinity
tolerations
topology
```

Do not create placement rules that prevent quorum/resilience or
scheduling.

---

# Part 19 — REC Upgrade

## 21. Controlled Lifecycle

Cluster-version changes require:

``` text
compatibility review
Operator compatibility
release notes
backup/recovery readiness
nonproduction qualification
change window
post-change validation
```

---

# Part 20 — REDB Purpose

## 22. RedisEnterpriseDatabase

REDB represents desired state for a Redis Enterprise database.

Conceptually:

``` text
REC = platform/cluster
REDB = database/service
```

---

# Part 21 — REDB Inventory

## 23. List

For databases in a separate namespace, confirm watch scope and permissions for the Operator and REC, then check `spec.redisEnterpriseCluster.name`. The example below reads the cluster association reported by the controller.

```bash
k get "$redb.$group" -n "$DB_NS"
```

Inspect:

```bash
inspect_db() {
  k get "$redb.$group" "${DB_NAME:?REDB name}" -n "${DB_NS:?}" -o 'custom-columns=UID:.metadata.uid,REC:.status.redisEnterpriseCluster,GEN:.metadata.generation,SEEN:.status.observedGeneration,SPEC:.status.specStatus,ACTION:.status.lastActionStatus,STATE:.status.status'
}
inspect_db
```

---

# Part 22 — REDB Baseline

## 24. Record

For each production database:

``` text
name
namespace
REC reference/relationship
memory/capacity
replication/HA
persistence
eviction policy
TLS/security
endpoint
shards
modules/capabilities
status
owners
```

Only record fields relevant to the installed version.

---

# Part 23 — Minimal Manifest Pattern

## 25. Isolated REDB example

Save this example as `redb.yaml` in a private lab directory. Confirm that
ch62-orders is unused, the REC supports TLS and persistence, and the
database password Secret is managed through the approved lab process.
The memory limit is illustrative. Replication requires additional capacity.

```yaml
apiVersion: app.redislabs.com/v1alpha1
kind: RedisEnterpriseDatabase
metadata:
  name: ch62-orders
  namespace: redis-lab
spec:
  redisEnterpriseCluster:
    name: lab-rec
  memorySize: 200MB
  replication: true
  persistence: aofEverySecond
  tlsMode: enabled
  databaseSecretName: ch62-orders-auth
```

---

# Part 24 — Manifest Validation

## 26. Before Apply

The helper below performs a create-only dry-run with no persistent write. Use only the reviewed single-object files in this exercise. Kubernetes still requires create permission. Stop if the name is taken or a webhook cannot handle dry-run. Success cannot prove quota, Redis placement, endpoint availability or convergence.

Use available Kubernetes validation and organizational CI.

Example:

```bash
check_lab_manifest() {
  [[ ${DB_NS:?} == redis-lab && ${REC_NS:?} == redis-lab && ${REC_NAME:?} == lab-rec ]] || return 2
  k create --dry-run=server --validate=strict -n redis-lab -f "$1" -o name
}
check_lab_manifest redb.yaml
```

Server-side dry run can detect schema/admission issues without
persisting the object.

---

# Part 25 — REDB Creation

## 27. Observe

For live practice, have the approved lab workflow create the exact reviewed manifest once. Skip this step during an offline review. A dry-run creates nothing to observe. Run section 23 to define the inspection function first.

After an approved nonproduction creation:

```bash
DB_NAME=ch62-orders
inspect_db
k get services -n "$DB_NS"
k get events -n "$DB_NS" --sort-by=.metadata.creationTimestamp
```

Compare `metadata.generation` with `status.observedGeneration` for the same UID. If generation is 4 and observed generation is 3, `active` can describe the previous configuration. Even when they match, verify the last action, effective Redis settings and a TLS-authenticated read. At the agreed deadline, stop and collect events and Operator logs before retrying.

---

# Part 26 — REDB Endpoint

## 28. Application Contract

After provisioning, determine the supported connection endpoint.

Validate:

``` text
DNS
port
TLS
authentication
network policy
client connectivity
```

Do not scrape generated internals when a supported database endpoint is
provided.

---

# Part 27 — REDB Capacity

## 29. Change

For a simplified replicated in-memory database with 200 MB of primary data capacity, allow another 200 MB for one replica before overhead. Then account for allocator overhead, buffers, persistence and failure headroom. Verify placement on separate eligible nodes.

Increasing database capacity may require:

``` text
additional cluster resources
placement changes
shard changes
```

Check REC headroom before changing REDB capacity.

---

# Part 28 — REDB Replication

## 30. HA

If database replication is required, verify:

``` text
replication configured
placement resilient
failover tested
remaining capacity sufficient
```

---

# Part 29 — REDB Persistence

## 31. Durability

`aofEverySecond` requests periodic AOF synchronization. Measure the actual recovery point under failure. Replication can propagate accidental writes and deletes, so keep independent backups and test recovery.

Persistence configuration is a database-level reliability decision.

Document:

``` text
persistence mode
RPO expectation
performance impact
backup relationship
```

Use only supported values for the installed version.

---

# Part 30 — REDB Eviction

## 32. Data Semantics

An eviction policy can silently discard application data. With `noeviction`, writes requiring more memory can fail instead. Test application handling of the selected behavior.

Eviction configuration must match the application.

Classify database as:

``` text
cache
derived/rebuildable
durable state
```

before selecting eviction behavior.

---

# Part 31 — REDB TLS

## 33. Security

Validate:

``` text
endpoint TLS
certificate trust
client configuration
rotation process
```

Do not disable TLS merely to simplify troubleshooting.

---

# Part 32 — REDB Credentials

## 34. Secrets

For the documented default-user flow, `databaseSecretName` references an Opaque Secret with a `password` key. The Operator can create a missing Secret. Verify its ownership and rotation policy without displaying its value. Check the installed API before disabling the default user.

Credential configuration can involve Kubernetes secrets and Redis
Enterprise security configuration.

Never embed plaintext production credentials in Git.

---

# Part 33 — REDB Capabilities

## 35. JSON/Search/Vector

If a database requires advanced capabilities:

``` text
verify support
verify client compatibility
verify memory/capacity
verify backup/restore
verify upgrade path
```

Chapter 59's compatibility process applies.

---

# Part 34 — REDB Safe Update

## 36. Workflow

Before changing a database spec:

``` text
1. record redacted settings, UID, generation and status.
2. identify exact field.
3. read installed schema.
4. review data/availability impact.
5. dry-run.
6. apply one reviewed change.
7. monitor reconciliation.
8. validate application.
```

---

# Part 35 — Immutable / Restricted Fields

## 37. Important

Schema validation alone cannot establish whether an existing database supports a transition. For a restricted change, document a replacement, data synchronization, validation, client cutover and recovery plan.

Some fields may not be safely mutable after creation.

Do not assume Kubernetes accepts every in-place database change.

Use schema and product documentation.

---

# Part 36 — REDB Deletion

## 38. Destructive Boundary

Deleting a managed REDB deletes its backing database and data. GitOps pruning can trigger this too. Protect against accidental removal, including during renames. Recreating the YAML does not restore data.

Before deletion:

``` text
confirm owner
confirm data disposition
confirm backup
confirm restore
confirm application disconnected
confirm retention requirement
```

---

# Part 37 — Finalizer Behavior

## 39. Observe

If deletion is pending:

```bash
k get "$redb.$group" "${DB_NAME:?}" -n "$DB_NS" -o 'custom-columns=UID:.metadata.uid,DELETION:.metadata.deletionTimestamp,FINALIZERS:.metadata.finalizers'
```

Inspect:

``` text
deletionTimestamp
finalizers
status
Operator logs
```

Never remove finalizers blindly.

---

# Part 38 — RERC Purpose

## 40. Remote Cluster Relationship

A RedisEnterpriseRemoteCluster (RERC) describes one participating REC, including the local REC. Its name is the reference used by the Active-Active database. It does not provision a Redis cluster.

---

# Part 39 — RERC Discovery

## 41. Commands

```bash
k get crd "$rerc.$group"
k get "$rerc.$group" -n "$REC_NS" -o 'custom-columns=NAME:.metadata.name,REC:.spec.recName,NS:.spec.recNamespace,LOCAL:.status.local,SPEC:.status.specStatus,STATE:.status.status'
```

Then inspect:

```bash
k explain "$rerc.spec" --api-version="$group/v1alpha1"
```

---

# Part 40 — RERC Security

## 42. Trust Boundary

Prepare a Secret named `redis-enterprise-<rerc-name>` per participant.
Securely provision the required set at every participating REC. Restrict
access to these privileged credentials and rehearse rotation. Each REC
name and namespace pair must be unique. This illustrative RERC uses
reserved domains. Gateway API routing also requires the replication port.

```yaml
apiVersion: app.redislabs.com/v1alpha1
kind: RedisEnterpriseRemoteCluster
metadata:
  name: rerc-east
  namespace: redis-lab
spec:
  recName: lab-rec
  recNamespace: redis-lab
  apiFqdnUrl: api.east.example.com
  dbFqdnSuffix: .db.east.example.com
  secretName: redis-enterprise-rerc-east
```

Remote-cluster configuration may involve:

``` text
cluster identity
endpoint
credentials/secrets
TLS trust
network connectivity
```

Treat it as cross-cluster security configuration.

---

# Part 41 — RERC Network

## 43. Validate

Test management API and replication paths independently from both sites. Successful API authentication alone cannot confirm replication.

Before creating the relationship:

``` text
DNS
routing
firewall
NetworkPolicy
load balancer
TLS
latency
```

must meet product requirements.

---

# Part 42 — RERC Failure

## 44. Troubleshoot

The documented healthy RERC reports `Active` and `Valid`. Compare `status.local` to the expected site. Check the REC name and namespace before changing credentials.

If remote relationship fails:

``` text
inspect resource status
inspect Operator logs
test approved network path
validate endpoint
validate TLS
validate credentials
validate remote cluster health
```

---

# Part 43 — REAADB Purpose

## 45. Active-Active Database

Where supported, RedisEnterpriseActiveActiveDatabase represents desired
state for an Active-Active database spanning participating Redis
Enterprise clusters.

Each site can serve local operations. The replication path carries changes between participants while the application chooses its regional endpoint.

---

# Part 44 — Active-Active Is Not Simple Replication

## 46. Semantics

Active-Active involves:

``` text
multi-region writes
CRDT/data-type semantics
conflict behavior
network partitions
regional recovery
```

Chapter 65 will cover these semantics in depth.

---

# Part 45 — REAADB Discovery

## 47. Commands

Set AA_NS to the REAADB namespace. An `active` database can have an unhealthy replication link. Check `status.replicationStatus` independently and inspect each participant. The documented healthy example reports `active`, `Valid` and `up`.

```bash
k get crd "$aa.$group"
k get "$aa.$group" -n "${AA_NS:?REAADB namespace}" -o 'custom-columns=NAME:.metadata.name,SITES:.spec.participatingClusters[*].name,SPEC:.status.specStatus,DB:.status.status,LINK:.status.replicationStatus'
```

Then:

```bash
k explain "$aa.spec" --api-version="$group/v1alpha1"
k explain "$aa.status" --api-version="$group/v1alpha1"
```

---

# Part 46 — Participating Clusters

## 48. Inventory

Prepare rerc-east and rerc-west first, including the local participant.
Use a database name unique across all sites. This example illustrates
references only. Review authentication, TLS, routing, quota and per-site
settings before provisioning.

```yaml
apiVersion: app.redislabs.com/v1alpha1
kind: RedisEnterpriseActiveActiveDatabase
metadata:
  name: ch62-global
  namespace: redis-lab
spec:
  globalConfigurations:
    memorySize: 200MB
    shardCount: 3
  participatingClusters:
    - name: rerc-east
    - name: rerc-west
```

Participant names reference RERC objects. The documented creation
workflow disables sharding at a shard count of one and does not allow
enabling it later. Verify license quota independently of admission.

Document:

``` text
cluster names
regions
namespaces
remote-cluster resources
network paths
latency
Redis versions
Operator versions
```

---

# Part 47 — Version Compatibility

## 49. Gate

Before Active-Active creation or upgrade, verify the exact supported
matrix across participating clusters.

Do not assume independently supported versions are supported together.

---

# Part 48 — REAADB Capacity

## 50. Multi-Region

Each participating site must have enough capacity for its supported
role.

Include:

``` text
data
metadata
replication/sync
failure headroom
regional traffic shift
```

---

# Part 49 — Regional Traffic

## 51. Application Layer

Active-Active database availability does not automatically route
application traffic correctly.

Coordinate:

``` text
DNS/GSLB
application endpoints
regional failover
client retry
```

---

# Part 50 — GitOps Layout

## 52. Example

Wait for REC readiness and credential provisioning, then validate RERCs before submitting the REAADB. Establish one authoritative workflow for distributed changes and guard against pruning at every site.

``` text
redis/
  cluster/
    rec.yaml
  databases/
    app-a-redb.yaml
    app-b-redb.yaml
  active-active/
    remote-cluster-a.yaml
    remote-cluster-b.yaml
    global-db.yaml
```

Adapt to organizational repository standards.

---

# Part 51 — Environment Overlays

## 53. Avoid Copy/Paste Drift

Use controlled environment-specific values for:

``` text
namespace
capacity
storage
endpoints
secrets references
region
```

Do not copy production secrets into staging manifests.

---

# Part 52 — Policy as Code

## 54. Validate

CI/GitOps can enforce standards such as:

``` text
approved namespaces
required labels
resource ranges
approved storage classes
required TLS
change ownership
```

---

# Part 53 — Labels and Annotations

## 55. Governance

Where safe and supported, use metadata for:

``` text
application
owner
environment
cost center
criticality
change ticket
```

Do not place secrets in labels/annotations.

---

# Part 54 — Backup Before High-Risk Change

## 56. Rule

Before destructive or difficult-to-reverse database changes, validate:

``` text
backup current
restore procedure known
RPO acceptable
recovery environment available
```

---

# Part 55 — Change Evidence

## 57. Capture

For a production CR change:

``` text
Git commit
change ticket
before spec
target spec
dry-run result
approval
reconciliation evidence
application validation
```

---

# Part 56 — Drift

## 58. Detect

Compare:

``` text
Git desired state
Kubernetes spec
Redis Enterprise runtime
```

Not every runtime difference is configuration drift, but every
unexplained spec difference should be investigated.

---

# Part 57 — Resource Ownership

## 59. Define

For each resource class:

``` text
who can propose?
who can approve?
who can apply?
who owns data?
who owns recovery?
```

---

# Part 58 — Quotas

## 60. Guardrail

Database self-service should have boundaries.

Examples:

``` text
maximum memory
approved persistence
approved replication
approved storage
approved capabilities
```

---

# Part 59 — Admission Policy

## 61. Guardrail

Where organizational tooling supports it, reject dangerous or
nonstandard manifests before reconciliation.

Examples:

``` text
unapproved namespace
missing owner
unsupported storage class
excessive capacity
```

Do not create policy that conflicts with required Operator behavior.

---

# Part 60 — Production Readiness Before Apply

## 62. Ask

``` text
Is the API supported?
Is the field mutable?
Is capacity available?
Is data protected?
Is rollback possible?
Will GitOps accept it?
What does the Operator do next?
```

---

# Part 61 — Failure Scenario 1: Invalid REDB Field

## 63. Test

Use isolated environments for all drills. Set a recovery owner, stop conditions and deadline. Record tabletop results separately from live tests. Restore baseline between drills. Run this negative check after section 26 and before section 27.

Copy redb.yaml to invalid-redb.yaml and replace `replication: true` with `replication: "invalid"`. Keep all other fields unchanged.

Run:

```bash
check_lab_manifest invalid-redb.yaml
```

Expect a type error for `spec.replication`. A context mismatch, denied permission, existing name or unavailable webhook is inconclusive. Investigate unexpected success. Never persist the invalid manifest.

---

# Part 62 — Failure Scenario 2: REDB Capacity \> Cluster Headroom

## 64. Tabletop / Lab

Model a database request larger than available REC capacity.

Validate:

``` text
capacity review catches it
alert/status is understandable
no production overcommit
```

---

# Part 63 — Failure Scenario 3: Unsupported Spec Change

## 65. Test

Use documentation/schema to identify a restricted/immutable change.

Verify the change process rejects or redirects it to the supported
migration workflow.

---

# Part 64 — Failure Scenario 4: Missing Secret

## 66. Lab

Model a missing RERC credential Secret in an isolated lab. An automatically generated REDB password Secret is an unreliable negative control.

Observe:

``` text
status
events
Operator logs
```

Restore immediately.

---

# Part 65 — Failure Scenario 5: Remote Endpoint Unreachable

## 67. Lab/Tabletop

In a dedicated Active-Active lab, block or misconfigure only the test
remote endpoint.

Observe RERC/REAADB status and alerts.

Do not disrupt production regions.

---

# Part 66 — Failure Scenario 6: TLS Trust Failure

## 68. Lab

Use an isolated invalid test trust/certificate configuration.

Validate:

``` text
clear TLS failure
no silent downgrade
```

---

# Part 67 — Failure Scenario 7: GitOps Reversion

## 69. Test

Change a declared annotation on a disposable Git-managed ConfigMap. With self-healing enabled, verify restoration. Otherwise record drift and run the approved sync.

---

# Part 68 — Failure Scenario 8: Database Deletion Tabletop

## 70. Review

Before any real deletion, verify:

``` text
data owner
backup
restore
application disconnect
finalizer
retention
```

Use only disposable lab data for deletion testing.

---

# Part 69 — Failure Scenario 9: REC Scale-In Safety

## 71. Tabletop

Five nodes with 40 GiB usable each after reserves leave 160 GiB after removing one. Losing one more leaves 120 GiB. A 130 GiB requirement including replicas fails by 10 GiB even before placement constraints. This calculation cannot authorize a topology change.

Model removal of one node.

Calculate:

``` text
remaining CPU
remaining RAM
remaining storage
database placement
N-1 after change
```

Reject unsafe scale-in.

---

# Part 70 — Failure Scenario 10: Active-Active Region Loss

## 72. Lab/Tabletop

Simulate one test region becoming unavailable.

Validate:

``` text
database state
application routing
remaining capacity
rejoin plan
```

Detailed regional recovery comes later in Part 11.

---

# Part 71 — Troubleshooting Matrix

## 73. Common Problems

| Symptom | Investigate |
| --- | --- |
| REC not Ready | status, conditions, pods, storage, Operator |
| REC scale stalls | node capacity, PVC, placement, Redis health |
| REDB not created | schema, REC capacity, status, Operator |
| REDB endpoint unavailable | service, DNS, TLS, NetworkPolicy |
| REDB update rejected | immutable/restricted field, schema |
| REDB stuck deleting | finalizer, Operator, underlying database |
| RERC unhealthy | remote endpoint, TLS, auth, network |
| REAADB degraded | participating clusters, remote links, capacity |
| Git value keeps reverting | GitOps ownership |
| manifest works in one cluster only | API/operator/version drift |

---

# Part 72 — Runbook 1: REC Health

## 74. Procedure

``` text
1. inspect REC spec/status/conditions.
2. inspect Operator health/logs.
3. inspect Redis pods.
4. inspect PVC/storage.
5. inspect scheduling/events.
6. inspect Redis Enterprise cluster health.
7. validate database impact.
8. remediate supported root cause.
```

---

# Part 73 — Runbook 2: REC Scale-Out

## 75. Procedure

``` text
1. confirm capacity requirement.
2. validate infrastructure headroom.
3. validate storage/network/topology.
4. capture baseline.
5. change supported REC field.
6. monitor reconciliation/data movement.
7. validate databases/application SLO.
8. update capacity documentation.
```

---

# Part 74 — Runbook 3: REDB Provisioning

## 76. Procedure

``` text
1. validate schema/version.
2. validate REC capacity.
3. validate security/persistence.
4. server-side dry-run.
5. merge/apply through approved path.
6. monitor REDB status.
7. validate endpoint/client.
8. record ownership/runbook.
```

---

# Part 75 — Runbook 4: REDB Change

## 77. Procedure

``` text
1. record redacted settings, UID, generation and status.
2. verify field mutability/support.
3. assess data/availability impact.
4. validate capacity.
5. dry-run.
6. apply one reviewed change.
7. monitor reconciliation.
8. validate application and update baseline.
```

---

# Part 76 — Runbook 5: REDB Deletion

## 78. Procedure

``` text
1. obtain data-owner approval.
2. disconnect application.
3. verify backup/restore.
4. verify retention/compliance.
5. execute supported deletion.
6. monitor finalizers/Operator.
7. verify underlying cleanup.
8. retain evidence.
```

---

# Part 77 — Runbook 6: RERC Failure

## 79. Procedure

``` text
1. inspect RERC status/conditions.
2. inspect Operator logs.
3. verify remote cluster health.
4. verify DNS/routing/firewall.
5. verify TLS.
6. verify credentials/secret references.
7. restore supported connectivity.
8. validate dependent Active-Active database.
```

---

# Part 78 — Runbook 7: REAADB Degraded

## 80. Procedure

If replication is down, identify which regions can accept writes. Escalate before changing membership. Verify link recovery and convergence with approved test records from both regions.

``` text
1. identify affected participating cluster.
2. inspect REAADB status.
3. inspect RERC resources.
4. validate regional Redis health.
5. validate network/TLS.
6. validate remaining capacity/application routing.
7. follow supported recovery/rejoin.
8. validate convergence.
```

---

# Part 79 — Runbook 8: GitOps CR Drift

## 81. Procedure

``` text
1. identify Git revision.
2. record redacted live CR settings.
3. compare desired/live.
4. identify owning controller.
5. classify emergency/manual change.
6. reconcile approved state in Git.
7. sync.
8. validate Redis runtime.
```

---

# Part 80 — REC Inventory Template

## 82. Record

``` text
REC:
Namespace:
Operator version:
Redis Enterprise version:
Nodes:
CPU:
Memory:
StorageClass:
Storage/node:
Placement:
Failure domains:
Security:
Status:
Owner:
```

---

# Part 81 — REDB Inventory Template

## 83. Record

``` text
REDB:
Namespace:
Application:
Owner:
REC:
Capacity:
Replication:
Persistence:
Eviction:
TLS:
Endpoint:
Capabilities:
Backup:
RPO/RTO:
Status:
```

---

# Part 82 — Active-Active Inventory Template

## 84. Record

``` text
REAADB:
Application:
Owners:
Cluster A:
Region A:
RERC A:
Cluster B:
Region B:
RERC B:
Redis versions:
Operator versions:
Network path:
TLS:
Capacity/site:
Traffic routing:
Recovery plan:
```

---

# Part 83 — Change Template

## 85. Record

``` text
Resource kind:
Resource name:
Namespace:
Current generation:
Current spec (redacted):
Target change:
Schema/support evidence:
Capacity impact:
Data impact:
Availability impact:
Security impact:
Dry-run:
Backup:
Rollback/recovery:
Approval:
Validation:
```

---

# Part 84 — Production Acceptance

## 86. API / Governance

-   [ ] installed CRDs inventoried.
-   [ ] API versions documented.
-   [ ] schemas inspected.
-   [ ] owners assigned.
-   [ ] GitOps ownership defined.
-   [ ] policy/admission rules reviewed.
-   [ ] resource labels/metadata standardized.

## 87. REC

-   [ ] REC baseline documented.
-   [ ] node capacity validated.
-   [ ] storage validated.
-   [ ] placement/failure domains validated.
-   [ ] scale-out procedure tested.
-   [ ] scale-in safety reviewed.
-   [ ] upgrade procedure documented.
-   [ ] status/conditions monitored.

## 88. REDB

-   [ ] database baseline documented.
-   [ ] capacity validated.
-   [ ] replication validated.
-   [ ] persistence aligned with RPO.
-   [ ] eviction aligned with data semantics.
-   [ ] TLS/auth validated.
-   [ ] endpoint/client validated.
-   [ ] backup/restore validated.
-   [ ] safe-update process tested.
-   [ ] deletion safeguards documented.

## 89. Active-Active Resources

-   [ ] RERC APIs/fields validated.
-   [ ] remote connectivity validated.
-   [ ] TLS/auth validated.
-   [ ] REAADB APIs/fields validated.
-   [ ] participating-cluster compatibility validated.
-   [ ] per-site capacity validated.
-   [ ] application traffic routing documented.
-   [ ] regional recovery/rejoin procedure documented.

## 90. Operational Acceptance

-   [ ] server-side dry-run included in workflow.
-   [ ] before/after evidence retained.
-   [ ] drift detection configured.
-   [ ] ten failure scenarios completed.
-   [ ] eight runbooks reviewed.
-   [ ] production acceptance completed.

---

# 91. Knowledge Validation

1.  Why should custom resources be treated as production APIs?
2.  How do you discover installed Redis custom resources?
3.  Why should `kubectl explain` precede manifest authoring?
4.  What does REC represent?
5.  What does REDB represent?
6.  Why is REC scaling different from changing a normal replica count?
7.  What should be checked before REC scale-out?
8.  Why is REC scale-in higher risk?
9.  Why must storage expansion be validated across Redis, CSI, and
    StorageClass?
10. What belongs in a REDB baseline?
11. Why use server-side dry run?
12. Why should application endpoints come from supported database
    interfaces?
13. Why check REC headroom before increasing REDB capacity?
14. Why must persistence align with RPO?
15. Why must eviction align with data semantics?
16. Why should TLS not be disabled just to troubleshoot?
17. Why must field mutability be checked before a REDB update?
18. Why is REDB deletion a destructive boundary?
19. What role do finalizers play in deletion?
20. What does RERC represent conceptually?
21. Which dependencies can break a remote-cluster relationship?
22. What does REAADB represent?
23. Why is Active-Active more than ordinary replication?
24. Why must participating-cluster versions be checked together?
25. Why must each Active-Active site have failure headroom?
26. Why does Active-Active not automatically solve application traffic
    routing?
27. Why should GitOps own desired custom resources?
28. Why should high-risk CR changes require backup/recovery evidence?
29. Why compare Git, Kubernetes spec, and Redis runtime during drift
    analysis?
30. What must pass before custom-resource administration is
    production-ready?

---

# 92. Hands-On Acceptance Checklist

-   [ ] Discovered Redis API resources.
-   [ ] Listed Redis CRDs.
-   [ ] Inspected installed API versions.
-   [ ] Used `kubectl explain` for REC.
-   [ ] Used `kubectl explain` for REDB.
-   [ ] Discovered RERC where installed.
-   [ ] Discovered REAADB where installed.
-   [ ] Built REC inventory.
-   [ ] Built REDB inventory.
-   [ ] Inspected REC status/conditions.
-   [ ] Inspected REDB status/conditions.
-   [ ] Reviewed REC capacity and placement.
-   [ ] Reviewed REC storage.
-   [ ] Modeled REC scale-out.
-   [ ] Modeled REC scale-in.
-   [ ] Created safe REDB lab manifest.
-   [ ] Ran server-side dry run.
-   [ ] Observed REDB reconciliation.
-   [ ] Validated endpoint/TLS/auth.
-   [ ] Reviewed REDB persistence/eviction.
-   [ ] Tested one safe REDB update.
-   [ ] Reviewed deletion/finalizers.
-   [ ] Built Active-Active resource inventory.
-   [ ] Validated remote network/TLS dependencies.
-   [ ] Documented GitOps ownership.
-   [ ] Tested GitOps reversion in nonproduction.
-   [ ] Completed ten failure scenarios.
-   [ ] Completed eight runbooks.
-   [ ] Completed production acceptance.

---

# 93. Cleanup

Discovery and dry-run require no cleanup. Check the recorded UID, context and namespace before any approved removal. REAADB deletion initiated at one participant can affect the entire database. Verify all sites. RERC deletion is blocked while a REAADB references it. Review membership changes separately through the supported procedure. REC deletion leaves PVCs in the documented workflow. Review retained storage separately. Never delete namespaces or shared CRDs as a shortcut.

Remove only Chapter 62 disposable lab resources.

Before deleting any REDB/REC/RERC/REAADB resource, confirm it was
explicitly created as disposable lab state.

Verify:

``` text
resource ownership
data disposition
finalizers
dependent resources
GitOps source
```

Then confirm:

```bash
k get "$redb.$group" -n "$DB_NS"
k get "$rec.$group" -n "$REC_NS"
k get pods,pvc -n "$REC_NS"
```

Ensure:

``` text
no lab database remains
no temporary secret remains
no temporary remote-cluster relationship remains
no temporary policy remains
GitOps synchronized
production resources unchanged
```

Never use production REC/REDB deletion as a tutorial cleanup mechanism.

---

# 94. Key Takeaways

1.  REC, REDB, RERC, and REAADB are production APIs managed through
    Kubernetes reconciliation.
2.  Discover installed APIs and schemas rather than copying assumed
    manifests.
3.  REC governs Redis Enterprise cluster-level desired state.
4.  REDB governs database-level desired state.
5.  REC scaling can trigger real Redis topology and data-placement work.
6.  Scale-out requires infrastructure and failure-domain headroom.
7.  Scale-in requires careful remaining-capacity and resilience
    analysis.
8.  Storage changes depend on Redis, Kubernetes, CSI, and StorageClass
    capabilities.
9.  REDB capacity must fit within REC capacity.
10. Persistence must align with the database's RPO.
11. Eviction must align with cache/durable-data semantics.
12. Security references and credentials must remain outside plaintext
    Git.
13. Use server-side dry run before applying reviewed manifests.
14. Not every custom-resource field is safely mutable.
15. REDB deletion can be destructive and requires data-owner approval.
16. Finalizers are lifecycle controls, not obstacles to remove casually.
17. RERC represents a cross-cluster trust/connectivity relationship
    where supported.
18. Remote-cluster health depends on network, TLS, credentials, and both
    clusters.
19. REAADB declares Active-Active database intent where supported.
20. Active-Active requires explicit CRDT/conflict and regional-failure
    understanding.
21. Participating clusters require a supported joint compatibility
    matrix.
22. Each region needs capacity for expected degraded/failover behavior.
23. Application traffic routing remains an application/platform
    responsibility.
24. GitOps should provide reviewable desired state and drift control.
25. Production readiness requires API governance, capacity, durability,
    security, recovery, reconciliation, and runbook evidence together.

---

# 95. References

Validate all API names, API versions, fields, mutability rules, scaling
behavior, persistence options, security references, RERC/REAADB
behavior, deletion semantics, and upgrade requirements against the exact
deployed Redis Enterprise Kubernetes Operator version and current
official Redis documentation.

- [REC API](https://redis.io/docs/latest/operate/kubernetes/reference/api/redis_enterprise_cluster_api/)
- [REDB API](https://redis.io/docs/latest/operate/kubernetes/reference/api/redis_enterprise_database_api/)
- [RERC API](https://redis.io/docs/latest/operate/kubernetes/reference/api/redis_enterprise_remote_cluster_api/)
- [REAADB API](https://redis.io/docs/latest/operate/kubernetes/reference/api/redis_enterprise_active_active_database_api/)
- [Database controller](https://redis.io/docs/latest/operate/kubernetes/re-databases/db-controller/)
- [Multiple namespaces](https://redis.io/docs/latest/operate/kubernetes/re-clusters/multi-namespace/)
- [Upgrades](https://redis.io/docs/latest/operate/kubernetes/upgrade/)
- [Active-Active architecture and limitations](https://redis.io/docs/latest/operate/kubernetes/active-active/)
- [Prepare participating clusters](https://redis.io/docs/latest/operate/kubernetes/active-active/prepare-clusters/)
- [Create an Active-Active database](https://redis.io/docs/latest/operate/kubernetes/active-active/create-reaadb/)
- [Delete custom resources](https://redis.io/docs/latest/operate/kubernetes/re-clusters/delete-custom-resources/)
- [Kubernetes API and dry-run](https://kubernetes.io/docs/reference/using-api/api-concepts/)
- [Kubernetes finalizers](https://kubernetes.io/docs/concepts/overview/working-with-objects/finalizers/)

---

# Next Chapter

[Chapter 63 — Redis Enterprise Kubernetes Storage, Networking & Failure Engineering](63-redis-enterprise-kubernetes-storage-networking-failure-engineering.md)

Chapter 63 will go deeper into the infrastructure beneath the Operator:
StorageClass and CSI behavior, persistent-volume topology,
IOPS/throughput/latency, CNI and DNS, services/load balancers,
NetworkPolicy, node/zone failures, volume failures, packet loss, DNS
failures, capacity exhaustion, observability, failure injection,
troubleshooting, runbooks, and production acceptance.
