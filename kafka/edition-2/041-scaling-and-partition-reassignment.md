# Chapter 041 — Scaling and partition reassignment

[Previous · 040](040-requests-limits-and-disruption-budgets.md) · [Master contents](MASTER-TOC.md#part-07) · Part 07 · Kubernetes and Strimzi administration

**60 minutes** · Capacity planning · [Python 3.11+ worksheet](replica-budget.py) or paper · No cluster required

Broker 10 is running short of disk space. The team adds a sixth broker. The new Pod becomes Ready, yet broker 10 still holds the same replicas. **What must move, how much space will it require, and can the move finish in an hour?**

Prepare a change recommendation for a synthetic Strimzi 1.0.1 deployment running Kafka 4.1.2. This exercise models a proposal. It does not change a cluster.

## 1. Identify the scaling operation · 10 minutes

| Operation | What changes | What to verify |
|---|---|---|
| Add a broker | The cluster gains a place to host replicas. | Broker registration, storage, rack and readiness |
| Reassign a replica | An existing partition gets a different replica placement. | New replica catches up and the old assignment is removed |
| Move leadership among existing replicas | A different replica serves leader traffic. | Actual leader distribution and request load |
| Increase the partition count | The topic gains more logs and potentially more consumer parallelism. | Key routing and ordering, as in [Chapter 019](019-topic-design-and-partition-growth.md) |

The current problem is disk pressure. Switching leaders alone leaves the same stored copies. Increasing the partition count leaves existing records in their original partitions. The team needs a reviewed replica reassignment.

Use a **broker-only KafkaNodePool** for this Strimzi 1.0.1 scale-up procedure. Dedicated controllers remain unchanged. The [single combined lab node](kraft-lab.yaml) is outside this procedure.

Check the Kafka resource’s `spec.cruiseControl.autoRebalance` before changing the pool size. If Cruise Control is deployed and automatic rebalancing is configured for `add-brokers`, scaling can trigger movement automatically. Review the template, capacity and timing **before scaling**. Avoid launching a second reassignment while one is running.

For this case assume Cruise Control is deployed, automatic rebalancing is disabled and no reassignment is active. We can observe the new broker before requesting a proposal.

## 2. Choose the replicas · 15 minutes

The existing broker IDs are 10 through 14. Confirm the new ID from registration and pool status. Here it is 15. The IDs and sizes below are synthetic. There is no tiered storage. All listed replicas are initially in sync.

| Zone | Existing brokers | Added broker |
|---|---|---|
| A | 10 | 15 |
| B | 11, 13 | — |
| C | 12, 14 | — |

The orders topic has replication factor three. The following numbers are retained bytes for **one copy** of each partition, expressed in GiB. Replica lists show placement. Inspect current leadership separately.

| Partition | GiB per copy | Original replicas | Proposed replicas |
|---|---:|---|---|
| P0 | 120 | 10, 11, 12 | 15, 11, 12 |
| P1 | 100 | 10, 13, 14 | Unchanged |
| P2 | 80 | 10, 13, 14 | 15, 13, 14 |
| P3 | 60 | 10, 11, 12 | Unchanged |
| P4 | 40 | 10, 13, 14 | Unchanged |
| P5 | 20 | 10, 11, 12 | Unchanged |

**Try it first.** Add the six sizes on broker 10. Then identify the destination brokers that lack a copy of each proposed partition. Would replacing broker 11 with 15 on P0 preserve zone coverage?

Broker 10 holds 420 GiB from this topic. Broker 15 needs one P0 copy and one P2 copy. The initial movement estimate is **120 + 80 = 200 GiB**. Multiplying by three would count copies that already exist on the other brokers.

At the original sizes, broker 10 would retain 220 GiB and broker 15 would hold 200 GiB once the moves finish and obsolete copies are reclaimed. This is a point-in-time comparison for one topic. It excludes subsequent growth and other workloads.

Replacing 11 with 15 on P0 would leave 10, 15 and 12 in zones A, A and C. Reject that alternative. The proposed replacement of 10 preserves one copy per zone. Review [Chapter 038](038-node-pools-scheduling-and-rack-awareness.md) for the worker-to-rack check.

An equal count of partitions can conceal a large byte imbalance. Moving the three smallest partitions would transfer only 120 GiB, leaving 300 GiB on broker 10. Include traffic, preferred leader order and actual leadership in the proposal review.

## 3. Estimate catch-up time and peak storage · 10 minutes

A new replica copies historical data while producers keep writing. Use the following assumptions for both moves together.

| Input | Exercise value |
|---|---:|
| Starting backlog | 200 GiB |
| Sustained aggregate copy rate including new data | 80 MiB/s |
| Aggregate incoming bytes for P0 and P2 | 16 MiB/s |
| Free space on the destination volume | 360 GiB |
| Space reserved for other needs | 60 GiB |
| Time allocated to copying | 3,600 seconds |

Use rates measured on the same byte basis. Assume constant rates, no retention deletion, empty destination replicas and no competing moves.

1. **Backlog** is 200 × 1,024 = 204,800 MiB.
2. **Net catch-up rate** is 80 − 16 = 64 MiB/s.
3. **Copy time** is 204,800 ÷ 64 = 3,200 seconds, or 53 minutes 20 seconds.
4. **New data during copying** is 16 × 3,200 ÷ 1,024 = 50 GiB.
5. **Destination requirement at catch-up** is 200 + 50 = 250 GiB. The usable budget is 360 − 60 = 300 GiB. That leaves 50 GiB above the reserve.

6. **End of the hour.** If writes continue, the destination needs 200 + 16 × 3,600 ÷ 1,024 = 256.25 GiB by then. This leaves 43.75 GiB above reserve. Include growth beyond the window in the long-term plan.

The copy estimate leaves **6 minutes 40 seconds** in the hour. Provisioning, proposal review, final synchronization and verification need their own time. A configured replication throttle is not a measured sustained copy rate. Measure actual progress under representative load.

Do not count the old copies as free space during transfer. Broker 10 still needs room for new data until the new replicas catch up and old storage is reclaimed. Check every affected volume, including the original broker’s busiest disk. If it cannot survive the move, stop and address that risk first.

## 4. Stress-test the proposal · 10 minutes

Run from the Edition 2 directory. On Windows with the Python 3.13 launcher, substitute `py -3.13` for `python3`.

```bash
python3 replica-budget.py
python3 replica-budget.py --free 300
python3 replica-budget.py --free 310
python3 replica-budget.py --rate 64
python3 replica-budget.py --rate 16
```

Expected baseline output follows.

```text
Initial copy: 200 GiB
Catch-up: 3200 s | destination: 250.00 GiB
Budget through catch-up and window: 256.25 GiB
Fits disk budget: True | fits copy window: True
```

| Trial | Result | Decision |
|---|---|---|
| 300 GiB free | Only 240 GiB usable after reserve. | Hold. The destination is short by 10 GiB at catch-up and 16.25 GiB at the hour. |
| 310 GiB free | Exactly 250 GiB usable. | Hold. Catch-up fits but the next 400 seconds consume another 6.25 GiB. |
| 64 MiB/s copy rate | Net rate 48 MiB/s. Catch-up takes 4,267 seconds rounded up. | Hold. The copy exceeds the hour. |
| 16 MiB/s copy rate | Incoming data consumes the entire copy rate. | Hold. The backlog cannot shrink under these assumptions. |

The worksheet uses whole-number inputs. `--rate` and `--growth` use MiB/s, `--free` and `--reserve` use GiB, and `--window` uses seconds. The script requires both source assignments and their sizes from this table, then checks the broker IDs and zone coverage. A duplicate P0 row cannot stand in for P2. In a real proposal, identify each move by topic ID and partition because different partitions can share a replica list. It does not inspect actual disk usage, source capacity, Kafka traffic or a Cruise Control proposal.

## 5. Review the operational sequence · 10 minutes

For the manual proposal path, record the original assignment and topic IDs. Verify controller health, complete ISR membership, storage, pending maintenance and client latency before any movement. [Chapter 040](040-requests-limits-and-disruption-budgets.md) explains why a Ready Pod alone is insufficient.

1. **Scale through the owner.** In the reviewed deployment source, change the dedicated broker pool from five replicas to six. Verify the observed generation, new Pod, bound storage, broker ID and zone. Stop if the actual rack or ID differs from the plan.
2. **Request a proposal.** For a manual Strimzi Cruise Control workflow, use a KafkaRebalance resource associated with the correct cluster. The relevant fields are `spec.mode=add-brokers` and `spec.brokers=[15]`. Confirm how approval is configured before submitting anything.
3. **Compare the proposal.** Cruise Control can choose different replicas or include other topics. Recalculate movement for the complete proposal. Verify the affected volumes, rack coverage, leadership changes and projected traffic. Hold if the proposal exceeds the reviewed scope.
4. **Observe execution.** Track remaining bytes, new replica lag, under-minimum-ISR partitions, disk consumption and client errors. Escalate if progress stalls, the disk reserve is threatened or service thresholds are breached. Suspend further batches and use the owning tool’s recovery procedure for active work.
5. **Verify completion.** Confirm the actual assignments and ISR, absence of pending moves, expected rack distribution, source space reclamation and client recovery. Account for temporary throttles. Preserve the final evidence with the change record.

If the environment uses Kafka’s native reassignment tool instead, distinguish `--generate`, `--execute` and `--verify`. A generated candidate still needs workload review. Verification can remove reassignment throttles, so coordinate it with the owner. Keep one system responsible for the move.

**Rollback consideration.** Once broker 15 holds replicas, reducing the pool to five can remove required copies. First inventory its current assignments. Returning replicas to broker 10 is another data movement operation with its own capacity and safety checks.

## 6. Check your understanding · 5 minutes

1. Why can a new broker be Ready while broker 10 still stores 420 GiB?
2. Why does the destination require 250 GiB for a 200 GiB starting backlog?
3. Is the one-hour change ready to approve solely because both worksheet checks are true?
4. Would adding a voter to the controller quorum relieve this broker’s disk pressure?

**Answers**

1. The configured workflow has added capacity without moving existing assignments.
2. Another 50 GiB arrives while the new replicas catch up.
3. No. The original broker’s growth budget, actual proposal, service impact and time for verification still need evidence.
4. No. The workload requires broker storage and replica placement changes.

**Lab scope.** In the small Kafka lab, broker 15 joined without changing the six assignments. An explicit move replaced broker 10 on P0 and P2. The lab checked the final assignments, ISR and record values. KiB payloads exercise the procedure only. Measure sustained transfer and growth before using the hour estimate.

## Primary references

- [Strimzi 1.0.1 · Broker pool scaling and Cruise Control reassignment](https://strimzi.io/docs/operators/1.0.1/deploying)
- [Strimzi 1.0.1 · Auto-rebalance and KafkaRebalance settings](https://strimzi.io/docs/operators/1.0.1/configuring)
- [Apache Kafka 4.1 · Cluster expansion, rack awareness and reassignment throttles](https://kafka.apache.org/41/operations/basic-kafka-operations/)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 042, Review a maintenance window](042-review-a-maintenance-window.md)
