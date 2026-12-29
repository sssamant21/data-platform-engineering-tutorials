# Chapter 038 — Node pools, scheduling and rack awareness

[Previous · 037](037-reconciliation-and-resource-ownership.md) · [Master contents](MASTER-TOC.md#part-07) · Part 07 · Kubernetes and Strimzi administration

**60 minutes** · Placement audit · Paper or [Python 3.11+ worksheet](placement-audit.py) · No cluster required

Six Kafka broker Pods are Ready. Two run in each of three availability zones. The infrastructure team plans maintenance that could disconnect zone A. **Can every partition still accept writes with the required durability?**

You will map broker IDs to workers, compare Kafka rack IDs with Kubernetes zones and calculate the surviving in-sync replicas for each partition. This exercise uses synthetic evidence for Strimzi 1.0.1 and Kafka 4.1.2. The single-node course lab cannot demonstrate zone resilience.

## 1. Identify the three placement decisions · 10 minutes

A **failure domain** is a set of resources that could become unavailable together. A worker host is one domain. An availability zone containing several workers is a larger one.

| Decision | Responsible component | Evidence |
|---|---|---|
| Which Kafka processes should exist? | Strimzi Cluster Operator reconciling the KafkaNodePool | Pool roles, replica count and assigned node IDs |
| Which worker runs a Pod? | Kubernetes scheduler | Pod `spec.nodeName` and the worker’s topology labels |
| Which brokers hold a partition? | Kafka replica assignment | Topic description with leader, replicas and ISR |

A Strimzi **KafkaNodePool** groups Kafka nodes that share configuration. A cloud provider’s worker node pool groups Kubernetes machines. A matching name between the two does not bind Kafka Pods to those machines.

A Kafka **rack** is a placement identifier for a broker. In this exercise each rack represents a zone. Kafka uses these identifiers when making rack-aware assignments. Kubernetes schedules Pods without consulting the list of replicas for each Kafka partition.

Use [Chapter 037](037-reconciliation-and-resource-ownership.md) to distinguish the desired pool configuration from its generated Pod definitions and current running Pods.

## 2. Read the intended configuration · 10 minutes

The following fragments belong to **different** resources. They omit required fields and are for review only. The training cluster is named `training` and the dedicated broker pool is named `brokers`.

### Kafka resource

```yaml
spec:
  kafka:
    rack:
      type: topology-label
      topologyKey: topology.kubernetes.io/zone
```

Strimzi uses the scheduled worker’s zone label to set the broker rack. Verify that the relevant workers have correct topology labels and that the deployment has the access required to discover them. Check the effective rack values in broker metadata after reconciliation.

### KafkaNodePool resource

```yaml
metadata:
  name: brokers
  labels:
    strimzi.io/cluster: training
spec:
  replicas: 6
  roles:
    - broker
  template:
    pod:
      topologySpreadConstraints:
        - maxSkew: 1
          minDomains: 3
          topologyKey: topology.kubernetes.io/zone
          whenUnsatisfiable: DoNotSchedule
          labelSelector:
            matchLabels:
              strimzi.io/cluster: training
              strimzi.io/pool-name: brokers
```

The selector counts matching Pods in the same namespace. The zone label defines the domains. With three eligible zones, `maxSkew: 1` limits how far the incoming Pod’s projected zone count can exceed the smallest eligible count. Starting at 2, 2, 1, the sixth matching Pod fits the zone with one Pod. Adding it to a zone with two would produce a skew of two.

Count eligible topology domains using the node inclusion policies. By default node affinity is honored and node taints are ignored for this count. Other scheduling checks can still reject nodes in a counted zone. With fewer than three eligible zones, `minDomains: 3` makes the scheduler use zero as the global minimum. With two eligible zones already holding one matching Pod each, a third Pod would raise one count to two. Under this hard constraint it stays Pending. Check Kubernetes version support, eligible nodes, resource requests, taints, affinity and volume topology before diagnosing a capacity shortage.

Use the actual Pod labels when checking the selector. A selector that misses the broker Pods can give a misleadingly low count in every zone. This rule applies to incoming Pods. It does not automatically redistribute running Pods or move Kafka partition replicas. A zone rule also permits multiple Pods on a single worker. Review host-level spread or anti-affinity separately if a worker failure must be tolerated.

## 3. Join the evidence by broker ID · 15 minutes

Collect observations from the same cluster and time window. For a real review, include namespace, cluster ID, Pod UID and collection time. The following names and zone codes are shortened for the exercise.

| Broker ID | Pod | Worker | Worker zone | Effective broker rack |
|---:|---|---|---|---|
| 10 | training-brokers-10 | w1 | A | A |
| 11 | training-brokers-11 | w2 | A | A |
| 12 | training-brokers-12 | w3 | B | B |
| 13 | training-brokers-13 | w4 | B | B |
| 14 | training-brokers-14 | w5 | C | C |
| 15 | training-brokers-15 | w6 | C | C |

1. Identify the broker pool and its node IDs from the operator’s status. Confirm each broker ID against the running broker configuration or registration. A Pod name alone is weak evidence.
2. Read each Pod’s `spec.nodeName`. Resolve that worker’s `topology.kubernetes.io/zone` label and compare it with infrastructure inventory.
3. Match the effective Kafka rack to the worker zone. A missing or conflicting mapping makes the placement conclusion uncertain.
4. Obtain the current topic description and look up every assigned broker ID, including replicas outside the ISR.

The `orders` topic has replication factor three. All three partitions have leaders. The cluster includes an older assignment from before zone-aware placement was configured.

| Partition | Leader | Assigned replicas | Current ISR |
|---|---:|---|---|
| P0 | 10 | 10, 12, 14 | 10, 12, 14 |
| P1 | 11 | 10, 11, 14 | 10, 11, 14 |
| P2 | 13 | 11, 13, 15 | 11, 13 |

**Before continuing**, write the assigned zones beside each row. Then cross out every broker in A. Count only the remaining members of the original ISR. Which partition has a placement problem? Which has a replication problem?

The workload uses `acks=all` and `min.insync.replicas=2`. Assume dedicated controllers retain a communicating majority, surviving brokers have sufficient capacity and no lagging follower catches up during the count. [Chapter 020](020-replica-placement-and-in-sync-replicas.md) explains why an assigned copy outside the ISR cannot be counted toward the minimum.

## 4. Test one zone loss at a time · 10 minutes

Run from the Edition 2 directory. On Windows with the Python 3.13 launcher, substitute `py -3.13` for `python3`.

```bash
python3 placement-audit.py
```

Each list shows the surviving ISR counts after losing **A, B and C**, in that order. Each trial starts from the original snapshot.

```text
P0 | zones=ABC | surviving ISR=[2, 2, 2] | below minimum=[]
P1 | zones=AAC | surviving ISR=[1, 3, 2] | below minimum=['A']
P2 | zones=ABC | surviving ISR=[1, 1, 2] | below minimum=['A', 'B']
```

| Partition | After losing A | Consequence |
|---|---|---|
| P0 | 12 and 14 remain in sync | Two copies survive. Leader 10 is gone, so leadership must recover. |
| P1 | Only 14 remains in sync | Losing A removes both 10 and 11, even though they ran on different workers. |
| P2 | Only 13 remains in sync | Broker 15 is still assigned in C but was already outside the ISR. |

**Hold the zone A maintenance.** P1 and P2 would both fall below the minimum. Even P0 can experience an interruption while its leader and ISR change. The worksheet counts surviving copies. It cannot predict election success, how long requests wait or whether clients can reach the replacement leader.

## 5. Compare proposed corrections · 10 minutes

Run these trials separately. The third intentionally exits with code 2.

```bash
python3 placement-audit.py --trial move
python3 placement-audit.py --trial recover
python3 placement-audit.py --trial drift
```

| Trial | Assumed change | Decision |
|---|---|---|
| move | P1 now has fully in-sync replicas 10, 12 and 14. | P1 spans three zones. P2 still fails the A and B tests. |
| recover | Keep the P1 change and return broker 15 to P2’s ISR. | Every partition retains two in-sync copies under each modeled single-zone loss. Continue the wider review. |
| drift | Return to the original assignment, but broker 11 reports rack B while its worker is in A. | Stop and verify the mapping. The script identifies broker 11. |

These are hypothetical final states. The script performs no reassignment. In the move example, P0 and P1 share the same broker set. That satisfies this zone test while concentrating work on three brokers. Check bytes, traffic, leader distribution and spare capacity before choosing an actual destination.

For P2, investigate why broker 15 fell behind. Check storage latency, network throughput and broker errors. Require sustained catch-up evidence. For P1, plan a reviewed reassignment after checking capacity, then verify final replicas and ISR. Changing a rack label cannot relocate existing data.

Repeat the assessment for all affected topics and internal partitions. Map dedicated controller voters to actual workers separately using [Chapter 031](031-controller-roles-and-quorum-membership.md). Check volume constraints before assuming a Pod can move between zones. Chapter 039 covers persistent storage.

**Example maintenance update**

> Hold zone A maintenance. P1 has two replicas in A, and P2’s replica in C is out of sync. Each would retain only one in-sync copy against a minimum of two. The Kafka team will restore P2 replication and review P1 placement. The platform team will verify controller locations, storage constraints and capacity before rescheduling.

## 6. Check your understanding · 5 minutes

1. Why can six evenly distributed broker Pods still leave P1 exposed?
2. Would changing P1’s leader to broker 14 fix the replica distribution?
3. Does `DoNotSchedule` guarantee that a Pending Pod eventually starts?
4. Why does the recovered worksheet still require an operational review?

**Answers**

1. Kubernetes spreads Pods. P1’s assignment independently selects two brokers in A.
2. No. The same two assigned copies would remain in A.
3. No. The scheduler needs a placement that satisfies the applicable constraints.
4. The calculation excludes elections, network paths, controller placement, volume accessibility and real workload capacity.

## Primary references

- [Strimzi 1.0.1 · Node pools, rack awareness and topology spread](https://strimzi.io/docs/operators/1.0.1/deploying)
- [Strimzi 1.0.1 · Rack and Pod template schemas](https://strimzi.io/docs/operators/1.0.1/configuring)
- [Kubernetes · Topology spread constraints and minimum domains](https://kubernetes.io/docs/concepts/scheduling-eviction/topology-spread-constraints/)
- [Apache Kafka 4.1 · Balancing replicas across racks](https://kafka.apache.org/41/operations/basic-kafka-operations/)
- [Apache Kafka 4.1 · Minimum in-sync replicas](https://kafka.apache.org/41/configuration/topic-configs/)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 039, Persistent volumes and reclaim policies](039-persistent-volumes-and-reclaim-policies.md)
