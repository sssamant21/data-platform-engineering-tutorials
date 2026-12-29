# Chapter 035 — Controller maintenance and membership changes

[Previous · 034](034-inspect-quorum-health.md) · [Master contents](MASTER-TOC.md#part-06) · Part 06 · KRaft metadata and controller operations

**60 minutes** · Change planning · Paper or [Python 3.11+ worksheet](controller-plan.py) · No cluster required

Two tickets mention controller 103. The first schedules an operating system patch and restart. The second proposes retiring 103 and replacing it with controller 104. **Which ticket changes the voter set, and when is the quorum most exposed?**

Write a plan for each ticket. Use the synthetic inventory below. This exercise runs no Kafka mutations. Treat the tickets as independent alternatives starting from the same baseline.

## 1. Establish the target and release · 10 minutes

The example uses self-managed Apache Kafka **4.1.2** with dedicated controllers. A stable follow-up to [Chapter 034](034-inspect-quorum-health.md) now shows 104 caught up. All voter identities match the inventory. These conditions must be checked again at execution time.

| Evidence | Reviewed baseline |
|---|---|
| Cluster ID | Matches the approved cluster inventory |
| Voters | 101, 102 and 103 |
| Active controller | 101 in epoch 10 |
| New controller | 104, running as a caught-up observer |
| Target | 103, a voting follower with its original metadata directory |
| Finalized `kraft.version` | 1 |
| Other maintenance | None affecting these controllers or their shared infrastructure |

A **restart** preserves the existing controller and its metadata directory. A replacement changes which controller identities may vote. If an expected volume is missing after a patch, pause the restart plan. An empty directory is not evidence that the original identity survived.

### Check the membership mode

Use the read-only [membership checks from Chapter 031](031-controller-roles-and-quorum-membership.md) and the [replication checks from Chapter 034](034-inspect-quorum-health.md).

| Kafka 4.1 observation | Planning consequence |
|---|---|
| Successful feature report shows finalized `kraft.version` 0 or omits that feature | Treat membership as static. Check `controller.quorum.voters`. Keep dynamic add and remove operations out of this plan. |
| Finalized `kraft.version` 1 | Dynamic membership applies. Verify the current voter IDs and directory IDs from quorum status. |
| Feature request failed, target is uncertain or evidence conflicts | Hold. Recover a trustworthy status report first. |

The supported maximum in a feature report does not establish the finalized level. A static-to-dynamic conversion deserves a separately reviewed upgrade plan. If an operator or managed service owns controller lifecycle, use its supported procedure. Do not combine manual membership changes with automatic reconciliation.

## 2. Ticket A · Restart the same controller · 10 minutes

The patch keeps the same node ID, directory ID, storage and cluster identity. All three original voters are healthy. The observer remains outside the vote count.

| Phase | Action | Evidence required to continue |
|---|---|---|
| Before | Capture cluster ID, leader, epoch, voter identities, replication samples and controller errors. Verify 103 is still a follower. | All three voters are healthy and the two remaining voters can communicate. |
| Stop | Use the environment’s controlled shutdown for 103 only. | The quorum has a stable leader and 101 and 102 continue communicating. Membership still includes 103. |
| Start | Restore the original mount and configuration. Start 103 using the same identity. | The cluster reports the expected voter and directory ID. Fetches resume. |
| Verify | Compare repeated status and replication samples with baseline. | 103 catches up, applies metadata and remains stable. No new controller errors or unexplained client impact. |

**Three members** require two votes. With 103 stopped, two remain. A second voter failure would remove the majority. The observer cannot cover that failure. If a controller starts under the expected node number but reports a different directory ID, stop the rolling sequence. Treat that as an identity change until the mount and membership are reconciled.

If 103 cannot rejoin, stop the rollout. Preserve its metadata directory, inspect startup and listener errors and check the mounted volume. Revert the patch through the approved host procedure if appropriate. Never format the existing directory to get past a startup error.

## 3. Ticket B · Replace a voter in a dynamic quorum · 15 minutes

This exercise chooses to add 104 before removing 103. It assumes a healthy three-voter starting point, capacity for a fourth controller and a supported dynamic quorum. The order is a planning choice for this case.

### Phase 1 · Verify the new observer

The ticket starts with 104 already running. Verify its unique node ID, directory ID, failure domain, controller listener and cluster identity. Inspect its latest fetch and catch-up evidence over several samples. A process listed only as an observer contributes no votes.

For a **new, empty controller** joining an existing dynamic cluster, the Apache Kafka 4.1 provisioning procedure uses the existing cluster ID and the `--no-initial-controllers` format option. This describes the earlier provisioning step. Skip it for the already provisioned 104. The bootstrap options for creating a new quorum are inappropriate here.

### Phase 2 · Add and verify 104

The Kafka 4.1 `kafka-metadata-quorum.sh add-controller` operation uses the joining controller’s configuration through `--command-config`. Verify the intended controller’s local identity and metadata directory before submitting the change. The bootstrap endpoint locates the cluster. It does not select the new voter.

Require a successful add response and verify that status reports 101, 102, 103 and 104 as voters with the expected directory IDs. If the response was lost, obtain independent evidence that the corresponding voter record committed before proceeding. Repeat the replication check and confirm that all four are healthy. If the tool times out, keep 103 running. Determine whether the addition committed before deciding what to do next.

### Phase 3 · Stop and remove 103

This plan stops the retiring follower first. The operations guide ties its shutdown recommendation to releases without pre-vote. Kafka 4.1.2 implements pre-vote, so the sequence here is a choice for this exercise. Recheck that 103 is still the intended follower. Record its exact voter ID and directory ID before shutdown. Prevent the service manager from automatically restarting the retiring process during the change.

After shutdown, confirm that 101, 102 and 104 remain healthy together. The four-member quorum still needs **three** votes. Use the reviewed `remove-controller` operation with the old voter’s `--controller-id` and `--controller-directory-id`. A host label or node number alone is insufficient.

### Phase 4 · Verify the final state

Confirm the final voter set is exactly 101, 102 and 104. Verify directory IDs, stable leadership, fresh replication evidence and successful metadata progress. Review discovery endpoints so surviving nodes can find the quorum without relying on the retired host. Keep the old storage protected until the change owner accepts the result and authorizes its disposition.

| Stage | Voting members | Ready voters | Majority needed | Additional voter failures tolerated by count |
|---|---|---:|---:|---:|
| Original | 101, 102, 103 | 3 | 2 | 1 |
| Addition confirmed | 101, 102, 103, 104 | 4 | 3 | 1 |
| 103 stopped, before removal request | 101, 102, 103, 104 | 3 | 3 | **0** |
| Removal confirmed | 101, 102, 104 | 3 | 2 | 1 |

**During the transition**, Kafka 4.1.2 can use the latest voter record for quorum calculations as soon as it is appended, before commitment. The table shows settled configurations and the point immediately before the removal request. The new list in `CurrentVoters` alone cannot prove commitment.

The new configuration supplies the majority for the change itself. Adding 104 requires three of the four voters to replicate that record. Removing 103 requires two of the three remaining voters. The add and remove handlers complete successfully once the high watermark has passed the voter record. After a timeout, match the exact change, including voter identities, to committed history on the authoritative lineage. For example, a record at 250 needs an exclusive high watermark of at least 251 on that history. A higher watermark after an election cannot by itself establish which record survived. Escalate if this evidence is unavailable. Preserve the surviving controllers and keep further changes on hold.

## 4. Rehearse the stop conditions · 10 minutes

Run the offline worksheet from the Edition 2 directory. On Windows with the Python 3.13 launcher, substitute `py -3.13` for `python3`. Each command starts from a separate evidence fixture.

```bash
python3 controller-plan.py restart
python3 controller-plan.py lag
python3 controller-plan.py static
python3 controller-plan.py add
python3 controller-plan.py timeout
python3 controller-plan.py stop
python3 controller-plan.py remove
python3 controller-plan.py mismatch
python3 controller-plan.py election
```

Expected output follows in command order.

```text
REVIEW | projected ready=2 need=2
HOLD | observer 104 not ready
HOLD | check membership mode
REVIEW | projected ready=4 need=3
HOLD | verify identity and final state
REVIEW | projected ready=3 need=3
REVIEW | projected ready=3 need=2
HOLD | verify identity and final state
HOLD | leader changed, refresh baseline
```

**REVIEW** means the supplied facts satisfy this worksheet’s assumptions. It does not authorize execution. **HOLD** identifies missing or conflicting evidence. Both are ordinary printed results. Do not use the script’s exit code to automate maintenance.

The worksheet assumes the operator has already verified communication, directory identity and readiness. It does no live discovery. The election case changes the active controller to 102, which requires a fresh baseline even though the target is still a follower. A new epoch also requires reassessment if 101 wins again. The timeout case intentionally withholds approval even though the proposed four-voter list looks plausible. An uncertain observation cannot establish final membership.

## 5. Write a recovery decision · 10 minutes

Use the last confirmed state to choose your next action.

| Unexpected observation | Response |
|---|---|
| 104 falls behind before addition | Keep 103 online. Investigate replication, storage and connectivity before reconsidering. |
| Addition confirmed but 104 becomes unhealthy | Hold at four voters with 103 running. Restore health before scheduling any further disruption. |
| Leader changes during the ticket | Pause and capture a fresh epoch, leader and membership baseline. Reassess the target and outstanding action. |
| Removal times out after 103 stops | Verify the current voter set and directory IDs from surviving nodes. Avoid a blind retry or automatic restart of 103. |
| 103 is confirmed removed | Keep it stopped. Returning it to membership would require a separately reviewed addition. |
| Majority is lost | Halt planned changes. Preserve metadata and follow the [majority-loss response in Chapter 033](033-quorum-elections-and-majority-loss.md). |

**Example ticket update**

> Hold the replacement after the removal timeout. Our last verified configuration had four voters and 103 was stopped. The remaining three voters were all required. The platform team will confirm whether 103 is still a member and verify replication on 101, 102 and 104 before another action.

Your own ticket should identify the release, management owner, cluster ID, original and intended voter identities, action sequence, expected evidence, stop conditions and recovery owner.

## 6. Check your understanding · 5 minutes

1. Should the patch ticket remove 103 from the voter set before restarting it?
2. Does adding 104 increase the number of simultaneous voter outages tolerated by a healthy three-voter quorum?
3. The node ID matches but the directory ID differs. Can you proceed with removal using the cached ID?
4. After a removal timeout, 103 is absent from the process dashboard. What evidence remains missing?

**Answers**

1. No. Ticket A preserves the voter identity and storage.
2. No. Four voters require three votes, so the group still tolerates one unavailable voter.
3. No. Reconcile the identity mismatch against current membership and storage records.
4. Process status cannot establish membership. Verify the committed voter set and the surviving quorum’s health.

## Primary references

- [Kafka 4.1.2 · Removing a voter and confirming commitment](https://github.com/apache/kafka/blob/4.1.2/raft/src/main/java/org/apache/kafka/raft/internals/RemoveVoterHandler.java)
- [Kafka 4.1.2 · Adding a voter and confirming commitment](https://github.com/apache/kafka/blob/4.1.2/raft/src/main/java/org/apache/kafka/raft/internals/AddVoterHandler.java)
- [Apache Kafka 4.1 · KRaft feature levels, provisioning and controller membership changes](https://kafka.apache.org/41/operations/kraft/)
- [Apache Kafka 4.1 · Node identities and quorum discovery configuration](https://kafka.apache.org/41/configuration/broker-configs/)
- [Apache Kafka 4.1 · Controller monitoring](https://kafka.apache.org/41/operations/monitoring/)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 036, Diagnose a stalled metadata change](036-diagnose-a-stalled-metadata-change.md)
