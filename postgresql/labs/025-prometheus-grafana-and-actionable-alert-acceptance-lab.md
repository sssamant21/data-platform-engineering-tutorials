# Lab 025 — Monitoring and Alert Acceptance

Audience: DBRE/SRE. PostgreSQL 18. [Partial PostgreSQL 18.7 test results and remaining checks](../REVIEW-021-030.md)
[Chapter](../chapters/025-prometheus-grafana-and-actionable-alert-acceptance.md) · [Guarded launcher](../scripts/025-monitoring-lab.py) · [Receiver](../scripts/025-lab-alert-receiver.py) · [Assets](../monitoring/025/prometheus.yml) · [Offline tests](../validation/test_ch025_monitoring.py)

## Scope and prerequisites

Use the verified, running, loopback Chapter 004 cluster on a private single-operator Linux lab host. PostgreSQL is not stopped, configured or written by the monitoring experiment. The helper uses the existing lab_observer account and fixed ops_lab database; only exporter connectivity/process is affected. No production credentials, routes or paging.

Install official postgres_exporter v0.20.1, Prometheus with the matching promtool, Alertmanager with its matching amtool, and a private Grafana instance. Verify release checksums and record Grafana version. The guarded launcher checks exact exporter and matching tool versions; it does not install or upgrade anything. Do not use a different exporter release without revalidating metrics, flags and tests.

Use foreground terminals O (operator), E (exporter), P (Prometheus), A (Alertmanager), R (receiver). Export the same Chapter 004 PG_LAB_ROOT in each terminal. Ports 9187, 9090, 9093 and 19093 must be free. Bind all services to loopback. Do not use an anonymous or public Grafana. Loopback is not isolation from other users on the same host.

## 1. Verify identity and prepare the private run

In O, from repository root as the unprivileged Chapter 004 owner:

~~~bash
set -euo pipefail
umask 077
python3 postgresql/scripts/025-monitoring-lab.py prepare
~~~

The helper reuses Chapter 012's strict path, primary identity, PostgreSQL 18 client and SCRAM authentication guards. It verifies the observer login and pg_monitor role, the absence of the fault account, and an authenticated read through the same database endpoint. It rejects existing evidence and occupied ports, checks exact tool versions, and freezes private copies of the reviewed configs, dashboard and rule tests. A private derived observer password file contains only the one validated passfile entry. No credentials appear in commands or in copied configuration. Do not print it; never copy it to Git.

The evidence directory is c025-evidence in the guarded disposable root. This is one run with one verified primary epoch. If the primary changes, the helper refuses further actions; stop the owned monitoring processes, preserve evidence, and do not reuse stale credentials or claim cleanup until the new target and local files are verified.

## 2. Validate matching native tools

~~~bash
python3 postgresql/scripts/025-monitoring-lab.py check
~~~

Require all four native tool invocations to succeed: promtool check config, promtool check rules, promtool test rules, and amtool check-config. The fixture file has 18 scenarios and 125 alert expectations, including legacy/modern collection failure, missing required metrics, pending hold behavior, recovery and one absent expected target while another remains healthy.

The private config-passed.json receipt retains tool output and exit codes. A failed check is a blocker to starting the stack; preserve its diagnostic evidence. YAML/JSON parsing and offline receiver tests do not validate PromQL. The unit-test fixtures assert firing/non-firing, not actual pending state or delivery.

## 3. Start the loopback stack

From repository root in R, A, P and E respectively (do not background the processes):

~~~bash
# R
python3 postgresql/scripts/025-monitoring-lab.py receiver
~~~

~~~bash
# A
python3 postgresql/scripts/025-monitoring-lab.py alertmanager
~~~

~~~bash
# P
python3 postgresql/scripts/025-monitoring-lab.py prometheus
~~~

~~~bash
# E
python3 postgresql/scripts/025-monitoring-lab.py exporter healthy
~~~

The launcher requires the native-check receipt, unchanged config copies, exact version receipt and verified primary epoch. It launches only the selected fixed command with an allowlisted environment; ambient PG, DATA_SOURCE, proxy and exporter configuration cannot redirect it. It replaces itself with the service so Ctrl+C stops that terminal's owned process. Never use broad process-name kills or stop PostgreSQL.

