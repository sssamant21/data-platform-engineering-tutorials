# Regional recovery and cloud deployments · Chapters 101–110 · December 29, 2026

The [review ledger](../../edition-2/source-review.csv) maps 96 teaching points to all 65 chapter and reference pairs in this batch. The 47 distinct destinations cover AWS, Microsoft, Google Cloud, Strimzi, Kubernetes and Apache Kafka. Locators were checked against the cited texts. Coverage counts reviewed references. Service eligibility, region, quota, version and preview status still need confirmation at deployment time.

| Chapter | Finding and evidence boundary |
| --- | --- |
| 101 | Tested the RPO and RTO boundaries for each of twelve partitions. A local MirrorMaker 2 run translated 104 to 44. The stopped-source rehearsal resumed from 44 and committed 46. This used prefixed topics and cannot establish MSK Replicator behavior or regional recovery times. |
| 102 | Checked 32 combinations of replica, network, storage, replay and recovery evidence. Measured ISR loss blocked the review. Prices and recovery objectives are scenario inputs. |
| 103 | Tested 108 combinations of partition count, retention, broker control, staffing and compatibility. The 32-partition and seven-day Standard limits screen a new event hub. They cannot demonstrate capacity or client support. |
| 104 | Checked 32,768 placement and reachability combinations. The [hosted placement job](https://github.com/sssamant21/data-platform-engineering-tutorials/actions/runs/52428299515) blocked incompatible placement and recovered the same PV and cursor on worker B. It used local storage. Check the bound disk on AKS, including the premium v2 exception. |
| 105 | A confirmed prohibited success now blocks rollout even with a simultaneous identity mismatch. TLS/SCRAM tests covered two credential generations and one rotation. The Java test used two fixture tokens. Neither test performed Entra federation or automatic refresh. |
| 106 | Checked all 720 permutations of six events. Twenty preserved per-key order. Twelve partitions and two active keys were exercised on local Kafka. Both Java clients parsed the two 180,000 ms settings. The idle reconnect exercise and Azure management API still require an Event Hubs namespace. |
| 107 | Preserved exact whole-valued doubles and rejected ambiguous, nonfinite, fractional and malformed telemetry. Compared 721 hourly schedules. A calculated floor of 41 TUs remains visible as demand but cannot be priced as an available Standard configuration. All figures are synthetic. |
| 108 | Checked 1,536 export and partial-history combinations. The local fallback restored two missing source events and one missing effect. Repeating the SQLite operation added no effects. The test assumes single-writer control. |
| 109 | Tested 324 combinations of platform, incident type and four tri-state observations. For the Google managed example, 45 to 48 vCPUs drops the per-broker average by 20%, exceeding the default 10% constraint. No managed cluster was resized. |
| 110 | Tested 512 binary path matrices and checked DNS, TCP and TLS classifications. A closed loopback port affected four mapped partitions. Added endpoint budgeting for both fresh clusters and retained brokers. No real PSC, GKE network policy or zone failure was exercised. |

## Reproduction

Follow the [cloud lab instructions](../cloud/README.md) on an isolated host. See [sanitized results](cloud-live.txt). After verifying and extracting Kafka 4.1.2, set KAFKA_HOME to the extraction directory. From the repository root run the following additional checks with JDK 21 and Python 3.12.

```bash
java -cp "$KAFKA_HOME/libs/*" kafka/qa/sources/IdleCheck.java kafka/edition-2/106-*.md
python3 -B kafka/edition-2/check-cloud-recovery.py
python3 kafka/qa/cloud/metrics.py
python3 kafka/qa/sources/source_coverage.py
python3 kafka/edition-2/check-edition.py
```

The cluster runs started before the offline worksheet edits. The changed checks ran separately against regression fixtures. The hosted Kubernetes result was rechecked from job logs. No new cloud infrastructure was created.
