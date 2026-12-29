# CDC, contracts and Streams follow-up · December 29, 2026

The [ledger](../../edition-2/source-review.csv) now has 115 mapped points for Chapters 081–090, including 34 additions. Each locator matched the corresponding source after whitespace normalization. Two previously shared locators now identify the exact default being taught. The 50 chapter and reference pairs use 39 destinations. A matching passage establishes where to inspect a claim. It cannot establish behavior in every deployment.

## Findings and evidence

| Chapter | What changed or was checked |
| --- | --- |
| 081 | Escape the literal separator in the table filter. Check both snapshot offsets without assuming row order. Verify every record key, database, schema and table. Inspect the two reads and four changes after the connector resumes. A rolled-back update must be absent. |
| 082 | Separate task reporting, flushing and business completion. A three-broker FileStream test drained a burst of 26,400 records. It preserved all 26,399 good IDs in order and quarantined the malformed input at offset 1 with origin headers. |
| 083 | Inspect slot PID, both LSN fields, retention status and available bytes. The chapter query returned no row before slot creation. An idle slot had positive headroom under a 64 MB cap and a null estimate without the cap. |
| 084 | Scope receipt identity to the log. Compare all five change receipts, independent PostgreSQL and SQLite state and topic bounds before committing 7. Check the committed group position afterward. |
| 085 | Compile the chapter proto and exercise both binary writers at both signed limits and the adjacent invalid integers. Negative values still require business validation. Explicit zero retains Protobuf presence. |
| 086 | A new local test covers a historical string coupon, a closed reader without the field and an integer candidate. The candidate reads the latest fixture but fails on the retained string. This separate hypothetical history tests payloads, without assuming a registry would approve the intermediate removal. |
| 087 | Verify the two-partition redistribution and distinguish forwarded updates from customer counts. Repeating o5 raised Ada's count from three to four. Caching was disabled. |
| 088 | Bound the Python model to signed long amounts and accepted sums. Check overflow, independent windows and a closed-window late addition. The Java run used normal amounts and produced 3,700 and 1,400 cents. Both join variants agreed with the trace. |
| 089 | Separate the last stable offset from the high watermark. The isolation probe exposed two raw writes and one committed value. Interrupting the ledger left four committed outputs. |
| 090 | Distinguish a cold restore from a warm standby. Restart with the same ID and an empty local directory. Two attempts at Bo's update yielded one committed result. All three customer totals matched SQL at position 6. |

## Reproduction and limits

Use the [isolated lab instructions](../streams/README.md), [binary check instructions](streams.md) and [sanitized observations](streams-followup-live.txt). The chapter checker ran 13 tests, including 301 grace settings and 486 join comparisons. The separate edition regression suite ran 38 tests. The local preview checked 126 pages including all 120 chapters.

The [earlier hosted run](https://github.com/sssamant21/data-platform-engineering-tutorials/actions/runs/52424122971) remains the evidence for Schema Registry 8.1.0. No fresh registry service, forced WAL loss, production throughput benchmark, external exactly-once guarantee, concurrent task migration or warm standby failover was tested.

### CDC setup and failure diagnosis

The fresh local CDC run used PostgreSQL 17.6 with logical WAL, Debezium PostgreSQL 3.3.1.Final and a single Kafka 4.1.2 broker with distributed Connect. A temporary adapter supplied loopback ports and local psql in place of the hosted container commands. The connector ran from its own plugin directory under the plugin search path. Use the repository's disposable hosted procedure for container reproduction. The local run did not exercise that packaging.

The initial worker inherited a byte-array header converter from a different exercise and failed on a string header. After selecting SimpleHeaderConverter the two snapshot records arrived, but the connector offset check timed out with broker auto-creation disabled and no heartbeat topic. Pre-creating the default heartbeat topic allowed source offsets to persist. The updated fixture sets the header converter on the connector and creates both topics before starting capture. The test checks a controlled stop and resume, not a database crash. The client group position 7 is separate from the connector's source offset and the database LSN.
