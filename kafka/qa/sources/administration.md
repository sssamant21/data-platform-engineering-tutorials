# Administration and incident review · December 29, 2026

Reviewed 50 timed sections, 22 Bash blocks, ten worksheets, two CSV examples and three partial YAML specifications. The [ledger](../../edition-2/source-review.csv) maps 75 points across all 55 chapter and reference pairs, using 33 distinct sources. The thresholds in the exercises are local decisions. A mapped reference does not establish full operational readiness.

## Findings

| Chapter | Review and limits |
|---|---|
| 061 | Verified source precedence for 512 layer combinations and 2,080 thread transitions. The integer lower bound allows 11 to 5 but a direct return from 5 to 11 fails the doubling limit. Recheck the inherited setting before deletion. |
| 062 | A current-offset export can substitute an end offset for a missing commit. Check the group description independently. For the fixed fixture, moving P0 from 104 to 101 adds three positions. P1 must stay at 202. Empty membership does not exclude a manual committer. |
| 063 | Project ISR per partition before taking another broker offline. Loss of a required peer or quorum latches escalation. Unreliable telemetry resets the healthy observation period. A count alone cannot establish leadership. |
| 064 | Parsed all three YAML fragments and checked the binary and metadata pairs. The worksheet covered 4,608 combinations of versions, pins, finalized levels and evidence flags. An omitted pin can permit automatic advancement. Do not combine the historical 4.2.0 example with classic-to-Streams group migration. |
| 065 | The original replay could compare a changed export with its own output. The lab now compares the topic definition and ordered rows against independent fixtures before topic creation. Ten negative export tests include empty identities, duplicate JSON members and an offset type mismatch. The test checks presence of source IDs and separation from the target. It cannot authenticate source identity or establish cross-service consistency. |
| 066 | Tested 384 paired window cases, plus recovery scenarios. The worksheet now distinguishes restoring a setting from reconciling failed or missing sends. The measured 20 ms run breached the relative p95 limit by 3.84 ms and saved no requests. Hold expansion. |
| 067 | Replayed each evidence cutoff. Between 10:01 and 10:03 P1 end advanced by 200 and its commit by 40. Its gap grew by 160. A rollback and better recent samples still leave earlier orders to reconcile. Simulated incident command only. |
| 068 | Tested 360 worksheet inputs. In Kafka 4.1.2 the CLI counts a missing leader as under minimum. A count equal to the threshold independently matches the at-minimum filter. The regression below reproduced this overlap with two reported ISR members and no leader. No physical disk or quorum failure was induced. |
| 069 | Tested 768 progress and poll-age combinations. A waiting caller can time out before a successful acknowledgement. Retain the future and check the sink before retrying. The fixed C3 case advances a commit beyond durable work. |
| 070 | Tested six mapped exceptions at six evidence depths. The local connection test distinguished a private name lookup failure, TLS name mismatch, SCRAM rejection and explicit topic and group denials. External DNS and managed identity remain untested. |

## Reproduction

Follow the [lab setup](../admin/README.md). Run from the repository root with JDK 21 and KAFKA_HOME set to the extracted Kafka 4.1.2 distribution. The Java check uses package-local CLI classes specific to that version. It does not contact a broker.

```bash
python -I kafka/edition-2/check-administration-triage.py
python kafka/edition-2/check-edition.py
python -B -m unittest discover -s kafka/edition-2 -p 'test_*.py'
python kafka/qa/sources/source_coverage.py
classes=$(mktemp -d) || exit 1
javac -proc:none -cp "$KAFKA_HOME/libs/*" -d "$classes" kafka/qa/sources/PartitionFilters.java &&
java -cp "$classes:$KAFKA_HOME/libs/*" org.apache.kafka.tools.PartitionFilters
```

All seven Java cases, the offline chapter suite, 37 unit tests and the 120-chapter structure check passed.

## Earlier hosted evidence

Rechecked the [Strimzi upgrade log](https://github.com/sssamant21/data-platform-engineering-tutorials/actions/runs/52409184274/job/162116669996). A single dual-role node retained cluster identity and three keyed records at 4.1.2 with 4.1-IV1, 4.2.0 with 4.1-IV1 and 4.2.0 with 4.2-IV1. The [canary log](https://github.com/sssamant21/data-platform-engineering-tutorials/actions/runs/52409580330/job/162117989742) shows 8,000 measured records reconciled, 200 requests per producer and 23.27 versus 9.43 ms trial p95. It also shows a timed-out wait followed by acknowledgement on the same future.

The 4.2.0 archive could not be retrieved during this pass. The [earlier six-process roll](../admin/results.txt) was not repeated. The hosted single-node result does not test multi-node Strimzi availability, downgrade safety or disaster recovery.

## Fresh Kafka 4.1.2 results

The [local results](administration-live.txt) cover the new single-version mode and the separate connection lab. Use the verified 4.1.2 archive as the only archive argument to each command.

```bash
python -u kafka/qa/admin/run.py --restore-only "$old"
python -u kafka/qa/admin/connection.py "$old"
```

- Broker 11 inherited 10 I/O threads, accepted an override of 14 and inherited 10 again after deletion. The lab restored the original baseline.
- The Chapter 062 preview did not change commits. A separate synthetic replay read offsets 101–103, restored P0 to 104 and kept P1 at 202.
- The logical export preserved positions 70 and 72 on P0 and 15 and 16 on P1. The independent fixture check passed. The fresh cluster used a distinct topic ID and assigned positions 0 and 1 on each partition. Both overrides, keys and ordered records matched.
- All seven group snapshots and four isolated consumer cases matched the expected offsets. Event 1350 was absent in C3 despite zero committed lag. The connection harness confirmed the expected denials and successful controls.
