# Chapter 43 — Redis Enterprise Automation, APIs, CLI & Infrastructure-as-Code Engineering

[← Previous · 42](42-redis-enterprise-upgrades-maintenance-change-engineering.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 44 →](44-redis-enterprise-governance-standards-operational-readiness-engineering.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 6 — Observability, Reliability, Change & Governance\
**Level:** Advanced → Production Automation & Platform Engineering\
**Audience:** SREs, DBREs, Platform Engineers, Redis Administrators,
DevOps Engineers, Developers\
**Lab type:** API discovery, CLI workflows, authentication, secret
handling, idempotent database lifecycle automation, RBAC workflows,
backup automation, Terraform/IaC patterns, Kubernetes automation, CI/CD
gates, drift detection, failure injection, troubleshooting, runbooks,
and production acceptance

------------------------------------------------------------------------

# 1. Objective

This chapter follows one request to increase the memory limit of an existing lab database. The workflow identifies the target, reads its current configuration, checks the desired state and produces a review decision. A separate example checks whether the application can write and read a temporary marker.

By the end, you should be able to choose an administrative interface, compare a documented response with a local policy, identify destructive plans, handle uncertain requests and resume partially completed work. The examples perform no management-plane mutations. Provisioning, deletion and recovery are operator-reviewed procedures.

------------------------------------------------------------------------

# 2. Core Production Principle

Automation should reduce operational risk.

Bad automation makes mistakes:

``` text
faster
more consistently
at larger scale
```

Good automation includes:

``` text
validation
idempotency
least privilege
approval
bounded scope
health gates
audit evidence
recovery
```

------------------------------------------------------------------------

# Part 1 --- Automation Candidates

## 3. Good Candidates

Examples:

``` text
inventory collection
health checks
database provisioning
configuration validation
backup verification
monitoring registration
certificate-expiry checks
capacity reporting
drift detection
```

------------------------------------------------------------------------

# Part 2 --- High-Risk Automation

## 4. Extra Controls

Examples:

``` text
database deletion
large-scale configuration change
upgrade
failover
restore
credential rotation
Active-Active topology change
```

These require stronger approval and validation.

------------------------------------------------------------------------

# Part 3 --- Do Not Automate Ambiguity

## 5. Principle

If an operator must make a complex judgment from incomplete evidence, do
not hide that decision inside an unconditional script.

Automation can collect evidence and stop for approval.

------------------------------------------------------------------------

# Part 4 --- API Discovery

## 6. Version Matters

Identify the platform before selecting an interface.

| Interface | Scope | Evidence to verify |
| --- | --- | --- |
| Redis Software REST API | Cluster and database administration | Installed release, endpoint, management identity, versioned path and response contract |
| rladmin | Redis Software cluster administration | Authorized execution host, CLI version and command status |
| Redis client or redis-cli | Application data and permitted commands | Database endpoint, TLS, data identity and ACL |
| Redis Enterprise for Kubernetes | Operator-managed resources | Kubernetes context, namespace, custom resource and controller status |
| Terraform | Resources supported by the selected provider | Provider source, version, product coverage and state ownership |

Redis Cloud and self-managed Redis Software have different administrative interfaces. Verify provider coverage before adopting a Cloud example for a self-managed cluster.

------------------------------------------------------------------------

# Part 5 --- API Base

## 7. Pattern

For the Redis Software management API, the documented default is HTTPS on port 9443. The quick start uses HTTP Basic authentication with a cluster username (email) and password. Check the authentication method and certificate for your deployment. Basic credentials require verified TLS.

The following request reads selected fields of database UID 43 in a synthetic lab. The HTTP client supplies the authorization header at runtime.

```http
GET /v1/bdbs/43?fields=uid,name,memory_size,replication HTTP/1.1
Host: redis-lab.example.org:9443
Accept: application/json
```

This operation requires database information access. Confirm the narrowest suitable management role. A database-only role with management access set to None is for application traffic. Keep it separate from the inventory identity.

------------------------------------------------------------------------

# Part 6 --- Do Not Hard-Code Credentials

## 8. Avoid

Keep passwords and authorization headers out of shell arguments, repository files, test fixtures, job logs and tickets. Base64 encoding in a Basic header is reversible. Treat the entire header as a secret. Prefer an approved short-lived identity where supported.

------------------------------------------------------------------------

# Part 7 --- Environment Variables

## 9. Better Lab Pattern

Use environment variables for nonsecret routing metadata such as the approved lab name and CA bundle path. For interactive exercises prompt without echo in a protected terminal. For unattended jobs use the platform's secret delivery system and a dedicated identity. Never grant untrusted pull request code access to production credentials.

------------------------------------------------------------------------

# Part 8 --- TLS Validation

## 10. Never Normalize Insecure TLS

Require chain and hostname validation against the management certificate. The database proxy may serve a different certificate. Check each endpoint separately. Reject unexpected redirects and verify the approved host before sending credentials. Never bypass certificate verification to make a job pass.

------------------------------------------------------------------------

# Part 9 --- API Error Handling

## 11. Check More Than HTTP 200

The single-database GET in section 7 expects HTTP 200 and a JSON object. Check the UID, exact name and field types before computing a diff. A 404 on this read means the requested UID was not found. It cannot authorize creation. A permission failure, an incomplete inventory or a failed collection is also insufficient evidence that a resource is absent.

An accepted update may still be running. Use the endpoint's documented action identifier and terminal state, then reread the resource and check application health.

------------------------------------------------------------------------

# Part 10 --- Timeouts

## 12. Bound Calls

Set finite connection and read timeouts. A per-socket timeout limits individual blocking operations. DNS, repeated reads and retries can extend elapsed time. Enforce a separate wall-clock job deadline with the workflow runner and cap the response size. A client deadline does not cancel server-side work.

------------------------------------------------------------------------

# Part 11 --- Retries

## 13. Safe Retries

For an idempotent inventory GET, an optional retry policy can allow at most three total attempts within a shared deadline. Retry only explicitly transient failures. Honor Retry-After where supplied if it fits the remaining budget. Use jitter and stop on authorization, certificate or contract errors. Section 87 deliberately performs one request.

A timed-out create or update may already have committed. Record UNKNOWN, check the action and target state, and reconcile before another submission. A correlation ID helps trace work but does not guarantee deduplication.

------------------------------------------------------------------------

# Part 12 --- Idempotency

## 14. Definition

An idempotent workflow converges toward desired state.

Conceptually:

``` text
read current state
compare desired state
change only differences
verify
```

------------------------------------------------------------------------

# Part 13 --- Create-or-Update

## 15. Pattern

1. Verify the environment, cluster identity and intended owner against a protected inventory. Acquire the appropriate workflow lock.
2. For an existing resource, read by UID and require its expected name. Hold on any mismatch or failed read.
3. For an explicitly approved new resource, confirm the intended name is available in a complete authorized inventory. Resolve duplicates and ambiguous previous submissions before proceeding.
4. Compare only fields owned by this workflow. Produce a no-op for equal state and a proposed diff otherwise. Treat reductions in resilience or capacity as higher risk.
5. Immediately before an approved mutation, reread the object and invalidate the plan if the baseline changed. Verify the result and release the lock safely.

------------------------------------------------------------------------

# Part 14 --- Stable Identity

## 16. Prefer IDs

A Redis Software database UID identifies a database within one cluster. Record the environment, verified cluster identity, database UID and expected name together. The same UID can occur on another cluster. A name can change or be reused. Block unexpected identity changes and require an explicit inventory reconciliation.

------------------------------------------------------------------------

# Part 15 --- Desired State

## 17. Example

The following YAML belongs to the tutorial's local policy. It is not a Redis API request body.

```yaml
environment: lab
cluster_host: redis-lab.example.org
database:
  uid: 43
  name: chapter43-lab
  memory_size: 2147483648
  replication: true
owner: application-team
```

The BDB object represents memory_size in bytes. Here 2 GiB equals 2,147,483,648 bytes. The API defines zero as unlimited, which the bounded lab policy rejects. Redis Software counts both primary and replica allocations in the database limit. Use Chapter 41 to assess placement and failure headroom.

------------------------------------------------------------------------

# Part 16 --- Validation Before Apply

## 18. Check

``` text
required fields
allowed ranges
naming policy
capacity
security policy
environment
change authorization
```

------------------------------------------------------------------------

# Part 17 --- Plan

## 19. Human-Readable Diff

Example plan for the lab. The current limit is 1,073,741,824 bytes and the requested limit is 2,147,483,648 bytes. Replication remains enabled. The proposed increase is 1 GiB. Mark it REVIEW_INCREASE until capacity, cost and ownership checks pass. If the current limit is already 2 GiB, the result is NO_CHANGE. A larger current limit or disabled replication produces HOLD under this deliberately narrow policy.

------------------------------------------------------------------------

# Part 18 --- Approval

## 20. Production

High-risk changes should require an approved workflow.

Examples:

``` text
pull request
change ticket
deployment approval
manual gate
```

------------------------------------------------------------------------

# Part 19 --- Apply

## 21. Small Scope

Prefer one logical change per execution.

Avoid combining:

``` text
database resize
ACL change
certificate rotation
backup change
```

unless the change requires it.

------------------------------------------------------------------------

# Part 20 --- Verify

## 22. Mandatory

Verify the action completed successfully, the expected resource still has the same identity, the managed fields match and the required replicas and endpoints are healthy. Check latency and errors with representative traffic. A successful GET of configuration alone cannot establish application readiness. Record any unverified outcome separately.

------------------------------------------------------------------------

# Part 21 --- Audit

## 23. Record

``` text
who/identity
what
when
environment
desired state
previous state
result
change reference
```

Never log secrets.

------------------------------------------------------------------------

# Part 22 --- CLI Automation

## 24. Use Cases

For an authorized self-managed Redis Software operator, these inspection commands identify nodes, shards and detailed status.

```text
rladmin status nodes
rladmin status shards
rladmin status extra all
```

Check node identity, shard placement and health in the intended cluster. Treat output as restricted. Use versioned JSON fields from the REST API for automated comparisons instead of relying on column offsets or color. A successful CLI invocation may still report an unhealthy component.

------------------------------------------------------------------------

# Part 23 --- Exit Codes

## 25. Required

Check both the process exit status and the operation result. Bash strict mode can help, but some tools reserve a nonzero code for a valid result. For instance, Terraform plan with detailed exit codes uses 2 for a successful plan containing changes. Handle that branch explicitly before deciding whether a review can proceed.

------------------------------------------------------------------------

# Part 24 --- Parse Structured Output

## 26. Prefer

``` text
JSON
machine-readable fields
stable schemas
```

over scraping human-formatted tables.

------------------------------------------------------------------------

# Part 25 --- Database Provisioning

## 27. Workflow

``` text
validate request
check capacity
check name
check existing object
create
wait for healthy state
configure monitoring
run smoke test
record ID/evidence
```

------------------------------------------------------------------------

# Part 26 --- Database Deletion

## 28. High Risk

Before deletion verify:

``` text
correct environment
correct database ID
owner approval
dependency check
backup/retention policy
explicit confirmation
```

------------------------------------------------------------------------

# Part 27 --- Two-Key Delete Guard

## 29. Example

Require a protected environment and cluster match, the recorded database UID and expected name, current owner approval, dependency clearance, retention review and a valid recovery decision. Recheck under the lock immediately before execution. A mismatch or an expired approval blocks the action. Matching two fields is only an identity check. It cannot confer authority to delete.

------------------------------------------------------------------------

# Part 28 --- Environment Guard

## 30. Prevent Cross-Environment Mistakes

Example policy:

``` text
production job may target only production allowlist
staging job may target only staging allowlist
```

------------------------------------------------------------------------

# Part 29 --- RBAC Automation

## 31. Principle

Automate least privilege, not broad administrative access.

Model:

``` text
identity
role
scope
expiry where applicable
owner
```

------------------------------------------------------------------------

# Part 30 --- Access Review

## 32. Drift

Regularly compare:

``` text
approved identities
actual identities
approved roles
actual roles
```

------------------------------------------------------------------------

# Part 31 --- Secret Rotation

## 33. Workflow

A safe rotation often requires:

``` text
create/new secret
distribute
validate clients
switch
revoke old
verify
```

Exact sequence depends on authentication model.

------------------------------------------------------------------------

# Part 32 --- Certificate Automation

## 34. Monitor

Automate:

``` text
expiry inventory
warning thresholds
renewal workflow
deployment validation
```

Do not rotate certificates without client trust validation.

------------------------------------------------------------------------

# Part 33 --- Backup Automation

## 35. More Than Triggering

Check completion and error status in the correct API version. Match all expected shard artifacts to one backup run and verify object versions, retrieval permissions, integrity, retention and remote availability. Calculate age from the oldest required usable capture. Alert separately for missing evidence. Test a restore in isolation using Chapter 36.

------------------------------------------------------------------------

# Part 34 --- Restore Validation Automation

## 36. Stronger Control

Periodically:

``` text
select backup
restore into isolation
validate data
run smoke tests
record RTO
clean up
```

where organizational policy allows.

------------------------------------------------------------------------

# Part 35 --- Monitoring Automation

## 37. Provision With Database

When a database is created, automation can also create:

``` text
dashboard registration
alerts
ownership metadata
capacity tracking
backup monitoring
```

------------------------------------------------------------------------

# Part 36 --- Alert Validation

## 38. Test

A provisioned alert is not complete until delivery is validated.

------------------------------------------------------------------------

# Part 37 --- Inventory Automation

## 39. Collect

Periodically record:

``` text
cluster
nodes
databases
memory limits
replication
persistence
backup
owners
versions
```

------------------------------------------------------------------------

# Part 38 --- Drift Detection

## 40. Definition

Drift is:

``` text
actual state != approved desired state
```

------------------------------------------------------------------------

# Part 39 --- Drift Categories

## 41. Examples

``` text
memory changed
replication changed
persistence changed
ACL changed
backup changed
alert removed
owner missing
```

------------------------------------------------------------------------

# Part 40 --- Do Not Auto-Remediate Everything

## 42. Risk

Some drift may be an emergency manual change.

A safer workflow:

``` text
detect
classify
notify
approve
remediate
```

------------------------------------------------------------------------

# Part 41 --- Terraform / IaC

## 43. Principle

Start by identifying the supported provider for your platform and release. Confirm the resource schema, import identifiers, lifecycle behavior and fields the provider manages. Keep exactly one authoritative writer for each setting. For example, when the Kubernetes operator owns a database, manage its reviewed custom resource through the chosen deployment path. Direct API writes to the same fields can be reverted by reconciliation.

------------------------------------------------------------------------

# Part 42 --- Terraform State

## 44. Sensitive

Both state and saved plans can contain plaintext sensitive values. Marking an output sensitive can suppress routine display while leaving its value in stored artifacts. Use an encrypted backend with restricted access, audit logs, supported locking and retention controls. Protect saved plans, JSON exports and crash logs to the same standard. Never publish a full plan as a public build artifact.

------------------------------------------------------------------------

# Part 43 --- Plan Before Apply

## 45. Production Pattern

In an initialized, isolated Terraform workspace with approved dependencies and a unique protected artifact directory, run these checks. The plan can contact real providers and read state. Confirm workspace, backend and credentials first.

```bash
set -euo pipefail
umask 077
terraform fmt -check -recursive
terraform validate
status=0
terraform plan -input=false -detailed-exitcode -out=review.tfplan || status=$?
case "$status" in
  0) printf '%s\n' 'No changes' ;;
  2) printf '%s\n' 'Changes require review' ;;
  *) exit "$status" ;;
esac
```

End the planning job here. Neither successful branch authorizes an apply. Protect the artifact, bind approval to that exact file and commit, and discard it if target state, configuration or dependencies change. The approved execution job must consume the reviewed plan. Terraform treats a saved plan supplied to apply as approval, so enforce the gate before invoking it.

------------------------------------------------------------------------

# Part 44 --- Destructive Plan

## 46. Block

Inspect both replacement orders in the structured plan. An actions list containing delete followed by create destroys the old resource first. Create followed by delete also includes destruction. Hold unrecognized actions, unreviewed state removal and unknown critical attributes. A nominal update can still disable replication or reduce memory. Compare the before and after values separately.

------------------------------------------------------------------------

# Part 45 --- Lifecycle Controls

## 47. Use Carefully

Terraform's prevent_destroy can reject destructive changes while the lifecycle rule remains in configuration. Removing the resource block can also remove this protection. Require an independent policy gate for deletion and replacement. A lifecycle flag cannot replace recovery evidence.

------------------------------------------------------------------------

# Part 46 --- Imports

## 48. Existing Resources

When adopting existing Redis resources into IaC:

``` text
inventory
backup
import
plan
review drift
```

Do not immediately apply an unreviewed plan.

------------------------------------------------------------------------

# Part 47 --- State Drift

## 49. Causes

``` text
manual change
failed apply
provider change
out-of-band emergency fix
```

Reconcile intentionally.

------------------------------------------------------------------------

# Part 48 --- CI/CD Pipeline

## 50. Suggested Flow

``` text
lint
  |
validate
  |
security/policy checks
  |
plan
  |
human review
  |
approval
  |
apply
  |
health validation
  |
evidence
```

------------------------------------------------------------------------

# Part 49 --- Policy Gates

## 51. Examples

Block:

``` text
production database deletion
replication removal
backup disablement
memory reduction below safe threshold
public exposure
unapproved admin role
```

------------------------------------------------------------------------

# Part 50 --- Capacity Gate

## 52. Before Provisioning

Validate requested capacity against:

``` text
available memory
CPU headroom
shard placement
failure headroom
quota
```

------------------------------------------------------------------------

# Part 51 --- Naming Policy

## 53. Example

A database naming standard might encode:

``` text
application
environment
purpose
```

Keep names human-readable.

------------------------------------------------------------------------

# Part 52 --- Metadata

## 54. Track

Where supported or in external inventory:

``` text
owner
service
environment
cost center
criticality
data classification
```

------------------------------------------------------------------------

# Part 53 --- Kubernetes Automation

## 55. GitOps

A RedisEnterpriseDatabase (REDB) custom resource expresses database intent. Its controller validates the specification, applies defaults and reconciles the database. Deleting the REDB can delete the underlying database and services. Treat removal from Git with automatic pruning enabled as a potentially destructive change.

Review the cluster context, namespace, owner, operator version and resource schema. Validate the controller's observed status, service connectivity and database health after reconciliation. An accepted manifest alone does not show that provisioning completed.

------------------------------------------------------------------------

# Part 54 --- Operator Compatibility

## 56. Gate

Before changing manifests:

``` text
Kubernetes version
operator version
Redis Enterprise version
CRD schema
```

must be compatible.

------------------------------------------------------------------------

# Part 55 --- Kubernetes Secrets

## 57. Avoid Plaintext Git

Use approved secret-management integration.

Do not commit production credentials into manifests.

------------------------------------------------------------------------

# Part 56 --- Admission Policy

## 58. Guardrails

Policy engines can reject configurations that violate:

``` text
resource requirements
security
storage
network
labels
```

------------------------------------------------------------------------

# Part 57 --- GitOps Drift

## 59. Understand Controller Behavior

If emergency work conflicts with a controller, identify which system owns the field. Follow the supported procedure to pause the relevant reconciliation only when necessary. Record the reason, time limit and owner. Reconcile the approved source, resume the controller and prove that subsequent cycles are stable.

------------------------------------------------------------------------

# Part 58 --- Reconciliation Loop

## 60. Principle

Automation should converge carefully:

``` text
observe
compare
act
verify
sleep
repeat
```

Avoid tight failure loops.

------------------------------------------------------------------------

# Part 59 --- Rate Limits

## 61. API Protection

Respect documented API limits and platform capacity.

Do not poll aggressively.

------------------------------------------------------------------------

# Part 60 --- Async Operations

## 62. Wait Correctly

For a Redis Software database update that returns an action_uid, inspect `GET /v1/actions/{uid}` as documented. The v1 action states include pending, active, completed and failed. The v1 action view excludes import, export and backup operations. For those, use the supported v2 actions interface, including `GET /v2/actions/{uid}` where available. The documented v2 states include queued, running, completed and failed.

Persist the identifier before polling. Cap attempts and elapsed time, use intervals with jitter and check the response schema for the selected version. Treat failed as terminal. For missing identifiers, unknown states, disappearing records or elapsed deadlines, hold further changes and reconcile. Even after completed, reread configuration and check downstream health.

------------------------------------------------------------------------

# Part 61 --- Partial Failure

## 63. Example

If the database exists and monitoring registration fails, record PARTIAL with the database UID, verified configuration, failed integration and owner. Return a non-success pipeline result. On resumption, confirm the existing database still matches and retry only the missing registration. Record SUCCESS only after the end-to-end checks pass.

------------------------------------------------------------------------

# Part 62 --- Compensation

## 64. Caution

Do not automatically delete a successfully created production database
because a later dashboard step failed.

Compensating actions must be risk-aware.

------------------------------------------------------------------------

# Part 63 --- Checkpoints

## 65. Long Workflows

Persist:

``` text
completed step
object IDs
task IDs
validation state
```

so recovery does not repeat unsafe operations.

------------------------------------------------------------------------

# Part 64 --- Locking

## 66. Prevent Concurrent Changes

Use a lock scoped to environment, cluster and database UID, or the reserved name before creation. Require all participating automation to respect that lock. Terraform backend locking protects the relevant state where supported. It does not serialize unrelated workflows or direct administrative writes. If lease ownership is lost, stop new mutations and reconcile in-flight work before resuming.

------------------------------------------------------------------------

# Part 65 --- Change Queue

## 67. Serialize Where Needed

For sensitive resources:

``` text
one mutation workflow at a time
```

may be safer than parallel changes.

------------------------------------------------------------------------

# Part 66 --- Dry Run

## 68. Useful

Support:

``` text
validate only
plan only
read-only audit
```

modes.

------------------------------------------------------------------------

# Part 67 --- Production Allowlist

## 69. Safety

Production automation can require explicit:

``` text
cluster ID
environment
database ID
```

allowlisting.

------------------------------------------------------------------------

# Part 68 --- Break Glass

## 70. Emergency

Define a controlled manual path when automation is unavailable.

Break-glass access must be:

``` text
limited
audited
time-bound where possible
reviewed afterward
```

------------------------------------------------------------------------

# Part 69 --- API Credential Scope

## 71. Least Privilege

A read-only inventory job should not use a credential capable of
deleting databases.

------------------------------------------------------------------------

# Part 70 --- Credential Rotation

## 72. Automation Identity

Rotate automation credentials without creating an outage.

Test new identity before revoking old access.

------------------------------------------------------------------------

# Part 71 --- Logging Secrets

## 73. Redact

Never log:

``` text
password
token
private key
authorization header
full connection URI containing secret
```

------------------------------------------------------------------------

# Part 72 --- CI Secret Masking

## 74. Verify

Do not assume masking is perfect.

Avoid echoing secrets at all.

------------------------------------------------------------------------

# Part 73 --- Dependency Pinning

## 75. Automation Runtime

Pin/test:

``` text
provider version
client library
CLI version
container image
Python packages
```

Upgrade automation dependencies deliberately.

------------------------------------------------------------------------

# Part 74 --- API Schema Change

## 76. Regression

A product upgrade can change automation assumptions.

Test automation against target Redis Enterprise versions before
upgrading production.

------------------------------------------------------------------------

# Part 75 --- Test Pyramid

## 77. Layers

``` text
unit tests
schema tests
mock/API tests
nonproduction integration
failure tests
production smoke validation
```

------------------------------------------------------------------------

# Part 76 --- Contract Tests

## 78. Validate

Confirm expected API response fields/types for supported versions.

Fail clearly when schema is unexpected.

------------------------------------------------------------------------

# Part 77 --- Smoke Tests

## 79. After Provisioning

Use an isolated, uniquely named temporary marker on a disposable standard database with a short expiration. Require a confirmed conditional write, exact value and positive bounded TTL. Let the key expire so the identity requires no deletion permission. A data-plane smoke test cannot verify backup readiness, redundancy or management permissions.

------------------------------------------------------------------------

# Part 78 --- Health Gates

## 80. Before Next Mutation

Check:

``` text
database healthy
replication healthy
resource headroom
application SLO
```

------------------------------------------------------------------------

# Part 79 --- Observability

## 81. Automation Metrics

Track:

``` text
runs
success
failure
partial
duration
retries
API errors
drift findings
```

------------------------------------------------------------------------

# Part 80 --- Automation SLO

## 82. Example

For a provisioning service:

``` text
successful requests / valid requests
```

with latency and failure objectives appropriate to the platform.

------------------------------------------------------------------------

# Part 81 --- Alerting

## 83. Alert On

``` text
repeated failures
stuck task
backup verification failure
unexpected drift
credential expiry
certificate expiry
```

------------------------------------------------------------------------

# Part 82 --- Hands-On Lab

## 84. Safety

Begin with synthetic fixtures. For the optional live exercises, use an approved, isolated standard Redis Software database. Independently confirm the management FQDN, cluster identity, database UID and data endpoint. Keep the inventory and smoke-test credentials separate. Use a restricted terminal without shell tracing or HTTP debugging. Stop on unexpected identity, incomplete telemetry or an uncertain mutation.

------------------------------------------------------------------------

# Part 83 --- Lab Configuration

## 85. Environment

Use reviewed, nonsecret values for the lab. The FQDN and UID in section 87 are examples and must match the independently verified inventory. Keep that configuration outside untrusted job inputs.

```bash
export REDIS_ENTERPRISE_ENV=lab
export REDIS_ENTERPRISE_USER=inventory@example.org
export REDIS_ENTERPRISE_CA=/etc/redis-lab/management-ca.pem
```

Supply the management password through the interactive prompt only. The smoke test in section 98 uses a separate database identity and trust configuration.

------------------------------------------------------------------------

# Part 84 --- Read-Only API Lab

## 86. Goal

Read only the database in section 7. For offline work, the following synthetic response models a 1 GiB database with replication enabled.

```json
{"uid":43,"name":"chapter43-lab","memory_size":1073741824,"replication":true}
```

Verify that the exact release supports the requested projection. Compare only the four requested fields. The exercise deliberately stops on unexpected fields. Never persist an unfiltered database object in a public log.

------------------------------------------------------------------------

# Part 85 --- Python API Skeleton

## 87. Pattern

Save this Python 3 example as `inventory43.py`. It uses the standard library and performs one GET with certificate and hostname verification. It accepts no redirects and prints no response bodies. The code checks the approved host through TLS and asks for a human target confirmation. It does not independently discover the environment or cluster identity. Verify both through trusted inventory before connecting.

```python
import base64
import getpass
import http.client
import json
import os
import ssl
import sys
import warnings

# Replace these synthetic values together in a reviewed lab configuration.
HOST = "redis-lab.example.org"
UID = 43
NAME = "chapter43-lab"
TARGET_BYTES = 2 * 1024**3
FIELDS = "uid,name,memory_size,replication"


def plan(obj):
    if type(obj) is not dict or set(obj) != set(FIELDS.split(",")):
        raise ValueError("schema")
    if type(obj["uid"]) is not int or obj["uid"] != UID or obj["name"] != NAME:
        raise ValueError("identity")
    size = obj["memory_size"]
    if type(size) is not int or size <= 0 or type(obj["replication"]) is not bool:
        raise ValueError("unsupported policy or type")
    if not obj["replication"] or size > TARGET_BYTES:
        return "HOLD"
    return "NO_CHANGE" if size == TARGET_BYTES else "REVIEW_INCREASE"


def inspect(conn, user, password):
    if not user or ":" in user or not password:
        raise ValueError("credential input")
    encoded = base64.b64encode(f"{user}:{password}".encode()).decode("ascii")
    conn.request("GET", f"/v1/bdbs/{UID}?fields={FIELDS}",
                 headers={"Accept": "application/json",
                          "Authorization": "Basic " + encoded})
    response = conn.getresponse()
    if response.status != 200:
        raise ValueError("HTTP status")
    if response.headers.get_content_type() != "application/json":
        raise ValueError("content type")
    body = response.read(65537)
    if len(body) > 65536:
        raise ValueError("oversized response")
    return plan(json.loads(body))


def main():
    if os.environ.get("REDIS_ENTERPRISE_ENV") != "lab":
        raise ValueError("environment")
    if not sys.stdin.isatty() or not sys.stderr.isatty():
        raise ValueError("interactive terminal required")
    expected = f"lab {HOST}:9443 {UID} {NAME}"
    if input(f"Confirm approved target by typing {expected}: ") != expected:
        raise ValueError("target")
    context = ssl.create_default_context(cafile=os.environ["REDIS_ENTERPRISE_CA"])
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        password = getpass.getpass("Lab management password: ")
    conn = http.client.HTTPSConnection(HOST, 9443, context=context, timeout=5)
    try:
        return inspect(conn, os.environ["REDIS_ENTERPRISE_USER"], password)
    finally:
        conn.close()


if __name__ == "__main__":
    try:
        result = main()
    except Exception:
        sys.exit("STOP: inventory check failed")
    print("DRY RUN", result)
    sys.exit(0 if result == "NO_CHANGE" else 2)
```

The five-second socket timeout is separate from the outer job deadline. The 64 KiB cap applies to the projected response. Exit 0 means the narrow policy matched, 2 means review or hold, and 1 means the check failed. Do not map a nonzero result to an automatic apply. For production, retain only sanitized diagnostics such as the failure phase, HTTP status and approved correlation ID.

------------------------------------------------------------------------

# Part 86 --- Idempotency Lab

## 88. Desired State

Run this offline beside `inventory43.py`. It simulates a new observation after an approved resize by changing an in-memory fixture. No network request or configuration change occurs.

```python
from inventory43 import plan, TARGET_BYTES

current = dict(uid=43, name="chapter43-lab",
               memory_size=1024**3, replication=True)
print(plan(current))
after = dict(current, memory_size=TARGET_BYTES)
print(plan(after))
print(plan(after))
```

Expect REVIEW_INCREASE followed by NO_CHANGE twice. Repeating the comparison demonstrates stable planning for an unchanged observation. Production idempotency also requires concurrency controls and recovery from an uncertain submission.

------------------------------------------------------------------------

# Part 87 --- Dry-Run Lab

## 89. Output

For the section 86 fixture, the live wrapper would print `DRY RUN REVIEW_INCREASE` and exit 2. Compare the numeric limits in the protected review record. No management change is submitted. Do not mark the requested size as applied until an authorized workflow has independently verified it.

------------------------------------------------------------------------

# Part 88 --- Wrong-Environment Guard

## 90. Inject

In an offline unit test, set REDIS_ENTERPRISE_ENV to production and replace the connection constructor with a test double. Require main to stop before opening a connection. Separately change the UID and the name in the fixture. Each mismatch must raise a validation error. A caller-controlled environment label alone is insufficient protection.

------------------------------------------------------------------------

# Part 89 --- Delete Guard Lab

## 91. Require

Use a simulated deletion request with one mismatched identity field, then a matching request with an expired approval. Both must stop before the mutation adapter. Confirm its call count remains zero. The read-only inventory script has no deletion path. Test any real deletion controller separately in isolation.

------------------------------------------------------------------------

# Part 90 --- Secret Redaction Lab

## 92. Verify

Run automation with a fake secret.

Confirm the secret does not appear in:

``` text
stdout
stderr
CI artifact
debug log
exception
```

------------------------------------------------------------------------

# Part 91 --- Retry Lab

## 93. Temporary Failure

Use a mock transport to simulate a timeout, temporary server failure and exhausted budget. The section 87 inventory reader should issue only one request. If implementing the optional retry wrapper in section 13, test attempt count, shared deadline, jitter and terminal failures separately. Model a timed-out mutation as UNKNOWN and verify no duplicate submission.

------------------------------------------------------------------------

# Part 92 --- Partial Failure Lab

## 94. Scenario

Simulate:

``` text
resource creation = success
monitoring registration = failure
```

Expected result:

``` text
PARTIAL
resource retained
follow-up action identified
```

------------------------------------------------------------------------

# Part 93 --- Drift Lab

## 95. Scenario

Change only memory_size in the synthetic fixture to 3 GiB. The desired 2 GiB would reduce capacity, so the policy returns HOLD. Reset memory to 2 GiB and change replication to false. HOLD is still required. Investigate the source of drift and the current workload before proposing remediation.

------------------------------------------------------------------------

# Part 94 --- CI Gate Lab

## 96. Policy

Use this deliberately restrictive offline classifier on small synthetic Terraform JSON fragments. It supports only format version 1.0 and managed resources. Both replacement orders, deletes, unexpected actions and missing change lists are blocked.

```python
def classify(document):
    if type(document) is not dict:
        return "BLOCK"
    if document.get("format_version") != "1.0":
        return "BLOCK"
    changes = document.get("resource_changes")
    if type(changes) is not list or not changes:
        return "BLOCK"
    for item in changes:
        if type(item) is not dict or item.get("mode") != "managed":
            return "BLOCK"
        change = item.get("change")
        if type(change) is not dict:
            return "BLOCK"
        if change.get("actions") not in (["no-op"], ["create"], ["update"]):
            return "BLOCK"
    return "REVIEW"
```

For a test input, use `{"format_version":"1.0","resource_changes":[{"mode":"managed","change":{"actions":["create","delete"]}}]}`. Expect BLOCK. Reverse the action order and expect BLOCK again. A single update returns REVIEW. Neither result grants permission to apply.

This teaching function screens action lists only. It cannot validate resource identity, sensitive values, provider-specific effects, unknown values, deferred changes or approval. A real gate must also verify the exact artifact, full schema, intended scope and before/after policy. Reject partial or failed plans.

------------------------------------------------------------------------

# Part 95 --- Backup Verification Lab

## 97. Validate

Compare the recorded backup run and verified capture age with the RPO. Reconcile the expected shard inventory and protected object versions. Simulate a missing file or failed retrieval and require the workflow to stop before claiming recoverability. Keep storage credentials and signed URLs out of evidence.

------------------------------------------------------------------------

# Part 96 --- Smoke Validation Lab

## 98. Python

Use the [Chapter 11 helper](./11-ttl-expiration-cache-freshness-engineering.md) as `ttl_connection.py` with the documented redis-py environment. Set REDIS_HOST, REDIS_PORT, REDIS_CA and REDIS_USER for the verified **data** endpoint. Permit PING and scope GET, SET and TTL to the disposable prefix. This test writes one expiring marker and does not grant or require UNLINK.

```python
from secrets import token_hex


def smoke(client):
    key = "tutorial:chapter43:smoke:" + token_hex(16)
    marker = token_hex(16).encode()
    if client.set(key, marker, nx=True, ex=120) is not True:
        raise RuntimeError("unconfirmed marker")
    if client.get(key) != marker:
        raise RuntimeError("marker mismatch")
    ttl = client.ttl(key)
    if type(ttl) is not int or not 0 < ttl <= 120:
        raise RuntimeError("unexpected expiry")


if __name__ == "__main__":
    from ttl_connection import connect_approved
    client = connect_approved("DISPOSABLE CH43 SMOKE LAB")
    try:
        smoke(client)
    finally:
        client.close()
    print("Marker and expiry verified")
```

The checks remain active when Python runs with optimization. A timeout can leave a marker until expiry. Stop and reconcile the trial without replaying the timed-out command. Confirm expiry separately if cleanup evidence is required.

------------------------------------------------------------------------

# Part 97 --- Failure Injection

## 99. Failure 1 --- Expired Credential

Verify authentication failure is explicit and no mutation occurs.

## 100. Failure 2 --- TLS Validation Failure

Verify automation fails closed rather than disabling certificate
validation.

## 101. Failure 3 --- Wrong Environment

Verify environment guard blocks mutation.

## 102. Failure 4 --- API Timeout

Verify bounded timeout/retry behavior.

## 103. Failure 5 --- Unexpected Schema

Verify contract validation stops safely.

## 104. Failure 6 --- Concurrent Change

Use two simulated workers with the same resource identity and an exclusive lock. Confirm only one reaches the mutation adapter. Expire its lease while a request is outstanding. Require reconciliation of the request before a second worker can submit another change.

## 105. Failure 7 --- Partial Workflow

Fail a downstream monitoring step and verify PARTIAL status.

## 106. Failure 8 --- Destructive Plan

Verify policy gate blocks unexpected deletion/replacement.

## 107. Failure 9 --- Drift

Inject manual change and verify detection.

## 108. Failure 10 --- Verification Failure

Make the post-change smoke test fail and verify the workflow is not
reported as successful.

------------------------------------------------------------------------

# Part 98 --- Troubleshooting

## 109. Authentication Failure

Check:

``` text
identity
secret/token
expiry
role
scope
authentication method
```

Do not print the credential.

------------------------------------------------------------------------

## 110. TLS Failure

Check:

``` text
hostname
certificate expiry
CA chain
client trust
system time
```

Do not solve by permanently disabling TLS validation.

------------------------------------------------------------------------

## 111. HTTP 4xx

Distinguish malformed requests, authentication failures, authorization denials and missing objects. Check endpoint version, target identity and the documented response contract. For a rate-limited read, respect the server's retry guidance within the remaining budget. Avoid repeating an unchanged request after a permissions or validation failure.

------------------------------------------------------------------------

## 112. HTTP 5xx

Check:

``` text
Redis Enterprise service health
request correlation
logs
resource pressure
temporary condition
```

Retry only if the operation is safe to retry.

------------------------------------------------------------------------

## 113. Automation Hangs

Check:

``` text
missing timeout
async task
poll loop
lock
network
API dependency
```

------------------------------------------------------------------------

## 114. Duplicate Resource

The workflow may not be idempotent or may be using the wrong stable
identity.

------------------------------------------------------------------------

## 115. Terraform Wants Replacement

Stop and review:

``` text
provider schema
immutable property
state drift
import/state
configuration change
```

Do not blindly approve production replacement.

------------------------------------------------------------------------

## 116. Drift Keeps Returning

Check:

``` text
manual operator
another controller
GitOps reconciliation
automation race
incorrect desired state
```

------------------------------------------------------------------------

## 117. CI Says Success but Resource Is Unhealthy

Inspect the pipeline's definition of success. A process can exit successfully before asynchronous work completes, a check can target the wrong resource, or the database can degrade after a valid check. Correlate the action ID, configuration reread, health evidence and observation time before deciding whether the pipeline or service failed.

------------------------------------------------------------------------

# Part 99 --- Production Runbooks

## 118. Runbook --- Automation Authentication Failure

``` text
1. Confirm affected automation identity.
2. Confirm environment/endpoint.
3. Check credential expiry.
4. Check role/scope.
5. Check secret-manager retrieval.
6. Check TLS separately.
7. Rotate/fix credential using approved process.
8. Test read-only call.
9. Resume workflow safely.
10. Record cause and prevention.
```

------------------------------------------------------------------------

## 119. Runbook --- Failed IaC Apply

``` text
1. Stop additional applies.
2. Preserve plan/logs.
3. Determine actual resource state.
4. Determine state-file state.
5. Check partial mutations.
6. Run read-only health checks.
7. Reconcile/import/repair using supported procedure.
8. Generate a new plan.
9. Review before apply.
10. Verify health and drift.
```

------------------------------------------------------------------------

## 120. Runbook --- Unexpected Destructive Plan

``` text
1. Do not apply.
2. Identify resources marked destroy/replace.
3. Check configuration change.
4. Check provider version.
5. Check state/import.
6. Check immutable properties.
7. Reconcile desired state.
8. Generate new plan.
9. Obtain review/approval.
10. Apply only when destruction is explicitly intended.
```

------------------------------------------------------------------------

## 121. Runbook --- Drift Detected

``` text
1. Identify resource/property.
2. Confirm actual state.
3. Find change owner/source.
4. Determine emergency/manual context.
5. Assess user/reliability impact.
6. Decide desired state.
7. Approve remediation.
8. Apply controlled correction.
9. Verify.
10. Record drift cause.
```

------------------------------------------------------------------------

## 122. Runbook --- Automation Partial Failure

``` text
1. Stop automatic continuation.
2. Identify completed steps.
3. Identify failed step.
4. Preserve object/task IDs.
5. Validate Redis health.
6. Avoid destructive compensation by default.
7. Resume from safe checkpoint.
8. Complete missing integration.
9. Run end-to-end validation.
10. Record PARTIAL-to-SUCCESS evidence.
```

------------------------------------------------------------------------

# Part 100 --- Automation Design Template

## 123. Header

``` text
Workflow:
Owner:
Environment:
Redis objects:
Trigger:
Risk:
```

## 124. Identity

``` text
Automation identity:
Role:
Scope:
Credential source:
Rotation:
```

## 125. Safety

``` text
Dry run:
Environment guard:
Allowlist:
Approval:
Locking:
Timeout:
Retry:
Destructive guard:
```

## 126. Validation

``` text
Prechecks:
Postchecks:
Application smoke:
Health gate:
Rollback/recovery:
```

------------------------------------------------------------------------

# Part 101 --- Desired-State Template

## 127. Example

Use the section 17 YAML as the example local desired-state document. Record the policy version, environment allowlist, cluster identity, assigned owner and reviewed field set separately. A comparison must distinguish absent values from explicit false or zero. Serialize only fields supported by the selected product and method.

------------------------------------------------------------------------

# Part 102 --- Drift Record

## 128. Template

| Resource | Field | Desired | Observed | Decision | Follow-up |
| --- | --- | --- | --- | --- | --- |
| Lab UID 43 | memory_size | 2 GiB | 1 GiB | REVIEW_INCREASE | Check capacity and cost |
| Lab UID 43 | memory_size | 2 GiB | 3 GiB | HOLD | Review reduction risk |
| Lab UID 43 | replication | Enabled | Disabled | HOLD | Investigate loss of protection |

These rows are independent examples. Attach the cluster identity, observation time, owner and final disposition for actual findings.

------------------------------------------------------------------------

# Part 103 --- CI/CD Checklist

## 129. Pipeline

-   [ ] Syntax/lint passed.
-   [ ] Schema validation passed.
-   [ ] Unit tests passed.
-   [ ] Contract tests passed.
-   [ ] Security scan passed.
-   [ ] Secret scan passed.
-   [ ] Environment guard passed.
-   [ ] Capacity check passed.
-   [ ] Plan generated.
-   [ ] Destructive-change policy passed.
-   [ ] Human review completed.
-   [ ] Production approval completed.
-   [ ] Apply used reviewed artifact/plan.
-   [ ] Redis health passed.
-   [ ] Application smoke passed.
-   [ ] Evidence retained.

------------------------------------------------------------------------

# Part 104 --- Production Acceptance Checklist

## 130. Automation Engineering

-   [ ] Automation ownership defined.
-   [ ] Supported APIs documented by product version.
-   [ ] API/CLI dependencies pinned/tested.
-   [ ] Automation identities use least privilege.
-   [ ] Secrets are retrieved securely.
-   [ ] TLS validation enforced.
-   [ ] Timeouts defined.
-   [ ] Retries bounded.
-   [ ] Idempotency implemented.
-   [ ] Stable resource identity used.
-   [ ] Dry-run/plan mode available.
-   [ ] Environment guards implemented.
-   [ ] Production allowlists implemented where appropriate.
-   [ ] Destructive changes protected.
-   [ ] Concurrent mutations controlled.
-   [ ] Partial failure explicitly represented.
-   [ ] Checkpoint/recovery behavior implemented.
-   [ ] Post-change verification required.
-   [ ] Application smoke tests implemented.
-   [ ] Audit evidence retained.
-   [ ] Sensitive values redacted.
-   [ ] Database lifecycle automation tested.
-   [ ] RBAC automation reviewed.
-   [ ] Backup verification automated.
-   [ ] Monitoring registration automated where useful.
-   [ ] Drift detection implemented.
-   [ ] IaC state protected.
-   [ ] Destructive IaC plans blocked/reviewed.
-   [ ] Kubernetes/GitOps compatibility validated where applicable.
-   [ ] Automation metrics/alerts available.
-   [ ] Five production runbooks validated.
-   [ ] Ten failure scenarios tested.

------------------------------------------------------------------------

# Knowledge Validation

## 131. Questions

1.  What is the purpose of production automation?
2.  Why can bad automation increase risk?
3.  Which operations need stronger controls?
4.  Why must APIs be validated against the deployed version?
5.  Why should credentials never be embedded in Git or commands?
6.  Why is disabling TLS validation unsafe?
7.  Why do API calls need bounded timeouts?
8.  What makes a workflow idempotent?
9.  Why should current state be read before mutation?
10. What is a human-readable plan?
11. Why should production changes have approval gates?
12. Why is post-change verification mandatory?
13. Why should structured output be parsed instead of tables?
14. What guards should protect database deletion?
15. Why should RBAC automation use least privilege?
16. What should backup automation verify beyond job start?
17. What is configuration drift?
18. Why should drift not always be auto-remediated?
19. Why is Terraform state sensitive?
20. Why should destructive IaC plans be blocked?
21. Why should existing resources be imported carefully?
22. What can cause state drift?
23. Why are Kubernetes operator/version compatibility gates important?
24. What is a partial automation failure?
25. Why can automatic compensation be dangerous?
26. Why are checkpoints useful?
27. Why must concurrent changes be controlled?
28. What should automation observability measure?
29. Why should product upgrades trigger automation regression tests?
30. What must pass before Redis automation is production-ready?

------------------------------------------------------------------------

# Hands-On Acceptance Checklist

## 132. Lab Completion

Separate offline fixtures from live execution. Attach evidence to completed checks and keep unexecuted items open.

-   [ ] Configured lab environment safely.
-   [ ] Performed read-only API discovery.
-   [ ] Parsed structured response.
-   [ ] Implemented bounded timeout.
-   [ ] Implemented idempotent desired-state comparison.
-   [ ] Generated dry-run output.
-   [ ] Tested wrong-environment guard.
-   [ ] Tested destructive delete guard.
-   [ ] Verified secret redaction.
-   [ ] Tested bounded retries.
-   [ ] Tested partial failure.
-   [ ] Detected configuration drift.
-   [ ] Tested CI destructive-change gate.
-   [ ] Verified backup status/age.
-   [ ] Ran Redis smoke validation.
-   [ ] Tested expired credential.
-   [ ] Tested TLS validation failure.
-   [ ] Tested API timeout.
-   [ ] Tested unexpected schema.
-   [ ] Tested concurrent mutation protection.
-   [ ] Tested verification failure.
-   [ ] Reviewed five production runbooks.
-   [ ] Completed automation design template.
-   [ ] Completed desired-state template.
-   [ ] Completed drift record.
-   [ ] Completed CI/CD checklist.
-   [ ] Completed production acceptance checklist.

------------------------------------------------------------------------

# 133. Lab Cleanup

Close clients, confirm the smoke marker expires and review the disposable resource inventory. Retire only approved lab identities, temporary policies, jobs and fixtures. Preserve required state and backup artifacts under their retention rules. Removing a Terraform resource or pruning an operator-managed database can destroy data. Check the plan and ownership before cleanup. Never use a prefix-wide deletion as a substitute for inventory.

------------------------------------------------------------------------

# 134. Key Takeaways

1.  Automation should reduce operational risk, not merely reduce typing.
2.  Automate repeatable decisions; expose ambiguous decisions for
    review.
3.  Redis Enterprise API behavior must be validated against the deployed
    version.
4.  Never hard-code or log production credentials.
5.  Keep TLS verification enabled and manage trust correctly.
6.  Every network/API call needs bounded failure behavior.
7.  Idempotent workflows read current state and change only what is
    necessary.
8.  Production automation should produce a readable plan before
    mutation.
9.  High-risk changes require explicit approval.
10. Every mutation requires post-change health validation.
11. Database deletion needs strong wrong-target protection.
12. Automation identities should use least privilege.
13. Backup automation must verify successful, usable recovery points.
14. Drift detection is essential when both humans and automation can
    modify Redis.
15. Do not auto-remediate unexplained drift blindly.
16. IaC state is sensitive operational data and must be protected.
17. Unexpected destroy/replace plans should stop the pipeline.
18. Existing resources should be imported and reconciled before applying
    desired state.
19. Kubernetes/GitOps controllers can compete with emergency manual
    changes.
20. Partial workflow failure must never be reported as success.
21. Long workflows need checkpoints and safe resumption.
22. Concurrent mutations should be controlled.
23. Dry-run and plan modes are core safety features.
24. Automation itself needs metrics, alerts, tests, and runbooks.
25. Production automation is ready only when failure paths are tested as
    thoroughly as the happy path.

------------------------------------------------------------------------

# 135. References

Check these references against the installed product, API and tool versions.

- [Redis Software REST API authentication and port](https://redis.io/docs/latest/operate/rs/references/rest-api/quick-start/)
- [Database requests and field projection](https://redis.io/docs/latest/operate/rs/references/rest-api/requests/bdbs/)
- [Database object fields and units](https://redis.io/docs/latest/operate/rs/references/rest-api/objects/bdb/)
- [Asynchronous action APIs](https://redis.io/docs/latest/operate/rs/references/rest-api/requests/actions/)
- [rladmin status](https://redis.io/docs/latest/operate/rs/references/cli-utilities/rladmin/status/)
- [Redis Enterprise database controller on Kubernetes](https://redis.io/docs/latest/operate/kubernetes/re-databases/db-controller/)
- [Database-only roles](https://redis.io/docs/latest/operate/rs/security/access-control/create-db-roles/)
- [Redis Software backups](https://redis.io/docs/latest/operate/rs/databases/import-export/schedule-backups/)
- [Terraform plan and exit codes](https://developer.hashicorp.com/terraform/cli/commands/plan)
- [Applying a saved plan](https://developer.hashicorp.com/terraform/cli/commands/apply)
- [Terraform sensitive data](https://developer.hashicorp.com/terraform/language/manage-sensitive-data)
- [Terraform lifecycle protections](https://developer.hashicorp.com/terraform/language/meta-arguments/lifecycle)
- [Terraform JSON format](https://developer.hashicorp.com/terraform/internals/json-format)
- [Terraform state locking](https://developer.hashicorp.com/terraform/language/state/locking)
- [Python HTTPS connections](https://docs.python.org/3/library/http.client.html)
- [Redis SET conditions and expiration](https://redis.io/docs/latest/commands/set/)
- [Python TLS contexts](https://docs.python.org/3/library/ssl.html)

------------------------------------------------------------------------

# Next Chapter

[Chapter 44 — Redis Enterprise Governance, Standards & Operational Readiness Engineering](./44-redis-enterprise-governance-standards-operational-readiness-engineering.md)
