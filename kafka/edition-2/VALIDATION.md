# Edition 2 validation tracker

[Master contents](MASTER-TOC.md) · [Curriculum design](CURRICULUM.md)

| Chapters | Draft | Reference review | Execution | Publication |
|---|---|---|---|---|
| [001](001-when-a-business-event-becomes-a-record.md) | Written | Five sources checked | Offline Python checks passed | Pending |
| 002–120 | Planned | Pending | Pending | Pending |

## 001 · December 24, 2026

- Reviewed Kafka 4.1 event, key, timestamp, offset and producer retry semantics against the four Apache references in the lesson. Checked the dual-write and duplicate caveats against AWS transactional outbox guidance.
- Ran the two Python blocks together under Python 3.12.16 with assertions enabled. Observed `arrivals=3 distinct_events=2 repeats=1` and `8 checks passed`. Confirmed that the JSON value equals the Python creation fixture.
- Positive cases covered fixture counts, empty input, two distinct facts and an additional repeat. Negative cases covered a mismatched key, empty ID, missing UTC offset and a conflicting payload.
- The fixture models decoded records. No Kafka cluster, payment provider or Kubernetes environment was involved. Windows execution, independent review and security review remain unverified.
- Editorial decision — introduce event identity before broker setup. Preserve the source edition and revisit its deployment examples in Part 03.

Next planned lesson — 002, Requests, queues and replayable logs.
