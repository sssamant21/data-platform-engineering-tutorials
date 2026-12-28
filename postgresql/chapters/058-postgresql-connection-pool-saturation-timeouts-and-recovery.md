# Chapter 058 — PostgreSQL Connection Pool Saturation, Timeouts and Recovery

**Track:** PostgreSQL DBRE/SRE · **Baseline:** PostgreSQL 18 and versioned PgBouncer · **Status:** [Partial PostgreSQL 18.7 results and remaining checks](../REVIEW-051-060.md)

## 1. Mission

Diagnose and recover from PostgreSQL connection exhaustion and PgBouncer pool saturation while protecting in-flight transactions, application availability and administrator access. Build a measurable response based on queueing, wait events, backend budgets and transaction duration rather than reflexively increasing connection limits. This chapter follows [Chapter 057 — PgBouncer Pooling Modes and Sizing](057-pgbouncer-pooling-modes-sizing-and-transaction-compatibility.md).

## 2. Failure domains

Suppose a request fails after five seconds. Did it ever reach PostgreSQL? First find the last component that accepted work. An application waiting to borrow a connection may have sent nothing. PgBouncer can accept a client and queue its query before assigning a server. Once assigned, PostgreSQL can wait on a lock even when CPU is low.

Record acquisition start and end, connection attempts, assignment, SQL execution and the response or error. Use synchronized timestamps across systems and a monotonic clock for local elapsed times. Match the pooler instance, alias, login and backend PID with backend start time. PIDs can be reused.

A request can time out at the application pool, PgBouncer waiting queue, TCP/TLS handshake, PostgreSQL backend allocation or SQL execution. **Timeout messages alone do not identify the bottleneck.** Correlate the hop and its timestamps.

## 3. Symptoms and distinctions

| Symptom | Likely layer | Verify |
|---|---|---|
| `remaining connection slots are reserved` | PostgreSQL connection ceiling | `max_connections`, reserved slots, `pg_stat_activity` |
| `too many clients already` | PostgreSQL or PgBouncer client cap (context-dependent) | Endpoint, pooler logs and connection counters |
| PgBouncer `cl_waiting` rises | Pool queue | `SHOW POOLS`, `SHOW STATS`, queue age |
| Client-side pool acquisition timeout | App pool | Thread count, active/idle/leaked clients |
| Many `idle in transaction` sessions | App transaction lifecycle | `pg_stat_activity`, transaction age, locks |
| High `sv_active` and long waits | Busy server connections | Lock/I/O/CPU diagnosis |
| Backend count normal, latency high | Query/lock/IO bottleneck | Wait events, pg_stat_statements, traces |
| Repeated reconnects | Network, failover or credentials | Pooler/server logs and TLS errors |

## 4. Evidence for the first five minutes

1. Confirm incident scope: affected applications, error rates, p95/p99, deployment and failover history.
2. Identify the exact endpoint clients use: direct PostgreSQL, PgBouncer, cloud proxy or application pool.
3. Preserve a separate administrator connection and do not consume reserved slots with broad troubleshooting.
4. Capture PostgreSQL sessions by database/user/application/state, long transactions and wait events using the [diagnostic SQL](../labs/sql/058-diagnostics.sql).
5. Capture PgBouncer `SHOW POOLS;`, `SHOW STATS;`, `SHOW CLIENTS;`, `SHOW SERVERS;`, `SHOW DATABASES;` and `SHOW CONFIG;` through the `pgbouncer` admin database.
6. Correlate application connection-acquisition latency with PgBouncer waiting age and PostgreSQL execution latency.

## 5. Capacity math and backpressure

```text
available_application_backends =
 max_connections
 - superuser_reserved_connections
 - reserved_connections
 - operational_headroom
 - nonapplication_connections
```

`reserved_connections` and `superuser_reserved_connections` have distinct role eligibility rules. The formula is a **planning model**: actual usable slots also depend on PostgreSQL role and reservation semantics.

**Example:** 200 max connections, 3 superuser reserved, 5 reserved for privileged roles, 20 operational headroom and 12 other connections yields 160 budgeted application backends. Two PgBouncer instances each configured with 4 user/database pools and 25 server connections can demand 200 server slots before direct clients or extra reserve pools. That exceeds the budget by 40 even before a rollout overlaps old and new instances. Count headroom and direct demand once. Reduce aggregate pool caps or redesign topology.

