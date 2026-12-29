# Kafka Edition 2 · Chapters 091–100

[Recorded output](results.txt) covers separate disposable environments. Only the offline chapter regression runs automatically in curriculum QA.

## Local reproduction

Use a trusted checkout on disposable Linux with Python 3.12, Bash, GNU coreutils, OpenSSL 3, JDK 21, loopback networking and room for six Kafka server JVMs plus clients. Start at the repository root.

```bash
python3 -B kafka/edition-2/check-automation-msk.py
python3 -m venv /tmp/ed2-automation
source /tmp/ed2-automation/bin/activate
python -m pip install confluent-kafka==2.12.2 awscli==1.46.3
python kafka/qa/automation/cloud.py
curl -fsSLO https://archive.apache.org/dist/kafka/4.1.2/kafka_2.13-4.1.2.tgz
python kafka/qa/automation/check.py kafka_2.13-4.1.2.tgz
```

- **091–092.** The delivery harness verifies the archive and starts five brokers with one separate controller. A fixture writer sets two group positions before each of four Python scheduler callbacks reads them. The observer has DESCRIBE on one topic and one group. After checking cluster identity, the adapter uses the worksheet alias `lab-7` in a fresh CSV. The Bash and Python checks run unchanged. The last sample is compared with the Kafka CLI. The harness checks authorization failure and an unavailable endpoint separately. No production scheduler, notification or remediation is configured.
- **096.** The chapter decision uses measured partition boundaries with synthetic release and application evidence. The reader checks every expected partition, offset and value. The harness explicitly advances one log start in the temporary cluster. This tests a missing replay interval independently of the Kubernetes change.
- **097–098.** The runner stops a broker, compares two minimum ISR policies, checks a fresh group through mutual TLS and restores replication. Election results can vary. All processes share one host. This does not exercise zone loss, real DNS routes, AWS IAM or private networking.
- **097–100.** The AWS CLI reads a loopback HTTP fixture. The other calls use the pinned CLI's bundled service models with stubbed responses. The EKS association, subnet inventory, MSK lifecycle and operation IDs, metric values and rates are synthetic. The six-broker request tests the target total. No expansion, reassignment or charge occurs.

## Hosted rehearsals

The linked workflows record the runner setup and checksums on isolated test branches. They do not run on ordinary pull requests.

- **093.** [Terraform setup](https://github.com/sssamant21/data-platform-engineering-tutorials/blob/507064ec19beeadad20aac1b7090f9387ad975c1/.github/workflows/tf.yml) runs `python3 kafka/qa/automation/rename.py /absolute/path/to/plugins` with Terraform 1.12.2 and the local 2.5.3 provider mirror. The script adapts the chapter's moved block to a file in temporary storage. It checks a competing plan, applies a no-op move, then inspects both replacement orders without applying either. This leaves remote backend locking, AWS access and EBS recovery open.
- **094–096.** [Release workflow](https://github.com/sssamant21/data-platform-engineering-tutorials/blob/6dbea709dc32ac79c68306f9296d7d57bd07e857/.github/workflows/automation.yml) runs `bash ../qa/automation/release.sh` from `kafka/edition-2` on a fresh GitHub-hosted runner. Use only an isolated runner. It creates and deletes a dedicated kind cluster, generates an ephemeral Argo CD core server secret and serves a throwaway read-only Git repository on the Docker bridge. It uses three combined nodes, replication factor three and an empty topic. The Git hashes in the results identify temporary lab revisions. The policy checks the original course namespace and cluster. For the cluster test the script redirects the manifest to the disposable namespace and cluster. It deliberately injects a rejected change to test recovery. Do not apply this fault to shared topics. At each revision the script checks Argo sync, Strimzi generation and readiness, resource UID, topic ID and broker settings. It does not test customer traffic, pipeline branch protection, automated promotion or time-based deletion.
