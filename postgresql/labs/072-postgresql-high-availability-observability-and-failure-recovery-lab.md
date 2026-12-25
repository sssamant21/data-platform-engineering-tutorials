# Chapter 072 — HA Observability and Failure Recovery Lab

**PostgreSQL 18 · Disposable HA topology · [Partial PostgreSQL 18.7 evidence](../REVIEW-071-080.md)**

## 1. Prepare a safe drill

Use the [Chapter 071 topology and safety checks](071-postgresql-ha-automation-leader-election-and-failover-orchestration-lab.md), isolated monitoring receiver, independent observer, tested fencing, recovery channel, backup and automatic restoration deadlines. Record the approved loss, interruption, alert delivery, freshness and free-space budgets. Without these controls perform only offline exercises and mark live gates NOT VERIFIED. Never inject faults against production.

## 2. Collect baseline evidence

From the postgresql tutorial directory run the [inspection SQL](sql/072-ha-observability-inspect.sql) in separate sessions for every verified direct TLS service. Set NODE_SERVICE to the appropriate monitoring profile. Require full visibility into statistics and test the role before the drill.

~~~bash
psql -X "service=${NODE_SERVICE:?}" -f labs/sql/072-ha-observability-inspect.sql
~~~

Record UTC, node and instance start, system identity, role, timeline, expected direct peers, primary lock, quorum, fencing, routing, archive state and alert heartbeat. Compare sender reply_time and receiver last_msg_receipt_time against observed feedback cadence and clock uncertainty. On the primary, use primary_flush and the expected physical sender's flush_lsn and replay_lsn. Resample if readings are out of order or stale.

## 3. Practice classifying a stream

Save this synthetic example as samples.json. Run `python3 scripts/replica_072.py samples.json` with the [offline classifier](../scripts/replica_072.py). Expect NO_REPLAY_PROGRESS+GROWING because durable receipt advances while replay stays fixed.

~~~json
{
  "before": {"t":100,"stream":"A-B-run1-tli3","state":"streaming","primary":"0/100","flush":"0/100","replay":"0/100"},
  "after":  {"t":110,"stream":"A-B-run1-tli3","state":"streaming","primary":"0/300","flush":"0/300","replay":"0/100"},
  "now":112,"budget":15
}
~~~

Use integer seconds on one clock. Preserve unavailable LSNs as null. The exercise treats 0/0 as an unusable position. Budget limits both the sampling interval and age of the latest observation. Change the stream label on restart, branch or upstream change. Set state to absent only after a successful complete inventory query finds no expected sender. Use unknown for failed scrapes or stale feedback. Never carry forward old values as a fresh sample. The classifier describes two observations and cannot prove the cause, application freshness or promotion eligibility.

## 4. Verify alert delivery and recovery

Use the [Chapter 070 marker workflow](070-postgresql-planned-switchover-failover-and-split-brain-prevention-lab.md) through the isolated writer proxy. Capture baseline success, latency, unique IDs and fresh reads. For every case save the original observation, rule transition, notification receipt and acknowledgment, recovery evidence and resolved notification. Run one fault at a time and restore the baseline between cases.

| Case | Exercise and expected evidence |
|---|---|
| Idle | Pause test writes. If positions align and streams stay fresh, an old replay timestamp alone must not page. |
| Collector failure | Suppress one lab scrape source with a timed restoration. Require a missing-data alert while independent database checks stay healthy. |
| Disconnected replica | Stop an asynchronous standby through the lab manager. Detect the missing expected sender even without lag values. Restore it before WAL or disk limits and verify replay through a fresh marker. |
| Synchronous wait | Use the [Chapter 069 bounded drill](069-postgresql-synchronous-replication-and-commit-durability-lab.md) in a separate compatible fixture. Match the writer PID and IPC/SyncRep sample to latency. Reconcile the original ID after recovery. |
| DCS | Follow Chapter 071 for a single voter outage and separately for lost majority. Distinguish a Raft election from a database promotion. Capture failsafe decisions and independent exclusion evidence. |
| Routing | Remove the writer from a disposable proxy pool with timed restoration. Verify failed requests and stale session handling. Test wrong-backend detection using a synthetic mismatched route observation. Record simulated evidence separately from real routing. |
| Primary outage | Use the controller's supported lab harness. Record restart or replacement. For a replacement verify exclusion before promotion, lock ownership, timeline ancestry, new routing and reconnection. |
| Archive alert | Replay a synthetic archive failure into the test receiver. Verify alert routing separately from actual archive retrieval and recovery. |

Stop traffic and escalate on suspected dual writers or uncertain exclusion. Avoid another promotion while a previous request is unresolved. Do not extend a fault to satisfy an alert persistence window. Record an unobserved transition as unverified.

## 5. Close the incident

Verify one authorized writer, sustained successful client writes and reads, reconciled transaction IDs and restored replica count. Verify managed rejoin, slots, synchronous policy and proxy pools. Restore a known backup on separate isolated storage through the new timeline to a recorded post-cutover marker. Confirm the marker and document the latest recovery point actually tested.

Measure detection, notification delay, service interruption and time to restored redundancy separately. Attach evidence and an owner to each [scorecard](acceptance/072-ha-observability-scorecard.csv) row. Simulations cannot satisfy live fault or recovery gates. Leave unexecuted gates pending or NOT VERIFIED.

[Return to Chapter 072](../chapters/072-postgresql-high-availability-observability-and-failure-recovery.md) · [Course index](../README.md)
