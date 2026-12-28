# Chapter 089 — PostgreSQL Cloud Cost Governance, Rightsizing and FinOps Acceptance Project

**Track:** PostgreSQL DBRE/SRE | **Baseline:** PostgreSQL 18 | **Status:** [Partial test results](../REVIEW-081-090.md) · Acceptance pending

## 1. Mission

Deliver an auditable PostgreSQL FinOps decision integrating [Chapter 086 — Capacity and Cost Forecasting](086-postgresql-capacity-forecasting-cost-optimization-and-finops.md), [Chapter 087 — Performance Baselines and Stress Testing](087-postgresql-workload-forecasting-performance-baselines-and-capacity-stress-testing.md) and [Chapter 088 — Storage Retention](088-postgresql-storage-growth-retention-and-lifecycle-optimization.md).

**Acceptance rule:** a cheaper option is rejected if it violates approved application SLOs, HA capacity, RPO/RTO, security, or recoverability.

## 2. Operating model and ownership

FinOps governance requires shared accountability among DBRE, SRE, application engineering, platform/cloud engineering, finance, security and data governance.

| Role | Responsibility | Evidence |
|---|---|---|
| DBRE | Query workload, database capacity, replication, storage | SQL baseline, sizing assessment |
| SRE | SLOs, error budget, incident risk, change and rollback | Dashboard, acceptance record |
| Cloud/platform | Instance/storage tiers, provider limits, IaC | Terraform plan, pricing inputs |
| Finance/FinOps | Cost allocation, savings validation, unit economics | Billing export, allocation |
| Application owner | Demand forecast, smoke tests, traffic growth | Load test and approval |
| Data governance | Retention, holds, recovery obligations | Policy and retention signoff |

Assign an owner for each cost driver and ensure tags/labels map resources to environment, service, owner, business unit and cost center. Never publish sensitive account identifiers in public Git repositories.

## 3. Cost inventory and allocation

Capture current billing by resource and month:

- Primary and standby compute hours, instance class, pricing model, reserved/committed utilization.
- Provisioned storage GiB-month, IOPS/throughput charges, burst credits and autoscaling limits.
- Snapshots, backups, archived WAL, cross-region copies and restore/test storage.
- Network egress, cross-AZ/region replication, monitoring, logs, support and licensing.
- Idle nonproduction resources, orphaned snapshots and unused provisioned capacity.

Cloud prices vary by provider, region, billing model, tier and contract. **Do not invent prices**; record actual provider billing source, date, currency, effective discounts and tax treatment.

For shared infrastructure, allocate each line once. If a $300 shared monitoring bill is split 60/40 by measured usage, assign $180 and $120. Reconcile allocated plus unassigned amounts to the source bill. Record the allocation rule, exclusions, credits and rounding. Reconcile credits against the charges they offset before using the nonnegative input model. If a net category remains negative, preserve the signed amounts in a separate reconciliation and use a model that supports them. Replacing a credit with zero inflates cost. A lower internal allocation can shift spend to another team while the organization pays the same total. Check whether unused committed capacity can actually be reassigned or retired.

## 4. Baseline and workload capacity

Measure 30–90 days of usage when available, including peaks and seasonal events. Correlate business throughput with CPU, memory, cache, connection pools, p95/p99 latency, disk IOPS/latency, WAL bytes, replication lag, backup time and disk headroom.

Use `pg_stat_database`, `pg_stat_wal`, `pg_stat_user_tables` and `pg_stat_replication` as database inputs; obtain host metrics and billing externally. Use timestamped deltas for cumulative counters such as WAL bytes only across uninterrupted collection windows. Report gauges such as current connections directly. Treat live and dead tuple counts as estimates.

```text
Cost per 1M successful transactions =
 (fully allocated monthly PostgreSQL operating cost /
  successful monthly business transactions) × 1,000,000
```

Use an application completion event keyed by business operation ID. Count a successful retry once and retain the cost of all attempts. One order may commit multiple PostgreSQL transactions. Background work and other services can commit too. Never substitute pg_stat_database.xact_commit for successful orders. With zero completions the unit cost is undefined. Keep the workload mix, service boundary and reporting window consistent.

## 5. Rightsizing candidates

| Candidate | Potential benefit | Mandatory validation |
|---|---|---|
| Smaller compute class | Lower compute charge | Peak CPU, memory, query p99, pool queue |
| Different storage tier | Lower storage/IOPS bill | Latency, throughput, WAL/checkpoint bursts |
| Index/retention optimization | Less storage and write amplification | Query plans, legal hold, backup restore |
| Pooling / workload scheduling | Higher useful concurrency | Pool wait, transaction semantics, batch SLO |
| Reserved/committed spend | Better effective unit price | Utilization forecast, contract lock-in |
| Nonprod scheduling | Lower idle compute | Startup readiness, dependencies, exceptions |
| Replica topology change | Potential cost reduction | HA/RPO/RTO; usually higher risk |

Do not propose deleting production replicas, weakening backup retention, disabling audit/security controls or dropping replication slots purely for cost savings without a separately approved risk decision.

## 6. Scenario economics

For a steady workload with an immediate cutover, include every recurring charge once in each option. Put incremental staffing or licensing outside the six Chapter 086 billing categories in other operations only when those costs are absent elsewhere.

```text
Monthly TCO = compute + storage + IOPS/throughput + backup/WAL
            + network + monitoring/support + other operations
Net monthly savings = baseline monthly TCO - candidate monthly TCO
Net first-year benefit = 12 × net monthly savings - one-time migration cost
Simple payback months = one-time migration cost / net monthly savings
```

