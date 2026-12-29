# Chapter 022 — Compaction, tombstones and state reconstruction

[Previous · 021](021-log-segments-indexes-and-retention.md) · [Master contents](MASTER-TOC.md#part-04) · Part 04 · Topics, replication and storage

**60 minutes** · Recovery investigation · Paper or [Python 3.11+ worksheet](customer-replay.py) · No cluster required

A customer closed their account. After a cache restore, the account appears active again. The consumer has reached the end of the partition and reports zero lag. **How can it be caught up and still be wrong?**

You will rebuild a customer view twice, identify the missing delete operation and decide which result is safe to serve.

## 1. Choose what the topic must preserve · 10 minutes

A **materialized view** is a stored answer to a query. Here the query is “Which customers are active, and what plan does each have?” Each customer ID maps to one plan. Removing a customer removes the ID from the view.

[Chapter 021](021-log-segments-indexes-and-retention.md) followed time and size limits. **Log compaction** solves a different problem. As Kafka cleans older data, it can remove superseded values for the same key within a partition. A reader can use the remaining records to rebuild current state under the conditions below.

| Topic policy | What can disappear? | Consequence for recovery |
|---|---|---|
| `delete` | Whole old segments based on time or size | Replay is limited to retained history. |
| `compact` | Older values for a key and eventually its delete marker | A full rebuild can recover current keyed state. Earlier transitions may be gone. |
| `compact,delete` | Both superseded records and expired segments | Even the latest value for an inactive key can age out. Verify another recovery source. |

Use `customer.plan.v1` with `cleanup.policy=compact` and one partition. The key is a stable customer ID. Every non-null value fully replaces that customer’s plan. For example, `gold` tells us the complete current plan. An instruction such as “upgrade one level” would require earlier context that compaction might remove.

For multiple partitions, keep each key’s updates together. A change in key encoding or partition count can split a customer’s history. Revisit [Chapter 019](019-topic-design-and-partition-growth.md) before expanding a compacted topic.

## 2. Apply eight records by hand · 10 minutes

A **tombstone** is a record with a key and a null value at the Kafka record level. The consumer interprets it as a request to remove that key. The text `"null"`, a zero-length byte array and a JSON field containing null are all non-null payloads when sent as bytes. Verify what the serializer actually sends.

Start with an empty view. Work down the table in offset order. Write down the view immediately after offset 2 and again after offset 7.

| Offset | Customer key | Value | Action |
|---:|---|---|---|
| 0 | c1 | basic | Add c1 |
| 1 | c2 | basic | Add c2 |
| 2 | c3 | gold | Add c3 and take a snapshot |
| 3 | c1 | plus | Replace c1’s plan |
| 4 | c2 | Kafka null | Remove c2 |
| 5 | c3 | plus | Replace c3’s plan |
| 6 | c4 | basic | Add c4 |
| 7 | c1 | gold | Replace c1’s plan again |

The snapshot contains **c1 basic, c2 basic and c3 gold**. It stores **3** as the next offset to read. The final view should contain **c1 gold, c3 plus and c4 basic**. Both views have three rows. A row-count check alone would miss the difference.

Kafka uses partition offset order for this exercise. A late update with an older business timestamp can still replace a newer business value if it arrives at a higher offset. Enforce business version rules before publishing the state you intend to preserve.

## 3. Compare three views of the log · 15 minutes

Consider a fixed range ending at position 8. Assume all eight records are committed and their segments have already rolled. A cleaner pass can remove old versions and retain the marker. Observation C assumes a later cleaning pass after the marker became eligible for removal. Later writes outside our range can drive cleaning and are assumed to use unrelated keys. For the opening zero-lag incident, assume the reader also processed those later records and saved its position at the live end. These are possible observations at different times. They are not a schedule for the cleaner.

| Observation | Offsets returned by a scan | What changed? |
|---|---|---|
| A · Original history | 0, 1, 2, 3, 4, 5, 6, 7 | All changes are present. |
| B · Tombstone retained | 4, 5, 6, 7 | Older values have been removed. Offset 4 still tells readers to delete c2. |
| C · Tombstone removed | 5, 6, 7 | Neither the old c2 value nor its delete marker remains. |

Compaction preserves the offsets and order of surviving records. Assume the log start remains 0 and stop the scan before offset 8, even if the live end advances. A fetch from position 3 in C can return offset 5 first. Position 3 is still within the log’s range. This differs from the out-of-range offset in Chapter 021.

### Which restore is correct?

Cover the result column and predict each outcome. The old snapshot always starts with c2 present.

| Starting view | Input | Result for c2 | Explanation |
|---|---|---|---|
| Empty | A from the beginning | Absent | Offset 1 adds c2 and offset 4 removes it. |
| Old snapshot | B from position 3 | Absent | Offset 4 removes the saved c2 entry. |
| Old snapshot | C from position 3 | **Incorrectly present** | No remaining record touches c2. |
| Empty | C from the beginning | Absent | Nothing adds c2. |

**The stale restore reaches position 8.** Its lag against the fixed target is zero. Catching up on unrelated keys beyond that target still leaves c2 in the cache. Kafka cannot infer that a key in an external cache should have been removed. Rewinding the consumer while keeping that cache populated repeats the same mistake.

A later non-null value for c2 would create it again under this contract. A tombstone does not prevent future writes.

## 4. Evaluate the recovery window · 10 minutes

The log cleaner works in the background. Multiple values for a key can coexist in a read, and the active segment is excluded from cleaning. A consumer must apply the updates in order.

| Topic setting | How to interpret it |
|---|---|
| `min.cleanable.dirty.ratio` | Influences when enough uncompacted data has accumulated for cleaning. |
| `min.compaction.lag.ms` | Sets a minimum age before records become eligible for compaction. |
| `max.compaction.lag.ms` | Limits the wait for eligibility. Cleaner capacity still affects completion time. |
| `delete.retention.ms` | Controls retention of tombstones and bounds how quickly a reader starting at the beginning should finish its scan. |

Suppose `delete.retention.ms` is 86,400,000 ms, or 24 hours. A full scan from the beginning takes 18 hours. A nine-hour interruption during that scan brings elapsed time to 27 hours. The reader may have applied an old value before the cleaner removed its tombstone. Even an initially empty view can now be wrong.

**Treat that interrupted rebuild as unverified.** A missed marker is possible. The elapsed time alone cannot prove that a specific marker disappeared. Measure end-to-end scan time under load, including retries and interruptions. Keep a safety margin and verify the result against a trusted reference.

An old snapshot creates a separate risk. A five-minute catch-up cannot recover a tombstone already removed before the restore started. Check the snapshot’s age, the recorded partition positions and evidence of delete coverage. Increasing retention today cannot restore yesterday’s missing marker.

## 5. Reproduce and resolve the incident · 10 minutes

Run the worksheet from the Edition 2 directory. On Windows with the Python 3.13 launcher, use `py -3.13 customer-replay.py`.

```bash
python3 customer-replay.py
```

Expected output follows.

```text
Full history | c1=gold c3=plus c4=basic
Resume with marker | c1=gold c3=plus c4=basic
Resume after cleanup | c1=gold c2=basic c3=plus c4=basic
Fresh after cleanup | c1=gold c3=plus c4=basic
```

The script uses Python `None` for a Kafka null. It copies the old snapshot before applying changes so that one trial cannot repair the next trial’s input. The three record sets are supplied fixtures. The script never contacts Kafka or predicts cleaner timing.

### Recovery procedure

1. **Isolate the suspect view.** Prevent it from authorizing access. Preserve its checkpoint, snapshot creation time, topic identity, partition bounds and effective cleanup settings. Use synthetic or redacted IDs in incident notes.
2. **Check the recovery source.** Confirm full replacement values, stable key placement and adequate history. If an earlier delete policy removed required state, rebuild from an authoritative source with a consistent change boundary.
3. **Build a separate empty view.** Record a target end position per partition. Replay from the earliest available positions and keep tracking new writes. A fixed end offset does not freeze the log. A newer value beyond the target can cause a required earlier value to disappear during the scan. If the report needs an exact historical state, use a consistent snapshot and a preserved change history. Verify that every partition reaches the target and that the scan fits the recovery window.
4. **Reconcile before switching.** Compare keys and values at a consistent boundary with the source of truth. Include deleted IDs, newly created IDs and changed plans. Investigate unexpected keys even when counts match.
5. **Switch only after verification.** Save state and matching next offsets together. Confirm current updates and removals reach the new view. Keep the suspect copy isolated for diagnosis according to the applicable data-handling rules.

A tombstone concerns one keyed log. Separate caches, exports and backups have their own lifecycles. A missing Kafka record alone cannot demonstrate deletion across those systems.

## 6. Check your understanding · 5 minutes

1. A fetch from offset 3 returns offset 5. Does that prove a broker lost data?
2. A serializer turns a delete into the four UTF-8 bytes for `null`. How does Kafka interpret it?
3. The restored view is caught up but contains c2. Should the team reset offsets and replay into the same view?

**Answers**

1. No. Compaction can leave gaps inside the retained range. Check the partition bounds, policy and key history.
2. It is a non-null value. The cleaner cannot treat those bytes as a tombstone.
3. No. In observation C, replay leaves the old entry untouched. Build an empty replacement from a verified source and reconcile it before use.

## Primary references

- [Apache Kafka 4.1 · Log compaction, ordering and delete markers](https://kafka.apache.org/41/design/design/)
- [Apache Kafka 4.1 · Cleanup policies, cleaner eligibility and delete retention](https://kafka.apache.org/41/configuration/topic-configs/)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 023, Tiered storage and remote reads](023-tiered-storage-and-remote-reads.md)
