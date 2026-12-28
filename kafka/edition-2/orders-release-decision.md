# Order platform release decision

Copy this record for each candidate. Keep sensitive logs and credentials out of the record. Use access-controlled evidence links. Replace every blank or mark it unknown.

| Review field | Entry |
|---|---|
| Candidate revision, images and configuration | |
| Environment, cloud track and differences from production | |
| Proposed change, traffic scope and excluded workloads | |
| Brief revision and approved deviations | |
| UTC observation window, test IDs and clock uncertainty | |
| Review date, presenter and independent reviewer | |
| Recommendation and customer impact | HOLD pending evidence |
| Product owner decision, date and scope | Pending |

## Evidence register

Use one row per run. Keep failed attempts alongside retests. Record the command, versions, time window, raw output and reviewer in each evidence link. Classify the method as design, offline, simulation or live. Use met, missed or unknown for the result within that scope.

| Claim | Target | Observed result | Method and run ID | Evidence | Owner | Remaining gap |
|---|---|---|---|---|---|---|
| Atomic acceptance | One order and outbox row per acceptance | Unknown | | | Checkout | |
| Delivery and sink | No missing or changed IDs, no duplicate effects | Unknown | | | Data engineering | |
| Access | Approved identities, fields and isolated replay | Unknown | | | Security | |
| Peak workload | 400 orders/s for 900 s | Unknown | | | Platform | |
| Visibility | p95 ≤ 2,000 ms and complete cohort | Unknown | | | Dashboard | |
| Freshness | Oldest outstanding ≤ 30 s at each one-second sample | Unknown | | | Dashboard | |
| Replay | Rebuild 48 h within 3,600 s alongside live traffic | Unknown | | | Platform | |
| Upgrade | Compatible versions, recovery path and reconciled traffic | Unknown | | | Platform | |
| Regional recovery | Exposure ≤ 60 s and verified restoration ≤ 900 s | Unknown | | | Platform | |
| Failback | Fenced writer and reconciled return | Unknown | | | Platform | |

## Reconciliation

Record the source interval and partition boundaries, expected IDs, unique delivered IDs, duplicate deliveries, missing and extra IDs, payload conflicts, applied IDs and duplicate effects. Compare source and sink counts and USD cents. Explain every discrepancy and preserve the first failed evidence.

## Open risks and actions

| Risk and affected users | Owner | Mitigation | Required retest and pass condition | Due date | Reviewer |
|---|---|---|---|---|---|
| | | | | | |

## Release or hold

- State the strongest evidence against your recommendation and explain your response.
- For HOLD, name what stays unchanged, who may reopen review and the evidence required.
- For a proposed release, specify rollout stages, observation windows, stop conditions, decision authority and a tested fallback. Include reconciliation after fallback.
- Record dissent, accepted residual risks, accountable approver, next review date and evidence retention owner.

[Return to Chapter 120](120-defend-the-production-readiness-decision.md)
