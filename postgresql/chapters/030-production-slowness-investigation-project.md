# Chapter 030 — Production Slowness Investigation Project

**Audience:** DBRE and SRE only. **Baseline:** PostgreSQL 18. **Project:** investigate a database-backed request regression, contain impact, test a durable correction, and demonstrate recovery with retained evidence.

## 1. Project brief

An application reports slower requests and intermittent database timeouts after a maintenance change. Host CPU appears normal. The workload also has a recurring planner-estimate problem. Your assignment is to determine what is affecting requests now, distinguish it from background weaknesses, and propose changes supported by evidence.

The lab reproduces this with synthetic data in the Chapter 004 environment. Production is the operating model, not the execution target. Do not inject faults into a live service.

| Deliverable | Required evidence |
|---|---|
| Incident scope | UTC window, affected operation, workload/deployment change and customer impact |
| Baseline versus incident | Identical request probe, successful result validation, failures and timing boundaries |
| Causal diagnosis | Wait/blocker identity plus evidence supporting or rejecting CPU, memory, I/O and planner hypotheses |
| Containment | Smallest action, owner, expected effect, rollback and observed result |
| Durable correction | Before/after plans and representative workload checks |
| Recovery acceptance | Correct results, errors/latency, resource behavior, sustained coverage and remaining gaps |
| Follow-up | Blameless mechanism, contributing conditions, owners and acceptance criteria |

## 2. Establish impact and measurement boundaries

Use real application telemetry for customer-facing SLIs. Request latency includes admission/pool wait, database execution, commit, result transfer and application work. SQL execution time alone is not end-to-end latency.

Define the time window, deployment identity, traffic volume and affected tenants/operations without exporting sensitive parameters. State whether requests are read-only or write transactions and whether retries can duplicate effects. Restrict retry amplification during an incident using the service's established policy.

The lab's serial psql probe includes process creation, authentication/connection startup, verified session preamble, one bounded synthetic read and transaction/session teardown. Its monotonic client duration is a defined proxy, not server execution time. It is a diagnostic proxy, not a connection-pool benchmark or production SLO measurement. Eight attempts cannot support stable tail-percentile or error-budget claims. Retain all outcomes and counts; never calculate latency only over successful requests and silently discard failures.

## 3. Triage with ranked hypotheses

Before a change, preserve a small, time-correlated window from the database and host. Follow [Chapter 026](026-performance-triage-and-evidence-collection.md) and [Chapter 029](029-cpu-memory-io-and-wait-event-diagnosis.md).

| Hypothesis | Supporting observation | What would weaken it |
|---|---|---|
| Lock blocking | A failed request’s exact backend identity matches a contemporaneous waiter/holder edge on the target relation; request-specific SQLSTATE and budget | No observed edge is only weak contrary evidence if sampling misses it |
| CPU demand or quota | Backend CPU, runnable pressure or container throttling aligned with impact | Low host average alone is insufficient |
| Storage pressure | IO observations aligned with device latency/queues and allocation limits | Cached reads and unsupported timing can hide the relevant path |
| Memory pressure/spill | Host pressure or OOM evidence; node-level spill and temp growth | A spill alone does not prove host exhaustion |
| Estimate/plan regression | Same query shape/settings, changed cardinality estimates and plan work | Inaccurate estimates without a measured latency effect do not establish incident cause |
| Connection/delivery problem | Pool queue, authentication/connect timing, Client waits, trace boundaries | A healthy isolated SQL probe does not prove application health |

Record the strongest hypothesis, confidence, counter-evidence and the next bounded observation. Separate **observed facts**, **inferences**, **confirmed mechanisms** and **unknowns** in the report. Several problems can coexist.

## 4. Observe first; make the incident no worse

