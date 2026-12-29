# Kafka Edition 2 reference review · December 29, 2026

The [review ledger](../../edition-2/source-review.csv) pairs a specific teaching point with a cited source and search text. This pass started at `1f98380`. It covers 1263 points in 120 chapters using 313 distinct destinations. All 647 distinct chapter and URL pairs have a mapped point. The 649 link occurrences include repeated links. A mapped pair can still have other claims to check.

See the [detailed foundations review](foundations.md) for Chapters 001–010 and the [workspace review](workspace.md) for Chapters 011–020. The [storage and delivery review](storage.md) covers Chapters 021–030. See the [quorum and placement review](quorum.md) for Chapters 031–040 and the [scaling, security and performance review](delivery.md) for Chapters 041–050. The [capacity and observability review](observability.md) covers Chapters 051–060. See the [administration and incident review](administration.md) for Chapters 061–070. The [recovery and Connect review](recovery.md) covers Chapters 071–080. See the [CDC, contracts and Streams review](streams.md) for Chapters 081–090. The [automation and AWS review](automation.md) covers Chapters 091–100. The [regional recovery and cloud review](cloud.md) covers Chapters 101–110. See the [managed Kafka and capstone review](capstone.md) for Chapters 111–120.

The [publication review](../PUBLICATION.md) covers the 33 additions in PR #64. The [foundations follow-up](foundation-followup.md) adds 36 more checks across Chapters 001–010. The [workspace follow-up](workspace-followup.md) adds 31 checks across Chapters 011–020. The [storage and delivery follow-up](storage-followup.md) adds 32 checks across Chapters 021–030. The [quorum and placement follow-up](quorum-followup.md) adds 34 checks across Chapters 031–040. The [scaling, security and performance follow-up](delivery-followup.md) adds 32 checks across Chapters 041–050. The [observability follow-up](observability-followup.md) adds 31 checks across Chapters 051–060. The [administration follow-up](administration-followup.md) adds 33 checks across Chapters 061–070. The [recovery and Connect follow-up](recovery-followup.md) adds 35 checks across Chapters 071–080. The [CDC and Streams follow-up](streams-followup.md) adds 34 checks across Chapters 081–090. The [automation and AWS follow-up](automation-followup.md) adds 35 checks across Chapters 091–100. The [regional recovery and cloud follow-up](cloud-followup.md) adds 35 checks across Chapters 101–110. The [capstone follow-up](capstone-followup.md) adds 35 checks across Chapters 111–120. Counts in the individual batch notes refer to the review at that revision.

## Evidence and limits

- Compared the locators with documentation and pinned source text, normalizing whitespace. Used the [hosted retrieval run](https://github.com/sssamant21/data-platform-engineering-tutorials/actions/runs/52440499826) for sources unavailable locally. A matching phrase is a way to find the passage. Read its scope, version and surrounding conditions before relying on it.
- Chapter 082 uses Kafka 4.1.2 RetryWithToleranceOperator.backoff and WorkerSinkTask redelivery. The strict greater-than comparison matters. A calculated wait equal to the maximum stays unchanged, subject to the deadline.
- Chapter 095 applies Kubernetes dry-run authorization and webhook side-effect rules. Chapter 111 separates classic group discovery from JoinGroup. Chapter 113 matches the Kafka broker CPU gauge with its delta and separates vCPU quota from compute billing. In the Google metric catalog search for the broker description because the same suffix also occurs under Flink.
- These checks do not establish every statement in the chapters or certify live operations. In particular, a cloud service tier, regional quota or provider preview feature must be checked again for the intended deployment.

## Reproduce the inventory and configuration checks

Run from the repository root with JDK 21, the Apache Kafka 2.13 binary distribution for 4.1.2 and the Maven Central artifact `software.amazon.msk:aws-msk-iam-auth:2.3.2:all`. Set KAFKA_HOME to the extracted directory and IAM_JAR to the all-in-one JAR. The JAR used here had SHA-256 `746f7a331eb02fd92fcad43935a97ce3d219e5f8a97a643012b2bb14c9020011`.

```bash
python3 kafka/edition-2/check-edition.py
python3 kafka/qa/sources/source_coverage.py
java -cp "$KAFKA_HOME/libs/*:$IAM_JAR" kafka/qa/sources/PropertiesCheck.java kafka/edition-2
```

The inventory compares the two CSV files offline. It does not fetch documents. The Java check parsed all 12 properties fragments in nine chapters. It rejects duplicate or unknown keys and applies Kafka configuration types and validators. It supplies missing bootstrap, serialization, converter and identification settings for parsing only. Shared client settings use a producer or consumer schema as indicated in the code. It does not instantiate a connector, validate JAAS credentials, contact a cluster or prove that a fragment is a complete deployment configuration.
