# Chapter 099 — PostgreSQL Enterprise Reliability Engineering and Operational Acceptance Project

**Track:** PostgreSQL DBRE/SRE | **Baseline:** PostgreSQL 18 | **Status:** Preflight tested on PostgreSQL 18.7. Operational acceptance pending.

## 1. Capstone objective

Integrate enterprise operational readiness ([Chapter 095](095-postgresql-enterprise-reliability-and-operational-readiness-review.md)), incident command ([Chapter 096](096-postgresql-enterprise-incident-response-escalation-and-operational-command.md)), RCA and corrective actions ([Chapter 097](097-postgresql-production-incident-simulation-root-cause-analysis-and-corrective-actions.md)), and continuous validation ([Chapter 098](098-postgresql-reliability-automation-continuous-validation-and-operational-excellence.md)) into one independent reliability acceptance review.

**Outcome:** an evidence-backed GO, CONDITIONAL GO or NO-GO decision for a precisely scoped PostgreSQL service. Publishing artifacts is not proof of a passed production acceptance exercise.

## 2. Service contract and decision rights

Record environment, service owners, PostgreSQL version, architecture, workload, critical transactions, data classification, on-call, application SLOs, RPO/RTO, capacity envelope and approved change windows. Assign DBRE, SRE, application, security, business and independent acceptance reviewers.

**Mandatory safety controls cannot be waived by a conditional approval.** Unverified data integrity, restore recoverability, single-writer fencing, critical security or SLO gates result in NO-GO until evidence exists.

## 3. Reliability architecture

```text
Application + Pooler -> Active PostgreSQL writer -> HA replicas
            |                     |
       Business SLIs        WAL + backups -> isolated restore
            |                     |
       Independent telemetry and alerting
            |                     |
    Incident command / runbooks / change management
            |                     |
      ORR + risk register + continuous validation
            |                     |
        Independent acceptance board
```

A single-host disposable lab validates workflow only; it cannot demonstrate cross-zone or cross-region resilience.

## 4. Acceptance dimensions

| Domain | Required demonstration | Source |
|---|---|---|
| Service SLO | Measured success rate, latency, errors, error budget | Application and pooler metrics |
| Performance | Representative peak and burst tests, p95/p99 | Load-test evidence |
| Capacity | CPU, RAM, IOPS, disk, WAL, connections and forecast | Cloud/host and PostgreSQL telemetry |
| Availability | Failure detection, fencing, controlled failover, app reconnection | HA drill |
| Backup/PITR | Independent backup/WAL, isolated restore, data verification | Recovery logs |
| Disaster recovery | Regional isolation, app routing, measured RPO/RTO | DR exercise |
| Security | TLS, privileges, IAM/KMS, audit, secrets and patching | Security review |
| Data integrity | Transaction marker, consistency and CDC reconciliation | Business assertions |
| Observability | Tested paging, SLO dashboard, diagnostic access | Monitoring exercise |
| Incident response | IC, timeline, escalation, mitigation, application acceptance | Incident simulation |
| Operational automation | Read-only collection, fail-closed errors, drift checks | Collector run and negative tests |
| Governance | Owners, runbooks, corrective action review, rollback, signoff | ORR decision record |

## 5. Project phases

### Phase 1 — Inventory and baseline

Collect service topology, application dependencies, current SLO/RPO/RTO, approved operating envelope, risk register and latest change history. Run [099 read-only preflight SQL](../labs/sql/099-enterprise-reliability-preflight.sql). Use cloud, application and monitoring data to fill gaps SQL cannot see.

The preflight requires the login to be the current role, rejects superusers and checks effective pg_monitor privileges. Match the observed address, port, server start and database against independent inventory. Use the WAL sample timestamps to measure elapsed time. An address alone can be reused after failover.

### Phase 2 — Load and saturation acceptance

Run approved representative traffic against a nonproduction environment. Measure throughput, p95/p99, errors, connection pool wait, WAL generation, storage latency and headroom. Evaluate behavior with one replica unavailable and during maintenance. Avoid applying synthetic benchmark results directly to production SLO claims.

### Phase 3 — HA and recovery acceptance

Allow at most one writer throughout the drill. A temporary period with zero writers is safe for consistency but counts toward downtime. Before promotion, require independent confirmation that the old primary cannot accept writes or restart as writer. A failed connection alone proves neither. Stop if fencing is uncertain. After promotion verify exactly one writer, client routing, a committed application write and readback, and continued exclusion of the former primary. Rejoin it only through the approved standby rebuild or rewind procedure.

Verify independent backup and WAL continuity in an isolated restore. Check markers read-only at a confirmed paused recovery target. Test writes only after recovery ends on the isolated copy, with external integrations disabled.

