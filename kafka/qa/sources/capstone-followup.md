# Managed Kafka and order platform follow-up · December 29, 2026

[Review ledger](../../edition-2/source-review.csv) · [Selected results](capstone-followup-live.txt) · [Earlier experiments](capstone.md)

**HOLD production traffic.** The simulated peak breached freshness and the proposed shared read rate misses the deadline. Keep the existing checkout path. Only the product owner can reopen the decision after reviewing one identified candidate and its recovery evidence.

Starting at `8917566`, checked the 80 existing source passages and added 35. All 115 locators matched after normalizing formatting and whitespace, across 48 chapter and reference pairs and 37 destinations. For the two GitHub source links, checked the tagged raw files. The edition now maps 1,263 selected points across all 647 pairs. Other claims can share those sources and remain unverified.

| Chapter | Finding and required follow-up |
|---|---|
| 111 | Unknown operations in an otherwise valid permission summary could conceal a write allowance. Reject noncanonical operation names. Test ADC renewal, effective IAM and managed ACLs with the chosen GKE identity. |
| 112 | Four retained brokers still need five addresses per subnet after downsizing. Check actual inventory, unique VPCs, location, regional quota and endpoint reachability before provisioning. |
| 113 | Omitting the hot broker gives a misleading 35% for the two survivors. The complete sample gives 53.3% overall and 90% on broker 1. Reject invalid broker IDs. Pricing is fictional. Verify actual charges and alert delivery separately. |
| 114 | Unknown labels can conceal a remaining test grant. Require an exact inventory vocabulary and integer partition IDs. Physical zone loss and resource removal remain untested. |
| 115 | Separate a duplicate event from a second acceptance for the same order. Confirm source order and frozen boundaries before measuring replay. |
| 116 | A full ISR cannot establish topic continuity. Check ID and placement. [Prior hosted log](https://github.com/sssamant21/data-platform-engineering-tutorials/actions/runs/52433446725/job/162198507155) confirmed three PVC identities and twelve healthy partitions on one kind node. No new multi-node run. |
| 117 | Reject mixed position formats, duplicate offsets and gaps within saved captures. Offline interruption left one effect for 2,599 cents. A full replay produced three orders for 6,000 cents with one repeat. [Prior CDC log](https://github.com/sssamant21/data-platform-engineering-tutorials/actions/runs/52434013842/job/162200387546) showed three repeats on a second complete pass. The revised reader needs a fresh connector run and a real group crash between sink and offset commits. |
| 118 | The synthetic stall breached at second 331 despite a 250 ms p95. Distinguish a lost slot from ordinary lag. Capture synchronized timestamps under sustained live load. |
| 119 | Stop the Bash inspection on errors. Verify voters and metadata separately. The historical version pair is illustrative. No new binary roll, feature finalization or regional recovery run. |
| 120 | 5,000 shared reads/s leaves 180,000 events after one hour. Reserving five minutes for comparison with the full peak inside the read phase requires at least 5,500/s for the first 3,300 seconds. Benchmark end-to-end reconciliation, fallback and service verification before approval. |

## Regression and scope

Eight capstone tests checked all 20 Bash blocks for syntax, compared local outputs and exercised rejection cases. All 40 unit tests passed. The edition structure check and all 12 Java properties fragments passed. The local preview validated 126 pages, search coverage, 1,465 local links and 302 download links. This excludes live website validation, cloud provisioning and production certification.

### Local broker run

Four starts or reads failed with registration, transport or read errors as JVMs exited. The successful retry used the [capstone scenario](../capstone/brokers.py) with a temporary launch adapter. It verified the Kafka 4.1.2 archive checksum and compared all 109 reused JARs with the archive. JDK 21 and confluent-kafka 2.12.2 ran on loopback. The controller and brokers 10 and 11 shared a JVM. Broker 12 ran in a separate process to allow a hard stop and restart. Registration expected three brokers. Both JVMs used 128 MiB heaps. The runner reduced cleaner memory, thread counts and fetch buffers. The repository runner retains its original five-broker setup.

The direct read succeeded and the group join failed as expected without group Read. Stopping broker 12 exposed all twelve partitions to a further loss of A or B. Full ISR returned after restart. All 36,000 numbered values reconciled, including 12,000 written during the outage. The restarted group reached 3,000 on each partition. These are local logical zones. The exercise does not establish independent host resilience, a managed service ACL default or sustained throughput.
