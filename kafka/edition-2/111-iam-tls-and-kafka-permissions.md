# Chapter 111 — IAM, TLS and Kafka permissions

[Previous · 110](110-gke-placement-and-networking.md) · [Master contents](MASTER-TOC.md#part-19) · Part 19 · Google Cloud and managed Kafka

**60 minutes** · Professional · [Python 3.11+ offline lab](gcp-access.py) · No cloud account or keys required

## 1. Start with the failed operation · 5 minutes

The dashboard runs on GKE. It reaches Google's Managed Service for Apache Kafka, authenticates and retrieves metadata for `orders`. When it tries to join `orders-dashboard`, the application reports a group authorization error. A teammate suggests granting project-wide administrative access.

What evidence would justify a permission change? Start with the exact operation, resource and principal. Retrieving topic metadata and joining a consumer group exercise different permissions.

The goal is narrow. The dashboard should consume orders through its approved group and should be unable to publish an order. Checkout has its own identity. This chapter uses ordinary Kafka group consumption without transactions or administrative operations.

## 2. Trace the identity · 15 minutes

**TLS** protects traffic and lets the client verify the server. **Authentication** establishes the client principal. **Authorization** evaluates what that principal may do. A Kubernetes service account, a Google Cloud IAM service account and a Kafka principal are related by configuration. Their names alone cannot prove that mapping.

For this example, the platform team links the GKE workload's Kubernetes service account to an IAM service account using Workload Identity Federation for GKE. The Kafka client uses SASL/OAUTHBEARER over TLS and a compatible Google authentication library using Application Default Credentials (ADC).

| Stage | Expected evidence |
|---|---|
| Workload | The running pod in namespace `streaming` uses Kubernetes service account `dashboard`. |
| Federation | The service account link and impersonation permissions identify the intended IAM service account. |
| Effective identity | The runtime selects `dashboard@orders-lab.iam.gserviceaccount.com` in this fictional project. Check for an unexpected credential override. |
| Transport | The configured bootstrap and broker hostnames pass certificate chain and hostname checks. |
| SASL connection | The effective principal has `managedkafka.clusters.connect` and the client successfully authenticates. |
| Kafka operations | The authorizer evaluates `User:dashboard@orders-lab.iam.gserviceaccount.com` against the requested resource and operation. |

The predefined **Managed Kafka Client** role, `roles/managedkafka.client`, supplies the SASL connection permission. Check the scope and effective IAM policy before assigning a role. Client connection permission and the authority to manage a cloud resource are distinct.

The linked service account design matters. For direct GKE workload identities, Google lists GKE 1.31.1-gke.1241000 or later and the Kubernetes service account annotation `iam.gke.io/return-principal-id-as-email: "true"`. Check the local auth server dependency if used. Verify the direct identity separately from the linked IAM service account in this example. Verify the actual principal format for your selected design before preparing an ACL. Avoid copying a principal from a different authentication path.

These properties select the transport and mechanism for the example. The application also needs the correct endpoint, token provider or callback for its library, and a working credential refresh path.

```properties
security.protocol=SASL_SSL
sasl.mechanism=OAUTHBEARER
group.id=orders-dashboard
```

Record the principal, resource, operation, error class and UTC time. Keep raw tokens, keys and credential files out of incident evidence.

## 3. Read the ACLs correctly · 15 minutes

A Kafka access control list (ACL) contains rules for principals, operations and resources. For the dashboard, inspect effective access on the following resources, including literal, prefixed and wildcard matches. Account for host restrictions, implied permissions and applicable denials.

| Resource | Operation | Expected behavior |
|---|---|---|
| Topic `orders` | Describe | Retrieve the topic metadata |
| Topic `orders` | Read | Fetch records |
| Group `orders-dashboard` | Describe | Discover the coordinator for the group |
| Group `orders-dashboard` | Read | Join and use the approved consumer group |
| Topic `orders` | Write | Receive an authorization denial in the isolated negative test |

A Read allowance normally implies Describe on that resource. Check for an explicit Describe denial as well. For the classic consumer protocol, group coordinator discovery checks Describe on the group. The subsequent JoinGroup request checks Read. If discovery succeeds but the join fails, check group Read before changing topic permissions. A group grant alone cannot restrict every fetch to that group because a reader with topic access can manually assign partitions. Enforce the approved client path separately.

**Google-managed default.** The managed service sets `allow.everyone.if.no.acl.found=true`. For an ordinary authenticated client, distinguish these cases.

- **No ACL covers the resource.** Access is allowed by default. A successful read can therefore conceal an access-control gap.
- **An ACL covers the resource, but the reader lacks a matching grant.** The operation is denied. A rule for another principal can establish coverage without granting the dashboard access.
- **A matching denial applies.** It takes precedence over a matching allowance.
- **The inventory is incomplete.** Record the result as unknown. A missing export cannot establish that a resource has no ACLs.

The first ACL on a previously uncovered resource can interrupt other clients. Removing the last applicable ACL can broaden access. Inventory legitimate users and existing patterns, preview the intended permissions and rehearse the transition in isolation. Never remove all group rules to clear a join error.

**Compare the other paths.** With managed Kafka mTLS, a trusted client certificate authenticates the client. The SASL-specific IAM connect permission is not required. Inspect the certificate's distinguished name and any principal mapping rules before checking ACLs. With Strimzi on GKE, inspect the configured listener and authorizer. For mTLS with simple authorization, verify the KafkaUser, mapped principal and effective ACLs. Do not assume Google's managed ACL default applies to that cluster.

## 4. Run the evidence review · 20 minutes

Save [gcp-access.py](gcp-access.py) and inspect `Rules`. It summarizes evidence already resolved for one resource and one principal. The lab uses a stricter local review rule than the managed service default. It requires verified ACL coverage for both resources, a successful read and a confirmed forbidden write denial.

| Python input | Meaning |
|---|---|
| `Rules(True)` | ACLs cover the resource. No applicable grant was found for this principal. |
| `Rules(False)` | The reviewer confirmed no ACL covers the resource. |
| `Rules(None)` | The reviewer could not establish coverage. A string such as `"false"` also yields UNKNOWN. |
| `GROUP` | The group is covered and the reader has effective Describe and Read permissions. |

Predict cases F, G and H before running the script. In each case the dashboard successfully authenticated.

```bash
python3 gcp-access.py
```

Expected output

```text
A PASS sample
B CHECK TLS
C CHECK identity
D CHECK IAM connect
E CHECK SASL
F DENY group Describe
G DEFAULT ALLOW group Describe
H UNKNOWN group Describe
I DENY group Read
J REVIEW topic Write
K CHECK operation evidence
L CHECK operation evidence
M DEFAULT ALLOW topic Describe
PASS 13 scenarios and 81 evidence combinations
```

- **A–E** distinguish a passing sample from server trust, identity, IAM connection and SASL problems.
- **F–H** distinguish a denied coordinator lookup, an implicitly open group and unknown coverage. All three require follow-up for different reasons.
- **I** includes both a grant and an applicable denial. **J** gives the reader effective write access.
- **K–L** lack a confirmed negative or positive operation result. **M** identifies an uncovered topic.

For this worksheet, expand broad grants and implied permissions first, then supply only the exact operation names `Describe`, `Read` and `Write` relevant to the checks. A raw `All` grant or a misspelled `WRITE` now yields UNKNOWN. Otherwise an unrecognized write grant could look like a denial.

The 81 combinations vary topic coverage, group coverage, successful read evidence and confirmed write denial. Each input has three states. The exercise reports the first discrepancy and expects normalized inputs. It cannot discover actual IAM bindings, resolve raw Kafka ACL patterns, or perform live authentication.

**Challenge.** In a scratch copy change case F from `group=Rules(True)` to `group=GROUP`. The old assertion should fail. Update F's expected value to `PASS sample` and rerun. Compare with I, where a denial still applies. Explain why adding an allowance alone would leave I blocked.

## 5. Confirm the repair · 5 minutes

Assume the affected principal is correct. Existing ACLs cover the group and grant access only to an older dashboard identity. No denial applies. The topic checks pass.

> The dashboard authenticates successfully and can describe orders. The approved group has no matching Read grant for the current dashboard identity. The Kafka access owner will review a group-scoped change and verify the older client's requirements before removing any existing grant. The application owner will confirm group progress and downstream delivery.

In an isolated environment, have checkout emit a unique test order. Confirm that the dashboard joins the intended group, reads the event, commits progress and produces one expected sink effect. Verify that a dashboard send to the approved test topic receives an explicit authorization denial. A timeout is inconclusive. Repeat after credential refresh.

**Exit check.** Explain why an implicitly allowed group read fails this review, why a group denial calls for examining the group ACL and what changes when the same application moves to mTLS.

**Lab observation.** A TLS client with topic Read and group Describe fetched offset zero by direct assignment. The same client received GROUP_AUTHORIZATION_FAILED when it tried to join the group. The test used local SCRAM credentials. Google Cloud IAM and managed service defaults still require a cloud test.

### Primary references

- [Google Cloud — Managed Kafka IAM and Kafka authorization](https://docs.cloud.google.com/managed-service-for-apache-kafka/docs/access-control)
- [Google Cloud — Kafka ACL defaults and principal formats](https://docs.cloud.google.com/managed-service-for-apache-kafka/docs/access-control-kafka-acls)
- [Google Cloud — SASL clients and GKE identity options](https://docs.cloud.google.com/managed-service-for-apache-kafka/docs/authentication-kafka) · [Broker authentication methods](https://docs.cloud.google.com/managed-service-for-apache-kafka/docs/authn-types-kafka)
- [Apache Kafka — Consumer ACL operations](https://kafka.apache.org/41/security/authorization-and-acls/)
- [Strimzi — Mutual TLS and simple authorization](https://strimzi.io/docs/operators/latest/deploying.html)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 112, Managed provisioning and client compatibility](112-managed-provisioning-and-client-compatibility.md)
