# Regional recovery, Azure and Google Cloud follow-up · December 29, 2026

[Ledger](../../edition-2/source-review.csv) · [Selected observations](cloud-followup-live.txt) · [Previous review](cloud.md)

The review added 35 points to the 96 existing ones. Three previously shared search phrases now identify distinct passages. All 131 locators matched the cited sources after normalizing text and markup. This covers 65 chapter and reference pairs across 47 destinations. The edition ledger contains 1,228 selected points. A matching reference cannot certify a deployment.

## Findings

| Chapter | Review and test scope |
| --- | --- |
| 101 | Require a verified mapping after a topic recreation. Checked each of 12 partitions at exposure and recovery boundaries, including one microsecond over the limit. Missing, false or numeric mapping evidence blocks acceptance. |
| 102 | Propagated the mapping decision into the combined AWS review. The 13-minute recovery meets the exercise's RTO while 75 seconds of exposure exceeds its RPO by 15 seconds. The gap is not a count of lost events. |
| 103 | Added an existing Standard event hub to the platform screen. Checked 1,024 requested and existing partition-count pairs. Only the 32 matching pairs passed the partition check. A separate new-hub test covers 108 combinations. |
| 104 | Checked 32,768 zone-set combinations and nine attachment and client-path cases. No live Azure disk was moved. The [earlier placement log](https://github.com/sssamant21/data-platform-engineering-tutorials/actions/runs/52428299515/job/162181182444) confirmed incompatible placement was blocked and the same local PV and cursor recovered on worker B. |
| 105 | Exercised three identity policies with individual permissions removed and an extra grant. Both local SCRAM credential generations allowed reading and explicitly denied publishing. Two Java fixture logins cleared their tokens on logout. No Entra token was requested. |
| 106 | Added idle reconnect to the migration decision. Only one of 1,024 combinations of five operation statuses passed with matching effects. Of 720 event permutations, 20 preserved per-key order. The Java clients parsed both idle settings. No Event Hubs endpoint was contacted. |
| 107 | A successful HTTP response can contain a metric-level error. The synthetic adapter rejects 20 additional query and unit mismatches. Checked 721 fictional schedules and distinguished the four-unit measured floor from the six-unit requested floor. |
| 108 | Checked 1,536 fallback histories and 18 conflicting key or state cases. The source and sink can have different valid prefixes. Two concurrent Kafka readers each verified IDs 0 through 1,999 while new writes overlapped replay. |
| 109 | Added a whole-unit per-broker CPU and memory screen. Compared 1,830 target combinations with exact fractions and checked retained broker counts. A change from 45 vCPUs and 180 GiB to 54 vCPUs and 216 GiB reduces both averages by exactly 10% for a three-to-four broker change. It clears only this guard. |
| 110 | Reject incomplete inventories of one or two existing managed brokers. The local TCP matrix mapped a blocked route to four partitions. The harness now waits for all twelve partitions, exact in-sync membership and valid leaders. It evaluates the same metadata observation that satisfied the wait. |

## Scope and reproduction

Use the [cloud runner instructions](../cloud/README.md) and the [supplementary Java and Python checks](cloud.md). Tests used disposable loopback clusters, synthetic identities, fictional prices and local storage. The hosted placement evidence was rechecked from the earlier job log. Production RPO and RTO, MSK Replicator and failback, AKS and GKE volume mobility, Entra federation and renewal, Event Hubs compatibility and retention, provider telemetry, managed resizing, real zones and Private Service Connect remain unverified.

## Runtime boundaries

The local preview checked 126 pages including all 120 chapters, 1,465 local links and 302 downloads. All 18 chapter tests and the separate 38-test regression suite passed.

The first Kafka run exposed a race after topic creation. A new metadata check fixed the premature lookup. On a three-broker target, stopping broker 11 left IDs 10 and 12 in sync. Restoring all replicas cleared the AWS placement hold. The Google scenario retained an unknown result because sink evidence was intentionally withheld. Three independent groups each read all twelve outage writes. The controlled connection refusal affected partitions 1, 4, 7 and 10 only for logical client A.

The combined run then timed out starting Connect. Some subsequent attempts lost the local source process. The runner now supports separate migration and replication phases. The access rehearsal used three brokers with a separate controller, a 132 MiB maximum JVM heap, a 4 MiB cleaner deduplication buffer, two network threads and three I/O threads. These are host-specific lab settings.

For the reduced migration and replication rehearsal, the temporary adapter used one combined node per cluster, set the target and internal replication factors to one, and skipped the separately tested three-broker fault. It kept all twelve migration partitions and the original event and offset assertions. This configuration tests correctness of a bounded trace only.

The reduced migration verified six events and detected a duplicate. A conflicting B4 rolled back a preceding B5 insert in the same SQLite transaction. The valid recovery restored two missing source events and one effect. Retrying wrote zero additional effects.

**Open result for Chapter 101.** The reduced worker also timed out after migration. Separate replication attempts ended before REST readiness, with worker exit statuses −9 and 2. The cause was not established. No fresh translation, source stop or target resume is claimed. The [previous observations](cloud-live.txt) are historical evidence for translation from 104 to 44 and a subsequent commit of 46. Repeat the replication phase on an isolated host before using this as current runtime evidence.
