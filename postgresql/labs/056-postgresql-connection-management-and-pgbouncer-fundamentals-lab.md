# Chapter 056 — Connection Management and PgBouncer Fundamentals Lab

**PostgreSQL 18 · Dedicated PgBouncer** · [Partial PostgreSQL 18.7 results and remaining checks](../REVIEW-051-060.md)

## 1. Prepare a bounded test

Use a disposable stack with no other traffic. Preserve a direct administrative recovery path, the original configuration and a private evidence directory. Run Bash examples from the repository root with Python 3.11+ and psql 18. Do not change a shared pool.

Configure four private libpq services with explicit endpoints, port, database, user, connect_timeout=5, gssencmode=disable, sslmode=verify-full, matching CA and private password file. Require SCRAM on test connections. Verify all names and routes before opening clients.

| Service | Purpose |
|---|---|
| ch056_monitor | Direct PostgreSQL connection with authorized statistics visibility |
| ch056_direct | Direct connection as the restricted test login |
| ch056_pool | Same login and target through one dedicated transaction pool alias |
| ch056_stats | PgBouncer statistics user on the virtual pgbouncer database of that instance |

For the exercise use exactly one server slot for the test pool, zero reserve, query_wait_timeout=30 seconds and capacity for two clients plus the observer. Verify effective overrides, idle transaction limits and upstream login before starting. Set the test login's idle-in-transaction timeout to 45 seconds in the disposable fixture. Use a 10-second manual hold limit. Abort on unexpected traffic, routing, waiters, errors or resource pressure. Never increase limits to force success.

## 2. Check the [budget](../scripts/056-connection-budget.py)

Each --pool group specifies instances, distinct pools per instance, effective normal size and additional reserve. Repeat the flag for different groups. Use finite positive pool sizes. Include peak direct and auxiliary connections outside the headroom allowance. The worked example from [Chapter 056](../chapters/056-postgresql-connection-management-and-pgbouncer-fundamentals.md) is separate from the live one-slot test.

~~~bash
python3 -m unittest discover -s postgresql/tests -p test_056_budget.py
python3 postgresql/scripts/056-connection-budget.py --maximum 300 --super-reserved 3 --reserved 5 --headroom 32 --direct 20 --pool 2 4 20 5
~~~

Expect 240 pooled slots, 160 normal, 40 reserve and 40 remaining. Changing the first pool argument to 3 models rollout overlap and must return margin -60 and exit 1. Exit 2 indicates invalid input. This conservative calculation ignores tighter aggregate caps. A nonnegative margin cannot establish throughput or latency.

## 3. Establish a baseline

Run [diagnostics](sql/056-connections.sql) before, during and after the exercise. Include the observer in raw counts and label it when comparing runs. PostgreSQL sees PgBouncer's server connections. Other backend types appear separately.

~~~bash
psql -X -w -v ON_ERROR_STOP=1 -d 'service=ch056_monitor' -f postgresql/labs/sql/056-connections.sql
psql -X -w -v ON_ERROR_STOP=1 -d 'service=ch056_stats' -c 'SHOW VERSION;' -c 'SHOW DATABASES;' -c 'SHOW POOLS;' -c 'SHOW STATS;' -c 'SHOW SERVERS;'
~~~

Use individual commands on the administrative console. Preserve sanitized outputs with timestamps and the pool key. Check both TLS hops independently. Verify the client endpoint with the client connection details and configured name validation. Match server connections to PostgreSQL pg_stat_ssl and inspect the pooler's upstream certificate verification policy. A server-side TLS flag alone cannot prove hostname verification. Test wrong names and untrusted CAs separately on disposable endpoints. Require the corresponding certificate error. Correlate fresh SCRAM authentication with both endpoints.

## 4. Observe two clients sharing one server

Prepare three terminals before starting. Open the first command separately in A and B. Open the second in the observer terminal. Run each in its own shell.

~~~bash
psql -X -w -v ON_ERROR_STOP=1 -d 'service=ch056_direct'
~~~

~~~bash
psql -X -w -v ON_ERROR_STOP=1 -d 'service=ch056_stats'
~~~

First perform the direct control. In A run the following and leave the transaction open briefly.

~~~sql
BEGIN READ ONLY;
SET LOCAL statement_timeout = '5s';
SELECT pg_backend_pid() AS a_pid, current_user, current_database();
~~~

In B, enable timing with `\timing on` and run this query in autocommit.

~~~sql
SELECT pg_backend_pid() AS b_pid, current_user, current_database();
~~~

B should finish while A is still open on a different PID. Issue ROLLBACK in A within 10 seconds. Close both direct clients with `\q`. Reopen A and B separately through the same pooled service.

~~~bash
psql -X -w -v ON_ERROR_STOP=1 -d 'service=ch056_pool'
~~~

1. Repeat A's transaction, then B's timed query. Start the timer at A's BEGIN. B should wait.
2. Immediately run SHOW POOLS; and SHOW SERVERS; separately in the observer. For the exact alias and user, expect one linked server, one waiting client and no idle server. Capture maxwait and maxwait_us. The direct monitor should see A idle in transaction if sampled in time.
3. Issue ROLLBACK in A within 10 seconds even if sampling is incomplete. Leave A connected. B should finish with A's former backend PID when the server connection remains healthy. Recheck that cl_waiting returns to zero. Compare B's elapsed time with the deliberate hold and direct baseline.
4. If the server was replaced, the queue sample was missed or a client timed out, record the result as inconclusive or failed. Check server lifetime, mode, alias, effective limits and disconnect logs. Same PID alone cannot prove queueing. On interruption, roll back or close A immediately and close B.

This test demonstrates the mechanism. For capacity acceptance, separately measure equal-duration direct and pooled trials at approved concurrency and identical transaction mix. Record completions per second, latency percentiles, failures, peak server sockets and queue drain time against predefined objectives. Stop on sustained growth or breached limits.

## 5. Check compatibility and restore

Repeat the one-slot test on a separate session-pool alias. After A rolls back, B should still wait until A disconnects. Close A promptly within the same 10-second limit. In both modes compare SHOW statement_timeout before BEGIN, after SET LOCAL and after rollback.

For a separate two-server transaction test, start A alone on a fresh pool and release its backend. Have B begin a transaction and verify it holds A's previous PID. While B holds that backend, execute A's next transaction and require a different PID. Roll back both within 10 seconds. If reassignment cannot be shown, leave compatibility pending. Test named protocol statements with the application driver and record max_prepared_statements. SQL PREPARE is a different feature. Check listener, temporary table and lock usage against the chapter matrix.

Close test sessions. Restore the prior configuration using the deployment's documented reload or restart process. Verify the effective mode, fresh connections, original security policy, no waiters and no abandoned transactions. Idle server connections can remain open. Preserve sanitized records and separately mark budget, both TLS and SCRAM hops, direct control, queued reuse, workload, compatibility and recovery as passed, failed or pending. Offline results cover only the arithmetic.

[Return to Chapter 056](../chapters/056-postgresql-connection-management-and-pgbouncer-fundamentals.md) · [Course index](../README.md)
