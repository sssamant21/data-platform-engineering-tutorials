# Chapter 105 — Microsoft Entra ID, TLS and authorization

[Previous · 104](104-aks-networking-storage-and-placement.md) · [Master contents](MASTER-TOC.md#part-18) · Part 18 · Azure, AKS and Event Hubs

**60 minutes** · Professional · [Python 3.11+ offline lab](azure-access.py) · No credentials or cloud access required

## 1. Read the incident · 5 minutes

Checkout publishes events to `orders`. The dashboard should read them through consumer group `orders-dashboard`. After a deployment the dashboard connects over TLS, but no new order appears. A teammate proposes giving the application full access to the namespace.

Before changing permissions, find out which service the client contacted, which identity it used and which operation failed. The team has two isolated test environments.

| Environment | How the service identifies the client | Where the team reviews permissions |
|---|---|---|
| Event Hubs Kafka endpoint | Microsoft Entra access token presented through SASL OAUTHBEARER | Azure role assignments and their resource scopes |
| Apache Kafka on AKS with Strimzi | Trusted client certificate on a mutual TLS listener | Kafka access control lists under Strimzi simple authorization |

These are the two designs selected for the exercise. The application runs on AKS in both. Its Kubernetes service account alone establishes neither messaging permission.

## 2. Separate three questions · 10 minutes

1. **Did the client reach the intended server?** Transport Layer Security (TLS) encrypts the connection. The client checks the certificate chain, validity period and hostname. If the checks fail, inspect the endpoint, trust material and clock. Keep certificate verification enabled.
2. **Who is the client?** Authentication establishes a principal, the identity the service recognizes. An application may successfully authenticate as an unintended identity. Compare the effective principal with the deployment record.
3. **What may that principal do?** Authorization evaluates an operation against a resource. Permission to publish to one stream does not establish permission to consume from it.

In mutual TLS (mTLS), client certificate authentication happens during the TLS handshake. The questions above help organize evidence. An error during that handshake may involve either side's certificate.

**Quick check.** A connection timeout gives no evidence that the dashboard lacks a role. A verified server connection followed by an explicit denial on `orders` warrants a review of the principal, resource and operation. Preserve the exact error category and timestamp without copying tokens, private keys or connection strings into the incident report.

## 3. Map both identity paths · 15 minutes

### Event Hubs with Microsoft Entra Workload ID

The dashboard runs as Kubernetes service account `dashboard` in namespace `streaming`. The expected managed identity has the lab label `reader-mi`. These names refer to different objects.

- **Federation.** Check the AKS OpenID Connect issuer, the federated identity credential's subject `system:serviceaccount:streaming:dashboard` and the intended managed identity. For AKS webhook injection, verify the pod template label `azure.workload.identity/use: "true"` and service account annotation `azure.workload.identity/client-id`. Check that the projected token’s audience matches the federated credential, typically `api://AzureADTokenExchange` here. This exchange audience differs from the Event Hubs resource. A compatible credential provider exchanges the projected service account token for a Microsoft Entra access token.
- **Kafka client.** For the public Azure cloud example, select the intended namespace endpoint on port 9093. Configure the client to obtain and refresh tokens. Microsoft's Kafka-specific resource guidance identifies `https://<namespace>.servicebus.windows.net` as the target resource. Follow the chosen library's scope syntax. Use the projected Kubernetes token for federation and present the resulting access token to Event Hubs.
- **Authorization.** Match the actual principal ID to the role assignment and its scope. Check inherited roles too. For this exercise, assign access at the individual event hub so a dashboard can read `orders` without receiving access to every stream in the namespace.

These four Java properties are a partial configuration. Set `sasl.login.callback.handler.class` to the fully qualified class of the deployed OAuth login handler that obtains the Entra token. Supply its dependencies and test token refresh. The login module alone cannot exchange the projected token.

```properties
bootstrap.servers=orders-lab.servicebus.windows.net:9093
security.protocol=SASL_SSL
sasl.mechanism=OAUTHBEARER
sasl.jaas.config=org.apache.kafka.common.security.oauthbearer.OAuthBearerLoginModule required;
```

| Workload | Expected principal label | Approved Azure role on the orders event hub | Operation to verify |
|---|---|---|---|
| Checkout | writer-mi | Azure Event Hubs Data Sender | Send a unique synthetic order |
| Dashboard | reader-mi | Azure Event Hubs Data Receiver | Receive that order with the intended consumer group |

A receiver role assigned only on `returns` does not authorize reading `orders`. A sender role on the dashboard exceeds the exercise's access policy even if the read succeeds. Record the effective access and trace the assignment that grants it before making a change.

### Strimzi with mTLS and Kafka ACLs

For the second design, confirm the listener requires client certificates and the cluster uses simple authorization. Verify that the application trusts the server certificate and presents the intended client certificate. Inspect the mapped Kafka principal using approved diagnostics. The label `reader-cert` stands for that verified principal in the lab.

Review the managed KafkaUser and effective Kafka ACLs. For this ordinary group consumer, check Read and Describe access on topic `orders` and Read on group `orders-dashboard`. Check effective capabilities. With the standard Kafka authorizer, an allowed Read implies Describe on that resource unless an applicable denial intervenes. A separate explicit Describe entry is not always needed. A principal may be able to inspect the topic yet fail to join the group. An Azure Event Hubs role assignment cannot repair that Kafka group ACL.

**Design a negative test.** In a disposable environment, use the dashboard identity to attempt a synthetic send to the lab orders stream. Isolate the sink so an unexpected success cannot trigger a business action. Require a specific authorization denial for the intended resource. A timeout, an unknown topic or an expired credential leaves the test inconclusive. For the checkout sender, reverse the probes and require the unauthorized receive to be denied.

## 4. Diagnose the evidence · 20 minutes

Save [azure-access.py](azure-access.py) and inspect `POLICY`. The short strings represent reviewed capabilities. They are neither Azure role definition IDs nor Kafka ACL commands. The model checks a narrow local policy, with a separate expected identity for each workload.

**Combined failure.** Suppose the dashboard presents the writer identity and an isolated test confirms that the prohibited send succeeded. Hold the rollout immediately, preserve the principal and operation evidence, and escalate to the access owner. The identity mismatch still needs investigation. A timeout or a missing probe result cannot establish either success or denial.

Predict what happens in G, H and I. G has the right operation on the wrong event hub. H has topic access but lacks the consumer group permission. I can both receive and send as the dashboard.

```bash
python3 azure-access.py
```

Expected output

```text
A PASS sample
B PASS sample
C PASS sample
D CHECK TLS
E CHECK authentication
F CHECK principal
G CHECK missing permission
H CHECK missing permission
I REVIEW extra permission
J UNKNOWN grants
K CHECK allowed operation
L UNKNOWN forbidden operation
M HOLD forbidden operation succeeded
PASS 13 scenarios and 24 grant combinations
```

| Cases | Action |
|---|---|
| A–C | Record the successful sample for each supported identity path. |
| D–F | Check server trust, authentication or the effective principal before editing grants. |
| G–H | Correct the resource scope or group permission through the relevant owner. |
| I | Investigate the extra grant and its source. A working application can still be overprivileged. |
| J–K | Obtain missing grant evidence or trace the failed allowed operation. |
| L–M | L lacks a conclusive denial. M records unexpected success. Hold both reviews, and investigate M as an access incident. |

The 24 additional checks enumerate subsets of each sample's approved capabilities plus one unrelated permission. The script accepts only the exact approved set for that sample. A confirmed forbidden success takes priority over missing grant evidence or an unexpected grant. An inconclusive probe needs a retest. It does not resolve role inheritance, Kafka wildcard rules, explicit denies or certificate mappings. Supply those findings separately in a real review.

**Challenge.** In a scratch copy, change G's `receive:returns` to `receive:orders`. The old assertion should fail because G now returns `PASS sample`. Update G's expected result and rerun. Explain why replacing the resource label fixes this synthetic case while a real environment still requires positive and negative probes.

**Check credential renewal separately.** Record the expected workload subject and principal before login. Allow for federation changes to propagate, then test a fresh connection and a renewal cycle using the intended identity. Repeat both an allowed receive and an explicitly denied send against an isolated test hub. A timeout leaves the denial unverified. Keep tokens out of the evidence.

## 5. Write the handoff · 10 minutes

The operator confirms successful TLS and token authentication to the intended Event Hubs namespace. The dashboard uses the correct identity. The only receiver assignment is scoped to `returns`, and the service denies reads on `orders`.

> The dashboard authenticated as the expected reader. Its receiver assignment covers returns, while the application needs orders. The access owner will review the orders-scoped receiver assignment and determine whether returns access is still required. The application owner will verify delivery of a unique order, confirm a denied send and repeat the read after credential refresh.

**Exit exercise.** Rewrite this handoff for the Strimzi group denial in H. Name the exact principal evidence, topic, group, permitted action and forbidden operation. Explain why the recovery decision depends on both probes.

**Lab observation.** Two successive SCRAM credentials over TLS allowed reads and denied writes on local Kafka. Separately, the Kafka OAuth login module accepted two fixture tokens in consecutive login cycles and removed each on logout. These tests leave Entra federation, token refresh and Azure role scope unverified.

### Primary references

- [Kafka 4.1.2 — Standard authorizer permission matching](https://github.com/apache/kafka/blob/4.1.2/metadata/src/main/java/org/apache/kafka/metadata/authorizer/StandardAuthorizerData.java)
- [Microsoft Learn — Event Hubs roles, scope and Kafka token resource](https://learn.microsoft.com/en-us/azure/event-hubs/authorize-access-azure-active-directory)
- [Microsoft Learn — Kafka authentication settings](https://learn.microsoft.com/en-us/azure/event-hubs/azure-event-hubs-apache-kafka-overview) · [Event Hubs ports](https://learn.microsoft.com/en-us/azure/event-hubs/event-hubs-faq)
- [Microsoft Learn — Workload ID on AKS](https://learn.microsoft.com/en-us/azure/aks/workload-identity-overview)
- [Strimzi — Mutual TLS, KafkaUser and simple authorization](https://strimzi.io/docs/operators/latest/deploying.html)
- [Apache Kafka — Consumer ACL operations](https://kafka.apache.org/41/security/authorization-and-acls/)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 106, Kafka client compatibility and migration](106-kafka-client-compatibility-and-migration.md)
