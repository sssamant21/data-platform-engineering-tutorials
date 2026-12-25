# Chapter 094 — DR Capstone Evidence Record

**Status:** NOT EXECUTED

## Governance
- Exercise ID, SIM scenario, evidence mode, date and ticket:
- Fault removal owner, hard deadline and independent management path:
- Incident commander and independent observer:
- DBRE, SRE, application and security owners:
- Primary and DR region:
- Approved RPO/RTO:
- Application SLO and peak load:
- Scope, abort limits and rollback:

## Topology and baseline
- PostgreSQL 18 versions and role identity:
- Primary/standby WAL LSN and timeline:
- Replication slots and archive health:
- Backup generation and isolated restore proof:
- Application baseline and transaction markers:

## Incident timeline
| UTC timestamp | Event | Action/decision | Evidence |
|---|---|---|---|
| | Fault injected | | |
| | Service disrupted | | |
| | Alert received | | |
| | Incident declared | | |
| | Fence independently confirmed | | |
| | Recovery operation requested | | |
| | Outcome and timeline confirmed | | |
| | Application accepted | | |
| | Protection restored | | |

## Safety and recovery
- Original writer fenced independently:
- Direct and pooled old-writer paths rejected:
- Controller term, fence freshness and restart protection:
- Promotion or restore method, unique operation ID and outcome:
- PITR target, pause state, earlier and later marker checks:
- New writer identity:
- Independent ledger, last contiguous checkpoint and clock uncertainty:
- Missing acknowledged IDs, ambiguous outcomes and disposition:
- Earliest and latest plausible recovery point age after clock uncertainty:
- Recovery point age in seconds versus RPO:
- Service disruption to acceptance in seconds versus RTO:
- Detection, fencing and restore intervals separately:
- Application read/write and p95/p99:
- Backup and replica protection restored:
- Former primary quarantined and rejoined as standby:

## Decision
- Separate return switchover evidence:
- Scenario outcome versus expected behavior:
- Mandatory CAP gates failed or NOT VERIFIED:
- Corrective actions with owners and deadlines:
- Independent signoff:
- Final status: PASS / CONDITIONAL / FAIL / NOT VERIFIED

Do not infer production regional resilience from a single-host simulation.
