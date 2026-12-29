# Chapter 047 — Privacy, retention and audit evidence

[Previous · 046](046-acls-and-tenant-isolation.md) · [Master contents](MASTER-TOC.md#part-08) · Part 08 · Networking, security and governance

**60 minutes** · Paper or Python 3.11+ · [Synthetic copy register](copy-register.csv) · [Evidence checker](evidence-review.py)

## 1. Decide what you can report · 5 minutes

An order event contained a customer email address in a diagnostic header. The platform team confirms that the event is no longer readable from the source topic. The search team confirms that the corrected document contains no email. An incident coordinator asks, **“Can we close the investigation?”**

Trace where the original event went, decide who should have access to each copy and identify the evidence needed to close the case. All names, identifiers and retention periods in this exercise are fictional. Use the applicable data classification, preservation requirements and approved retention schedule for real cases.

## 2. Follow the data beyond the topic · 15 minutes

A **copy** is any place where the sensitive information may persist, including a diagnostic message. A **retention policy** describes how long a system should keep information. **Disposal evidence** records what happened to a specific copy under that policy.

The producer sent the following synthetic event. The diagnostic header was added by a debugging change.

```json
{
  "key": "order-704",
  "headers": {"trace_id": "trace-82", "debug_email": "example@example.invalid"},
  "value": {"event_id": "evt-91", "status": "packed"}
}
```

The JSON shows a simplified view. Kafka headers are ordered and can repeat a name. Inspect every occurrence and decode values according to the producer contract.

**Why check repeated names?** A lab record had two `debug_email` headers. The first contained a synthetic address and the last contained `redacted`. Converting the headers to a dictionary would hide the first value. After a test client copied the record to a separate DLQ and the source start offset advanced to the end, both headers were still readable in that copy. Review the ordered entries without printing the values into a second log.

The search sink rejected the first delivery because of a mapping conflict. Assume this connector reported the individual failure through `ErrantRecordReporter`, the worker tolerated it under `errors.tolerance=all` and the configured DLQ write succeeded. A mapping conflict alone does not guarantee this behavior. Check the connector’s support and delivery evidence. In this case Kafka Connect routed the failed record to a **dead-letter queue (DLQ)**, a separate topic for failed records. A repair job later indexed the original header as a searchable field. A backup ran before the search team corrected the document.

```mermaid
flowchart TD
    A["Producer"] --> B["orders"]
    B --> C["Kafka Connect sink"]
    C -->|Failed delivery| D["orders-dlq"]
    C -.->|Possible diagnostic copy| E["Worker logs"]
    D -->|Repair job| F["Order index"]
    F -->|Before correction| G["Index backup"]
```

The arrows describe the incident history. Removing the source event cannot recall the copies already written. The five destinations in the worksheet are the known review scope. In an actual investigation, expand the inventory to include replicas, remote storage, mirrors, caches, exports, traces and forwarded logs as applicable.

### Decide what belongs in the event

| Field | Purpose and risk | Access and disposal decision | Evidence |
|---|---|---|---|
| Order key | Keeps related events together. It may link to a customer. | Limit to order processors and approved repair staff. Include the key in disposal reviews. | Routing test and authorized reader inventory |
| Trace ID | Correlates failures across systems. May link to restricted traces. | Restrict diagnostic access and apply the approved trace lifetime. | Trace access review and expiry report |
| Debug email | Has no role in routing or fulfillment. | Remove at the producer. Investigate existing copies and limit further distribution. | Header allowlist test and copy-by-copy findings |
| Event ID and status | Permit deduplication and fulfillment. | Keep only for approved processing and replay needs. | Schema review and replay test |

An opaque identifier can still be linked to an individual. Review the lookup source and who can use it. A schema check confined to the value misses the header. As [Chapter 046](046-acls-and-tenant-isolation.md) explains, topic ACLs cannot hide selected fields from an authorized reader.

### Inspect the error path

With error logging and message inclusion enabled, Kafka Connect 4.1.2’s built-in sink logger adds topic, partition, offset and available timestamp details. The source logger can include the source record itself. Exceptions and plugin logs can still expose content. The sink DLQ reporter copies the original key, value and headers even when additional context headers are disabled. Inspect the effective connector configuration at the time of failure, including `errors.log.enable`, `errors.log.include.messages` and `errors.deadletterqueue.topic.name`. Review `errors.deadletterqueue.context.headers.enable` for additional error context on DLQ records.

Keeping `errors.log.include.messages=false` reduces exposure through that logging feature. Custom plugins, exception text and forwarded logs still need review. A sanitized current configuration cannot establish what a previous version logged.

## 3. Review the disposal evidence · 20 minutes

### A. Separate elapsed time from observed results

The orders topic uses `cleanup.policy=delete` and `retention.ms=86400000`, or 24 hours. The event was appended Monday at 09:00 UTC. The same segment contains records timestamped as late as Monday at 11:00 UTC. Assume broker append timestamps, time-based cleanup only and a closed segment by Tuesday morning.

At Tuesday 09:30 the event is 24 hours 30 minutes old, while the newest record in the segment is only 22 hours 30 minutes old. Kafka evaluates retention at segment granularity. The newest timestamp reaches 24 hours at Tuesday 11:00. The Kafka 4.1.2 time check requires the age to exceed the limit, so equality at 11:00 is insufficient. The cleanup schedule and file deletion delay can add time. Avoid promising an exact erasure time from this calculation.

Review [segment retention](021-log-segments-indexes-and-retention.md) and [compaction](022-compaction-tombstones-and-state-reconstruction.md) before interpreting these controls.

| Observation | What it supports | What remains open |
|---|---|---|
| A partition’s log start offset is beyond the recorded offset | That position is outside the currently readable range for the verified topic identity and partition | Physical media disposal, other copies and possible republication |
| A keyed null value was written to a compacted topic | A tombstone marks that key for deletion through compaction | Cleaner progress, downstream processing and older copies |
| A consumer group advanced its committed offset | The group recorded a new resume position | Source retention and downstream deletion |
| A backup has a future expiry date | Disposal is scheduled | Completion, preservation holds and any restore path |

The compacted-topic setting `delete.retention.ms` concerns tombstone retention. It does not set a deadline for removing every prior copy. For tiered storage, distinguish local retention from the topic’s overall retention.

### B. Read the incident register

At Wednesday 15:00 UTC the coordinator receives these findings. The source review covers removal from the live Kafka replay path. The index review covers the active document. Neither claim extends to backups or physical media.

| Copy | Expected access | Disposal finding | Evidence reference |
|---|---|---|---|
| orders | Approved order processors | Source position outside the readable range, checked against the correct topic ID and partition | EV-101 |
| orders-dlq | Restricted repair team | Original header still present | EV-102 |
| worker-logs | Observability responders | Historical logging and access records unavailable so far | Missing |
| order-index | Fulfillment service | Corrected document verified by restricted field inspection | EV-104 |
| index-backup | Backup operators | Expiry scheduled, completion pending | EV-105 |

The CSV uses `verified` for a completed check within the stated scope. The evidence references point to fictional restricted records. Access verification means the reviewer checked the intended and effective access for that copy. A separate investigation must determine who actually retrieved the data. If historical access logs are incomplete, document the gap.

### C. Run the review

Save [copy-register.csv](copy-register.csv) and [evidence-review.py](evidence-review.py) together. Use only the supplied synthetic data. Run the checker from that directory.

```bash
python3 evidence-review.py
```

The first run intentionally exits with status 1.

```text
orders-dlq: disposal
worker-logs: access, disposal, evidence
index-backup: disposal
HOLD: 3 copies need review
```

The script reports one line per affected copy. The worker log row has three missing checks. Exit 2 means the register cannot be accepted, for example because a duplicate copy makes the evidence ambiguous. Exit 0 means all five expected rows contain an owner, two verified statuses and a nonblank evidence reference. The script cannot inspect the underlying evidence, authenticate the reviewer or discover unlisted systems.

**Try a failure.** In a disposable copy of the directory, remove the index-backup row and rerun the checker. Expect `index-backup: missing row`. The review stays open. Restore the supplied file. Never mark a field verified to clear a warning without supporting evidence.

## 4. Contain the incident and preserve evidence · 10 minutes

1. **Stop new exposure.** The producer owner removes the debug header and tests the serialized key, headers and value with synthetic data. Compare new events against an approved field allowlist. If the change fails, use a known safe producer version or pause the affected flow under the incident plan.
2. **Protect the DLQ.** The integration owner restricts access and pauses unsafe replay. Preserve required evidence before any authorized disposal. Test repair with sanitized input and reconcile event IDs so retries do not create duplicate business actions.
3. **Investigate diagnostics.** The observability owner checks historical settings, log destinations and access history in a restricted workspace. Record the observation window and gaps. Keep payloads, email addresses, credentials and tokens out of shared tickets.
4. **Check recovery paths.** The storage owner confirms the backup schedule and any preservation restrictions. Require a controlled restore procedure that reapplies the correction before restored data becomes available to users. Obtain completion evidence when the backup lifecycle action runs.
5. **Recheck service health.** Watch rejected records, DLQ growth, consumer lag and the oldest unprocessed event during containment. Shortening retention across a shared topic could remove unrelated replay history. Escalate a conflict between recovery needs and a disposal deadline to the responsible data owner.

An ACL snapshot describes access rules at a point in time. A successful fetch can include many records. Without sufficient event-level instrumentation, avoid claiming that a particular person saw a particular field. Protect the evidence store itself with restricted access, change history and an approved retention schedule.

## 5. Write the audit handoff · 10 minutes

For each finding record UTC time, environment, resource identity, data category, purpose, accountable team, effective access, disposal scope, observation method, evidence reference, reviewer, unresolved gaps and next check. Use a case reference in general communications. Keep sensitive details in the restricted evidence system.

**Example update**

> Case P-47 remains open. The original Kafka position is outside the live replay range, and the active search document was corrected. The repair topic still contains the header. Observability is checking historical logs, and Storage will confirm backup expiry and restore safeguards. The incident owner will review all three findings at Thursday’s 10:00 UTC checkpoint.

**Knowledge check**

1. Why can the original event still be readable at Tuesday 09:30?
2. If the source topic and DLQ have identical retention settings, must the two copies disappear together?
3. If the checker returns zero, can the coordinator certify physical deletion?

**Answers**

1. The segment includes newer records. Its newest timestamp is still 90 minutes short of the exercise interval.
2. No. Each topic has its own segments, timestamps and cleanup progress. Check each copy independently.
3. No. The checker evaluates register structure and reported statuses. The reviewer must inspect evidence against the precise disposal requirement and identify any unverified scope.

**Deliverable.** Submit the field map, the five-copy register and a short status update that separates confirmed results from open questions. The exercise changes no Kafka resources. Remove disposable local copies after practice.

## Primary references and validation

The course uses Apache Kafka 4.1.2. The local checker passed 240 field combinations and tests for missing, duplicate and malformed entries. In a local Kafka test, advancing the source partition’s start offset to its end left both repeated headers readable in a manually populated DLQ. This tests logical replay boundaries. Connect processing, physical erasure, access history, backup expiry and restore remain open. The exercise makes no legal compliance determination.

- [Kafka 4.1.2 · Segment expiry](https://github.com/apache/kafka/blob/4.1.2/storage/src/main/java/org/apache/kafka/storage/internals/log/UnifiedLog.java)
- [Kafka 4.1.2 · DLQ contents](https://github.com/apache/kafka/blob/4.1.2/connect/runtime/src/main/java/org/apache/kafka/connect/runtime/errors/DeadLetterQueueReporter.java)
- [Kafka 4.1.2 · Sink and source logging](https://github.com/apache/kafka/blob/4.1.2/connect/runtime/src/main/java/org/apache/kafka/connect/runtime/errors/LogReporter.java)
- [Kafka 4.1.2 · Sink error reporting](https://github.com/apache/kafka/blob/4.1.2/connect/api/src/main/java/org/apache/kafka/connect/sink/ErrantRecordReporter.java)
- [Kafka 4.1.2 · Ordered headers](https://github.com/apache/kafka/blob/4.1.2/clients/src/main/java/org/apache/kafka/common/header/Headers.java)
- [Kafka 4.1 · Topic cleanup, time limits and local retention](https://kafka.apache.org/41/configuration/topic-configs/)
- [Kafka 4.1 · Compaction and tombstones](https://kafka.apache.org/41/design/design/)
- [Kafka Connect 4.1 · Error reporting and failed records](https://kafka.apache.org/41/kafka-connect/user-guide/)
- [Kafka Connect 4.1 · Sink error and DLQ configuration](https://kafka.apache.org/41/configuration/kafka-connect-configs/)
- [OWASP · Logging guidance and sensitive data exclusions](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 048, Rotate a client identity](048-rotate-a-client-identity.md)
