# CDC, contracts and Streams · Chapters 081–090 · December 29, 2026

The [ledger](../../edition-2/source-review.csv) maps 77 teaching points across all 50 chapter and reference pairs in this batch. The 39 destinations include Debezium, PostgreSQL 17, SQLite, Apache Kafka, Apache Avro, Protobuf, JSON Schema and Confluent. Locators were checked against the cited text. These counts measure reference coverage. They do not certify every statement, client version or operational environment.

## Findings

| Chapter | Evidence and decision |
| --- | --- |
| 081 | A SQLite reader pinned the view at journal sequence 2. Starting at 4 missed two changes. A replay repeated sequence 3. The hosted Debezium fixture captured two snapshot rows and four committed changes after a stop, with tombstones disabled. It did not interrupt an in-progress snapshot. |
| 082 | The Kafka 4.1.2 worker committed 26,400, delivered 26,399 IDs in order and sent one malformed payload to the DLQ. Verified origin headers. The arithmetic assumes a net drain of 80 records per second for 330 seconds. The burst test did not time that drain or induce every plugin retry path. |
| 083 | Ran the chapter query on an isolated PostgreSQL 17.6 primary. Compared a missing slot and the same inactive pgoutput slot under two limits. The worksheet checks 4,913 combinations of budget and deadline. No WAL exhaustion or invalidation was induced. |
| 084 | An absent sequence could cause SQLite to generate a receipt identity. Validate both IDs and operation-specific state before mutation. Five malformed inputs left both tables empty. Replayed the edited helper locally. The earlier hosted test used the original helper. |
| 085 | Compiled the actual proto3 definition and read Avro binary records using the chapter schema. Negative amounts round-tripped. A missing Protobuf scalar and explicit zero need a presence check. Binary tests used no registry. |
| 086 | The closed v1 object rejects the new coupon field. The hosted registry accepted the optional field only under BACKWARD_TRANSITIVE among the three tested policies. The required field failed all three. The old validator rejected offset 101 even after writer rollback. The subject had one prior version. |
| 087 | Checked ten input interleavings preserving per-partition order. The Java topology counted Ada three times after redistribution. Repeating o5 increased the count to four. The worksheet uses a lookup and does not implement Kafka hashing. |
| 088 | Checked 301 grace settings and 486 timestamp differences across two join definitions. The aggregate drops a record exactly at closure. Join endpoints are inclusive. The worksheet now rejects blank or non-string IDs explicitly. The Java test used valid IDs and one input partition per stream. |
| 089 | Compared aborted and committed writes at two isolation levels. Killed a Streams process after computing Bo's new balance but before forwarding it. Four outputs were visible at position 4. External notifications remain outside the Kafka transaction. |
| 090 | Recovered using the same application ID and a new state directory. Two attempts at Bo's update produced one committed change. Reconciled every key against SQL at positions 4 and 6. The checker now rejects altered input even if both calculations share the error. The lesson table checks the fixed manifest independently of the Python constants. |

## Reproduction and limits

See [sanitized observations](streams-live.txt) and the [isolated lab instructions](../streams/README.md). The Kafka 4.1.2 run used the original valid fixture data. The subsequent offline guard changes passed the chapter tests. Rechecked both successful [hosted jobs](https://github.com/sssamant21/data-platform-engineering-tutorials/actions/runs/52424122971) for Debezium 3.3 and Schema Registry 8.1.0. No new hosted deployment was made.

Run the binary checks in a separate Python 3.12 environment from the repository root.

```bash
python3 -m pip install fastavro==1.15.0 grpcio-tools==1.86.1 protobuf==7.37.1
python3 -I kafka/qa/sources/check-wire.py
```

For the SQL comparison use a disposable PostgreSQL 17 primary with logical WAL enabled. Run the [Chapter 083 query](../../edition-2/083-database-log-retention-and-restart-safety.md) before creating the test slot, then again with an idle logical slot named orders_cdc using pgoutput and a 64 MB slot limit. On that test instance only, remove the cap, reload and confirm the effective limit before comparing the same slot. Byte counts depend on the instance. Remove the entire test instance afterward.

The exercises do not establish production capacity, multi-task recovery under load, independent upstream correctness, cross-format registry compatibility or exactly-once delivery to an external system.
