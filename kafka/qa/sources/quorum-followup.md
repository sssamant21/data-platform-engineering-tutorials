# Chapters 031–040 · Quorum and placement follow-up

Rechecked 55 locators and added 34 to the [source ledger](../../edition-2/source-review.csv). The 89 checks span all 49 chapter and URL pairs across 27 destinations. Compared source passages with whitespace, markup and case normalized and used the pinned release code for implementation details. Protocol proposals explain design. A source locator alone cannot certify every procedure in a chapter.

| Chapter | Observations and decisions |
|---|---|
| 031 | The dynamic quorum reported finalized kraft.version 1, three voter directory identities and a caught-up observer. Checked 508 availability combinations. Observer 104 did not count until added to the voter set. |
| 032 | The decoder and metadata shell showed orders in a copied snapshot. Tested six exclusive boundaries and 60 offset or epoch fault placements. At end 124 the image has leader 201 and 48-hour retention. No damaged directory was restored. |
| 033 | Leader loss triggered a different leader at a higher epoch. After a second voter stopped, a create timed out while an existing orders partition acknowledged a write. The 64 connectivity assignments are simulations. No failover deadline is inferred. |
| 034 | Metadata progress resumed with zero observed voter lag. Tested 441 lag comparisons and changed identities separately. An observer can lag even when maximum voter lag is zero. |
| 035 | Restarted a follower with its original identity. Added 104, stopped and removed a retiring voter, then verified a new metadata change and stable topic ID. The voter count went from three to four to three. Checked 2,048 plan combinations. |
| 036 | The timed-out topic existed after recovery. The runner skipped a duplicate create, verified three partitions, RF3, minimum ISR two and full ISR, and received a partition 1 acknowledgement. The commit time remains unknown. Checked 81 evidence combinations. |
| 037 | The trace now requires one matching StrimziPodSet owner by kind, name and UID on the same reference. The hosted placement assertion also rejects missing generation pairs. The inspection script can still display incomplete status during reconciliation. |
| 038 | Tested 160 replica and ISR combinations. Losing zone A in the initial example leaves 2/1/1 in-sync copies. Scheduling constraints and Kafka rack assignment require separate evidence. |
| 039 | A missing capacity or mismatched storage class now stops the class-backed lab trace. The reverse claim UID and reclaim policy checks still apply. Object identity does not prove disk contents. No volume was deleted for this check. |
| 040 | Tested 2,304 drain combinations plus stale budget and Drain Cleaner cases. Worker w4 remains 150m short after the disruption budget recovers. The earlier hosted test used a different one-Pod budget and a server-side dry run. |

## Reproduction and limits

Follow the [quorum runner instructions](../quorum/README.md) for the [fresh Kafka 4.1.2 run](quorum-followup-live.txt). Seven isolated loopback processes ran on Linux with JDK 21. Run the following from a trusted repository root with Python, Bash and jq.

```bash
python3 -I kafka/edition-2/check-quorum-placement.py
python3 -I kafka/qa/quorum/trace_cases.py
```

The 13 simulated trace cases cover valid records, missing or ambiguous owners, name and UID drift, owner fields split across references, absent generation evidence, missing capacity, absent or mismatched classes, changed claim identity and PV termination. The fixtures replace the Kubernetes queries and execute the lesson filters locally.

Merged each of five YAML fragments from 037, 038 and 040 independently into a fresh copy of its corresponding Chapter 016 object. All passed Draft4Validator checks against the Strimzi 1.0.1 served and stored v1 Kafka and KafkaNodePool schemas. This tests schema shape only.

Rechecked the [archived hosted job](https://github.com/sssamant21/data-platform-engineering-tutorials/actions/runs/52400687829/job/162088048639). It reported the 500m to 750m roll, placement dry runs, preserved PVC, PV and topic identities, dry-run eviction denial and cleanup. It predates these stricter checks. A new Strimzi rollout, multi-zone scheduling, real drain, Drain Cleaner interaction and destructive storage recovery remain untested here.