**Protect exporter diagnostics.** Use the supplied connection parameters unchanged. With exporter v0.20.1, the former space-separated `options` value produced a malformed connection string error that included the disposable password. The launcher now supplies both PostgreSQL settings as separate URI parameters. A password file alone cannot prevent a downstream tool from logging a credential. Keep raw logs private. If a credential appears, stop the affected run, restrict and sanitize the evidence, retire the exposed credential and start with a fresh fixture.

The exporter uses one observer DSN, DATA_SOURCE_PASS_FILE, connect_timeout=3, statement_timeout=3000 and default_transaction_read_only=on. The legacy default metric queries are disabled while the legacy health gauges remain registered. Only the stat_database modern collector is enabled; all 25 other tagged-source collectors, including roles, settings and statio_user_tables, are explicitly disabled. A five-second modern collector context does not bound its connection setup or every legacy/network operation. Review all actual emitted series before accepting the contract.

Prometheus uses 15-second intervals and a 10-second scrape timeout, copies its data to a private TSDB with short retention (the size limit is not a strict disk quota), and does not enable administrative/lifecycle APIs. Alertmanager clustering is disabled and its only receiver is the local capture. The receiver is bounded, not authenticated; never expose it on a shared or public network.

## 4. Verify baseline metrics and Grafana

After several successful scrapes, in O:

~~~bash
python3 postgresql/scripts/025-monitoring-lab.py probe
python3 postgresql/scripts/025-monitoring-lab.py metrics
python3 postgresql/scripts/025-monitoring-lab.py snapshot baseline
~~~

Inspect the private baseline-metrics.txt and baseline.json. The latter retains actual instant-vector responses, target and rule states; an empty vector remains empty. Confirm exactly one expected endpoint, no target error, rule evaluation health and no firing or pending Chapter 025 alerts. Require:

| Metric | Expected |
|---|---|
| up | 1 |
| pg_up | 1 |
| pg_exporter_last_scrape_error | 0 |
| pg_scrape_collector_success{collector="stat_database"} | 1 |
| pg_stat_database_numbackends{datname="ops_lab"} | present, gauge |
| pg_stat_database_xact_commit and pg_stat_database_xact_rollback for ops_lab | present, cumulative counters |

Inspect HELP/TYPE and labels. A success flag without the expected series does not pass. If the pinned exporter fails to expose this contract, stop the lab and investigate the actual version, permissions and source; do not change the metrics merely to get green panels. The direct observer probe is only database-side evidence, not a consumer availability measurement.

In the private Grafana, add a Prometheus data source at http://127.0.0.1:9090 and configure its scrape interval as 15 seconds. Import the copied config/grafana-dashboard.json and select that source. If Grafana runs in another network namespace, localhost refers to that process's host; adapt only through an approved private path.

Confirm UTC, fixed endpoint 127.0.0.1:9187 and ops_lab. Compare each instant panel with the raw query and rates against Prometheus; record exact Grafana version. Health and errors are distinct statuses, not the same numerical color mapping. Historical rates use a one-minute window and may need several samples. Missing values remain unknown or gaps; do not convert them into zero or a healthy state.

## 5. Fault: exporter unavailable while PostgreSQL remains accessible

In E press Ctrl+C to stop only the exporter. In Prometheus, wait for `up=0` on the lab target and **PgExporterScrapeFailed pending** with healthy evaluations. Then run in O:

~~~bash
python3 postgresql/scripts/025-monitoring-lab.py probe
python3 postgresql/scripts/025-monitoring-lab.py snapshot exporter-pending
~~~

The hold starts at the first true evaluation. The four named pending and firing snapshots check the fault signals and active rule state before creating a file. If they disagree, inspect the target and rules. A refused capture leaves that filename available. If the timing was missed, label it honestly and, after recovery, repeat a separately documented fault if needed. After sustained failure for one minute and evaluation alignment:

~~~bash
python3 postgresql/scripts/025-monitoring-lab.py snapshot exporter-firing
~~~

Require PgExporterScrapeFailed firing, with correct scope and healthy rule evaluation. PgDatabaseProbeFailed and downstream missing-metric/error alerts should not fire merely because the HTTP endpoint failed. PgTargetMissing should not fire while scrape attempts still publish up=0. Grafana shows exporter down, missing database status and historical/gapped database metrics, not a fabricated database value.

Observe the receiver's private record for the firing notification. Restart E:

~~~bash
python3 postgresql/scripts/025-monitoring-lab.py exporter healthy
~~~

