# 025 — Prometheus, Grafana and Actionable Alert Acceptance

Audience: DBRE and SRE only. PostgreSQL 18 baseline.
[Partial PostgreSQL 18.7 test results and remaining checks](../REVIEW-021-030.md)

[Previous: Logs and Traces](024-logs-slow-statements-and-correlation-with-application-traces.md) · [Hands-on acceptance lab](../labs/025-prometheus-grafana-and-actionable-alert-acceptance-lab.md) · [Master plan](../MASTER-PLAN.md)

## Operational outcome

Collect PostgreSQL telemetry through a restricted role, distinguish monitoring failure from database failure, build a dashboard that preserves unknown states, and prove that an actionable alert fires, reaches its intended test receiver and resolves.

A dashboard importing successfully does not establish monitoring coverage. A firing rule does not establish notification delivery. A delivered notification does not establish that its recipient can diagnose the incident.

## Establish the signal path

The lab uses PostgreSQL → postgres_exporter → Prometheus → Alertmanager → a local capture endpoint. Grafana queries Prometheus for visualization. Application SLIs, host/storage telemetry and logs are complementary sources rather than products of the exporter.

| Layer | Evidence | Failure distinction |
|---|---|---|
| PostgreSQL statistics access | Monitoring role can perform required reads | Permissions, tracking policy and version compatibility |
| Exporter HTTP scrape | Prometheus up metric | Reachability/HTTP collection path |
| Exporter database connection | pg_up | Successful exporter connection to its configured database |
| Legacy collection status | pg_exporter_last_scrape_error | Only the legacy exporter collection path, not an aggregate of every modern collector |
| Required modern collector status | pg_scrape_collector_success{collector="stat_database"} | 1 means that collector returned successfully; 0 can also mean no data. Missing series is not success |
| Discovery/inventory | Expected target exists in the monitoring system | Removed targets can disappear instead of reporting zero |
| Rule evaluation | Pending/firing state with stable labels | Correct expression, continuity and evaluation health |
| Notification routing | Local receiver receives firing and resolved evidence | Routing, suppression and delivery are separate from evaluation |

up=1 means Prometheus successfully scraped the endpoint. It does not mean PostgreSQL can serve a consumer request. For the fixed single-DSN exporter, pg_up reflects the legacy connection classification. It is not Chapter 021's application availability SLI; a multi-DSN deployment can mask one failed connection, so this lab deliberately uses exactly one DSN.

## Pin the collection contract

The lab targets postgres_exporter v0.20.1, verified against its tagged README/source. Record PostgreSQL minor, exporter, Prometheus/promtool, Alertmanager and Grafana versions. Keep rule tests alongside the configuration. Review metric names, labels and collector behavior before upgrading.

Do not assume a community dashboard matches your exporter version or enabled collectors. Inspect actual /metrics HELP/TYPE lines and Prometheus series. pg_stat_database_xact_commit is an internal cumulative counter; pg_stat_database_numbackends is a gauge. Custom exporter queries and flags can change coverage.

Version-aware defaults matter on PostgreSQL 18. The pinned executable registers both the legacy exporter and the modern collector framework. The legacy error gauge is not a roll-up of modern collector results. The lab disables the legacy default metric queries and explicitly disables the other 25 modern collectors registered in the tagged source and limits modern collection to stat_database; the legacy connection/error gauges remain registered. Validate actual HELP/TYPE and required series using both health signals. Collector success can mean a query ran, not that every expected database or required series is present. A collector returning no data may report 0, especially for role/topology-specific collectors. Never expose representative query text as a high-cardinality metric label merely to make a dashboard more descriptive.

## Use restricted access and bounded collection

Reuse the disposable lab_observer role with pg_monitor for the lab. Production should have a dedicated monitored account, approved permissions, CONNECT scope, secret rotation, TLS verification and network isolation. Some optional collectors need privileges beyond a basic role; assess them individually rather than granting superuser.

A successful configuration check cannot prove that a driver can parse the connection string. Confirm both HTTP reachability and database access before injecting a fault. If the initial probe fails, inspect restricted diagnostics locally and keep credentials out of screenshots and tickets.

The lab supplies credentials using DATA_SOURCE_PASS_FILE supported by its pinned exporter. The URI contains no password; the exporter constructs a credential-bearing DSN internally, so its process/log access still requires protection. The guarded launcher discards ambient DATA_SOURCE, PG and proxy settings, uses exactly one known loopback target, verifies the authenticated observer in a separate bounded session, and passes read-only and statement-timeout defaults. A separate probe is not the exporter connection itself; use only the verified disposable host with no concurrent primary changes. Its loopback-only listener and plaintext database connection are specific to Chapter 004's isolated local environment.

