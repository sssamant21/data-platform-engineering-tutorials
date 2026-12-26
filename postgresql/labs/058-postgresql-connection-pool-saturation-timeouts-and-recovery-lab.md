# Chapter 058 — Connection Pool Saturation, Timeouts and Recovery Lab

**PostgreSQL 18 · Isolated PgBouncer** · [Partial PostgreSQL 18.7 results and remaining checks](../REVIEW-051-060.md)

The [chapter](../chapters/058-postgresql-connection-pool-saturation-timeouts-and-recovery.md) distinguishes a request waiting for a backend from a statement waiting inside PostgreSQL. Here the same two clients produce both conditions without changing application data.

## 1. Set limits before starting

Use a dedicated PostgreSQL 18 primary, disposable ch058_lab database and isolated PgBouncer instance with no other application traffic. Reserve advisory key pair (58,5801). Preserve configuration backups and a separate working administrator connection. Allow at most two test clients at a time. Capture versions and an approved ceiling for total client backends including observers.

Prepare private libpq services with explicit endpoints, hostname verification (sslmode=verify-full), trusted CA, gssencmode=disable, connect_timeout=5, SCRAM and protected password files. Confirm upstream TLS verification and the actual server identity independently.

| Service | Target |
|---|---|
| ch058_monitor | Direct to ch058_lab with statistics visibility |
| ch058_direct | Restricted login ch058_app directly to ch058_lab |
| ch058_pool | Same login via the transaction alias ch058_tx, no forced server user |
| ch058_console | Authorized observer on the PgBouncer virtual database pgbouncer |

Use one server slot, zero reserve and query_wait_timeout of five seconds for ch058_tx. Confirm the effective pool key, available client slots, no shorter competing timeouts and no automatic retries. Keep the idle transaction safeguard of 25 seconds in the [guard](sql/058-guard.sql). It checks basic identity, privileges and upstream TLS. It cannot establish the intended route. Stop on unexpected traffic, recovery path failure or resource pressure.

Run Bash examples from the repository root with psql 18. Prepare A, B and the observer before each timed test. Use fresh sessions between phases. **Roll back A within 15 seconds even if observation fails.** Close both test clients on any unexpected result. Never signal a backend in this exercise.

## 2. Establish baseline

Run the [direct diagnostics](sql/058-diagnostics.sql) and console observations before, during and after the tests. Keep outputs private. Capture timestamps, backend start times and exact pool keys. Repeat observations from fresh transactions.

~~~bash
psql -X -w -v ON_ERROR_STOP=1 -d 'service=ch058_monitor' -f postgresql/labs/sql/058-diagnostics.sql
psql -X -w -v ON_ERROR_STOP=1 -d 'service=ch058_console' -c 'SHOW VERSION;' -c 'SHOW DATABASES;' -c 'SHOW POOLS;' -c 'SHOW STATS;' -c 'SHOW CLIENTS;' -c 'SHOW SERVERS;'
~~~

## 3. Direct lock timeout

Open A interactively and wait for its prompt.

~~~bash
psql -X -w -v ON_ERROR_STOP=1 -d 'service=ch058_direct'
~~~

In A enter `\i postgresql/labs/sql/058-hold.sql`. The [holder](sql/058-hold.sql) must report holder-ready. Record its PID and start time. Immediately run the [waiter](sql/058-lock.sql) from B's shell.

~~~bash
psql -X -w -v ON_ERROR_STOP=1 -d 'service=ch058_direct' -f postgresql/labs/sql/058-lock.sql
~~~

During the five-second wait, run direct diagnostics from the observer. Require a Lock wait on the advisory key with B blocked by A. Expect SQLSTATE 55P03 with a lock timeout message near five seconds. B captures the immediate SQLSTATE, rolls back and probes the connection. Roll back A with `ROLLBACK;` and close it with `\q`. An early release lets B acquire the lock and fails the assertion. A missed blocking sample leaves attribution pending.

## 4. Direct statement timeout

With no holder, run the [statement probe](sql/058-statement.sql). It requests a two-second sleep with a 500 ms statement limit.

~~~bash
psql -X -w -v ON_ERROR_STOP=1 -d 'service=ch058_direct' -f postgresql/labs/sql/058-statement.sql
~~~

