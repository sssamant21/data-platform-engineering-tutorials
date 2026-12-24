# Chapter 093 — DR Drill Evidence

**Status:** NOT EXECUTED

## Identity and approvals
- Drill ID and ticket:
- UTC date and start/end:
- Primary and DR regions:
- Incident commander:
- Independent observer:
- Application owner:
- Approved fault and abort conditions:

## Baseline
- PostgreSQL version and topology:
- Writer identity:
- Replication receive/replay LSN:
- WAL/archive and backup status:
- Application p95/p99, throughput and error rate:
- Target RPO/RTO:
- Independent ledger reference and clock uncertainty:
- Collector freshness limit and external alert destination:
- Fault removal owner and deadline:
- Transaction marker IDs and acknowledgment timestamps:

## Timeline
| UTC time | Event | Evidence | Decision |
|---|---|---|---|
| | Service disruption | | |
| | Detection and alert delivery | | |
| | Incident declaration | | |
| | Independent fence verification | | |
| | Promotion or restore milestone | | |
| | Routing and application acceptance | | |
| | Protection restored | | |

## Recovery and safety
- Original writer fenced (evidence):
- New writer identity:
- Application routes checked:
- Last contiguous verified checkpoint and evidence:
- Missing acknowledged IDs and uncertain outcomes:
- Consistency decision and reconciliation owner:
- Recovery point age in seconds versus RPO:
- Disruption to validated service in seconds versus RTO:
- Alert acknowledgment and resolution timestamps:
- Backup/archive restored:
- HA reestablished:
- Failback/quarantine evidence:

## Findings
- Gates failed or NOT VERIFIED:
- Corrective action, owner and due date:
- Retest date:
- Independent signoff:

Do not mark fencing or regional independence PASS based solely on a tabletop.
