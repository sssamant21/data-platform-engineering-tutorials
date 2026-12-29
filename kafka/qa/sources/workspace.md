# Chapters 011–020 · December 29, 2026

Reviewed 60 numbered sections, the six Bash helpers and the KRaft manifest. The [ledger](../../edition-2/source-review.csv) maps 72 points to 57 distinct destinations across 71 chapter and reference pairs. The two Quay entries identify image indexes. Their digests were checked against the captured Buildx output, not inferred from the registry's HTML.

| Chapter | Check and result | Operational boundary |
|---|---|---|
| 011 | The classic range exercise passed 1,500 combinations. Six partitions gave four readers 2/2/1/1 and left two of eight idle. Live replay advanced to 3 while the original commit stayed at 1. | Use earliest explicitly for the fresh full replay. Membership tests used separate stable groups. |
| 012 | The hash routes to partition 1 on broker 3. Dashboard and warehouse gaps total 34 and 5. Removing broker 2 leaves ISR sizes 2/1/2. | Hold maintenance. The impaired snapshot is synthetic and cannot prove delivery. |
| 013 | The kind 0.32.0 source matches the helper’s Kubernetes 1.36.1 node digest. Checked namespace scope, authorization, waits, storage and request arithmetic. | A successful permission check cannot guarantee scheduling or admission. |
| 014 | The 1.0.1 matrix includes Kubernetes 1.36 and Kafka 4.1.2. The example uses 4.2.0 and 4.2-IV1. The course selects 4.1.2 and 4.1-IV1. | The Java 21 build default and a listed architecture are not runtime evidence for every image. |
| 015 | Reviewed both role binding types, the watched namespace, deployment pins, preview and rollout. | A healthy Deployment alone cannot demonstrate reconciliation. |
| 016 | The v1 Kafka and KafkaNodePool manifests passed the pinned Strimzi schemas. Checked the single shared metadata volume, internal listener and RF1 settings. | Single-node plaintext exercise only. Match the endpoint to the current Pod and inspect its running image. |
| 017 | The rendered KafkaTopic passed the v1 schema. Both archived runs delivered o42 in order and o43 separately. The expected exclusive ends are 0/2/1. | The exercise checks a fresh topic. It cannot demonstrate fault tolerance. |
| 018 | Checked the original two builds and added eight offline cases for the new Bash identity checks. | The new commands use a simulated API in these tests. A human must still account for every workload and mount before deleting a lab. |
| 019 | The balanced floor is six partitions at 8,400 events/s. Five workers in a fixed 2/1/1/1/1 split finish at most 7,100/s. Existing o42 stayed on P1 and new o42 reached P4. | Confirm each new position before sending. Synthetic budgets are not a benchmark. |
| 020 | Stopping brokers 1 and 2 in the healthy fixture allowed P0 and P2 writes. P1 rejected all-ISR writes. A local P1 acknowledgement did not immediately advance the read boundary. All nine acknowledged values reconciled after recovery. | In the worksheet P2 starts degraded and falls below minimum too. Stopping local processes does not recreate a physical zone failure. |

## Evidence

- [Fresh broker run](workspace-live.txt) used Linux, OpenJDK 21 and the SHA-512 checked Kafka 4.1.2 distribution. [Offline checks](workspace-offline.txt) include the exact Chapter 018 functions with Bash, jq and a mock Kubernetes client. See the [reproduction commands](../workspace/README.md).
- [Archived GitHub run](https://github.com/sssamant21/data-platform-engineering-tutorials/actions/runs/52396192798) used Linux amd64. Downloaded artifact 18092807606, verified its SHA-256 against GitHub and reran verify_rebuild.py. Output matched [the saved results](../workspace/rebuild.txt) byte for byte. The six helpers and kraft-lab.yaml match commit f1388901fc017d3397de1edff8933dd4c60028c4. Docker was unavailable locally. No new kind cluster was created.
- For the offline schema check, selected the served and stored v1 openAPIV3Schema from the three CRDs at Strimzi commit 833dbbd4fc745678f11ad96ed66571704cd73cd0. Checked both YAML documents and the topic template with a sample name using jsonschema Draft4Validator. This omits Kubernetes admission, CEL rules and live reconciliation.