Use a monitoring role and metadata-only activity/lock evidence. Identify a backend with PID, backend_start, role, database, application, transaction age and current state. Retain identity at observation time; PID alone can be reused. In the lab each request uses a unique application name and captures PID/backend_start before its fixed SELECT. Attribute a SQLSTATE 55P03 only when the exact failed request identity matches a sampled ungranted AccessShareLock and a granted AccessExclusiveLock on the same relation OID, with pg_blocking_pids and overlapping capture clocks. 55P03 itself means lock_not_available, not a universal proof of the lock source. 57014 means query_canceled, not necessarily statement_timeout. A connection/device failure or client process deadline is separate; a missing preamble is not a verified request execution. Lock views can race and sampling can miss a wait.

Cumulative counters need matching reset epochs, database/cluster identity and cumulative-snapshot timestamps. Chapter 029 withholds affected deltas when rows are missing, fields are unavailable or counters decrease; the observer’s timing settings are not proof of the workload’s policy. Do not reset them to simplify comparisons. Query statistics, logs and traces are complementary; their visibility and retention must be recorded.

Use plain EXPLAIN first where appropriate. It still needs planning locks. EXPLAIN ANALYZE executes the query and adds overhead; do not replay arbitrary production writes or expensive reads. Reproduce representative parameters in an approved safe environment. [Chapter 027](027-explain-and-explain-analyze-safely.md) provides execution safeguards.

## 5. Contain the confirmed mechanism

For lock incidents, coordinate with the transaction owner. The table lock in this experiment releases when its transaction ends. Session-level advisory locks and some other resource lifetimes differ; do not assert that every possible lock vanishes on statement cancellation. Cancelling a statement may leave the session or transaction needing recovery; termination has broader consequences. Follow [Chapter 020](020-safe-cancellation-termination-and-concurrency-incident-lab.md) for a justified single-target signal.

Prefer ending the known lab blocker in its own session. The project deliberately uses a timed holder that rolls back and exits, so no broad cancellation is necessary. Recovery after rollback supports the controlled blocking mechanism; it does not establish how a production maintenance transaction was left open.

For other incidents, choose a matching intervention: reduce admitted concurrency, revert a query/deployment, defer competing work or revise allocation after capacity review. Define the expected metric change and abort threshold before applying it. Avoid cluster-wide restarts, fsync changes, cache dropping or global memory increases as exploratory actions.

## 6. Investigate the remaining planner weakness separately

After blocking clears, verify correct results and absence of the statistics object, then compare estimates to actual rows for the exact count query used by the request probe. The aggregate returns one row; inspect the fixture relation scan (200 actual matching rows) rather than the aggregate estimate. The fixture's correlated predicates can remain underestimated even with fresh individual-column statistics. Use [Chapter 028](028-planner-estimates-statistics-and-extended-statistics.md) to test a targeted dependency object and populate it with ANALYZE.

With 20,000 rows and 100 equally frequent perfectly correlated pairs, independence predicts 2 versus 200 matching rows. That is a hypothesis, not a required observed estimate. The fixture is small and has no predicate index. An improved estimate may leave the sequential scan and measured time unchanged. Report that result accurately. Do not call the statistics object an incident fix if requests recovered before it was created.

In production, test common, rare, NULL and contradictory parameter combinations as relevant. Extended statistics do not directly fix table-join selectivity in PostgreSQL 18. Durable changes need a representative workload, maintenance budget, ownership, rollback and regression checks. Creating a statistics definition alone does not populate data; verify owner-visible collected dependencies after ANALYZE. Dropping the introduced object changes future planning, not the lock incident, and does not undo refreshed single-column statistics.

## 7. Recovery acceptance

