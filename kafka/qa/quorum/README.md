# Edition 2 · Chapters 031–040

The [captured results](results.txt) cover two separate environments. The Kubernetes deployment does not participate in the controller fault tests. Run from a trusted checkout because the runner executes the lesson snippets.

## Local dynamic quorum

Use Linux, Python 3.12, JDK 21, Bash and memory for seven Kafka JVMs plus the command clients. Only the first command runs in the curriculum workflow for this batch.

```bash
python3 -I kafka/edition-2/check-quorum-placement.py
python3 -m venv /tmp/ed2-quorum-venv
source /tmp/ed2-quorum-venv/bin/activate
python -m pip install confluent-kafka==2.12.2
curl -fsSLO https://archive.apache.org/dist/kafka/4.1.2/kafka_2.13-4.1.2.tgz
python -I kafka/qa/quorum/run.py kafka_2.13-4.1.2.tgz
```

The runner verifies the archive against the foundations SHA-512, creates fresh identities and uses loopback listeners. It accepts no broker address. Abrupt stops target only its own processes. The temporary directory is removed on exit.

| Chapter | Live evidence | Boundary |
|---|---|---|
| 031 | Compared cluster and voter directory IDs, finalized kraft.version 1 and observer 104 at zero lag. | A caught-up observer cannot replace a vote. |
| 032 | Copied a populated checkpoint. The decoder and shell both showed orders. | The shell logged ignored control records. Restarts used intact directories. No damaged metadata was restored. |
| 033 | After the leader stopped, a different voter led at a higher epoch. With a second voter stopped, a create timed out while orders partition 1 acknowledged a write. | Process loss only. The network split and simultaneous broker failure are simulations. |
| 034 | Restarted both processes. Sampled higher metadata progress and zero lag for the three voters. | A sample cannot establish sustained health. |
| 035 | Restarted a follower across a topic change, added 104, then stopped and removed the retiring voter by ID and directory ID. Verified the surviving voters and a new metadata write. | The highest numbered initial follower was selected to avoid retiring a leader. This is disposable dynamic membership only. |
| 036 | After recovery the timed-out topic existed. Skipped a duplicate create. Verified three partitions, replication factor three, minimum ISR two, full ISR and a write on partition 1. | The client timeout did not identify the commit time. Always verify the current outcome before retrying. |

## Strimzi · 037–040

Run `python3 -I kafka/qa/quorum/trace_cases.py` from the repository root with Bash and jq for the offline owner, generation and storage checks. This uses simulated API responses. The archived hosted run below predates the stricter trace checks.

[Disposable run 52400687829](https://github.com/sssamant21/data-platform-engineering-tutorials/actions/runs/52400687829) used the [isolated workflow](https://github.com/sssamant21/data-platform-engineering-tutorials/blob/0cf8b717a6a266d27a6aae35ab81ff8c15483c38/.github/workflows/placement.yml) and [placement.sh](placement.sh). It created a new kind cluster on a hosted Linux runner, deployed the course operator and dual-role pool, ran the events helper, tested the changes and deleted the cluster. The script requires a fresh hosted runner because it creates and changes disposable resources. Do not run against a shared environment.

| Chapter | What passed | What remains |
|---|---|---|
| 037 | The node pool, generated PodSet and Ready Kafka container went from 500m to 750m. The Pod UID changed while pool and Kafka identity stayed stable. The two traces checked observed generations and ownership. | Deliberately pausing reconciliation and diagnosing operator failures. |
| 038 | Verified both roles and the scheduled node. The API server accepted rack and spread patches in dry-run mode with the lab labels. | Six brokers across three real zones, rack assignment and scheduling pressure. |
| 039 | The Kafka mount resolved to a bound standard claim and PV before and after the roll. Claim and volume UIDs and the topic ID matched. The pool had deleteClaim false and the PV policy was Delete. | No individual claim was deleted. PV reclamation and restored message contents were not tested. |
| 040 | With one healthy Pod and maxUnavailable zero, the generated minimum was one. The Eviction API rejected a server-side dry run with TooManyRequests and a disruption budget message. | This differs from the three-Pod worksheet. No actual drain, Drain Cleaner test or production capacity validation. |
