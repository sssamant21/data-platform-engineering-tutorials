# Chapter 086 — Capacity Forecasting, Cost Optimization and FinOps Lab

**PostgreSQL 18 · Read-only capacity inspection · [Partial test results](../REVIEW-081-090.md) · Acceptance pending**

## 1. Scope and safety

Use a disposable PostgreSQL 18 instance or read-only approved production telemetry. This lab does not change production capacity, replication, backups, retention or cloud billing settings. Collect cloud/OS metrics and provider prices through authorized monitoring/billing sources; SQL cannot supply them.

## 2. Capture time-series evidence

Run [086 capacity SQL](../labs/sql/086-capacity-inspect.sql) at two or more known UTC timestamps. Record stats reset times and distinguish cumulative counters from rates. Collect 30–90 days of peak CPU, memory, disk, IOPS, latency, WAL, connections, replication and backup metrics if available. If historical data is unavailable, mark trend gates NOT VERIFIED.

## 3. Storage forecast

Use the starting used TiB, monthly growth and usable capacity to compute linear and compound forecasts for 3/6/12 months. Include 15–30% **scenario** headroom as an assumption, not a universal target. Test high-growth cases for new tenants, bulk imports and index rebuild scratch space.

Run the [calculator](finops/capacity_086.py) and [tests](finops/test_capacity_086.py) from the repository root with Python 3.10 or newer.

```bash
python3 postgresql/labs/finops/capacity_086.py
python3 postgresql/labs/finops/test_capacity_086.py
```

The linear examples add 0.08, 0.16 and 0.24 TiB per month. The compound examples use 4%, 8% and 12% monthly growth. Both start at 2 TiB with a 3.2 TiB usable limit. Confirm the base linear case reaches the limit at month eight and the compound base at month seven. Month zero means the reserve is already breached or exactly reached. Record a delivery deadline for the earliest plausible breach.

## 4. WAL and recovery headroom

Measure WAL generation over a known interval using counter deltas or LSN differences, accounting for stats resets and role changes. Estimate slot retention during 1h/4h/24h consumer outages. Check archive/replica health and identify the disk-exhaustion threshold.

Run each sample in a fresh transaction. Reject mismatched node identities, restarts, promotions, changed reset timestamps, counter decreases and nonpositive elapsed time. Compute the change in wal_bytes divided by elapsed seconds on the same primary. LSN distance measures WAL address movement and can differ from record bytes due to padding or segment switches.

At 10 GiB per hour the illustrative additional WAL is 10, 40 and 240 GiB respectively. If 80 GiB of usable space remains after reserves and all new WAL accumulates, the runway is eight hours with no other growth. Compare this with slot loss risk and escalation time. Use peak rates for incident planning.

## 5. Compute and memory

Compare peak vs sustained CPU, memory, active sessions, pooler queue, temporary file activity and disk read latency. Do not recommend a downsize solely from average CPU utilization.

## 6. FinOps scenarios

Populate [086 cost model](../labs/finops/086-capacity-cost-model.csv) with **real** provider prices and usage, or clearly label illustrative estimates. Compare baseline, compute rightsizing, storage tier change and retention optimization. Include HA replicas, backup/WAL storage, cross-region traffic and one-time migration cost.

Copy the CSV locally as `scenarios.csv`. Keep one header per field and the same column count in every row. Supply six recurring USD amounts and the one-time amount for every row. Use zero only for confirmed zero costs, including migration for the unchanged baseline. Keep source date, region, billing reference, assumptions and approval evidence separately from the numeric fields.

```bash
python3 postgresql/labs/finops/capacity_086.py scenarios.csv
```

The script prints the forecast examples followed by the cost comparison. It ignores existing derived columns. Transcribe the totals and savings into your working copy. Record first-year net savings and payback in notes. Nonpositive savings produce N/A for payback. No output changes the verification flags.

## 7. Decision and acceptance

For each option record monthly savings, implementation effort, confidence, risk, application SLO, RPO/RTO, rollback and owner. Complete [086 scorecard](../labs/acceptance/086-capacity-finops-scorecard.csv). Reject any scenario that compromises recovery or cannot demonstrate sufficient peak headroom.

**Full lab acceptance** remains pending; no live cost or performance claims are validated.

[Return to Chapter 086](../chapters/086-postgresql-capacity-forecasting-cost-optimization-and-finops.md) · [Course index](../README.md)
