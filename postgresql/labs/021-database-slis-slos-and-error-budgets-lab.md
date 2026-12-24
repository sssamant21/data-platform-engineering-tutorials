# Lab 021 — Measure Database SLIs and Calculate Budgets

Audience: DBRE/SRE. PostgreSQL 18. [Partial PostgreSQL 18.7 test results and remaining checks](../REVIEW-021-030.md)
Estimated duration: 60 minutes.

[Chapter](../chapters/021-database-slis-slos-and-error-budgets.md) · [Evaluator](../scripts/021-slo-evaluate.py) · [Guarded lab helper](../scripts/021-lab-operation-probe.py)

## Measurement contract

This synthetic operation opens a new psql connection to the disposable primary, verifies identity and fixture in that same session, reads one isolated row with FOR UPDATE, validates value 100 and rolls back on success. Availability-good means that the complete operation succeeds with the expected value. Timely-good additionally means elapsed duration is at most 250 ms. A verified lock-timeout failure is bad for both.

Elapsed time uses a monotonic nanosecond clock, recorded in decimal milliseconds without rounding across the threshold. It includes process launch, connection establishment, safety gate and SQL commands. UTC completion timestamps assign events to reporting windows. This measurement excludes application pool checkout, real business transactions, COMMIT durability and replica freshness.

The targeted experiments require the expected success or exact SQLSTATE 55P03 with the lock-timeout diagnostic. An unexpected failure, timeout, wrong result, changed guard, or unexpected success invalidates the batch; the helper does not represent an incomplete batch as reliable evidence. This is not a production exclusion rule: production telemetry must count eligible connection failures, timeouts, invalid and uncertain results, and independently monitor coverage.

Teaching objectives: 99.9% availability and 99% timely success. Three samples cannot establish either objective. Low-volume output remains explicit.

## 1. Guard and provision

Start the Chapter 004 disposable primary as its non-root Linux owner, including the original HBA, with PG_LAB_ROOT set in every terminal. Finish earlier fixtures. Run from the repository's postgresql directory throughout.

In operator terminal O:

~~~bash
python3 scripts/021-lab-operation-probe.py provision
python3 scripts/021-lab-operation-probe.py inspect
~~~

The helper reuses the verified Chapter 012 filesystem and SCRAM session prerequisites. It checks the expected original HBA, major version 18, primary identity and start epoch, exact local database/role/endpoint and tagged fixture in each relevant session. It creates a unique run marker, private evidence directory and owner-tagged schema/table. Inspect should show no actors and fixture row 1|100. An existing schema or evidence directory is a refusal, not a cleanup request.

Every completed sample batch writes a private CSV and its SHA-256 receipt under PG_LAB_ROOT/c021-evidence. Existing names are refused. Only complete original receipts from the same run and primary can be combined. If provisioning or receipt writing was interrupted, inspect; do not delete the marker to bypass refusal. Do not commit private evidence or raw logs.

## 2. Baseline and slow success

In O:

~~~bash
python3 scripts/021-lab-operation-probe.py sample --output baseline.csv --mode fast --expect success --count 3
python3 scripts/021-lab-operation-probe.py sample --output slow.csv --mode slow --expect success --count 3
~~~

Baseline should record successful operations; observed elapsed time can exceed 250 ms, especially on a slow host. Do not adjust observed timing. Slow mode introduces a 400 ms server sleep after BEGIN and before locking/reading. Expect success 1 and duration above 250 ms: availability-good, timely-bad.

The per-statement budget is one second, lock budget 500 ms and transaction budget two seconds. Each invocation makes at most 20 serial operations; it is not a load generator or recurring production health check.

## 3. Contention produces failed operations

In terminal H, with the same PG_LAB_ROOT and working directory:

~~~bash
python3 scripts/021-lab-operation-probe.py holder
~~~

The holder uses lab_app, a run-specific application label and bounded timeouts, and verifies the target in the same psql connection before reading input. In H:

~~~sql
SELECT pg_backend_pid() AS pid, backend_start, application_name FROM pg_stat_activity WHERE pid=pg_backend_pid();
SHOW transaction_timeout;
SHOW idle_in_transaction_session_timeout;
BEGIN;
UPDATE c021_slo.probe SET value=101 WHERE id=1;
~~~

Require UPDATE 1. Leave H idle in its transaction. In O:

