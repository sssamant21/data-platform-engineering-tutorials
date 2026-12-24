# Chapter 77 — Redis Enterprise Security Hardening & Credential-Rotation Project

[← Previous · 76](76-redis-enterprise-performance-capacity-engineering-project.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 78 →](78-redis-enterprise-kubernetes-production-operations-project.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 13 — Production Projects & Final Acceptance\
**Level:** Advanced → Production Security Hardening & Credential
Lifecycle Project\
**Audience:** SREs, DBREs, Redis Administrators, Platform Engineers,
Kubernetes Administrators, Security Engineers, Application Engineers\
**Lab type:** End-to-end security architecture, trust boundaries, TLS,
certificates, authentication, ACLs, least privilege, service identities,
secret management, credential rotation, network segmentation, Kubernetes
security, privileged access, audit evidence, vulnerability/version
posture, break-glass access, incident response, failure scenarios,
runbooks, and production acceptance

---

# 1. Objective

Redis Enterprise security is not one password, one TLS setting, or one
firewall rule.

A production Redis service normally crosses several trust boundaries:

``` text
application
   |
identity / secret
   |
DNS + network
   |
TLS
   |
Redis endpoint / proxy
   |
authentication
   |
authorization
   |
database / keys / commands
```

The management plane has its own path:

``` text
operator / administrator
   |
identity provider
   |
management endpoint
   |
role / privilege
   |
cluster configuration
```

A secure platform must protect both.

This project integrates:

``` text
authentication
authorization
ACL design
TLS
certificate lifecycle
secret management
network controls
Kubernetes security
audit
configuration governance
incident response
```

into one production hardening and credential-rotation workflow.

By the end, you should be able to:

-   identify Redis trust boundaries.
-   classify identities.
-   remove shared credentials.
-   implement least privilege.
-   design ACLs around application needs.
-   validate TLS.
-   manage certificate lifecycle.
-   inventory secrets.
-   rotate credentials without unnecessary outage.
-   prevent stale credential usage.
-   restrict network access.
-   govern Kubernetes RBAC and NetworkPolicy.
-   secure privileged administration.
-   design break-glass access.
-   validate logging/audit evidence.
-   assess software/version posture.
-   execute security failure scenarios.
-   operate production security runbooks.
-   complete a security acceptance review.

---

# 2. Core Production Principle

Security should answer:

``` text
Who can connect?
From where?
Using what identity?
Over what protected path?
To which database?
Using which commands?
Against which keys?
Who approved it?
How is it rotated?
How is it audited?
```

---

# Part 1 — Project Deliverables

## 3. Required Outputs

Create:

``` text
security architecture
trust-boundary diagram
identity inventory
ACL matrix
network-access matrix
TLS/certificate inventory
secret inventory
rotation design
privileged-access model
break-glass procedure
audit-evidence model
security test results
runbooks
acceptance report
```

---

# Part 2 — Data Classification

## 4. Start With Data

Classify the data stored in Redis according to organizational policy.

Examples may include:

``` text
public
internal
confidential
restricted
```

Do not invent classifications outside your organization's standard.

---

# Part 3 — Security Requirements

## 5. Derive

Data classification may affect:

``` text
encryption
network exposure
authentication
authorization
logging
retention
backup
DR
```

---

# Part 4 — Threat Model

## 6. Ask

What could go wrong?

Examples:

``` text
stolen credential
overprivileged application
public exposure
certificate expiry
unauthorized administrator
secret committed to Git
cross-tenant access
malicious/destructive command
compromised workload
```

---

# Part 5 — Trust Boundaries

## 7. Map

``` text
client -> network
network -> Redis endpoint
endpoint -> database
operator -> management plane
Kubernetes workload -> secret
backup process -> repository
```

---

# Part 6 — Asset Inventory

## 8. Record

``` text
Redis Enterprise cluster
databases
endpoints
certificates
credentials
service identities
admin identities
backups
Kubernetes resources
automation identities
```

---

# Part 7 — Identity Classes

## 9. Separate

At minimum:

``` text
human administrator
application/service
automation
monitoring
backup
emergency/break-glass
```

---

# Part 8 — Shared Identity

## 10. Risk

A credential shared by many applications creates:

``` text
poor attribution
large blast radius
difficult rotation
difficult revocation
```

Prefer distinct identities where supported and operationally practical.

---

# Part 9 — Service Identity

## 11. Principle

Each application/service should have an identity aligned with:

``` text
environment
database
required commands
required keyspace
owner
```

---

# Part 10 — Human Identity

## 12. Principle

Prefer attributable individual access through approved enterprise
identity mechanisms where supported.

Avoid anonymous/shared administrator accounts.

---

# Part 11 — Automation Identity

## 13. Scope

Automation should receive only permissions required for its function.

Examples:

``` text
monitoring read
backup
deployment
configuration
```

---

# Part 12 — Authentication

## 14. Goal

Authentication establishes which identity a caller can present. A valid password alone cannot identify the individual using a shared account. Authorization determines which actions the authenticated identity may perform. Keep application access separate from cluster management.

---

# Part 13 — Authorization

## 15. Goal

Restrict:

``` text
commands
keys
databases/resources
administrative operations
```

according to supported controls.

---

# Part 14 — Least Privilege

## 16. Rule

Grant:

``` text
minimum required access
for minimum required scope
for required duration
```

---

# Part 15 — Application Command Inventory

## 17. Observe

Inventory application commands and client startup behavior separately. Include health checks, connection initialization, transactions, scripts, Pub/Sub channels and recovery tasks where required. A library may send commands that do not appear in the business code. Exercise a fresh connection with the actual client before approving the role.

---

# Part 16 — Avoid Broad ACL by Default

## 18. Risk

Do not automatically grant:

``` text
all commands
all keys
```

because it is easier.

---

# Part 17 — Key Patterns

## 19. Scope

Redis Software maps a user to roles and assigns database access through Redis ACLs. For a database-only application role, grant no cluster management privileges. Restrict both commands and key patterns. An ACL key pattern such as `~tutorial:chapter77:run42:*` applies to the named prefix. Pub/Sub channels have their own rules. Check effective access from every role and inspect the default user's database access separately.

---

# Part 18 — Namespace Ownership

## 20. Record

``` text
prefix
application
team
environment
data class
```

---

# Part 19 — Cross-Tenant Risk

## 21. Multi-Tenant

If multiple tenants/applications share a database, key-level
authorization and application design require careful review.

Stronger isolation may require separate databases depending on
requirements.

---

# Part 20 — Dangerous Operations

## 22. Review

Administrative/destructive operations should not be available to normal
application identities unless explicitly required.

---

# Part 21 — ACL Matrix

## 23. Template

| Identity | Database | Allowed commands | Key pattern | Owner |
| --- | --- | --- | --- | --- |
| lab-writer | lab-db | GET, SET, EXPIRE | `~tutorial:chapter77:run42:*` | Application team |
| lab-reader | lab-db | GET | `~tutorial:chapter77:run42:*` | Reporting team |

Neither role needs management access. Document any required client initialization commands separately. Review the effect of changing a named ACL on every database and role that reuses it.

---

# Part 22 — Temporary Privilege

## 24. Requirement

Temporary elevated access should have:

``` text
reason
owner
approval
expiry
audit trail
```

---

# Part 23 — TLS

## 25. Purpose

Inventory TLS on database, management and replication paths independently. Require clients to validate the issuing chain and expected server identity. If mutual TLS is required, verify the client certificate policy separately from database permissions. Redis Software TLS setting changes apply to new connections. Recycle existing pools in controlled stages and validate negotiated sessions (reference 6).

---

# Part 24 — TLS Inventory

## 26. Record

``` text
endpoint
TLS required?
certificate
issuer
hostname
expiry
owner
rotation method
```

---

# Part 25 — Certificate Trust

## 27. Validate

Clients should trust the approved issuing chain.

Do not bypass certificate validation to make connectivity easier.

---

# Part 26 — Hostname Validation

## 28. Validate

The endpoint name used by clients must be compatible with certificate
identity requirements.

---

# Part 27 — Certificate Expiry

## 29. Monitor

Alert sufficiently before expiration to allow:

``` text
issuance
deployment
client validation
rollback
```

---

# Part 28 — Certificate Rotation

## 30. Plan

A certificate change can affect every client.

Test:

``` text
old trust
new trust
overlap
deployment
connection renewal
```

---

# Part 29 — Trust-Bundle Rotation

## 31. Safer Pattern

For a planned issuer transition, distribute an approved trust bundle covering the old and new chains before switching the server certificate. Validate both paths on each client runtime. Confirm fresh connections to every endpoint after the switch. Retire old trust only after checking other dependent services. A compromised issuer requires the incident and PKI response procedure instead of routine overlap.

---

# Part 30 — TLS Test

## 32. Example

For a DNS endpoint in an authorized lab, set REDIS_HOST to the expected certificate DNS name, REDIS_PORT to the database port and REDIS_CA_FILE to the approved PEM trust bundle. The example uses Bash, GNU timeout and OpenSSL 3.5. It sends no Redis credentials.

```bash
set -eu
: "${REDIS_HOST:?Set the expected lab DNS name}"
: "${REDIS_PORT:?Set the lab database port}"
: "${REDIS_CA_FILE:?Set the lab CA bundle path}"
timeout 10s openssl s_client -brief \
  -connect "${REDIS_HOST}:${REDIS_PORT}" \
  -servername "$REDIS_HOST" -verify_hostname "$REDIS_HOST" \
  -CAfile "$REDIS_CA_FILE" -no-CApath -no-CAstore \
  -verify_return_error </dev/null
```

The server name selects a certificate through SNI. The hostname option verifies its identity. The return-error option stops verification failures from being treated as successful diagnostics. Require successful verification and the approved protocol. Treat a timeout as inconclusive. For an IP identity use the appropriate IP verification option and an IP subject alternative name.

This probe checks server TLS only. Validate mutual TLS, revocation policy, application authentication and ACLs through the approved client workflow. Never log session secrets or disable verification to clear a failed check.

---

# Part 31 — Secret Inventory

## 33. Record

``` text
secret
consumer
owner
storage system
rotation frequency
last rotation
expiry if applicable
```

Do not record secret values.

---

# Part 32 — Secret Storage

## 34. Principle

Use approved secret-management mechanisms.

Avoid:

``` text
Git plaintext
wiki plaintext
ticket plaintext
container image
source code
```

---

# Part 33 — Environment Variables

## 35. Caution

Environment variables can be convenient but may appear in
process/debug/support artifacts depending on environment.

Use approved platform patterns.

---

# Part 34 — Kubernetes Secrets

## 36. Important

Base64 encoding does not protect a Secret from a reader. Verify encryption at rest in the deployed cluster, restrict get, list and watch permissions and review who can create pods or workloads that mount Secrets. Limit exposure to the container that needs the value. An external controller that copies a value into Kubernetes adds another location to protect and rotate.

---

# Part 35 — External Secret Management

## 37. Pattern

Conceptually:

``` text
secret manager
   |
external secret controller / integration
   |
Kubernetes Secret
   |
application pod
```

Validate actual implementation and security boundaries.

---

# Part 36 — Secret Ownership

## 38. Required

Every credential needs:

``` text
service owner
platform owner if applicable
rotation owner
```

---

# Part 37 — Credential Rotation

## 39. Objective

Rotate without:

``` text
outage
mass authentication failure
unknown stale consumers
```

---

# Part 38 — Rotation Preconditions

## 40. Verify

Before rotating:

``` text
all consumers known
new credential can coexist if required
rollback understood
monitoring ready
application reload behavior known
```

---

# Part 39 — Dual-Credential Pattern

## 41. Concept

For supported Redis Software named database users, the REST API can add a second password while retaining the first. This mechanism excludes the default user. A Cluster Manager UI password reset replaces all passwords for that user and ends overlap (reference 1).

| Routine phase | Redis Software management operation | Required evidence |
| --- | --- | --- |
| Add | POST /v1/users/password | New version works on a fresh connection |
| Migrate | Update the approved secret source and consumers | Every required consumer uses the intended version |
| Retire | DELETE /v1/users/password for the previous password | Old version rejected and new version still works |

The last valid password cannot be removed through the delete operation. PUT on this resource replaces all passwords. Reserve it for an intentional reset. Verify account targeting, privileges and the exact version's API contract before use. Send sensitive bodies through approved management tooling with validated TLS and body logging disabled. Do not reuse this workflow for a different identity provider or an Operator-managed Secret without confirming ownership.

---

# Part 40 — Rotation Sequence

## 42. Generic

1. Inventory consumers, including batch jobs, scale-out templates and the DR region. Identify the authoritative credential source.
2. Confirm supported overlap, define its deadline and record a change owner and recovery path.
3. Add the new version and verify a fresh canary connection without fallback.
4. Roll out through the approved secret source. Reload or restart consumers in batches.
5. Verify new sessions, representative permissions and error rates for each cohort.
6. Evaluate section 47. Hold on unknown consumers, stale telemetry or failed checks.
7. Retire the old version through the supported mechanism. Check fresh authentication and drain remaining old sessions as required.
8. Confirm expected rejection of the retired version in an authorized test, verify normal service and close the change with sanitized evidence.

---

# Part 41 — Application Reload

## 43. Understand

A Kubernetes Secret injected as an environment variable requires a container restart to pick up a changed value. A regular Secret volume updates eventually, but the process must reopen the file and reload its configuration. A subPath mount receives no automatic Secret updates. Confirm the actual loaded version and rebuild pools in batches. Check scheduled jobs and newly scaled pods as well as long-running instances.

---

# Part 42 — Connection Pools

## 44. Important

Existing pooled Redis connections may remain authenticated after a
secret change.

Validation must include:

``` text
new connections
```

not only existing connections.

---

# Part 43 — Rotation Validation

## 45. Test

Use a fresh connection with fallback disabled and the intended secret version only. Validate server identity and authentication, then exercise the smallest representative operation allowed by the role. PING needs permission and proves neither key access nor write authorization. Use synthetic keys with a TTL for approved write checks. Distinguish an ACL denial from authentication failure, DNS failure or timeout.

---

# Part 44 — Old Credential Detection

## 46. Goal

With two passwords on one username, the username alone cannot show which password a connection used. Capture opaque version IDs from the deployment and application, fresh-session timestamps and the outcome of a new-only connection check. Include dormant jobs and DR clients. Exercise them explicitly if the overlap window is shorter than their normal schedule. Never derive evidence by logging or hashing passwords.

---

# Part 45 — Revocation

## 47. Gate

For routine rotation, require a complete inventory, recent consumer evidence, an approved recovery plan and a human decision before retirement. This offline example evaluates synthetic metadata only. The caller must verify inventory completeness and bind reports to the current rollout and consumer identities. The 15-minute freshness window is illustrative. Times are integer UTC seconds.

```python
def rotation_review(expected, reports, target, now):
    if (type(expected) is not set or not expected
            or any(type(x) is not str or not x.strip() for x in expected)
            or type(reports) is not dict or set(reports) != expected
            or type(target) is not str or not target.strip()
            or type(now) is not int or now < 0):
        return "HOLD"
    for row in reports.values():
        if type(row) is not dict:
            return "HOLD"
        checked = row.get("checked")
        if (type(checked) is not int or not 0 <= checked <= now <= checked + 900
                or row.get("version") != target
                or row.get("new_only") is not True
                or row.get("fresh_login") is not True
                or row.get("acl_ok") is not True):
            return "HOLD"
    return "READY_FOR_REVIEW"

ok = dict(version="v2", checked=1000, new_only=True,
          fresh_login=True, acl_ok=True)
inventory = {"api", "nightly"}
reports = {"api": ok, "nightly": dict(ok, version="v1")}
print(rotation_review(inventory, reports, "v2", 1100))  # HOLD
```

The result never revokes credentials. A missing report and a failed test both block routine retirement. Compromise follows section 49.

---

# Part 46 — Rotation Rollback

## 48. Plan

Before retirement, pause a failed routine rollout and use the previous version only if still valid, trusted and approved. After retirement, prefer correcting the rollout or issuing a new replacement. Never restore a suspected compromised credential. Revalidate fresh sessions and the application error budget before resuming.

---

# Part 47 — Emergency Credential Rotation

## 49. Compromise

For suspected compromise, alert incident command and security immediately. Contain access, replace or revoke affected credentials and address established sessions through the supported controls. Do not wait for every consumer to migrate if that prolongs exposure. Preserve restricted evidence in parallel. Treat a client certificate, its private key and the issuing CA as separate scopes when assessing an incident.

---

# Part 48 — Credential Rotation SLO

## 50. Measure

Track:

``` text
time to issue
time to deploy
time to validate
time to revoke
```

---

# Part 49 — Rotation Evidence

## 51. Preserve

``` text
credential identifier
not secret value
change/ticket
owner
start/end
consumers
validation
revocation
```

---

# Part 50 — Network Security

## 52. Principle

Authentication is not a substitute for network restriction.

Use defense in depth.

---

# Part 51 — Network Access Matrix

## 53. Record

``` text
source
destination
port
protocol
purpose
owner
```

---

# Part 52 — Private Connectivity

## 54. Prefer

Use private/internal connectivity for production Redis where
architecture and requirements permit.

---

# Part 53 — Public Exposure

## 55. High Risk

Any public Redis endpoint should require explicit architecture/security
review and strong controls.

---

# Part 54 — Firewall / Security Group

## 56. Validate

Allow only required:

``` text
sources
ports
directions
```

---

# Part 55 — Kubernetes NetworkPolicy

## 57. Validate

Verify that the network plugin enforces NetworkPolicy. Inspect the combined allowances of every policy selecting each pod. Policies are additive. For isolated source and destination pods, source egress and destination ingress must both permit the flow. Check DNS, Operator, monitoring, backup and cross-region dependencies before enforcing changes.

---

# Part 56 — Default Deny

## 58. Pattern

A default-deny posture can reduce unintended connectivity when designed
and tested correctly.

Do not deploy blindly because it can block required Redis/Operator/DNS
traffic.

---

# Part 57 — NetworkPolicy Testing

## 59. Verify

Use two approved lab workloads with known labels. Verify DNS separately, then check that the permitted path reaches the intended endpoint and the denied path is blocked by the expected policy. A Redis authentication error means the client reached the service. A timeout alone cannot identify which network control blocked traffic. Correlate policy, flow telemetry and the positive control.

---
# Part 58 — Management Plane

## 60. Protect

Redis administration interfaces require stricter access than ordinary
application endpoints.

---

# Part 59 — Management Network

## 61. Restrict

Limit management-plane access to approved:

``` text
networks
identities
administrative systems
```

---

# Part 60 — Administrative RBAC

## 62. Roles

Separate duties where supported:

``` text
viewer
operator
database admin
cluster admin
security admin
```

according to organization/product capabilities.

---

# Part 61 — Kubernetes RBAC

## 63. Operator Environment

Review access to:

``` text
REC
REDB
RERC
REAADB
Secrets
Services
NetworkPolicies
Operator namespace
```

according to deployed CRDs.

---

# Part 62 — Avoid cluster-admin

## 64. Principle

Do not grant broad Kubernetes `cluster-admin` to routine Redis operators
unless truly required.

---

# Part 63 — Service Accounts

## 65. Review

For Kubernetes workloads:

``` text
service account
token use
RBAC
namespace scope
```

---

# Part 64 — Pod Security

## 66. Review

According to vendor support and organizational Kubernetes standards:

``` text
privilege
capabilities
runAs settings
filesystem
seccomp
```

Do not override vendor-required settings without validation.

---

# Part 65 — Image Security

## 67. Review

``` text
approved registry
image provenance
version
vulnerability scanning
digest/tag policy
```

according to platform standards.

---

# Part 66 — Version Posture

## 68. Track

``` text
Redis Enterprise
Operator
Kubernetes
client libraries
modules/capabilities
```

against supported versions/security guidance.

---

# Part 67 — Vulnerability Management

## 69. Process

For relevant vulnerability:

``` text
identify exposure
determine affected version
assess exploitability
apply mitigation
plan patch/upgrade
validate
```

---

# Part 68 — CVSS

## 70. Caution

Severity score alone is not enough.

Consider:

``` text
actual exposure
reachable attack path
data sensitivity
available mitigation
```

---

# Part 69 — Patch Testing

## 71. Requirement

Security updates still require:

``` text
compatibility
backup/recovery
performance
failover
rollback
```

validation.

---

# Part 70 — Logging

## 72. Security Evidence

Separate Redis database connection and command auditing from cluster administration events and Kubernetes API auditing. Confirm each required source is enabled and delivers a harmless test event. Link the change record, workload identity and rollout version to the actor and timestamp. Restrict raw records, avoid request bodies for Secrets and test redaction with synthetic data.

---

# Part 71 — Audit

## 73. Questions

Can you determine:

``` text
who changed access?
who changed network exposure?
who rotated a credential?
who changed TLS?
```

---

# Part 72 — Log Protection

## 74. Protect

Security logs should have appropriate:

``` text
access
retention
integrity
```

controls.

---

# Part 73 — Secret Redaction

## 75. Mandatory

Logs and audit exports must not expose:

``` text
passwords
tokens
private keys
```

---

# Part 74 — Monitoring

## 76. Security Signals

Examples:

``` text
authentication failures
unexpected connection source
certificate expiry
ACL changes
public exposure drift
backup security failure
version risk
```

---

# Part 75 — Authentication Failure Spike

## 77. Investigate

Possible causes:

``` text
rotation error
stale secret
attack
misconfigured deployment
```

---

# Part 76 — Connection Source

## 78. Baseline

Know expected application networks/namespaces.

Unexpected sources should be investigated.

---

# Part 77 — Security Drift

## 79. Integrate Chapter 74

Detect changes to:

``` text
TLS
ACL
network
RBAC
backup encryption
versions
```

---

# Part 78 — Break-Glass Access

## 80. Purpose

Emergency access when normal administrative path is unavailable.

---

# Part 79 — Break-Glass Requirements

## 81. Include

``` text
restricted storage
strong authentication
limited authorized users
approval where feasible
logging
post-use rotation
periodic testing
```

---

# Part 80 — Break-Glass Test

## 82. Important

An emergency credential that has never been tested may fail when needed.

Test safely and periodically.

---

# Part 81 — Break-Glass Use

## 83. Afterward

``` text
review actions
rotate credential
close temporary access
preserve audit evidence
```

---

# Part 82 — Security Incident

## 84. Examples

``` text
credential leak
unauthorized connection
privilege escalation
unexpected public exposure
certificate compromise
```

---

# Part 83 — Incident Priorities

## 85. Generic

Activate the incident plan. Contain exposure and preserve evidence in parallel. Revoke or replace compromised access during containment as directed by security. Investigate the cause, restore trusted service, validate permissions and document follow-up actions.

---

# Part 84 — Credential Compromise

## 86. Response

Determine:

``` text
identity
permissions
keyspace
time window
consumers
observed activity
```

Then revoke/rotate according to incident severity.

---

# Part 85 — Public Exposure Incident

## 87. Response

``` text
restrict exposure
preserve evidence
review authentication/access
rotate credentials if required
validate data/config
```

---

# Part 86 — Certificate Compromise

## 88. Response

May require:

``` text
revoke
reissue
deploy
update trust
rotate dependent secrets if necessary
```

based on PKI/security policy.

---

# Part 87 — Data Exfiltration Concern

## 89. Escalate

Do not attempt to determine business/legal impact alone.

Engage organizational security/privacy response teams.

---

# Part 88 — Backup Security

## 90. Protect

Backups may contain the same sensitive data as Redis.

Validate:

``` text
encryption
repository access
retention
deletion
restore authorization
```

---

# Part 89 — DR Security

## 91. Equal Standard

DR environment should not become a weaker security copy.

Validate:

``` text
TLS
ACL
network
secrets
audit
```

in secondary region.

---

# Part 90 — Nonproduction

## 92. Caution

Nonproduction often becomes a security gap.

Do not use production credentials or sensitive production data casually.

---

# Part 91 — Test Data

## 93. Prefer

Use synthetic/non-sensitive data for security labs.

---

# Part 92 — Security Automation

## 94. Automate

Good candidates:

``` text
certificate expiry checks
version inventory
required labels
network exposure checks
ACL drift detection
secret age metadata
```

---

# Part 93 — Auto-Remediation

## 95. Caution

Do not automatically revoke production access or replace certificates
without understanding blast radius.

---

# Part 94 — Security Policy as Code

## 96. Examples

``` text
TLS required
owner label required
approved namespace
approved network class
no public service
```

where supported by platform.

---

# Part 95 — Policy Rollout

## 97. Safer

``` text
audit
warn
enforce
```

where tooling supports staged enforcement.

---

# Part 96 — Evidence Automation

## 98. Produce

Machine-readable:

``` text
control
resource
expected
actual
pass/fail
timestamp
owner
```

without secret values.

---

# Part 97 — Security Scorecard

## 99. Track Separately

``` text
critical findings
TLS
ACL
network
secrets
certificates
versions
audit
backup/DR
```

Do not hide critical failure in one percentage.

---

# Part 98 — Security Acceptance Gate

## 100. Block Production If

Examples:

``` text
unapproved public exposure
TLS requirement not met
shared/default credential remains
critical overprivilege
no rotation procedure
no security owner
```

according to organizational policy.

---

# Part 99 — Lab Namespace

## 101. Scope

Use an isolated disposable lab with test-only credentials, a synthetic database and dedicated test workloads. Do not change production access or reuse production secrets. Use a unique key prefix per run. The examples use run42. Keep incident, break-glass and public exposure scenarios as tabletop exercises.

---

# Part 100 — Lab 1: Trust Boundary

## 102. Exercise

Draw:

``` text
application -> network -> Redis
administrator -> management plane
backup -> repository
```

Mark trust boundaries and controls.

---

# Part 101 — Lab 2: Identity Inventory

## 103. Exercise

Create inventory:

``` text
identity
type
owner
database
purpose
privilege
```

Identify shared identities.

---

# Part 102 — Lab 3: ACL Design

## 104. Exercise

For the section 23 writer, a candidate Redis Software named ACL rule is `-@all +get +set +expire ~tutorial:chapter77:run42:*`. Start from a new restricted ACL without inherited broad grants. Assign it to the lab database through a database-only role. Verify the installed release supports the rule, and review other role assignments before testing. This fragment is an ACL rule, not a shell command.

---

# Part 103 — Lab 4: Negative Authorization

## 105. Exercise

In the disposable lab, connect through the verified application client as the writer. Use a new key for the run.

```redis
SET tutorial:chapter77:run42:item1 demo NX EX 120
GET tutorial:chapter77:run42:item1
EXPIRE tutorial:chapter77:run42:item1 60
GET tutorial:chapter77:other:item1
TTL tutorial:chapter77:run42:item1
```

Expect OK, demo and 1 for the first three calls. Stop if creation fails. The last two calls should produce authorization denials for the wrong prefix and an ungranted command respectively. A missing value is not a denial. Do not broaden the role merely to inspect the TTL.

---

# Part 104 — Lab 5: TLS Validation

## 106. Exercise

Validate:

``` text
TLS handshake
issuer
hostname
expiry
```

for a nonproduction endpoint.

---

# Part 105 — Lab 6: Credential Rotation

## 107. Exercise

In an isolated environment:

``` text
old credential
new credential
application update
new connection validation
old credential revocation
```

Record downtime/errors.

---

# Part 106 — Lab 7: Stale Consumer

## 108. Exercise

Run section 47. The nightly consumer blocks retirement even though the API passes. Replace its report with a fresh successful v2 observation and expect READY_FOR_REVIEW. Repeat with a missing report and with evidence aged 901 seconds. Both must return HOLD.

---

# Part 107 — Lab 8: NetworkPolicy

## 109. Exercise

In disposable Kubernetes:

``` text
allowed pod -> Redis succeeds
unauthorized pod -> Redis fails
```

Ensure DNS/required platform traffic remains functional.

---

# Part 108 — Lab 9: Certificate Expiry Alert

## 110. Exercise

Build an inventory rule that reports certificates approaching the
organizational renewal window.

Do not create an actual outage.

---

# Part 109 — Lab 10: Break-Glass Tabletop

## 111. Exercise

Practice:

``` text
authorization
retrieval
access
audit
post-use rotation
```

without exposing real emergency secrets.

---

# Part 110 — Failure Scenario 1: Shared Credential Leak

## 112. Tabletop

Determine:

``` text
affected applications
permissions
rotation blast radius
containment
```

Demonstrate why unique identities reduce impact.

---

# Part 111 — Failure Scenario 2: TLS Certificate Expiry

## 113. Tabletop

Trace:

``` text
client handshake failure
certificate inventory
renewal
deployment
validation
```

---

# Part 112 — Failure Scenario 3: Old Credential Revoked Too Early

## 114. Test

Use a tabletop or simulated deployment report to model a missed consumer after retirement. Practice issuing a trusted replacement, refreshing the stale workload and measuring recovery. Do not restore compromised material.

---

# Part 113 — Failure Scenario 4: ACL Too Restrictive

## 115. Test

Remove one required test permission.

Observe application failure.

Restore minimum required privilege only.

---

# Part 114 — Failure Scenario 5: ACL Too Broad

## 116. Test/Tabletop

Detect unauthorized command/keyspace access.

Reduce privilege and validate application.

---

# Part 115 — Failure Scenario 6: NetworkPolicy Blocks DNS

## 117. Test

In disposable Kubernetes, model overly restrictive egress.

Observe resolution/connectivity impact.

Correct policy safely.

---

# Part 116 — Failure Scenario 7: Unexpected Public Exposure

## 118. Tabletop

Practice:

``` text
contain
audit
credential review
configuration correction
validation
```

---

# Part 117 — Failure Scenario 8: Break-Glass Credential Fails

## 119. Tabletop

Identify alternate authorized recovery path.

Create corrective action and retest.

---

# Part 118 — Failure Scenario 9: Vulnerable Version

## 120. Tabletop

Practice:

``` text
inventory
exposure analysis
mitigation
upgrade plan
validation
```

---

# Part 119 — Failure Scenario 10: Secret Appears in Log

## 121. Tabletop

Practice:

``` text
restrict log access
rotate exposed secret
remove/redact according to policy
identify logging source
prevent recurrence
```

---

# Part 120 — Troubleshooting Matrix

## 122. Common Problems

| Symptom | First check |
| --- | --- |
| Authentication fails after deployment | Loaded version and reload method |
| Old session still works | Distinguish pooled sessions from fresh authentication |
| New version works on some pods | Rollout state and Secret delivery |
| TLS handshake fails | Trust chain, hostname, validity and client certificate policy |
| Authorization fails | Effective role, command and key scope |
| Redis unreachable | DNS, network policy and firewall evidence |
| Administrator lacks access | Management role, identity and route |
| Unexpected source connects | Exposure review and incident triage |
| Rotation disrupts service | Overlap and missing consumers |
| Audit evidence missing | Collection settings, delivery and retention |

---

# Part 121 — Runbook 1: Credential Rotation

## 123. Procedure

1. inventory consumers.
2. issue/enable new credential.
3. distribute through approved secret system.
4. update/reload consumers.
5. test new connections.
6. confirm old use stopped.
7. revoke old credential.
8. validate and preserve evidence.

---

# Part 122 — Runbook 2: Credential Compromise

## 124. Procedure

1. Alert security, scope the identity and preserve restricted evidence in parallel.
2. Contain the exposure, revoke compromised access promptly and address active sessions.
3. Issue a trusted replacement through a secure channel and update affected consumers.
4. Verify fresh access, inspect activity and assess possible data exposure.
5. Correct the source of compromise, monitor recurrence and document the response.

---

# Part 123 — Runbook 3: TLS Certificate Rotation

## 125. Procedure
1. inventory endpoint/clients.
2. issue approved certificate.
3. update trust overlap if required.
4. deploy certificate.
5. test new TLS connections.
6. monitor client errors.
7. remove old trust/cert when safe.
8. update inventory/evidence.

---

# Part 124 — Runbook 4: ACL Change

## 126. Procedure

1. capture required commands/keyspace.
2. define minimum privilege.
3. test in nonproduction.
4. deploy to canary identity/application.
5. validate positive/negative access.
6. expand rollout.
7. monitor authorization errors.
8. record final ACL.

---

# Part 125 — Runbook 5: Unexpected Network Exposure

## 127. Procedure

1. identify exposed endpoint/path.
2. restrict access immediately as approved.
3. preserve evidence.
4. review connections/authentication.
5. rotate credentials if risk requires.
6. correct IaC/policy/source of truth.
7. validate intended clients only.
8. complete security review.

---

# Part 126 — Runbook 6: Authentication Failure After Rotation

## 128. Procedure

1. Identify affected consumers and distinguish TLS, authentication and authorization failures.
2. Compare opaque version IDs, Secret delivery and application reload behavior.
3. Test a fresh connection without fallback.
4. Apply section 48 for routine recovery or section 49 for suspected compromise.
5. Verify all consumer cohorts, service health and the final retirement state.

---

# Part 127 — Runbook 7: Break-Glass Access

## 129. Procedure

1. confirm emergency condition.
2. obtain required authorization.
3. retrieve through approved process.
4. perform minimum required action.
5. preserve audit trail.
6. close temporary access.
7. rotate emergency credential.
8. review and document.

---

# Part 128 — Runbook 8: Security Patch / Upgrade

## 130. Procedure

1. identify affected versions.
2. assess exposure.
3. identify mitigation.
4. validate supported target.
5. test compatibility/recovery.
6. deploy through change process.
7. validate security and service SLO.
8. update inventory/compliance evidence.

---

# Part 129 — Security Architecture Template

## 131. Record

``` text
Service:
Environment:
Data classification:
Redis database:
Application identities:
Admin identities:
Network path:
TLS:
Secret manager:
Backup security:
DR security:
Security owner:
```

---

# Part 130 — Identity Template

## 132. Record

``` text
Identity:
Type:
Owner:
Environment:
Database:
Commands:
Key patterns:
Credential source:
Rotation:
Last review:
```

---

# Part 131 — Credential Rotation Template

## 133. Record

``` text
Credential ID:
Consumers:
Owner:
Old version:
New version:
Issued:
Deployment started:
New connection validated:
Old use confirmed stopped:
Old revoked:
Errors:
Rollback used?:
Completed:
```

---

# Part 132 — Certificate Template

## 134. Record

``` text
Endpoint:
Certificate:
Issuer:
Hostname:
Not before:
Not after:
Owner:
Renewal threshold:
Rotation method:
Last tested:
```

---

# Part 133 — Security Finding Template

## 135. Record

``` text
Finding:
Resource:
Severity:
Exposure:
Evidence:
Owner:
Mitigation:
Remediation:
Due:
Validation:
Closed:
```

---

# Part 134 — Project Phase 1: Discovery

## 136. Deliverables

Create:

``` text
data classification
asset inventory
identity inventory
network map
certificate inventory
secret inventory
```

---

# Part 135 — Project Phase 2: Hardening

## 137. Deliverables

Implement/validate:

``` text
least privilege
TLS
network restriction
management-plane access
Kubernetes RBAC/NetworkPolicy
backup/DR security
```

---

# Part 136 — Project Phase 3: Rotation

## 138. Deliverables

Create and test:

``` text
application credential rotation
certificate rotation
emergency rotation
rollback
stale-consumer detection
```

---

# Part 137 — Project Phase 4: Detection

## 139. Deliverables

Monitor:

``` text
auth failures
certificate expiry
security drift
unexpected exposure
version posture
```

---

# Part 138 — Project Phase 5: Failure Tests

## 140. Deliverables

Complete all ten controlled failure scenarios.

---

# Part 139 — Project Phase 6: Runbooks

## 141. Deliverables

Validate all eight production security runbooks.

---

# Part 140 — Project Phase 7: Evidence

## 142. Deliverables

Produce:

``` text
security architecture
control evidence
rotation evidence
failure-test results
findings
remediation
acceptance decision
```

---

# Part 141 — Production Acceptance

## 143. Identity / Access

-   [ ] human identities attributable.
-   [ ] service identities inventoried.
-   [ ] shared credentials eliminated or explicitly justified.
-   [ ] least-privilege ACLs reviewed.
-   [ ] keyspace restrictions reviewed where applicable.
-   [ ] temporary privilege has expiry.
-   [ ] privileged access reviewed.

## 144. TLS / Secrets

-   [ ] TLS requirements validated.
-   [ ] certificate trust validated.
-   [ ] certificate hostname validated.
-   [ ] certificate expiry monitored.
-   [ ] certificate rotation tested.
-   [ ] secret inventory complete.
-   [ ] plaintext secrets absent from Git/docs.
-   [ ] credential rotation tested.
-   [ ] stale-consumer detection tested.
-   [ ] emergency rotation procedure documented.

## 145. Network / Platform

-   [ ] network access matrix reviewed.
-   [ ] unintended public exposure absent.
-   [ ] firewall/security-group rules reviewed.
-   [ ] Kubernetes NetworkPolicy reviewed where applicable.
-   [ ] Kubernetes RBAC reviewed.
-   [ ] service accounts reviewed.
-   [ ] management-plane access restricted.
-   [ ] version posture reviewed.

## 146. Audit / Resilience

-   [ ] security logs available where supported.
-   [ ] secret redaction validated.
-   [ ] security drift detection implemented.
-   [ ] backup security reviewed.
-   [ ] DR security reviewed.
-   [ ] break-glass process tested.
-   [ ] break-glass post-use rotation defined.
-   [ ] ten failure scenarios completed.
-   [ ] eight runbooks reviewed.
-   [ ] security findings remediated/accepted.
-   [ ] production acceptance approved.

---

# 147. Knowledge Validation

1.  Why is Redis security more than a password?
2.  What is a trust boundary?
3.  Why should Redis data be classified?
4.  Why are shared credentials risky?
5.  How should a service identity be scoped?
6.  What is the difference between authentication and authorization?
7.  What is least privilege?
8.  Why should actual application commands be inventoried before ACL
    design?
9.  Why can broad key patterns be dangerous?
10. Why should temporary privilege expire?
11. What does TLS protect?
12. Why is certificate hostname validation important?
13. Why should certificate expiry be monitored well before expiration?
14. What is a trust-bundle overlap rotation?
15. Why should secret inventories exclude secret values?
16. Why is a Kubernetes Secret not automatically a complete
    secret-management solution?
17. Why must all credential consumers be known before rotation?
18. What is the dual-credential rotation pattern?
19. Why must rotation validation test new connections?
20. Why can existing connection pools hide a failed rotation?
21. Why should authentication and network controls both exist?
22. Why must NetworkPolicy test both allowed and denied paths?
23. Why should routine operators avoid broad cluster-admin privileges?
24. Why should vulnerability risk consider exposure, not only CVSS?
25. What security events should be auditable?
26. What is break-glass access?
27. Why should break-glass access be tested before an emergency?
28. What should happen after a credential compromise?
29. Why should DR maintain equivalent security controls?
30. What must pass before Redis security is production-ready?

---

# 148. Hands-On Acceptance Checklist

-   [ ] Classified Redis data.
-   [ ] Built trust-boundary diagram.
-   [ ] Inventoried assets.
-   [ ] Inventoried human/service/automation identities.
-   [ ] Identified shared credentials.
-   [ ] Built ACL matrix.
-   [ ] Tested positive authorization.
-   [ ] Tested negative authorization.
-   [ ] Inventoried certificates.
-   [ ] Validated TLS.
-   [ ] Implemented certificate-expiry monitoring.
-   [ ] Inventoried secrets without values.
-   [ ] Tested credential rotation.
-   [ ] Tested new connections after rotation.
-   [ ] Tested stale-consumer detection.
-   [ ] Tested rollback.
-   [ ] Built network-access matrix.
-   [ ] Validated firewall/network controls.
-   [ ] Tested NetworkPolicy where applicable.
-   [ ] Reviewed management-plane access.
-   [ ] Reviewed Kubernetes RBAC.
-   [ ] Reviewed service accounts.
-   [ ] Reviewed version/vulnerability posture.
-   [ ] Reviewed audit evidence.
-   [ ] Tested break-glass procedure.
-   [ ] Reviewed backup security.
-   [ ] Reviewed DR security.
-   [ ] Completed ten failure scenarios.
-   [ ] Completed eight runbooks.
-   [ ] Completed security acceptance.

---

# 149. Cleanup

Stop synthetic clients and let the short-lived test keys expire. Remove only verified run-owned fixtures through their owners. Revoke temporary grants and test credentials, retire test certificates and restore approved network and service-account configuration. Verify that no temporary privilege or active test session remains. Confirm normal application authentication, TLS and intended network paths. Preserve sanitized evidence.

---

# 150. Key Takeaways

1.  Redis Enterprise security spans application, network, TLS, identity,
    authorization, management, backup, and platform layers.
2.  Security architecture should begin with data classification, assets,
    identities, threats, and trust boundaries.
3.  Shared credentials increase blast radius and reduce attribution.
4.  Application identities should be scoped to required environment,
    database, commands, and keyspace.
5.  Authentication verifies an identity. Authorization limits what the
    identity can do.
6.  Least privilege requires understanding the application's actual
    command and key access.
7.  Temporary privilege should be approved, attributable, and
    time-bounded.
8.  TLS validation includes trust, hostname, protocol compatibility,
    certificate validity, and lifecycle management.
9.  Certificate rotation should be designed before expiration and tested
    with real client connection behavior.
10. Secrets belong in approved secret-management systems, not source
    code, Git, documentation, or tickets.
11. Routine rotation must inventory every consumer before revoking
    the old credential.
12. Existing pooled connections can hide stale credentials. Always test
    fresh connections.
13. Dual-credential overlap can enable low-downtime rotation when
    supported.
14. Emergency credential compromise may require faster revocation than
    routine rotation.
15. Network restriction and authentication should work together as
    defense in depth.
16. Production Redis endpoints should avoid unintended public exposure.
17. Kubernetes NetworkPolicy and RBAC must be tested without breaking
    DNS, Operator behavior, or required application traffic.
18. Management-plane privileges should be more restricted than normal
    application connectivity.
19. Security patching requires both urgency and compatibility/recovery
    validation.
20. Security logs and audit records must be protected and must never
    leak secrets.
21. Break-glass access should be restricted, tested, audited, and
    rotated after use.
22. Backups and DR environments require security controls equivalent to
    their data sensitivity.
23. Security drift detection should cover TLS, ACLs, network exposure,
    versions, RBAC, and related controls.
24. Automation is valuable for detection and evidence, but high-risk
    remediation should not be blindly automated.
25. Production acceptance requires tested least privilege, TLS,
    secret/credential lifecycle, network controls, privileged access,
    auditing, break-glass recovery, failure scenarios, and practiced
    runbooks.

---

# 151. References

Validate Redis Enterprise authentication, authorization, ACL, TLS,
certificate, user/role, API, Kubernetes, backup, and security behavior
against the exact deployed versions and current official documentation.

1. [Redis Software password rotation](https://redis.io/docs/latest/operate/rs/security/access-control/manage-passwords/rotate-passwords/)
2. [Database-only roles](https://redis.io/docs/latest/operate/rs/security/access-control/create-db-roles/)
3. [Redis Software access control](https://redis.io/docs/latest/operate/rs/security/access-control/)
4. [Redis Software ACLs](https://redis.io/docs/latest/operate/rs/security/access-control/redis-acl-overview/)
5. [Default user management](https://redis.io/docs/latest/operate/rs/security/access-control/manage-users/default-user/)
6. [Redis Software TLS](https://redis.io/docs/latest/operate/rs/security/encryption/tls/enable-tls/)
7. [Database command and connection auditing](https://redis.io/docs/latest/operate/rs/security/audit-events/)
8. [OpenSSL s_client](https://docs.openssl.org/3.5/man1/openssl-s_client/)
9. [Kubernetes Secrets](https://kubernetes.io/docs/concepts/configuration/secret/)
10. [Kubernetes NetworkPolicy](https://kubernetes.io/docs/concepts/services-networking/network-policies/)
11. [Kubernetes RBAC good practices](https://kubernetes.io/docs/concepts/security/rbac-good-practices/)
12. [Kubernetes auditing](https://kubernetes.io/docs/tasks/debug/debug-cluster/audit/)

---

[Previous chapter — Performance and capacity engineering](76-redis-enterprise-performance-capacity-engineering-project.md)

# Next Chapter

[Chapter 78 — Redis Enterprise Kubernetes Production Operations Project](78-redis-enterprise-kubernetes-production-operations-project.md)

Chapter 78 will integrate Redis Enterprise Operator architecture,
REC/REDB/RERC/REAADB administration, Kubernetes scheduling, storage,
networking, node maintenance, PDBs, resource pressure, observability,
scaling, backup/recovery, Operator and Redis upgrades, GitOps, failure
engineering, incident response, operational runbooks, and complete
Kubernetes production acceptance.
