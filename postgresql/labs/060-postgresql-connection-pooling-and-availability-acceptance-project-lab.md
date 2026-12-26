# Chapter 060 — Connection Pooling and Availability Acceptance Project Lab

**PostgreSQL 18 · Isolated PgBouncer stack** · [Partial PostgreSQL 18.7 results and remaining checks](../REVIEW-051-060.md)

## 1. Freeze the contract

Use the [chapter's test matrix](../chapters/060-postgresql-connection-pooling-and-availability-acceptance-project.md) on a single isolated deployment. Record build, topology, driver, pool modes, limits, workload mix, phase durations, maximum concurrency and retries, numeric objectives, stable recovery window, owners and test receiver. Preserve backups, known-good routing and credentials, independent recovery access and an abort procedure. Verify the lab before any change. Stop on ambiguous writer identity, lost admin access, data mismatch, resource ceiling breach or expired recovery deadline.

Reuse the techniques from [056](056-postgresql-connection-management-and-pgbouncer-fundamentals-lab.md), [057](057-pgbouncer-pooling-modes-sizing-and-transaction-compatibility-lab.md), [058](058-postgresql-connection-pool-saturation-timeouts-and-recovery-lab.md), [059](059-postgresql-connection-pool-monitoring-capacity-and-alerting-lab.md). Those examples use different targets. Adapt their procedures to this environment with equivalent safeguards. Never change a guarded script's database name just to make it run. Earlier receipts cannot prove this deployment passed.

Run Bash examples from the repository root with psql 18 and Python 3.11+. Prepare private libpq services with explicit endpoints, trusted CA, sslmode=verify-full, gssencmode=disable, connect_timeout=5, SCRAM and private password files. Verify upstream TLS hostname checks and SCRAM separately.

| Service | Required route |
|---|---|
| ch060_monitor | Direct PostgreSQL statistics observer on ch060_lab with access to pg_control_system() |
| ch060_owner | Direct controlled setup login ch060_owner with database CREATE and access to pg_control_system() |
| ch060_pool | Restricted login ch060_app through the test router to ch060_lab without a forced upstream user |
| ch060_console_a and ch060_console_b | Private observer services for each PgBouncer virtual pgbouncer database |

Use a fresh database. Both setup and app roles must be ordinary logins without administrative attributes. Give the app CONNECT, no memberships and no database CREATE. Confirm the owner has no unexpected default grants. Reserve the ch060 schema. Set EXPECTED_SYSTEM_ID from independent inventory. Use a new private EVIDENCE_DIR on a durable filesystem. For the smoke test set RUN_ID to a fresh identifier of 1–64 ASCII letters, digits, hyphens or underscores.

## 2. Capture and provision

Run [preflight](sql/060-preflight.sql). Check the endpoint, cluster ID, current writer, capacity and TLS against inventory before continuing. A physical standby can share its primary's system identifier.

~~~bash
set -eu
umask 077
: "${EXPECTED_SYSTEM_ID:?required}" "${RUN_ID:?required}" "${EVIDENCE_DIR:?required}"
mkdir -m 700 -- "$EVIDENCE_DIR"
psql -X -w -v ON_ERROR_STOP=1 -d 'service=ch060_monitor' -f postgresql/labs/sql/060-preflight.sql
for service in ch060_console_a ch060_console_b; do
  psql -X -w -v ON_ERROR_STOP=1 -d "service=$service" -c 'SHOW VERSION;' -c 'SHOW DATABASES;' -c 'SHOW USERS;' -c 'SHOW POOLS;' -c 'SHOW STATS;' -c 'SHOW SERVERS;'
done
~~~

**Optional regression exercise on isolated copies.** Before setup, have ch060_owner change its own default privileges for future tables in the disposable database. In separate fresh copies grant ch060_app one of MAINTAIN, REFERENCES, SELECT WITH GRANT OPTION or INSERT WITH GRANT OPTION. Each setup must fail with “Unexpected application privileges”. After the failed psql session closes, verify that to_regnamespace('ch060') is null. The earlier default change survives a setup rollback. Discard each test copy and return to clean defaults for the positive run.

Run [setup](sql/060-fixture.sql) once. The transaction refuses an existing schema. Review object ownership and ACLs afterwards. Never clear a collision by dropping existing data.

~~~bash
psql -X -w -v ON_ERROR_STOP=1 -d 'service=ch060_owner' -v expected_system_id="$EXPECTED_SYSTEM_ID" -f postgresql/labs/sql/060-fixture.sql
~~~

## 3. Exercise one logical request twice

The [request script](sql/060-request.sql) separates insert, payload verification and commit. The example below records the attempt before submission and appends the final outcome separately. Use a new run after an interrupted example. Preserve the original files for investigation.

~~~bash
(
  set -euC
  journal="$EVIDENCE_DIR/attempts.csv"
  printf '%s\n' 'run_id,request_id,payload,attempt_id,outcome' > "$journal"
  : > "$EVIDENCE_DIR/submissions.csv"
  for attempt in a1 a2; do
    printf '%s,r1,sample,%s\n' "$RUN_ID" "$attempt" >> "$EVIDENCE_DIR/submissions.csv"
    outcome=unknown
    if psql -X -w -v ON_ERROR_STOP=1 -d 'service=ch060_pool' -v run_id="$RUN_ID" -v request_id=r1 -v payload=sample -f postgresql/labs/sql/060-request.sql; then
      outcome=ack
    fi
    printf '%s,r1,sample,%s,%s\n' "$RUN_ID" "$attempt" "$outcome" >> "$journal"
    test "$outcome" = ack || exit 1
  done
)
~~~

Expect one inserted row followed by zero inserted rows and two acknowledgements. Stop on any other result. In a separate negative-control run, submit a fresh key and then reuse it with a different payload. Require the explicit mismatch error, a nonzero exit and the original payload still present. Keep this deliberate protocol violation out of the successful workload ledger.

## 4. Reconcile before moving on

Stop submissions, drain pending attempts and verify the authoritative writer. Run the [primary export](sql/060-export.sql) and [checker](../scripts/060-reconcile.py). Use the independently known two attempts and one logical request for the successful smoke test.

~~~bash
(
  set -euC
  psql -X -w -q -v ON_ERROR_STOP=1 -d 'service=ch060_owner' -v expected_system_id="$EXPECTED_SYSTEM_ID" -v run_id="$RUN_ID" -f postgresql/labs/sql/060-export.sql > "$EVIDENCE_DIR/primary.csv"
  python3 postgresql/scripts/060-reconcile.py "$EVIDENCE_DIR/attempts.csv" "$EVIDENCE_DIR/primary.csv" --submissions "$EVIDENCE_DIR/submissions.csv" --run "$RUN_ID" --attempts 2 --requests 1
)
~~~

The smoke test creates both logs with overwrite protection. Use a fresh directory for every run. The submission file has no header and records `run_id,request_id,payload,attempt_id` in that order. With `--submissions`, the checker matches each outcome to its original attempt, including the request key and payload. Completion order may differ. Omitting the option leaves this comparison to the reviewer.

For a workload run use a fresh run ID and evidence directory, the real driver and a durable submission log. Use the same CSV columns and token restrictions as the smoke test. Give every attempt a unique attempt_id even on retry. Compare all IDs against the original submissions and supply counts from the independent generator. Counts alone cannot detect a substituted attempt ID. Never infer a rollback from a timeout.

| Journal outcome | Reconciliation rule |
|---|---|
| ack | At least one acknowledgement requires exactly one matching stored row for that logical request. |
| rejected | Use only for a definitive rejection or confirmed rollback. A rejected-only key must be absent. |
| unknown | If no acknowledgement exists, a matching row resolves presence. Absence remains unresolved even after a rejected retry. |

The checker requires an acknowledged positive control and rejects missing, duplicate, unexpected or conflicting rows. Its summary describes logical keys. Review individual attempts, rejected requests and retries separately against error objectives. One stored row cannot prove that an external side effect occurred only once.

## 5. Execute and score

1. **Capacity.** Model steady state, deployment overlap, failover convergence and one-pooler operation. Reject plans below the required spare-slot buffer.
2. **T01–T04.** Capture a 10–15 minute steady baseline and a bounded burst. Measure offered and completed operations, p95/p99, timeouts, queue age and backend peaks. Hold a single advisory lock with bounded waits and cooperative rollback. Separately retain a fixed number of application checkouts until the planned release time. Verify the affected layer and full recovery.
3. **T07–T09.** Test certificate and authentication failures independently on each hop. Prove backend reassignment and driver compatibility. Replay sustained wait, failed scrape and missing gauge cases in the monitoring sandbox. Verify actual delivery and resolution at the test receiver.
4. **T05, T06 and T06H.** Follow the deployment's approved lab procedures, one disruption at a time. Verify router removal and return for one pooler. Restart the same PostgreSQL primary separately. Only run HA transition with an established fencing plan and verified single writer. Record monotonic timestamps, successful throughput and the entire recovery window. Reconcile each run before proceeding.
5. **T10.** Drain and restore known-good routing and configuration. Confirm fresh and existing client behavior, TLS, limits, queue drain, delivery health and journal correctness. Preserve private evidence before disposing of the isolated environment.

For each gate record the threshold, observed result, evidence reference, owner, status and retest date. Keep the score pending for missing mandatory evidence. Only exclude T06H if HA was outside the predeclared scope. If a mandatory restart cannot be tested safely, record the gap. The checker cannot issue signoff.

Run the offline reconciliation tests separately.

~~~bash
python3 -m unittest discover -s postgresql/tests -p test_060_reconcile.py
~~~

[Return to Chapter 060](../chapters/060-postgresql-connection-pooling-and-availability-acceptance-project.md) · [Course index](../README.md)
