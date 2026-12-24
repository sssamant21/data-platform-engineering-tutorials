# Chapter 075 — HA/DR Acceptance Evidence and Signoff

**Initial decision — NOT VERIFIED. Runtime execution and signoff pending.**

## Assessment record

| Field | Record |
|---|---|
| Assessment run ID, service, date and approved change | |
| Tested revision, PostgreSQL, HA manager and DCS versions | |
| Physical placement, simulated boundaries and shared dependencies | |
| Authorized routes, fencing mechanism and independent observer | |
| Recovery keys and backup inventory references only | |
| Approved local and regional objectives by phase, signed policy reference | |
| Workload, probe frequency, clock error and sustained recovery window | |
| Safety limits, stop owner and independent restoration method | |

## Repeat for every gate and attempt

| Evidence | Record |
|---|---|
| Gate ID, phase, attempt ID, owner and LIVE / SIMULATED / NOT RUN | |
| Prerequisites, fault scope, authorization and automatic restoration deadline | |
| UTC start, detection, alert receipt, acknowledgment and clearance | |
| Old and new instance IDs, DCS ownership, quorum, term and peer responses | |
| Independent exclusion receipt, effective time and restart inhibition | |
| Promotion operation ID, outcome, timeline history and branch ancestry | |
| Source flush barrier, received and replayed LSNs, marker UUID and slot health | |
| Effective writer commit policy, durability evidence and deviations | |
| Proxy route, stale-session disposition and first verified application write/read | |
| Sustained recovery time, interruption seconds and approved RTO seconds | |
| Ledger scope, missing, duplicate and uncertain IDs, reconciliation reference | |
| Proven recovery point, exposure seconds or unknown, approved RPO seconds | |
| Redundancy restored UTC, archive retrieval and isolated restore result | |
| Fault cleanup, residual risks, result, evidence location and approval reference | |

## Decision

Review all 18 rows. Document safety breaches and missed objectives even if a later run succeeds. Record any unresolved gate, corrective action, owner and retest ID. Keep credentials, secrets and sensitive payloads out of the evidence pack.

| Reviewer | Decision and accountable person | UTC and approval reference |
|---|---|---|
| Incident commander | | |
| DBRE | | |
| Platform / SRE | | |
| Application owner | | |
| Backup owner | | |
| Change authority | | |

**Overall decision — NOT VERIFIED.** Only sign PASS after live proof, independent evidence review and all required approvals.
