# Chapter 099 — Enterprise Reliability Engineering and Operational Acceptance Lab

**PostgreSQL 18 · Read-only preflight and controlled test environment · Service acceptance pending**

## 1. Scope and roles

Identify service, environment, application, PostgreSQL version, topology, SLO, RPO/RTO, owners, reviewers and approved test window. Use a disposable cluster for fault injection. Never perform destructive recovery exercises against production without a separate approved change.

## 2. Baseline

Run [099 preflight SQL](../labs/sql/099-enterprise-reliability-preflight.sql). From the repository root, use an approved service profile with verified endpoint identity, protected credentials and a dedicated non-superuser with effective pg_monitor privileges. Verify the target independently before collecting. Keep output in restricted storage.

```sh
psql -X -w -v ON_ERROR_STOP=1 -d "service=rel099 connect_timeout=5" -f postgresql/labs/sql/099-enterprise-reliability-preflight.sql
```

Require exit code zero and the final PREFLIGHT_COMPLETE marker. Discard partial results. Enforce a separate process deadline for network stalls. The script checks major version and monitoring privileges, runs read-only in UTC and rolls back. A successful run proves collection only. Empty replication views need topology context. The recovery flag cannot prove fencing, and ssl enabled cannot prove a specific client used TLS.

Record the returned server_ip, server_port and server_start. Use the independent inventory for local sockets where the address can be NULL. For WAL bytes per second, use wal_sample_utc from each run. Subtract two wal_bytes samples from separate runs on the same instance and divide by elapsed seconds. Reject intervals spanning resets, restarts, failovers or decreasing counters. Table tuple counts are estimates. Redact database identifiers before sharing.

Capture application p95/p99, error rate, throughput, cloud/host CPU and disk IOPS, pooler connections, WAL, backup age and restore-test evidence.

## 3. Execute approved tests

Before testing, freeze the service configuration, thresholds, observation window, evidence expiry and abort criteria. Record approval and run ID for each scenario. Stop on unexpected routing, uncertain isolation or a breached safety limit. Escalate through incident command and follow the approved rollback plan.

Populate [099 scenario matrix](../labs/acceptance/099-reliability-test-matrix.csv). Run representative load, HA fencing/failover, isolated PITR restore, alert routing, incident response and Chapter 098 read-only collector negative tests. Tabletop-only scenarios must be marked as such.

## 4. Validate safety

Require independently confirmed fencing before promotion and exactly one writer at application acceptance. Verify routing, durable transaction markers, application recovery, no duplicate/missing business transactions, backup continuity and data access controls. Do not claim RPO/RTO if not measured.

## 5. Score and remediate

Record the same scope_id on each scenario and its gates. Map scenario IDs to gates using the matrix. Both T005 and T010 contribute to REL10. Passing a regional timing test alone leaves the business reconciliation requirement open. Record each actual value against its approved limit, with a restricted evidence reference. Every linked scenario must pass for the same scope. Review REL01, REL14, REL15 and REL16 directly against the contract, rollback and drift evidence, findings and signatures. Replace the illustrative F001 row with actual findings.

Complete [099 scorecard](../labs/acceptance/099-enterprise-reliability-scorecard.csv) with evidence and reviewer. Enter each failed or unknown control in [099 remediation register](../labs/acceptance/099-reliability-remediation-register.csv).

## 6. Decide and hand off

Complete [099 decision memo](../labs/acceptance/099-operational-acceptance-decision.md). Apply Chapter 099 section 6. Rehearse three decisions on copies. An untested restore must block approval. All gates passed with one fully controlled minor exception permits CONDITIONAL GO. After verified closure and renewed signoff, expect GO. Schedule independent re-review.

**Local verification on PostgreSQL 18.7** — The revised preflight completed on the source, streaming standby, paused restore and isolated recovered instance. A superuser, a login without monitoring privileges and a session using SET ROLE each failed without a completion marker. The [test record](../REVIEW-091-100.md) covers one host. Service exercises and independent operational acceptance remain pending.

[Return to Chapter 099](../chapters/099-postgresql-enterprise-reliability-engineering-and-operational-acceptance-project.md) · [Course index](../README.md)
