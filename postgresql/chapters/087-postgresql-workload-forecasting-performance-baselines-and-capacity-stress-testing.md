# Chapter 087 — PostgreSQL Workload Forecasting, Performance Baselines and Capacity Stress Testing

**Track:** PostgreSQL DBRE/SRE | **Baseline:** PostgreSQL 18 | **Status:** [Partial test results](../REVIEW-081-090.md) · Acceptance pending

## 1. Mission

Convert [Chapter 086 — Capacity Forecasting and FinOps](086-postgresql-capacity-forecasting-cost-optimization-and-finops.md) into evidence-backed workload limits and scale decisions. Establish a repeatable performance baseline, test realistic peak scenarios, find the saturation knee, and define safe operating headroom.

**The usable capacity ceiling is the highest workload that still satisfies application SLOs and recovery constraints**, not the highest transactions per second a benchmark can produce.

## 2. Characterize the workload

Inventory workload by business operation, not only SQL statement:

| Dimension | Examples | Why it matters |
|---|---|---|
| Transaction mix | Read-only, read-write, bulk ingest, reporting | CPU, lock and WAL demand |
| Arrival pattern | Steady, diurnal, burst, batch overlap | Queueing and peak saturation |
| Concurrency | Clients, pool size, active backends | Contention and memory |
| Data shape | Hot set, table/index size, skew, retention | Cache and query-plan behavior |
| Latency | p50, p95, p99 by operation | User experience and tail risk |
| Throughput | Committed transactions/s, rows/s | Business demand |
| Reliability | Timeouts, errors, deadlocks, failover | True sustainable capacity |
| Recovery | Replication lag, WAL/archive, backup windows | RPO/RTO guardrails |

Use application traces, pooler metrics, `pg_stat_statements` where approved, `pg_stat_database`, host/cloud monitoring and business demand forecasts.
Separate counters from gauges. For the same database on the same instance, an increase in `pg_stat_database.xact_commit` from 12,000 to 12,600 over 60 seconds gives 10 commits/s. Discard the interval if the counter decreased, the source changed or a reset occurred. Use independent transactions for the two readings to avoid reusing a cached statistics snapshot.

By contrast, `numbackends` moving from 40 to 52 means 52 backends are connected at the second observation. It does not establish how many new connections opened. For statement-level deltas also match database, user, query ID and top-level flag. Reject a changed `stats_since` or an evicted entry even if the database reset time is unchanged.

## 3. Forecast demand

```text
Expected peak TPS = current measured peak TPS × demand growth factor
Scenario peak TPS = expected peak TPS × event/burst factor
Required capacity = scenario peak TPS / (1 - reserved capacity fraction)
```

For 800 successful operations/s, a growth factor of 1.25 and a burst factor of 1.2 imply 1,200 operations/s. To keep 20% of capacity unused under that burst, demonstrate at least 1,500 operations/s at the approved latency and error limits. Adding 20% gives 1,440 and leaves only 16.7% unused. Keep the reserve between zero inclusive and one exclusive. Convert business operations into database transactions using the measured transaction mix before comparing with a benchmark.

Model low/base/high demand, new tenants, data backfills, scheduled jobs and simultaneous failures. Avoid extrapolating throughput linearly with vCPU count: locks, I/O, shared cache, connection overhead and serial bottlenecks can dominate.

## 4. Define the test contract

Before load generation, document:

- Environment, PostgreSQL version, CPU/RAM, storage tier, IOPS, topology and pooler.
- Dataset size, indexes, cardinality, skew and hot/cold cache state.
- Workload mix and query/transaction scripts with parameter distributions.
- Ramp, steady-state, burst, recovery and cool-down durations.
- Concurrency and arrival rate; distinguish **closed-loop clients** from **open-loop arrivals**.
- SLO thresholds for p95/p99, throughput, error rate, CPU, I/O, replica lag and disk/WAL.
- Abort limits for latency, disk headroom, memory, replication and production-like neighbors.
- Ownership, approval, observation window, rollback and evidence location.

A benchmark without representative data and arrival patterns is a microbenchmark, not a production capacity guarantee.

## 5. Baseline and pgbench

Use the [guarded setup and phase commands](../labs/087-postgresql-workload-forecasting-performance-baselines-and-capacity-stress-testing-lab.md) with PostgreSQL 18 client tools on an isolated instance. Initialization can drop existing pgbench tables. The default TPC-B-like workload updates one branch row per transaction. At scale 10 there are only ten such rows, so 32 clients can mostly measure branch contention. Use at least scale 32 for this ramp, with 3.2 million initial account rows. If storage is insufficient, reduce the maximum concurrency and document the narrower test.

For raw logs, preserve the exact command with the run. Six fields describe the basic transaction. With `--rate`, field seven records scheduling delay in microseconds. Enabling retries alone also adds a seventh field, this time a retry count. Width alone cannot identify its meaning. Keep retries disabled for the lab analyzer. With rate limiting, elapsed latency already includes scheduling delay, so adding the delay again overstates response time.

