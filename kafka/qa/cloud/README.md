# Edition 2 · Chapters 101–110

[Selected results](results.txt) come from isolated Kafka, Java and Kubernetes runs. The chapter regression runs in curriculum QA. The runtime labs require separate disposable environments.

## Reproduce locally

Use a trusted checkout on disposable Linux with Bash, Python 3.12, OpenSSL 3, JDK 21 and enough space and memory for six server JVMs and clients. The Python cluster runners verify the course SHA-512 before extraction. Run the Java step only after the archive passes verification.

```bash
set -e
python3 -m venv /tmp/cloud-ed2
source /tmp/cloud-ed2/bin/activate
python -m pip install confluent-kafka==2.12.2
python -B kafka/edition-2/check-cloud-recovery.py
python kafka/qa/cloud/metrics.py
curl -fsSLO https://archive.apache.org/dist/kafka/4.1.2/kafka_2.13-4.1.2.tgz
archive=kafka_2.13-4.1.2.tgz
python -u kafka/qa/cloud/run.py "$archive"
python -u kafka/qa/cloud/access.py "$archive"
dir=$(mktemp -d)
tar -xzf "$archive" -C "$dir" --wildcards '*/libs/*'
java -cp "$dir/kafka_2.13-4.1.2/libs/*" kafka/qa/cloud/Login.java kafka/edition-2/105-*.md
```

## Evidence boundaries

- The default run combines migration and replication. For independent runs, invoke the same command twice with `--phase migration` and then `--phase replication`. Each phase creates fresh clusters. The first covers paths, broker loss, migration and fallback. The second covers the MirrorMaker 2 checkpoint and source stop.
- The recovery harness starts a single-node source and three-node target on loopback. Earlier chapter numbers in the output identify shared MirrorMaker 2 setup and checkpoint assertions. The source is stopped after synchronization. The experiment uses a prefixed topic, one-way replication and an idle group. It does not measure regional RPO or RTO or prove failback.
- The outage test stops one combined node. Real ISR observations feed the AWS and Google Cloud worksheets with other inputs controlled. The TCP matrix uses three logical origins on one host. One probe targets an intentionally closed port. Impact is calculated from actual leaders. The three independent consumer groups read after recovery.
- The migration harness copies a bounded set of records between Kafka clusters. It compares per-key order and content. The duplicate is injected into the comparison. Fallback seeds different durable source and SQLite prefixes and retries the reconciled interval. Writer fencing is assumed in this single-writer exercise.
- The access harness uses SCRAM over TLS and fresh consumers after rotation. The separate Java module test uses nonfunctional placeholder tokens and explicit login cycles. The concurrent consumers verify ordered IDs while replay overlaps new traffic. The metrics adapter accepts only the synthetic whole-number totals used in this worksheet.
- [Hosted placement workflow](https://github.com/sssamant21/data-platform-engineering-tutorials/blob/15f52f11bb3c417ae53238a18d06a61cc10d7a20/.github/workflows/placement.yml) runs the shell script on a fresh GitHub-hosted runner. It checks a real local-path PV and two labeled kind workers. It deletes the cluster on exit.

## Remaining provider checks

Use isolated authorized cloud labs for MSK replication and return traffic, AKS and GKE CSI detach and reattach, real zone and private endpoint faults, Entra federation and refresh, Event Hubs administration and retention compatibility, managed Kafka maintenance and provider telemetry. Capture timed replay, writer fencing, downstream reconciliation and actual costs before approving a deployment.
