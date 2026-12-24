# Chapter 059 — Connection Pool Monitoring, Capacity and Alerting Lab

**PostgreSQL 18 · PgBouncer and Prometheus sandbox** · [Partial PostgreSQL 18.7 results and remaining checks](../REVIEW-051-060.md)

## 1. Define the test boundary

Use an isolated deployment with a private test receiver. Record PostgreSQL, PgBouncer, exporter, Prometheus, promtool and Grafana versions, target identities, evaluation and scrape intervals, service objectives and rollback owner. Preserve a direct administrator path and the previous rules. Never route synthetic incidents to production responders.

Configure two private libpq services with explicit endpoints, trusted CA, sslmode=verify-full, gssencmode=disable, connect_timeout=5 and protected password files. Use ch059_monitor for the direct PostgreSQL observer with approved statistics visibility. Use ch059_console for a restricted PgBouncer statistics user on the virtual pgbouncer database. Verify upstream TLS and authentication separately. Keep identifiers and console output private.

## 2. Reconcile source observations

Run from the repository root using Bash and psql 18. Capture the [PostgreSQL snapshot](sql/059-monitoring.sql) and pooler commands at matching times on each instance.

~~~bash
psql -X -w -v ON_ERROR_STOP=1 -d 'service=ch059_monitor' -f postgresql/labs/sql/059-monitoring.sql
psql -X -w -v ON_ERROR_STOP=1 -d 'service=ch059_console' -c 'SHOW VERSION;' -c 'SHOW POOLS;' -c 'SHOW STATS;' -c 'SHOW DATABASES;' -c 'SHOW USERS;'
~~~

Check that session totals count client backends only. The observer is included in the raw count and excluded from the oldest transactions list. Compare application sessions with the approved application budget from [Chapter 059](../chapters/059-postgresql-connection-pool-monitoring-capacity-and-alerting.md). Track unknown users separately. Treat numbackends as a current gauge and xact_commit, xact_rollback and deadlocks as cumulative counters. Check stats_reset before computing deltas.

## 3. Map the monitoring inputs

| Input | Required mapping |
|---|---|
| up | One scrape target with job equal to pgbouncer per environment, cluster and instance. Verify the actual labels in local Prometheus. |
| pgbouncer_pools_cl_waiting | Nonnegative gauge from SHOW POOLS with the same target labels plus database alias and user. Compare idle and waiting values. |
| ch059_expected_pool | Independent inventory gauge valued 1 for each pool guaranteed to emit continuously. Supply the same five identifying labels. Maintain it outside the monitored scrape path. |

The inventory metric is a lab convention. For example, a separate inventory collector could expose this line before ingestion. Ensure relabeling preserves the pooler's instance value instead of substituting the collector address.

~~~text
ch059_expected_pool{environment="lab",cluster="pg",instance="p1",database="app",user="a"} 1
~~~

If the exporter omits zero values or reaps idle pools, adjust the inventory or use a stable collection health signal. Do not synthesize a healthy zero. Monitor the freshness of both the inventory and the source collection independently.

## 4. Validate the rule file offline

Use a matching promtool version for the [four warning rules](monitoring/059-alerts.example.yml) and [ten test scenarios](monitoring/059-alerts.test.yml). Run in a subshell so the relative rule path resolves. The tests use one-minute simulated intervals and require no database traffic.

~~~bash
(
  set -e
  cd postgresql/labs/monitoring
  promtool check rules 059-alerts.example.yml
  promtool test rules 059-alerts.test.yml
)
~~~

Require both commands to exit successfully. Preserve the output. Check that a single spike and alternating users stay quiet, sustained waiting fires at minute five, and a zero clears the queue alert. The telemetry cases cover a failed scrape, removal from discovery, missing queue data, inventory loss and recovery. An explicit stale marker ends a series in the fixture. A real target can take longer to become stale.

## 5. Verify dashboard and delivery

Build these panels in the sandbox and compare each with a source observation. Display missing data as unavailable.

| Panel | Compare with |
|---|---|
| Checkout p95/p99 and failed acquisitions | Application histogram units, event counts and traces |
| Waiting clients and oldest wait by alias and user | SHOW POOLS and the exporter's wait conversion |
| Linked and idle servers versus effective limits | SHOW POOLS, per-user and alias overrides and shared caps |
| PostgreSQL headroom, transaction age and waits | Direct diagnostics and approved client classification |
| Target coverage and freshness | Deployment inventory, up, actual pool gauges and last successful source collection |

Use the bounded two-client exercise in [Chapter 058](058-postgresql-connection-pool-saturation-timeouts-and-recovery-lab.md) only to compare source signals. A five-second event may fall between scrapes. Never extend a blocking transaction to satisfy a five-minute alert timer.

For notification testing, replay the same fixture patterns through an isolated metrics source at the configured cadence. Use a dedicated test job with corresponding sandbox matchers. Keep inventory on a separate source. Confirm the complete label set, pending and firing times, test receiver, owner, runbook and resolved notification. Include notification grouping delay when comparing delivery times. Test a failed scrape separately from a successful scrape with a missing gauge. Restore the source and verify that data returns before declaring recovery.

## 6. Close the exercise

Record each gate as passed, failed or pending with timestamps and sanitized evidence. Require source reconciliation, correct denominators, native rule tests, transient suppression, per-pool detection, missing telemetry detection, dashboard verification, test delivery and recovery. Restore previous routes and rules, remove sandbox fixtures, verify dashboard freshness and confirm no open test alerts. A successful offline test cannot confirm real notification delivery.

[Return to Chapter 059](../chapters/059-postgresql-connection-pool-monitoring-capacity-and-alerting.md) · [Course index](../README.md)
