# Chapter 112 — Managed provisioning and client compatibility

[Previous · 111](111-iam-tls-and-kafka-permissions.md) · [Master contents](MASTER-TOC.md#part-19) · Part 19 · Google Cloud and managed Kafka

**60 minutes** · Professional · [Python 3.11+ offline lab](gcp-provision.py) · No cloud account or provisioning required

## 1. Review the request · 5 minutes

The orders team wants a new private Google Cloud Managed Service for Apache Kafka cluster. A developer has already sent and fetched one record in a separate sandbox. The deployment request includes these details.

| Item | Proposed design |
|---|---|
| Cluster | 6 vCPUs and 24 GiB of memory in one Region |
| Connectivity | Two connected subnets in distinct VPC networks in the cluster Region, with six and three usable free IP addresses |
| Orders topic | 12 partitions, replication factor 3, minimum ISR 2, 60 hours of history |
| Clients | Keyed producer, dashboard group consumer and a deployment job that describes the topic |
| Operations | A broker JMX collector feeds an alert for replication lag. The consumer restart test is pending. |

Would you approve this plan for a migration rehearsal? Look for failures that a standalone producer and consumer cannot expose. Your deliverable is a corrected plan with a separate acceptance test for every required operation.

## 2. Check the cluster and network · 15 minutes

A provisioning review answers two questions. Can the service create the requested infrastructure? Can that infrastructure handle the workload? Start with documented constraints, then measure performance in an isolated environment.

**Compute.** Google documents a minimum of three vCPUs and a memory range of 1 to 8 GiB per vCPU. For six vCPUs, the supported memory range by this rule is 6 to 48 GiB. The proposal uses 4 GiB per vCPU. Verify actual regional availability, project quotas and organizational policies separately.

**Broker allocation.** For a new cluster, divide total vCPUs by 15, round up and take at least three brokers. Google allocates the brokers across three zones. Use the actual broker inventory for an existing cluster. Scaling down redistributes vCPUs across the existing brokers and preserves their count.

**Private endpoints.** Budget one usable IP address per broker plus one for bootstrap in each connected subnet. For a private cluster, connect one to ten subnets. Google recommends planning for three times the minimum at the largest expected size. For six vCPUs with no planned growth that means twelve usable addresses per subnet. The worksheet enforces the allocation minimum only. The connected subnets must be in the cluster Region, with at most one connected subnet per VPC network. Count free, usable addresses after reservations and existing allocations.

| New cluster | Initial brokers | Addresses per connected subnet |
|---|---:|---:|
| 6 vCPUs | 3 | 4 |
| 45 vCPUs | 3 | 4 |
| 46 vCPUs | 4 | 5 |
| 60 vCPUs | 4 | 5 |
| 61 vCPUs | 5 | 6 |

**Growth check.** At 45 vCPUs a new cluster needs four addresses per subnet. At 46 it needs five. If that larger cluster later shrinks to 45 vCPUs and retains four brokers, it still needs five. Check actual broker and endpoint counts before releasing addresses. For a new cluster, confirm the Region before creation because the location cannot be edited later.

The proposed subnets have nine free addresses in total. The second still falls short by one. An unused address in the first network cannot satisfy a request in the second. Select an eligible subnet with room for planned growth, then repeat Chapter 110's DNS and broker path checks from both workload networks.

**Capacity evidence.** The six-vCPU example demonstrates arithmetic only. Before selecting a size, record expected producer bytes, consumer fan-out, concurrent replay traffic, message sizes, partition skew and latency objectives. Benchmark the application with a representative key distribution and a recovery load.

## 3. Separate client and operational dependencies · 15 minutes

Pin the application image, client library, serializer, authentication method and target cluster identity in the test record. Review the service's supported Kafka version and limitations against each required feature. Use Chapter 111's separate identities for the writer and reader.

| Dependency | Isolated test | Evidence required |
|---|---|---|
| Topic provisioning | Use the approved Google Cloud or supported Kafka API workflow to create a test topic. | Read back 12 partitions, replica assignments and effective configuration. Verify 60 hours equals 216,000,000 ms and check size-based retention limits. |
| Producer | Send a bounded batch with unique event IDs, keys, headers and representative payloads. Await acknowledgments. | Compare the accepted ledger with decoded target records. Record retries and uncertain results. |
| Consumer | Persist a sink effect, interrupt processing before commit, restart and rejoin the group. | Confirm group progress, correct per-key order and one durable effect per event ID despite possible redelivery. |
| Administration | Run the deployment job's exact describe operation under its normal identity. | Capture the result for the intended topic. Treat a timeout as unresolved until connectivity, permissions and compatibility are checked. |
| Replay | Read known historical orders from a controlled starting boundary. | Reconcile IDs and business effects against an independent ledger, including records near the required age. |

If the application depends on transactions, schema services or additional Admin APIs, record each as a separate requirement. A client library can expose a method that the service constrains. The cited service overview lists Kafka 3.7.1. Record the current service version before each rehearsal. The Apache Kafka 4.1.2 restart below is a separate test.

### Replace a broker JMX dependency

Java Management Extensions (JMX) expose management and monitoring data from Java processes. Google's managed service does not support direct broker JMX APIs. The team must preserve the alert's meaning when choosing a replacement. Two similarly named Cloud Monitoring signals answer different questions.

| Signal | Question |
|---|---|
| Broker replication metric `consumer_lag` | How far is a follower replica behind its partition leader? |
| Consumer group metric `offset_lag` | How far is the group's committed position behind the latest partition offset? |

For the old replication alert, start with the follower signal. For the dashboard, track group lag alongside the age of the latest verified order. Review metric resource types, labels, sampling, units and missing-data behavior. Send a controlled test notification through the alert route and verify both the firing and recovery messages. A notification test alone cannot prove that an actual replica problem will produce the expected metric.

## 4. Run the offline review · 20 minutes

Save [gcp-provision.py](gcp-provision.py) and inspect the `Plan` defaults. They represent a revised sample with six and five free addresses, completed client checks and a verified replacement alert. Case K reintroduces the original blockers. The script accepts whole vCPU and GiB inputs to keep the exercise small.

```bash
python3 gcp-provision.py
```

Expected output

```text
A REVIEW
B HOLD capacity
C HOLD capacity
D HOLD subnet-2
E HOLD inventory
F HOLD producer
G HOLD consumer_restart
H HOLD admin_describe
I HOLD broker-JMX
J HOLD alert-test
K HOLD subnet-2, consumer_restart, broker-JMX
L HOLD subnet-2
PASS 12 scenarios and 72 boundary checks
```

- **A–E** check a candidate plan, insufficient CPU, excessive memory, insufficient addresses and an empty subnet inventory.
- **F–H** isolate a producer error, an untested consumer restart and an unresolved administration call.
- **I–J** distinguish a direct JMX dependency from a replacement that still lacks evidence.
- **K** reports three independent blockers. Repairing connectivity alone leaves the consumer restart and monitoring work open.
- **L** tests the broker-count boundary. A new 46-vCPU cluster needs five addresses per connected subnet. The second subnet has four.

The lab checks six CPU counts, four memory values per count and three address counts per memory value. These 72 boundary checks cover the calculator's selected rules. The program does not inspect live quota, subnet Region, network identity, Kafka settings or benchmark results. REVIEW means the supplied checks passed and a human must evaluate the remaining evidence.

**Challenge.** In a scratch copy change case L from 46 vCPUs to 45. Keep 184 GiB of memory and the same address counts. Predict the result before running. The previous assertion should fail. Update L's expected result to `REVIEW` and rerun. Explain why lowering compute to fit the subnet could be a poor decision if a benchmark requires 46 vCPUs.

## 5. Issue the decision · 5 minutes

> Hold the proposed rehearsal. The network owner will provide enough free addresses in the second subnet and verify all broker paths. The application owner will repeat the group restart and reconcile downstream effects. The observability owner will replace the broker JMX dependency and demonstrate the replication alert. We will review the corrected plan alongside the quota check and load results.

**Exit check.** Identify which issue would prevent endpoint allocation, which could allow a cluster to run without an effective alert and which could repeat an order's business effect. Specify the evidence that closes each finding.

**Lab observation.** A fresh Kafka consumer restarted from the group’s committed positions and processed the remaining 12,000 records across twelve partitions. The final committed position was 3,000 on every partition. This tests restart behavior on Apache Kafka. Managed endpoint compatibility remains open.

### Primary references

- [Google Cloud — Cluster creation](https://docs.cloud.google.com/managed-service-for-apache-kafka/docs/create-cluster) · [Capacity planning](https://docs.cloud.google.com/managed-service-for-apache-kafka/docs/plan-cluster-size) · [Quotas and limits](https://docs.cloud.google.com/managed-service-for-apache-kafka/docs/quotas)
- [Google Cloud — Initial broker allocation](https://docs.cloud.google.com/managed-service-for-apache-kafka/docs/brokers) · [Private networking and subnet sizing](https://docs.cloud.google.com/managed-service-for-apache-kafka/docs/networking-kafka)
- [Google Cloud — Topic creation and settings](https://docs.cloud.google.com/managed-service-for-apache-kafka/docs/create-topic)
- [Google Cloud — Service limitations](https://docs.cloud.google.com/managed-service-for-apache-kafka/docs/overview) · [Monitoring metrics and JMX mappings](https://docs.cloud.google.com/managed-service-for-apache-kafka/docs/monitor-cluster)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 113, Cloud Monitoring, capacity and cost](113-cloud-monitoring-capacity-and-cost.md)
