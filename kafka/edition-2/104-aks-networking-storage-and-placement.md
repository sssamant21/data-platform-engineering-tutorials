# Chapter 104 — AKS networking, storage and placement

[Previous · 103](103-aks-with-strimzi-and-azure-event-hubs.md) · [Master contents](MASTER-TOC.md#part-18) · Part 18 · Azure, AKS and Event Hubs

**60 minutes** · Professional · [Python 3.11+ placement lab](aks-placement.py) · No Azure account required

## 1. Diagnose a pending broker · 5 minutes

For this branch of the orders case, the company requires direct control of Kafka brokers and has staffed an on-call rotation. The team runs Apache Kafka with Strimzi on AKS. Three brokers serve twelve partitions. Each partition has three replicas.

A worker node in zone B fails. Broker 1 needs a replacement node. Its pod remains Pending even though the dashboard shows spare CPU in zones A and C. Zone B itself is still healthy.

| Broker | Original zone | Existing Azure Disk | Spare eligible worker capacity in that zone |
|---|---|---|---|
| 0 | A | Zonal LRS in A | Yes |
| 1 | B | Zonal LRS in B | No |
| 2 | C | Zonal LRS in C | Yes |

Can the team restore broker 1 by adding a worker in C? First identify which placement rules, disk dependencies and client paths must hold at the same time. Use A, B and C as exercise labels. A real review needs the actual node topology labels and cloud disk identities.

## 2. Trace the client path · 10 minutes

A **listener** tells Kafka how to accept connections. The addresses that brokers advertise in metadata tell a client where to connect after bootstrap. A client can reach a bootstrap service and still fail when it tries to fetch from the leader of partition 4.

Assume an internal Strimzi listener and an application in another namespace of the same AKS cluster. Record the bootstrap address from the intended Kafka resource's listener status. Then compare the endpoints returned in client metadata with the individual broker paths.

| Observation from the application pod | First investigation |
|---|---|
| Bootstrap name does not resolve | Check the service name, namespace, cluster DNS and DNS egress rules. |
| Bootstrap works but broker 1 times out | Check the advertised address, broker pod readiness, relevant service endpoints, network policies and routing. |
| TCP connects but TLS fails | Compare the advertised hostname with the certificate names and confirm the client trusts the issuing authority. |
| Metadata works but the consumer cannot join | Identify the coordinator and examine its reachability, client identity and group permissions. |

Use the affected workload's network context. An operator's laptop may see different DNS or routing. An external client requires an appropriate listener with reachable advertised addresses. Exposing only an internal bootstrap service leaves the rest of the path unverified.

After node recovery, trace a known order from a test producer through a partition led by the recovered broker to an isolated sink. If the broker has no leaders, report that coverage gap and check replica progress separately.

## 3. Inspect placement and storage · 15 minutes

A **PersistentVolumeClaim (PVC)** is a workload's storage request. The bound **PersistentVolume (PV)** describes the storage Kubernetes made available. For an Azure Disk CSI volume, the volume handle identifies the underlying disk. CSI is the interface Kubernetes uses to request storage operations from the driver.

Trace the existing claim before proposing a repair. Follow the broker pod's volume reference to its PVC, read the bound PV name, then compare the PV's node affinity with the Azure disk's redundancy type and zone. Inspect attachment events and confirm whether the failed node still owns the attachment.

| Layer | Review evidence | What it establishes |
|---|---|---|
| AKS workers | Node zone labels, readiness, free requested CPU and memory, disk attachment limits | Where a replacement could fit |
| Pod scheduling | Node selectors, affinity, taints, tolerations and topology spread constraints | Which workers the scheduler may use |
| Storage | StorageClass, claim binding, PV affinity, disk SKU and attachment status | Which locations can use the existing volume |
| Kafka | Broker rack IDs, actual partition replicas, leaders and in-sync replicas | Whether copies are distributed across failure domains and caught up |

A zonal **locally redundant storage (LRS)** disk in B cannot attach directly to a node in C. **Zone-redundant storage (ZRS)** replicates disk data across zones in supported regions. For a ZRS design, verify the PV topology, driver support and previous attachment state before counting a different zone as usable. Inspect the actual disk even if a built-in AKS storage class normally selects ZRS. Existing volumes and custom classes can differ.

**Check the disk actually bound to the claim.** The incident deliberately uses zonal LRS. Microsoft documents ZRS for built-in AKS disk classes on zonally deployed clusters starting with Kubernetes 1.29, with an LRS exception for `managed-csi-premium-v2`. Check the installed class, region, disk resource and PV topology. A newer default does not change the evidence for an existing disk.

For new claims, a compatible StorageClass with `volumeBindingMode: WaitForFirstConsumer` lets provisioning account for where the first consuming pod can run. It cannot relocate a previously bound zonal disk.

Strimzi rack awareness can use `topology.kubernetes.io/zone` to expose failure domains to Kafka. Kubernetes topology spread rules influence where pods run. Kafka replica assignments determine which brokers store a partition. Check both after deployment. With exactly three brokers and replication factor three, moving broker 1 into zone A puts two replicas of every partition in A. Losing A next would leave at most one surviving replica per partition. Inspect the KRaft controller quorum separately before further disruption.

**Incident answer.** Restore eligible worker capacity in B and verify safe detachment from the old node. A worker in C alone cannot satisfy the existing disk constraint. If B is unavailable across the zone, assess surviving replicas and the controller quorum. Escalate to the tested recovery procedure. Avoid deleting claims or forcing attachment while the previous writer may still be active.

## 4. Test the candidate zones · 20 minutes

Save [aks-placement.py](aks-placement.py) and read the `Plan` defaults. Each field represents a set of zones that pass one test. In this simplified model each zone has one hypothetical replacement worker. A real scheduler must find a **single node** meeting every requirement. Two workers in the same zone can each pass different tests without either being usable.

| Filter in the initial incident | Permitted zones |
|---|---|
| Healthy zones | A, B, C |
| Free worker capacity | A, C |
| Hard scheduling rule for broker 1 | B |
| Bound volume compatibility | B |

The intersection is empty. Predict the result if you add capacity in B, then predict what happens if B becomes unavailable. Run the file from its directory.

```bash
python3 aks-placement.py
```

Expected output

```text
PASS 512 placement combinations
A HOLD placement
B CANDIDATE B
C HOLD placement
D HOLD placement
E CANDIDATE A,C
F HOLD attachment
G HOLD listener
H UNKNOWN evidence
I UNKNOWN evidence
```

The lab checks eight possible subsets each for capacity, scheduling and volume topology, giving 8 × 8 × 8 = 512 combinations with healthy zones held constant. Nine scenarios add incident-specific checks.

- **A and B** show the original node failure and the effect of restoring capacity in B.
- **C and D** remove zone B. D models a separate, prevalidated ZRS design with volume compatibility across all three zones. Its hard scheduling rule still requires B.
- **E** also allows scheduling in A or C. Both become candidates in this model. If only one has a verified client path, restrict the shortlist to that zone. Either choice places two brokers in one remaining zone. Recalculate the exposure to another failure before authorizing a temporary exception.
- **F and G** show why attachment ownership and the client path need their own checks. A listener failure can prevent service recovery even after scheduling succeeds.
- **H and I** distinguish missing or invalid topology evidence from a known empty intersection.

**Challenge.** In a scratch copy change only case A to `Plan(scheduling=ZONES)`. Its result stays HOLD because the disk still requires B. Now give that hypothetical case `volume=ZONES` as well. The original assertion should fail with candidates A and C. Update its expected string to `CANDIDATE A,C` and rerun. These edits compare designs. They do not convert a live disk.

The optional `reachable` zone set limits the shortlist to independently verified paths. An empty set holds the listener check. Unknown path evidence yields UNKNOWN. The code evaluates synthetic conditions in sequence. CANDIDATE indicates that the supplied checks passed. Actual pod placement, CSI attachment, Kafka readiness and client delivery each require independent observations.

**Separate scheduling from service recovery.** Capacity in B can resolve the scheduling constraint while the original disk is still attached elsewhere. Record the volume identity and verify safe detachment before reattachment. After the replacement starts, test each advertised endpoint from the intended workload. A successful bootstrap connection can coexist with a failed leader path.

## 5. Write the recovery handoff · 10 minutes

Submit a short decision with the immediate action, the owner and the evidence required before resuming maintenance.

> Broker 1 is waiting for a worker in B. Its scheduling rule and bound LRS disk both require that zone. The AKS team will restore capacity in B and verify that the old attachment has cleared. The Kafka team will confirm broker registration, controller health and full ISR recovery across all twelve partitions. The application owner will verify order delivery from the affected network path before maintenance resumes.

**Exit exercise.** Explain why increasing total cluster CPU can leave a pod Pending, why a ZRS disk cannot override hard scheduling rules and why a successful bootstrap connection is insufficient to close this incident.

**Lab observation.** On a disposable Kubernetes cluster, the scheduler rejected a pod pinned to worker A because its volume required worker B. Returning to B recovered the same volume and the marker offset-104. The volume used local storage. An Azure Disk attachment still needs a separate test.

### Primary references

- [Microsoft Learn — AKS zones and zonal disk restrictions](https://learn.microsoft.com/en-us/azure/aks/reliability-availability-zones-configure)
- [Microsoft Learn — Azure Disk CSI storage classes](https://learn.microsoft.com/en-us/azure/aks/create-volume-azure-disk) · [Managed disk redundancy](https://learn.microsoft.com/en-us/azure/virtual-machines/disks-redundancy)
- [Kubernetes — Volume binding modes](https://kubernetes.io/docs/concepts/storage/storage-classes/) · [Pod topology spread constraints](https://kubernetes.io/docs/concepts/scheduling-eviction/topology-spread-constraints/)
- [Strimzi — Listeners, node pools and rack awareness](https://strimzi.io/docs/operators/latest/deploying.html)
- [Apache Kafka — Consumer bootstrap discovery](https://kafka.apache.org/41/configuration/consumer-configs/)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 105, Microsoft Entra ID, TLS and authorization](105-microsoft-entra-id-tls-and-authorization.md)