~~~bash
python3 scripts/021-lab-operation-probe.py inspect
python3 scripts/021-lab-operation-probe.py sample --output blocked.csv --mode fast --expect lock-timeout --count 3
~~~

Require the exact tagged holder, idle in transaction and holding the fixture relation lock. The probe checks these conditions before each operation, then requires the expected SQLSTATE 55P03 and the lock-timeout reason (not NOWAIT, a statement timeout or a guard error). When the statement fails, ON_ERROR_STOP exits psql and PostgreSQL rolls back the uncommitted transaction on session disconnect. No arbitrary signal is sent.

Expect three success 0 events with a complete receipt. Those failures count against both availability and timely success. If any unexpected result occurs, no complete batch is published; recover H and repeat with a new filename if needed. The fixture lock and observed SQLSTATE support this controlled demonstration, but a relation lock alone does not prove row-level ownership in a general production incident.

In H:

~~~sql
ROLLBACK;
\q
~~~

In O:

~~~bash
python3 scripts/021-lab-operation-probe.py sample --output recovered.csv --mode fast --expect success --count 3
python3 scripts/021-lab-operation-probe.py inspect
~~~

Require a successful recovered batch and fixture row 1|100, with H closed. If H timed out before the blocked measurements, the phase is invalid, not a passing test. No cancellation, termination, outage or global configuration changes are required.

## 4. Freeze a window and calculate

Use a fixed UTC end after all completed samples. Retain REPORT_END in your private evidence separately; the following capture is exclusive, with owner-only permissions. If repeating the report, choose a different filename rather than replacing it.

~~~bash
REPORT_END="$(python3 -c 'from datetime import datetime, timezone; print(datetime.now(timezone.utc).isoformat())')"
(
  umask 077
  set -o noclobber
  printf '%s\n' "$REPORT_END" > "$PG_LAB_ROOT/c021-evidence/report-end.txt"
) || { echo "Report end was not recorded; choose a fresh report filename." >&2; exit 1; }
python3 scripts/021-slo-evaluate.py "$PG_LAB_ROOT/c021-evidence/slow.csv" \
  --end "$REPORT_END" --window-seconds 3600 --latency-ms 250 \
  --availability-target 0.999 --latency-target 0.99
python3 scripts/021-slo-evaluate.py "$PG_LAB_ROOT/c021-evidence/blocked.csv" \
  --end "$REPORT_END" --window-seconds 3600 --latency-ms 250 \
  --availability-target 0.999 --latency-target 0.99
~~~

Ensure every intended sample lies in the reporting window. Start is included; end is excluded. Do not silently redefine a previous report.

| Phase | Eligible | Availability-good | Timely-good | Availability burn | Timely burn |
|---|---:|---:|---:|---:|---:|
| Slow success | 3 | 3 | 0 | 0× | 100× |
| Lock timeout | 3 | 0 | 0 | 1000× | 100× |

With three events, the timely allowance is 0.03 bad events, and the availability allowance is 0.003. Negative remaining allowance and over_budget true are meaningful. Both phases should be LOW_VOLUME (minimum 100 by default). These ratios are tiny observed populations, not evidence for production forecasts or automatic paging.

The evaluator accepts RFC3339 timestamps with explicit offsets, normalizes to UTC, uses decimal values, requires targets strictly between zero and one with at most 12 fractional digits, and limits input to one million records. It does not independently verify telemetry completeness.

## 5. Aggregate counts, not percentages

In O:

~~~bash
python3 scripts/021-lab-operation-probe.py combine --output combined.csv \
  --inputs baseline.csv slow.csv blocked.csv recovered.csv
python3 scripts/021-slo-evaluate.py "$PG_LAB_ROOT/c021-evidence/combined.csv" \
  --end "$REPORT_END" --window-seconds 3600 --latency-ms 250 \
  --availability-target 0.999 --latency-target 0.99
~~~

Combination verifies run/primary, exact receipt digest, count, schema, unique event IDs and expected outcome flags. It rejects missing or modified evidence and refuses overwriting output. Receipts are local consistency checks, not signed audit records.

For the expected ordering there are 12 eligible events, nine successes and three availability failures. Availability is 75%; allowance is 0.012 and budget consumed is 250×. Timely-good depends on observed baseline/recovered durations; it cannot exceed six. Compare the event-weighted result with the unweighted mean after adding a distinct successful batch of a different size; do not mix operation contracts or environments. Use a new combination filename and fixed window appropriate to that experiment.

