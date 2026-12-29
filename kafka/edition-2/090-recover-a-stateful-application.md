# Chapter 090 — Recover a stateful application

[Previous · 089](089-state-stores-changelogs-and-transactions.md) · [Master contents](MASTER-TOC.md#part-15) · Part 15 · Schemas and Kafka Streams

**60 minutes** · Part 15 practical assessment · [Python 3.11+ recovery lab](stateful-recovery.py)

## 1. Take the incident · 5 minutes

A Kafka Streams instance loses its local disk. A replacement instance receives the task that maintains customer order totals. The dashboard shows $28 in sales, exactly what checkout expects. Can you reopen the dashboard?

The service owner needs the correct total for **each customer**. Your job is to verify the recovered state at the last committed input position, process the remaining orders in isolation and compare the result with an independent replay.

The lab uses one input partition, one task and a logged key-value store. Every accepted record adds integer US cents to its customer's running total. There are no windows, refunds, duplicate event IDs or currency conversions in the baseline. All six source events are committed.

## 2. Establish the recovery boundary · 10 minutes

Record the application ID, topology version, store name, partition assignment and committed input position before interpreting the restored totals. In this exercise the committed next input position is **4**, and the exclusive end of the comparison interval is **6**.

| Input offset | ID | Customer | Cents | At the time of failure |
| ---: | --- | --- | ---: | --- |
| 0 | e1 | Ada | 1,000 | Committed to the aggregate |
| 1 | e2 | Bo | 500 | Committed to the aggregate |
| 2 | e3 | Ada | 700 | Committed to the aggregate |
| 3 | e4 | Cy | 300 | Committed to the aggregate |
| 4 | e5 | Bo | 200 | Waiting for processing |
| 5 | e6 | Ada | 100 | Waiting for processing |

The restored state should include offsets 0 through 3. The first new input should be offset 4. The end position 6 means the last included record is at offset 5. Keep these positions separate from the offsets of the internal changelog topic.

**Before running the lab**, calculate the three customer totals twice. First use only the four committed inputs. Then use all six. Record your results in cents.

In a multi-partition deployment, record a separate boundary for each input partition. Freeze the comparison at those positions so new arrivals cannot change the expected result halfway through verification. For transactional output, use a committed view and account for transactions still in progress.

## 3. Restore one way and verify another · 15 minutes

### Path A — Restore replacement values

The replacement task has no usable local copy. The lab supplies four committed changelog entries in the following order.

| Entry | Key | Replacement value in cents |
| ---: | --- | ---: |
| 1 | Ada | 1,000 |
| 2 | Bo | 500 |
| 3 | Ada | 1,700 |
| 4 | Cy | 300 |

The second Ada entry replaces the first. Summing the changelog entries would count the first $10 twice. A compacted version containing only the latest value for each key can reconstruct this store. The number of changelog entries alone cannot establish whether restoration succeeded.

The lab restores these values into a Python dictionary. It then applies the remaining order amounts starting at the proposed input position. This models the recovery principle from [Chapter 089](089-state-stores-changelogs-and-transactions.md). Kafka Streams normally manages its own task restoration. Do not manually write to its internal topics.

### Path B — Recompute from the original orders

The independent calculation loads the input events into an in-memory SQLite table. It never reads the changelog or the restored dictionary. For each cutoff it runs the equivalent of this query, with the exclusive input position bound to the placeholder.

```sql
SELECT customer, SUM(cents)
FROM orders
WHERE pos < ?
GROUP BY customer;
```

The two paths share one business definition but calculate it differently. Restoration uses replacement values followed by new additions. Verification sums the original events from the beginning. Comparing them can reveal a stale store or a wrong restart position.

| Customer | Expected before offset 4 | Expected before offset 6 |
| --- | ---: | ---: |
| Ada | 1,700 | 1,800 |
| Bo | 500 | 700 |
| Cy | 300 | 300 |
| **Total** | **2,500** | **2,800** |

For a real incident, check that the input history covers the entire period you plan to reconstruct. If retention removed the beginning, obtain an independently verified starting snapshot and all required subsequent events. A replay of a partial history can produce a convincing but incorrect total.

## 4. Challenge the recovery · 20 minutes

Download [stateful-recovery.py](stateful-recovery.py). Run it from its directory. On Windows with the Python 3.11 launcher, use `py -3.11` in place of `python3`. The program uses the Python standard library and does not connect to Kafka.

```bash
python3 stateful-recovery.py
```

Expected output

```text
clean | REVIEW | resume=4 before={} after={} totals=2800/2800
compacted | REVIEW | resume=4 before={} after={} totals=2800/2800
stale | HOLD | resume=4 before={'Ada': (1000, 1700)} after={'Ada': (1100, 1800)} totals=2100/2800
shifted | HOLD | resume=4 before={'Ada': (1600, 1700), 'Bo': (600, 500)} after={'Ada': (1700, 1800), 'Bo': (800, 700)} totals=2800/2800
ahead | HOLD | resume=5 before={} after={'Bo': (500, 700)} totals=2600/2800
incomplete | HOLD | incomplete input fixture
```

Each difference is shown as **(observed, expected)**. The `before` comparison checks the restored store against the first four orders. The `after` comparison checks the result through offset 5. The two grand totals are displayed as observed/expected cents.

The simulation continues after an initial mismatch to illustrate the impact. In a live incident, hold publication of unverified results and investigate in isolation.

### Diagnose the six cases

| Case | Evidence | Decision |
| --- | --- | --- |
| clean | Both customer comparisons agree and the next position is 4 | Review recovery evidence |
| compacted | The earlier Ada entry is absent, but the latest committed value remains | Accept this representation for the modeled store |
| stale | Ada restores at 1,000 instead of 1,700 | Investigate the missing latest update before processing further |
| shifted | Ada is short by 100 cents and Bo is high by 100 cents | Hold even though both grand totals agree |
| ahead | Initial state is correct, but processing begins at 5 | Investigate why offset 4 was bypassed |
| incomplete | The verifier lacks the first input | Obtain a trustworthy starting point before judging the restored store |

Run two cases separately.

```bash
python3 stateful-recovery.py --case shifted
python3 stateful-recovery.py --case ahead
```

**Question 1.** Which mismatch existed before new processing began? The shifted case already assigns the wrong amounts to Ada and Bo at the committed boundary. Replaying just the two waiting events preserves the error.

**Question 2.** Which mismatch first appears after restoration? In the ahead case, the restored state matches perfectly. Starting at 5 misses Bo's 200-cent order at offset 4. Check the resumed position and the event history before changing the store.

**Question 3.** Would a consumer lag of zero settle either case? A task can reach the end with incorrect balances. Verify the values at the agreed boundary and check the output consumers actually received.

### Understand the limits of the fixture

**Check the input before trusting agreement.** Suppose e6 changes from 100 to 900 cents in the replay file. Both paths use this row after restart, so both could agree on an incorrect total of 3,600 cents. The checker now compares candidate rows and positions with the six fixed entries in `INPUT` and the incident boundary of 4. Try passing a modified copy to `verify()` and keep the reference unchanged. In production obtain the reference from an independently controlled acceptance ledger. This exercise cannot detect a change to the reference itself.

The program requires consecutive offsets from zero because this particular fixture defines six known rows. Real Kafka offsets can have gaps. Use an independent event manifest or another authoritative source to establish production coverage. The verifier rejects repeated event IDs, blank identities, invalid cents and customer totals that would overflow SQLite’s signed 64-bit integer sum. For example, replacing e6 with e5 while keeping every amount unchanged must produce HOLD. The two calculations still share the input fixture. Without an independent manifest, a changed identity that remains unique can escape detection. It cannot detect every pair of missing and duplicated events that cancels out within one customer's balance.

**Record the recovery path.** A warm standby may already hold much of the state. Measure its remaining lag separately from a restore into an empty directory. Record committed input positions, visible outputs and elapsed time for each path. Before a reset, list the input positions that will change and internal topics that will be deleted. Reconcile existing downstream results before allowing replay.

## 5. Make the release decision · 10 minutes

Submit a recovery record with the following evidence.

1. **Identity and scope.** Confirm application ID, store, topology version, input partitions and the intended cutoff for each.
2. **Restoration.** Check task assignment, internal topic availability, restoration progress and the committed position used to resume.
3. **Independent comparison.** List missing keys, unexpected keys and mismatched values at both boundaries. Reconcile event identities where the service requires an audit trail.
4. **Downstream verification.** Compare the latest committed customer-facing result for each key. Confirm a fresh test order changes only the intended customer's total.
5. **Decision and owner.** Name the person who can reopen the dashboard and the owner of any unresolved discrepancy.

A full application reset can change input positions and remove internal topics. Existing output records, local state directories on each instance and external effects need separate handling. Preserve the evidence and review the recovery plan before considering a reset. Keep any independent replay isolated from production outputs.

**Example handoff**

> Hold dashboard publication. The shifted recovery returned the expected $28 overall, but Ada showed $17 instead of $18 and Bo showed $8 instead of $7. The discrepancy existed before catch-up. The Streams owner will verify the restored store against the committed input boundary. The reporting owner will compare corrected per-customer output before reopening.

### Score the assessment

Award two points each for correct boundaries, correct per-customer arithmetic, distinguishing restoration errors from restart errors, identifying incomplete replay evidence and producing a defensible handoff. Aim for eight out of ten. Repeat the shifted case if a matching grand total led you to approve recovery.

The exercise verifies a Python restoration model against actual SQLite queries. Live Kafka Streams task movement, RocksDB restoration, transactional visibility and downstream recovery require a separate cluster rehearsal.

**Lab observation.** The replacement process retained the application ID and used an empty state directory. Its restore listener reported four updates to the totals store. The committed next input position advanced from 4 to 6. Independent SQL sums agreed with the changelog and output by customer at both boundaries. The final totals were Ada 1,800, Bo 700 and Cy 300 cents.

### Primary references

- [Kafka Streams architecture and state restoration](https://kafka.apache.org/41/streams/architecture/)
- [Kafka Streams internal topic management](https://kafka.apache.org/41/streams/developer-guide/manage-topics/)
- [Application reset behavior and limitations](https://kafka.apache.org/41/streams/developer-guide/app-reset-tool/)
- [Consumer isolation and committed reads](https://kafka.apache.org/41/configuration/consumer-configs/)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 091, Operational toil and automation boundaries](091-operational-toil-and-automation-boundaries.md)
