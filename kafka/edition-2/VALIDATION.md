# Edition 2 validation tracker

[Master contents](MASTER-TOC.md) · [Curriculum design](CURRICULUM.md)

| Chapters | Draft | Reference review | Execution | Publication |
|---|---|---|---|---|
| [001](001-what-is-apache-kafka.md) | Written | Four sources checked | Paper scenarios reviewed | Pending |
| [002](002-when-a-business-event-becomes-a-record.md) | Written | Five sources checked | Offline Python checks passed | Pending |
| [003](003-requests-queues-and-replayable-logs.md) | Written | Six sources checked | Offline Python checks passed | Pending |
| 004–120 | Planned | Pending | Pending | Pending |

## 001 · December 24, 2026

- Added a beginner introduction before the first record exercise. Checked the definitions, server roles and partition leadership against the linked Apache Kafka and AWS sources.
- Reviewed the three-event count and broker placement exercise. The exercise assumes independent broker hosts, caught-up followers and available controllers. No live failure was induced.
- Moved the prior lessons to 002 and 003. Combined partial failure and ordering in planned Chapter 005 to preserve the 120-chapter structure. See [learning progression](CURRICULUM.md#from-beginner-to-professional).

## 002 · December 24, 2026

- Reviewed Kafka 4.1 event, key, timestamp, offset and producer retry semantics against the four Apache references in the lesson. Checked the dual-write and duplicate caveats against AWS transactional outbox guidance.
- Ran the two Python blocks together under Python 3.12.16 with assertions enabled. Observed `arrivals=3 distinct_events=2 repeats=1` and `8 checks passed`. Confirmed that the JSON value equals the Python creation fixture.
- Positive cases covered fixture counts, empty input, two distinct facts and an additional repeat. Negative cases covered a mismatched key, empty ID, missing UTC offset and a conflicting payload.
- The fixture models decoded records. No Kafka cluster, payment provider or Kubernetes environment was involved. Windows execution, independent review and security review remain unverified.
- Editorial decision — introduce event identity before broker setup. Preserve the source edition and revisit its deployment examples in Part 03.

## 003 · December 24, 2026

- Reviewed HTTP 201 and 202 against RFC 9110, manual acknowledgement and redelivery against the RabbitMQ work queue tutorial, and consumer assignment, commits, reset policy and retention against the four Kafka 4.1 references.
- Ran the embedded Python exercise under Python 3.12.16. Seven assertions and the expired-offset exception check passed. Output matched the lesson, including two delivery attempts, zero dashboard records, two analytics records and three rebuild records.
- Preserved the Chapter 002 offsets and event IDs. The queue and partition are in-memory models. No live HTTP, RabbitMQ, Kafka or email services were tested. Independent review and security review remain open.

Next planned lesson — 004, Latency, throughput and backlog.
