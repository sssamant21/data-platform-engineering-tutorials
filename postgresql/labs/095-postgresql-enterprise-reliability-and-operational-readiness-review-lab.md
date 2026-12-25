# Chapter 095 — Enterprise Reliability and Operational Readiness Review Lab

**PostgreSQL 18 · Read-only diagnostics; independent acceptance · [Partial test results](../REVIEW-091-100.md) · Acceptance pending**

## 1. Scope

Select an approved disposable PostgreSQL 18 cluster or an existing environment for read-only inspection. Record cluster, environment, owners, application, SLO, RPO/RTO and review window. No production configuration changes or fault injection are authorized by this lab.

## 2. Collect evidence

Run [095 preflight SQL](../labs/sql/095-enterprise-readiness-preflight.sql). Supplement with cloud/host CPU, memory, disk, IOPS, connection pool metrics, app p95/p99, backup inventory, isolated restore results, IAM/TLS controls, incident history and IaC configuration.

Run the SQL in a fresh connection for each approved database and endpoint. Record collector permissions, missing fields and the reviewed IaC revision. Compare a normal and a peak interval. Redact identities and use access-controlled evidence references. If the inspection times out, mark the affected checks incomplete and investigate before retrying.

## 3. Review readiness

Populate [095 readiness scorecard](../labs/acceptance/095-enterprise-readiness-scorecard.csv). Every mandatory gate needs evidence, an owner and a reviewer. Mark untested HA, restore or security controls NOT VERIFIED rather than PASS.

For this offline exercise use `YYYY-MM-DDTHH:MM:SS` followed by `Z` or `+00:00`. Optional fractional seconds use a decimal point and one to six digits before the zone. Preserve the original evidence if it has finer precision. Resolve precision and clock uncertainty before deciding a borderline result. In particular, rounding a collection time down could make future evidence appear valid.

Work on a private copy. Supply an accountable owner and a different independent reviewer for each row. Use explicit UTC timestamps. Collection may equal review time. Expiry must be later than review time. Keep the repository template unchanged alongside the checker. Preserve each gate ID, domain, mandatory flag and expected outcome in the assessment copy. Supply real references and identities. Placeholders such as TBD or N/A block the structural check.

From the repository root, run the [offline checker](acceptance/check_orr_095.py) and [tests](acceptance/test_orr_095.py) with Python 3.10 or newer.

```bash
python3 postgresql/labs/acceptance/test_orr_095.py
python3 postgresql/labs/acceptance/check_orr_095.py postgresql/labs/acceptance/095-enterprise-readiness-scorecard.csv 2026-12-23T12:00:00Z v1
```

The blank template must exit 1 with 19 blockers. For a review, replace the path, illustrative review time and revision with your actual inputs. A zero exit confirms structural checks only. Verify the evidence, control descriptions, reviewer authority, risk register and signatures manually. Any incomplete or failed run blocks approval.

## 4. Simulate the ORR meeting

Review capacity pressure, failed backup, replica lag, unbounded WAL slot, certificate expiration, connection exhaustion and regional failure as tabletop scenarios. Identify paging owner, rollback, recovery and customer communication.

## 5. Register risks

For each gap complete [095 risk register](../labs/acceptance/095-enterprise-risk-register.csv), including severity, impact, remediation, deadline, compensating controls and retest.

The supplied RISK-001 is a fictional missing restore test mapped to ORR08. Replace it with actual findings in the working copy. Verify a fresh isolated restore before closing that gap. A planned drill or a manager's exception cannot clear it.

## 6. Decide

Complete [095 decision record](../labs/acceptance/095-enterprise-readiness-decision-record.md). NO-GO when a mandatory gate fails or lacks evidence. CONDITIONAL GO is only for explicitly approved noncritical risks.

### Meeting exercise

Assume all unmentioned checks have current, independently reviewed evidence.

| Case | Decision | Reason |
|---|---|---|
| Backup completed but no isolated restore | NO-GO | ORR08 is unverified |
| Every row passes the checker but the service changed regions after the drill | NO-GO | Revalidate affected recovery and dependency evidence |
| A noncritical diagram label is outdated, with approved temporary errata, owner, expiry and retest date | CONDITIONAL GO | Topology and all mandatory controls remain verified |
| All findings closed, evidence current and required approvals recorded | GO | Preserve the signed decision and schedule review |

## 7. Acceptance

Obtain independent DBRE, SRE, application, security and business review. Do not claim production readiness solely from a disposable lab or checklist.

**Full exercise acceptance remains pending.**

[Return to Chapter 095](../chapters/095-postgresql-enterprise-reliability-and-operational-readiness-review.md) · [Course index](../README.md)
