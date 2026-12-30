# Chapter 070 — DNS, TLS, authentication and authorization errors

[Previous · 069](069-producer-errors-and-consumer-stalls.md) · [Master contents](MASTER-TOC.md#part-12) · Part 12 · Troubleshooting and incident response

**60 minutes** · [Python 3.11+ diagnostic exercise](connection-triage.py) · No Kafka cluster or credentials required

## 1. Identify the failing connection · 5 minutes

An order consumer starts after a deployment. It retrieves Kafka metadata, then fails to join its group. The first suggestion is to rotate the password. What evidence would justify that change?

A client can contact one broker successfully and fail when connecting to another. Keep the endpoint, connection attempt and requested operation together. This lesson uses a Java client configured for `SASL_SSL`, server certificate verification and SASL/SCRAM authentication. It assumes no client certificate is required. All names and traces are synthetic.

By the end you should be able to classify four failures, identify what remains unknown and select a recovery check that tests the affected operation.

## 2. Follow one connection · 10 minutes

The client starts with `bootstrap.servers=seed.example.invalid:9093`. After connecting, it discovers broker endpoints through metadata. Group coordinator discovery uses a separate `FindCoordinator` request. The broker answering that request can differ from the coordinator it returns. For this exercise the group coordinator is broker 2, advertised as `b2.example.invalid:9093`. The names use the reserved `.invalid` suffix for illustration. Do not try to contact them.

| Stage | Question | Useful evidence |
| --- | --- | --- |
| Name resolution | Can this workload translate the broker name into an address? | Resolver outcome for the exact advertised name |
| TCP | Can the workload establish a connection to that address and port? | Connection result from the same runtime and network path |
| TLS | Does the client establish a secure session and verify the server identity? | Handshake outcome, certificate chain and hostname check |
| SASL | Does the broker accept the client's identity? | Mechanism and authentication result for this connection |
| Authorization | May that identity perform the requested operation on this resource? | Principal, resource type, resource name, operation and decision |

**Authentication** establishes who is making the request. **Authorization** determines what that identity can do. In this example TLS verifies the server and SASL authenticates the client. With mutual TLS, a client certificate can also establish client identity.

The table is a troubleshooting model. Kafka can perform several requests over a connection and check permissions repeatedly. A successful topic operation does not establish group access.

## 3. Work through four independent incidents · 20 minutes

For each trace, write down the last confirmed success, the first failure, the next owner and the smallest useful verification. Treat the snippets as shortened observations from separate incidents.

### A. The bootstrap connection succeeds, then a broker name fails

```text
09:00:00  seed  metadata received
09:00:01  b2    java.net.UnknownHostException: b2.example.invalid
```

**Finding** — Name resolution failed for the advertised broker. The metadata result belongs to the seed connection. It proves nothing about resolution of b2.

Compare the broker address returned in metadata with the intended listener for this client network. Kafka's `listeners` defines where the broker listens. `advertised.listeners` controls the endpoints published for clients to use. A service may publish an internal name that an external workload cannot resolve.

Ask the platform owner to compare the affected workload's resolver configuration and DNS view with a working instance in the same environment. An incorrect advertised name, a missing record or a resolver outage are all possible. Verify the corrected endpoint from the affected runtime and repeat coordinator discovery. A successful lookup from an engineer's laptop is insufficient.

### B. TCP succeeds, then the server name fails verification

```text
09:10:00  b2    connection established
09:10:01  b2    SSLHandshakeException
                 certificate name check failed for b2.example.invalid
```

**Finding** — The nested cause identifies a TLS hostname mismatch. The error alone does not identify the names covered. Assume a separate certificate inspection confirms the presented leaf covers only the seed name. A trusted issuer alone cannot establish that the certificate belongs to b2.

Have the certificate and platform owners compare the advertised hostname with the DNS names in the certificate's Subject Alternative Name (SAN) extension. Check which certificate the listener or TLS proxy actually presents. A trust-chain failure, expired certificate or incompatible protocol would require different evidence. The Java TLS layer can report `SSLHandshakeException`. Kafka can surface `SslAuthenticationException` with a nested cause. Inspect that cause before changing a truststore. A `GroupAuthorizationException` instead identifies a group permission check, as in D.

Correct the endpoint or certificate through the managed deployment procedure. Keep hostname verification and trust validation enabled. Verify a new connection to the affected broker using the application's normal trust configuration.

### C. TLS succeeds, then SASL authentication fails

```text
09:20:00  b2    TLS server verification passed
09:20:01  b2    SaslAuthenticationException
                 SCRAM-SHA-512 authentication failed
```

**Finding** — The broker rejected the authentication attempt. The trace does not identify which credential or configuration is wrong.

Compare the intended identity, listener, enabled SASL mechanism and deployed secret version with the release record. A deployment can reference the expected secret while a running process still uses an earlier version. Ask the identity owner to correlate the failure with rotation history and broker-side authentication events. Record version references only. Keep passwords, tokens, private keys and JAAS configuration out of tickets.

Verify that a fresh application connection authenticates as the expected principal. Then repeat the original group operation. Changing topic permissions cannot resolve a failed SCRAM exchange.

### D. Authentication succeeds, then the group operation is denied

```text
09:30:00  b2    SASL accepted User:orders-reader
09:30:01  b2    GroupAuthorizationException
                 group=orders-status-v2
```

**Finding** — The request reached group authorization. In this example b2 handled the request. A group denial can also occur during coordinator discovery, before the client connects to the coordinator. Check the request type before reporting a failed join. The release changed the configured group from `orders-status` to `orders-status-v2`. The access review shows an existing literal grant for the original group only.

First ask the application owner whether the new group was intentional. A different group has independent committed positions. When it has no valid position, the configured offset reset policy affects startup. Granting access without checking that decision can lead to unexpected replay or skipped history.

For Kafka's standard ACL authorizer, review the effective principal, host, operation, resource type and matching patterns, including applicable denies. A typical consumer needs topic read access and group read access. A `TopicAuthorizationException` directs attention to the topic instead. If the new group is approved, have the access owner review the narrow permission required and agree on the starting position. Avoid broad wildcard grants.

Verify that the intended workload can join the approved group and process a synthetic event in isolation. Confirm the downstream result and expected committed position before resuming normal traffic.

## 4. Test the classification · 15 minutes

Download [connection-triage.py](connection-triage.py) and run it from its directory. On Windows with the Python 3.11 launcher use `py -3.11 connection-triage.py`.

```bash
python3 connection-triage.py
```

Expected output

```text
A | name resolution
B | TLS handshake
C | SASL authentication
D | group authorization
```

Each input contains an ordered tuple of confirmed stages and a short exception class name. The script assumes one endpoint and one attempt per row. It performs no DNS lookups, certificate checks or login attempts. It is a worksheet for normalized observations. Real logs often omit successful steps, so the worksheet asks for more evidence when a step is missing.

Try these edits one at a time in a local copy.

| Edit | Expected result | Reason |
| --- | --- | --- |
| Replace D's exception with `TopicAuthorizationException` | topic authorization | The resource type changes |
| Remove `"TLS"` from the end of C's successful stages | incomplete | Earlier evidence is missing from the exercise record |
| Give A the successful stages `("resolution", "TCP")` | conflict | A successful connection may have been copied from the seed trace |
| Replace B's exception with `TimeoutException` | unresolved | A generic timeout alone cannot identify the failed stage |

**Boundary question** — DNS succeeds but the TCP connection is refused. Which of the four incidents applies? None. Investigate the intended listener, port and network path before attributing the failure to TLS or credentials. The exercise deliberately leaves unfamiliar errors unresolved.

## 5. Send a decision to the incident commander · 10 minutes

Use D to draft an internal update. State what is affected, the evidence, who owns the next check and which change is on hold.

> The order status consumer authenticated successfully but was denied access to group orders-status-v2. The release changed the group ID. The application owner is checking whether the change was intended and how the group should resume processing. The access owner is reviewing the group policy. We are holding permission changes until the group and starting position are confirmed.

**Recovery checklist**

- Confirm the same workload can reach the intended advertised endpoints with certificate verification enabled.
- Confirm the expected identity can perform the original operation on the approved resource.
- Check assignment, progress and downstream results with the service owner. Reconcile any missed or repeated work using [Chapter 069](069-producer-errors-and-consumer-stalls.md).
- Record the corrected configuration version, verification time and remaining risks without including credentials.

**Lab observation.** A private Java hosts file reproduced a name lookup failure. Separate loopback checks rejected a mismatched certificate name, a retired SCRAM identity and access to another tenant’s group and topic. The authorized read succeeded. These independent probes do not establish reachability of a remote coordinator.

### Primary references

- [Kafka 4.1.2 · Coordinator discovery](https://github.com/apache/kafka/blob/4.1.2/clients/src/main/java/org/apache/kafka/clients/consumer/internals/AbstractCoordinator.java)
- [Kafka consumer bootstrap and offset settings](https://kafka.apache.org/41/configuration/consumer-configs/) and [broker listener settings](https://kafka.apache.org/41/configuration/broker-configs/)
- [TLS trust and hostname verification](https://kafka.apache.org/41/security/encryption-and-authentication-using-ssl/)
- [SASL authentication](https://kafka.apache.org/41/security/authentication-using-sasl/)
- [Kafka authorization and ACLs](https://kafka.apache.org/41/security/authorization-and-acls/)
- [Kafka 4.1.2 exception definitions](https://github.com/apache/kafka/tree/4.1.2/clients/src/main/java/org/apache/kafka/common/errors)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 071, Recovery verification and blameless reviews](071-recovery-verification-and-blameless-reviews.md)