A growing queue means arrival rate exceeds effective service rate over the observation window. Increasing pool size helps only if PostgreSQL has spare execution and memory capacity; otherwise it can amplify overload.

## 6. Choosing the right timeout

| Timeout | Layer | Purpose |
|---|---|---|
| App pool acquisition timeout | Client library | Bound waiting for app-owned connection |
| PgBouncer `query_wait_timeout` | Pooler | Disconnect a client whose query is still waiting for a server at expiry |
| PgBouncer `server_connect_timeout` | Pooler | Bound connection establishment to PostgreSQL |
| `connect_timeout` | libpq | Apply separately per host or address during connection establishment |
| `statement_timeout` | PostgreSQL | Cancel a statement including time spent acquiring locks after it reaches PostgreSQL |
| `lock_timeout` | PostgreSQL | Apply separately to each lock acquisition attempt |
| `idle_in_transaction_session_timeout` | PostgreSQL | Terminate idle-in-transaction sessions |
| `transaction_timeout` | PostgreSQL 17+ | Terminate the session if an explicit or implicit transaction runs too long. Prepared transactions are exempt |

In PgBouncer, query_wait_timeout=0 disables the assignment timeout. A queued request may then outlive the caller. Test the client deadline and confirm that abandoned work leaves the queue before retrying.

A five-second request might allocate 500 ms to application checkout, one second to pool assignment, 2.5 seconds to a single statement and one second to cleanup and response. A 300 ms lock timeout fits inside that statement budget. This example assumes warm connections. Deduct any connection setup, extra statements and retries from the remaining request deadline. Enforce the deadline in the application. Independent timers can restart on each attempt.

Keep lock_timeout shorter than an enabled statement_timeout. A transaction_timeout shorter than or equal to statement_timeout or idle_in_transaction_session_timeout takes precedence over the longer or equal setting. Session termination requires a fresh connection. A statement error in an explicit transaction generally requires rollback before reuse.

| Observation | Evidence needed |
|---|---|
| SQLSTATE 55P03 | Confirm a lock timeout message and observed wait. NOWAIT can also return this code. |
| SQLSTATE 57014 | Check the cancellation reason. A user cancellation can share the statement timeout code. |
| PgBouncer queue expiry | Correlate a waiting client, disconnect reason and absence of server assignment. A client socket error alone is inconclusive. |

## 7. Safe recovery ladder

**A. Stabilize demand.** Pause noncritical batch jobs, lower retry fanout, apply backoff with jitter and reduce application concurrency. Avoid reconnect storms.

**B. Remove root blockers.** Identify blocking chains, long transactions, I/O saturation and runaway queries. Have the owner finish or roll back an abandoned transaction. Canceling the current query cannot release a transaction held by a client that is already idle. A blocked victim may have no influence on the root blocker.

**C. Review any signal immediately before use.** Follow the Chapter 020 procedure. Recheck the exact primary, PID, backend start, role, database, transaction start, current work and blocking graph. Stop if identity or impact changes. Exclude recovery, replication, maintenance and administrative paths. A pooled backend can change requests without changing PID. Route through the application owner if the request cannot be identified reliably.

A successful pg_cancel_backend result confirms signal dispatch. Verify the affected query stopped and check transaction state. With the default zero wait, pg_terminate_backend also confirms only dispatch. A positive timeout waits for exit in milliseconds. Termination aborts open work and may trigger replacement connections. Recheck the backend, lock graph and application outcome. If the client lost a COMMIT response, reconcile by request ID before replaying a write.

**D. Choose pooler operations by effect.** PAUSE can wait for server release and queue new work until RESUME. Session pooling can require clients to disconnect. RECONNECT retires server connections as they are released and permits new ones immediately. RELOAD rereads configuration. Review effective settings and release-specific behavior before any action. Scope changes to the affected alias where supported, assign a recovery owner and predefine an abort deadline. A growing queue alone does not justify draining a pool.

**E. Capacity changes last.** Increasing `max_connections` generally requires PostgreSQL restart and may worsen memory contention. Only change after validated capacity assessment and rollback planning.

## 8. Read-only triage SQL

```sql
SELECT datname,usename,application_name,state,count(*) AS sessions
FROM pg_stat_activity WHERE backend_type='client backend' GROUP BY 1,2,3,4 ORDER BY sessions DESC;

SELECT pid,usename,application_name,state,wait_event_type,wait_event,
       clock_timestamp()-xact_start AS xact_age,
       CASE WHEN state='active' THEN clock_timestamp()-query_start END AS active_query_age,
       clock_timestamp()-state_change AS state_age
FROM pg_stat_activity
WHERE backend_type='client backend' AND pid<>pg_backend_pid()
ORDER BY xact_start NULLS LAST LIMIT 30;
```

