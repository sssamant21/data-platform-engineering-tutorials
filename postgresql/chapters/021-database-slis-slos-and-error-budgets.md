# 021 — Database SLIs, SLOs and Error Budgets

Audience: DBRE and SRE only. PostgreSQL 18 baseline.
[Partial PostgreSQL 18.7 test results and remaining checks](../REVIEW-021-030.md)
Estimated duration: 60 minutes.

[Previous: Concurrency Incident Lab](020-safe-cancellation-termination-and-concurrency-incident-lab.md) · [Hands-on measurement lab](../labs/021-database-slis-slos-and-error-budgets-lab.md) · [Master plan](../MASTER-PLAN.md)

## Operational outcome

Define a database service promise that matches a consumer operation, measure it at a declared boundary, calculate its budget and use the result to prioritize reliability work. A healthy PostgreSQL process does not establish that a service can complete useful transactions.

Distinguish three terms: an SLI is the measured indicator; an SLO is its target over a stated window; an SLA is a contractual commitment with consequences. This chapter creates internal operational objectives, not a customer contract.

## Define the consumer and operation first

Choose one service and operation class before selecting numbers. An interactive lookup, a durable write and a nightly data load have different deadlines and outcomes. Define each operation class and its own objective; a target is an agreed reliability requirement, not a universal PostgreSQL default. Separate production from staging and separate read endpoints from write endpoints. A fleet-wide average can hide a failing tenant or critical workload.

A DBRE-managed database service can expose a component SLO measured from application infrastructure to the database endpoint. The owning application still needs its end-to-end SLO. Pool checkout, network paths, routing, authentication and transaction handling can fail while the database is locally healthy.

| Dimension | Good-event definition | Measurement boundary |
|---|---|---|
| Availability | Eligible logical operation completes with its required result | Client operation start through result/commit acknowledgment |
| Timely success | Eligible operation succeeds within its deadline | Same boundary, including declared waits and retries |
| Freshness | Relevant response contains data within its age bound | Business watermark at consumer read |
| Correctness | Result satisfies a declared invariant | Validated application outcome |
| Durability/recovery | Acknowledged data survives the declared failure scenario | Controlled recovery and reconciliation evidence |

Select the smallest useful set of objectives. CPU utilization, connection occupancy, lock queues and disk latency explain failures and warn about capacity; they are not direct substitutes for successful consumer operations.

## Write an SLI contract

Document service, environment, endpoint, operation class, eligible events, good-event predicate, clock boundary, source, aggregation, exclusions and owner. Include a version for the contract so a change in definition does not masquerade as reliability improvement.

Example only: primary lookup operations initiated by service X, excluding documented invalid input before database work, must return a validated result; timely success additionally requires completion within 250 ms. A not-found response may be good if that is a valid application outcome. Wrong data is not good merely because SQL completed.

Measure one logical operation, not every retry as a new success opportunity. In the final-outcome counter, record both successes and failures (including connection failures, timeouts, invalid results and unknown commit outcomes where they fall inside the contract); count a retry as another attempt, not a new logical operation. An operation that is still outstanding at the reporting cutoff needs a documented pending/deadline treatment so a backlog is not hidden. Record the final outcome and the elapsed duration across all attempts when that is the contract. Attempt metrics remain useful for diagnosis. A timeout without a final known result is not a good event.

Define treatment of maintenance in advance. If users still need the operation during a maintenance window, excluding that window can hide actual impact. Do not change exclusions during an incident. A deployment, tenant or endpoint label must have bounded cardinality; do not export request IDs or SQL text as metric labels.

## Calculate the budget consistently

Use these ratios for N > 0 eligible events, 0 ≤ G ≤ N good events and a target 0 < S < 1. A 100% objective permits zero failures. Report the failure count directly because the budget fraction and burn rate would divide by zero.

~~~text
SLI = G / N
bad events = N - G
allowed bad events = N × (1 - S)
budget consumed = bad events / allowed bad events
remaining budget = allowed bad events - bad events
burn rate = (bad events / N) / (1 - S)
~~~

Budget consumed is a ratio: 1 means 100% consumed. Burn rate is normalized to the allowed bad fraction for the same SLI. For the same event population and target, the two formulas give the same ratio. Matching values alone cannot establish that two reports used the same population. To estimate budget spent in a short interval of a longer reporting window, divide the interval's bad events by the longer window's allowed bad events, not the short interval's allowance. At a fixed target, for an interval wholly within the reporting window, the equivalent relationship is interval burn × (interval event count / reporting-window event count). A negative remaining budget is meaningful; do not clamp it to zero in the source report.

