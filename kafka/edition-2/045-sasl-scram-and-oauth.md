# Chapter 045 — SASL, SCRAM and OAuth

[Previous · 044](044-tls-trust-identity-and-certificate-rotation.md) · [Master contents](MASTER-TOC.md#part-08) · Part 08 · Networking, security and governance

**60 minutes** · Identity design and incident review · Paper or [Python 3.11+ worksheet](renewal-budget.py) · No credentials or cluster required

## 1. Choose an identity for two workloads · 5 minutes

An orders team is onboarding two producers. Each needs its own identity so that an operator can disable one without interrupting the other.

- **Nightly export** runs in an isolated environment. Its approved Kafka listener supports SCRAM-SHA-512 over TLS. A managed secret store is available. The job cannot reach the company identity provider.
- **Orders API** runs continuously. The platform offers an OAuth-enabled Kafka listener, workload identity, redundant token endpoints and monitoring. Company policy requires short-lived access tokens for this service.

Choose a mechanism for each workload. Name the people responsible for issuing, loading, renewing and retiring its credentials. Then decide whether the API can tolerate a four-minute token-service outage.

## 2. Trace a login · 15 minutes

[Chapter 044](044-tls-trust-identity-and-certificate-rotation.md) established how a client verifies a broker’s certificate. For these two listeners the application must also establish its own identity.

| Term | Question it answers |
|---|---|
| TLS | Can the client verify the broker and protect the connection? |
| SASL, Simple Authentication and Security Layer | Which authentication exchange will client and broker use? |
| SCRAM, Salted Challenge Response Authentication Mechanism | Can the client prove knowledge of the password through a challenge and response? |
| OAuth 2.0 | How does the workload obtain an access token for a protected service? |
| OAUTHBEARER | How does the client present that bearer token through SASL? |
| Principal | Which identity does Kafka associate with this connection? |
| Authorization | May that identity perform this operation on this resource? |

### The nightly export

The application loads its username and password from the approved secret delivery mechanism. After the TLS handshake, client and broker perform SCRAM. The exchange uses a proof derived from the password. Kafka’s default KRaft implementation stores SCRAM credential material in cluster metadata. Protect both the application password and access to that metadata.

Apache Kafka 4.1 supports SCRAM-SHA-256 and SCRAM-SHA-512. The built-in Strimzi 1.0.1 Kafka listener option for this example is `scram-sha-512`. With default SCRAM principal handling, username `nightly-export` yields the Kafka user principal `User:nightly-export`. Check any custom mapping.

### The orders API

The **identity provider** issues a short-lived access token through its authorization service. Anyone who obtains a usable bearer token may be able to present it. Protect tokens in transit, memory, traces and logs.

```mermaid
sequenceDiagram
    participant A as Orders API
    participant I as Authorization server
    participant B as Kafka broker
    A->>I: Request access using workload identity
    I-->>A: Issue access token
    A->>B: Establish TLS and verify broker
    A->>B: Present token via SASL OAUTHBEARER
    B->>B: Validate token and map principal
    B-->>A: Authentication succeeds
    A->>B: Produce to orders
    B->>B: Authorize operation
    B-->>A: Return produce result
```

For this example, the broker verifies a signed JSON Web Token (JWT) using trusted issuer keys. It checks the expected issuer, audience and validity period, then maps the configured identity claim to a principal. **Issuer** means who issued the token. **Audience** identifies its intended recipient. A token issued for the reporting API may be valid there and rejected by Kafka. A broker with cached public keys can often verify a known signing key locally. Getting a fresh token and refreshing verification keys are separate dependencies.

### Read the configuration

These Java client fragments show the transport and mechanism only. The application also needs bootstrap addresses, TLS trust and the login configuration appropriate to its mechanism.

**Nightly export**

```properties
security.protocol=SASL_SSL
sasl.mechanism=SCRAM-SHA-512
```

**Orders API**

```properties
security.protocol=SASL_SSL
sasl.mechanism=OAUTHBEARER
```

The Java client needs a supported login module and a way to load its credentials. For OAuth, configure a production token retriever or login handler and corresponding broker validation. Kafka’s unsecured development JWT examples are unsuitable for production. In Strimzi 1.0.1, use the documented custom listener authentication integration for OAuth. Verify the chosen plugin, client libraries and issuer settings against the deployed versions.

## 3. Write the ownership record and test renewal · 20 minutes

### A. Record who acts

For the built-in Kafka 4.1.2 OAuth code that validates endpoint URLs, check the JVM system property `org.apache.kafka.sasl.oauthbearer.allowed.urls`. Its default list is empty. Allow only the approved URLs each process needs, such as the client’s token endpoint or the broker’s JWKS endpoint. Check custom plugins separately. Keep TLS verification and issuer, audience and signature checks in place.

Prepare one row per workload. Use a reference to a secret or identity registration. Omit passwords, bearer tokens, private keys and login configuration containing credentials.

| Responsibility | Nightly export | Orders API |
|---|---|---|
| Mechanism and reason | SCRAM-SHA-512 works with the approved isolated listener | OAUTHBEARER meets the short-lived token requirement |
| Issue and register | Kafka platform team manages the SCRAM user and secure delivery to the secret store | Identity team registers the workload and Kafka audience |
| Load and renew | Batch team loads the current approved version on each job start and tests scheduled rotation | API team owns token acquisition, refresh, retry behavior and alerts |
| Validate | Kafka team checks the user principal and expected topic operations | Kafka team checks trusted signing keys, issuer, audience and principal mapping |
| Retire | Kafka team retires the old credential after cutover. Batch team removes stale references | Identity team disables future issuance. Kafka team checks remaining token and session exposure |
| Evidence | Job ID, credential version label, observed principal, synthetic event ID | Client ID, issuance and expiry times, renewal outcome, observed principal, synthetic event ID |

These are example team assignments. In a real change, record the accountable on-call team, escalation route, next review date and evidence location. Removing a password from a secret store alone leaves the broker-side credential in place. Disabling token issuance can leave already issued tokens usable until expiry, depending on validation and revocation controls.

### B. Calculate the renewal deadline

At 12:00:00 UTC the API obtains a token valid for 900 seconds. Renewal starts 600 seconds after issuance. The team reserves the final 60 seconds for recovery and requires positive time remaining before that deadline.

Assume the token service is already unavailable when renewal starts. Count only the outage still remaining at that instant. After recovery the next retry takes 30 seconds to start. Obtaining and loading the replacement takes another 10 seconds.

- **Deadline** = lifetime − reserved time = 900 − 60 = 840 seconds, or 12:14:00.
- **Ready time** = renewal start + remaining outage + retry delay + fetch time.
- **Slack** = deadline − ready time. Zero or negative slack requires a hold under this exercise rule.

Save [renewal-budget.py](renewal-budget.py) and run these four cases in order. The worksheet handles elapsed seconds only. It never requests or reads a token.

```bash
python3 renewal-budget.py
python3 renewal-budget.py --outage 200
python3 renewal-budget.py --outage 240
python3 renewal-budget.py --outage 240 --refresh 480
```

Compare your results with these four outputs in order.

```text
Deadline: 840 s | ready: 820 s | slack: 20 s
Within exercise budget
Deadline: 840 s | ready: 840 s | slack: 0 s
HOLD: no positive slack
Deadline: 840 s | ready: 880 s | slack: -40 s
HOLD: no positive slack
Deadline: 840 s | ready: 760 s | slack: 80 s
Within exercise budget
```

**Worked decision.** With 240 seconds of outage remaining, the replacement arrives at 12:14:40. The original token expires at 12:15:00. The application has 20 seconds left before expiry but misses its internal deadline by 40 seconds. Hold the proposed schedule.

Starting at 480 seconds gives 80 seconds of slack **if the remaining outage at that earlier start is still 240 seconds**. These are two separate outage scenarios. If a fixed outage lasts from 12:08 to 12:14, attempts at 12:08 and 12:10 both face the same recovery time. With the same retry and fetch delays, both finish at 12:14:40. Moving the first attempt earlier cannot repair an unavailable issuer.

The worksheet is a planning model. Kafka clients can use refresh windows, jitter, minimum periods and buffers. Measure the actual library’s behavior, clock offset and retry distribution. Avoid synchronizing an entire fleet’s refresh attempts. The worksheet writes no files and changes no settings.

## 4. Investigate a failed deployment · 10 minutes

At 14:00 the API team deploys a new identity registration. Existing connections continue producing. New instances reach the broker and verify its certificate. Token acquisition succeeds. At 14:02 the broker reports an audience mismatch. The approved audience is `orders-kafka`, while the registration requests `reporting-api`.

**Your decision.** Which team should act first? Would granting broader topic access restore service?

1. Pause the rollout. The API owner compares the requested resource with the approved registration. The identity owner confirms the issuer’s audience mapping. The Kafka owner confirms the intended listener policy.
2. Restore the approved registration or revert the application change if the previous identity remains approved and usable. Preserve audience validation. A topic permission change cannot correct a rejected identity.
3. Acquire a fresh token through the supported client. Open a new connection, verify the observed principal and send an authorized synthetic event. Confirm receipt by event ID. Observe a renewal cycle before completing rollout.
4. Compare authentication failures, token endpoint errors, renewal latency and remaining lifetime at renewal with the pre-change baseline. Keep raw tokens out of tickets and dashboards.

| First failing step | Evidence to request | First responder |
|---|---|---|
| TLS handshake | Requested hostname, issuer and certificate dates | Platform owner |
| SASL mechanism selection | Configured client mechanism and listener’s enabled mechanisms | Kafka owner |
| SCRAM authentication | Username, last successful run and loaded credential version | Batch owner |
| Token acquisition | Provider availability, workload registration and sanitized error code | API and identity owners |
| Token validation | Expected issuer and audience, clock health and signing-key refresh status | Kafka and identity owners |
| Topic authorization | Authenticated principal, operation and exact resource | Kafka access owner |

## 5. Review the decision · 10 minutes

**Interview question.** A producer keeps sending records after the token service goes offline. What does this prove?

It proves that the observed requests still succeed. An established session may remain usable while a new client cannot obtain a token. Reauthentication behavior depends on the broker and client configuration. Test a fresh login and a scheduled refresh separately. Never infer the exact disconnect time from token expiry alone.

**Check your understanding**

1. A teammate proposes one shared account for both jobs. Which incident response capability would you lose?
2. How many seconds of remaining outage can the original plan tolerate with positive slack, using whole seconds?
3. A fresh client authenticates as the correct principal but receives a topic authorization error. What should you inspect next?

**Answers**

1. Independent retirement and clear attribution. Separate principals allow one workload to be disabled without rotating the other’s identity.
2. At most 199 seconds. The deadline leaves 840 − 600 − 30 − 10 = 200 seconds, and equality triggers a hold.
3. Check the operation, resource name, principal and applicable authorization rules. Chapter 046 covers access control lists and tenant isolation.

**Deliverable.** Submit the two ownership records, the four-minute outage decision and the evidence needed to resume the failed rollout.

## Primary references and validation

The course uses Kafka 4.1.2 and Strimzi 1.0.1. The worksheet was checked on Linux against 540 timestamp calculations and nine invalid command inputs. A local Kafka test authenticated four principals using SCRAM over TLS and rejected fresh logins with a retired credential at two brokers. OAuth issuance, token validation, renewal and reauthentication remain open.

- [Kafka 4.1.2 · OAuth defaults](https://github.com/apache/kafka/blob/4.1.2/clients/src/main/java/org/apache/kafka/common/config/internals/BrokerSecurityConfigs.java)
- [Kafka 4.1.2 · Endpoint validation](https://github.com/apache/kafka/blob/4.1.2/clients/src/main/java/org/apache/kafka/common/security/oauthbearer/internals/secured/ConfigurationUtils.java)
- [Apache Kafka 4.1 · SASL mechanisms and production OAuth configuration](https://kafka.apache.org/41/security/authentication-using-sasl/)
- [Apache Kafka 4.1 · Producer SASL and login refresh settings](https://kafka.apache.org/41/configuration/producer-configs/)
- [Strimzi 1.0.1 · Listener authentication types](https://strimzi.io/docs/operators/1.0.1/configuring)
- [Strimzi 1.0.1 · Custom authentication and OAuth integration](https://strimzi.io/docs/operators/1.0.1/deploying)
- [IETF RFC 6750 · Bearer token handling](https://www.rfc-editor.org/rfc/rfc6750.html)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 046, ACLs and tenant isolation](046-acls-and-tenant-isolation.md)
