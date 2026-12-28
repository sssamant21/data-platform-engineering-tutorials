# Chapter 089 — Cloud Cost Governance, Rightsizing and FinOps Acceptance Lab

**PostgreSQL 18 · Read-only production telemetry permitted with approval · [Partial test results](../REVIEW-081-090.md) · Acceptance pending**

## 1. Preconditions

Use a disposable PostgreSQL 18 lab for performance tests and approved read-only telemetry for existing production capacity. Obtain a redacted cloud billing export with region, currency, discounts and usage period. Do not modify production compute, storage, replicas, backups or retention during this exercise.

## 2. Baseline inventory

Run [089 capacity preflight SQL](../labs/sql/089-finops-capacity-preflight.sql) and capture timestamp, statistics reset and cluster role. Collect 30–90 days of host CPU, memory, disk latency/IOPS, peak TPS, application p95/p99, replication lag, backup and WAL metrics where available. Mark missing external data NOT VERIFIED.

Collect fresh samples for each endpoint and record stable node identity. Reject deltas across resets, restarts, role changes or decreasing counters. Count cluster-wide WAL once per node. The table ranking may scan many objects even with LIMIT. Schedule it separately on large catalogs. Reconcile hidden or excluded databases and treat incomplete statistics as unknown. The SQL cannot establish cloud charges or completed business requests.

## 3. Model three candidates

Populate [089 scenario model](../labs/finops/089-rightsizing-scenario-model.csv) for baseline, smaller compute, storage tier change and retention/index optimization. Use real prices when authorized; otherwise clearly label values as hypothetical. Include HA standby, snapshots, archive/WAL, monitoring, network and one-time migration costs.

Copy the CSV to a private working file named scenarios.csv. Keep all four scenario names. Enter six monthly billing categories, other monthly operations, one-time migration and the same positive count of successful business operations in every row. Enter zero for unchanged baseline migration and confirmed zero costs. Leave unknown costs unresolved until evidence is available. Keep credits traceable to the source bill. The calculator accepts nonnegative amounts only. If a category remains negative after reconciliation, stop and report the signed adjustment separately before making any comparison. Use monthly USD amounts and document exchange rates for conversions. Run from the repository root with Python 3.10 or newer.

```bash
python3 postgresql/labs/finops/test_rightsizing_089.py
python3 postgresql/labs/finops/rightsizing_089.py scenarios.csv
```

The [calculator](finops/rightsizing_089.py) recomputes the outputs and prints them without editing the CSV or granting approval. Copy the four derived fields into the working model and record cost per million in the memo. The [tests](finops/test_rightsizing_089.py) use the template and synthetic amounts.

For an offline exercise use two million completions per row. Set all other numeric inputs to zero except the following amounts. These examples assume the specified costs can actually be reduced.

| Scenario | Compute | Storage | Other operations | Migration | Expected monthly savings | Expected year-one net |
|---|---:|---:|---:|---:|---:|---:|
| baseline | 600 | 400 | 0 | 0 | 0 | 0 |
| smaller_compute | 450 | 400 | 50 | 300 | 100 | 900 |
| storage_tier_change | 600 | 350 | 50 | 120 | 0 | -120 |
| retention_optimization | 600 | 400 | 25 | 200 | -25 | -500 |

Confirm that only smaller_compute has a positive savings rate. Retention in this example leaves provisioned storage unchanged. Repeat with low, base and high demand in separate files, holding workload and service targets equal across candidates within each file.

## 4. Workload validation

Use the Chapter 087 controlled `pgbench` lab or a validated application replay in disposable staging. Compare candidate and baseline at the same dataset and load. Capture latency, throughput, errors, CPU, memory, I/O and replication. Do not infer production readiness from synthetic-only tests.

## 5. Storage and recovery checks

Apply Chapter 088 growth forecasting. Model 3/6/12-month used storage, WAL growth during consumer outage, maintenance scratch, archive retention and restore costs. Require explicit recovery approval before proposing any backup/replica change.

## 6. Decision memo

Complete [089 decision memo](../labs/acceptance/089-finops-decision-memo.md): economics, uncertainty, peak headroom, HA/DR, security, change window, rollback and decision. Reject scenarios that fail mandatory reliability gates regardless of cost savings.

## 7. Post-change verification tabletop

Define an observation window and one complete billing-cycle reconciliation. Document how to compare actual invoiced savings against modeled savings and how to roll back if p99, error budget, replication or RPO/RTO regresses.

Use the chapter reconciliation example to calculate the $30 invoice decrease, $130 estimated avoided spend and $80 estimated recurring net savings. Record the source of each input and explain why the three figures differ. An invoice cannot verify the hypothetical unchanged design. A tabletop exercise leaves realized savings unverified.

## 8. Acceptance

Complete [089 scorecard](../labs/acceptance/089-finops-acceptance-scorecard.csv). Do not mark actual savings PASS until measured billing evidence exists. Record NOT VERIFIED for unexecuted production change or resilience tests.

**Full lab acceptance** remains pending.

[Return to Chapter 089](../chapters/089-postgresql-cloud-cost-governance-rightsizing-and-finops-acceptance-project.md) · [Course index](../README.md)
