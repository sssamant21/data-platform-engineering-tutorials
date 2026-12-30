# Edition 2 · Administration and incident labs, Chapters 061–070

## Reproduction

Run each command separately from the repository root in a trusted checkout on disposable Linux. Use Bash, OpenSSL, JDK 21, Python 3.12 in a fresh virtual environment and the Apache binary releases for [4.1.2](https://archive.apache.org/dist/kafka/4.1.2/kafka_2.13-4.1.2.tgz) and [4.2.0](https://archive.apache.org/dist/kafka/4.2.0/kafka_2.13-4.2.0.tgz). Supply the archive paths below. The runners verify SHA-512 before extraction. Allow space for both distributions, six JVMs and command clients. Run one cluster at a time. The administration runner executes selected Bash blocks from the chapters. Use a clean host with no credentials or other services. All local listeners use loopback, with plaintext except in the connection lab. The harness generates storage, client settings and identities under temporary directories. It accepts no existing Kafka cluster.

```bash
python3 -I kafka/edition-2/check-administration-triage.py
python3 -m pip install --only-binary=:all: confluent-kafka==2.12.2
old=/path/to/kafka_2.13-4.1.2.tgz
new=/path/to/kafka_2.13-4.2.0.tgz
python3 -u kafka/qa/admin/run.py "$old" "$new"
python3 -u kafka/qa/admin/run.py --canary "$old" "$new"
python3 -u kafka/qa/admin/connection.py "$old"
```

To rehearse the 4.1.2 administration and recovery steps without an upgrade, run `python3 -u kafka/qa/admin/run.py --restore-only "$old"`. This alternative creates two isolated clusters and runs the logical export, configuration changes, offset preview and replay, progress checks and restore. It skips the rolling restart, quorum and 4.2.0 feature tests. Keep the two-archive command for upgrade evidence.

The canary prints control then trial for callback p95 and maximum send start delay. Each delay is measured at the corresponding producer call. The absolute and relative checks use nanoseconds before rounding. Review request counts, scheduling, baseline and both recovery windows separately. This synthetic runner collects all four windows even on a failed baseline. Do not advance a real change after a failed gate.

The curriculum workflow runs the offline checker. Live tests require separate runs. Keep synthetic logs private and publish only reviewed measurements. An assertion failure or timeout means the affected gate lacks evidence.

## Interpreting the exercises

- **061–062** change one broker setting across four sources and restore the baseline. The group lab removes synthetic prefixes and exports the two CSVs. It uses explicit test commits for the temporary rewind and restoration. The chapter CLI remains in preview mode. Empty membership alone cannot establish that a real replay is safe.
- **063–064 and 068** use three dedicated static voters and three brokers on one host. Keep the existing storage during each restart. Check membership, replica health, directory identities and recent caught-up votes before advancing. Write to both partitions at minimum ISR during each broker outage. Inspect log directories with all brokers available and test discovery with 12 absent. Probe committed and aborted transactions at the initial, pinned and final stages. The local feature command changes only metadata.version. Never apply it directly to an operator-managed cluster.
- **065** export only the four selected committed records. Wait for the transaction marker before sending the next record from a separate producer. Confirm shape and explicit overrides, replay on a fresh 4.1.2 cluster and compare event IDs, keys, order and values. The target offsets restart at zero. This excludes historical padding, ACLs, groups, schemas, a consistent cut across services and time objectives.
- **066 and 069** use separate Java client IDs, two partitions on the same leader and bursts of five records every 300 ms. Each 60-second window excludes warm-up and uses callback observation 950 of 1,000 per client. Count NetworkClient DEBUG sends of Produce requests, including retries, between markers. Check the complete ordered streams. A replacement producer runs at 20 ms for one window and returns to 5 ms for both recovery windows. Evaluate latency and request count separately. This single run cannot establish repeatability. A separate caller times out waiting on a future, then obtains its acknowledgement without resubmitting.
- **067 and 069** replay monitor offsets in accelerated time and reconstruct four consumer checkpoints with separate SQLite sinks. The intentionally premature commit in C3 is confined to its own synthetic group. Deadline misses, human decisions and incident notifications are simulated.
- **070** reuse the delivery lab's TLS and SCRAM fixtures. A private Java hosts file handles the name-resolution negative control. The listener, authentication and resource denials are independent probes. They do not test external DNS, managed identity or a multi-network coordinator path.

## Strimzi rehearsal

The [upgrade workflow](https://github.com/sssamant21/data-platform-engineering-tutorials/blob/24f8b339fa02bdcf1cf1424031d770c46896ed39/.github/workflows/upgrade.yml) ran on a dedicated QA branch. It provisions kind and kubectl on an empty GitHub-hosted Ubuntu runner and calls `bash ../qa/admin/upgrade.sh` from `kafka/edition-2`. Use the referenced workflow for the exact tool versions and installation checks. The script creates and tears down the course's single combined node with persistent storage. It checks Strimzi status, pod image, CLI version, finalized metadata and three keyed records at each step. This exercises operator reconciliation separately from the six-process local roll. No downgrade, multi-node Strimzi availability or production change approval is implied.

The [first run](https://github.com/sssamant21/data-platform-engineering-tutorials/actions/runs/52408308007) stopped at the pinned replay when 4.2 printed deprecated option warnings alongside the rows. The [repeat](https://github.com/sssamant21/data-platform-engineering-tutorials/actions/runs/52409184274) used version-specific flags, compared the partition rows and verified cleanup. The [client jobs](https://github.com/sssamant21/data-platform-engineering-tutorials/actions/runs/52409580330) ran separately from both upgrades. No live lab is triggered by the curriculum workflow.