With 200,000 eligible operations and a 99.9% availability objective, allowance is 200 bad events. If 80 failed, availability is 99.96%, 40% of budget is consumed and burn rate is 0.4. If 150 additional operations in that fixed 200,000-event population are classified as bad, the total is 230, consuming 115% of the budget with −30 bad events remaining. If instead 150 new requests arrive and all fail, recompute the denominator as 200,150 and the allowance as 200.15. Always compare actual counts with the correct population.

Event budgets can be fractional for small populations. One failure among ten requests at a 99.9% target consumes far more than the small allowance. Do not round allowance upward to manufacture room for failures. With no eligible events, the ratio is undefined: report no data rather than 100% success.

A time-based objective uses good time intervals and eligible time intervals instead. A 30-day time budget at 99.9% permits 43.2 bad minutes. This is not automatically equivalent to an event budget: an outage during peak traffic consumes more events than the same duration at night.

## Keep availability and latency definitions aligned

The supplied calculator defines availability as successes/all eligible operations and timely success as successful operations at or below the latency threshold/all eligible operations. Failed operations are bad for both. This prevents a fast failure from appearing as good latency.

You may choose a separate latency-only metric over successful operations, but label that denominator explicitly and retain availability alongside it. A p99 computed only from successful calls can look better during an outage when slow calls all fail.

Aggregate good and total counts across matching sources, then divide. Do not average host percentages or per-minute ratios without weighting. Histogram buckets support threshold counting; averaging p99 values from multiple servers does not recover a fleet p99.

## Declare windows and telemetry quality

Choose a calendar or rolling reporting window and a timezone. The lab uses UTC half-open intervals: start included, end excluded, assigned by operation completion time. A production contract may instead use start time; specify how outstanding operations are accounted for.

Declare how resets, delayed events, duplicate delivery, partial scrape coverage, time skew and source changes are handled. An empty file and a missing instrumentation path are not proof of zero failures. Compare captured logical operations with independent admitted/completed counts where possible and monitor the telemetry pipeline itself.

The [offline evaluator](../scripts/021-slo-evaluate.py) rejects malformed records and duplicate IDs. It distinguishes empty and low-volume samples and records observed/excluded/outside-window counts and the over-budget flag. Targets must be strictly between 0 and 1 with no more than 12 fractional digits; reporting timestamps must have an explicit UTC offset, and the evaluator caps inputs at one million rows. Decimal arithmetic preserves the exact allowance and remaining budget within those bounds; nonterminating ratios are represented at 40 significant digits. It cannot infer unrecorded requests, unbiased sampling or production coverage. A valid CSV is arithmetic input, not proof of telemetry completeness.

For cumulative counters, calculate deltas/rates with reset handling in the monitoring system. PostgreSQL statistics resets, restarts and extension resets require explicit measurement-window handling; Chapter 022 develops that topic.

## Separate endpoint readiness from successful work

Check the exit status of `pg_isready`. Status 0 means accepting connections, 1 means rejecting connections, 2 means no response and 3 means no attempt was made, for example due to invalid parameters. Incorrect credentials can still produce status 0 and generate failed connection records. The check reports connection readiness, not whether your application's authentication, permissions, queries or transaction contract succeed. SELECT 1 validates a narrow path but cannot establish fixture correctness, write ability, replica freshness or recovery safety.

The [guarded lab probe](../scripts/021-lab-operation-probe.py) opens a connection, proves the same disposable primary/role/fixture in that session, locks and reads one isolated row, validates its value and rolls back. Its elapsed time includes launching psql, connection establishment, the safety guard and commands; it is deliberately not a query-only timing. Expected lock-timeout events require SQLSTATE 55P03 and the exact lock-timeout diagnostic. Unexpected connection, guard, SQL or process outcomes make this controlled experiment incomplete rather than a trustworthy sample. Only a complete batch with a matching private receipt is combined. This is a lab validity rule, not a production SLI exclusion policy: a real service must count eligible failures and monitor missing/incomplete telemetry separately. It excludes an application pool and uses a local endpoint. Its row-lock behavior is chosen to reproduce contention, not to represent every production read.