In the [measured disposable run](../REVIEW-021-030.md#chapter-030-measured-comparison), all eight requests failed while the lock was held. After owner rollback, all eight succeeded while the plan still estimated 2 rows for 200 actual rows. Adding statistics corrected the estimate to 200. Removing them restored the estimate of 2 without reintroducing the timeouts. The lock explains the immediate failure. The estimate deserves separate investigation, and this small test cannot establish a lasting speedup.

Evaluate recovery against the original impact boundary:

1. The same request operation returns correct results with acceptable failure rate and latency.
2. Queues and retry backlog drain without renewed overload.
3. Relevant waits and resource pressure return to a healthy envelope.
4. Replication, maintenance and unrelated workloads remain healthy.
5. The observation window covers enough representative traffic, including previously affected parameters.

The lab demonstrates three separate states: baseline, blocked requests, and recovered requests before the statistics experiment. Its timed blocker and short probe cannot establish long-term production recovery. The controller requires eight correct baseline/recovered/post-experiment results, at least one matched lock failure during incident, and no unrelated request failures in accepted phases. Missing edge or failed capture is a stop condition, not a causal confirmation. Fill a production acceptance plan with the actual observation duration, traffic volume, SLO thresholds and monitoring owner.

## 8. Blameless incident report and prevention

Use the [report template](../templates/030-slowness-investigation-report.md). Describe the triggering change, mechanism, impact, detection, containment and validation without assigning personal blame. Explain which controls allowed the condition and how future acceptance will detect it.

Examples of concrete follow-ups include a maintenance transaction duration budget, lock acquisition deadline, change-window admission policy, parameter-aware plan regression coverage, distribution-change ANALYZE policy and missing host/trace telemetry. Every action needs an owner, due date and testable completion criterion.

## 9. Project lab and scoring

Run the [project lab](../labs/030-production-slowness-investigation-project-lab.md). The guarded controller produces separate private phase receipts, request outcomes, matched edges, plan comparisons, and Chapter 029 resource windows with explicit before/after barriers. The helper creates new receipt files exclusively and refuses to overwrite an existing path. The owner can still modify or remove files afterward. Preserve the original evidence under the incident team’s retention and access controls. Submit the completed human report and restricted evidence directory. Machine evidence does not score the human RCA or demonstrate production SLIs.

| Criterion | Passing standard |
|---|---|
| Scope and truth | Correct fixture counts; incident described as a lab simulation |
| Diagnosis | Live lock evidence with identities; alternative resource hypotheses evaluated without fabricated observations |
| Containment/recovery | Blocker finishes; same probe succeeds before planner change |
| Planner experiment | Comparable bounded plans; estimate improvement distinguished from latency gain |
| Safety | No broad signals/resets/global changes; scoped rollback and cleanup |
| Evidence quality | Failures retained, timestamps/reset boundaries checked, missing coverage explicit |
| Operations | Action owners and measurable production acceptance plan |

[Partial PostgreSQL 18.7 test results and remaining checks](../REVIEW-021-030.md)

## Official PostgreSQL 18 references

- [Explicit locking](https://www.postgresql.org/docs/18/explicit-locking.html)
- [Monitoring statistics](https://www.postgresql.org/docs/18/monitoring-stats.html)
- [EXPLAIN](https://www.postgresql.org/docs/18/sql-explain.html)
- [CREATE STATISTICS](https://www.postgresql.org/docs/18/sql-createstatistics.html)
- [ANALYZE](https://www.postgresql.org/docs/18/sql-analyze.html)

- [psql exit status and error reporting](https://www.postgresql.org/docs/18/app-psql.html)
- [Server-side lock and statement timeouts](https://www.postgresql.org/docs/18/runtime-config-client.html)
- [libpq connection timeout](https://www.postgresql.org/docs/18/libpq-connect.html#LIBPQ-CONNECT-CONNECT-TIMEOUT)
- [SQLSTATE error codes](https://www.postgresql.org/docs/18/errcodes-appendix.html)
- [System information and blocking PIDs](https://www.postgresql.org/docs/18/functions-info.html)
- [Owner-visible collected extended statistics](https://www.postgresql.org/docs/18/view-pg-stats-ext.html)

[Previous · 029](029-cpu-memory-io-and-wait-event-diagnosis.md) · [Course index](../README.md) · [Lab 030](../labs/030-production-slowness-investigation-project-lab.md) · [Next · 031 — B-tree and Other Index Types: Operational Tradeoffs](031-b-tree-and-other-index-types-operational-tradeoffs.md)
