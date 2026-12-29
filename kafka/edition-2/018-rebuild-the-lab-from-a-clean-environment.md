# Chapter 018 — Rebuild the lab from a clean environment

[Previous · 017](017-create-a-topic-and-exchange-keyed-events.md) · [Master contents](MASTER-TOC.md#part-03) · Part 03 assessment

**90 minutes plus image downloads** · Guided practice · Linux or WSL 2 · [Read-only inventory helper](inventory.sh)

A teammate asks whether yesterday’s successful Kafka demonstration depended on a leftover topic, volume or configuration. How would you prove that the same instructions work on a fresh cluster?

**Your assignment** is to capture a baseline, inventory the disposable environment, rebuild from the same course revision and compare two independent message exchanges. Keep a short record of each decision, including any reason you stop.

This exercise can permanently erase the entire local kind cluster. Use only a dedicated `kafka-ed2` lab containing synthetic data. If you cannot establish ownership of every workload and storage dependency, stop before deletion. The paper assessment in Section 5 remains available.

## 1. Define a clean rebuild · 10 minutes

A clean rebuild starts with a new kind node and fresh Kubernetes and Kafka state. It can reuse downloaded images. It does not require deleting the Docker image cache, changing your normal kubeconfig or resetting Docker Desktop.

| Compare | Expected relationship between runs |
|---|---|
| Course files, release versions and image digests | Identical |
| Cluster name, namespace, Kafka resource name and bootstrap Service | Same names by design |
| Docker node ID, kube-system namespace UID and Kafka cluster ID | Different for a fresh lab |
| Generated topic name and topic ID | Record the exact name and require a distinct Kafka topic ID. Names alone can repeat. |
| Bound Kafka claim UID | Different for each build |
| Keys, values and per-partition offsets | Same for these fresh topics |
| Order of records from different partitions | May differ |

A **UID** is the identifier Kubernetes assigns to one instance of an object. Reusing a namespace name does not reuse its identity. The kube-system UID is a useful comparison point. It is separate from the Kafka cluster ID.

Start in the Edition 2 directory from a clean checkout of the review branch. Keep the same checkout for both runs. Record the commit and any local modifications. Put evidence outside both the repository and `$HOME/.kafka-ed2`, because the workspace helper removes its private state during cleanup.

```bash
git rev-parse HEAD
git status --short
umask 077
evidence=$(mktemp -d "$HOME/kafka-evidence.XXXXXXXX")
printf 'Private evidence directory: %s\n' "$evidence"
set -o pipefail
```

Use one Bash session for this exercise. Run each command separately and stop on any error. With `pipefail`, a failing command before `tee` still makes the pipeline fail. Review output locally before sharing. Never include kubeconfig contents, tokens or secret values in a report.

## 2. Establish Run A and inventory the lab · 20 minutes

Start from a functioning Chapter 017 environment. If the original lab is gone, follow Chapters 013–017 first. The commands below repeat the message test on a new topic so the comparison uses the same script twice.

```bash
bash release-check.sh | tee "$evidence/A-images.txt"
bash kraft.sh verify
bash events.sh run kafka-ed2 | tee "$evidence/A-events.txt"
lab=(kubectl --kubeconfig "$HOME/.kafka-ed2/kubeconfig" --context kind-kafka-ed2 -n kafka-lab)
capture_run() (
  set -euo pipefail
  run=$1
  topic=$(sed -n 's/^Topic: //p' "$evidence/$run-events.txt")
  [[ $topic =~ ^ch017-[0-9]+-[0-9]+$ ]] || exit 1
  grep -Fxq "Client Pod removed: $topic-cli" "$evidence/$run-events.txt" || exit 1
  grep -Fxq "PASS: $topic delivered three keyed records across two partitions" "$evidence/$run-events.txt" || exit 1
  remaining=$("${lab[@]}" get pod "$topic-cli" --ignore-not-found -o name) || exit 1
  [[ -z $remaining ]] || exit 1
  "${lab[@]}" get kafkas.kafka.strimzi.io sre-kafka -o json |
    jq -er '.status.clusterId | strings | select(length > 0)' > "$evidence/$run-cluster.txt" || exit 1
  "${lab[@]}" get kafkatopics.kafka.strimzi.io "$topic" -o json |
    jq -er '.status.topicId | strings | select(length > 0)' > "$evidence/$run-topic.txt" || exit 1
  "${lab[@]}" get pvc -o json |
    jq -er '.items | select(length == 1 and .[0].status.phase == "Bound")
      | .[0].metadata.uid | strings | select(length > 0)' > "$evidence/$run-claim.txt" || exit 1
)
capture_run A
```

Record the nonempty `.status.topicId` for the exact topic printed by the successful run. A missing ID leaves the comparison incomplete. Confirm three records, the delivery PASS, the client removal message and a zero exit status. Check that the named client Pod is absent before continuing. If it remains, inspect its state and stop.

### Inventory the entire target

The workspace helper deletes a cluster, so looking only at `kafka-lab` would miss other namespaces and cluster-wide objects. Read [inventory.sh](inventory.sh) before running it.

```bash
bash inventory.sh > "$evidence/A-inventory.txt"
tail -n 1 "$evidence/A-inventory.txt"
less "$evidence/A-inventory.txt"
```

Press `q` to leave `less`. Require a successful exit from the inventory command and the final line `Inventory complete. Review ownership and storage before any cleanup.` An error can leave a partial file. A partial file cannot support the cleanup decision.

The helper checks the Chapter 013 identity, discovers listable Kubernetes resource types, queries namespaced types across all namespaces and lists cluster-wide types. It records object names and UIDs, Docker mount information and persistent volume claim associations. Its output excludes Secret payloads. Keep it private because object names can still reveal sensitive information.

| Review area | What to account for |
|---|---|
| Node and namespaces | The original single local node, Kubernetes system namespaces, local storage provisioner and course namespace |
| Strimzi | Cluster Operator, role bindings, CRDs, Kafka, node pool, Topic Operator and retained KafkaTopic objects |
| Workloads and networking | Pods, Deployments, Services, EndpointSlices and any unrelated jobs or applications |
| Storage | Claims, persistent volumes, reclaim policies, Docker mounts and any externally managed data |

The queries run sequentially. This inventory is not an atomic snapshot. Check for changes before making the deletion decision. It cannot establish ownership or reveal every external dependency. Inspect any unexpected mount or workload with its owner. A Kafka volume configured with `deleteClaim: false` can still lose its contents when the enclosing kind node is destroyed.

## 3. Remove only the reviewed lab · 10 minutes

Write **hold** or **proceed** before running a deletion command. Proceed only when the inventory is complete, all data is disposable, no other user depends on the lab and the Docker engine has not changed. If anything changed during review, take another inventory.

```bash
docker context show
KIND_EXPERIMENTAL_PROVIDER=docker kind get clusters
bash workspace.sh check
```

**Destructive step.** The following command deletes the entire named kind cluster, including all its namespaces. Skip it if the decision is hold.

```bash
bash workspace.sh delete kafka-ed2
```

Check the result independently.

```bash
KIND_EXPERIMENTAL_PROVIDER=docker kind get clusters
docker ps -a --filter 'name=^/kafka-ed2-control-plane$' --format '{{.Names}}'
test ! -e "$HOME/.kafka-ed2" && echo "Course state directory removed"
```

The cluster name must be absent, the exact node lookup must return no container and the state directory must be gone. If any check fails, stop and preserve the evidence. Avoid deleting unrelated volumes, removing identity checks or using system-wide pruning.

## 4. Build Run B and compare · 25 minutes

Follow the same order as the first build. Read the linked lesson before each stage. Run one line at a time. Do not continue after a failure.

**[Workspace](013-build-a-disposable-kubernetes-workspace.md) and [release selection](014-select-compatible-releases.md)**

```bash
bash workspace.sh create
bash workspace.sh check
bash release-check.sh | tee "$evidence/B-images.txt"
diff -u "$evidence/A-images.txt" "$evidence/B-images.txt"
```

Expect no differences in the release checker output. Review available resources, storage and system Pods before proceeding.

**[Operator](015-install-the-strimzi-cluster-operator.md) and [KRaft cluster](016-bootstrap-a-kraft-cluster.md)**

```bash
bash operator.sh plan
bash operator.sh install kafka-ed2
bash operator.sh verify
bash kraft.sh plan
bash kraft.sh create kafka-ed2
bash kraft.sh verify
```

Review each plan before running the corresponding create or install step. Check the current generation, operator logs, bound claim and bootstrap endpoint. The Bash array still references the same file path, now populated with the new cluster’s credentials.

**[Keyed delivery](017-create-a-topic-and-exchange-keyed-events.md) and second inventory**

```bash
bash events.sh plan
bash events.sh run kafka-ed2 | tee "$evidence/B-events.txt"
compare_runs() (
  set -euo pipefail
  for field in cluster topic claim; do
    a=$(<"$evidence/A-$field.txt")
    b=$(<"$evidence/B-$field.txt")
    if [[ -z $a || -z $b || $a == "$b" ]]; then
      echo "HOLD: missing or repeated $field identity" >&2
      exit 1
    fi
  done
)
capture_run B && compare_runs
bash inventory.sh > "$evidence/B-inventory.txt"
head -n 3 "$evidence/"{A,B}-inventory.txt
cat "$evidence/"{A,B}-cluster.txt
```

Stop on any failed command or HOLD. The capture expects one bound claim in this dedicated namespace. Match its UID to the Kafka Pod’s claim in each inventory. Require the same delivery and cleanup checks as in Run A. For the inventory, require a successful exit and the same completion message. Inspect the second inventory fully. Compare the node IDs and both kinds of cluster identity from Section 1. Record the new topic ID. The deliberately reused names alone cannot prove a fresh build.

Use this comparison after **both** runs have passed Chapter 017’s order checks.

```bash
for run in A B; do
  grep '^Partition:' "$evidence/$run-events.txt" | LC_ALL=C sort > "$evidence/$run-records.txt"
  wc -l "$evidence/$run-records.txt"
done
diff -u "$evidence/A-records.txt" "$evidence/B-records.txt"
```

Require three lines per file and no differences. Sorting removes harmless interleaving differences between partitions. It can also hide reversed delivery within a partition. That is why both original PASS lines and the unsorted evidence matter.

## 5. Make the acceptance decision · 15 minutes

Complete this worksheet before opening the solution.

| Observation | Run A | Run B | Decision |
|---|---|---|---|
| Release checker and source revision | | | |
| Node ID, system namespace UID and Kafka cluster ID | | | |
| Kafka readiness and bound storage | | | |
| Generated topic name and ID | | | |
| Three keyed records and original delivery order | | | |
| Inventory reviewed and remaining resources accounted for | | | |

**Paper exercise.** Both runs have different cluster identities and the same release checks. Run A delivers e1-created, e3-created, e2-paid. Run B delivers e3-created, e1-created, e2-paid. In both runs e1 and e2 are on partition 1 at offsets 0 and 1. Event e3 is on partition 2 at offset 0. What is your decision? What changes if the second inventory contains an unexplained database volume?

<details>
<summary>Worked decision and failure cases</summary>

The record comparison passes. Partition 1 preserved Created before Paid and partition 2 could be read first. Confirm the topic identities, readiness and remaining evidence before accepting the live rebuild.

An unexplained volume puts cleanup on hold. Identify its owner, storage location and retention requirement. A successful message test does not authorize data deletion.

| Finding | Response |
|---|---|
| Same Kafka cluster ID on both runs | Investigate whether the old lab, storage or evidence was reused. Do not claim a fresh build. |
| One release digest changed | Stop before installation and repeat the version review. |
| Same sorted records but one run failed the order check | Reject the comparison and inspect the original sequence. |
| Operator installation stopped partway | Inventory existing resources. Follow Chapter 015 recovery before another install attempt. |
| Inventory failed for one API | Treat the inventory as incomplete. Investigate discovery, authorization or API availability. |

</details>

**Final disposition.** Record whether you are keeping Run B for the next exercise or removing it. For removal, repeat Section 3 only after reviewing a current Run B inventory and confirming ownership again. Keep sanitized evidence separately. A clean rebuild demonstrates repeatable provisioning. Restoring historical records after a disaster requires a separate recovery exercise.

## 6. Score the assessment · 10 minutes

Award one point per criterion.

| Area | First point | Second point |
|---|---|---|
| Explanation | Distinguishes reused names from new identities | Explains why a retained claim is insufficient protection |
| Execution | Follows the dependency order and reviews plans | Verifies readiness and both smoke tests |
| Evidence | Compares source, digests and cluster identities | Preserves raw ordering and compares all three records |
| Failure handling | Stops for incomplete inventories or unknown owners | Explains recovery after a partial install |
| Communication | Documents the decision and remaining risk | Records final resource disposition and evidence location |

A practical pass requires at least **8/10**, two evidenced runs and no unresolved unsafe action. Learners without a cluster can submit the paper decision and mark practical execution pending. A justified safety stop earns credit for judgment.

## Primary references

- [kind · Cluster lifecycle and deletion](https://kind.sigs.k8s.io/docs/user/quick-start/)
- [Kubernetes · Discovering resource types](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_api-resources/)
- [Kubernetes · Names and UIDs](https://kubernetes.io/docs/concepts/overview/working-with-objects/names/)
- [Kubernetes · Volume lifecycle and reclaim policies](https://kubernetes.io/docs/concepts/storage/persistent-volumes/)
- [Apache Kafka · Partition ordering](https://kafka.apache.org/41/getting-started/introduction/)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 019, Topic design and partition growth](019-topic-design-and-partition-growth.md)
