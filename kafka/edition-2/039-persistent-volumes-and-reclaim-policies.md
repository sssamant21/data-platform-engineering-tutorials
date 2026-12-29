# Chapter 039 — Persistent volumes and reclaim policies

[Previous · 038](038-node-pools-scheduling-and-rack-awareness.md) · [Master contents](MASTER-TOC.md#part-07) · Part 07 · Kubernetes and Strimzi administration

**60 minutes** · Storage investigation · Paper or [read-only Bash inspection](trace-storage.sh) · Strimzi 1.0.1

A broker Pod is Pending after a worker outage. A teammate suggests deleting its storage claim so Kubernetes can create a new one in another zone. The node pool says `deleteClaim: false`. **Does that protect the disk if someone deletes the claim directly?**

Trace each broker to its backing storage, predict what three different deletion requests would do and decide whether the suggested repair is safe. This lesson contains no deletion commands.

## 1. Follow the storage chain · 10 minutes

A Kafka broker writes log segments and indexes to storage mounted inside its container. A replacement Pod can have a different UID and still use the same disk. To verify continuity, follow the storage references.

| Object | Scope | Evidence to collect |
|---|---|---|
| KafkaNodePool | Namespace | Storage type, volume IDs, requested capacity and `deleteClaim` for each persistent volume |
| Pod | Namespace | Worker name, container volume mounts and `spec.volumes[].persistentVolumeClaim.claimName` |
| PersistentVolumeClaim (PVC) | Namespace | Claim UID, phase, StorageClass and `spec.volumeName` |
| PersistentVolume (PV) | Cluster | PV UID, `spec.claimRef`, reclaim policy, driver and node affinity |
| Backing storage | Storage system | Verified disk or filesystem identity, location, attachment and recovery evidence |

A **PVC** is a request for storage. A **PV** represents storage made available to Kubernetes. A **StorageClass** describes how a provisioner should supply a volume. For a CSI volume, the Container Storage Interface driver connects Kubernetes to the storage platform. Match the driver and volume handle to the provider inventory through an authorized channel.

Check both directions. The PVC names the PV. The PV’s claim reference should point back to the same namespace, claim name and UID. As in [Chapter 037](037-reconciliation-and-resource-ownership.md), a reused name can hide a replacement object.

For a broker with multiple JBOD volumes, use one inventory row per volume. Match the container mount to the Pod volume by name before looking up its claim. Record which volume carries KRaft metadata. A missing metadata directory can affect controller recovery even when data disks are intact.

## 2. Separate two deletion decisions · 10 minutes

Strimzi and Kubernetes make decisions at different points in the storage lifecycle.

1. **Will Strimzi remove the claim?** For persistent storage, `deleteClaim` controls automatic claim deletion when the corresponding Kafka node is removed. The Strimzi 1.0.1 default is false. Check the actual configuration and the operation being performed.
2. **What happens when a claim is deleted?** The bound PV’s `spec.persistentVolumeReclaimPolicy` controls reclamation. Inspect the PV itself. The StorageClass shows the provisioning policy and may differ from an existing PV.

| Operation | Expected claim behavior | What to verify |
|---|---|---|
| Replace only the Pod, keeping the same Kafka node and storage | Its persistent claim normally remains bound. | Confirm the new Pod references the original PVC and PV identities. |
| Remove a Kafka node with `deleteClaim: false` | Strimzi leaves the persistent claim in place under the normal node removal workflow. | Verify the retained PVC, PV and storage charges. |
| Remove a Kafka node with `deleteClaim: true` | Strimzi requests claim deletion. | Follow the PV policy after the claim is released. |
| Delete the PVC directly or delete its namespace | The claim is targeted independently of Strimzi’s retention setting. | Check protection, reclaim policy and the actual backend outcome. |

Deleting the Kafka custom resource can remove multiple nodes. Inventory each affected claim before evaluating cluster teardown. Deleting the underlying Kubernetes cluster or destroying a local lab can also remove the infrastructure holding the data. A Strimzi setting alone cannot preserve that infrastructure.

### After a PVC is deleted

- **Retain** leaves the released PV and existing data for administrator-managed reclamation. A new claim with the old name does not automatically acquire the old UID or recover the disk.
- **Delete** requests deletion of the PV and backing asset when the provisioner supports that behavior. Verify the provider outcome. A dynamically provisioned volume inherits its StorageClass policy, which defaults to Delete if omitted.

Kubernetes can delay PVC deletion while a Pod object uses the claim. A claim marked Terminating can therefore still appear in inventory. Treat a deletion timestamp as an active incident signal. Preserve the evidence and investigate the dependency before taking further action. Do not strip finalizers to clear the status.

## 3. Investigate the Pending broker · 15 minutes

Use this synthetic deployment in namespace `kafka-prod`. Each broker has one persistent data volume. Brokers 10 and 11 share pool `data`. Broker 12 belongs to a separate pool `archive` with a different claim deletion setting. Claim and volume names are shortened. The final column comes from the existing PV, not from the current StorageClass.

| Broker | Pod | PVC and UID | PV | Allowed zone | deleteClaim | PV policy |
|---:|---|---|---|---|---|---|
| 10 | orders-data-10 | data-10 / c10 | pv-a | A | false | Delete |
| 11 | orders-data-11 | data-11 / c11 | pv-b | B | false | Retain |
| 12 | orders-archive-12 | data-12 / c12 | pv-c | C | true | Retain |

Broker 10’s original worker failed. Its replacement Pod references `data-10`. The PVC remains Bound to `pv-a`. The PV points back to `kafka-prod/data-10` with UID `c10`. The provider confirms a zonal disk in A. Scheduling events report a volume node affinity conflict. The only workers with free capacity are in B and C.

**Before reading further**, predict what happens if someone deletes data-10 directly. Would removing broker 12 have the same effect on its disk?

### Decision for broker 10

**Hold the PVC deletion.** The evidence identifies a placement conflict. The claim still points to the original storage. Direct deletion bypasses the operator’s automatic retention setting, and this PV has a Delete policy. Once protection clears, the disk could be removed. A newly provisioned blank volume would not contain the broker’s existing log. Compare the original PVC UID with the PV’s `spec.claimRef.uid` before treating a same-name replacement as the original claim.

Review these options in order.

1. Confirm worker availability, resource requests, taints, topology rules and disk attachment status. Check that the failed worker cannot continue writing before any recovery involving reattachment.
2. Restore compatible capacity in A if possible. Verify that the replacement Pod mounts the expected storage and that its broker identity and replica catch-up are correct.
3. If A cannot return, escalate to the approved recovery procedure. Review healthy replicas, ISR, potential data loss and available recovery copies before choosing a rebuild or storage restore. Recheck controller quorum conditions for any combined-role node.

For broker 12, normal node removal with `deleteClaim: true` requests PVC deletion. Its Retain policy leaves the released PV for manual handling. The disk may continue to incur cost. Neither a released PV nor a Bound claim proves that the stored data is usable.

**Why didn’t scheduling move the disk?** A StorageClass using `WaitForFirstConsumer` can defer initial provisioning or binding until the scheduler knows a Pod’s placement constraints. That helps initial placement. It cannot transport an existing zonal disk to another zone. Review [Chapter 038](038-node-pools-scheduling-and-rack-awareness.md) for the separate Pod placement rules.

## 4. Inspect the disposable lab · 10 minutes

If the [Chapter 016 lab](016-bootstrap-a-kraft-cluster.md) is running, use Bash on Linux or WSL 2 with the original workspace helper, kubectl and jq. Otherwise use the paper evidence above. The helper assumes the original single Pod and single PVC. It reports the mount path from the Pod specification. This cannot establish that the filesystem is mounted inside a running container.

```bash
bash trace-storage.sh
```

The [inspection script](trace-storage.sh) checks the dedicated workspace and uses the `kind-kafka-ed2` context. It reads the selected Pod and PVC in `kafka-lab` and the specific cluster-scoped PV named by the claim. Reading that PV requires permission beyond namespaced PVC access. If access is denied, obtain the missing fields from the storage owner.

Compare the output with [kraft-lab.yaml](kraft-lab.yaml). The `dual` pool uses JBOD volume 0, a 5Gi request, StorageClass `standard`, `deleteClaim: false` and `kraftMetadata: shared`. Read the live PV policy from `volume.policy`. Do not infer it from the class name.

| Script output | Interpretation |
|---|---|
| `pod.claim` and `pvc.claim` | The Pod’s referenced claim and the object retrieved in its namespace |
| `pvc.uid` and `pvc.pv` | Claim identity and bound volume name. The script checks the PV’s reverse reference. |
| `volume.uid` and `volume.policy` | Volume object identity and current reclaim policy |
| `volume.driver` and `volume.nodeAffinity` | CSI driver and placement restrictions when present. A null CSI driver can indicate another volume type. |

For this class-backed lab, the helper requires a reported PVC capacity and matching nonempty storage class names on the claim and volume. Other deployments may intentionally use classless volumes. The helper matches the claim to the Kafka container mount and repeats the Pod, PVC and PV identity checks, including the reclaim policy, to catch changes during collection. The queries are separate observations. Before acting, recheck the PV and backend mapping. The helper omits the provider volume handle and cannot verify attachment, backups or disk contents. Keep the output private.

## 5. Write a storage handoff · 10 minutes

Prepare one row per mount for each affected broker. Include the observed time, Kafka node ID, namespace, Pod UID, PVC name and UID, PV name and UID, reclaim policy, allowed topology and the storage owner’s verified asset reference. Record unresolved fields explicitly.

A colleague finds a different PV referencing `kafka-prod/data-11` with UID `old-c11`. The current claim UID is `c11`. **Keep both objects out of cleanup until their histories are reconciled.** A matching name cannot establish that the released volume is disposable.

**Example update**

> Broker 10 is Pending because its bound volume requires zone A and eligible capacity is currently available only in B and C. The PV uses Delete, so we have held the proposed claim deletion. The infrastructure team will restore compatible capacity and verify attachment. The Kafka team will confirm broker identity, replica catch-up and application recovery before closing the incident.

## 6. Check your understanding · 5 minutes

1. Does `deleteClaim: false` block direct PVC deletion?
2. The StorageClass now says Retain and the existing PV says Delete. Which policy governs this PV?
3. What does a Released PV with Retain tell you about recovery?
4. What should you do if the PV’s claim UID differs from the live PVC UID?

**Answers**

1. No. It controls Strimzi’s automatic handling of the claim during node removal.
2. Use the current policy on the PV itself.
3. The storage is retained for manual handling. Verify its identity, integrity and recovery procedure before use.
4. Stop. Recheck the namespace, resource history and provider mapping before proceeding.

## Primary references

- [Strimzi 1.0.1 · PersistentClaimStorage and deleteClaim](https://strimzi.io/docs/operators/1.0.1/configuring)
- [Strimzi 1.0.1 · Node pool storage and PVC lifecycle](https://strimzi.io/docs/operators/1.0.1/deploying)
- [Kubernetes · Binding, in-use protection and reclamation](https://kubernetes.io/docs/concepts/storage/persistent-volumes/)
- [Kubernetes · StorageClass reclaim policies and volume binding modes](https://kubernetes.io/docs/concepts/storage/storage-classes/)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 040, Requests, limits and disruption budgets](040-requests-limits-and-disruption-budgets.md)