Choose a collector execution budget shorter than scrape_timeout, which must not exceed scrape_interval. The lab uses a five-second modern collector context, three-second connection and statement settings, ten-second scrape timeout and fifteen-second interval. The context starts after connection/version setup and does not bound the entire legacy path or all network behavior; Prometheus's scrape deadline is separate. An HTTP timeout is not proof that every backend query stopped. Monitor collection duration and SQL overhead before applying that cadence fleet-wide.

Do not enable every table/index/query collector on every database by default. Cardinality grows with databases, objects, nodes and query families. Label service, environment, cluster and source deliberately; never use raw SQL, request IDs, trace IDs or parameter values as metric labels.

## Design a dashboard around questions

The [starter dashboard](../monitoring/025/grafana-dashboard.json) shows exporter reachability, database connection status, legacy collection error, required collector success, internal transaction rates, connected backends and scrape duration. It uses the fixed lab endpoint and ops_lab database to avoid an ambiguous source or a disappearing dashboard variable. It does not fabricate a PostgreSQL latency histogram or application error rate.

Choose physical instance and database explicitly when comparing sources. Use units, legends, rate windows and UTC time ranges consistently. The lab uses a one-minute rate window for 15-second scrapes; adjust or use Grafana's rate interval when generalizing. Current health panels use instant queries; historical database panels gate each evaluation on scrape, connection and required collector status. Earlier observed values remain history, not evidence of current health. Add application good/total events and request latency histograms through a separately validated instrumentation contract.

For counters, apply `rate` before aggregating so each series is checked for resets. Prometheus extrapolates to the range boundaries. A one-minute rate multiplied by 60 can be fractional and cannot recover an exact transaction count across missed scrapes. A float counter with fewer than two usable samples in the range yields no rate. Check scrape history before interpreting a gap. Do not turn numbackends into a transaction rate or compute an application error ratio from rollbacks/commits. Rolled-back work can be expected behavior.

Display missing data as unknown. Avoid filling absent availability series with zero or one without a declared semantic reason. A panel showing no data should lead the operator to targets, collection health and inventory. Compare a panel with the raw query before declaring it trustworthy.

For tail latency, use a real histogram contract and correct bucket aggregation. Averaging database means or per-host p99s does not establish fleet p99. Chapter 021's good-event denominator remains necessary.

## Make alerts distinct and actionable

The [lab rules](../monitoring/025/rules.yml) separate five conditions: failed exporter scrape, failed database connection while exporter is reachable, a legacy or required modern collector error, absence of required connection/health/ops_lab data series or invalid binary status values, and disappearance of the known lab target. Expressions anchor labels on up and use set matching on job and instance, preventing a collector label from changing alert identity. Missing data is assessed when the relevant upstream status is healthy; a failed connection does not also create an expected lack-of-data alert. All are warning-level lab alerts; they are not universal production paging thresholds.

A target-specific absence rule works for one expected static endpoint. If the target was never discovered, absence is true at the first evaluation and the hold starts immediately. If a previously scraped target disappears, the two-minute range must first exhaust its previous samples; even up=0 is a sample, so a failing scrape is different from disappearance. absent_over_time over a whole job does not detect one missing member while another remains. Production inventory needs per-target expected membership, reconciled with discovered/scraped targets.

The one-minute for clause requires the condition to persist across evaluations. It does not add one minute to the original incident with perfect timing: scrape/evaluation alignment, delivery grouping and missing samples matter. Test pending, sustained firing, recovery and a transient failure.

Use stable labels for alert identity and routing. Put the owner, severity, environment and cluster in labels; put explanation and runbook links in annotations. Changing a label can create a new alert identity and restart pending time. Do not place rapidly changing values or trace IDs in labels.

## Triage

The [disposable run](../REVIEW-021-030.md) produced these instant vectors. An absent series and a numeric zero lead to different investigations.

| Lab condition | Prometheus up | pg_up | stat_database collector success | First check |
|---|---:|---:|---:|---|
| Healthy | 1 | 1 | 1 | Confirm expected database series |
| Exporter stopped | 0 | Absent | Absent | Check the target and exporter listener |
| Exporter using an invalid role | 1 | 0 | Absent | Check authentication and the configured identity |

The last row can also arise from other database connection failures. Confirm the reason with an independent authenticated probe and restricted diagnostics.

| Alert | First checks | Intended next action |
|---|---|---|
| PgExporterScrapeFailed | Target error, process, HTTP path, network and scrape duration | Restore collection; assess application independently |
| PgDatabaseProbeFailed | Correct endpoint/role, secret, HBA/TLS and direct approved client path | Resolve connection cause without assuming server outage |
| PgCollectionError | Legacy error gauge, stat_database collector success, exporter logs, permissions and schema/version | Repair collection and confirm required series return |
| PgMetricMissing | Missing connection/collector-status/ops_lab series, exporter version and relabel/drop policy | Restore the declared metric contract; do not substitute zero |
| PgTargetMissing | Expected inventory versus discovery/configuration | Restore or document retirement of this exact target |

