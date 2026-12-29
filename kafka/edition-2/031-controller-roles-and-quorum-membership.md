# Chapter 031 — Controller roles and quorum membership

[Previous · 030](030-replay-a-failed-payment-workflow.md) · [Master contents](MASTER-TOC.md#part-06) · Part 06 · KRaft metadata and controller operations

**60 minutes** · Operations exercise · Paper or [Python 3.11+ worksheet](quorum-members.py) · No cluster required

A maintenance ticket asks you to restart controller 101. Controller 103 is already offline. The platform dashboard shows a new controller process, 104, running and caught up. **Can 104 supply the vote that would make this restart possible?**

You will match process roles to voter identities, find the active controller and write a decision for the maintenance ticket. All node IDs and observations in this exercise are synthetic.

## 1. Separate cluster decisions from record delivery · 10 minutes

Kafka needs a shared record of which topics exist, which brokers are registered and where partition replicas belong. This information is **cluster metadata**. In KRaft, Kafka uses the Raft consensus protocol to replicate a metadata log across a group of controllers.

Suppose an administrator requests another partition for the orders topic. The active controller coordinates the metadata change. Once the change is committed, brokers learn the new assignment. When an application sends an order to that partition, its broker leader handles the write.

| Responsibility | Where to look |
|---|---|
| Coordinate cluster metadata updates | Active KRaft controller |
| Replicate metadata and participate in controller elections | Voting controllers |
| Serve application records and replicate topic partitions | Brokers |
| Coordinate the receipts consumer group | The broker acting as group coordinator |

A **voter** is a member of the metadata quorum with a vote in elections. An **observer** follows metadata without a vote. The **active controller** is the elected leader of the metadata quorum. Other voting controllers follow it and can participate in a future election.

[Chapter 020](020-replica-placement-and-in-sync-replicas.md) counted replicas in a topic partition’s ISR. [Chapter 028](028-group-coordination-and-rebalancing.md) tracked which consumer owned that partition. Neither list identifies the metadata voters.

## 2. Match process roles to node IDs · 10 minutes

The broker configuration property `process.roles` identifies which jobs a Kafka process can perform. The integer `node.id` identifies that server within the cluster. Give every server its own ID, including dedicated controllers.

| `process.roles` | Meaning | Example use |
|---|---|---|
| `broker` | Serves application partitions and follows cluster metadata | Dedicated data node |
| `controller` | Runs controller functionality | Dedicated controller, including one catching up before it joins a dynamic voter set |
| `broker,controller` | Both roles in one process with one node ID | Small development environment |

The [Chapter 016 lab](016-bootstrap-a-kraft-cluster.md) uses a [single combined node](kraft-lab.yaml). Its two roles still give it only one vote in its single-voter quorum. Stopping that process removes both the broker and controller. Dedicated roles allow separate maintenance and resource planning.

For the ticket, the deployment inventory says the following.

| Node ID | Host label | Process role | Operator note |
|---:|---|---|---|
| 101 | ctrl-a | controller | Restart requested |
| 102 | ctrl-b | controller | Running |
| 103 | ctrl-c | controller | Offline since 09:12 UTC |
| 104 | ctrl-d | controller | New process, caught up |
| 201 | data-a | broker | Leader for orders partition 0 |
| 202 | data-b | broker | Coordinator for the receipts group |

**Pause here.** The inventory shows four controller processes provisioned. It cannot tell you which of them can vote. Look for current membership before counting. In a dynamic quorum, `controller.quorum.bootstrap.servers` supplies discovery addresses. A reachable address in that list need not represent a voting member.

## 3. Read the membership evidence · 15 minutes

The operator captured the following fields from the intended cluster at 09:15 UTC. The table compresses the command output to node IDs. Keep directory IDs and endpoints in the original evidence when investigating replacements.

| Field | Observed value |
|---|---|
| Cluster identity | Matches the reviewed maintenance target |
| `LeaderId` | 102 |
| `CurrentVoters` | 101, 102, 103 |
| `CurrentObservers` | 104, 201, 202 |
| Finalized `kraft.version` | 1 |

Cross-reference these fields with the inventory.

- **102 is the active controller.** Broker 201’s leadership of an orders partition has no bearing on this election.
- **101 and 103 are the other voters.** The offline voter remains in the membership list. Its outage does not reduce the majority requirement.
- **104 is an observer.** It can be running and caught up while waiting to be added to the voter set. It contributes zero votes in this snapshot.
- **201 and 202 are broker observers.** Healthy broker processes cannot supply the missing metadata vote.

A node ID can be reused during a replacement. The `directoryId` helps distinguish the metadata directory associated with that voter. If the expected ID maps to an unexpected directory or endpoint, stop and reconcile the replacement history before acting.

### Static and dynamic membership in Kafka 4.1

| Evidence | Interpretation |
|---|---|
| Finalized `kraft.version=0` or feature absent from a successful, complete report | Static membership. Inspect the configured `controller.quorum.voters` map of IDs and endpoints. |
| Finalized `kraft.version=1` | Dynamic membership. The metadata log records voter changes. Verify the current voter set from runtime status. |
| `controller.quorum.bootstrap.servers` | Controller endpoints used for discovery. Counting addresses cannot establish the number of votes. |

Check **FinalizedVersionLevel** for `kraft.version`. A supported maximum of 1 only tells you what the software can support. A Kafka 4.1 binary or a `metadata.version` value alone does not prove which membership mode the cluster uses.

### Optional read-only inspection

With an authorized Kafka 4.1 environment, run the following from the Kafka distribution root. Set `BOOTSTRAP` to a reviewed broker endpoint and `CLIENT_CONFIG` to an approved client properties file. Protect the resulting infrastructure details. The paper exercise already supplies the necessary evidence.

```bash
(
  : "${BOOTSTRAP:?Set the reviewed broker endpoint}"
  : "${CLIENT_CONFIG:?Set the client properties path}"
  common=(--bootstrap-server "$BOOTSTRAP" --command-config "$CLIENT_CONFIG")
  bin/kafka-metadata-quorum.sh "${common[@]}" describe --status &&
  bin/kafka-features.sh "${common[@]}" describe
)
```

Verify the cluster ID against the approved inventory before interpreting the remaining fields. Capture timestamps. If leadership is unknown or the two observations span a membership change, collect a fresh, consistent view. Assume no membership change is in flight here. During a transition the leader can report a changed voter set before its record commits. See [Chapter 035](035-controller-maintenance-and-membership-changes.md) before treating the result as settled. Check liveness and replication separately.

## 4. Calculate the restart impact · 10 minutes

A majority requires more than half the current voters. Divide the voter count by two, round down and add one. For this exercise, assume the remaining voters can communicate with one another, have usable metadata and stay in the same membership configuration.

| Current voters | Votes needed | Simultaneous unavailable voters tolerated by count |
|---:|---:|---:|
| 1 | 1 | 0 |
| 2 | 2 | 0 |
| 3 | 2 | 1 |
| 4 | 3 | 1 |
| 5 | 3 | 2 |

Three voters require two. With 103 offline, only 101 and 102 remain. Restarting 101 would leave one. **Defer the restart.** Even a hypothetical fourth voter would raise the majority requirement to three. Adding a single voter to a three-voter set does not increase the number of simultaneous failures tolerated.

Run from the Edition 2 directory. Windows users with the Python 3.13 launcher can substitute `py -3.13` for `python3`. Each command starts with the original membership and treats only the listed IDs as unavailable. The second command represents the actual ticket conditions.

```bash
python3 quorum-members.py
python3 quorum-members.py --down 103
python3 quorum-members.py --down 103 101
python3 quorum-members.py --down 102
python3 quorum-members.py --down 104 201
```

```text
remaining voters=[101, 102, 103] | need=2 | MAJORITY BY COUNT
remaining voters=[101, 102] | need=2 | MAJORITY BY COUNT
remaining voters=[102] | need=2 | NO MAJORITY
remaining voters=[101, 103] | need=2 | ELECTION REQUIRED
remaining voters=[101, 102, 103] | need=2 | MAJORITY BY COUNT
```

In the fourth trial, 103 is healthy again and the original leader 102 is unavailable. Two voters remain and must elect a leader. The worksheet cannot predict who wins. In the fifth trial, losing broker 201 can affect orders despite an unchanged voter count.

The script does arithmetic on a fixed snapshot. It cannot assess network partitions, lag, disk health or actual election progress. A majority by count alone cannot authorize maintenance.

## 5. Write the maintenance decision · 10 minutes

Prepare a short ticket update containing the active controller, current voters, observed outage, predicted impact and evidence needed before reconsideration.

> **Hold the restart of 101.** At 09:15 UTC the active controller was 102. Voters 101, 102 and 103 require two votes. With 103 offline, stopping 101 would leave only 102. Node 104 is an observer. Restore 103 and verify its identity, replication progress and stable communication with the other voters before reviewing the restart again.

If the original controller cannot return, escalate to a release-specific membership recovery plan. An endpoint edit or a newly started process is insufficient evidence of a completed membership change. Preserve the existing metadata directories. Do not format storage or change voters as part of this diagnostic exercise.

Before revisiting the ticket, repeat the identity and membership check, verify the active leader is stable, inspect replication and confirm there is no overlapping maintenance affecting the same voters. Chapter 034 covers the replication evidence and Chapter 035 covers membership changes.

## 6. Check your understanding · 5 minutes

1. Four servers run with the controller role, but only three appear in `CurrentVoters`. Which count determines the majority?
2. The feature tool reports supported maximum 1 and finalized level 0 for `kraft.version`. Which membership model applies?
3. Does losing the active controller always mean losing the majority?
4. Why can a single combined lab node never demonstrate controller failover?

**Answers**

1. Three current voters require two votes. A process cannot cast a vote solely because it has the controller role.
2. Static membership applies at finalized level 0.
3. No. If enough communicating voters remain, they can elect a replacement. Leadership may be unavailable during the election.
4. There is no second voting process to elect after the only node stops.

## Primary references

- [Apache Kafka 4.1 · KRaft roles, membership versions and quorum inspection](https://kafka.apache.org/41/operations/kraft/)
- [Apache Kafka 4.1 · Broker and controller configuration](https://kafka.apache.org/41/configuration/broker-configs/)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 032, Metadata records, snapshots and epochs](032-metadata-records-snapshots-and-epochs.md)
