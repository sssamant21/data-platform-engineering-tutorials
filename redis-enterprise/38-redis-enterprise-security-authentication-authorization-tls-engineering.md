# Chapter 38 — Redis Enterprise Security, Authentication, Authorization & TLS Engineering

[← Previous · 37](37-redis-enterprise-active-active-geo-distribution-multi-region-engineering.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 39 →](39-redis-enterprise-observability-metrics-alerting-slo-engineering.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 5 — Security\
**Level:** Advanced → Production Redis Security Engineering\
**Audience:** SREs, DBREs, Platform Engineers, Redis Administrators,
Security Engineers, Application Owners\
**Lab type:** Identity inventory, authentication, least-privilege
authorization, Redis ACL concepts, Redis Enterprise RBAC review, TLS
validation, certificate lifecycle, credential rotation, secret
management, network isolation, administrative access, audit review,
failure injection, troubleshooting, security runbooks, and production
acceptance

------------------------------------------------------------------------

# 1. Objective

Follow a new application connection in the order that security checks occur. The workload resolves its approved database hostname, reaches the configured port and establishes TLS. The client verifies the server certificate chain and endpoint identity before sending Redis credentials. When mutual TLS is required, the server also authenticates the client certificate during the handshake. Redis then authenticates the configured database identity and applies permissions to commands, keys and channels.

An administrator reaches a separate management interface over a protected connection. Review management roles, data access and network reachability independently. A working application connection says nothing about access to the Cluster Manager UI or REST API.

By the end of this chapter, you should be able to design a narrow database role, distinguish a TLS failure from an authentication or permission error, test allowed and denied operations, rotate credentials and certificates, and document incident evidence without exposing secrets.

------------------------------------------------------------------------

# 2. Core Production Principle

Security should answer four questions for every connection:

``` text
Who is connecting?
How is identity verified?
What is the identity allowed to do?
Is the connection protected in transit?
```

For administrators add:

``` text
Who changed the system?
What changed?
When?
Was the action authorized?
```

------------------------------------------------------------------------

# Part 1 --- Threat Model

## 3. Protect Against

Consider:

``` text
stolen credentials
overprivileged applications
unauthorized administrators
network interception
certificate expiry
secret leakage
accidental destructive commands
cross-environment access
compromised workload identity
misconfigured firewall/security group
```

------------------------------------------------------------------------

# Part 2 --- Data Plane vs. Control Plane

## 4. Data Plane

The data plane is application access to Redis data and commands.

Examples:

``` text
GET
SET
HGET
HSET
XREADGROUP
```

## 5. Control Plane

The control plane manages Redis Enterprise itself.

Examples:

``` text
database creation
user/role administration
cluster configuration
backup configuration
certificate management
```

Use separate identities and permissions where practical.

------------------------------------------------------------------------

# Part 3 --- Identity Inventory

## 6. Required Inventory

Document every Redis-accessing identity:

``` text
application/service
human administrator
automation
backup process
monitoring
CI/CD
emergency/break-glass
```

Unknown identities are a security gap.

------------------------------------------------------------------------

# Part 4 --- Shared Credentials

## 7. Avoid

Do not use one shared production credential for every application.

Shared credentials make it difficult to:

``` text
revoke one service
attribute activity
apply least privilege
rotate safely
```

------------------------------------------------------------------------

# Part 5 --- Authentication

## 8. Purpose

Authentication verifies the credential presented for an identity. For a named Redis database user, check the username, credential source and target database. Password-only access uses the default user. Network location alone cannot establish an individual caller's identity.

------------------------------------------------------------------------

# Part 6 --- Authorization

## 9. Purpose

Authorization controls what an authenticated identity may do.

A valid identity should not automatically receive unrestricted Redis
access.

------------------------------------------------------------------------

# Part 7 --- Least Privilege

## 10. Principle

Grant only commands and key patterns required for the workload.

Example:

``` text
cache-reader:
    read cache keys

cache-writer:
    read/write cache keys

stream-consumer:
    stream commands on approved streams

administrator:
    separate administrative privileges
```

------------------------------------------------------------------------

# Part 8 --- Redis ACL Concepts

## 11. Users

Redis Software models data access through users, roles and named Redis ACLs. A role associates an ACL with the intended database. Review the effective access from all assigned roles and the database's default-user setting. A narrow named account provides little isolation if unrestricted default access remains available.

Check **Configuration → Access Control** for the actual database. Inventory unauthenticated access, password-only access and ACL-only access. Before moving to ACL-only, assign and test a working named user and verify a separate recovery path. For Active-Active, consult the release-specific default-password restrictions first. Disabling a password configured at creation can interfere with participant removal.

------------------------------------------------------------------------

# Part 9 --- ACL Discovery

## 12. Commands

Use an authorized management view to inspect role-to-database mappings. Where supported and already permitted, `ACL WHOAMI` reports the identity of the current connection. Do not grant application ACL administration for discovery. Avoid copying ACL listings into tickets because they can expose account details and credential hashes.

On Redis Software, manage ACLs through the Cluster Manager UI or REST API. Redis Software lists `ACL SETUSER` as unsupported. Keep standalone Redis Open Source user-management instructions separate.

------------------------------------------------------------------------

# Part 10 --- Command Categories

## 13. Authorization Design

Start with individually required commands. A category such as `+@read` can admit operations that expose more information or cost more than a single GET. Category coverage of module commands varies by database version. Check client startup commands, health checks and permission changes at upgrade time. Avoid broad grants to silence a single error.

------------------------------------------------------------------------

# Part 11 --- Dangerous Commands

## 14. Restrict

Application identities normally should not need
administrative/destructive capabilities such as:

`FLUSHDB` and `FLUSHALL`, CONFIG, ACL administration, shutdown/administrative operations

Exact restrictions depend on product architecture.

------------------------------------------------------------------------

# Part 12 --- Key Pattern Authorization

## 15. Namespace

In an ACL rule, `~orders:*` scopes the keys available to permitted commands. It cannot grant GET by itself. Redis Software documents separate read and write patterns such as `%R~orders:*` and `%W~orders:*` for database versions 7.2 and later. Verify the database engine version as well as the platform release.

Test each boundary with synthetic keys, including a similar but disallowed prefix. Review keyless commands separately. Chapter 29 covers naming conventions.

------------------------------------------------------------------------

# Part 13 --- Namespace Is Not Enough

## 16. Important

A naming convention by itself is not an access-control boundary.

Enforce permissions using supported authorization mechanisms.

------------------------------------------------------------------------

# Part 14 --- Pub/Sub Authorization

## 17. Channels

Pub/Sub channel patterns use the `&` prefix independently of key patterns. On supported versions, `resetchannels &orders:events:*` clears broad channel access before allowing that pattern. Grant only the required publish or subscribe commands. Review existing channel defaults and test allowed and denied channels independently. A key rule such as `~orders:*` cannot restrict the channel list.

------------------------------------------------------------------------

# Part 15 --- Redis Enterprise RBAC

## 18. Administrative Roles

For an application, define a data ACL, bind it to the intended database in a role, set **Management role** to **None**, and assign that role to the named service user. Check that no other assignment adds management or broader database rights. For an operator, separately review the minimum management privileges and whether any data access is needed. The predefined Full Access ACL is unsuitable for a narrowly scoped service.

------------------------------------------------------------------------

# Part 16 --- Role Separation

## 19. Example

Possible responsibilities:

``` text
platform administrator
database administrator
security administrator
read-only operator
application operator
auditor
```

Map actual Redis Enterprise roles/permissions according to the deployed
version.

------------------------------------------------------------------------

# Part 17 --- Human vs. Machine Identity

## 20. Separate

Do not reuse a human administrator's credential inside an application or
automation job.

Machine identities should have independent lifecycle and permissions.

------------------------------------------------------------------------

# Part 18 --- Production vs. Nonproduction

## 21. Isolation

Avoid credentials that work across:

``` text
development
staging
production
```

unless explicitly required and risk-reviewed.

Compromise of a test environment should not automatically grant
production access.

------------------------------------------------------------------------

# Part 19 --- TLS

## 22. Purpose

Enable TLS for the intended traffic path. In Redis Software, inspect database Configuration and its TLS settings. For client connections verify that **Clients and databases + Between databases** is selected where the release offers that choice. Database-to-database protection alone does not establish client TLS. Separately verify management endpoints and cross-cluster connections.

A change to the TLS setting applies to new connections. Recycle existing pools in controlled stages and verify fresh handshakes. Confirm enforcement from effective configuration and authorized tests before closing the change.

------------------------------------------------------------------------

# Part 20 --- Encryption Without Verification

## 23. Incomplete

A client that encrypts traffic but does not properly validate the server
certificate can remain vulnerable to impersonation.

Validate:

``` text
certificate chain
trusted CA
hostname/SAN
expiry
```

------------------------------------------------------------------------

# Part 21 --- Certificate Chain

## 24. Trust

A client typically validates:

``` text
server certificate
intermediate CA
trusted root CA
```

Missing trust-chain configuration can cause connection failures.

------------------------------------------------------------------------

# Part 22 --- Hostname Verification

## 25. Endpoint Identity

Use the DNS name configured by the application and verify its match against the certificate's subject alternative names (SANs). Server Name Indication (SNI) helps the endpoint select a certificate. The client still needs a hostname check. A DNS alias pointing to the right server can fail if the certificate does not cover that alias. Fix the endpoint or reissue the certificate.

------------------------------------------------------------------------

# Part 23 --- Certificate Expiration

## 26. Operational Risk

An expired certificate can create a Redis outage even when the database
is healthy.

Monitor certificate expiration proactively.

------------------------------------------------------------------------

# Part 24 --- Certificate Rotation

## 27. Lifecycle

Inventory the database proxy certificate separately from management and inter-cluster certificates. Record the endpoint, issuer, SANs, expiry, owner, trust distribution and supported replacement procedure. Validate the replacement chain and key pairing inside the approved certificate-management system. Never put private keys in diagnostic output.

Stage trust changes first. Rotate the intended service certificate, then establish fresh connections from representative clients to each endpoint. Verify the new identity, expiry and application operations. Pause rollout on a failed canary. Retire old trust only after migration and validation.

------------------------------------------------------------------------

# Part 25 --- CA Rotation

## 28. Overlap

Where architecture supports it, use a trust-overlap period:

``` text
clients trust old + new CA
server rotates
clients verified
old CA removed
```

Validate exact Redis Enterprise certificate procedures.

------------------------------------------------------------------------

# Part 26 --- Mutual TLS

## 29. mTLS

With mutual TLS the client validates the server and the server validates the client certificate. Configure the approved client certificate or issuing chain in Redis Software and verify any additional certificate checks. Protect the client private key in the approved store. Review which database identity and permissions apply after the handshake. A valid client certificate alone cannot establish the intended ACL scope.

For Replica Of deployments check the required syncer certificates before changing trust. Exercise client and server rotations separately, including fresh connections. Sections 47 and 52 use server-authenticated TLS with a named database user. They require a separate approved client-certificate configuration on mTLS-only endpoints.

------------------------------------------------------------------------

# Part 27 --- Secret Management

## 30. Do Not Hard-Code

Never store production Redis credentials directly in:

``` text
source code
Dockerfile
Git repository
public documentation
ticket
chat message
```

Use approved secret-management systems.

------------------------------------------------------------------------

# Part 28 --- Environment Variables

## 31. Caution

Environment variables are convenient but can be exposed through:

``` text
process inspection
debug output
crash dumps
misconfigured logging
```

Use the platform's supported secret-injection pattern and avoid logging
values.

------------------------------------------------------------------------

# Part 29 --- Kubernetes Secrets

## 32. Operational Model

Kubernetes Secret values represented in base64 are readily decoded. Restrict Secret access and workload creation, verify encryption at rest and use approved secret delivery. A running process using a Secret as an environment variable needs a restart to receive a changed value. Mounted Secret volumes can update asynchronously, but a subPath mount does not receive automatic updates. Verify that the application rereads the material and creates new connections.

------------------------------------------------------------------------

# Part 30 --- Cloud Secret Managers

## 33. Centralized Storage

Cloud secret-management services can provide:

``` text
access policy
encryption
rotation workflows
audit logs
```

Redis applications still need safe retrieval and reload behavior.

------------------------------------------------------------------------

# Part 31 --- Credential Rotation

## 34. Zero/Low-Downtime Goal

For planned rotation, use overlapping credentials only where supported. An alternative is a replacement named identity with the same reviewed database role. Deploy to one canary, verify fresh connections and allowed and denied operations, then migrate every consumer. Drain old connection pools, retire the old credential and confirm fresh access uses the new identity. Record the fate of existing sessions separately.

For suspected compromise, use section 101. Containment may need to precede migration.

------------------------------------------------------------------------

# Part 32 --- Rotation Evidence

## 35. Track

Record:

``` text
credential owner
creation date
last rotation
next rotation
applications using it
revocation procedure
```

------------------------------------------------------------------------

# Part 33 --- Secret Leakage

## 36. Incident

If a credential is exposed:

``` text
treat it as compromised
```

Do not merely delete the message/file and continue using the secret.

Rotate/revoke according to incident policy.

------------------------------------------------------------------------

# Part 34 --- Network Security

## 37. Reduce Exposure

Restrict Redis endpoints to required networks/workloads.

Avoid unnecessary public exposure.

------------------------------------------------------------------------

# Part 35 --- Firewall / Security Group

## 38. Allow Only Required Sources

Document:

``` text
source workload/network
destination Redis endpoint
port
protocol
business purpose
```

------------------------------------------------------------------------

# Part 36 --- Kubernetes Network Policy

## 39. Workload Isolation

Where applicable, network policy can restrict which namespaces/pods can
reach Redis.

Test policy behavior before relying on it.

------------------------------------------------------------------------

# Part 37 --- Private Connectivity

## 40. Preferred Where Required

Use supported private network paths when architecture/security policy
requires them.

Still use authentication and TLS.

Private networking does not replace identity.

------------------------------------------------------------------------

# Part 38 --- Administrative Interface

## 41. Higher Privilege

Redis Enterprise administrative APIs/UI deserve stronger protection than
application data endpoints.

Apply:

``` text
restricted network access
strong identity
RBAC
auditability
MFA/SSO where supported and configured
```

according to product and organizational controls.

------------------------------------------------------------------------

# Part 39 --- Automation Credentials

## 42. CI/CD

Automation that modifies Redis Enterprise should have only the
permissions needed for its workflow.

Do not use a full cluster-admin credential for routine database
deployment if narrower access is supported.

------------------------------------------------------------------------

# Part 40 --- Break-Glass Access

## 43. Emergency Identity

Break-glass access should be:

``` text
rare
protected
audited
tested
revocable
```

It should not become the everyday administrator account.

------------------------------------------------------------------------

# Part 41 --- Auditability

## 44. Questions

Collect management changes and database activity separately. Record the actor, source, database, event category, timestamp, result and approved change reference where available. Confirm which events the deployed release can actually emit.

Redis Software database auditing is disabled by default in the referenced documentation. Depending on the release and mode, it can report connection events and selected commands. Delivery is asynchronous and events can be lost if the destination fails or buffers overflow. Internal replication traffic is excluded. Check receiver health and gaps with a synthetic event and benchmark any command auditing before rollout. Restrict access to audit records and review payloads for sensitive data.

------------------------------------------------------------------------

# Part 42 --- Application Logging

## 45. Never Log Secrets

Do not log:

``` text
Redis password
authentication token
private key
full connection string containing credentials
```

Sanitize errors and configuration dumps.

------------------------------------------------------------------------

# Part 43 --- Connection Strings

## 46. Sensitive

Some connection URIs include credentials. Keep secrets out of example URLs and logs. Pass the approved host, port, username, CA file and protected credential separately. Review error reporting, tracing and diagnostic exports for accidental disclosure.

------------------------------------------------------------------------

# Part 44 --- TLS Client Example

## 47. Python

Use the [Chapter 11 connection helper](./11-ttl-expiration-cache-freshness-engineering.md) saved as `ttl_connection.py` with an approved redis-py version compatible with that helper and `NoPermissionError`. Configure `REDIS_HOST`, `REDIS_PORT`, `REDIS_USER` and `REDIS_CA` for the isolated lab. The helper requires an interactive password prompt, certificate verification, hostname checking and a successful PING. It disables transparent retries and sets finite socket timeouts.

Read sections 67–73 before executing. This single-use script combines their positive and negative tests. It writes one synthetic value with NX, then checks a denied key and a denied command. Use a fresh fixture for each run. Do not also run the manual write against the same fixture.

```python
from redis.exceptions import NoPermissionError
from ttl_connection import connect_approved


def require_denial(operation):
    try:
        operation()
    except NoPermissionError:
        return
    raise RuntimeError("expected an ACL denial")


def check(client):
    allowed = "tutorial:chapter38:allowed:test"
    if client.set(allowed, b"1", nx=True) is not True:
        raise RuntimeError("fixture collision or unconfirmed write")
    if client.get(allowed) != b"1":
        raise RuntimeError("allowed read failed")
    require_denial(lambda: client.get("tutorial:chapter38:other:key"))
    require_denial(lambda: client.exists(allowed))


def main():
    client = connect_approved("DISPOSABLE CH38 LIMITED USER")
    try:
        check(client)
    finally:
        client.close()
    print("Allowed operations and both ACL denials confirmed")


if __name__ == "__main__":
    main()
```

Only the expected permission exception counts as a denial. A nil reply, unsupported command, timeout, failed authentication or transport error must not produce a pass. Stop on any unexpected outcome and retain only sanitized evidence. PING success alone proves neither the authenticated username nor policy enforcement.

------------------------------------------------------------------------

# Part 45 --- Verification Must Stay Enabled

## 48. Anti-Pattern

Do not "fix" certificate errors with production settings equivalent to:

``` text
verify = false
```

Find and correct:

``` text
CA trust
hostname
certificate chain
expiry
```

------------------------------------------------------------------------

# Part 46 --- Authentication Failure

## 49. Common Causes

``` text
wrong username
wrong password
expired/rotated secret
disabled user
wrong database/endpoint
client using old secret
```

------------------------------------------------------------------------

# Part 47 --- Authorization Failure

## 50. Different From Authentication

A user may authenticate successfully but receive an error because a
command/key/channel is not permitted.

Troubleshoot identity and permission separately.

------------------------------------------------------------------------

# Part 48 --- TLS Failure

## 51. Common Causes

``` text
expired certificate
hostname mismatch
unknown CA
missing intermediate
wrong port
TLS disabled on one side
protocol/cipher incompatibility
client clock problems
```

------------------------------------------------------------------------

# Part 49 --- Certificate Inspection

## 52. OpenSSL

Use Bash, GNU timeout and OpenSSL 3 on an approved host against one known DNS endpoint. Set the three connection variables from section 47 using the actual TLS port and a readable PEM CA bundle. This check sends no Redis credentials. It uses the normal server-authenticated TLS profile. For mutual TLS use the approved certificate-aware diagnostic workflow.

```bash
#!/usr/bin/env bash
set -euo pipefail
: "${REDIS_HOST:?approved DNS name required}"
: "${REDIS_PORT:?TLS port required}"
: "${REDIS_CA:?CA bundle path required}"
[[ "$REDIS_HOST" =~ ^[A-Za-z0-9][A-Za-z0-9.-]*$ ]] || exit 2
[[ "$REDIS_PORT" =~ ^[1-9][0-9]{0,4}$ ]] || exit 2
(( REDIS_PORT <= 65535 )) || exit 2
[[ -f "$REDIS_CA" && -r "$REDIS_CA" ]] || exit 2
umask 077
work=$(mktemp -d)
trap 'rm -f -- "$work/peer.pem"; rmdir -- "$work"' EXIT
timeout 10s openssl s_client \
  -connect "$REDIS_HOST:$REDIS_PORT" -servername "$REDIS_HOST" \
  -CAfile "$REDIS_CA" -no-CApath -no-CAstore \
  -verify_hostname "$REDIS_HOST" -verify_return_error -showcerts \
  </dev/null >"$work/peer.pem"
openssl x509 -in "$work/peer.pem" -noout -subject -issuer \
  -ext subjectAltName -dates -checkend 2592000
```

The command supplies SNI, checks the DNS identity and aborts on certificate verification failure. It preserves diagnostic errors and parses the leaf certificate only after the TLS command succeeds. Review the SAN list for the intended DNS identity. Keep diagnostics restricted. A timeout, missing SAN, failed handshake or unparseable certificate needs investigation.

------------------------------------------------------------------------

# Part 50 --- Expiration Check

## 53. Example

Section 52 checks whether the leaf expires within 2,592,000 seconds (30 days). A nonzero exit needs investigation. Distinguish the warning threshold from a failed TLS handshake using the failing step and diagnostic message. A near-expiry certificate can still complete a valid handshake today.

Independently inventory intermediate, root and client certificate expiry. A successful leaf check neither predicts renewal of the whole chain nor proves what each application trust store accepts.

------------------------------------------------------------------------

# Part 51 --- Secret Rotation and Pools

## 54. Existing Connections

Connection pools can keep authenticated connections alive while new
connections use updated credentials.

Rotation testing must include:

``` text
existing connections
new connections
pod/process restart
connection pool recycle
```

------------------------------------------------------------------------

# Part 52 --- Rotation Rollback

## 55. Plan

For routine changes, establish the rollback window and canary error limit before migration. Roll back only to a still-approved, uncompromised credential. After revocation, use a fresh replacement. Never re-enable a leaked credential to restore availability.

------------------------------------------------------------------------

# Part 53 --- Certificate Rotation and Pools

## 56. Reconnection

Long-lived connections may not immediately exercise the new certificate.

Force controlled reconnects in a test environment to validate the new
trust chain.

------------------------------------------------------------------------

# Part 54 --- ACL Change Risk

## 57. Production Outage

Removing a command or key permission can break an application
immediately.

Test permission changes against actual application command inventory.

------------------------------------------------------------------------

# Part 55 --- Command Inventory

## 58. Build

Record:

``` text
service
identity
key patterns
Redis types
commands
Pub/Sub channels
admin operations
```

Use this to design least privilege.

------------------------------------------------------------------------

# Part 56 --- Permission Drift

## 59. Detect

Compare intended policy with actual configuration periodically.

Watch for:

``` text
new broad permissions
unused users
old credentials
unexpected administrators
cross-environment access
```

------------------------------------------------------------------------

# Part 57 --- Dormant Accounts

## 60. Remove

Disable/revoke identities no longer required.

Do not keep old accounts indefinitely "just in case."

------------------------------------------------------------------------

# Part 58 --- Ownership

## 61. Every Identity Needs an Owner

Record:

``` text
identity
owner
purpose
environment
permissions
rotation
expiration
```

Orphaned credentials are operational risk.

------------------------------------------------------------------------

# Part 59 --- Monitoring

## 62. Authentication Metrics

Where available, monitor:

``` text
authentication failures
connection failures
unexpected source networks
disabled-user attempts
```

------------------------------------------------------------------------

## 63. Authorization Metrics

Monitor or log repeated denied commands/access attempts where supported.

Distinguish:

``` text
application misconfiguration
security event
```

------------------------------------------------------------------------

## 64. TLS Metrics

Track:

``` text
certificate expiration
TLS handshake failures
certificate verification failures
```

------------------------------------------------------------------------

## 65. Administrative Changes

Monitor important control-plane changes:

``` text
users
roles
database configuration
certificates
network/security settings
backup configuration
```

according to available audit capabilities.

------------------------------------------------------------------------

# Part 60 --- Alerting

## 66. Examples

Alert on:

``` text
certificate nearing expiration
sudden authentication-failure spike
unexpected privileged user creation
backup/security configuration change
repeated administrative login failure
security monitoring pipeline failure
```

Tune to avoid alert fatigue.

------------------------------------------------------------------------

# Part 61 --- Hands-On Lab

## 67. Safety

Use a fresh, isolated standard Redis Software database with server-authenticated TLS, a named limited user and a separate lab administrator. Confirm release, database ID, endpoint, trust source, permitted changes, recovery access and rollback before starting. Use synthetic values only. Keep the lab unreachable from production applications. Change one control at a time and restore the baseline before each new test. Stop on unexpected access or loss of the recovery path.

------------------------------------------------------------------------

# Part 62 --- Baseline Identity

## 68. Discover

Verify the database ID and username in the approved role mapping and correlate the session with authorized connection telemetry where available. Use ACL WHOAMI only if already permitted. The limited role below does not need that command. Check the default user and other roles for unintended access before testing.

------------------------------------------------------------------------

# Part 63 --- Lab Namespace

## 69. Create

Use the lab fixture owner to create two synthetic strings in a verified TLS session. Require OK from both commands. Stop on collision. Keep `tutorial:chapter38:allowed:test` absent for the limited user.

```redis
SET tutorial:chapter38:allowed:key fixture NX
SET tutorial:chapter38:other:key fixture NX
```

Confirm both values through the fixture owner. Knowing that the second key exists makes the negative read meaningful.

------------------------------------------------------------------------

# Part 64 --- Least-Privilege User Lab

## 70. Concept

In Cluster Manager open **Access Control → Roles → Data ACLs**. Create a fresh named ACL using the following rule on a compatible database. This is ACL rule text for the editor.

```text
-@all +ping +get +set ~tutorial:chapter38:allowed:* resetchannels
```

Bind it only to the lab database in a new role with Management role None. Assign the role to a dedicated lab user with no other grants. Check the saved policy and effective permissions. If a client requires additional startup commands, identify them and review the smallest necessary change before proceeding. Keep EXISTS outside the allowlist for the command denial test.

This rule permits SET including replacement of existing values within the prefix. The client requests NX and Redis enforces that condition for the individual write. The ACL does not enforce create-only access.

------------------------------------------------------------------------

# Part 65 --- Positive Test

## 71. Expected

Choose the automated path in section 47 or the following manual sequence with the same restricted identity. In the manual path require PONG, OK and the exact string 1, in order.

```redis
PING
SET tutorial:chapter38:allowed:test 1 NX
GET tutorial:chapter38:allowed:test
```

On a missing reply, stop and reconcile the fixture through the lab owner before a new run.

------------------------------------------------------------------------

# Part 66 --- Negative Key Test

## 72. Expected Denial

In the same limited-user session, issue `GET tutorial:chapter38:other:key`. Expect NOPERM for the key. GET already succeeded on the permitted prefix, isolating the key restriction. A returned value indicates unexpected access. A nil result is also a failed denial test.

------------------------------------------------------------------------

# Part 67 --- Negative Command Test

## 73. Expected Denial

Issue `EXISTS tutorial:chapter38:allowed:test` as the limited user. Require NOPERM for the command. The prefix is allowed and the key is known to exist. Either integer reply means the command was permitted. Avoid destructive commands in permission tests.

------------------------------------------------------------------------

# Part 68 --- TLS Validation Lab

## 74. Verify

Run section 52 with the known-good bundle and verify the DNS SAN, issuer and expiry. Then use a fresh application session and the section 71–73 checks. Record the TLS result, identity mapping and authorization evidence separately. Restore a successful baseline after each negative control.

------------------------------------------------------------------------

# Part 69 --- Wrong CA Test

## 75. Expected Failure

Use a temporary TLS fixture whose certificate is issued by a private lab CA. Repeat section 52 with a different, valid CA bundle that cannot validate the fixture. Require a certificate trust error. A missing file, refused connection or timeout is inconclusive. Restore the correct CA and confirm success. For a client library, account for any additional system trust roots before interpreting the result.

------------------------------------------------------------------------

# Part 70 --- Wrong Hostname Test

## 76. Expected Failure

On a controlled local fixture, keep the endpoint and trusted issuer fixed and present a certificate whose SAN excludes the test DNS name. Require a hostname verification error. Restore the matching certificate and retest. Do not redirect application traffic to unrelated hosts or alter shared DNS.

------------------------------------------------------------------------

# Part 71 --- Credential Rotation Lab

## 77. Procedure

1. Record the lab identity and secret version reference. Confirm recovery access.
2. Provision a replacement through the supported workflow with the reviewed role.
3. Reconnect one canary and repeat the positive and negative tests on fresh fixtures.
4. Migrate remaining clients and recycle their pools. Verify all expected consumers.
5. Retire the old identity or credential. Confirm revocation in the management view and verify the expected rejection on a controlled fresh lab connection.
6. Verify new sessions and application behavior. Check existing sessions separately and record time to containment.

------------------------------------------------------------------------

# Part 72 --- Connection Pool Rotation Lab

## 78. Validate

Test:

``` text
existing pooled connection
new pooled connection
process restart
old credential revoked
```

Ensure the application does not depend indefinitely on old authenticated
sockets.

------------------------------------------------------------------------

# Part 73 --- Certificate Rotation Lab

## 79. Procedure

Using the supported lab workflow:

1.  inventory current certificate;
2.  prepare new certificate/trust;
3.  update clients if CA changes;
4.  rotate endpoint certificate;
5.  reconnect clients;
6.  verify certificate identity;
7.  verify application operations;
8.  retire old trust only after validation.

------------------------------------------------------------------------

# Part 74 --- Secret Leak Drill

## 80. Simulate

Simulate exposure by marking a synthetic credential compromised in the drill record. Never disclose the value. Follow section 101 and measure time to containment, replacement and confirmed revocation. Verify that logs and evidence contain only secret version references.

------------------------------------------------------------------------

# Part 75 --- Network Denial Lab

## 81. Disposable Environment

Use an isolated test workload and an automatically expiring lab policy scoped to its database route. Preserve an independent administrative path. Verify a fresh connection from the blocked workload fails at the network layer while the approved control workload still connects. Restore the policy, verify the baseline and record telemetry. Existing pooled sockets are inadequate evidence.

------------------------------------------------------------------------

# Part 76 --- Failure Injection

## 82. Failure 1 --- Wrong Password

Verify authentication failure is clear and does not expose the secret in
logs.

## 83. Failure 2 --- Disabled User

Disable a disposable user and verify new access fails.

## 84. Failure 3 --- Missing Key Permission

Remove access to a lab key namespace and verify authorization failure.

## 85. Failure 4 --- Missing Command Permission

Remove one required safe command and observe application failure mode.

## 86. Failure 5 --- Wrong CA

Verify TLS trust failure.

## 87. Failure 6 --- Hostname Mismatch

Verify hostname validation failure.

## 88. Failure 7 --- Certificate Expiry Scenario

Use a controlled test certificate or simulated expiration alert to
validate monitoring/runbook response.

## 89. Failure 8 --- Credential Rotation With Old Client

Leave one test client on the old credential, revoke it, and verify
monitoring identifies the failure.

## 90. Failure 9 --- Network Rule Denial

Block the test client at the network layer and distinguish it from
authentication failure.

## 91. Failure 10 --- Exposed Credential

Run the disposable credential-compromise rotation procedure and measure
revocation time.

------------------------------------------------------------------------

# Part 77 --- Troubleshooting

## 92. Cannot Connect

Separate layers:

``` text
DNS
network
port
TLS
authentication
authorization
Redis health
```

Do not rotate credentials before proving authentication is the failing
layer.

------------------------------------------------------------------------

## 93. `NOAUTH` / Authentication Error

NOAUTH typically means the connection has not authenticated. WRONGPASS indicates that the supplied credentials were rejected or the user is disabled. Check the intended endpoint, named versus default user, identity status, secret version and application reload. Use protected configuration references. Avoid repeated retries and never log the credential.

------------------------------------------------------------------------

## 94. Permission Denied

NOPERM indicates a permission failure. Identify whether the denied operation involved a command, key or channel. Compare the assigned roles, database binding, ACL rule order and recent changes. Reproduce with the smallest synthetic example and compare with a permitted control. An unsupported command or a missing key is a different result.

------------------------------------------------------------------------

## 95. TLS Handshake Failure

Check:

``` text
TLS endpoint/port
CA trust
certificate chain
hostname
expiry
client/server protocol compatibility
system clock
```

------------------------------------------------------------------------

## 96. Works on One Pod but Not Another

Compare:

``` text
secret version
mounted secret
environment
CA bundle
DNS
network policy
application version
connection pool state
```

------------------------------------------------------------------------

## 97. Rotation Broke Application

Check:

``` text
which clients migrated
old credential revocation time
connection pools
secret reload
deployment rollout
rollback credential availability
```

------------------------------------------------------------------------

## 98. Certificate Rotation Broke Clients

Check:

``` text
new certificate SAN
new issuer
client trust bundle
intermediate certificates
long-lived connections
endpoint
```

------------------------------------------------------------------------

## 99. Unexpected Privileged Access

Treat as a security issue.

Capture evidence before changing state where incident policy requires
it, then revoke/restrict access through the approved response process.

------------------------------------------------------------------------

# Part 78 --- Production Runbooks

## 100. Runbook --- Authentication Failure Spike

``` text
1. Confirm affected applications.
2. Identify failing identity.
3. Check recent secret/user changes.
4. Check secret-store availability.
5. Check application secret version.
6. Avoid exposing credentials in logs.
7. Restore correct identity/secret.
8. Verify new connections.
9. Monitor failure rate.
10. Review whether activity was malicious.
```

------------------------------------------------------------------------

## 101. Runbook --- Credential Compromise

1. Activate the incident process and identify the affected principal and scope.
2. Contain suspected misuse promptly. Revoke or restrict the credential under incident authority and address existing sessions through supported controls.
3. Preserve restricted evidence and establish which applications and automation were affected.
4. Issue a separate replacement with reviewed privileges through the secret manager.
5. Deploy to legitimate clients, recycle pools and verify service and authorization.
6. Confirm revocation, check for ongoing access and assess data or configuration changes.
7. Remove leaked copies under evidence-retention rules and document the exposure window, containment time and follow-up owner.

------------------------------------------------------------------------

## 102. Runbook --- Certificate Expiration / Rotation

``` text
1. Confirm affected certificate.
2. Check expiration and SANs.
3. Prepare approved replacement.
4. Validate trust chain.
5. Update client trust if required.
6. Rotate through supported procedure.
7. Force controlled reconnect tests.
8. Validate application traffic.
9. Retire old certificate/trust safely.
10. Update expiration monitoring.
```

------------------------------------------------------------------------

## 103. Runbook --- Authorization Regression

``` text
1. Identify affected identity.
2. Record the denied command and redacted key pattern.
3. Compare intended policy.
4. Check recent ACL/RBAC changes.
5. Restore minimum required permission.
6. Validate application flow.
7. Confirm no broad privilege was added.
8. Test negative access.
9. Update command inventory.
10. Record change evidence.
```

------------------------------------------------------------------------

## 104. Runbook --- Suspected Unauthorized Access

``` text
1. Follow security incident process.
2. Preserve relevant evidence.
3. Identify source identity/network.
4. Determine commands/actions performed.
5. Contain/revoke access.
6. Rotate affected credentials.
7. Validate Redis data/configuration.
8. Review backup/recovery need.
9. Monitor for continued attempts.
10. Complete security remediation.
```

------------------------------------------------------------------------

# Part 79 --- Security Design Template

## 105. Fields

``` text
Database:
Environment:
Owner:
Data classification:
Application identities:
Human identities:
Automation identities:
Authentication method:
Authorization model:
Allowed key patterns:
Allowed commands:
Pub/Sub channels:
Administrative roles:
TLS required:
CA:
Certificate owner:
Certificate expiration:
Rotation process:
Secret store:
Credential rotation:
Network sources:
Redis endpoint exposure:
Audit source:
Break-glass identity:
Last access review:
Last rotation test:
Last TLS test:
Runbook:
```

------------------------------------------------------------------------

# Part 80 --- Identity Inventory Template

## 106. Table

| Identity | Type | Owner | Scope | Rotation evidence |
| --- | --- | --- | --- | --- |
| orders-api | Service | Orders team | Named database and allowed cache prefix | Secret version and pool refresh date |
| redis-operator | Human | Platform team | Reviewed management role | Identity provider review and session policy |
| backup-job | Automation | Platform team | Approved backup operation | Workload identity or credential renewal record |

Replace the examples with actual identity references, environment, reviewer and due date. Record no passwords or private keys.

------------------------------------------------------------------------

# Part 81 --- Access Review

## 107. Questions

For every identity:

``` text
Is it still used?
Does it have an owner?
Are permissions still required?
Can permissions be reduced?
Is rotation current?
Does it cross environments?
```

------------------------------------------------------------------------

# Part 82 --- TLS Review

## 108. Questions

``` text
Is TLS mandatory?
Do clients validate the CA?
Is hostname verification enabled?
When does the certificate expire?
Who owns rotation?
Has rotation been tested?
Are old trust anchors removed?
```

------------------------------------------------------------------------

# Part 83 --- Secret Review

## 109. Questions

``` text
Where is the secret stored?
Who can read it?
How is it injected?
Can it appear in logs?
How is it rotated?
How quickly can it be revoked?
```

------------------------------------------------------------------------

# Part 84 --- Network Review

## 110. Questions

``` text
Is Redis publicly reachable?
Which workloads can connect?
Are firewall/security-group rules minimal?
Are Kubernetes policies present where required?
Are admin endpoints more restricted?
```

------------------------------------------------------------------------

# Part 85 --- Production Acceptance Checklist

## 111. Security Engineering

-   [ ] Data classification documented.
-   [ ] Data-plane identities inventoried.
-   [ ] Control-plane identities inventoried.
-   [ ] Every identity has an owner.
-   [ ] Shared credentials minimized.
-   [ ] Production/nonproduction credentials separated.
-   [ ] Human/machine credentials separated.
-   [ ] Least privilege implemented.
-   [ ] Application command inventory completed.
-   [ ] Key-pattern access reviewed.
-   [ ] Pub/Sub channel access reviewed where applicable.
-   [ ] Administrative/destructive commands restricted.
-   [ ] Redis Enterprise RBAC reviewed.
-   [ ] Dormant users removed.
-   [ ] TLS required where policy requires.
-   [ ] CA validation enabled.
-   [ ] Hostname verification enabled.
-   [ ] Certificate expiration monitored.
-   [ ] Certificate rotation tested.
-   [ ] Credential rotation tested.
-   [ ] Connection-pool rotation behavior tested.
-   [ ] Secrets stored in approved system.
-   [ ] Secrets excluded from source control.
-   [ ] Secrets excluded from logs.
-   [ ] Network exposure minimized.
-   [ ] Administrative endpoint restricted.
-   [ ] Break-glass process documented.
-   [ ] Audit/security telemetry reviewed.
-   [ ] Authentication failures monitored.
-   [ ] Security runbooks validated.
-   [ ] Access review scheduled.

------------------------------------------------------------------------

# Knowledge Validation

## 112. Questions

1.  What is the difference between authentication and authorization?
2.  What is the Redis data plane?
3.  What is the Redis Enterprise control plane?
4.  Why should application and administrator identities be separate?
5.  Why are shared credentials risky?
6.  What does least privilege mean for Redis?
7.  Why are key naming conventions useful for authorization?
8.  Why is a namespace not itself a security boundary?
9.  What do Redis ACLs control?
10. Why should destructive/admin commands be restricted?
11. What is Redis Enterprise RBAC used for?
12. What does TLS protect?
13. Why is encryption without certificate verification insufficient?
14. What is hostname verification?
15. Why is certificate expiration an availability risk?
16. Why is CA rotation often performed with trust overlap?
17. What is mTLS?
18. Why should Redis credentials not be hard-coded?
19. Why can environment variables still expose secrets?
20. Why must credential rotation include connection-pool behavior?
21. What should happen after a secret leak?
22. Why does private networking not replace authentication?
23. Why should administrative interfaces be more restricted?
24. What is break-glass access?
25. Why must logs exclude connection credentials?
26. How do you distinguish network, TLS, authentication, and
    authorization failures?
27. Why should ACL changes be tested against command inventory?
28. Why should unused identities be removed?
29. Which security events should be monitored?
30. What must pass before Redis security is production-ready?

------------------------------------------------------------------------

# Hands-On Acceptance Checklist

## 113. Lab Completion

Attach evidence for each live result. Keep local TLS fixtures, mock tests, simulations and deferred exercises separate from live Redis checks.

-   [ ] Identified current lab identity.
-   [ ] Created Chapter 38 namespace.
-   [ ] Created disposable least-privilege identity.
-   [ ] Verified allowed operation.
-   [ ] Verified unauthorized key denial.
-   [ ] Verified unauthorized command denial.
-   [ ] Connected with validated TLS.
-   [ ] Tested wrong CA.
-   [ ] Tested hostname mismatch.
-   [ ] Rotated disposable credential.
-   [ ] Verified old credential revocation.
-   [ ] Tested connection-pool behavior.
-   [ ] Rotated lab certificate/trust where supported.
-   [ ] Ran secret-leak drill.
-   [ ] Tested network denial.
-   [ ] Completed ten failure scenarios.
-   [ ] Completed troubleshooting.
-   [ ] Reviewed five security runbooks.
-   [ ] Completed identity inventory.
-   [ ] Completed TLS review.
-   [ ] Completed secret review.
-   [ ] Completed network review.
-   [ ] Completed production acceptance checklist.

------------------------------------------------------------------------

# 114. Lab Cleanup

Close test clients, remove temporary fault conditions and verify baseline connectivity. Retire the dedicated database, roles, identities and temporary trust material using the approved lab inventory. Confirm no shared resource depends on them. Preserve sanitized evidence and stop if ownership is unclear. Avoid broad key deletion or granting cleanup permissions to the limited user.

------------------------------------------------------------------------

# 115. Key Takeaways

1.  Redis security requires identity, authentication, authorization,
    TLS, network controls, secrets, auditability, and lifecycle
    management.
2.  Data-plane and control-plane access should be treated separately.
3.  Every Redis identity should have an owner and purpose.
4.  Shared credentials weaken revocation, attribution, and least
    privilege.
5.  Human and machine identities should not be reused interchangeably.
6.  Production and nonproduction credentials should be isolated.
7.  Redis ACL concepts support command/key/channel restrictions.
8.  Redis Enterprise RBAC should limit administrative access.
9.  Application identities normally should not receive destructive
    administrative commands.
10. Key namespaces help authorization design but are not security
    boundaries by themselves.
11. TLS protects data in transit only when trust validation is correctly
    configured.
12. Hostname verification should remain enabled.
13. Certificate expiration is both a security and availability risk.
14. Certificate and CA rotation must be tested before emergency expiry.
15. Production secrets should never be committed to source code.
16. Secret rotation must include long-lived connections and connection
    pools.
17. Exposed credentials should be treated as compromised and revoked.
18. Private networking reduces exposure but does not replace
    authentication.
19. Administrative interfaces deserve stronger network and identity
    controls.
20. Break-glass access should be exceptional, protected, audited, and
    tested.
21. Logs and diagnostics must not expose credentials.
22. Troubleshooting should isolate network, TLS, authentication,
    authorization, and Redis health layers.
23. Permission changes can cause outages and should be tested against
    real command inventories.
24. Security monitoring should cover authentication, TLS, privileged
    access, and configuration changes.
25. Production readiness requires tested least privilege, rotation, TLS
    verification, network isolation, monitoring, and incident runbooks.

------------------------------------------------------------------------

# 116. References

Check the database engine, Redis Software release, client library and diagnostic tooling against these references.

- [Redis Software TLS and mutual TLS](https://redis.io/docs/latest/operate/rs/security/encryption/tls/enable-tls/)
- [Database auditing and delivery limitations](https://redis.io/docs/latest/operate/rs/security/audit-events/)
- [Default user access](https://redis.io/docs/latest/operate/rs/security/access-control/manage-users/default-user/)
- [Redis Software ACL syntax and command support](https://redis.io/docs/latest/operate/rs/security/access-control/redis-acl-overview/)
- [Database-only roles](https://redis.io/docs/latest/operate/rs/security/access-control/create-db-roles/)
- [Redis Software security practices](https://redis.io/docs/latest/operate/rs/security/recommended-security-practices/)
- [Redis Open Source ACL rules](https://redis.io/docs/latest/operate/oss_and_stack/management/security/acl/)
- [OpenSSL s_client verification](https://docs.openssl.org/3.0/man1/openssl-s_client/)
- [OpenSSL x509 expiration checks](https://docs.openssl.org/3.0/man1/openssl-x509/)
- [redis-py connection parameters](https://redis.readthedocs.io/en/stable/connections.html)
- [Kubernetes Secret delivery and updates](https://kubernetes.io/docs/concepts/configuration/secret/)
- [redis-py exceptions](https://redis.readthedocs.io/en/stable/exceptions.html)

------------------------------------------------------------------------

# Next Chapter

[Chapter 39 — Redis Enterprise Observability, Metrics, Alerting & SLO Engineering](39-redis-enterprise-observability-metrics-alerting-slo-engineering.md)

Chapter 39 will cover:

-   observability architecture
-   database metrics
-   node metrics
-   shard metrics
-   latency
-   throughput
-   memory
-   eviction
-   replication
-   persistence
-   connections
-   hot-key indicators
-   Prometheus/Grafana integration
-   alert design
-   SLI/SLO definitions
-   saturation
-   dashboards
-   incident correlation
-   failure injection
-   troubleshooting
-   production monitoring runbooks
-   acceptance validation
