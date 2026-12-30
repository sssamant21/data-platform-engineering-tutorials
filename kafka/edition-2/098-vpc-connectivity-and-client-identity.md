# Chapter 098 — VPC connectivity and client identity

[Previous · 097](097-eks-with-strimzi-and-amazon-msk.md) · [Master contents](MASTER-TOC.md#part-17) · Part 17 · AWS and Amazon MSK

**60 minutes** · Professional · [Python 3.11+ offline lab](client-path.py) · No AWS account, network access or credentials required

## 1. Follow a stalled order · 5 minutes

The orders dashboard runs on EKS. Its consumer starts successfully, authenticates to a bootstrap broker and receives Kafka metadata. After a leadership change, records from partition 4 stop arriving. The other partitions continue moving. A teammate suggests giving the consumer a broader IAM role.

First ask which broker now leads partition 4 and whether the affected pod can reach that broker. A successful connection to one endpoint answers only part of the question.

Use one specific design throughout this lesson. The Java consumer runs on EKS managed EC2 nodes. The EKS workload and an MSK Provisioned cluster with Standard brokers share an AWS account and an IPv4 virtual private cloud (VPC). The client uses private connectivity and IAM access control. Public endpoints and managed multi-VPC connectivity require separate endpoint selection.

## 2. Map the network path · 15 minutes

A **VPC** is a logically isolated network in AWS. A **subnet** holds a range of addresses in one Availability Zone. A **security group** filters traffic associated with network interfaces. The source security group seen along the client path depends on the EKS networking configuration. Identify the interface that actually carries the pod traffic before requesting a rule.

Kafka uses **bootstrap servers** to discover the cluster. A bootstrap list can omit some brokers. The client learns about other brokers and opens connections as needed. In this example the consumer fetches from the partition leader. A group coordinator handles membership and offset management. The roles can move or share a broker.

| Client operation | Example destination | What success establishes |
|---|---|---|
| Bootstrap and metadata | Broker 1 | The client reached an entry point and obtained metadata. |
| Fetch partition 4 | Broker 2 | The client can fetch from the current leader. |
| Join orders-dashboard | Broker 3 | The client can reach the coordinator and complete the group operation. |

For the private IAM listener in this design, obtain the cluster's **BootstrapBrokerStringSaslIam** value from the MSK bootstrap response. Use the returned DNS names and TCP port **9098**. Supply multiple bootstrap endpoints when available. Hard-coded broker IPs can become stale and break TLS hostname verification.

Work from the affected workload's context. A successful test from a laptop or a different node pool cannot establish the pod's path.

1. **DNS and destination.** Confirm the intended cluster, Region and private endpoint list. Check how the pod resolves the broker names returned in metadata.
2. **Routing and workload policy.** Check the subnet route tables, any traffic inspection path and applicable Kubernetes egress policies. Include access to the workload's DNS resolver.
3. **Security groups.** Verify client egress to the broker listener and broker inbound TCP 9098 from the effective client security group in this same-VPC design. Allow the required broker set because leadership can change. Keep the rule scoped to approved clients.
4. **Network ACLs.** Security groups track established connections. Subnet network ACLs are stateless. For traffic crossing subnet boundaries, verify the forward path to 9098 and the return path to the client's ephemeral port range at both subnets.
5. **TLS.** Check the configured trust chain, broker hostname and runtime clock. Preserve certificate and hostname validation.

A TCP timeout narrows the investigation to reachability and endpoint availability. It does not identify a particular rule. Compare successful and failing paths before changing anything.

## 3. Trace the client's identity · 15 minutes

**Authentication** establishes who connected. **Authorization** decides what that identity can do. Follow these four links for the lab consumer.

| Link | Expected evidence |
|---|---|
| Pod to Kubernetes service account | The running pod in namespace `streaming` uses service account `dashboard`. |
| Service account to IAM role | The EKS Pod Identity association for this cluster and namespace selects `orders-reader`. |
| Role to client credentials | The Pod Identity Agent is available on the node. The client uses a compatible AWS SDK and obtains the intended temporary credentials. |
| Client to MSK | The IAM-enabled listener accepts the configured SASL mechanism over TLS. The effective role has access to the intended resources. |

For a private deployment verify that the agent can reach the EKS Auth API and that the node role permits `eks-auth:AssumeRoleForPodIdentity`. For private node subnets, provide the EKS Auth interface endpoint. A working MSK listener cannot supply missing role credentials. An association alone cannot prove which credentials the application selected. Check for an explicit provider or credentials earlier in the SDK chain. Record the effective role and account from approved runtime diagnostics. Keep tokens, access keys and signed authentication material out of logs and tickets.

For a Java client using the AWS MSK IAM authentication library, the following properties select the custom mechanism. Include the library and its compatible runtime dependencies on the classpath. For example, a standalone thin JAR can fail to load the callback handler if the AWS SDK credential classes are missing. Resolve the dependency tree or use an appropriate bundled distribution. Supply the actual bootstrap list and key and value deserializers separately through the application’s configuration. These five properties alone are insufficient to start a consumer.

```properties
security.protocol=SASL_SSL
sasl.mechanism=AWS_MSK_IAM
sasl.jaas.config=software.amazon.msk.auth.iam.IAMLoginModule required;
sasl.client.callback.handler.class=software.amazon.msk.auth.iam.IAMClientCallbackHandler
group.id=orders-dashboard
```

The ability to retrieve bootstrap endpoints through the AWS management API does not grant Kafka data access. For this group consumer, review these IAM actions against the matching resource types.

| Resource in the approved cluster | Kafka data actions |
|---|---|
| Cluster orders-lab | `kafka-cluster:Connect` |
| Topic orders | `kafka-cluster:DescribeTopic`, `kafka-cluster:ReadData` |
| Group orders-dashboard | `kafka-cluster:DescribeGroup`, `kafka-cluster:AlterGroup` |

Compare the entire associated role ARN, including account and path. The same role name in another account is a different identity. Check the running workload separately because the association alone cannot confirm which credentials the client used.

Despite its name, `AlterGroup` is required for joining the group. A grant on another group does not cover this one. Review actual resource ARNs including the account, Region and cluster identifier. Check applicable conditions, boundaries and explicit denies. Use this checklist to review the deployed IAM policy for this consumer.

## 4. Diagnose the first failing check · 20 minutes

Save [client-path.py](client-path.py) and read the `Evidence` class. Each case changes one part of a known-good example. Unchanged later fields are placeholders when an earlier check fails. The script stops at the first discrepancy. Its labels suggest where to investigate and cannot establish a root cause.

Predict the difference between H, I and J. In H the partition leader connection times out. In I the coordinator connection times out. In J all broker paths work, but the only group join grant names `other`.

```bash
python3 client-path.py
```

Expected output

```text
A PASS sample
B CHECK target/listener
C CHECK workload identity
D CHECK bootstrap dns
E CHECK bootstrap tls
F CHECK bootstrap sasl
G CHECK metadata denied
H CHECK leader tcp
I CHECK coordinator tcp
J REVIEW AlterGroup on group/orders-dashboard
K UNKNOWN coordinator
L CHECK delivery
PASS 12 scenarios and 5 individual permission omissions
```

- **A–C** check the passing sample, wrong listener and unexpected workload role. Stop on an identity mismatch even if that role happens to have access.
- **D–G** distinguish name resolution, certificate negotiation, SASL authentication and a denied metadata operation. Inspect the specific error and target before proposing a permission change.
- **H–I** require the identity of the failing broker and the pod's network context. For H compare the leader before and after the incident. For I examine group membership and coordinator connectivity.
- **J–L** separate a mismatched group grant, missing evidence and delayed downstream delivery. Only J identifies a specific gap in the supplied permission inventory.

The exercise models approved action and resource pairs using short labels. It does not evaluate AWS policy documents or contact brokers. Five additional tests remove each required pair in turn.

**Challenge.** In a scratch copy, add `leader="tcp"` to J's `replace()` call. Predict the first finding. The original expectation now fails because the leader check comes first. Change J's expected string to `CHECK leader tcp` and rerun. Restore the leader path and the original expectation. The wrong group grant is still present. This is why an incident review must repeat the full check after each repair.

**Verify the role used by the running client.** An EKS Pod Identity association can take time to propagate. Credentials earlier in the SDK chain can still take precedence. Compare the effective account and assumed role with the approved binding without logging credentials. In this IPv4 example, private IAM uses port 9098 and public IAM uses 9198. Switching endpoints changes the network path and requires a separate access decision.

## 5. Hand off the incident · 5 minutes

You receive two more observations. Broker 2 is the new leader of partition 4. From the affected pod, its DNS name resolves but TCP 9098 times out. The same pod can still use brokers 1 and 3. Write a handoff that distinguishes facts from the investigation request.

> Partition 4 stopped progressing after leadership moved to broker 2. The dashboard pod resolves broker 2 but times out on TCP 9098. Brokers 1 and 3 remain reachable. The platform team will compare the broker 2 subnet path and endpoint health with the working paths. We will keep the IAM grants unchanged and verify partition progress, group stability and downstream order delivery after recovery.

**Exit check.** Draw the three broker roles on your own network diagram. Label the effective client security group, the return traffic path, the pod's IAM role and the three resource types in its access policy. Explain which observation would justify switching from a network investigation to an authorization review.

**Lab observation.** A client bootstrapped through broker 12. Partition 4 moved from broker 10 to broker 11. A fresh TLS consumer joined the group, read both test IDs and committed 2. The new leader passed certificate verification for the lab address and failed for a mismatched name. This exercised local mutual TLS. The private IAM endpoint response was simulated separately.

### Primary references

- [EKS Pod Identity Agent setup](https://docs.aws.amazon.com/eks/latest/userguide/pod-id-agent-setup.html)
- [Amazon MSK — Private client connectivity](https://docs.aws.amazon.com/msk/latest/developerguide/client-access.html) · [Listener ports](https://docs.aws.amazon.com/msk/latest/developerguide/port-info.html) · [Bootstrap response fields](https://docs.aws.amazon.com/msk/latest/developerguide/get-bootstrap-cli.html)
- [Amazon VPC — Network ACLs and security groups](https://docs.aws.amazon.com/vpc/latest/userguide/vpc-network-acls.html)
- [Amazon EKS — Pod Identity associations](https://docs.aws.amazon.com/eks/latest/userguide/pod-identities.html) · [SDK credential selection](https://docs.aws.amazon.com/eks/latest/userguide/pod-id-minimum-sdk.html)
- [Amazon MSK — IAM client configuration](https://docs.aws.amazon.com/msk/latest/developerguide/configure-clients-for-iam-access-control.html) · [Consumer permissions](https://docs.aws.amazon.com/msk/latest/developerguide/iam-access-control-use-cases.html) · [Actions and resources](https://docs.aws.amazon.com/msk/latest/developerguide/kafka-actions.html)
- [Apache Kafka — Consumer bootstrap servers](https://kafka.apache.org/41/configuration/consumer-configs/)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 099, Provisioning and configuration](099-provisioning-and-configuration.md)
