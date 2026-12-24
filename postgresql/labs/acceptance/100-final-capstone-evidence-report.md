# Chapter 100 — Final Capstone Evidence Report

**Status:** NOT EXECUTED

## Service and exercise

- Scope ID, run ID, matrix version, evidence location and expiry:
- Exercise mode, clock source, uncertainty and abort limits:
- Service, cluster, environment, PostgreSQL version:
- Primary / DR topology and independent failure domains:
- Business, application, DBRE and SRE owners:
- Approved change and fault scope:
- Incident commander and independent observer:
- UTC exercise start/end:
- Approved SLO, RPO and RTO:

## Baseline evidence
- Architecture and IaC revision:
- Application p95/p99, throughput, error rate:
- CPU, RAM, IOPS, disk, WAL, connection pool:
- Replication, slots and WAL archive:
- Backup and restore history:
- Security and monitoring controls:

## Incident and recovery timeline
| UTC | Event | Evidence | Owner | Decision |
|---|---|---|---|---|
| | | | | |

## Recovery acceptance
- Old writer fenced independently:
- New authoritative writer:
- Single-writer and routing verification:
- Recovery method and backup/WAL chain:
- PITR target, timeline, pause state, included and excluded IDs, post-recovery commit:
- Independent ledger, last contiguous checkpoint and missing or duplicate IDs:
- Fault, detection, alert dispatch, acknowledgement and disruption UTC:
- Validated application restoration UTC and observation window:
- Recovery point gap vs RPO / UNKNOWN:
- Recovery duration vs RTO / UNKNOWN:
- Application transaction and data reconciliation:
- Application SLO after recovery:
- Replica, backup and archive protection restored:
- Former primary quarantine/rejoin:

## RCA, automation and governance
- Confirmed trigger, mechanism and contributing conditions:
- Detection and response gaps:
- Finding IDs, severity, corrective actions, owners, deadlines, retest evidence and reviewer:
- Automated collector and negative test evidence:
- Unverified mandatory gates:
- Independent review and signoff:

Keep credentials, secrets and customer data out of public evidence.
