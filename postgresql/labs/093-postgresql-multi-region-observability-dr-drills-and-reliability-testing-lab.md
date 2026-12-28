# Chapter 093 — Multi-Region Observability, DR Drills and Reliability Testing Lab

**PostgreSQL 18 · Isolated disposable simulation or tabletop · [Partial test results](../REVIEW-091-100.md) · Acceptance pending**

## 1. Scope and safety

Use isolated PostgreSQL 18 primary/standby test instances, test application transactions and independent monitoring where available. Never run destructive network isolation or promotion against production without a formal approved DR exercise. A local two-container setup is not proof of multi-region fault isolation.

## 2. Baseline telemetry

Run [093 inspection SQL](../labs/sql/093-multi-region-observability-inspect.sql) on each node. Record node role, UTC sample time, replication sender/receiver state, WAL archive, slots, database activity, disk headroom and backup restore age. Supplement with host, cloud, pooler, application and control-plane metrics.

Use a new connection per node and sample. Redact endpoint, slot and application identities before sharing. Compare two fresh samples against the expected topology. For example, if the WAL counter rises by 600 MiB in 60 seconds with an unchanged reset timestamp, role and server start time, the average rate is 10 MiB/s. A changed reset timestamp invalidates the interval. Check the source and collector clocks against the independent observer.

## 3. Build a DR dashboard

Include: writer authority, application p95/p99/errors, replica receive/replay backlog, WAL archive freshness, retained WAL, backup copy and restore test age, KMS access probe, regional dependencies, and incident timeline. Each signal needs owner and actionable runbook.

For each signal record the last successful collection, maximum age, evaluation window and escalation route. Rehearse loss of a synthetic heartbeat with a test-only alert receiver. Confirm that stale data is shown as unknown, record notification and acknowledgment times and verify resolution after the feed returns. Do not mute production alerts.

## 4. Design drills

Populate [093 drill matrix](../labs/dr/093-dr-drill-matrix.csv). Rehearse tabletop, backup restore, WAN partition, lag, failed archive, lost DR credentials, stale routing, failover and failback in increasing risk order. State which drills are simulation only.

## 5. Execute a controlled drill

Choose one approved isolated scenario. Before injection, name the operator who will remove the fault, set a hard end time and define stop limits for disk space, errors, telemetry freshness and replication backlog. Collect transaction markers and baseline telemetry, inject the bounded fault, follow Chapter 091 fencing and Chapter 092 recovery gates, and record recovery timestamps. Remove the test fault on a breach and preserve evidence. **STOP promotion** if fencing, writer authority or acceptable loss cannot be proven. For an isolated PITR drill, validate the paused recovery target with reads only. Leave write recovery and service restoration unverified.

## 6. Measure and validate

Verify one authoritative writer, application read/write recovery, backup/archive continuity, replica state, recovered transaction markers and measured RPO/RTO. Mark RPO UNKNOWN if source transaction evidence is insufficient.

### Offline measurement exercise

Run the [worked example](dr/measure_093.py) and [tests](dr/test_measure_093.py) from the repository root with Python 3.10 or newer.

```bash
python3 postgresql/labs/dr/measure_093.py
python3 postgresql/labs/dr/test_measure_093.py
```

For this offline exercise use `YYYY-MM-DDTHH:MM:SS` followed by `Z` or `+00:00`. Optional fractional seconds use a decimal point and one to six digits before the zone. Preserve the original evidence if it has finer precision. Resolve precision and clock uncertainty before deciding a borderline result. Use nonblank text or positive integer operation IDs. Preserve their types in both exports. The calculator rejects booleans and floating-point values because they can compare equal to integer IDs. Retain duplicates for investigation.

Expect point_age_seconds 20, recovery_seconds 510 and known_missing containing B. Record the discrepancy as a failed consistency check. The function assumes a single ordered stream with complete checkpoint coverage, UTC timestamps and independently verified IDs. Pass the recovered IDs as a list before any deduplication. Repeated IDs and IDs outside the checkpoint ledger require reconciliation. The complete flag is an input assertion, never proof of completeness. None means unknown. Missing service acceptance leaves duration unknown. If the deadline has already elapsed, record the objective breach even while final duration remains unknown. Do not use the calculator to authorize promotion.

## 7. Evidence and acceptance

Complete [093 evidence template](../labs/dr/093-dr-drill-evidence-template.md) and [093 scorecard](../labs/acceptance/093-multi-region-reliability-scorecard.csv). Assign owners and due dates to failed gates; retest before signoff.

**Full exercise acceptance remains pending.**

[Return to Chapter 093](../chapters/093-postgresql-multi-region-observability-dr-drills-and-reliability-testing.md) · [Course index](../README.md)
