# Kafka Edition 2 · Chapters 111–120

**Decision for the exercise — HOLD production traffic.** Keep the existing checkout path. The tests use synthetic data in independent environments. They do not establish an integrated production deployment. The product owner retains release authority.

## Reproduce

From a trusted checkout on disposable Linux, use Bash, Python 3.12, JDK 21, OpenSSL 3 and sufficient memory for six server JVMs. Only the offline checks run in regular curriculum QA.

```bash
set -e
python3 -B kafka/edition-2/check-capstone.py
python3 -B -m unittest discover -s kafka/edition-2 -p 'test_*.py'
python3 -m venv /tmp/ed2-final
source /tmp/ed2-final/bin/activate
python -m pip install confluent-kafka==2.12.2
curl -fsSLO https://archive.apache.org/dist/kafka/4.1.2/kafka_2.13-4.1.2.tgz
python -u kafka/qa/capstone/brokers.py kafka_2.13-4.1.2.tgz
```

The local harness checks the archive against the foundations checksum. It starts a private controller and five brokers. The chapter topic uses three of those brokers. Earlier chapter numbers in [the results](results.txt) identify reused access and replay controls. Zone letters map to local broker IDs. The additional losses are calculated from observed ISR membership.

## Release evidence

| Gate | Evidence | What remains |
|---|---|---|
| Access | A read-only user received a write denial. A second user could directly read but could not join the group. | Security must test Google Cloud IAM, actual principal mapping, token renewal and effective ACLs. |
| Provisioning and cost | The worksheet reports 90% CPU on broker 1 at a 53.3% fleet average. The modeled change adds 216 USD. | Platform must verify quotas, pricing, subnet inventory, Cloud Monitoring and cleanup in the selected project. |
| Peak | The 360,000-event simulation drained with a 250 ms p95. One outstanding order aged to 40 seconds, exceeding the limit by 10 seconds. | Dashboard must repeat the full 900-second peak with source and visibility timestamps. A drained queue alone cannot clear a breach. |
| Replay | At 5,000 shared reads/s the modeled one-hour rebuild misses 180,000 events. Average demand is 5,050/s before overhead. | Data engineering must time the full 17,550,000-event rebuild alongside live traffic and reconcile every ID. |
| Recovery | Synthetic baseline passed at 45 seconds exposure and 840 seconds restoration. Stale, slow and missing-evidence cases held. | Platform must test a supported binary upgrade, independent site loss, fencing, reconciliation and failback. |

Reopen review with matched evidence for one candidate, signed scope and independent reviewers. This record leaves production approval, dates and real infrastructure measurements open.

## Hosted experiments

Use fresh GitHub-hosted Ubuntu runners only. The linked test workflows are isolated from regular QA.

- [Strimzi setup](https://github.com/sssamant21/data-platform-engineering-tutorials/blob/cde9559c8dc00327f01c776edd60409a63908589/.github/workflows/cluster.yml) runs `bash kafka/qa/capstone/cluster.sh`. This adapts the manifest to the helper namespace, 200m CPU requests, 1 GiB memory and 5 GiB PVCs. The three combined nodes share one kind host. The topic remained empty. This checks pod replacement and volume identity without claiming data durability under node loss.
- The separate loopback Kafka run checked 36,000 1 KiB values, with 12,000 written during the broker outage. A new group member resumed at 2,000 per partition and advanced to 3,000. The independent replay used direct assignment. This bounded transport test used numbered payloads and did not process the full peak through the checkout application.
- [CDC workflow](https://github.com/sssamant21/data-platform-engineering-tutorials/blob/d431558726791c7422ee96fe8cb31a6963376424/.github/workflows/cdc.yml) runs `bash kafka/qa/streams/hosted.sh cdc orders`. It reuses the disposable PostgreSQL 17, Debezium 3.3 and Kafka 4.1.2 containers. This isolated loopback test uses one broker with replication factor one, plain local transport and a temporary password in place of the file provider. Keep the chapter TLS and secret references for the intended lab.
- The [diagnostic run](https://github.com/sssamant21/data-platform-engineering-tutorials/actions/runs/52433785334) exposed three unexpected connector context headers. The correction removes just those names. Both bounded captures then matched ord-42, ord-43 and ord-44. The first applied three effects totaling 6,000 cents. The next found all three in the ledger and added none. This demonstrates repeat handling in SQLite for a frozen cohort. It does not guarantee exactly-once behavior for other sinks.