Require 57014, a statement timeout message, plausible elapsed time and statement-probe-recovered. Both direct scripts intentionally continue across one expected SQL error. Each restores error stopping, rolls back and checks the saved code. A successful exit alone cannot distinguish another cancellation. Unexpected codes fail via a division-by-zero assertion.

## 5. PgBouncer assignment timeout

Open a new A using the pool. First confirm a normal SELECT succeeds. Then run the same holder command from Step 3 in A.

~~~bash
psql -X -w -v ON_ERROR_STOP=1 -d 'service=ch058_pool'
~~~

Immediately submit a single autocommit request from B. This separate process should exit unsuccessfully.

~~~bash
psql -X -w -v ON_ERROR_STOP=1 -d 'service=ch058_pool' -c 'SELECT pg_backend_pid() AS ch058_queued_probe;'
~~~

While B waits, inspect SHOW POOLS and SHOW CLIENTS for ch058_tx and ch058_app. Expect one linked server, one waiting client and no idle server. The direct monitor should see A idle in transaction without B as a PostgreSQL lock waiter. Require PgBouncer's query_wait_timeout disconnect reason near five seconds. If authentication, TLS, connection establishment or client admission fails, the intended timeout remains unverified.

An upstream certificate failure can also leave a request waiting until query_wait_timeout. Check the pooler log for TLS or login errors over the same interval. Count this as a saturation test only when the intended holder occupied a healthy slot and the waiting request lacked an assignment.

Roll back and close A promptly. A vanishing queue can simply mean B disconnected. Open fresh clients for recovery verification.

## 6. Verify recovery

Run the [lock and request recheck](sql/058-recheck.sql) sequentially through each path. Keep the administrator connection open and run SELECT 1 there. Repeat the Step 2 observations after the probes finish.

~~~bash
psql -X -w -v ON_ERROR_STOP=1 -d 'service=ch058_direct' -f postgresql/labs/sql/058-recheck.sql
psql -X -w -v ON_ERROR_STOP=1 -d 'service=ch058_pool' -f postgresql/labs/sql/058-recheck.sql
~~~

Collect three consecutive quiet observations 5–10 seconds apart in this isolated exercise. Save a private JSON array of three objects using the following field names. Do not replace missing values with zero.

| Fields | Source and required value |
|---|---|
| run, elapsed_ms | Same unique run string and increasing integer milliseconds from a monotonic clock |
| pool, user | ch058_tx and ch058_app from SHOW POOLS |
| cl_waiting, sv_active | Integer zero after probes complete. Idle server sockets may remain. |
| client_backends | Sum all direct diagnostic client session groups across the instance, including observers. Compare with the approved ceiling. |
| abandoned_transactions, unexpected_errors | Integer counts of leftover test transactions and unexpected errors since the previous observation, both zero |
| admin_ok, direct_ok, pooled_ok, lock_free | JSON true only after successful admin, direct and pooled requests and successful key reacquisition on both paths |

Run the [offline checker](../scripts/058-recovery.py) with the recorded sample path, expected run ID and approved total backend ceiling. Use Python 3.11+.

~~~bash
python3 -m unittest discover -s postgresql/tests -p test_058_recovery.py
python3 postgresql/scripts/058-recovery.py --run "${RUN_ID:?required}" --budget "${BACKEND_CEILING:?required}" "${SAMPLES:?required}"
~~~

The checker evaluates supplied observations only. Preserve the original errors, blocking graph, pooler records, recovery timestamps and rollback evidence for review. Three quiet samples are a lab criterion. Production recovery also requires representative traffic, service latency and error objectives over an agreed window.

## 7. Decide and restore

Explain why canceling an idle holder cannot release its lock, why terminating a waiter leaves the blocker and why the queued client has no assigned backend to cancel. Prefer cooperative rollback. Restore previous settings and routing through a controlled drain. Recheck administrative access, effective pool mode, fresh requests and headroom. Record lock attribution, statement attribution, queue expiry, recovery and restoration separately. Leave any unobserved gate pending.

[Return to Chapter 058](../chapters/058-postgresql-connection-pool-saturation-timeouts-and-recovery.md) · [Course index](../README.md)