The default mix is synthetic. Validate production behavior separately with reviewed custom scripts, realistic skew and per-operation telemetry. Keep the generator CPU, network and log volume under observation. A saturated client host can produce a false server plateau.

## 6. Controlled ramp and saturation

Recommended disposable-lab progression:

| Phase | Concurrency | Duration | Goal |
|---|---:|---:|---|
| Warmup | 2 | 60 s | Stabilize cache and connections |
| Baseline | 4 | 120 s | Establish reference TPS and latency |
| Moderate | 8 | 120 s | Check scaling efficiency |
| High | 16 | 120 s | Find contention/queueing |
| Stress | 32 | 120 s | Identify saturation; abort if limits hit |
| Recovery | 4 | 120 s | Confirm performance returns |

These numbers are **illustrative**, not universal production limits. Keep dataset and workload constant while changing one variable. Repeat runs, include variance and capture confidence/measurement uncertainty.

## 7. Interpreting results

- **CPU saturation:** high runnable load and query CPU, throughput plateau; inspect query plans and CPU quotas.
- **Disk bottleneck:** latency/queue depth rises, read/write IOPS reaches tier limit; inspect cache hit, checkpoints and WAL.
- **Lock contention:** sessions wait on locks; investigate transaction scope, hot rows and deadlocks.
- **Connection pressure:** active backends and pool queue rise; use pooling rather than unlimited connections.
- **Memory pressure:** temp spill, swap/OOM, reduced page cache; inspect sort/hash and concurrency.
- **WAL/replication:** high WAL bytes/s, archive failures, lag and slot retention; capacity may be limited by recovery objectives before primary TPS saturates.

A throughput plateau with rising p99 suggests a saturation knee. Check generator saturation, lock waits and resource metrics before assigning cause. Compare repeated steady-state phases only. If 8 clients pass, 16 breach p99 and 4 later recover, the highest passing ramp level is 8. Report its measured successful TPS and uncertainty. If all levels pass, report a tested lower bound with the knee unobserved. Never force an overload to complete a chart. A failed recovery blocks a capacity recommendation.

## 8. Queueing and latency

Little's Law provides an approximate relationship for stable systems:

```text
Average in-flight work L = arrival rate λ × average response time W
```

At 1,000 completions/s and a mean of 20 ms across the same stable observation boundary, average in-flight work is 20. Substituting p99 or counting pooled idle connections would give a misleading result.

It does not replace tail-latency measurement or prove stability during bursts. Closed-loop load generators may self-throttle as latency rises and understate overload risk; consider controlled arrival-rate tests for production-like traffic.

## 9. HA and resilience under load

Repeat approved scenarios during replica catch-up, backup windows, autovacuum, maintenance and failover rehearsal. Verify read/write routing, replication lag, WAL retention, archive, application retries and error budget. A primary that meets TPS while its standby falls irrecoverably behind is not an acceptable production capacity result.

## 10. Test safety and cleanup

Never run unbounded stress tests against production without a formal load-test change and protective controls. Use dedicated test environments, explicit duration, hard resource ceilings, abort conditions and monitoring. Stop the load generator first on overload; then verify database and replica recovery. Remove disposable fixtures only after preserving evidence.

## 11. Capacity decision and cost tradeoff

Compare baseline and candidate configurations at the **same workload**, dataset and SLOs. Calculate cost per successful transaction only within an accepted reliability envelope; include HA replicas, storage I/O, backup and operational effort. A cheaper configuration that violates p99 or RPO is rejected, regardless of lower cost/TPS.

## 12. Lab and acceptance

Use [Chapter 087 lab](../labs/087-postgresql-workload-forecasting-performance-baselines-and-capacity-stress-testing-lab.md), [metrics inspection SQL](../labs/sql/087-workload-baseline-inspect.sql), [load test plan](../labs/performance/087-load-test-plan.csv), and [acceptance scorecard](../labs/acceptance/087-workload-capacity-scorecard.csv).

**PASS requires:** representative workload and dataset, repeatable runs, timestamped database/host metrics, measured latency/error/throughput, documented saturation evidence or explicit tested lower bound, safe abort/recovery and approved capacity headroom. Full lab acceptance remains pending.

## References

- <https://www.postgresql.org/docs/18/pgbench.html>
- <https://www.postgresql.org/docs/18/monitoring-stats.html>
- <https://www.postgresql.org/docs/18/using-explain.html>
- <https://www.postgresql.org/docs/18/runtime-config-resource.html>
- <https://www.postgresql.org/docs/18/warm-standby.html>

### Additional primary sources

- [PostgreSQL 18 · pg_stat_statements](https://www.postgresql.org/docs/18/pgstatstatements.html)

[Previous · 086](086-postgresql-capacity-forecasting-cost-optimization-and-finops.md) · [Course index](../README.md) · [Lab 087](../labs/087-postgresql-workload-forecasting-performance-baselines-and-capacity-stress-testing-lab.md) · [Next · 088 — PostgreSQL Storage Growth, Retention and Lifecycle Optimization](088-postgresql-storage-growth-retention-and-lifecycle-optimization.md)