For idle sessions query_start describes the last statement. Use state_change for idle age. The diagnostic script samples up to 30 lock waiters and 60 edges. Follow blocker chains beyond that sample if necessary. A blocker PID of zero can represent a prepared transaction. Do not signal it. Avoid rapid polling because pg_blocking_pids accesses lock manager state. Refresh snapshots between observations.

Access to other users' query text and details may require `pg_read_all_stats` or other monitoring privileges. Redact sensitive SQL before sharing. Prefer targeted inspection over unbounded query dumps.

## 9. Incident decision matrix

| Finding | Intervention | Guardrail |
|---|---|---|
| `cl_waiting` high, backend CPU low, locks high | Resolve blocker | Confirm blocking PID and transaction owner |
| `cl_waiting` high, CPU saturated | Reduce concurrency and optimize workload | Do not blindly increase pool |
| App pool exhausted, PgBouncer idle | Inspect app leak/thread starvation | Restart affected workers only if safe |
| Backend slots exhausted by idle sessions | Fix pool sizing and idle cleanup | Preserve admin/replication sessions |
| Burst after failover | Stagger reconnections, verify endpoint | Avoid synchronized retries |
| Bad credentials/TLS after rotation | Restore valid secret/trust chain | Do not weaken auth/TLS |

## 10. Recovery verification and prevention

Check fresh direct and pooled requests after reducing load. A queue can disappear because clients disconnected. Compare successful throughput with the offered load, abandoned requests and retries before declaring recovery. Verify error rates and queue age return to baseline, connection counts stay under budget, long transactions drain, p95/p99 improve and application requests succeed end-to-end. Monitor PgBouncer `cl_waiting`, maximum wait, server utilization, PostgreSQL backend count, connection failures, transaction age and app acquisition latency. Set alerts with sustained windows and environment-specific thresholds.

Document trigger, detection gap, actions, recovered metrics, data integrity checks, change history, incident timeline, and follow-up owners. Treat repeated saturation as a capacity or workload design issue rather than only a pool configuration issue.

## 11. Hands-on lab

The [Chapter 058 lab](../labs/058-postgresql-connection-pool-saturation-timeouts-and-recovery-lab.md) uses controlled small-scale contention in a disposable PostgreSQL 18 database, read-only diagnostics, and manual PgBouncer queue inspection. It includes safe cancellation and termination decision exercises and a recovery checklist.

**Acceptance:** correct layer identified, bounded queueing, preserved administrative access, no unsafe session kills, and documented rollback.

## References

- [pg_stat_activity](https://www.postgresql.org/docs/18/monitoring-stats.html)
- [Backend signals and advisory locks](https://www.postgresql.org/docs/18/functions-admin.html)
- [Blocking process information](https://www.postgresql.org/docs/18/functions-info.html)
- [libpq connection timeouts](https://www.postgresql.org/docs/18/libpq-connect.html)
- [PostgreSQL error codes](https://www.postgresql.org/docs/18/errcodes-appendix.html)
- [psql variables](https://www.postgresql.org/docs/18/app-psql.html)
- [Client connection defaults](https://www.postgresql.org/docs/18/runtime-config-connection.html)
- [Statement and transaction timeouts](https://www.postgresql.org/docs/18/runtime-config-client.html)
- [PgBouncer usage](https://www.pgbouncer.org/usage.html)
- [PgBouncer configuration](https://www.pgbouncer.org/config.html)

### Additional primary sources

- [PostgreSQL 18 · pg_stat_statements](https://www.postgresql.org/docs/18/pgstatstatements.html)
- [PostgreSQL 18 · `clock_timestamp`](https://www.postgresql.org/docs/18/functions-datetime.html#FUNCTIONS-DATETIME-TABLE)

[Previous · 057](057-pgbouncer-pooling-modes-sizing-and-transaction-compatibility.md) · [Course index](../README.md) · [Lab 058](../labs/058-postgresql-connection-pool-saturation-timeouts-and-recovery-lab.md) · [Next · 059 — PostgreSQL Connection Pool Monitoring, Capacity and Alerting](059-postgresql-connection-pool-monitoring-capacity-and-alerting.md)
