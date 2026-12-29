# Edition 2 · Recovery and Connect labs, Chapters 071–080

## Reproduce

Run from the repository root in a trusted checkout on an isolated Linux host. Use Bash, JDK 21, OpenSSL and Python 3.12 in a clean virtual environment. Download the [Apache Kafka 4.1.2 Scala 2.13 binary archive](https://archive.apache.org/dist/kafka/4.1.2/kafka_2.13-4.1.2.tgz). The runners verify its SHA-512 against the foundations fixture. Allow room for up to nine Kafka JVMs. Run the commands individually.

```bash
python3 -I kafka/edition-2/check-recovery-connect.py
python3 -m pip install --only-binary=:all: confluent-kafka==2.12.2
archive=/path/to/kafka_2.13-4.1.2.tgz
python3 -u kafka/qa/recovery/run.py "$archive" game
python3 -u kafka/qa/recovery/dispatch.py "$archive"
python3 -u kafka/qa/recovery/run.py "$archive" zones
python3 -u kafka/qa/recovery/run.py "$archive" replication
```

The first command is the offline curriculum gate. Live commands allocate their own storage and listeners on loopback. Never point these tests at an existing service. The dispatch fixture creates local TLS and SCRAM credentials. The other fixtures use plaintext and an unauthenticated Connect REST API on an isolated host. Process kills, offset changes, data deletion and ACL changes apply only to generated fixtures. Temporary state is removed on exit. Do not publish raw client configs or logs.

## Evidence boundaries

- **071 and 077.** One subscribed consumer pauses for 30 seconds while polling. The producer schedules two events per second. The reader takes up to five each second after resuming. Compare actual committed gaps at five-second intervals and every ID. A separate topic carries equal-size incident reports through the chapter reviewer with supplied service windows. Missing telemetry and other abort branches run offline.
- **072.** Use the existing delivery cluster. Hold the topic grant, credentials and client constant. Join with partitions paused, remove only the group READ grant, require the specific authorization error and restore the grant. Two members then reconcile the 300 outstanding IDs and commit the verified ends. This excludes policy-controller propagation, customer checks and the paper exercise’s separate 600-transition report.
- **073.** Six brokers use the chapter's rack labels. Three dedicated voters use the revised distribution throughout. Stop one voter and both brokers assigned to the selected rack, verify remaining ISR, test writes, then restore membership and voter catch-up before continuing. The original layout comparison changes replica assignments only. Original voter concentration, shared DNS dependencies and throughput margins remain modeled.
- **074–075.** MirrorMaker 2 runs in distributed Connect on west. East has one combined node and west has three. The harness creates the source and remote topics, trims padding, enables checkpoint and idle group synchronization, and checks the Kafka 4.1.2 checkpoint bytes, heartbeat, keyed records, commits and exclusive bounds independently. The two group names are test labels. Explicit synchronization and frequent offset syncs serve this exercise. Two independent batches carry synthetic acceptance times across three partitions. No wall-clock recovery objective is measured.
- **076 and 078.** The bounded reader uses a separate manual assignment. Offset 41 is selected for testing. It is independent of the observed translation to 44. Mirror connectors are removed before the independent outage exercise. Stop east, gate acceptance through a shared SQLite transaction and reject stale epochs. Verify accepted payloads on west, compare the reporting error with actual sink state and repeat the missing event repair. Pause west, restart east and explicitly replay into a new topic before returning ownership. The authority accepts only the four planned transitions. Read the frozen west log before and after copying, and check the complete east range. These range checks assume fresh dense partitions and do not replace fencing. SQLite admission and Kafka publication are separate commits. Direct bypass, a distributed fencing service, automatic reverse replication, real geography and service restoration under load are outside this test.
- **079.** Use the four settings from the worker fragment. Start a single FileStream source task with a shared local file. Wait for cursor 9, publish B4 and B5, then kill the first worker before its next flush. A replacement with the same internal topics resumes from B3. Verify the task count and location through REST, the cursor at byte 24, replay order and replication. If the checkpoint advances before the kill, the replay assertion fails. A missed fault window is inconclusive.
- **080.** The real FileStream sink uses a schemaless JSON converter and ExtractField to project event IDs. A separate consumer uses the worksheet's SQLite apply function. Simulate a restart between its durable effect and Kafka commit. Verify two repeated deliveries and a conflicting amount. The file sink does not implement deduplication. No commercial database connector or external payment provider was tested.

The [first hosted run](https://github.com/sssamant21/data-platform-engineering-tutorials/actions/runs/52411224956) passed placement. Dispatch polled too slowly for its test deadline, and the pause fixture attempted initialization after subscribing. The [repeat](https://github.com/sssamant21/data-platform-engineering-tutorials/actions/runs/52411525362) uses batched polling and commits the starting position before subscription. These jobs ran on a separate QA branch.
