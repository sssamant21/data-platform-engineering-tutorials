# Chapter 024 — Investigate missing history

[Previous · 023](023-tiered-storage-and-remote-reads.md) · [Master contents](MASTER-TOC.md#part-04) · Part 04 · Topics, replication and storage

**90 minutes** · Part 04 capstone · Paper or Python 3.11+ · No cluster required

Four teams report missing data. Three reports mention offset 167. One team wants to reset every consumer group to the earliest available offset before the next shift. You are on call. **Which records can Kafka still serve, and which recovery actions could make the incident worse?**

Submit a decision for each case and a handoff for the next engineer. Work through Sections 1–4 before opening the answer key. All evidence is synthetic. The four environments are independent.

## 1. Establish what the numbers mean · 10 minutes

An offset identifies a position within one partition of one topic. Start by matching the cluster, topic ID, partition, consumer group and observation time. A recreated topic can reuse a name. After partition growth, the same key can land in a different partition, as shown in [Chapter 019](019-topic-design-and-partition-growth.md).

| Evidence | What it tells you |
|---|---|
| Overall start | Earliest retained position across available storage tiers |
| Local start | Earliest position retained on the broker’s local disk |
| End | Next append position in these stable, fully replicated examples |
| Consumer position | Next logical read position, even if the client already buffered later data |
| Group commit | Saved next position used when the group resumes normally |
| Durable next position | First offset the application has yet to finish, according to its own verified processing ledger |

The durable position is supplied by the application in this exercise. Kafka cannot infer it from a database. Assume no open transactions, no concurrent writes at observation time and no reassignment. The affected leaders are reachable and their replicas are currently in sync. As [Chapter 020](020-replica-placement-and-in-sync-replicas.md) illustrates, current replica health alone cannot establish what a consumer processed yesterday.

Use half-open intervals. For example, `[167, 170)` includes 167, 168 and 169. A difference in offsets counts positions. Multiple events can describe one order, and a compacted range can have gaps.

## 2. Review four incident reports · 25 minutes

### A · The overnight reconciliation job

In the east training cluster, `orders.lifecycle.v1` partition 1 uses local storage and delete-only cleanup. Group `nightly` committed 167. The topic has one-hour time retention and no size limit. Its identity remained unchanged.

| UTC | Evidence |
|---|---|
| 10:45 | Start 100, end 340. Segment 100 covers 100–199. Its largest timestamp is 09:48. |
| 10:50 | Broker retention log records removal of segment 100 under the time policy. Start advances to 200. End stays 340. |
| 10:51 | The group cannot resume at 167. No reset has occurred. |

Calculate the segment age at each check and the distance from the saved position to the new start. What evidence would establish which orders still need work?

### B · The restored customer cache

In the north training cluster, `customer.plan.v1` partition 0 uses compaction only. The overall start is 0 and the end is 8. A backup after offset 2 contains customer c2 with plan basic. Its next position is 3.

An earlier audit captured a null-valued record for c2 at offset 4. A previous scan returned offsets 4, 5, 6 and 7. The current scan from 3 returns only 5, 6 and 7, all for other customers. The cleaner has since removed the old c2 value and its tombstone. The restored cache still lists c2, even though the group has reached 8. The authoritative customer system confirms that c2 is closed.

Explain how an in-range fetch can start at 5. Would seeking back to 0 while retaining the restored cache remove c2?

### C · The restarted billing worker

In the west training cluster, `billing.events.v1` partition 2 has contiguous records from 100 through 339 and an end position of 340. The worker writes one event at a time. Its database transaction records the event ID and advances the durable next position atomically.

| Sequence | Evidence |
|---|---|
| 1 | A poll returns offsets 165 through 169. Consumer position advances to 170. |
| 2 | The database confirms effects through 166. Its durable next position is 167. |
| 3 | A batch callback commits 170 to Kafka before the remaining writes complete. |
| 4 | The worker crashes. On restart, the group resumes at 170. |
| 5 | An independent reader retrieves 167, 168 and 169. Their event IDs are absent from the database ledger. |

Identify the first incorrect action. Would changing `auto.offset.reset` to `earliest` correct a valid existing commit? Decide how to handle the three events without duplicating unrelated billing operations.

### D · The historical export

In the south training cluster, `orders.lifecycle.v1` partition 1 has tiered storage enabled. The overall start is 100, local start is 300 and end is 500. Group `export` needs 167. A dashboard reads 480 successfully.

The broker finds completed remote metadata for offsets 100–199. Fetching the mapped object returns an access denial. The storage audit shows the corresponding denied request from the broker identity at the same time. No object deletion has been established.

Name the failing operation. How many positions would a jump to 300 bypass? What must succeed before the team can declare recovery?

## 3. Verify your deductions offline · 20 minutes

Run these commands from the Edition 2 directory. On Windows with the Python 3.13 launcher, substitute `py -3.13` for `python3`. Each script uses local fixtures. No command reads or changes a live cluster.

| Case | Exercise | What to compare |
|---|---|---|
| A | [Chapter 021](021-log-segments-indexes-and-retention.md) · [Retention worksheet](retention-worksheet.py) | The 10:45 and 10:50 rows |
| B | [Chapter 022](022-compaction-tombstones-and-state-reconstruction.md) · [Customer replay](customer-replay.py) | Resume after cleanup versus a fresh rebuild |
| C | [Offset audit](offset-audit.py) | Which checkpoint is ahead |
| D | [Chapter 023](023-tiered-storage-and-remote-reads.md) · [Tiered reads](tiered-reads.py) | The remote request and the local control read |

```bash
python3 retention-worksheet.py
python3 customer-replay.py
python3 offset-audit.py 100 340 167 170
python3 tiered-reads.py 167 480 --fault storage
```

### Test the opposite failure

The four arguments to the audit are **overall start, end, durable next and committed next**. Keep the first two fixed. Reverse the checkpoints, align them, then move the durable checkpoint below the start.

```bash
python3 offset-audit.py 100 340 170 167
python3 offset-audit.py 100 340 170 170
python3 offset-audit.py 100 340 90 170
```

The four audit calls, including the original Case C call, should produce these lines in order.

```text
SKIP RISK | offsets [167, 170) | 3 positions
REPEAT RISK | offsets [167, 170) | 3 positions
ALIGNED | verify business outcomes separately
STOP | checkpoint below retained start
```

The worksheet prints STOP as a finding and still exits successfully for a well-formed input below the retained start. Check the result text before proceeding. Use this arithmetic only for a verified, contiguous partition and a ledger that advances in processing order. It cannot detect missing keys in Case B or establish access to the remote object in Case D. STOP is a printed investigation finding. Invalid input returns a nonzero exit code.

## 4. Write the incident handoff · 10 minutes

Complete one row per case. If the evidence supports several explanations, state which observation would distinguish them. Do not include customer payloads or credentials.

| Case | Decisive observation | Cause | First safe action | Evidence needed to close |
|---|---|---|---|---|
| A | | | | |
| B | | | | |
| C | | | | |
| D | | | | |

Then write a three-sentence update to the incident lead. Address the proposed group reset, distinguish confirmed impact from possible impact and identify the owner of each recovery step. Keep the original offsets and evidence intact during investigation.

## 5. Compare your decisions with the answer key · 20 minutes

### A · The old segment expired

At 10:45 the latest timestamp in segment 100 was 57 minutes old. At 10:50 it was 62 minutes old. The broker’s deletion record and the start advancing to 200 establish that time retention removed the requested range.

The group is **33 positions behind the retained start**. A reset to 200 can resume later processing but cannot return offsets 167–199. Ask the data owner to compare source IDs against completed output. Recover outstanding events from a verified independent source with duplicate protection. Close when the missing interval is reconciled or the owner has documented the residual gap.

### B · The restored cache missed a deletion

Compaction can remove individual records while keeping later offsets unchanged. Position 3 is in range. The first remaining record at or after it is 5. Reading the surviving records into the old cache leaves c2 untouched.

Isolate the stale view. Build an empty replacement using the complete retained state under the Chapter 022 assumptions. Confirm the scan finishes within the tombstone recovery window. Compare active keys, values and known deletions against the source at a consistent boundary. Verify that c2 stays absent after catch-up before switching readers.

### C · The application committed ahead of its work

Polling advanced the consumer position normally. The callback incorrectly treated every fetched record as finished. The committed position is valid, so the reset policy does not automatically rewind it. All three records are available in Kafka.

Pause the affected processing path and preserve the ledger. Correct the callback to commit only the next position after a contiguous sequence of durable writes. Before replaying, check external payment outcomes as well as database IDs. Use an approved, bounded repair for **[167, 170)** with idempotent handling. Keep the live group paused and use independent read positions. Even if a poll includes 170 or later, apply only the three verified records. Advance the durable checkpoint with each effect and verify it reaches 170 before releasing the live worker. Verify one intended business effect per event, test a restart and reconcile the next position before resuming.

If the database had advanced to 170 while Kafka still held 167, a restart could deliver completed work again. That explains the reverse trial’s repeat risk.

### D · The broker cannot read remote data

Offset 167 falls inside overall retention and below local start. Metadata lookup succeeded. The provider denied the broker’s read request. This confirms the blocked operation. The evidence does not yet identify which policy or identity change caused the denial.

Keep the original position. Jumping to 300 would bypass **133 positions**. Ask the storage owner to verify the intended broker identity and restore the required access through the normal review process. Test known records at 167, 299 and 300 with an independent reader. Confirm that the export catches up and its output reconciles. A dashboard reading 480 alone exercises only local storage.

### Example handoff

> We held the blanket reset because the four jobs need different recovery steps. The data owner is reconciling 33 expired positions, the cache owner is rebuilding a stale customer view, and billing is checking three skipped events against payment outcomes. The storage team is investigating a denied remote read, and the export team will verify records across the local boundary before resuming.

## 6. Score the capstone · 5 minutes

Award one point per criterion met.

| Case | First point | Second point |
|---|---|---|
| A | Explains the two segment ages and 33-position interval | Identifies an independent recovery source and reconciliation check |
| B | Explains the in-range gap and stale c2 entry | Rebuilds into an empty view and verifies deletions |
| C | Distinguishes poll progress from durable completion | Bounds the repair and protects against repeated side effects |
| D | Separates metadata lookup from the denied object read | Preserves 167 and verifies the cross-tier boundary |
| Handoff | Distinguishes positions from business losses | Names owners and explains why a blanket reset is unsafe |

Aim for **8/10**. Rework any answer that recommends an unverified group reset, assumes zero lag proves business correctness or blindly repeats billing effects. This exercise assesses incident reasoning. Live recovery requires separate testing.

## Primary references

- [Apache Kafka 4.1 · Segment deletion and timestamps](https://kafka.apache.org/41/implementation/log/)
- [Apache Kafka 4.1 · Log compaction and offset gaps](https://kafka.apache.org/41/design/design/)
- [Apache Kafka 4.1 · Consumer position and committed offsets](https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/consumer/KafkaConsumer.html)
- [Apache Kafka 4.1 · Offset reset policy](https://kafka.apache.org/41/configuration/consumer-configs/)
- [Apache Kafka 4.1 · Tiered storage and remote reads](https://kafka.apache.org/41/operations/tiered-storage/)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 025, Producer buffers, batching and acknowledgements](025-producer-buffers-batching-and-acknowledgements.md)