A connection alert during credential rotation calls for authentication diagnosis, not an immediate database restart. A scrape alert can reflect exporter failure while applications remain healthy. A collection error can conceal a dangerous condition; route it to the monitoring owner with explicit urgency.

For production paging, connect consumer SLO burn or imminent irreversible risk to a runbook and an owner. Disk exhaustion and transaction-ID risk may need independent preventive alerts even during low traffic. Avoid copying generic thresholds without workload evidence.

## Prove the alert lifecycle

The [promtool fixtures](../monitoring/025/rules.test.yml) cover healthy state, non-firing before the hold and sustained firing, transient failure, connection failure/recovery, both collector paths, missing required status/data metrics, individual target disappearance despite a healthy neighbor, and recovery. An alert_rule_test with no firing alerts does not itself distinguish pending from inactive; the live rule API must show the pending state. They test PromQL evaluation only when run with the actual matching promtool.

The lab then injects exporter unavailability and an invalid database account, preserving the real PostgreSQL service. Notification capture uses a loopback HTTP endpoint, not email/Slack/paging. Require firing and resolved records with the correct labels.

Alertmanager grouping, deduplication, silences and inhibition affect delivery. Review grouping keys, group_wait, group_interval, repeat_interval and send_resolved. A silence is an intentional notification boundary, not proof that evaluation stopped. Test production routes through approved test destinations before enabling paging.

The local receiver validates webhook v4, the intended receiver, full fixed scope, non-truncation, statuses, fingerprints and times, and acknowledges only after a bounded private capture write. Its offline pairing check requires the same alert name, fingerprint and start time for firing and resolved notifications. Retries can duplicate records; this is a local delivery check, not exactly-once processing, authenticated provenance, proof of the pending state, durable notification infrastructure or production on-call escalation. Run only on a private, single-operator host; other local clients could forge requests.

## Acceptance record and change control

Retain versions, effective metric/label inventory, validated configs, promtool output, target/rule states, dashboard evidence, local firing/resolved delivery and cleanup. Record measured detection/delivery time rather than promising an exact second.

Acceptance is incomplete if only the dashboard is green. Demonstrate no-data behavior, a useful runbook, intended routing, recovery and secret/process cleanup. Do not make telemetry loss disappear with a zero-fill transformation.

Manage rules and dashboards as reviewed artifacts. Re-run relevant unit and live acceptance tests after metric, label, discovery or routing changes. Keep deployment rollback separate from database intervention; a bad monitoring change should not require restarting PostgreSQL.

## Official references

- [postgres_exporter v0.20.1 · database metric names and counter types](https://github.com/prometheus-community/postgres_exporter/blob/v0.20.1/collector/pg_stat_database.go)

- [Pinned postgres_exporter documentation](https://github.com/prometheus-community/postgres_exporter/blob/v0.20.1/README.md)
- [Pinned exporter registration and flags](https://github.com/prometheus-community/postgres_exporter/blob/v0.20.1/cmd/postgres_exporter/main.go)
- [Pinned modern collector status and timeout](https://github.com/prometheus-community/postgres_exporter/blob/v0.20.1/collector/collector.go)
- [Pinned legacy health metrics](https://github.com/prometheus-community/postgres_exporter/blob/v0.20.1/exporter/postgres_exporter.go)
- [Pinned datasource credential precedence](https://github.com/prometheus-community/postgres_exporter/blob/v0.20.1/exporter/datasource.go)
- [Prometheus scrape configuration](https://prometheus.io/docs/prometheus/latest/configuration/configuration/)
- [PromQL functions and absent/rate semantics](https://prometheus.io/docs/prometheus/latest/querying/functions/)
- [PromQL vector/set matching](https://prometheus.io/docs/prometheus/latest/querying/operators/)
- [Alert rules](https://prometheus.io/docs/prometheus/latest/configuration/alerting_rules/)
- [Rule unit tests](https://prometheus.io/docs/prometheus/latest/configuration/unit_testing_rules/)
- [Alertmanager routing](https://prometheus.io/docs/alerting/latest/configuration/)
- [Grafana dashboard import](https://grafana.com/docs/grafana/latest/dashboards/build-dashboards/import-dashboards/)
- [PostgreSQL monitoring roles](https://www.postgresql.org/docs/18/predefined-roles.html)
- [PostgreSQL 18 · `numbackends`, `xact_commit`](https://www.postgresql.org/docs/18/monitoring-stats.html#PG-STAT-DATABASE-VIEW)

[Previous · 024](024-logs-slow-statements-and-correlation-with-application-traces.md) · [Course index](../README.md) · [Lab 025](../labs/025-prometheus-grafana-and-actionable-alert-acceptance-lab.md) · [Next · 026 — Performance Triage and Evidence Collection](026-performance-triage-and-evidence-collection.md)
