# Edition 2 · Chapters 011–020

The beginner worksheets and the broker experiments use different fixtures. Match the starting state before interpreting an outcome. The results below cover the listed scenarios only.

## Reproduce the local checks

Use a trusted checkout. Run these commands at the repository root with Python 3.12 or 3.13, Bash, jq and a JDK 21 for the broker phase. Download the [pinned Kafka binary](../foundations/README.md) first for that phase.

```bash
python3 -I kafka/qa/workspace/check.py
python3 -I kafka/qa/foundations/run.py --archive kafka_2.13-4.1.2.tgz
```

Only the first command runs in the offline QA job for this batch. The second starts isolated loopback JVMs, runs the earlier exercises, expands a disposable topic, tests consumer groups, then adds broker 4 and tests two broker stops. It uses one controller and removes its temporary data after exit. The [offline output](offline.txt) and [broker output](brokers.txt) were captured on Linux with Python 3.12.16 and Kafka 4.1.2. The offline command and two fresh broker runs exited successfully. The port assignment for broker 4 was corrected after a development run collided with broker 1's secondary listener.

## Consumer groups and topic growth

| Chapter | Evidence | Boundary |
|---|---|---|
| 011 | Six partitions split 2/2/1/1 for four classic range readers, 2/2/2 for three and 1/1/1/1/1/1/0/0 for eight. The current group stayed at 1 while the replay group advanced to 3. | Stable assignments were checked with fresh membership sets. Live offset checks used explicit assignment. |
| 012 | The supplied tables give dashboard lag 34, warehouse lag 5 and surviving ISR counts 2/1/2 after removing broker 2. Hold the restart. The fresh topic routed o42 to partition 1 on broker 3. | The exercise's impaired ISR and business state were calculated from the tables. The new topic started healthy. |
| 019 | All six partitions had three in-sync copies after expansion. A fresh producer sent o42 to partition 4 at offset 0 while Created and Paid remained in partition 1 at offsets 0 and 1. The worksheet still recommends holding the business change. | This verifies key routing and retained history. It does not benchmark throughput, migrate consumer state or resolve hot-key skew. |

## Chapter 020 · Compare replica states

The worksheet covers all nine zone-by-partition counts and 168 combinations of ISR, minimum, leader presence and acknowledgments. The live comparison placed replicas as in the worksheet, beginning with **all** assigned replicas in sync. Brokers 2 and 1 stopped in sequence on one machine. This models member loss without simulating a physical zone outage.

| Partition | In-sync brokers after both stops | Result with minimum ISR 2 and acks=all |
|---|---|---|
| 0 | 3, 4 | Broker 3 took leadership and accepted the write. |
| 1 | 3 | Broker 3 rejected the write with NotEnoughReplicasException. |
| 2 | 3, 4 | Broker 4 accepted the write. In the worksheet, broker 3 is already outside P2's ISR, leaving only broker 4. That weaker starting state was tested offline. |

A separate disposable producer obtained a local acknowledgment at P1 offset 1. The consumer's exclusive end remained at 1 and its poll returned nothing. After both brokers rejoined, every partition returned to three in-sync copies. All nine acknowledged values were read in order within their respective partitions, including the locally acknowledged value. That outcome depends on the surviving leader retaining its data. It provides no guarantee of durability for a local acknowledgment.

## Chapters 013–018 · Kubernetes

The [initial run](https://github.com/sssamant21/data-platform-engineering-tutorials/actions/runs/52395146079) delivered the expected records on both builds. Its image snapshots still listed the client after asynchronous deletion. The helper now waits up to 90 seconds for deletion. A delivery pass followed by a cleanup error returns failure.

The [repeat workflow](https://github.com/sssamant21/data-platform-engineering-tutorials/blob/f1388901fc017d3397de1edff8933dd4c60028c4/.github/workflows/kafka-ed2-isolated.yml) runs on a separate QA branch with read-only repository permissions. It uses one disposable Ubuntu 24.04 runner, synthetic records and a new private kubeconfig per build. Do not run it on a shared cluster. Follow the [course rebuild instructions](../../edition-2/018-rebuild-the-lab-from-a-clean-environment.md) for manual review. Inventory files, credentials and node identities stay private.

| Chapter | Acceptance criterion |
|---|---|
| 013 | kind 0.32.0, kubectl 1.36.1, a single Ready node, private target verification and an Active lab namespace |
| 014 | Kubernetes 1.36.1 on Linux amd64, pinned Quay indexes matching the node architecture and runtime images checked separately |
| 015 | Strimzi 1.0.1 at the reviewed revision, server dry run, established v1 CRDs and operator rollout with current observed generation |
| 016 | Kafka 4.1.2, metadata 4.1-IV1, one dual-role node, one bound standard claim and a ready bootstrap endpoint targeting the current Pod |
| 017 | Fresh three-partition RF1 topic, end offsets 0/2/1, ordered o42 events and one o43 event, then verified client absence |
| 018 | Matching image selections and keyed records across fresh builds. Distinct node, system namespace, Kafka cluster, topic and claim identities. Inventory completion and verified cluster removal twice. |

Each cluster belonged exclusively to this job. Before removal the job checked the expected namespace set, a single lab PV and its Delete reclaim policy. This verifies a bounded rebuild in a job-owned environment. It does not replace manual ownership review on a workstation, prove backup restoration or certify Windows/WSL, other architectures, independent failure domains or security hardening.

### Verified result · December 28, 2026

[Run 52396192798](https://github.com/sssamant21/data-platform-engineering-tutorials/actions/runs/52396192798) passed both builds and both deletions. Independent API checks found neither client Pod after cleanup. The Kafka, operator and topic operator image IDs matched their expected digests. Node, system namespace, cluster, topic and claim identities all changed. The [sanitized evidence](rebuild.txt) includes the original delivery sequences and the archive digest.

To recheck the original, download the unchanged `rebuild` ZIP from that run while it is retained, compare its SHA-256 with the recorded digest and run the following from the repository root.

```bash
python3 -I kafka/qa/workspace/verify_rebuild.py rebuild.zip
```

The verifier rejected the earlier asynchronous cleanup snapshot and 11 altered copies of the passing artifact, including repeated identities, incorrect images, a stale client, reversed same-key order, an extra record and incomplete cleanup evidence.
