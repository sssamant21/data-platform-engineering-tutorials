# Managed Kafka and order platform review · December 29, 2026

**Keep production traffic on the existing checkout path.** The simulated freshness breach and insufficient shared replay budget both block approval. The isolated experiments do not represent one deployed candidate.

Reviewed Chapters 111–120 from `88105e4`. The [ledger](../../edition-2/source-review.csv) contains 80 points across 48 chapter and URL pairs and 37 distinct destinations for this batch. Checked all 80 source locators after normalizing table separators, inline code formatting and whitespace. The 48 additional points cover the final 25 previously unmapped pairs and add detail to existing mappings. A locator identifies a passage to inspect. It cannot validate a whole chapter.

| Chapter | Evidence and remaining decision |
|---|---|
| 111 | Separate linked IAM service accounts from direct GKE principals. Malformed ACL coverage and operation sets now return UNKNOWN. Local SCRAM tested direct reads and denied group joins. Test ADC renewal, IAM and managed ACLs on GKE. |
| 112 | New broker and subnet calculations passed 72 boundaries. Record the managed broker version independently of the local Kafka 4.1.2 test. Provisioning and replacement alert delivery need a project. |
| 113 | Matched broker CPU and topic metrics to the catalog. The 45 to 48 vCPU example fails the average per-broker resize constraint. The fictional 720-hour worksheet adds USD 216 for 6/24 to 9/36 before storage and transfer. Verify project quotas, disks and actual rates. |
| 114 | Separate observation and ingestion times. The additional zone losses were calculated from local ISR membership. Test physical placement, cleanup and inherited grants separately. |
| 115 | The outbox and replay design uses one peak in the 48-hour input. The replay-only floor is 4,875 events/s. Confirm the closed source cohort and actual retention under load. |
| 116 | Compare the active kubectl context with independent inventory before apply. The [earlier hosted run](https://github.com/sssamant21/data-platform-engineering-tutorials/actions/runs/52433446725) recovered twelve full ISRs and retained three PVC identities on one kind node. Three-worker placement remains untested. |
| 117 | Checked publication ownership, routing, keys and bounded offsets. Offline tests now reject malformed position fields and unexpected delivery fields. The [earlier capture](https://github.com/sssamant21/data-platform-engineering-tutorials/actions/runs/52434013842) reconciled 6,000 cents twice with three repeats on the second pass. Rerun the revised reader with live CDC and test a crash between sink and offset commits. |
| 118 | Consumer position, committed offsets and visible orders can diverge. The stalled simulation first breached at second 331 despite a 250 ms p95. Repeat the full peak with synchronized source and dashboard observations. |
| 119 | Added quorum replication inspection. Keep the historical binary roll separate from metadata changes and classic-to-Streams migration. No binary upgrade, regional fencing or failback was exercised here. |
| 120 | At 5,000 shared reads/s the modeled backlog is 180,000 at the deadline. At 4,900 net reads/s another 36.735 seconds are needed before reconciliation. Reopen only with integrated evidence and owner review. |

## Reproduction and scope

Run the [capstone checks](../capstone/README.md) and the [source checks](README.md). Seven capstone tests, 38 unit tests, the edition structure check and all twelve Java properties fragments passed. Removing the Chapter 120 launch checklist mappings from a temporary copy triggered the new source coverage failure. The check is offline and does not assess semantic support.

The [fresh local run](capstone-live.txt) used the checksum-verified Kafka 4.1.2 archive, JDK 21 with `JAVA_TOOL_OPTIONS=-XX:TieredStopAtLevel=1` and confluent-kafka 2.12.2. One controller and five loopback brokers hosted a three-broker topic. Losing broker 12 left all twelve partitions at risk under an additional loss of A or B. Restoring it cleared that risk. Replayed 36,000 numbered values including 12,000 acknowledged during the outage. A restarted group reached offset 3,000 on each partition. The hosted jobs above were checked from their logs, not rerun.
