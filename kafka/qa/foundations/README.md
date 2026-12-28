# Edition 2 · Chapters 001–010

These checks supplement the beginner exercises. Students can still complete the lessons without running a cluster. The chapter inventory remains conservative.

## Reproduce the checks

Use a trusted checkout with Python 3.12 or 3.13. The offline command runs the original Python blocks with assertions enabled and checks the two paper cases. The Kafka curriculum workflow runs only this part.

```bash
python3 -I kafka/qa/foundations/run.py
```

For the live extension, use a disposable Linux host with a full JDK 21, sufficient memory for six JVMs and temporary disk space. Run from the repository root. The runner verifies the pinned SHA-512 of the [Apache binary distribution](https://archive.apache.org/dist/kafka/4.1.2/kafka_2.13-4.1.2.tgz.sha512) before extraction.

```bash
curl -fSL https://archive.apache.org/dist/kafka/4.1.2/kafka_2.13-4.1.2.tgz -o kafka_2.13-4.1.2.tgz
python3 -I kafka/qa/foundations/run.py --archive kafka_2.13-4.1.2.tgz
```

The live command opens plaintext loopback listeners, creates a fresh cluster ID, starts a dedicated controller and three broker processes, stops brokers 2 and 3 in sequence, then restarts them with their original data directories. The extended run also tests [Chapters 011–020](../workspace/README.md) on the disposable cluster. It adds a fourth broker after the original recovery check and rehearses a two-broker outage. The Kubernetes rebuild is separate.

Only subprocesses created by this run are stopped. The runner removes its temporary directories on normal exit and handled failures. It accepts no external bootstrap address. Require a zero exit code and the final live success line.

## Evidence · December 28, 2026

Lesson revision [a9a4e83](https://github.com/sssamant21/data-platform-engineering-tutorials/commit/a9a4e8347488feb6483a083a6bd03073da637ee3). Linux, Python 3.12.16, OpenJDK 21.0.13.1, Kafka broker and Java client 4.1.2. See [captured output and lesson digests](results.txt). The [existing checker](../../edition-2/check-foundations.py) runs nine Python blocks across eight lessons, including 10,000 backlog projections and 120 event permutations.

| Chapter | Verified behavior | Scope limit |
|---|---|---|
| 001 | Brokers 1 and 3 retained partitions 0 and 1 respectively after broker 2 stopped. Partition 1 moved to 3 and accepted another record. | Controlled shutdown on one host. |
| 002 | Three arrivals at offsets 18–20 contained e1, e2 and e2. The Python fixture reconciled two business events and rejected conflicts. | Live records used event IDs. No transactional outbox. |
| 003 | Independent positions 21 and 19 survived restart. Rebuilding from 18 preserved the analytics commit. | Queue crash and retention expiry were simulated. |
| 004 | Offset distance fell from three to zero. The deadline exercise requires 1,100 records/s and leaves 36,000 pending at 900/s. | The projected rates are arithmetic, not measured capacity. |
| 005 | Kafka preserved version 2 before version 1 in append order. The Python exercise reconstructed the business sequence. | No provider retry or clock fault injected. |
| 006 | A reader resumed at 77, saw r9 again and explicitly committed 78. The exercise gives 180 seconds to catch up and 27 hours of history. | Synthetic request only. The ledger, durable business save and provider protections are assumptions. |
| 007 | One seed discovered three brokers. With a deliberately unreachable advertised port, another partition remained writable. A normal listener reached the same healthy target broker. | A bound, non-listening loopback port models a connection failure. DNS failure remains a paper case. |
| 008 | Offset 18 identified different records across partitions. A committed-only reader seeking 0 skipped an aborted record and marker to return 2. | This gap uses transaction visibility. Compaction was not induced. |
| 009 | A fresh Java producer confirmed all five key destinations before and after three partitions became four. Explicit selection overrode routing. | No production expansion or in-flight migration. |
| 010 | With replication factor 3 and minimum ISR 2, writes succeeded at ISR sizes 3 and 2. Size 1 returned NotEnoughReplicasException. Recovery restored ISR 3 and all acknowledged values in order. | No controller quorum failure, disk loss or zone outage. |

## Regression discovered during validation

A development run appended the visible record at offset 1 after aborting a transaction. The harness had assumed the abort marker already occupied that offset. The corrected fixture waits up to 30 seconds for the committed read boundary to reach 2 before appending. It then checks the returned offset and payload. This establishes a reproducible gap for this exercise. Applications should always use the actual position returned by Kafka.

The Java harness adapts the explicit assignment, bounded polling, commit and replay approach from [Chapter002Lag](https://github.com/sssamant21/data-platform-engineering-tutorials/blob/a006be2d09f38d74d5c96671f4ede480f5eeb4f6/kafka/qa/runtime/Chapter002Lag.java) and the leader checks from [Chapter003LeaderFailover](https://github.com/sssamant21/data-platform-engineering-tutorials/blob/a006be2d09f38d74d5c96671f4ede480f5eeb4f6/kafka/qa/runtime/Chapter003LeaderFailover.java). All observations were generated afresh. These results cover specific scenarios and grant no blanket operational certification.