Payback applies only to positive net savings. Zero transition cost gives immediate payback when savings are positive. For staged changes use monthly cash flows including dual running, migration and commitment expiry. Identify when cumulative savings cover transition costs.

### Worked example with synthetic USD amounts

A $1,000 monthly baseline includes $600 compute and $400 storage. Moving to $450 compute saves $150 on the provider bill. An extra $50 monthly operating expense leaves $100 net savings. With $300 migration cost, payback is three months and first-year benefit is $900. At two million completed operations per month, cost per million falls from $500 to $450. If the smaller instance misses p99, reject it even with these savings.

Treat discounts, reservations, amortization, one-time engineering cost and uncertainty explicitly. A storage tier change can shift spend between GiB and provisioned IOPS; compare the **full bill**.

## 7. Reliability gates

**Gate A — Performance:** representative peak and burst load passes p95/p99, throughput, error and timeout thresholds.

**Gate B — HA/DR:** surviving nodes can absorb load; replication lag, archive, backup and tested restore meet RPO/RTO.

**Gate C — Storage:** growth and maintenance scratch space fit within disk headroom and scaling lead time; WAL/slots cannot exhaust disk under credible outage scenarios.

**Gate D — Operations:** monitoring, alerting, on-call runbook, rollback and IaC state are complete.

**Gate E — Governance:** cost allocation, security, retention, approvals and finance assumptions are recorded.

A single-node `pgbench` pass is insufficient for production HA acceptance.

## 8. Rollout and rollback

1. Collect baseline metrics, invoices, IaC state and business forecast.
2. Model low/base/high scenarios and compare options at identical workload.
3. Test on staging with representative data, peak load and maintenance overlap.
4. Review change window, failover/fencing, backup and rollback.
5. Deploy one change at a time through approved IaC/provider controls.
6. Verify application SLOs, replica catch-up, WAL/backup health and actual bill.
7. If a gate fails, revert through the authoritative controller or invoke documented recovery.
8. Reconcile forecast versus actual cost after a complete billing cycle.

Some cloud volume downgrades or instance migrations require replacement/copy, not in-place rollback. Document the actual provider limitation and data synchronization boundary.

### Reconcile the first complete billing cycle

Keep the original forecast. Compare the actual bill with the estimated cost of the unchanged design at the same observed demand, period length and pricing terms. Separate volume, rate, credits, allocation and architecture effects. Report the raw invoice delta separately. For example, if the previous invoice was $1,000, the unchanged design would now cost $1,100 and the new invoice is $970, the bill fell $30. Estimated avoided spend is $130. Subtract $50 incremental monthly operations to estimate $80 net benefit versus the forecast of $100. Investigate the $20 shortfall. The unchanged design is an estimate even after an invoice arrives.

## 9. Anti-patterns and incident risks

- Downsizing from average CPU alone: ignores burst and memory/cache pressure.
- Counting logical VACUUM free space as a reduction in cloud provisioned storage: charges may not change.
- Ignoring WAL archive/slots: disk fills during CDC or standby outage.
- Removing indexes based only on low scan counts: statistics reset and seasonal queries can mislead.
- Reducing backups or replicas without recovery testing: hidden RPO/RTO failure.
- Comparing costs across different SLO or workload conditions: invalid savings estimate.
- Treating a cost spreadsheet as evidence of achieved savings: actual invoices must confirm.

## 10. Lab and acceptance

Reject incomplete CSV exports, including unterminated quoted fields. Reconcile the source period and row counts with the billing export before using any calculated savings. A syntactically valid file can still omit charges.

Use [089 FinOps capstone lab](../labs/089-postgresql-cloud-cost-governance-rightsizing-and-finops-acceptance-project-lab.md), [read-only SQL](../labs/sql/089-finops-capacity-preflight.sql), [scenario model](../labs/finops/089-rightsizing-scenario-model.csv), [acceptance scorecard](../labs/acceptance/089-finops-acceptance-scorecard.csv), and [decision memo template](../labs/acceptance/089-finops-decision-memo.md).

**PASS requires:** documented billing inputs, reproducible scenario calculations, peak-load validation, HA/DR acceptance, storage/WAL headroom, approved change/rollback, independent signoff and post-billing savings verification. Full lab acceptance remains pending.

### Decision sequence

Require FIN01–11 and FIN14–15 before recommending rollout. A failed reliability gate rejects the option. Missing evidence defers the decision. A separate approved change is required for execution. Check FIN16 after the change, reconcile FIN12 after a complete cycle, then complete FIN13 only after independent review of all other gates. Keep rejected and deferred options in the record.

## References

- <https://www.finops.org/framework/capabilities/unit-economics/>
- <https://www.finops.org/framework/capabilities/allocation/>

- <https://www.postgresql.org/docs/18/monitoring-stats.html>
- <https://www.postgresql.org/docs/18/pgbench.html>
- <https://www.postgresql.org/docs/18/diskusage.html>
- <https://www.postgresql.org/docs/18/warm-standby.html>
- <https://www.postgresql.org/docs/18/routine-vacuuming.html>

[Previous · 088](088-postgresql-storage-growth-retention-and-lifecycle-optimization.md) · [Course index](../README.md) · [Lab 089](../labs/089-postgresql-cloud-cost-governance-rightsizing-and-finops-acceptance-project-lab.md) · [Next · 090 — PostgreSQL Multi-Region Architecture, Geo-Replication and Disaster Recovery Design](090-postgresql-multi-region-architecture-geo-replication-and-disaster-recovery-design.md)