After successful scrapes and evaluation, wait for the resolved notification. Capture recovery with a new label:

~~~bash
python3 postgresql/scripts/025-monitoring-lab.py snapshot exporter-recovered
~~~

Confirm the baseline contract and no active alerts before the second fault. Real notification timing includes scrape/evaluation alignment, Alertmanager grouping, retry and delivery latency; do not promise an exact second.

## 6. Fault: nonexistent exporter role, HTTP still reachable

Stop E with Ctrl+C, then run the named fault mode:

~~~bash
python3 postgresql/scripts/025-monitoring-lab.py exporter invalid
~~~

The launcher verifies the real observer can connect and c025_missing_role does not exist. It changes only the exporter's DSN user. No PostgreSQL role, password, HBA, service or database state is modified. If the exporter exits or HTTP fails, that is an exporter failure, not successful injection of the intended authentication case.

In O after up=1, pg_up=0 and **PgDatabaseProbeFailed pending** are actually observed:

~~~bash
python3 postgresql/scripts/025-monitoring-lab.py probe
python3 postgresql/scripts/025-monitoring-lab.py snapshot authentication-pending
~~~

After one minute of sustained failure plus evaluation alignment:

~~~bash
python3 postgresql/scripts/025-monitoring-lab.py snapshot authentication-firing
~~~

Require PgDatabaseProbeFailed firing and a firing notification. PgCollectionError and PgMetricMissing are gated on the appropriate upstream connection signal and should not duplicate an expected authentication failure. Confirm the real observer probe remains successful.

In E press Ctrl+C and restore the original command:

~~~bash
python3 postgresql/scripts/025-monitoring-lab.py exporter healthy
~~~

After recovery, collect evidence in O:

~~~bash
python3 postgresql/scripts/025-monitoring-lab.py snapshot authentication-recovered
~~~

Require healthy baseline metrics, resolution, received resolved notification and correct dashboard behavior. Other failure conditions are covered by fixtures only until separately injected and observed in an approved live test.

## 7. Verify local delivery and clean up

After both resolved notifications, stop E, P, A, R with Ctrl+C in their owned terminals. Stop any Grafana instance created solely for the lab through its own lifecycle. Then in O:

~~~bash
if ! python3 postgresql/scripts/025-lab-alert-receiver.py --verify; then
  echo 'Delivery acceptance incomplete; preserving capture and proceeding to cleanup' >&2
fi
python3 postgresql/scripts/025-monitoring-lab.py cleanup
~~~

The verifier requires both alert names with matching firing/resolved fingerprint and start time in the bounded private capture. It validates exact lab routing labels, group status, webhook version, untruncated payload, and aware timestamps. It does not prove authenticity, exact delivery latency, pending behavior or absence of any unrelated alerts. Duplicate delivery is possible. If verification fails, preserve the evidence and record acceptance incomplete; cleanup is still necessary.

Cleanup checks the same lab epoch, confirms all four local listeners are stopped and the exporter backend count is zero, then removes only the derived observer password file. Do not remove credentials.pgpass, a different run or PostgreSQL data. If cleanup refuses, inspect the owned service(s), preserve evidence and resolve the reason before deleting the derived secret. If the server changed epoch, first stop the owned processes in their own terminals; seek verified local file/identity cleanup rather than forcing these guards.

Retain versions, native tool outputs, target/rule snapshots, dashboard/no-data observations, local matched notifications, private metric evidence and cleanup result. TSDB/Alertmanager data and raw diagnostics are restricted and require retention review. Production monitoring additionally needs expected-inventory checks, redundant monitoring, approved destinations, measured SLO coverage and real on-call escalation tests.

Acceptance remains incomplete until native tool checks and actual live baseline, pending/firing/resolved and recovery observations pass. The offline regression suite does not imply native PromQL, exporter/PostgreSQL, Grafana or Alertmanager integration success.

## Offline validation

~~~bash
python3 -m unittest discover -s postgresql/validation -p 'test_ch025_monitoring.py' -v
~~~

The structural YAML test uses PyYAML 6.x (install from an approved source if needed; the test explicitly skips when absent). These tests exercise safe command/environment construction, receiver payload validation and delivery pairing and inspect the structural consistency of the rule/dashboard assets. They do not implement a PromQL evaluator.

[Return to Chapter 025](../chapters/025-prometheus-grafana-and-actionable-alert-acceptance.md) · [Course index](../README.md)
