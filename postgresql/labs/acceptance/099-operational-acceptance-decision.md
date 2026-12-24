# Chapter 099 — Enterprise Reliability Operational Acceptance

**Status:** NOT REVIEWED

Default to NO-GO until all 16 mandatory gates have current PASS evidence and required signatures. Use the decision rules in Chapter 099 section 6.

## Service scope

- Frozen scorecard version, scope ID and scenario run IDs:
- Observation window and evidence expiry (UTC):
- Service, cluster, environment, PostgreSQL version:
- Application and business owner:
- DBRE, SRE, platform, security owners:
- Review UTC date:
- Approved SLO and error budget:
- Approved RPO/RTO:
- Workload and capacity envelope:

## Evidence inventory
- Architecture / IaC:
- Application SLO and load test:
- Capacity forecast:
- HA/fencing and failover:
- Backup/WAL and isolated PITR restore:
- Regional DR and measured RPO/RTO:
- Security/access review:
- Data integrity:
- Monitoring and paging:
- Incident command and RCA:
- Reliability collector and negative tests:
- Risk register and corrective-action retest:

## Mandatory gate results

Include REL01–REL16 exactly once each. Attach the reviewed scorecard and register.

| Gate ID | Result | Evidence | Reviewer |
|---|---|---|---|
| | | | |

## Decision
- GO / CONDITIONAL GO / NO-GO:
- Reason:
- Mandatory controls not verified:
- Noncritical exceptions and compensating controls:
- Finding IDs, exception approvals, owners, due dates, expiry and retest UTC:
- Re-review date:
- DBRE signoff:
- SRE signoff:
- Application signoff:
- Security signoff:
- Business signoff:
- Independent reviewer identity, signature and UTC time:
- Decision authority and decision UTC time:

GO requires current evidence and PASS for every mandatory gate. Do not mark missing or unexecuted tests PASS.
