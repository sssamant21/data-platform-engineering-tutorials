# Edition 2 · CDC, contracts and Streams, Chapters 081–090

## Local rehearsal

Use a trusted checkout and a fresh isolated Linux host with Bash, JDK 21, Python 3.12 in a virtual environment and space for three Kafka processes, a Connect worker and Java clients. Download the [Apache Kafka 4.1.2 binary release](https://archive.apache.org/dist/kafka/4.1.2/kafka_2.13-4.1.2.tgz). The runner verifies SHA-512 against the foundations fixture. Run from the repository root.

```bash
python3 -m pip install jsonschema==4.26.0 confluent-kafka==2.12.2
python3 -I kafka/edition-2/check-cdc-streams.py
python3 -u kafka/qa/streams/run.py /path/to/kafka_2.13-4.1.2.tgz
```

The curriculum workflow runs the offline checker. The live runner uses private temporary storage, loopback plaintext and the earlier recovery fixture. It runs the chapter Java snippets, stops its worker, and deliberately kills one Streams JVM. It takes no existing endpoint or state directory. A timeout or missing assertion leaves the affected result open.

- **082.** Load the chapter settings into a FileStream sink with JSON conversion and an event ID projection. Pause delivery, publish 26,400 records, resume, compare every good ID in order and inspect the DLQ payload and origin headers. The input is a burst with one independent malformed record. This does not time a steady-state drain or exercise every retry and destination failure.
- **087–088.** The Java template uses the two chapter blocks verbatim. The order trace preserves input partitions and order within each partition. Fresh logs begin at zero. Use recent timestamps shifted by a whole number of windows. Compare the actual final values against the Python trace, and compare both joins against expected payment IDs. Only the count test uses multiple source partitions.
- **089–090.** A control producer aborts one transaction and commits another. Compare both isolation levels. Then use exactly_once_v2 with caching disabled and a named persistent store. Wait for position 4, send the next record and block in the processor after calculation but before forwarding. Kill the process. Check committed output and position, send the final record and restart the same application ID with an empty state directory. Compare the restore callback, processing attempts, changelog, output history and independent SQL sums over consumed source records. This is a single-task replacement. External notifications, concurrent task migration and performance remain separate.

## Hosted services

The [isolated workflow](https://github.com/sssamant21/data-platform-engineering-tutorials/blob/aaebc8b865e95a625e2644ec4a6f5926d4c0b896/.github/workflows/cdc.yml) on a QA branch uses separate GitHub-hosted Ubuntu runners. It calls hosted.sh in cdc or registry mode. Review [job logs](https://github.com/sssamant21/data-platform-engineering-tutorials/actions/runs/52424122971) and results.txt for image identities and observations. Tags can move. Each job runs a dedicated single-node broker, binds services locally and removes its own containers. The CDC job uses a generated password and the disposable database administrator for setup and capture. Production privileges and credentials require separate review.

- **081, 083 and 084.** Observe two snapshot rows and saved source offsets before stopping capture. Use the chapter slot query before, during and after the stop. Resume and compare every change, including the intermediate update and delete. This short test does not exhaust WAL. A Python consumer calls the worksheet's SQLite apply function. It tests rollback, replay, final state and a fresh event. The briefing's remote database refusal and failed managed sink task remain simulated.
- **085–086.** Register the supplied JSON schema, check identity and test both candidate shapes against all versions of a one-version subject under three policies. Register the optional field under backward-transitive compatibility. Publish v1, v2 and v1 with registered schemas, then decode the wire frames using a fresh registry client. Check record keys, schema IDs and the two application validators. This covers one JSON implementation and does not establish the compatibility of Avro or Protobuf deployments.
