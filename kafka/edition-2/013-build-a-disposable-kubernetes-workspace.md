# Chapter 013 — Build a disposable Kubernetes workspace

[Previous · 012](012-read-a-kafka-metadata-snapshot.md) · [Master contents](MASTER-TOC.md#part-03) · Part 03 · Installation and first deployment

**60 minutes after tool installation** · Guided practice · Linux or Windows 11 with WSL 2 and Docker Desktop · [Companion script](workspace.sh)

You are about to create your first local Kubernetes cluster. Before installing Kafka, answer three questions. Which cluster will receive your commands? Can you create the resources you need? Is there room to run them?

By the end of this lab, you should have a single local node, a namespace named `kafka-lab`, a private connection file and a short readiness report. Kafka and Strimzi installation come later. This lab creates local containers and uses disk space. Use a personal development machine with synthetic data.

## 1. Understand the tools · 10 minutes

A **shell** runs commands you type. This course uses Bash. On Windows, open an Ubuntu terminal under WSL 2 for the commands below. Use Linux versions of kind and kubectl inside that terminal.

| Tool or object | What it does in this lab |
|---|---|
| Docker | Runs a Linux container that acts as a Kubernetes node. |
| kind | Creates and removes the local Kubernetes cluster using containers. |
| Kubernetes | Schedules workloads and tracks their desired state. |
| kubectl | Sends requests to the Kubernetes API server. |
| kubeconfig | Stores connection details and credentials. Treat this file as private. |
| Context | Selects a cluster and identity, with an optional default namespace. |
| Namespace | Groups namespaced resources inside a cluster. Some resources, such as nodes, belong to the whole cluster. |
| Pod | The unit Kubernetes schedules to run one or more containers. |

```mermaid
flowchart TD
    A["Bash terminal"] --> B["kind"]
    B --> C["Local Docker engine"]
    C --> D["kafka-ed2-control-plane container"]
    D --> E["Kubernetes API server"]
    A --> F["kubectl with private kubeconfig"]
    F --> E
    E --> G["Namespace kafka-lab"]
```

This one node hosts the Kubernetes control plane and lab workloads. A **Kubernetes control plane** manages Kubernetes resources. A **Kafka controller** manages Kafka metadata. They have separate responsibilities. Losing this laptop stops the entire lab.

## 2. Prepare the workstation · 10 minutes

Use these pinned versions for this edition’s first local exercise. They are a reproducibility baseline. Review release and security updates before using any software outside the lab.

| Component | Lab choice |
|---|---|
| kind | v0.32.0 |
| kubectl | v1.36.1 |
| Kubernetes | v1.36.1 |
| Node image | `kindest/node:v1.36.1@sha256:3489c7674813ba5d8b1a9977baea8a6e553784dab7b84759d1014dbd78f7ebd5` |

The image digest comes from the [kind v0.32.0 source](https://github.com/kubernetes-sigs/kind/blob/v0.32.0/pkg/apis/config/defaults/image.go). The [Strimzi compatibility table](https://strimzi.io/downloads/) lists Kubernetes 1.36 and Kafka 4.1.2 for Strimzi 1.0.1. That combination is a candidate for Chapter 014. No operator images are installed here.

### Before the first command

1. On Windows, start Docker Desktop with Linux containers and enable [WSL integration](https://docs.docker.com/desktop/features/wsl/) for your Ubuntu distribution. In PowerShell, `wsl --list --verbose` should show version 2 for that distribution. Open Ubuntu and continue there. On Linux, use your existing local Docker engine.
2. Follow the [kind installation guide](https://kind.sigs.k8s.io/docs/user/quick-start/) and [kubectl installation guide](https://kubernetes.io/docs/tasks/tools/install-kubectl-linux/). Select the versions above and your machine architecture. Verify release checksums before installing. If an older course pin is unsuitable for your environment, record the difference and review compatibility before changing the script.
3. Save [workspace.sh](workspace.sh) as plain text with Linux line endings in `~/kafka-course`. From a repository checkout you can instead run it directly from `kafka/edition-2`. Keep the script in a separate directory from its private state folder.

In Bash, `~` means your Linux home directory. `pwd` prints your current directory. Run these commands from the directory containing the script.

```bash
pwd
ls -l workspace.sh
bash -n workspace.sh
docker context show
docker context inspect --format '{{.Endpoints.docker.Host}}'
docker info --format 'OS={{.OSType}} CPUs={{.NCPU}} MemoryBytes={{.MemTotal}}'
docker system df
df -h "$HOME"
kind version
kubectl version --client
KIND_EXPERIMENTAL_PROVIDER=docker kind get clusters
```

**Stop before creating anything** if Docker points to a remote or shared engine, Docker cannot start Linux containers, or an existing cluster already uses `kafka-ed2`. Verify the engine independently. A Unix socket can be forwarded. Confirm that `$HOME/.kafka-ed2` is unused. The script requires the two specified CLI versions and a Unix socket with no `DOCKER_HOST` override.

Record the CPU count, memory and free disk. Docker’s memory figure is in bytes. Divide by 1,073,741,824 for GiB. `docker system df` reports Docker usage. On Docker Desktop, also check the disk image limit and host drive free space. The Linux home filesystem alone cannot establish Docker’s free capacity.

## 3. Create the workspace · 15 minutes

Read the script first. It uses a fixed cluster name, a dedicated kubeconfig and the Docker container ID to identify the lab. Before using the saved connection it requires exactly one named kind node and compares the private configuration with a fresh export from that node. An edited or rotated configuration can stop this check. Keep both private. It does not change your usual kubectl context. Use the same Bash environment and Docker engine throughout.

```bash
bash workspace.sh create
```

Unless the image is cached, the first run downloads the pinned node image. The script creates a private directory, starts kind, waits for the node, checks permissions and creates a namespace. It uses this YAML document, where indentation identifies nested fields.

```yaml
apiVersion: v1
kind: Namespace
metadata:
  name: kafka-lab
```

- `apiVersion` identifies the Kubernetes API used to interpret this object.
- `kind` identifies the resource type. Here it means Namespace. The lowercase command `kind` is the cluster creation tool.
- `metadata.name` gives the object its name.

The namespace is already created by the script. The permission checks cover selected API verbs. They do not reserve resources or test admission, storage provisioning or all of the operator installation permissions. There is no need to apply the example again. The two private files are `$HOME/.kafka-ed2/kubeconfig` and `$HOME/.kafka-ed2/node-id`. Never commit or share them.

**Expected indicators** include node `kafka-ed2-control-plane` becoming Ready, namespace `kafka-lab` becoming Active, storage class `standard` appearing and the final line below.

```text
Basic checks passed. Review storage, resource requests and system Pods.
```

If the script stops, read the first error and use Section 5. Avoid starting a second creation attempt over partial state.

## 4. Verify the environment · 15 minutes

Repeat the checks without creating another cluster.

```bash
bash workspace.sh check
```

Inspect the target manually. The Bash array keeps the connection file and context together. Recreate it in each new shell. Each command explicitly selects the lab.

```bash
lab=(kubectl --kubeconfig "$HOME/.kafka-ed2/kubeconfig" --context kind-kafka-ed2)
"${lab[@]}" version
"${lab[@]}" get nodes -o wide
"${lab[@]}" get pods -A
"${lab[@]}" get storageclass
"${lab[@]}" auth can-i create pods -n kafka-lab
"${lab[@]}" auth can-i create persistentvolumeclaims -n kafka-lab
"${lab[@]}" describe node kafka-ed2-control-plane
```

A **PersistentVolumeClaim** asks for storage. A **StorageClass** describes how storage can be provided. Verify the intended class and its provisioner. If future manifests rely on a default, confirm which class is marked `(default)`. Listing a class does not demonstrate that a volume can bind or survive a restart. The basic permission checks also do not cover every permission a Strimzi operator will need.

### Read the resource report

In the node description, find **Allocatable** and **Allocated resources**. Allocatable is the node budget available for Pods. Requests are amounts already reserved for scheduling. Subtract existing requests from allocatable to estimate scheduling headroom. Actual usage and disk availability need separate checks.

| Example | Allocatable | Existing requests | Estimated headroom |
|---|---:|---:|---:|
| CPU | 4000m | 750m | 3250m |
| Memory | 8192 Mi | 1536 Mi | 6656 Mi |

Here, 1000m equals one CPU and 1024 Mi equals one GiB. These example values illustrate the calculation. Record your own figures. Leave room for system services and compare the remaining budget with the planned operator, Kafka and client requests before deployment.

### Lab acceptance record

| Check | Evidence to record |
|---|---|
| Identity | Local Docker engine, cluster name, context and client/server versions |
| Health | One Ready node, no sustained node pressure, system Pods healthy after startup |
| Access | Pod, claim and custom resource definition permission checks passed |
| Storage | Class name, default marker, provisioner and actual disk headroom |
| Compute | Allocatable CPU and memory, current requests and remaining budget |
| Decision | Ready for version planning or blocked, with the exact failed check |

Save only the summarized results. Keep credentials and raw configuration files private. Passing this checklist means you can proceed to release planning. A single-node lab cannot validate resilience across machines.

## 5. Troubleshoot and clean up · 5 minutes

| Symptom | Next action |
|---|---|
| Docker unavailable in Ubuntu | Verify Docker Desktop is running and integration is enabled for the correct WSL distribution. |
| Cluster or state directory already exists | If this is your existing course lab, use `check`. Otherwise stop and identify the owner. |
| Node or system Pods are still starting | Allow image pulls to finish and rerun `check`. Investigate repeated failures and resource pressure. |
| Storage class missing | Inspect the storage provisioner and system Pods. Defer workloads that need persistent storage. |
| Unexpected context or changed container ID | Stop. Verify the local engine and the original lab identity before any further action. |
| Creation failed before identity was saved | Inspect `KIND_EXPERIMENTAL_PROVIDER=docker kind get clusters` and `docker ps -a`. Preserve the creation error. The helper refuses deletion without a verified identity. |

**Continuing to Chapter 014?** Keep the workspace and run `check` when you return. If you are finished, verify the entire cluster, including mounts, storage and workloads outside `kafka-lab`, is yours and disposable. Use Chapter 018’s inventory before removing a populated lab. Stop if ownership is unclear. The following command removes the entire named kind cluster and its local data, including any later lessons’ workloads. It also removes the two private state files after successful deletion.

```bash
bash workspace.sh delete kafka-ed2
KIND_EXPERIMENTAL_PROVIDER=docker kind get clusters
```

Verify that `kafka-ed2` is absent. Downloaded Docker images may remain cached.

## 6. Knowledge check · 5 minutes

1. Why use a separate kubeconfig when your laptop also has a production context?
2. Is the presence of a StorageClass enough to approve a storage-dependent lab?
3. A node has 3250m CPU and 6656 Mi memory available after existing requests. A workload requests 3000m and 7000 Mi. Does it fit?

<details>
<summary>Answer key</summary>

1. The explicit file and context keep course commands separate from the usual cluster selection. Check the Docker engine too, because kind creates and deletes containers through Docker.
2. No. Verify the provisioner, available space and a real claim and mount when the storage lab runs.
3. No. CPU fits but memory is short by 344 Mi, even before adding a safety margin.

</details>

## References and execution status

- [kind quick start and kubeconfig handling](https://kind.sigs.k8s.io/docs/user/quick-start/)
- [Kubernetes namespaces](https://kubernetes.io/docs/concepts/overview/working-with-objects/namespaces/)
- [kubectl authorization checks](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_auth/kubectl_auth_can-i/)
- [kubectl wait](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_wait/)
- [Kubernetes storage classes](https://kubernetes.io/docs/concepts/storage/storage-classes/)
- [Kubernetes resource requests and limits](https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/)

The Linux amd64 lab exercised creation, identity checks and deletion. The Chapter 016 claim bound successfully. Windows/WSL and independent security review remain open.

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 014, Select compatible releases](014-select-compatible-releases.md)
