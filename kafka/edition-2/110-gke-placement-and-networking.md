# Chapter 110 — GKE placement and networking

[Previous · 109](109-gke-with-strimzi-and-managed-service-for-apache-kafka.md) · [Master contents](MASTER-TOC.md#part-19) · Part 19 · Google Cloud and managed Kafka

**60 minutes** · Professional · [Python 3.11+ offline lab](gke-paths.py) · No cloud account required

## 1. Find the missing path · 5 minutes

At 10:00 UTC the orders dashboard consumes all twelve partitions. At 10:05 partition 4 changes leaders from broker 0 to broker 1. The dashboard pod in zone A can still retrieve metadata, but partition 4 stops progressing. A test client in zone B fetches that partition successfully.

The team proposes moving the dashboard to B. Would that repair the underlying problem?

Your job is to map the workload's location, follow the broker address that the client actually uses and explain why a leadership change can reveal an existing network fault. Use A, B and C as short zone labels for this exercise.

## 2. Verify the placement assumptions · 10 minutes

A regional GKE cluster replicates its Kubernetes control plane across zones. In GKE Standard, check which zones the node pools actually use. Then locate each application pod on its node. Several replicas can still share a failure domain.

| Evidence | Question to answer |
|---|---|
| Pod namespace, service account, labels and node | Which workload and policy context produced the observation? |
| Node pool and node label `topology.kubernetes.io/zone` | Where did the connection originate? |
| Kafka metadata with a UTC timestamp | Which broker led each partition at the time? |
| Broker endpoints returned to that client | What hostname and port did the client use after bootstrap? |
| Group assignment and committed positions | Which partitions did this client actually own, and where did progress stop? |

**For Strimzi on GKE**, inventory Kafka pods, worker zones, controller quorum and partition replicas separately. Check topology spread and rack awareness against actual placement. For a broker with a zonal Persistent Disk, inspect the bound volume's node affinity. A replacement pod needs a compatible worker in that disk's zone. A StorageClass using `WaitForFirstConsumer` can coordinate initial provisioning with scheduling. It cannot move an existing zonal disk to another zone.

**For Google's managed Kafka service**, the client runs on GKE while Google manages brokers in a separate tenant network. Use broker IDs and advertised endpoints from the service. Avoid inferring a broker's physical zone from its numeric ID, a client subnet or an endpoint IP. The client-side zone is sufficient for this lab.

## 3. Trace both network designs · 15 minutes

A bootstrap address gives the client an entry point for discovering Kafka metadata. A normal leader fetch uses the address advertised for the current leader. Group operations can use a different broker acting as coordinator. Record those connections separately.

### Internal Strimzi listener

Assume the client and Strimzi brokers share a GKE cluster in different namespaces. Start with the configured internal listener and the bootstrap address in the Kafka resource's status. From the affected workload, compare the returned broker names with the intended listener, service endpoints and ready pods.

Check DNS egress, the application's egress policy and the broker's ingress policy. When both pods are isolated in the relevant directions, both sides must allow the connection. Inspect the effective policies selected by the actual pod and namespace labels. Also check routing, applicable firewall rules and broker availability. A timeout by itself cannot identify which rule failed.

### Managed Kafka with private access

This exercise uses a private cluster and an approved VPC network. Use a connected subnet in the cluster’s region. Google allows at most one connected subnet per VPC network for this cluster. Client zones A, B and C do not require three separate subnet connections in the same VPC. The service creates private DNS entries and Private Service Connect endpoints for bootstrap and individual brokers. Private Service Connect gives clients private addresses in the consumer network for reaching a service hosted elsewhere.

For a new 60-vCPU managed cluster, plan for four brokers and one bootstrap endpoint. If an existing cluster already has five brokers, the same 60-vCPU target still needs at least six usable addresses per connected subnet. The worksheet function `endpoint_ips(60, 5)` returns 6. It estimates the endpoint requirement only. Check actual broker inventory, available addresses, update constraints and growth margin separately.

For three brokers, budget **four endpoint IP addresses per connected subnet** for the Kafka cluster. Leave capacity for growth and other subnet users. These addresses serve the bootstrap endpoint and the three broker endpoints. They do not represent four brokers.

Use the service-provided bootstrap hostname and port. Record DNS answers from the client network for every advertised broker name. The same names can resolve to different IPs in different connected networks. Avoid copying a working IP from another network into client configuration.

### Compare observations in order

1. Confirm the same project, cluster, listener, client identity and time window.
2. Verify DNS resolution from each representative workload. Preserve the advertised hostname for TLS validation.
3. Record TCP establishment and TLS verification separately. Compare one failing path with working paths to the same broker and from the same source.
4. Verify client authentication, metadata retrieval, group operations and actual reads. A successful TLS handshake alone cannot demonstrate a successful fetch.
5. Compare partition progress and downstream order IDs. Keep missing observations marked unknown.

## 4. Reproduce the incident · 20 minutes

The following synthetic observations come from three equivalent test clients, one per zone. Each checks the same twelve partitions using a separate test group and an isolated sink. Sharing one ordinary group would distribute those partitions across the members. The table summarizes transport through server TLS verification. Bootstrap succeeds in all three zones.

| Client location | Broker 0 | Broker 1 | Broker 2 |
|---|---|---|---|
| A | OK | TCP timeout | OK |
| B | OK | OK | OK |
| C | OK | OK | OK |

Before the change, broker 0 leads the even partitions and broker 2 leads the odd partitions. Broker 1 hosts followers only for this topic. Then broker 1 becomes leader of partition 4. The network observations stay the same.

**Predict the impact.** Which partitions have an unreachable leader from each zone before and after the change? Which path should the network team examine first?

Save [gke-paths.py](gke-paths.py) and run it from its directory.

```bash
python3 gke-paths.py
```

Expected output

```text
PASS 512 path combinations and 6 invalid inputs
before {'A': [], 'B': [], 'C': []}
after {'A': [4], 'B': [], 'C': []}
repaired {'A': [], 'B': [], 'C': []}
```

An empty list means every current leader has a working transport path from that test client. The initial empty list for A hides a broken path to a follower. In the final row, the path has been repaired while leadership remains unchanged.

The lab enumerates two states for each of nine paths, giving 2⁹ = 512 matrices. For this exhaustive check, a separate fixture assigns four leaders to each broker so every path can affect the result. Six invalid inputs test missing or inconsistent evidence. The checker requires integer broker and partition identifiers. A Boolean can compare equal to 0 or 1 in Python, so it must be rejected explicitly. The model assumes leader reads and fixed metadata during each snapshot. It does not simulate retries, follower fetching, coordinator failures or a real group rebalance.

**Challenge.** In a scratch copy, change the line defining `after` to the following.

```python
after = before | {4: 1, 7: 1}
```

Zone A should now list partitions 4 and 7. B and C should remain clear. Restore the original line, then change the incident's `tcp` value to `tls`. The affected partition stays the same, but the next evidence to inspect changes from transport reachability to the certificate chain, hostname and trust settings.

For a production group, intersect the affected partitions with the assignments of each member. A client in A that owns neither 4 nor 7 may continue processing normally while a broader network risk remains.

In the endpoint worksheet, zero existing brokers means a new cluster. An inventory of only one or two brokers for an existing managed cluster is incomplete. Refresh the inventory before estimating address demand.

**Repeat the path check after an election.** Save a complete partition-to-leader map alongside the client probes. If the map changes during collection, refresh it before attributing failures. A missing partition leaves the result unknown. Repeat the matrix after the repair and verify consumer progress separately. A successful TCP connection alone gives no evidence of authorization or delivery.

## 5. Write a recovery handoff · 10 minutes

> Partition 4 stopped progressing from zone A when its leader changed to broker 1. Clients in B and C reach broker 1, and A reaches brokers 0 and 2. The platform team will compare DNS answers, endpoint health and effective network rules for the A-to-1 path. The application owner will verify partition 4 progress and reconcile order IDs after the repair.

Moving the dashboard to B could temporarily restore service if the new placement has capacity and the group recovers successfully. It leaves the failing path in A unresolved. Before closing the incident, verify all nine paths again, check current leader and coordinator reachability and confirm downstream freshness. Keep separate evidence for the temporary mitigation and the repair.

**Exit exercise.** Explain how the investigation changes if broker 1 fails from all three zones, or if every broker fails only from A. Identify the common destination in the first case and the shared client-side dependencies in the second. Treat both as hypotheses until the service and network evidence agree.

**Lab observation.** The test mapped twelve real Kafka leaders to three logical client locations. Redirecting one A-to-broker-1 probe to a closed port identified partitions 1, 4, 7 and 10 as exposed. All nine TCP probes passed after the substitution was removed. Three independent groups later read all twelve test records. These were loopback probes on one host.

### Primary references

- [Google Cloud — Regional GKE clusters](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/regional-clusters) · [Persistent volume topology](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/persistent-volumes)
- [Google Cloud — Managed Kafka networking, DNS and subnet sizing](https://docs.cloud.google.com/managed-service-for-apache-kafka/docs/networking-kafka)
- [Google Cloud — Existing broker counts during cluster updates](https://docs.cloud.google.com/managed-service-for-apache-kafka/docs/update-cluster)
- [Strimzi — Internal listeners and rack awareness](https://strimzi.io/docs/operators/latest/deploying.html)
- [Kubernetes — NetworkPolicy behavior](https://kubernetes.io/docs/concepts/services-networking/network-policies/)
- [Apache Kafka — Consumer bootstrap discovery](https://kafka.apache.org/41/configuration/consumer-configs/)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 111, IAM, TLS and Kafka permissions](111-iam-tls-and-kafka-permissions.md)