For regional DR, compare the disruption time with the last contiguous recovered checkpoint from an independent record of acknowledged commits. Measure elapsed time from disruption to validated application restoration. Compare both durations with approved RPO and RTO, then reconcile missing, duplicate and inconsistent transactions separately. Missing timestamps, clock uncertainty that affects the verdict or incomplete reconciliation leave the affected gate UNKNOWN.

For example, a verified checkpoint at 11:59:45 UTC, disruption at 12:00:00 and validated service at 12:08:00 on the same day give a 15-second recovery point gap and eight minutes of downtime. Both meet targets of 30 seconds and ten minutes. An unexplained missing critical payment still blocks acceptance.

### Phase 4 — Security and data safety

Verify least privilege, TLS, secrets management, patch support, audit access, encryption and data classification. Reconcile critical application transactions before and after recovery.

### Phase 5 — Incident and automation acceptance

Rehearse the Chapter 096/097 incident command and RCA flow, then run Chapter 098 evidence automation. Inject only approved disposable failures such as invalid credentials and unreachable hosts to prove automation fails closed. Verify alerts reach correct owners.

### Phase 6 — Risk closure and board decision

Aggregate all mandatory controls into [099 scorecard](../labs/acceptance/099-enterprise-reliability-scorecard.csv). Track gaps in [099 remediation register](../labs/acceptance/099-reliability-remediation-register.csv). Publish [099 acceptance memo](../labs/acceptance/099-operational-acceptance-decision.md) with explicit signoffs.

## 6. Acceptance logic

Apply these rules in order to a frozen copy of the scorecard.

1. **NO-GO** if any of REL01–REL16 is missing, duplicated or lacks a current, independently reviewed PASS. This includes FAIL, UNKNOWN, PENDING, NOT VERIFIED, stale results, scope mismatches and tabletop substitutes for required exercises. Missing approvals and unresolved critical findings also block acceptance.
2. **CONDITIONAL GO** only if every mandatory gate passes and every remaining finding is noncritical, with documented approval, compensating control, accountable owner, due date, expiry and scheduled retest. Otherwise record NO-GO. Reopen the decision at expiry or material change.
3. **GO** when all gates pass and no findings remain open. Close a corrective action only after independent review of repeat-test evidence.

Freeze the evidence before collecting REL16 signatures. The independent reviewer must be distinct from the operator. Record the decision after signatures and repeat review if the evidence changes.

If application SLO or data correctness cannot be measured, the project cannot be accepted as production ready.

## 7. Evidence standards

Each gate needs a source, UTC observation time, expected result, actual result, environment, reviewer and retest date. Store credentials and sensitive data only in approved secure systems; public GitHub files should contain templates or sanitized examples. Separate tabletop outcomes from real runtime exercise results.

## 8. Risk scenarios and decisions

- Replication healthy but PITR restore untested: **NO-GO**.
- Backup completed but encryption key inaccessible: **NO-GO**.
- Primary failure with ambiguous fencing: **STOP/NO-GO**.
- Application p99 above SLO under DR load: **NO-GO**.
- Monitoring misses backup failures: **NO-GO** until detection corrected.
- A minor formatting issue may qualify for CONDITIONAL GO under all conditions in section 6.
- Corrective action marked complete without repeat-test evidence: remains OPEN.

## 9. Lab and final handoff

Follow [Chapter 099 lab](../labs/099-postgresql-enterprise-reliability-engineering-and-operational-acceptance-project-lab.md). The final package includes SQL evidence, a test scenario matrix, acceptance scorecard, remediation register and decision memo. Maintain an operating cadence for weekly reliability review, monthly risk closure, scheduled restore drills and periodic HA/DR exercises.

**Local verification on PostgreSQL 18.7** — The revised preflight completed on the source, streaming standby, paused restore and isolated recovered instance. A superuser, a login without monitoring privileges and a session using SET ROLE each failed without a completion marker. The [test record](../REVIEW-091-100.md) covers one host. Service exercises and independent operational acceptance remain pending.

## References

- <https://www.postgresql.org/docs/18/view-pg-roles.html>
- <https://www.postgresql.org/docs/18/predefined-roles.html>
- <https://www.postgresql.org/docs/18/functions-info.html>

- <https://www.postgresql.org/docs/18/monitoring-stats.html>
- <https://www.postgresql.org/docs/18/high-availability.html>
- <https://www.postgresql.org/docs/18/continuous-archiving.html>
- <https://www.postgresql.org/docs/18/warm-standby-failover.html>
- <https://www.postgresql.org/docs/18/runtime-config-client.html>
- <https://www.postgresql.org/docs/18/client-authentication.html>

[Previous · 098](098-postgresql-reliability-automation-continuous-validation-and-operational-excellence.md) · [Course index](../README.md) · [Lab 099](../labs/099-postgresql-enterprise-reliability-engineering-and-operational-acceptance-project-lab.md) · [Next · 100 — PostgreSQL End-to-End Production Reliability and Recovery Final Capstone](100-postgresql-end-to-end-production-reliability-and-recovery-final-capstone.md)
