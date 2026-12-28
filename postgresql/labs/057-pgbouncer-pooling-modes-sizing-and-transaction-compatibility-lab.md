# Chapter 057 — PgBouncer Pooling Modes, Sizing and Transaction Compatibility Lab

**PostgreSQL 18** · [Partial PostgreSQL 18.7 results and remaining checks](../REVIEW-051-060.md)

The [chapter](../chapters/057-pgbouncer-pooling-modes-sizing-and-transaction-compatibility.md) asks whether a transaction can finish cleanly on one backend and the same client continue on another. First check capacity offline. Then use two persistent psql clients to force reassignment.

## 1. Reproduce the mixed rollout

From the repository root with Python 3.11+, run the [budget calculator](../scripts/056-connection-budget.py) for the old fleet and one smaller canary.

~~~bash
python3 postgresql/scripts/056-connection-budget.py --maximum 220 --super-reserved 3 --reserved 5 --headroom 32 --direct 25 --pool 2 3 20 5 --pool 1 3 14 3
~~~

Expect exit 1, pooled bound 201 and margin −46. Block this rollout. Exit 2 indicates invalid input. Evaluate the actual fleet and each intermediate state separately.

## 2. Establish the live baseline

Use only a disposable PostgreSQL 18 primary with one dedicated PgBouncer instance, an independent direct recovery path and no other application traffic. Preserve the original configuration and record the actual pooler, psql, driver and ORM versions. Use a private terminal with these preconfigured libpq services.

| Service | Expected route |
|---|---|
| ch057_monitor | Direct to ch057_lab with authorized statistics access |
| ch057_console | PgBouncer virtual database pgbouncer with permission for the listed SHOW commands |
| ch057_tx | Dedicated transaction alias to ch057_lab as the restricted login ch057_app |

Require explicit hosts and ports, a trusted CA, sslmode=verify-full, gssencmode=disable, connect_timeout=5, SCRAM and protected password files. Confirm upstream TLS hostname verification and SCRAM independently. Do not use a forced server user. Verify the target against inventory before running any SQL. The [guard](sql/057-guard.sql) checks the database, role, PostgreSQL major, primary state, upstream TLS and clean starting state. It cannot establish endpoint identity or pool mode.

For the test alias allow exactly two servers, no reserve, no minimum, two client slots plus console capacity and a five-second query wait timeout. Start with a fresh empty pool. Enable PostgreSQL activity tracking. Give ch057_app CONNECT and TEMPORARY on the lab database without administrative rights. Reserve advisory key pair (57,5701) for this exercise. Ensure no shorter timeouts interfere. Keep all server changes outside these scripts.

Run the [capacity snapshot](sql/057-capacity.sql) and console commands before and after. The observer counts as a client. Inspect effective per-user and per-alias overrides. Keep console output private.

~~~bash
psql -X -w -v ON_ERROR_STOP=1 -d 'service=ch057_monitor' -f postgresql/labs/sql/057-capacity.sql
psql -X -w -v ON_ERROR_STOP=1 -d 'service=ch057_console' -c 'SHOW VERSION;' -c 'SHOW CONFIG;' -c 'SHOW DATABASES;' -c 'SHOW USERS;' -c 'SHOW POOLS;' -c 'SHOW STATS;' -c 'SHOW SERVERS;'
~~~

## 3. Force reassignment

Open two terminals A and B at the repository root. Run the following command once per terminal. Preserve both connections and the psql variables in A. Prepare all four commands below before starting. Do not paste the whole sequence into one session.

~~~bash
psql -X -w -v ON_ERROR_STOP=1 -d 'service=ch057_tx'
~~~

1. In A run `\i postgresql/labs/sql/057-first.sql`. The [first transaction](sql/057-first.sql) sets a local marker, checks a temporary row and acquires a transaction advisory lock. Record the first-committed PID and backend start time.
2. In B run `\i postgresql/labs/sql/057-hold.sql`. The [holder](sql/057-hold.sql) must report the same PID and start time. Its clean marker, missing temporary table and successful lock acquisition demonstrate cleanup on that specific backend. Keep B open for at most 10 seconds. The server has a 20-second idle transaction safeguard.
3. Immediately in A run `\i postgresql/labs/sql/057-move.sql`. The [move probe](sql/057-move.sql) requires a different PID, the original backend idle in transaction, no inherited marker and a failed nonblocking attempt to acquire B's lock. Record both PIDs.
4. In B issue `ROLLBACK;` immediately, including on any failure. In A run `\i postgresql/labs/sql/057-release.sql`. The [release check](sql/057-release.sql) must reacquire and release the same lock.

Each SQL assertion uses division by zero to stop on an unexpected result. Any SQL error, timeout, reconnection or mismatched identity invalidates the trial. Roll back any open transaction in both terminals, close both with `\q` and verify no abandoned transaction or test lock remains. A missed reassignment requires a fresh trial. A leaked marker, unexpected row or lock that survives cleanup requires investigation.

## 4. Compare modes and drivers

- **Session control.** Use a separate session alias with two server slots. With A still connected after commit, B must have a different PID. A must retain its PID and start time across transactions. Do not use the transaction-mode move assertion for this control.
- **Statement control.** On a separate statement alias, test a single autocommit SELECT and verify explicit BEGIN is rejected by the pooler. Record the successful SELECT first. A client may report only a closed TLS connection after BEGIN. Match the client, alias and timestamp to the PgBouncer log entry rejecting transaction blocks in statement mode. A disconnect alone is inconclusive.
- **Driver compatibility.** Repeat the reassignment sequence in the actual application driver. Prepare a named protocol query with a bound synthetic value, execute it on the first backend, then reuse the same client handle with a different value on the second. Verify both results, backend change and driver traces. Record max_prepared_statements and automatic prepare thresholds. SQL PREPARE does not exercise protocol tracking.
- **Application checks.** Exercise tenant isolation after rollback and retry, listener behavior and required session features. Route incompatible operations through an appropriate dedicated mode and retest. The two clients above share a role and cannot prove tenant isolation.

## 5. Measure wait and service time

Use the [interval calculator](../scripts/057-pool-window.py) with two SHOW STATS snapshots for one database on the same instance. Add a verified process generation identifier and timestamps from one monotonic clock in milliseconds. Discard intervals spanning restarts, counter resets or routing changes. Without total_server_assignment_count, leave this calculation pending. Do not substitute transaction counts.

~~~bash
python3 -m unittest discover -s postgresql/tests -p test_057_window.py
python3 postgresql/scripts/057-pool-window.py postgresql/tests/057-samples.json
~~~

The [synthetic samples](../tests/057-samples.json) should yield 100 transactions/s, 20 ms per transaction, 3 ms per assignment and 2 completed transaction-seconds per second. A null mean means the denominator was zero. These examples are independent of live acceptance.

## 6. Decide and restore

Define concurrency, duration, latency, error and queue thresholds before load testing. Use Chapter 056's bounded queue exercise first. Compare equal workloads on the direct and pooled paths. Record live cl_waiting, maxwait, backend peaks, failures and application p95/p99. Stop on growing backlog, unexpected disconnects, resource pressure or any security failure. Test recovery on the isolated stack and reconcile uncertain commits before retries.

Restore the previous routing and configuration through a controlled drain. Verify fresh logins, both TLS hops, queue drain, backend limits and application behavior. Preserve sanitized timestamps, versions, traces and observations. Score capacity, reassignment, driver compatibility, security, latency and rollback separately. Leave missing evidence pending.

[Return to Chapter 057](../chapters/057-pgbouncer-pooling-modes-sizing-and-transaction-compatibility.md) · [Course index](../README.md)
