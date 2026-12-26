# Kafka validation tracker

[Curriculum](README.md) · [Publication history](STATUS.md)

## 2026-12-24 — Baseline

At [23cb31d8](https://github.com/sssamant21/data-platform-engineering-tutorials/commit/23cb31d890e3803f91f8d649f79e988bc6cef907), all 120 unique chapter paths in the curriculum resolved and their first lines contained the expected chapter numbers. This inventory excludes body links and external reference checks.

| Chapters | Detailed review | Execution |
|---|---|---|
| [001](01-fundamentals-architecture/001-kafka-architecture-and-distributed-streaming-fundamentals.md) | Architecture, lab design, runbook and assessment reviewed against the linked Kafka and Strimzi sources | Offline checks only |
| 002–120 | Pending in this review | Unverified in this review |

## Chapter 001 evidence

- Replaced conflicting single-node Compose instructions and recovery grading with a Strimzi workflow. The new incident exercise tests client configuration recovery. Broker failover remains outside this exercise.
- Clarified partition ordering, offset lag, read routing, controller quorum and acknowledgement requirements. Replaced the metadata-only smoke test with a fresh topic and ordered key/value comparison.
- Bash syntax passed for the smoke script. PyYAML parsed the substituted KafkaTopic and confirmed three partitions, three replicas and minimum ISR two. Installed schema validation remains pending.
- Eight simulated Bash cases behaved as expected. Correct output passed. Reversed, empty and partial output, failed readiness, failed producer, failed consumer and context mismatch all failed. The mocks substitute kubectl and timeout. They cannot test real CLI flags, deadline behavior or broker semantics.
- Before sign-off record Kubernetes, Strimzi and Kafka versions, run server-side schema checks, inspect quorum and replica placement, capture sanitized delivery and incident evidence, and verify cleanup. Live testing and security review remain open.

## Next review

[002 — Kafka Topics, Partitions, Offsets and Ordering](01-fundamentals-architecture/002-kafka-topics-partitions-offsets-and-ordering.md)
