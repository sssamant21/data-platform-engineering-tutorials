# Chapter 044 — TLS trust, identity and certificate rotation

[Previous · 043](043-listeners-dns-and-network-policies.md) · [Master contents](MASTER-TOC.md#part-08) · Part 08 · Networking, security and governance

**60 minutes** · Linux · Python 3.11+ with OpenSSL 3.x and the OpenSSL 3.x CLI · [Local TLS lab](tls-rollover.py)

## 1. Decide whether to continue · 5 minutes

An orders producer connects to `bootstrap.example.test` and receives Kafka metadata. Its first write to the leader at `broker-1.example.test` fails with a hostname mismatch. The platform team confirms the client already trusts the new certificate authority.

**Should the team add another trusted certificate, replace the broker certificate or proceed with the rollout?**

Use [Chapter 043](043-listeners-dns-and-network-policies.md) to trace the two connections. Today you will verify the chain and endpoint name independently, explain the direction of trust and design a rotation with a safe stopping point.

## 2. Read the certificate from the client’s perspective · 15 minutes

Transport Layer Security (TLS) protects data in transit. In a typical certificate-based handshake the server presents a certificate chain and proves possession of the corresponding private key. The client checks whether it can trust that identity for this connection.

| Term | Meaning | What to inspect |
|---|---|---|
| Certificate authority (CA) | An issuer that signs certificates | Which root has the client explicitly trusted? |
| Leaf certificate | The certificate identifying the endpoint | Issuer, serial number, validity dates and intended use |
| Intermediate CA | An issuer between the leaf and a trusted root | Does the server supply the needed intermediates? |
| Subject Alternative Name (SAN) | Names or addresses covered by the certificate | Does the client’s actual DNS name or IP match an appropriate entry? |
| Truststore | Trusted certificates used to verify peers | Which version has the running process loaded? |
| Keystore | A store that can hold a private key and its certificate chain | Which identity is presented, and who can access the key? |

A certificate can chain to a trusted root and still fail because it expired, has the wrong purpose or lacks the requested name. Check time on the verifier. A DNS alias resolving to the right IP does not make that alias a valid certificate name. An IP literal needs a matching IP SAN.

```mermaid
flowchart TD
    A["Connect to a TLS endpoint"] --> B{"Trusted chain, time and server purpose?"}
    B -->|No| C["Inspect issuer, intermediates and validity"]
    B -->|Yes| D{"Endpoint name matches?"}
    D -->|No| E["Check SANs and advertised address"]
    D -->|Yes| F{"Client certificate required?"}
    F -->|Yes| G["Broker verifies client identity"]
    F -->|No| H["Continue to Kafka protocol"]
    G -->|Accepted| H
    G -->|Rejected| I["Inspect client key, chain and purpose"]
```

This is a diagnostic checklist. In mutual TLS (mTLS), the broker also verifies the client certificate and proof of key possession. Kafka then applies its configured principal mapping and authorization rules. A successful handshake alone cannot establish permission to write to a topic.

**Kafka 4.1 Java client settings.** For a TLS-only listener, `security.protocol=SSL` selects TLS. The default `ssl.endpoint.identification.algorithm=https` enables endpoint identity checking. The name of this algorithm refers to hostname verification rules. The application still speaks Kafka. Keep verification enabled. A SASL listener protected by TLS uses `SASL_SSL`.

**Strimzi 1.0.1.** In the default setup the cluster CA signs broker certificates, and the clients CA signs user certificates for mTLS. A custom listener certificate can use a different issuer. Inventory what the endpoint actually serves. Keep the CA signing key out of client applications.

## 3. Run the rollover experiment · 20 minutes

Save [tls-rollover.py](tls-rollover.py) in a working directory. Use a local Linux shell. This lab makes no network connections to Kafka and needs no Kubernetes credentials. Leave the plaintext Chapter 016 cluster unchanged.

```bash
python3 -c 'import ssl, sys; print(sys.version, ssl.OPENSSL_VERSION)'
openssl version
python3 tls-rollover.py
```

The script creates two short-lived test roots and three server certificates in a private temporary directory. Each root signs its leaves directly. The exercise omits intermediate issuers. Each test uses a fresh client context and a local socket pair. The DNS names are passed to TLS for verification without a DNS lookup.

| Certificate | Issuer | DNS SANs |
|---|---|---|
| before | old | bootstrap.example.test, broker-1.example.test |
| partial | new | bootstrap.example.test |
| after | new | bootstrap.example.test, broker-1.example.test |

Predict which rows fail before reading the output. The first nine lines show the trusted roots, presented leaf, requested name and handshake outcome. The last two lines check how OpenSSL evaluates the corrected certificate for different purposes.

```text
old before broker-1.example.test accepted
old after broker-1.example.test untrusted
both before broker-1.example.test accepted
both partial bootstrap.example.test accepted
both partial broker-1.example.test wrong-name
both after bootstrap.example.test accepted
both after broker-1.example.test accepted
new after broker-1.example.test accepted
new before broker-1.example.test untrusted
sslserver accepted
sslclient rejected
```

**Read the evidence**

1. Compare rows 1 and 2. The broker name stays fixed. A client with only the old root rejects the new chain.
2. Compare rows 4 and 5. The trust bundle and leaf stay fixed. The broker name alone changes. The new certificate is missing a SAN.
3. Compare rows 5 and 7. The corrected leaf covers the broker. No change to client trust was needed.
4. Compare rows 8 and 9. Once the old root is removed, a server still using the old chain becomes unreachable to this client.
5. The leaf permits server authentication only. OpenSSL rejects it for client authentication. This purpose check does not perform a complete mTLS handshake.

The Python client disables common-name fallback so the DNS tests require SANs. The script exits successfully only when all expected acceptances and rejections occur. It checks OpenSSL verification codes 20 (local issuer unavailable) and 62 (hostname mismatch) for these fixtures. Other chains and TLS libraries can produce different diagnostics. If an assertion fails, record both OpenSSL versions, the failing row and the reported error. Never paste private keys into a ticket.

## 4. Plan a staged rotation · 10 minutes

First classify the change. An ordinary leaf renewal under the same trusted issuer may require no root change. The following plan assumes a scheduled replacement between independent roots with no compromise. If a key may be compromised, engage incident response immediately. Continuing to trust the old identity may be unsafe.

| Stage | Action and owner | Evidence required before advancing |
|---|---|---|
| Inventory | Kafka owner lists each bootstrap address, advertised host, TLS termination point and client population. | Record issuer, expiry, SANs, approved fingerprints and a baseline for fresh connections. Include scheduled jobs. |
| Add trust | Application owners distribute the independently verified new root alongside the old root. | Confirm each running client has loaded the bundle and can validate both test chains. Account for restart or reload behavior. |
| Canary | Platform owner stages the new leaf and chain on a controlled endpoint. | Use fresh connections from the client network. Verify each relevant name, metadata, authorized test delivery and receipt. |
| Roll out | Follow the operator-supported procedure in small batches. | Check broker health, replication, handshake failures, producer retries and consumer lag after each batch. |
| Retire | Remove old trust after all dependent services have migrated and the agreed rollback interval has closed. | Verify fresh connections with new-only trust and rejection of the old test chain in isolation. Check for other services sharing the truststore. |

With mTLS, plan the opposite direction separately. Brokers need to trust the new client issuer before clients present replacement identities. Check that principal mapping still produces the intended application identity. Replacing a server certificate and rotating a client credential have different owners and failure modes.

**Worked decision.** Nine long-running producers remain connected after a change. A nightly job creates a new connection and fails. Existing sessions can conceal stale trust. Hold the next batch, inspect the job’s loaded bundle and reproduce with a fresh process. Include infrequent jobs in the acceptance plan.

## 5. Stop, recover and explain · 10 minutes

**Stop** at the first unexpected certificate rejection in the canary. Record the affected client, timestamp, requested hostname, endpoint, issuer, serial, SANs and validation error. Compare the failed broker with a working one. Check whether a load balancer terminates TLS before the broker.

**Recover** by correcting the certificate or the advertised address according to the approved endpoint design. For the opening case, first verify that the advertised hostname is approved and that routing reaches the intended TLS endpoint. If the leaf there lacks the required SAN, reissue it. If the client reached the wrong endpoint, correct discovery or routing and retest. If service restoration cannot wait, use the supported rollback to a still-valid, trusted and uncompromised prior identity. If old trust has already been removed, verify client compatibility before any rollback. Never disable hostname checks or switch to plaintext.

**Verify** fresh connections through bootstrap and direct advertised endpoints. Confirm metadata, synthetic production and consumption by event ID. Compare error rate and latency against the baseline. Repeated failed handshakes and retries increase connection load. Avoid restarting the entire client fleet at once.

**Cleanup.** The helper removes its temporary directory on normal completion and handled unwinding. After an abrupt termination, inspect only the lab directory created by that run. Never reuse its keys. No cluster resources were created.

### Knowledge check

1. Why can adding the new root fail to fix a hostname mismatch?
2. When can a rollback to a valid old leaf still fail?
3. Does removing a root from one client’s truststore revoke every certificate signed by it?

**Answers**

1. The trust path and the requested identity are separate checks. The leaf must cover the requested endpoint.
2. New-only clients may no longer trust its issuer. Check the deployed trust sets before reverting.
3. No. That change affects verification using that truststore. Other clients may still trust the issuer, and existing sessions can remain open. Revocation is a separate control.

**Interview takeaway.** Explain which side verifies which certificate, what name it expects and how a fresh connection proves the active configuration.

## Primary references and validation

The course uses Apache Kafka 4.1.2 and Strimzi 1.0.1. Tested locally with Python 3.12.16 and the OpenSSL 3.5.10 CLI on Linux. Nine local TLS handshake cases and two certificate-purpose checks passed. A separate local Kafka listener accepted the correct loopback IP and rejected a mismatched hostname. This checks server identity only. Strimzi CA rotation, intermediate-chain delivery, revocation and application mTLS remain open.

- [Kafka 4.1 · TLS and hostname verification](https://kafka.apache.org/41/security/encryption-and-authentication-using-ssl/)
- [Kafka 4.1 · Java producer SSL settings](https://kafka.apache.org/41/configuration/producer-configs/)
- [Strimzi 1.0.1 · Cluster and clients CAs](https://strimzi.io/docs/operators/1.0.1/deploying)
- [OpenSSL 3.5 · Certificate verification](https://docs.openssl.org/3.5/man1/openssl-verify/)
- [OpenSSL 3.5 · Chain building and intended purposes](https://docs.openssl.org/3.5/man1/openssl-verification-options/)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 045, SASL, SCRAM and OAuth](045-sasl-scram-and-oauth.md)
