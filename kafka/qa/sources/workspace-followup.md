# Chapters 011–020 · Follow-up review

The [ledger](../../edition-2/source-review.csv) adds 31 points to the previous 75. The resulting 106 checks cover 71 chapter and URL pairs across 57 destinations. Compared prose and code locators with whitespace and case normalized. For the installation directory, checked the named file at the pinned commit. For the two image indexes, compared captured Buildx digests with the pins. This does not establish that registry tags are unchanged today.

| Chapter | Checks and limits |
|---|---|
| 011 | Checked classic range ordering and remainder distribution across 1,500 inputs. Live groups of four, three and eight readers split six partitions as expected. Two of eight were idle. Replay committed 3 while the original group stayed at 1. These were separate stable groups. |
| 012 | The key routed to partition 1 on broker 3. Recomputed the synthetic gaps of 34 and 5. Removing broker 2 leaves 2/1/2 in-sync copies. Hold the restart because partition 1 would drop below two. |
| 013 | Checked the kind node digest, namespace scope, authorization exit code, Ready wait, storage class and resource requests. Authorization alone cannot predict provisioning. |
| 014 | Checked the 1.0.1 matrix, Kafka 4.1.2 mapping, 4.1-IV1 metadata, v1 APIs and index digests. Archived runtime evidence covers Linux amd64. |
| 015 | Checked binding subjects and role references, operator service account, namespace, image mapping, dry run and rollout timeout. Deployment readiness alone cannot establish Kafka readiness. |
| 016 | Validated both YAML documents using the pinned v1 schemas. Traced observed generation, node IDs, bound claim and bootstrap endpoint matching by Pod UID. This dual-role lab has one broker. |
| 017 | Validated the generated KafkaTopic. The helper previously printed the broker description without comparing it with the requested state. It now checks identity, partition set, replication factor, minimum ISR and each leader, replica and ISR before sending. The check is specific to the pinned CLI and is a snapshot. |
| 018 | Verified distinct node, system namespace, cluster, topic and claim identities across the archived builds. Both cleanup checks passed. Tested eight simulated identity and cleanup cases separately. |
| 019 | Verified 10,000 ceiling calculations and three sizing scenarios. Increasing partitions from three to six moved new o42 events to partition 4 while the old records remained on partition 1. Throughput budgets are illustrative. |
| 020 | Checked nine zone counts and 168 snapshots. After stopping brokers 1 and 2, P0 and P2 accepted writes while P1 rejected all-acks. A local P1 acknowledgement preceded visibility. After recovery all nine receipts reconciled. The live fixture started with full ISR, unlike the worksheet. |

## Reproduction and evidence

- Run the [workspace checks](../workspace/README.md). The [offline output](workspace-followup-offline.txt) includes 15 pre-send cases using the actual jq and awk logic. Two good descriptions pass. Thirteen invalid cases cover stale or incomplete status, unexpected identity, partition layout, configuration and replica state.
- The [broker excerpt](workspace-followup-live.txt) is from the local Kafka 4.1.2 run for this follow-up series. The broker harness was unchanged from the published merge. It exercises loopback brokers independently of Kubernetes.
- For schema checks, use the Kafka, KafkaNodePool and KafkaTopic CRDs at Strimzi commit 833dbbd4fc745678f11ad96ed66571704cd73cd0. Load kraft-lab.yaml and the topic heredoc in events.sh with a sample topic name. Validate each against the matching served storage v1 openAPIV3Schema using jsonschema Draft4Validator. Admission and reconciliation require a cluster.
- Rechecked [run 52396192798](https://github.com/sssamant21/data-platform-engineering-tutorials/actions/runs/52396192798) with verify_rebuild.py and artifact 18092807606 (SHA-256 dad2cd1c74ec2cec87aaf9ce4cfafb994b732a26cffcf3b7b96e0d7a14b7eeb0). Replayed the new description check against both captured CLI outputs with their separately recorded topic IDs. A fresh kind build with the revised helper, ARM64 and native Windows remain untested in this pass.