## 6. Exercise measurement boundaries offline

Run the following in a separate private temporary directory, not over the lab evidence. Generate known input using standard Python only.

~~~bash
OFFLINE_DIR="$(mktemp -d)"
python3 - "$OFFLINE_DIR" <<'PY'
from pathlib import Path
import csv, sys
directory = Path(sys.argv[1])
header = ["event_id", "finished_at", "eligible", "success", "duration_ms"]
def write(name, rows):
    with (directory / name).open("x", encoding="utf-8", newline="") as output:
        writer = csv.writer(output)
        writer.writerow(header)
        writer.writerows(rows)
write("boundary.csv", [
    ("start", "2026-01-01T00:00:00Z", 1, 1, "250.000000"),
    ("before-end", "2026-01-01T00:59:59.999999Z", 1, 1, "250.000001"),
    ("end", "2026-01-01T01:00:00Z", 1, 0, "1"),
    ("excluded", "2026-01-01T00:30:00Z", 0, 0, "1"),
])
write("empty.csv", [])
write("duplicate.csv", [
    ("same", "2026-01-01T00:02:00Z", 1, 1, "1"),
    ("same", "2026-01-01T00:03:00Z", 1, 0, "1"),
])
write("arithmetic.csv", (
    (str(i), "2026-01-01T00:30:00+00:00", 1, int(i >= 80), "10")
    for i in range(200_000)
))
PY
~~~

~~~bash
END="2026-01-01T01:00:00Z"
python3 scripts/021-slo-evaluate.py "$OFFLINE_DIR/boundary.csv" --end "$END" --window-seconds 3600
python3 scripts/021-slo-evaluate.py "$OFFLINE_DIR/empty.csv" --end "$END" --window-seconds 3600
python3 scripts/021-slo-evaluate.py "$OFFLINE_DIR/arithmetic.csv" --end "$END" --window-seconds 3600
if python3 scripts/021-slo-evaluate.py "$OFFLINE_DIR/duplicate.csv" --end "$END" --window-seconds 3600; then
  echo "FAIL: duplicate IDs accepted" >&2
  exit 1
fi
~~~

Expected:

- Boundary: 2 eligible, 1 excluded, 1 outside window; availability-good = 2, timely-good = 1 (exactly 250 ms is good; 250.000001 is not).
- Header-only: NO_EVENTS with null SLI and burn. This means no observed eligible events, not verified health.
- Arithmetic: 200,000 eligible, 80 bad, availability 0.9996, allowance 200 and consumption 0.4.
- Duplicate: exit 2. Similarly test a missing file, naive timestamp, nonfinite or negative duration, invalid flag, malformed CSV, and invalid target.

The evaluator cannot know whether all failed requests were dropped by instrumentation. Propose an independent admitted/completed/outstanding-count reconciliation, telemetry freshness alarm and missing-series policy. Treat low legitimate traffic and missing observations differently.

## 7. Draft an SLO policy and clean up

Draft a one-page contract including consumer and operation, environment and endpoint, eligibility, good predicates, targets, reporting window, source and clock boundary, coverage monitor, exclusions, owner and error-budget decision policy. Describe a fast-burn alert using both its short and long windows. Explain how changing volume changes the portion of the reporting-window budget spent.

Include how pool wait, retries, outstanding operations and uncertain commit outcomes will be measured. Specify freshness, restore/recovery requirements where needed. Do not count this rollback-only probe as commit durability evidence.

Confirm H is closed and no probe is running. In O:

~~~bash
python3 scripts/021-lab-operation-probe.py inspect
python3 scripts/021-lab-operation-probe.py cleanup
~~~

Require no tagged actor sessions and fixture row 1|100 before cleanup. The helper obtains a bounded ACCESS EXCLUSIVE lock, rechecks the tagged fixture and absence of tagged actors, drops only this table/schema without CASCADE and verifies removal. A refusal means inspect and recover through the actor's terminal, not forced cleanup. Keep private evidence; use the Chapter 004 verification procedure afterward.

Acceptance requires real baseline, slow, exact lock-timeout and recovered observations, matched CSV/receipt pairs, fixed-window calculations, offline boundary and invalid-input results, a complete SLI contract and cleanup evidence. The offline tests do not verify real PostgreSQL behavior, application availability, or production telemetry coverage.

[Return to Chapter 021](../chapters/021-database-slis-slos-and-error-budgets.md) · [Course index](../README.md)
