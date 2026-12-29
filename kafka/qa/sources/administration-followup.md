# Chapters 061–070 · Administration, recovery and incident response

Rechecked 76 [source points](../../edition-2/source-review.csv) and added 33, bringing this range to 109 distinct chapter, URL and locator combinations across 55 chapter and URL pairs and 33 destinations. The edition has 1,089 mapped points. Compared the rendered text or pinned source with whitespace and case normalized. The exception-directory entry was checked by retrieving the named Java file and inspecting its class. Also verified both binary archive SHA-512 digests against the Strimzi 1.0.1 version table. These checks cover the recorded claims. Exercise thresholds and incident data are synthetic.

| Chapter | Checks and decisions |
|---|---|
| 061 | Checked 512 source combinations and 2,080 transitions. The integer lower bound permits 11 to 5. Returning directly from 5 to 11 exceeds the doubling limit. Check the current lower layer before deleting an override. |
| 062 | Reviewed the CLI preview path, fallback to end offsets and the Admin API. A multi-partition change can succeed for only some partitions. Require an empty group, exclude other committers and verify each position after a change. Tested 126 state, member and target combinations against a confirmed baseline. |
| 063 | Checked recovery, escalation and telemetry gaps. A blank membership list previously became an empty set and could latch an unsupported incident. Added 12 negative cases for missing or malformed evidence. Confirmed loss of a required peer still latches escalation. |
| 064 | Parsed all three partial YAML examples and checked 4,608 node, metadata and evidence combinations. Preserved the pin through the binary roll. The historical target is for this exercise only. Keep classic-to-Streams migration separate because of the 4.2.0 issue documented in the upgrade guide. |
| 065 | Reproduced acceptance of substituted nonempty source IDs before the fix. The session now retains both IDs outside the JSON. Restore rejects a replaced or swapped pair, missing independent evidence and same-cluster replay before running the target exercises. It checks the new topic ID before writing. This protects a single rehearsal against accidental substitution. It does not authenticate a durable archive. |
| 066 | Tested 384 paired combinations and the recovery scenarios. The live probe now measures the scheduled-to-call delay separately for each producer and compares p95 thresholds using nanoseconds. Request savings and recovered settings cannot settle missing callbacks. |
| 067 | Checked all 20,402 pairs of miss counts from 0 through 100 with one- and two-minute spacing. The new optional pairs view identifies 10:01 for paging and 10:08 for recovery monitoring. Gaps and incident notes cannot establish consecutive samples. No automatic closure or paging occurs. |
| 068 | Checked 360 worksheet cases and seven Kafka CLI predicate cases. A leaderless partition with two reported ISR members matched both filters at minimum two. A future log-directory copy is not a separate broker. Directory discovery failure must be recorded separately from a storage fault. |
| 069 | Evaluated 768 progress and polling cases. Keep the application’s durable position separate from the group checkpoint. The caller’s wait can expire before the send future completes. Reconcile before resending. |
| 070 | Exercised six exception classes at six depths of confirmed stages. The private hosts file and loopback listeners isolated lookup, certificate name, authentication and resource authorization failures. The test did not use external DNS or a managed identity provider. |

## Reproduction

Use the [administration runner](../admin/README.md) and the [package-local Java test](administration.md#reproduction) with JDK 21. See the [sanitized results](administration-followup-live.txt). The tests use temporary local clusters with separate storage. This pass used two active JVM processors and tiered compilation limited to level 1 for the server processes and for the rolling lab’s Kafka commands. The Bash examples were syntax-checked and the edition checker compared each of the ten expected worksheet outputs.

The local check covered 120 chapters and 38 unit tests. The preview audited 126 pages, 1,465 local links and 302 downloadable links. No public site was changed.

## Kafka 4.1.2 to 4.2.0

The local six-process rehearsal used three dedicated controllers and three brokers, each with persistent identity across its restart. With each broker absent, the exercise wrote to both RF 3 partitions at minimum ISR 2 and subsequently read back all six acknowledged records. The explicit directory request for brokers 10–12 failed with 12 absent. After each return, checked the original IDs, full ISR and three caught-up voters. New binaries initially reported 4.1-IV1. A separate dry run and feature change advanced metadata to 4.2-IV1. The probes verified committed visibility, exclusion of aborted data and the consumer checkpoint at all three stages. This was a local Kafka roll. Multi-node Strimzi reconciliation, downgrade, physical disk failure and production interruption budgets remain open.

Four additional negative controls replaced the two source identifiers individually, swapped them and substituted the original cluster as the destination. The restore function rejected all four before any instrumented configuration, offset, progress or topic operation. This check used stand-ins for target operations.

## Restore and progress

The 4.1.2 source export contained committed records at 70 and 72 on P0 and 15 and 16 on P1. The transaction marker consumed the intervening P0 offset. The fresh 4.1.2 target passed the identity and fixture checks, retained both topic overrides and reproduced the keys and payloads in order at offsets 0 and 1 per partition. This exercise covers four selected events. It does not establish point-in-time consistency across services.

Broker 11 inherited 10 threads, used 14 under the override and returned to 10 after deletion. The lab restored the original sources on all three brokers. In the isolated group the CLI preview left both commits unchanged. An explicit test commit moved P0 from 104 to 101, replayed 101–103 and restored 104. P1 stayed at 202.

Seven group snapshots reproduced the P1 gap increasing from 145 to 305 and ultimately declining to 15. The four C1–C4 tuples in the log report end, position, durable next offset and committed next offset. The C3 checkpoint of 1,400 preceded confirmation of work from 1,300 onward. The separate SQLite sink lacked event 1,350 despite zero committed lag.

## Producer trial decision

**Hold expansion.** The fresh run reconciled all 8,000 measured IDs and eight warm-ups in order. Both producers exceeded the 25 ms callback p95 ceiling during baseline. The synthetic runner continued to collect diagnostic evidence. A real rollout would stop at baseline.

| Window | Control and trial p95 (ms) | Control and trial Produce requests |
|---|---|---|
| Baseline 5 ms | 93.71 / 91.43 | 204 / 203 |
| Trial 20 ms | 102.71 / 147.68 | 201 / 199 |
| Restored 5 ms, first | 190.25 / 161.15 | 201 / 201 |
| Restored 5 ms, second | 156.47 / 134.78 | 206 / 203 |

The trial missed the 180-request exercise target and the relative p95 limit of 10 ms. Maximum trial start delay reached 309.67 ms against a 300 ms burst interval. Both recovery windows missed the absolute latency requirement. Investigate the test environment and repeat with a healthy baseline before attributing a change to linger. The earlier measured example in Chapter 066 belongs to a different run.

The Chapter 069 caller timed out and the same future subsequently acknowledged offset 1. The missing-topic metadata probe also timed out. The two outcomes need different diagnoses.
