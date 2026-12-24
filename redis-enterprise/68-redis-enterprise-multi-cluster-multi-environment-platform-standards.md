# Chapter 68 — Redis Enterprise Multi-Cluster / Multi-Environment Platform Standards

[← Previous · 67](67-redis-enterprise-active-active-regional-cutover-rejoin-failback-engineering.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 69 →](69-redis-enterprise-advanced-memory-forensics-fragmentation-allocator-engineering.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 11 — Advanced Kubernetes, Active-Active & Platform Engineering\
**Level:** Advanced → Enterprise Platform Standardization & Governance
Engineering\
**Audience:** SREs, DBREs, Platform Engineers, Redis Administrators,
Kubernetes Administrators, Cloud Engineers, Security Engineers,
Application Teams\
**Lab type:** Platform topology, environment standards, naming, REC/REDB
patterns, service tiers, sizing, storage/network classes, security
baselines, GitOps, policy-as-code, observability, backup/DR tiers,
upgrade rings, self-service controls, exceptions, runbooks, and
production acceptance

---

# 1. Objective

An application team requests a staging database for orders. Who approves
the capacity, chooses the storage class, verifies a backup and signs off
on retirement? This chapter follows the request through a platform catalog,
a rendered database manifest and an offline policy check. The same controls
can then be tested against production requirements.

By the end of this chapter, you should be able to:

-   design multi-environment Redis Enterprise platform standards.
-   define environment and cluster boundaries.
-   standardize naming and labels.
-   define REC and REDB patterns.
-   build database service tiers.
-   define sizing and capacity guardrails.
-   standardize storage and networking.
-   define security and secret-management baselines.
-   standardize GitOps repository structure.
-   apply policy-as-code.
-   define observability and SLO standards.
-   define backup/DR tiers.
-   create upgrade rings.
-   provide safe self-service.
-   govern exceptions.
-   execute platform runbooks and acceptance gates.

---

# 2. Core Production Principle

Publish the supported deployment patterns, identify which controls are mandatory and give teams a documented review path for workload-specific needs. The tiers, budgets and approval examples below are illustrative organizational choices. Verify product constraints against the installed release.

---

# Part 1 — Why Platform Standards

## 3. Without Standards

Teams may independently choose:

``` text
different naming
different storage
different backup
different TLS
different monitoring
different sizing
different upgrade procedures
```

This increases operational risk.

---

# Part 2 — Standardization Benefits

## 4. Outcomes

A good platform standard improves:

``` text
repeatability
security
supportability
automation
incident response
capacity planning
cost visibility
```

---

# Part 3 — Platform Scope

## 5. Define

Document which environments the platform supports:

``` text
development
test
staging
performance
production
DR
```

Not every organization needs all of them.

---

# Part 4 — Environment Isolation

## 6. Decision

A namespace scopes Kubernetes objects and access. Two Redis Enterprise databases (REDBs) on one Redis Enterprise cluster (REC) can still share CPU, memory, storage paths, administrators and an upgrade window. Separate RECs on the same Kubernetes cluster still share the control plane and cluster-wide custom resource definitions (CRDs). Document which failure or trust boundary each layer actually provides.

Possible boundaries include:

``` text
separate Kubernetes cluster
separate Redis Enterprise cluster
separate namespace
separate database
```

Choose based on:

``` text
risk
compliance
blast radius
cost
performance
```

---

# Part 5 — Production Isolation

## 7. Principle

Production should have stronger isolation and change controls than
disposable development environments.

Avoid sharing infrastructure in ways that allow development workloads to
create production resource pressure.

---

# Part 6 — Environment Matrix

## 8. Example

| Environment | Example isolation | Recovery evidence | Change control |
| --- | --- | --- | --- |
| Development | Shared nonproduction REC | Rebuild disposable fixtures | Automated checks |
| Test | Separate namespaces and quotas | Repeatable reset | Reviewed pipeline |
| Staging | Production-like, separate from production | Restore and dependency tests | Rehearsed rollout |
| Production | Approved REC and trust boundary | Tier-specific recovery proof | Reviewed change and recovery plan |

Use synthetic data outside production unless the target environment is approved for the source data classification.

---

# Part 7 — Cluster Boundary

## 9. Ask

For example, a staging application that must rehearse an incompatible CRD upgrade needs an independent Kubernetes control plane. A second namespace in production would expose production resources to the same CRD change.

A Redis Enterprise cluster boundary should consider:

``` text
failure domain
capacity
tenant isolation
compliance
upgrade blast radius
regional architecture
```

---

# Part 8 — Multi-Cluster Strategy

## 10. Reasons

Multiple clusters may be appropriate for:

``` text
regions
business units
regulated workloads
capacity domains
environment isolation
upgrade rings
```

Avoid creating clusters without an operational reason.

---

# Part 9 — Naming Standard

## 11. Goals

Names should communicate:

``` text
application
environment
region
purpose
```

while remaining compatible with Kubernetes/product constraints.

---

# Part 10 — Example Naming

## 12. Pattern

Use a stable identifier for a database that spans regions. Record participant regions in inventory. Check for name collisions across all namespaces sharing the target REC and in generated Service names. Confirm the Redis admission controller is operating before relying on its duplicate-name check.

Conceptual:

``` text
<app>-<env>-<purpose>
```

Examples:

``` text
orders-prod-cache
identity-prod-session
analytics-stg-feature
```

Use organizational standards.

---

# Part 11 — Avoid Sensitive Names

## 13. Security

Do not encode:

``` text
passwords
customer secrets
regulated identifiers
credentials
```

in resource names or labels.

---

# Part 12 — Namespace Standard

## 14. Kubernetes

For a multi-namespace deployment, configure the REC to manage the consumer namespace and grant the required roles to both Operator and REC identities there. Use `spec.redisEnterpriseCluster.name` for a REDB in a different namespace. Verify watch scope, authorization and the reported REC association independently.

Define:

``` text
which namespace owns REC
which namespace owns databases
which namespaces application teams can modify
```

Match the supported Operator architecture.

---

# Part 13 — Labels

## 15. Required Metadata

Use an organization-controlled prefix for automated labels. Use a stable team slug as the owner value and resolve contact details through the catalog. A label can describe ownership but cannot authorize a change. Validate the submitting identity against the approved team and namespace.

Useful labels/metadata include:

``` text
environment
application
team
cost-center
criticality
data-classification
service-tier
region
```

Use Kubernetes-compliant keys/values.

---

# Part 14 — Ownership

## 16. Every Database

Record:

``` text
technical owner
business owner
on-call
application
repository
```

Orphaned databases are operational debt.

---

# Part 15 — REC Standard

## 17. Platform-Owned

Redis Enterprise cluster resources should normally be managed by the
platform/Redis team.

Application teams should not casually change:

``` text
node count
cluster resources
storage
scheduling
version
```

---

# Part 16 — REC Sizing Classes

## 18. Example

Create validated cluster/node classes such as:

``` text
standard
memory-optimized
high-throughput
```

The actual CPU/memory/storage values must come from workload
qualification.

---

# Part 17 — REC Capacity Headroom

## 19. Standard

For a simplified placement check, four Redis nodes with 24 GiB usable each after reserves provide 72 GiB after one node is lost. A 34 GiB primary footprint with equal-size replicas uses 68 GiB, leaving 4 GiB. If recovery requires another 6 GiB, reject the placement. Check actual shard fit and failure domains separately. Normalize units before comparing a REDB memory request with node capacity.

Define required headroom for:

``` text
node failure
maintenance
resharding
upgrade
recovery
growth
```

---

# Part 18 — REDB Standard

## 20. Database Contract

Application teams should request a database through a documented
contract rather than arbitrary YAML.

---

# Part 19 — Database Request Fields

## 21. Example

``` text
application
environment
owner
criticality
capacity
expected ops/sec
value size
connections
persistence
eviction
backup tier
DR tier
TLS
```

---

# Part 20 — Service Tiers

## 22. Purpose

Define a small number of supported database classes.

Example:

``` text
Bronze
Silver
Gold
```

Names are organizational.

---

# Part 21 — Bronze Example

## 23. Concept

Suitable for lower-criticality/rebuildable workloads.

Could define:

``` text
basic availability
standard monitoring
limited backup
standard support
```

Do not copy this directly into production policy without review.

---

# Part 22 — Silver Example

## 24. Concept

Could include:

``` text
replication
backup
stronger SLO
higher monitoring
restore testing
```

---

# Part 23 — Gold Example

## 25. Concept

Could include:

``` text
higher availability
strict backup/RPO/RTO
DR/Active-Active where justified
enhanced monitoring
capacity reservation
```

---

# Part 24 — Tier Matrix

## 26. Template

| Control | Bronze | Silver | Gold |
| --- | --- | --- | --- |
| Typical use | Disposable cache | Recoverable application state | Critical regional service |
| Replica policy | Optional in disposable labs | Enabled | Enabled with verified placement |
| Backup | B0 with rebuild evidence | B1 daily | B2 based on approved recovery point |
| Recovery | D0 rebuild | D1 restore | D2 warm site or qualified D3 |
| Example drill | Rebuild on release | Quarterly restore | Monthly restore and regional rehearsal |
| Owner evidence | Source reload and load limits | Restore timing and integrity | Regional capacity and business validation |

These profiles are examples. Record separate numeric recovery point
(RPO), recovery time (RTO) and service-level objectives (SLOs) with the
business owner. A tier label alone establishes no availability guarantee.

---

# Part 25 — Sizing Standard

## 27. Inputs

Sizing requires:

``` text
dataset
growth
ops/sec
command mix
value sizes
connections
TTL
replication
persistence
Search/JSON/vector
```

---

# Part 26 — Do Not Size by Data Alone

## 28. Example

Two 100 GB databases may have very different requirements if:

``` text
one = 5k ops/sec
one = 500k ops/sec
```

---

# Part 27 — Capacity Guardrail

## 29. Require

Every production database should have:

``` text
current usage
forecast
warning threshold
scale trigger
owner
```

---

# Part 28 — Connection Guardrail

## 30. Standard

For 30 pods with one 20-connection pool each, steady demand can reach 600 connections. Ten additional pods during rollout raise the potential total to 800. Include pools per process, monitoring, reconnect overlap and per-node limits in the budget.

Require client connection pooling and fleet connection budgeting.

Avoid one-connection-per-request patterns.

---

# Part 29 — Key / Value Guardrail

## 31. Standard

Define operational review thresholds for:

``` text
large keys
large values
unbounded collections
```

Use workload-specific limits.

---

# Part 30 — TTL Standard

## 32. Require

Every cache database should document:

``` text
TTL strategy
no-TTL exceptions
expiration behavior
source-protection strategy
```

---

# Part 31 — Eviction Standard

## 33. Require

A cache with a protected source may tolerate eviction. For state that must survive memory pressure, evaluate `noeviction` and test how the application handles rejected writes. Neither policy substitutes for a recovery plan.

Database eviction policy must match data semantics.

Do not allow teams to select eviction policy without understanding
whether data is:

``` text
cache
rebuildable
durable
```

---

# Part 32 — Persistence Standard

## 34. Classification

Separate node storage, database persistence, in-memory replication and independent backups. A Redis node volume alone does not configure database durability. A replica can propagate accidental deletion. Verify the selected recovery design with a restore or rebuild drill.

Define persistence requirements by service tier.

Avoid enabling/disabling persistence solely from habit.

---

# Part 33 — Storage Classes

## 35. Platform Approved

Redis documents persistent storage as required for production Kubernetes deployments. Select a supported block-backed class mounted with ext4 or XFS. Configure `spec.persistentSpec.storageClassName` on the REC before deployment. Treat a class change as a migration requiring a supported procedure.

Publish supported Kubernetes StorageClasses for Redis.

For each class document:

``` text
provider/type
IOPS
throughput
latency
expansion
topology
reclaim behavior
```

---

# Part 34 — Unsupported Storage

## 36. Guardrail

Exclude NFS, NFS-like storage and shared multi-writer volumes from the Redis node storage catalog. An internal exception cannot establish vendor support. For a supported but locally unqualified class, require performance, failure and recovery qualification before admitting it.

---

# Part 35 — Storage Capacity

## 37. Alerting

Standardize:

``` text
warning
critical
forecast
expansion procedure
```

---

# Part 36 — Network Standard

## 38. Document

Approved:

``` text
CNI
service types
load balancers
DNS
NetworkPolicy patterns
firewall paths
cross-region connectivity
```

---

# Part 37 — NetworkPolicy Baseline

## 39. Principle

Verify that the networking implementation enforces policy. When both endpoints are isolated, allow client egress and server ingress. Check DNS separately. Standard policies are additive, so inspect all matching policies. Test an authorized client and an unrelated client from the intended namespaces.

Use least privilege while allowing required:

``` text
Redis client
Operator
cluster communication
DNS
monitoring
backup
Active-Active
```

---

# Part 38 — Endpoint Standard

## 40. Application Contract

Applications should receive a documented endpoint pattern.

Avoid hard-coded pod IPs.

---

# Part 39 — DNS Standard

## 41. Document

``` text
record ownership
TTL
failover behavior
client caching expectations
```

---

# Part 40 — TLS Standard

## 42. Require

Require clients to verify the endpoint hostname and CA chain. Test rejection of an untrusted certificate with a disposable client. An enabled TLS setting alone cannot prove hostname verification or application authorization.

Define:

``` text
minimum approved TLS configuration
certificate issuer
rotation owner
expiry alerting
trust distribution
```

---

# Part 41 — Authentication Standard

## 43. Require

Use approved Redis authentication/authorization mechanisms.

Avoid shared credentials across unrelated applications where finer
isolation is supported.

---

# Part 42 — Secret Management

## 44. Standard

Use Secret references in reviewed manifests. Kubernetes Secret data encoded with base64 is reversible. Keep Secret objects with embedded credentials, rendered values and connection strings out of repositories, build logs and review artifacts.

Secrets should come from approved secret systems.

Do not commit plaintext credentials into GitOps repositories.

---

# Part 43 — Credential Rotation

## 45. Requirement

Document:

``` text
rotation cadence
owner
application transition
rollback
validation
```

---

# Part 44 — RBAC

## 46. Kubernetes

Kubernetes RBAC governs API access. Redis ACLs govern commands and data access. Review both. A team allowed to modify REDBs can cause disruptive database changes even without permission to read database credentials.

Separate permissions for:

``` text
platform administrators
Redis administrators
application developers
read-only operators
automation
```

---

# Part 45 — Least Privilege

## 47. Application

An application should not receive cluster-administration access merely
because it needs Redis commands.

---

# Part 46 — GitOps Standard

## 48. Source of Truth

Production desired state should be represented through approved
version-controlled configuration where practical.

---

# Part 47 — Repository Structure

## 49. Example

``` text
redis-platform/
  base/
    rec/
    redb/
    networkpolicy/
    monitoring/
  environments/
    dev/
    staging/
    prod/
  policies/
  runbooks/
```

Adapt to the GitOps tool.

---

# Part 48 — Base + Overlay

## 50. Pattern

Keep common standards in base configuration and environment-specific
differences in overlays or equivalent abstractions.

Avoid copy/paste drift.

---

# Part 49 — Git Review

## 51. Production

Require peer review for production Redis configuration changes.

High-risk changes may require Redis/platform approval.

---

# Part 50 — Generated Resources

## 52. Ownership

Preview the rendered diff and prune list before every sync. Renaming a REDB can schedule deletion of the old database. Protect managed databases from unreviewed pruning and handle renames through a migration plan.

GitOps should manage supported declared custom resources.

The Redis Operator manages generated child resources.

Do not have two controllers fight over the same generated object.

---

# Part 51 — Manual Changes

## 53. Break Glass

Define:

``` text
when manual change is allowed
who approves
how recorded
how reconciled back to Git
```

---

# Part 52 — Drift Detection

## 54. Compare

Monitor:

``` text
Git desired state
Kubernetes CR state
Redis runtime state
```

---

# Part 53 — Policy as Code

## 55. Goal

Automatically reject unsafe configurations before production.

---

# Part 54 — Example Policies

## 56. Validate

Potential checks:

``` text
required owner label
approved StorageClass
approved service tier
TLS required
backup required for production
resource limits/requests
forbidden plaintext secret
```

---

# Part 55 — Admission Policy

## 57. Kubernetes

When using Kubernetes ValidatingAdmissionPolicy, scope the policy and its binding to the intended resource group, operations and namespaces. Start with audit or warning actions. Test authorized changes, rejected changes and controller updates before enforcing denial. Check deletion separately and use the old object when evaluating a delete request.

Use organizational admission-policy technology where appropriate.

Test policies carefully so they do not block Operator-generated
resources unexpectedly.

---

# Part 56 — CI Validation

## 58. Before Merge

Render the final overlay, reject duplicate YAML keys and validate the served CRD schema. Run policy checks on the rendered resource and verify the destination context. A strict server-side dry-run in a qualified test cluster can expose admission failures. It cannot prove placement, connectivity or successful reconciliation.

Validate:

``` text
YAML/schema
policy
naming
required labels
environment rules
security
```

---

# Part 57 — Golden Manifest

## 59. Purpose

Provide application teams a known-good database request/template.

Do not make teams invent REDB manifests from scratch.

---

# Part 58 — Golden Manifest Fields

## 60. Include

The following staging example targets an existing REC named `stg-rec`.
Save it as `orders.yaml` for the offline exercise. Its namespace, Secret
references, bucket and organization prefix are illustrative. Verify the
served schema, authorized namespace, capacity, credentials and destination
ownership before deployment. No live deployment is part of the exercise.

```yaml
apiVersion: app.redislabs.com/v1alpha1
kind: RedisEnterpriseDatabase
metadata:
  name: orders-stg-state
  namespace: orders-stg
  labels:
    platform.example.com/owner: orders-team
    platform.example.com/environment: staging
    platform.example.com/tier: silver
spec:
  redisEnterpriseCluster:
    name: stg-rec
  memorySize: 500MB
  replication: true
  persistence: aofEverySecond
  tlsMode: enabled
  databaseSecretName: orders-stg-auth
  backup:
    interval: 86400
    s3:
      awsSecretName: orders-stg-backup
      bucketName: example-orders-stg-backups
      subdir: orders-stg-state
```

The daily backup interval is in seconds. The platform provisions the
approved Secret references separately. Confirm that the application uses
the intended credentials and that a complete backup can be restored.
Register dashboards, alert routing and recovery ownership in the platform
workflow. Do not invent REDB spec fields for those external controls.

---

# Part 59 — Self-Service

## 61. Safe Abstraction

Self-service should expose business-relevant inputs:

``` text
capacity
criticality
backup tier
DR tier
owner
```

rather than every low-level Redis setting.

---

# Part 60 — Guardrails

## 62. Self-Service

Enforce:

``` text
maximum/minimum sizes
approved tiers
approved regions
quotas
security
backup
```

---

# Part 61 — Quotas

## 63. Prevent Exhaustion

Kubernetes can count custom resources in a namespace. This separate
example limits the number of REDB objects to four.

```yaml
apiVersion: v1
kind: ResourceQuota
metadata:
  name: database-count
  namespace: orders-stg
spec:
  hard:
    count/redisenterprisedatabases.app.redislabs.com: "4"
```

A count limit cannot sum `spec.memorySize`. The platform must track
requested logical capacity across all namespaces on a REC, account for
replicas and overhead separately, and validate physical placement. For a
resize, subtract the current reservation before adding the proposed one.
Serialize competing reservations or use an atomic allocation service.
Two concurrent CI jobs can otherwise spend the same remaining budget.

---

# Part 62 — Cost Attribution

## 64. Metadata

Distinguish requested capacity, reserved infrastructure and measured use. Allocate shared standby capacity and platform overhead explicitly so teams can reconcile their charges with the cluster bill.

Track:

``` text
team
application
environment
service tier
capacity
region
```

for FinOps.

---

# Part 63 — Observability Baseline

## 65. Every Production Database

Require dashboards for:

``` text
availability
latency
throughput
CPU
memory
connections
errors
capacity
```

---

# Part 64 — Kubernetes Baseline

## 66. Require

Monitor:

``` text
Operator
pods
nodes
PVC
events
storage
network
```

---

# Part 65 — Application Baseline

## 67. Require

Application teams should monitor:

``` text
Redis command latency
timeouts
retries
pool wait
fallback/source load
```

---

# Part 66 — SLO Standard

## 68. Per Tier

Example objective for one service: 99.9% of eligible requests succeed in a rolling 30-day window. At 2,000,000 requests that permits 2,000 failures. Define timeout handling, exclusions and a separate latency target. Request-based error budgets cannot be converted directly to downtime minutes when traffic varies.

Define:

``` text
availability target
latency objective
error objective
recovery objective
```

Avoid one SLO for every workload.

---

# Part 67 — Alert Ownership

## 69. Every Alert

Must identify:

``` text
owner
severity
runbook
escalation
```

---

# Part 68 — Backup Tier

## 70. Standardize

For B1, verify the latest complete backup set and its recoverable data timestamp. A daily schedule can exceed 24 hours of exposure when completion is delayed or a job fails. Select B2 from the approved loss budget and measured completion times.

Example:

``` text
B0 = no backup / rebuildable
B1 = daily
B2 = tighter RPO
```

Use organizational definitions.

---

# Part 69 — Restore Testing

## 71. Requirement

Higher-criticality tiers should have more frequent restore validation.

---

# Part 70 — DR Tier

## 72. Standardize

Example:

``` text
D0 = rebuild
D1 = backup restore
D2 = warm regional recovery
D3 = Active-Active
```

These are conceptual names.

---

# Part 71 — DR Tier Selection

## 73. Business Driven

Choose based on:

``` text
RPO
RTO
criticality
cost
regional requirement
data semantics
```

---

# Part 72 — Active-Active Is Not Default

## 74. Principle

Before selecting D3, document concurrent writers, conflict resolution, retry safety, regional capacity and application routing. Rehearse rejoin and failback using [Chapter 67](67-redis-enterprise-active-active-regional-cutover-rejoin-failback-engineering.md).

Do not use Active-Active merely because it exists.

It adds:

``` text
cost
network
semantic complexity
testing
operations
```

Use it where business requirements justify it.

---

# Part 73 — Upgrade Rings

## 75. Reduce Risk

Example:

``` text
Ring 0 = lab/dev
Ring 1 = test
Ring 2 = staging
Ring 3 = lower-risk production
Ring 4 = critical production
```

---

# Part 74 — Promotion Gate

## 76. Between Rings

Choose the ring boundary by shared infrastructure. A cluster-wide CRD upgrade affects every namespace, including any later ring sharing that cluster. Test the supported Operator, REC and database sequence and verify recovery evidence before promotion.

Require:

``` text
functional validation
performance validation
backup validation
monitoring
soak
known-issue review
```

---

# Part 75 — Version Standard

## 77. Avoid Sprawl

Define:

``` text
preferred version
allowed previous version
end-of-support deadline
exception process
```

---

# Part 76 — Client Version Standard

## 78. Include

Maintain approved client-library versions/framework compatibility.

Server standardization alone is insufficient.

---

# Part 77 — Maintenance Windows

## 79. Standard

Define normal windows for:

``` text
upgrade
capacity change
certificate rotation
network maintenance
```

Critical incidents remain separate.

---

# Part 78 — Change Classification

## 80. Example

``` text
low risk
standard
high risk
emergency
```

Map Redis changes to required approvals and validation.

---

# Part 79 — Exception Process

## 81. Necessary

Standards need a controlled exception mechanism.

Record:

``` text
requested deviation
business reason
risk
compensating control
owner
expiry
```

---

# Part 80 — Exception Expiry

## 82. Avoid Permanent Drift

At expiry, block new use of the deviation and notify the owner. Plan a reviewed migration for existing workloads. Avoid automatically deleting or restarting a production database when an exception expires.

Every temporary exception should have a review/expiry date.

---

# Part 81 — Compliance Evidence

## 83. Automate

Collect:

``` text
TLS enabled
backup status
version
owner labels
restore evidence
DR test evidence
```

where practical.

---

# Part 82 — Platform Scorecard

## 84. Example

| Status | Meaning | Next action |
| --- | --- | --- |
| Pass | Current evidence meets the control | Record evidence and next review |
| Fail | Control violated | Block promotion and assign remediation |
| Unknown | Missing or stale evidence | Obtain evidence before approval |
| Exception | Scoped, approved deviation | Track controls, owner and expiry |

Evaluate ownership, security, recovery, capacity, monitoring and version
support separately. A favorable average must never hide a failed required
control.

---

# Part 83 — Platform Catalog

## 85. Maintain

Inventory:

``` text
database
environment
owner
tier
capacity
version
backup tier
DR tier
region
```

---

# Part 84 — Orphan Detection

## 86. Periodic

Zero traffic during a short window can describe a standby or seasonal application. Compare long-term observations with the catalog, scheduled jobs, recovery dependencies and business owner before proposing retirement.

Identify resources with:

``` text
missing owner
retired application
no traffic
expired exception
unsupported version
```

---

# Part 85 — Decommission Standard

## 87. Require

1. Verify the Kubernetes context, namespace, UID, REC association and database identity. Confirm all application and recovery dependencies.
2. Obtain owner approval, retention disposition and restore evidence where required. Drain writers and verify actual traffic.
3. Review GitOps deletion and prune effects as a destructive change. Deleting a managed REDB removes its backing database and data.
4. Execute the approved retirement procedure. Monitor finalizers, controller events and underlying cleanup.
5. Verify the intended outcome and unaffected neighbors before retiring monitoring, releasing reservations and closing the catalog record.

---

# Part 86 — No Direct Production Deletion

## 88. Guardrail

Production database deletion should require deliberate approval and
evidence.

---

# Part 87 — Capacity Review Cadence

## 89. Periodic

Review:

``` text
growth
headroom
hot keys
connections
storage
cost
failure-state capacity
```

---

# Part 88 — Security Review Cadence

## 90. Periodic

Review:

``` text
credentials
certificates
RBAC
TLS
network policy
audit
```

---

# Part 89 — DR Review Cadence

## 91. Periodic

Review:

``` text
RPO/RTO
backup success
restore test
Active-Active health
regional failover drill
```

---

# Part 90 — Platform Acceptance Lab

## 92. Scenario

Run this small CI exercise locally with Python 3 and PyYAML. The input
is the single REDB document from section 60. Store the code in
`check_orders.py` alongside `orders.yaml` and run
`python check_orders.py`. It reads no cluster credentials.

```python
from pathlib import Path
import re
import yaml


def check_orders(doc, *, reserved_mb, old_mb=0, budget_mb=2000):
    """Check selected controls for the orders staging fixture only."""
    for value in (reserved_mb, old_mb, budget_mb):
        if type(value) is not int or value < 0:
            raise ValueError("Invalid reservation input")
    if old_mb > reserved_mb:
        raise ValueError("Previous allocation exceeds reserved capacity")

    def obj(value):
        return value if isinstance(value, dict) else {}

    root = obj(doc)
    meta = obj(root.get("metadata"))
    labels = obj(meta.get("labels"))
    spec = obj(root.get("spec"))
    backup = obj(spec.get("backup"))
    target = obj(backup.get("s3"))
    size = spec.get("memorySize")
    match = re.fullmatch(r"([1-9][0-9]{0,8})MB", size) if isinstance(size, str) else None
    mb = int(match.group(1)) if match else 0
    checks = {
        "api": root.get("apiVersion") == "app.redislabs.com/v1alpha1"
               and root.get("kind") == "RedisEnterpriseDatabase",
        "destination": meta.get("namespace") == "orders-stg"
                       and meta.get("name") == "orders-stg-state"
                       and obj(spec.get("redisEnterpriseCluster")).get("name") == "stg-rec",
        "owner": labels.get("platform.example.com/owner") == "orders-team",
        "environment": labels.get("platform.example.com/environment") == "staging",
        "tier": labels.get("platform.example.com/tier") == "silver",
        "tls": spec.get("tlsMode") == "enabled",
        "auth": spec.get("databaseSecretName") == "orders-stg-auth",
        "replication": spec.get("replication") is True,
        "persistence": spec.get("persistence") == "aofEverySecond",
        "backup": backup.get("interval") == 86400
                  and target.get("awsSecretName") == "orders-stg-backup"
                  and target.get("bucketName") == "example-orders-stg-backups"
                  and target.get("subdir") == "orders-stg-state",
        "capacity": mb >= 100 and reserved_mb - old_mb + mb <= budget_mb,
    }
    return [name for name, ok in checks.items() if not ok]


if __name__ == "__main__":
    doc = yaml.safe_load(Path("orders.yaml").read_text(encoding="utf-8"))
    failed = check_orders(doc, reserved_mb=1500)
    if failed:
        raise SystemExit("Blocked: " + ", ".join(failed))
    print("Selected staging checks passed")
```

The fixture accepts integer MB values only. The Redis API supports
other formats. The example adds 500MB to 1,500MB and reaches the 2,000MB
budget exactly. Supply reservation values from a trusted inventory in
a real workflow. Verify that the previous allocation belongs to this
database before crediting it.

The code checks selected fields only. Use separate duplicate-key checks,
schema validation, secret scanning, authorization and atomic reservation.
An offline pass leaves admission, deployment, runtime configuration,
monitoring, backup, restore and decommissioning unverified.

---

# Part 91 — Failure Scenario 1: Missing Owner

## 93. Test

Use a copy of the section 60 fixture. A local policy failure demonstrates only that check. Test actual admission separately and confirm the rejection reason.

Submit a test database request without ownership metadata.

Expected:

``` text
CI/admission rejection
```

---

# Part 92 — Failure Scenario 2: Unsupported StorageClass

## 94. Test

Evaluate a disposable REC manifest with a supported but unapproved `spec.persistentSpec.storageClassName`. Expect the platform allowlist to reject it. Test an unsupported shared filesystem separately and require rejection regardless of local exceptions.

---

# Part 93 — Failure Scenario 3: Production Without Backup

## 95. Test

Use a production policy fixture offline and remove the required backup configuration. Expect the rendered-manifest policy to block it. The section 92 staging check can demonstrate the missing-backup case on Silver. A rejection for the wrong environment alone does not test production backup policy.

---

# Part 94 — Failure Scenario 4: Plaintext Secret

## 96. Test

Use a harmless fake value in a lab manifest that violates secret policy.

Expected:

``` text
CI/security policy rejects
```

Never use a real credential.

---

# Part 95 — Failure Scenario 5: Capacity Above Quota

## 97. Test

Try a 600MB creation with 1,500MB already reserved against a 2,000MB logical budget. Then model a resize from 500MB to 600MB within the same reservation total. The new allocation would reach 2,100MB while the resize would reach 1,600MB.

Request more capacity than the team's allowed quota.

Expected:

``` text
request rejected/escalated
```

---

# Part 96 — Failure Scenario 6: Unsupported Version

## 98. Test

Request a nonapproved version in a disposable pipeline.

Expected:

``` text
version policy blocks
```

---

# Part 97 — Failure Scenario 7: Git Drift

## 99. Test

Use a harmless annotation on a disposable Git-managed ConfigMap. Verify drift detection and record whether automatic repair is enabled. If it is disabled, perform the approved sync and confirm restoration.

---

# Part 98 — Failure Scenario 8: Expired Exception

## 100. Test

Use a test exception beyond its review date.

Expected:

``` text
compliance signal / deployment block according to policy
```

---

# Part 99 — Failure Scenario 9: Missing Monitoring

## 101. Test

Provision a disposable database without expected dashboard/alert
registration.

Expected:

``` text
acceptance gate fails
```

---

# Part 100 — Failure Scenario 10: Decommission Without Approval

## 102. Test/Tabletop

Keep this exercise on paper or in a mocked workflow. Inspect the denied plan and verify that the controller never received a deletion request.

Attempt the workflow without required owner approval.

Expected:

``` text
deletion blocked
```

---

# Part 101 — Troubleshooting Matrix

## 103. Common Problems

| Symptom | Investigate |
| --- | --- |
| teams bypass standard | self-service too difficult / policy gap |
| GitOps and Operator fight | ownership boundary |
| database created without monitoring | provisioning workflow |
| unsupported storage appears | policy/admission |
| capacity exhausted by one team | quota/service tier |
| many unique configs | missing golden patterns |
| version sprawl | upgrade rings/version policy |
| unknown database owner | catalog/labels |
| backup inconsistent across prod | service-tier enforcement |
| permanent exceptions grow | expiry/governance |

---

# Part 102 — Runbook 1: New Production Database

## 104. Procedure

``` text
1. receive application requirements.
2. classify service/backup/DR tier.
3. validate capacity/workload.
4. generate approved manifest.
5. run CI/policy checks.
6. deploy through GitOps.
7. validate monitoring/security/backup.
8. complete production acceptance.
```

---

# Part 103 — Runbook 2: Capacity Expansion

## 105. Procedure

``` text
1. confirm utilization/growth.
2. identify database/cluster constraint.
3. validate failure-state capacity.
4. choose approved sizing change.
5. submit reviewed Git change.
6. monitor reconciliation.
7. validate SLO/headroom.
8. update catalog/cost forecast.
```

---

# Part 104 — Runbook 3: Security Exception

## 106. Procedure

``` text
1. document requested deviation.
2. identify business reason.
3. assess risk.
4. define compensating controls.
5. obtain approval.
6. set expiry/review.
7. monitor compliance.
8. remove exception when resolved.
```

---

# Part 105 — Runbook 4: Git Drift

## 107. Procedure

``` text
1. identify drift.
2. identify actor/reason.
3. determine emergency vs accidental.
4. protect service.
5. reconcile Git/runtime.
6. validate Redis health.
7. record break-glass action.
8. improve guardrail if needed.
```

---

# Part 106 — Runbook 5: Unsupported Version

## 108. Procedure

``` text
1. inventory affected resources.
2. identify support deadline.
3. validate target version/path.
4. schedule through upgrade rings.
5. upgrade lower environments.
6. promote after gates.
7. upgrade production.
8. close version exception.
```

---

# Part 107 — Runbook 6: Orphaned Database

## 109. Procedure

``` text
1. identify missing/retired owner.
2. inspect traffic/dependencies.
3. locate application/repository.
4. assign owner or mark for retirement.
5. determine backup/retention.
6. obtain approval.
7. decommission safely if unused.
8. update catalog.
```

---

# Part 108 — Runbook 7: Service-Tier Change

## 110. Procedure

``` text
1. document new business requirement.
2. compare current/target tier.
3. identify capacity/security/backup/DR changes.
4. validate cost.
5. apply approved configuration.
6. test restore/DR as required.
7. update SLO/alerts.
8. update catalog.
```

---

# Part 109 — Runbook 8: Platform Standard Change

## 111. Procedure

``` text
1. define proposed standard.
2. assess affected databases.
3. test in Ring 0.
4. validate automation/policy.
5. publish migration guidance.
6. roll through upgrade rings.
7. track exceptions.
8. update platform documentation.
```

---

# Part 110 — Database Catalog Template

## 112. Record

``` text
Database:
Application:
Environment:
Owner:
Business owner:
Region:
Service tier:
Capacity:
Redis version:
Client:
Storage class:
Backup tier:
DR tier:
SLO:
Repository:
Exception:
```

---

# Part 111 — Service Tier Template

## 113. Record

``` text
Tier:
Criticality:
Availability:
Latency objective:
Replication:
Persistence:
Backup:
Restore cadence:
RPO:
RTO:
DR:
Monitoring:
Support:
Capacity headroom:
```

---

# Part 112 — Exception Template

## 114. Record

``` text
Resource:
Standard:
Requested deviation:
Reason:
Risk:
Compensating control:
Owner:
Approver:
Start:
Expiry:
Review:
Remediation plan:
```

---

# Part 113 — Golden Request Template

## 115. Example Inputs

| Application input | Illustrative value | Platform responsibility |
| --- | --- | --- |
| Application and owner | orders, orders-team | Verify identity and catalog ownership |
| Environment and region | staging, approved lab region | Resolve context, namespace and REC |
| Service and recovery | Silver, B1, D1 | Render backup policy and schedule restore validation |
| Logical capacity | 500MB | Reserve capacity and test physical placement |
| Peak load | 2,000 operations/s, 120 connections | Qualify workload and pool limits |
| Data semantics | Recoverable application state | Review eviction, persistence and recovery objectives |

The inputs describe section 60. The platform resolves storage, endpoints,
Secret references and monitoring from the approved catalog.

---

# Part 114 — Production Acceptance

## 116. Platform Architecture

-   [ ] environment boundaries documented.
-   [ ] cluster boundaries documented.
-   [ ] naming standard published.
-   [ ] namespace standard published.
-   [ ] ownership labels required.
-   [ ] platform catalog implemented.

## 117. Database Standards

-   [ ] REC ownership defined.
-   [ ] REDB request contract defined.
-   [ ] service tiers defined.
-   [ ] sizing inputs defined.
-   [ ] capacity guardrails defined.
-   [ ] connection standards defined.
-   [ ] TTL/eviction/persistence standards defined.

## 118. Infrastructure / Security

-   [ ] approved StorageClasses documented.
-   [ ] networking standard documented.
-   [ ] NetworkPolicy baseline defined.
-   [ ] TLS standard defined.
-   [ ] authentication standard defined.
-   [ ] secret-management standard defined.
-   [ ] RBAC roles defined.

## 119. Automation / Governance

-   [ ] GitOps structure defined.
-   [ ] golden manifests available.
-   [ ] CI validation enabled.
-   [ ] policy-as-code enabled.
-   [ ] drift detection enabled.
-   [ ] quotas defined.
-   [ ] exception workflow defined.
-   [ ] exception expiry enforced.

## 120. Operations

-   [ ] observability baseline defined.
-   [ ] SLO tiers defined.
-   [ ] backup tiers defined.
-   [ ] DR tiers defined.
-   [ ] upgrade rings defined.
-   [ ] version policy defined.
-   [ ] maintenance/change policy defined.
-   [ ] decommission process defined.

## 121. Acceptance

-   [ ] ten policy failure scenarios tested.
-   [ ] eight platform runbooks reviewed.
-   [ ] self-service lifecycle tested end-to-end.
-   [ ] production acceptance completed.

---

# 122. Knowledge Validation

1.  Why should Redis Enterprise platform standards exist?
2.  Why should standardization not force every workload to be identical?
3.  What factors influence environment isolation?
4.  Why should production have stronger isolation?
5.  What factors define a Redis Enterprise cluster boundary?
6.  Why should naming include application/environment/purpose?
7.  Why are ownership labels essential?
8.  Why should REC resources normally be platform-owned?
9.  What is the purpose of database service tiers?
10. Why should database sizing include workload, not only data size?
11. Why are connection guardrails needed?
12. Why should TTL strategy be part of a cache standard?
13. Why must eviction policy match data semantics?
14. Why should only qualified StorageClasses be allowed?
15. Why should applications use stable endpoints instead of pod IPs?
16. Why should plaintext secrets be excluded from Git?
17. Why separate platform/admin/application RBAC?
18. What problem does GitOps solve?
19. Why should GitOps not manage Operator-generated child resources?
20. What is drift detection?
21. What can policy-as-code prevent?
22. Why are golden manifests useful?
23. Why should self-service expose business inputs rather than every
    Redis knob?
24. Why are quotas important?
25. Why should SLOs vary by service tier?
26. Why should Active-Active not be the default DR tier?
27. What are upgrade rings?
28. Why should exceptions expire?
29. Why maintain a database catalog?
30. What must pass before a Redis Enterprise platform standard is
    production-ready?

---

# 123. Hands-On Acceptance Checklist

-   [ ] Defined environment matrix.
-   [ ] Defined cluster boundaries.
-   [ ] Defined naming standard.
-   [ ] Defined namespace standard.
-   [ ] Defined required labels.
-   [ ] Built database catalog.
-   [ ] Defined REC ownership.
-   [ ] Defined REDB request contract.
-   [ ] Defined service tiers.
-   [ ] Defined sizing inputs.
-   [ ] Defined capacity guardrails.
-   [ ] Defined connection guardrails.
-   [ ] Defined TTL/eviction/persistence standards.
-   [ ] Published approved StorageClasses.
-   [ ] Defined networking standard.
-   [ ] Defined NetworkPolicy baseline.
-   [ ] Defined TLS/authentication standards.
-   [ ] Defined secret-management standard.
-   [ ] Defined RBAC.
-   [ ] Created GitOps repository structure.
-   [ ] Created golden manifest/request.
-   [ ] Added CI validation.
-   [ ] Added policy-as-code.
-   [ ] Added drift detection.
-   [ ] Defined quotas.
-   [ ] Defined observability/SLO baseline.
-   [ ] Defined backup tiers.
-   [ ] Defined DR tiers.
-   [ ] Defined upgrade rings.
-   [ ] Defined version policy.
-   [ ] Defined exception process.
-   [ ] Tested ten policy failure scenarios.
-   [ ] Completed eight runbooks.
-   [ ] Completed production acceptance.

---

# 124. Cleanup

The offline examples create no Kubernetes resources. Remove local test
copies when no longer needed. For an authorized disposable deployment,
inventory the exact test objects and review the GitOps prune plan before
removal. Follow section 87 for database retirement. Never delete a shared
namespace, CRD or Operator bundle as a shortcut.

Remove temporary exceptions and policies only after checking their scope.
Use exact run-owned keys for any test data cleanup. Verify that GitOps,
monitoring and quotas match the original baseline and that production
resources remain unchanged.

---

# 125. Key Takeaways

1.  A mature Redis Enterprise platform provides validated patterns
    instead of requiring every team to invent its own design.
2.  Standards should eliminate accidental variation while allowing
    justified workload differences.
3.  Environment and cluster boundaries should reflect blast radius,
    compliance, capacity, and cost.
4.  Naming, labels, ownership, and catalogs make resources operable.
5.  REC infrastructure should normally remain platform-owned.
6.  REDB provisioning should use a documented service contract.
7.  Service tiers turn technical capabilities into consumable platform
    products.
8.  Sizing must include workload, connections, data semantics, growth,
    and advanced capabilities.
9.  Capacity standards need warning thresholds, scale triggers, and
    failure-state headroom.
10. Storage classes should be qualified before Redis workloads use them.
11. Networking, DNS, TLS, authentication, and secrets need platform-wide
    baselines.
12. GitOps provides a reviewable desired-state source but must respect
    Operator ownership boundaries.
13. Policy-as-code can stop unsafe configuration before it reaches
    production.
14. Golden manifests and self-service reduce configuration drift.
15. Self-service should expose business requirements rather than every
    low-level Redis option.
16. Quotas protect shared infrastructure from uncontrolled consumption.
17. Observability and SLOs should be mandatory platform capabilities.
18. Backup and DR should be service tiers tied to business RPO/RTO.
19. Active-Active should be selected for a business requirement, not
    used as a default.
20. Upgrade rings reduce version-change blast radius.
21. Server and client version policies both matter.
22. Exceptions are necessary but require risk, ownership, compensating
    controls, and expiry.
23. Compliance evidence should be automated where possible.
24. Decommissioning needs the same governance discipline as
    provisioning.
25. Production readiness requires architecture, security, automation,
    policy, observability, backup/DR, lifecycle governance, and tested
    operations together.

---

# 126. References

Validate all platform standards against the exact deployed Redis
Enterprise version, Redis Enterprise Kubernetes Operator version,
Kubernetes distribution, cloud/storage/network providers, organizational
security requirements, and current official documentation.

- [Redis database controller](https://redis.io/docs/latest/operate/kubernetes/re-databases/db-controller/)
- [Multi-namespace management](https://redis.io/docs/latest/operate/kubernetes/re-clusters/multi-namespace/)
- [Redis persistent volumes](https://redis.io/docs/latest/operate/kubernetes/recommendations/persistent-volumes/)
- [REDB API](https://redis.io/docs/latest/operate/kubernetes/reference/api/redis_enterprise_database_api/)
- [REC API](https://redis.io/docs/latest/operate/kubernetes/reference/api/redis_enterprise_cluster_api/)
- [Custom resource deletion](https://redis.io/docs/latest/operate/kubernetes/re-clusters/delete-custom-resources/)
- [Upgrade prerequisites and sequence](https://redis.io/docs/latest/operate/kubernetes/upgrade/upgrade-redis-cluster/)
- [Redis Kubernetes architecture](https://redis.io/docs/latest/operate/kubernetes/architecture/)
- [Kubernetes resource quotas](https://kubernetes.io/docs/concepts/policy/resource-quotas/)
- [Network policies](https://kubernetes.io/docs/concepts/services-networking/network-policies/)
- [Labels and selectors](https://kubernetes.io/docs/concepts/overview/working-with-objects/labels/)
- [Validating admission policy](https://kubernetes.io/docs/reference/access-authn-authz/validating-admission-policy/)
- [Multi-tenancy](https://kubernetes.io/docs/concepts/security/multi-tenancy/)

---

# Next Chapter

[Chapter 69 — Redis Enterprise Advanced Memory Forensics, Fragmentation & Allocator Engineering](69-redis-enterprise-advanced-memory-forensics-fragmentation-allocator-engineering.md)

Chapter 69 begins Part 12 — Advanced Operations, FinOps & Resilience.
It will go deeper than ordinary memory monitoring into used memory
versus RSS, allocator behavior, fragmentation ratios, active
defragmentation, big keys, expired/deleted memory behavior,
fork/persistence overhead, copy-on-write, container/Kubernetes memory
limits, OOM risk, memory-pressure incident forensics, controlled
experiments, troubleshooting, runbooks, capacity implications, and
production acceptance.
