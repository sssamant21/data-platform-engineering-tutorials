# Lab 024 — Slow Logs and Client Trace Correlation

Audience: DBRE/SRE. PostgreSQL 18. [Partial PostgreSQL 18.7 test results and remaining checks](../REVIEW-021-030.md)
[Chapter](../chapters/024-logs-slow-statements-and-correlation-with-application-traces.md) · [Client workload](../scripts/024-lab-trace-workload.py) · [Correlation helper](../scripts/024-correlate-json-logs.py) · [Chapter 004 controller](../scripts/004-operations-lab.sh) · [Offline regression tests](../validation/test_ch024_log_correlation.py)

## Scope and prerequisites

Use a fresh, non-root, disposable Chapter 004 cluster on loopback. Close all other lab clients, end previous experiments and verify normal configuration. No production endpoints, arbitrary restart options, database creation/deletion, or configuration-file edits are needed. Both standbys stay running during the primary-only restart and restoration; there is a brief primary connection interruption each time. Use a short isolated run with sufficient free disk; no manual rotation or concurrent logging changes.

Three dedicated read-only psql sessions use the existing ops_lab database. Each has a unique c024_ application tag tied to a trace-shaped identifier. These are educational client records, not an OpenTelemetry SDK export or a production pool simulation. Client duration includes process launch, connection, guard and identity queries and the operation.

Raw logs remain sensitive. Bind-value suppression does not sanitize SQL, messages or literals. Restrict access, do not paste raw files into tickets, and keep evidence outside Git.

## 1. Verify the disposable cluster and capture baseline

In the repository root, as the owner with PG_LAB_ROOT exported from Chapter 004:

~~~bash
set -euo pipefail
umask 077
bash postgresql/scripts/004-operations-lab.sh verify
python3 postgresql/scripts/024-lab-trace-workload.py baseline
~~~

The helper reuses Chapter 012's private path/passfile guards, isolated SCRAM-authenticated client environment and exact PG18 primary identity. Baseline capture checks the active collector, destination, query-ID configuration and complete named logging settings and their sources. It creates a new private evidence directory; a previous run is not overwritten. Do not proceed if the baseline, topology or ownership checks fail.

## 2. Enable the temporary JSON destination

~~~bash
PG_LAB_CONFIRM_JSONLOG=yes bash postgresql/scripts/004-operations-lab.sh restart-primary-jsonlog
~~~

The fixed controller action uses its shared root lock, PID/configuration and topology checks, verifies the original logging/preload baseline, refuses other primary client sessions, and creates a new private c024-logs directory in the primary data directory. It restarts only the primary and checks the new epoch, expected destination and restored replication before returning.

| Temporary setting | Purpose |
|---|---|
| logging_collector=on, log_destination=jsonlog | Structured collector output |
| log_directory=c024-logs, log_filename=c024.log, log_file_mode=0600 | Private fixed file (JSON filename c024.json) |
| log_min_duration_statement=100ms | Completed slow statements |
| log_min_duration_sample=-1, log_transaction_sample_rate=0, log_statement=none, log_duration=off | No additional sampled/all-statement duration stream |
| log_parameter_max_length=0, log_parameter_max_length_on_error=0 | Suppress supported bind logging |
| log_min_error_statement=error, log_min_messages=warning | Error evidence, with LOG duration records |
| compute_query_id=on, log_timezone=UTC, lc_messages=C | Query identifier where available, UTC timestamps, predictable lab diagnostics |
| log_rotation_age=0, log_rotation_size=0 | One short bounded experiment; never a fleet retention recommendation |

The runner checks the complete runtime policy and current file before dispatch. The collector can emit other events and may emit an auxiliary stderr file. Never assume every event in the raw file is from the three actors.

## 3. Generate the three bounded client records

~~~bash
python3 postgresql/scripts/024-lab-trace-workload.py run
~~~

Each operation uses an authenticated same-session role/database/epoch guard, a metadata query for the very connection running the operation, fixed SQL and a client process deadline. A failed identity check stops psql before the operation. The runner rechecks the full admin logging policy before each session. The private traces.jsonl file retains the operation, postmaster epoch, session identity, monotonic client duration, wall-clock interval, outcome, exit status and SQLSTATE where available.

| Operation | Client expectation | Server expectation |
|---|---|---|
| fast | SELECT 1 succeeds | Usually no duration record at 100 ms |
| slow | SELECT pg_sleep(0.25) succeeds | At least one completed-duration record |
| timeout | SET statement_timeout to 100ms; SELECT pg_sleep(2) fails | Matching server error with SQLSTATE 57014 |

