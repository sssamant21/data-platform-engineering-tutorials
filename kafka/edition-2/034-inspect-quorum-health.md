# Chapter 034 — Inspect quorum health

[Previous · 033](033-quorum-elections-and-majority-loss.md) · [Master contents](MASTER-TOC.md#part-06) · Part 06 · KRaft metadata and controller operations

**60 minutes** · Operations lab · Paper or [Python 3.11+ worksheet](quorum-health.py) · Optional Kafka 4.1 read-only inspection

After the outage in [Chapter 033](033-quorum-elections-and-majority-loss.md), the network team restores connectivity. Controller 101 is active, voter 102 is catching up and observer 104 is still behind. The maintenance team wants to restart 103. **Which evidence would justify reopening the maintenance review?**

You will read two Kafka CLI reports, calculate voter lag and explain what a zero-lag sample can and cannot establish.

## 1. Capture status and replication together · 10 minutes

Use the supplied samples if you have no authorized cluster. For the optional live exercise, run the commands from the root of a Kafka 4.1 distribution. Set `BOOTSTRAP` to a reviewed broker endpoint and `CLIENT_CONFIG` to the path of an approved client properties file. Keep endpoint and directory identities in the incident record.

```bash
(
  : "${BOOTSTRAP:?Set the reviewed broker endpoint}"
  : "${CLIENT_CONFIG:?Set the client properties path}"
  test -r "$CLIENT_CONFIG" || exit 1
  quorum=(bin/kafka-metadata-quorum.sh --bootstrap-server "$BOOTSTRAP"
          --command-config "$CLIENT_CONFIG" describe)
  date -u &&
  "${quorum[@]}" --status &&
  date -u &&
  "${quorum[@]}" --replication &&
  date -u
)
```

Run the block again after an observation interval appropriate to your incident. The exercise uses 30 seconds. These commands make separate requests. An election between them can change the leader, so check that the evidence belongs together before calculating a trend.

- `--status` identifies the cluster, metadata leader, epoch, committed boundary and membership.
- `--replication` shows each replica’s role, log end and fetch history.

If the first command fails, preserve the error. Check client access, endpoint, credentials and the network path. One failed CLI request cannot establish majority loss.

## 2. Read a status report · 10 minutes

The following synthetic sample A was recorded at 09:30:00 UTC. The table shortens the cluster ID and shows only node IDs for membership. In a real incident, match the full cluster ID and verify voter directory identities against [Chapter 031](031-controller-roles-and-quorum-membership.md).

| Status field | Sample A | Interpretation |
|---|---|---|
| ClusterId | lab | Matches the exercise inventory |
| LeaderId | 101 | Active metadata controller at observation time |
| LeaderEpoch | 10 | Leadership term for this comparison |
| HighWatermark | 199 | Metadata positions below 199 are committed |
| MaxFollowerLag | 20 | Largest reported voter follower gap in metadata offsets |
| CurrentVoters | 101, 102, 103 | Two votes required for a majority |
| CurrentObservers | 104, 201, 202 | Metadata followers without voting rights |

The leader’s log end in the next report is 200. Only position 199 lies beyond the committed prefix in sample A. The tables model aligned observations in an established term with fixed membership. The second-highest voter end is 199, so two voters have the prefix through 198. A real status call and replication call can capture different instants.

**Avoid mixing units.** `MaxFollowerLag` counts offsets. Kafka 4.1.2 calculates `MaxFollowerLagTimeMs` using the last caught-up timestamps of the leader and the voter selected for greatest offset lag. It reports zero when the leader itself is selected and −1 when a required timestamp is unavailable. The selected voter need not have the oldest timestamp. An offset gap of 20 gives no direct estimate of seconds remaining. Treat unavailable timing values as unknown and examine the individual replica timestamps.

## 3. Interpret three replication samples · 15 minutes

The table below normalizes the useful fields from sample A. Times have been converted to UTC on the same day. The two broker observers are omitted for space. The leader is the reference point for follower fetches.

| NodeId | Status | LogEndOffset | Lag | LastFetchTimestamp | LastCaughtUpTimestamp |
|---:|---|---:|---:|---|---|
| 101 | Leader | 200 | 0 | — | — |
| 102 | Follower | 180 | 20 | 09:29:59 | 09:24:00 |
| 103 | Follower | 199 | 1 | 09:29:59 | 09:29:58 |
| 104 | Observer | 150 | 50 | 09:29:58 | 09:21:00 |

**Last fetch** records when the leader last received a fetch from that replica. **Last caught up** records when the replica was last known to have caught up. A recent fetch can coexist with a substantial backlog. Either timestamp may be unavailable. Compare timestamps against a consistent clock.

For a matching observation, calculate **lag = leader log end − replica log end**. Voter 102 trails by 200 − 180 = 20. Subtracting its end from the high watermark would give 19, which answers a different question. Observer 104 trails by 50. It deserves investigation but cannot supply a vote.

### Is voter 102 recovering?

All three observations below have leader 101, epoch 10 and the same voter identities. Voter 102 continues fetching. At C its last caught-up time advances to 09:31:00.

| UTC | Sample | Leader end | High watermark | 102 end | 103 end | 104 end |
|---|---|---:|---:|---:|---:|---:|
| 09:30:00 | A | 200 | 199 | 180 | 199 | 150 |
| 09:30:30 | B | 215 | 215 | 210 | 215 | 175 |
| 09:31:00 | C | 220 | 220 | 220 | 220 | 190 |

Work out the lag for 102 at B and C before continuing.

- From A to B, the leader advanced 15 positions and 102 advanced 30. Its gap fell from 20 to **5**.
- At C, both voting followers reached the leader’s end. The committed boundary also advanced to 220.
- Observer 104 still trails by **30**. Check its purpose, resource pressure, storage and network path before considering any role change.

The evidence supports recovery of voter replication during this interval. It does not demonstrate that every controller applied every record or that the next sample will remain healthy.

## 4. Test competing explanations · 10 minutes

Run from the Edition 2 directory. On Windows with the Python 3.13 launcher, substitute `py -3.13` for `python3`.

```bash
python3 quorum-health.py progress
python3 quorum-health.py caught
python3 quorum-health.py stalled
```

Expected output, in command order, follows.

```text
voter 102 | lag 20 -> 5 | closing
voter 103 | lag 1 -> 0 | level with leader
voter 102 | lag 20 -> 0 | level with leader
voter 103 | lag 1 -> 0 | level with leader
voter 102 | lag 20 -> 35 | growing
voter 103 | lag 1 -> 0 | level with leader
```

The first two trials compare A with B and A with C. The third changes B so voter 102 stays at 180. The leader advances to 215, widening the gap to 35. The high watermark can still advance because 101 and 103 form a majority.

**Negative test.** Run `python3 quorum-health.py election`. It deliberately returns exit code 2 because the ending epoch is 11. The leader ID is still 101. The same controller can lead again in a later term. Start a fresh baseline and inspect the intervening election evidence.

**Replacement test.** Run `python3 quorum-health.py replacement`. It keeps the node numbers and epoch unchanged but changes the synthetic directory ID for voter 102. The program exits with code 2. Comparing 180 and 210 as one replica’s progress would be misleading. Verify the storage change and collect a fresh baseline.

This offline worksheet uses fixed fields and compares voting followers only. It rejects decreasing leader ends within a term and inconsistent offsets, including invalid observer ends in these aligned fixtures. It checks that each voter has a unique, nonempty directory label and that the mapping stays unchanged. The labels are illustrative. The worksheet cannot parse CLI output, authenticate the cluster, verify a physical mount or establish clock freshness. Its rejection of a changed epoch is an exercise rule for comparing stable intervals. An epoch change alone does not establish an outage.

## 5. Decide whether to proceed · 10 minutes

At B, restarting 103 would leave 101 and a lagging 102 as the only available voters. The cluster would depend on that pair for new commits. **Keep the restart on hold while 102 is catching up.**

At C, the voting replicas are level in one sample. Reopen the review after repeated evidence shows stable leadership, fresh fetches, intact voter identities and no unresolved replication or application errors. Check that observer 104’s delay does not reflect a shared dependency affecting the voters. Use the approved maintenance criteria for the environment.

| Observation | Next investigation |
|---|---|
| Lag grows and fetch timestamps stop advancing | Check controller connectivity, listener errors, process pauses and disk stalls. |
| Lag grows despite recent fetches | Compare incoming metadata volume with replication throughput and inspect resource contention. |
| Log ends match but a controller reports old state | Compare controller metrics `LastAppliedRecordOffset`, `LastCommittedRecordOffset` and `MetadataErrorCount` over time. |
| High watermark stays flat while log ends also stay flat | Determine whether any new metadata was expected. An idle cluster can show no movement. |
| Leadership changes repeatedly | Capture epochs, voter connectivity and election logs. Separate different terms before comparing lag. |

The CLI log end is a next position. An applied-record metric identifies a record. For example, when the exclusive committed boundary is 220, the last included offset is 219. Comparing 219 directly with 220 as though both were next positions can produce a false one-record alarm.

**Example maintenance update**

> At 09:31 UTC, leader 101 remained in epoch 10. Voter 102 closed a 20-offset gap and both voting followers reached 220. Observer 104 still trails by 30. We will repeat the capture and verify controller application progress and the observer’s network path before rescheduling the restart of 103.

## 6. Check your understanding · 5 minutes

1. At A, why is voter 102’s lag 20 rather than 19?
2. Can a recent fetch prove a replica has caught up?
3. Does a reported maximum voter follower lag of zero establish that all observers are current?
4. If the CLI fails from one host, should the operator immediately restart the active controller?

**Answers**

1. Compare 200 with 180. The high watermark of 199 is the committed boundary.
2. No. Check the replica’s log end, catch-up history and trend.
3. No. At C the voting followers match the leader while observer 104 trails by 30.
4. No. Verify the target, client permissions and connectivity from another authorized vantage point before attributing the failure to the controller.

## Primary references

- [Kafka 4.1.2 · Majority replication boundary](https://github.com/apache/kafka/blob/4.1.2/raft/src/main/java/org/apache/kafka/raft/LeaderState.java)
- [Kafka 4.1.2 · Voter lag and timing calculations](https://github.com/apache/kafka/blob/4.1.2/tools/src/main/java/org/apache/kafka/tools/MetadataQuorumCommand.java)
- [Apache Kafka 4.1 · KRaft runtime status and replication inspection](https://kafka.apache.org/41/operations/kraft/)
- [Apache Kafka 4.1 · Replica log end and timestamp definitions](https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/admin/QuorumInfo.ReplicaState.html)
- [Apache Kafka 4.1 · Controller monitoring metrics](https://kafka.apache.org/41/operations/monitoring/)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 035, Controller maintenance and membership changes](035-controller-maintenance-and-membership-changes.md)
