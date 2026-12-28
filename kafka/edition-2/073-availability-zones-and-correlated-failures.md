# Chapter 073 — Availability zones and correlated failures

[Previous · 072](072-run-an-on-call-simulation.md) · [Master contents](MASTER-TOC.md#part-13) · Part 13 · High availability and disaster recovery

**60 minutes** · [Python 3.11+ placement exercise](zone-failure-review.py) · No cluster required

## 1. What could fail together? · 5 minutes

A team runs six Kafka brokers across three availability zones. Each partition has three replicas. The service owner asks whether customers can still submit orders if any one zone disappears.

An **availability zone** is a location within a region designed to isolate some infrastructure failures. A **failure domain** is any set of components that a single event could disrupt. Two servers in different zones can share a failure domain if both depend on the same network gateway or identity service.

A **correlated failure** occurs when several components fail together because they share a dependency or experience a common event. Counting machines alone can hide that relationship.

Your assignment is to assess one specific service promise. After a single zone outage, a new order producer in a surviving zone must be able to resolve broker names and resume acknowledged writes to every partition at the expected workload. Brief interruptions during election and reconnection are possible. This exercise checks prerequisites for recovery. It cannot measure interruption time.

## 2. Draw the failure domains · 10 minutes

The example has three dedicated KRaft controller voters and six brokers. All three partitions of the topic `orders` start fully in sync. The producer uses `acks=all`, the topic has `min.insync.replicas=2` and Eligible Leader Replicas (ELR) is disabled. Assume that surviving zones can communicate with one another.

| Zone | Brokers | Controller voters | DNS resolvers hosted here |
| --- | --- | --- | --- |
| A | 10, 11 | c1, c2 | None hosted here |
| B | 20, 21 | None | r1 |
| C | 30, 31 | c3 | None hosted here |

Every client uses r1 for broker name resolution. Assume a fresh client has no cached addresses or alternate resolver. The zone hosting the resolver matters even for a client running elsewhere.

| Partition | Assigned broker IDs | Physical zones | Initial leader |
| --- | --- | --- | --- |
| p0 | 10, 20, 30 | A, B, C | 10 |
| p1 | 11, 10, 31 | A, A, C | 11 |
| p2 | 21, 31, 11 | B, C, A | 21 |

**Pause before calculating.** Circle every component hosted in A. Then identify each service outside A that relies on those components. Repeat for B and C.

### Which Kafka setting helps?

Kafka can use `broker.rack` to spread partition replicas across racks. When the intended failure domain is a zone, use a consistent zone identifier for all brokers in that zone. For example, brokers 10 and 11 would both have `broker.rack=A`.

Check the actual assignments against infrastructure inventory. A zone label can be wrong, an older assignment can persist, and an explicit assignment can concentrate replicas. Updating a label alone does not move existing replicas. Controller voter placement and application DNS require separate checks.

## 3. Calculate the surviving service · 15 minutes

Evaluate each outage independently from the original healthy state.

**Controller majority.** Three voters need two communicating voters to make progress. If A disappears, only c3 survives. The surviving brokers might continue serving some existing leaders, but the controller quorum cannot commit fresh metadata changes or reliably coordinate new leader elections.

**Partition writes.** Count the replicas that were in sync before the outage and remain reachable. Two is the minimum in this exercise. With `acks=all`, all current ISR members must acknowledge a successful write. After a failure, election and ISR changes can take time. A surviving count of two indicates a possible path to recovery, provided a leader is available and the cluster can make the required changes.

**Client access.** Check whether a new producer can resolve the advertised endpoints. Existing connections or cached answers can hide a DNS outage. Verify access from the application network.

| Lost zone | Voters left | Surviving in-sync candidates p0 / p1 / p2 | Fresh DNS | Finding |
| --- | ---: | --- | --- | --- |
| A | 1 | 2 / 1 / 2 | Yes | Quorum lost. Only broker 31 remains for p1 |
| B | 3 | 2 / 3 / 2 | No | A fresh producer cannot resolve broker names |
| C | 2 | 2 / 2 / 2 | Yes | Placement and DNS checks pass |

**Why is A especially difficult?** Both p0 and p1 lose their leaders. Even though p0 retains two in-sync candidates, the control plane has lost its majority. For p1, restoring controller availability alone would still leave too few replicas for the required write policy.

### Check capacity separately

Assume a controlled benchmark established a usable contribution of 40 MiB/s per zone for this workload, including replication overhead. For teaching purposes, capacity adds linearly and traffic is evenly distributed. At 72 MiB/s demand, losing any one zone leaves 80 MiB/s capacity and 8 MiB/s spare. That is 10% of surviving capacity.

With 90 MiB/s demand the same outage leaves a 10 MiB/s deficit. In a real deployment, repeat the benchmark under the proposed failure layout. A hot partition, leader concentration, storage latency or cross-zone bandwidth can invalidate a cluster-wide estimate. Include replica catch-up after restoration in the test.

## 4. Redesign and test the layout · 20 minutes

Propose the following target state on paper. No cluster changes are made.

| Item | Original | Revised | Reason |
| --- | --- | --- | --- |
| Controller voters | A, A, C | A, B, C | Any single zone loss leaves two voters |
| p1 replicas | 11, 10, 31 | 11, 20, 31 | Each replica occupies a different zone |
| Resolver locations | B | B, C | A new client can use a surviving resolver |

The revised model assumes clients actually use both resolvers and either can answer independently. If both forward to one upstream in B, that dependency can still defeat the design. Check forwarding, network routes and fallback behavior before accepting it.

Download [zone-failure-review.py](zone-failure-review.py). Run it from its directory with Python 3.11 or later. On Windows with the Python 3.11 launcher use `py -3.11 zone-failure-review.py`.

```bash
python3 zone-failure-review.py
```

Expected output

```text
original A | quorum, p1
original B | DNS
original C | checks pass
revised A | checks pass
revised B | checks pass
revised C | checks pass
peak A | no headroom
stale A | p0
```

Each line names the layout or stress case and the lost zone. The script reports every failed check it models. A stale replica here is already outside the ISR. A small fetch delay alone does not establish that condition. It reserves `checks pass` for a controller majority, sufficient in-sync candidates on all partitions, a resolver path and positive capacity headroom.

The last two lines challenge the revised layout.

- **Peak demand** — At 90 MiB/s the two surviving zones cannot sustain the workload. Prepare additional capacity or a reviewed load-shedding plan.
- **Existing replica lag** — Broker 20's replica of p0 is already outside the ISR. Losing A removes broker 10 as well. Only broker 30 remains in sync for p0. Defer planned work that would create this exposure and investigate replication health.

### Try three variations

Add each line below inside the script's existing main block, indented by four spaces. Run the script again and explain each result.

```python
    print(report(REVISED, ("B",), demand=80))
    print(report(REVISED, ("A", "C")))
    print(assess(REVISED, ("C",)))
```

1. **At 80 MiB/s** the model flags `no headroom`. Exact equality leaves no spare capacity.
2. **With A and C lost** the only remaining zone is B. Expect `quorum, p0, p1, p2, no headroom`. The B resolver survives.
3. **With C lost** expect `(2, (2, 2, 2), True, 8)`. The values represent remaining voters, per-partition candidates, resolver availability and spare MiB/s.

The model assumes a complete zone outage. It cannot simulate asymmetric network partitions, actual leader election, client retries, authentication, shared storage, internal topic placement or downstream database availability. Check those dependencies separately. A placement calculation cannot certify an availability target.

## 5. Give the service owner a decision · 10 minutes

Submit the original outage matrix, your revised placement and one dependency missing from the simulation. Give each unverified claim an owner and a test.

| Owner | Evidence to request |
| --- | --- |
| Kafka operator | Voter identities, physical placements, actual assignments and ISR for business and relevant internal topics |
| Application owner | Fresh producer connection through advertised endpoints, acknowledged test write and downstream confirmation |
| Network owner | Independent resolver paths and routing from each surviving application zone |
| Capacity owner | Peak-load results during loss and recovery, including the busiest surviving broker |

**Example recommendation**

> The original design fails the single-zone requirement in A and B. The revised placement passes the modeled single-zone checks at 72 MiB/s with all replicas initially in sync. It falls short at 90 MiB/s and can lose write availability when a replica is already behind. Before accepting the design, verify independent DNS paths and measure end-to-end recovery under peak load.

**Final question** — Does this establish recovery from a regional outage? No. All three zones belong to one region. A regional recovery plan needs a separate assessment of the surviving data, service dependencies and acceptable disruption.

**Lab observation.** On one host, the lab stopped one voter and two brokers for each simulated zone in turn. With A down, original partition 1 rejected a write below minimum ISR. The revised partitions accepted all nine test writes across the three outages. The test used the revised voter placement throughout. It did not measure DNS availability or peak capacity.

### Primary references

- [Kafka rack awareness and replica assignment](https://kafka.apache.org/41/operations/basic-kafka-operations/) and [broker configuration](https://kafka.apache.org/41/configuration/broker-configs/)
- [KRaft controller availability and quorum operation](https://kafka.apache.org/41/operations/kraft/)
- [Topic minimum ISR and producer acknowledgement rules](https://kafka.apache.org/41/configuration/topic-configs/)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 074, Recovery objectives and replication strategy](074-recovery-objectives-and-replication-strategy.md)