A fast operation can cross the threshold under load. For timeout, require the client exit 1 for the failed psql -c command, SQLSTATE 57014 and the C-locale statement-timeout diagnostic; the runner records a fixed boolean for this specific classifier, not the diagnostic text. SQLSTATE alone cannot distinguish a timeout from a user cancellation. An outer process deadline is not proof of server cancellation. Connection/guard/setup failures do not establish success; a missing backend is recorded explicitly.

If this command fails, proceed to restoration rather than starting another workload or editing existing evidence.

## 4. Restore the original startup before offline analysis

Close any outstanding clients. Run this even if workload capture failed:

~~~bash
PG_LAB_CONFIRM_JSONLOG=yes bash postgresql/scripts/004-operations-lab.sh restore-primary-jsonlog
bash postgresql/scripts/004-operations-lab.sh verify
~~~

The fixed controller checks the expected temporary runtime, configuration baseline and absence of other primary clients. It stops the verified primary cleanly, starts normally without the temporary options and checks the new epoch, original core settings and the primary/two-standby topology.

If a start/stop does not report success, it may still be in progress. Use the guarded Chapter 004 primary-status action and private logs to establish actual process state. If the primary is confirmed stopped and both standbys are healthy, use Chapter 004 start-primary for normal startup; if the temporary primary is still running, close clients and use the named restoration action. Do not use unqualified pg_ctl restart (it can reuse old options), stale PID removal, forced termination or repeated blind starts. Preserve the evidence and never assert rollback succeeded without checking runtime and replication.

Only after restoration succeeds:

~~~bash
python3 postgresql/scripts/024-lab-trace-workload.py collect
~~~

This compares named settings and sources against the private baseline, verifies a new postmaster epoch, checks the private collector directory, and copies the closed JSON file (maximum 16 MiB) to a new private evidence file. It rejects missing, partial, oversized or unexpected output. If collection fails after restoration, keep normal startup and preserve the original files; do not rerun load to recreate evidence. No workload database or schema exists to drop.

## 5. Correlate the restricted evidence

~~~bash
(
  set -o noclobber
  umask 077
  python3 postgresql/scripts/024-correlate-json-logs.py \
    "$PG_LAB_ROOT/c024-evidence/raw.jsonl" "$PG_LAB_ROOT/c024-evidence/traces.jsonl" \
    --source-id chapter004-primary-55432 --skew-ms 500 > "$PG_LAB_ROOT/c024-evidence/summary.json"
)
python3 -m json.tool "$PG_LAB_ROOT/c024-evidence/summary.json"
~~~

The helper joins the declared physical source, database, exact application tag, PID, session ID and bounded time window. Source is an inventory assertion, not authenticated provenance; take the raw file only from the corresponding run. The three records must share the same authenticated primary epoch. Query identifiers are signed bigint values serialized as strings, not invocation IDs.

Require the slow client success and a completed-duration event, and the timeout client's confirmed statement-timeout classification and matched server error 57014. Fast may be unmatched. Check actual event ordering and inspect the restricted source when distinguishing metadata/guard records from the synthetic operation. Multiple events can match the same interval; no event is asserted to be a one-to-one application span. A valid parser result is not a lab pass by itself.

The helper omits raw SQL, messages, detail, context, remote address, user values and arbitrary exception content. Unknown fields do not appear in the summary. It rejects duplicate JSON members, partial records and invalid input, bounds file/line/row sizes and fails on conflicting repeated session/line identities. It is not a general-purpose ingestion or sanitization service.

Client duration and server duration have different boundaries. Do not label their subtraction pure network latency.

## 6. Exercise parser limits offline

~~~bash
python3 -m unittest discover -s postgresql/validation -p 'test_ch024_log_correlation.py' -v
~~~

Use labeled synthetic fixtures, not edits to the raw originals. Tests cover identity/time mismatch, duplicate handling, signed query IDs, timeout classification, output allowlisting, invalid JSON, input bounds, same-session guards and mocked controller startup options. The lab is simple protocol; independently test production drivers' Parse/Bind/Execute and connection-pool tagging/reset.

## 7. Record acceptance

Retain baseline, temporary/restored settings and epoch receipts, client records, restricted raw logs, summary and verified replication evidence. Explain one slow success and one timeout with the actual operation/session boundary, while explicitly interpreting missed matches and ambiguity.

Propose production thresholds, sampling, retention, disk/collector/ingestion health, source and clock identity, restricted access, SQL/bind-value exposure control and expiry for temporary changes. Describe how application traces carry context without leaking tags across pooled requests.

Acceptance requires the observed client/server outcomes, private evidence, unchanged baseline settings and sources, no fixture objects and healthy replication. Offline tests do not certify live PostgreSQL delivery, log shutdown/rotation, topology recovery or production driver/pool behavior.

[Return to Chapter 024](../chapters/024-logs-slow-statements-and-correlation-with-application-traces.md) · [Course index](../README.md)