A rollback-only probe does not prove COMMIT durability. Use a separate bounded, authorized synthetic write and reconciliation design when the contract requires durable commit evidence. Do not let a health check compete aggressively with real traffic or allocate unbounded synthetic data.

PostgreSQL transaction counters are diagnostic: commits and rollbacks do not map one-to-one to application good and bad logical requests. Read-only successes, deliberate rollbacks and retries make that mapping unreliable.

## Alert on sustained budget risk

Use short and long observation windows for the same SLI to distinguish a current problem from old damage. A page should connect to actionable consumer impact and a runbook. For a multi-window alert, require both the short and long windows to breach the applicable threshold (AND within each pair); combine distinct fast- and slow-burn pairs according to the paging/ticket policy. The short window helps the page clear after recovery while the longer window stabilizes the signal. Keep diagnostic alerts for conditions such as disk exhaustion even when there are too few requests to estimate a stable burn rate.

For a 30-day event SLO, a 14.4 burn rate sustained for one hour consumes about 2% of the budget only when that hour has its proportional share of total traffic. Under uniform traffic, a one-hour long window paired with a five-minute short window is one illustrative fast-burn design; a 6 burn rate over six hours corresponds to about 5%. These are teaching examples, not recommended thresholds for every database.

Under changing traffic, compute actual bad counts and reporting-window volume as well as normalized burn. For example, 1,500 events in a one-hour window with 30 bad events and a 99.9% target imply 20× burn. If the actual 30-day population is 200,000, the window used 30/200 = 15% of its allowance, not 20/720 of the budget. A still-open rolling window's future total is unknown; any projection needs an explicit volume assumption. Distinguish low traffic from missing telemetry. Avoid silently suppressing an outage because no successful events arrived.

Review alert precision, recovery behavior, volume thresholds and telemetry-loss alerts using historical incidents before paging. The offline lab does not implement production Prometheus rules.

## Turn the budget into an operational decision

Agree on the policy before an incident: who owns the objective, which changes can proceed during depletion, which reliability fixes are prioritized, how emergency/security work is handled and when restrictions are lifted.

A depleted budget should trigger a review of the dominant failure causes and planned change risk. Own the consumer objective jointly with the application/service owner and business stakeholders; DBRE/SRE owns database measurement reliability, capacity/incident mitigation and component objectives. A policy might defer discretionary migrations while lock-contention remediation is underway, while still allowing an approved security fix. Record decisions and exceptions; the calculator does not automatically freeze deployments.

Use separate durability, backup-restore and recovery requirements. An availability budget does not authorize losing acknowledged data. RPO/RTO promises need failure-mode-specific recovery evidence. Asynchronous replicas can be behind the primary; low connection error rate alone says nothing about recoverable data loss.

## Acceptance and references

Complete the lab with baseline, slow-success, lock-timeout and recovery samples. Preserve denominators, window boundaries, good predicates, budget calculations and telemetry limitations. Propose one component SLO and its relationship to the application SLO.

- [PostgreSQL activity monitoring](https://www.postgresql.org/docs/18/monitoring.html)
- [Statistics views and counters](https://www.postgresql.org/docs/18/monitoring-stats.html)
- [pg_isready scope](https://www.postgresql.org/docs/18/app-pg-isready.html)
- [Replication and recovery context](https://www.postgresql.org/docs/18/warm-standby.html)
- [Google SRE: implementing SLOs](https://sre.google/workbook/implementing-slos/)
- [Google SRE: alerting on SLOs](https://sre.google/workbook/alerting-on-slos/)
- [Example error-budget policy](https://sre.google/workbook/error-budget-policy/)
- [psql connection flags and command execution](https://www.postgresql.org/docs/18/app-psql.html)
- [Client connection and timeout settings](https://www.postgresql.org/docs/18/runtime-config-client.html)
- [PostgreSQL SQLSTATE codes](https://www.postgresql.org/docs/18/errcodes-appendix.html)

[Previous · 020](020-safe-cancellation-termination-and-concurrency-incident-lab.md) · [Course index](../README.md) · [Lab 021](../labs/021-database-slis-slos-and-error-budgets-lab.md) · [Next · 022 — Statistics Views, Resets and Measurement Windows](022-statistics-views-resets-and-measurement-windows.md)
