# Chapter 057 — PgBouncer Pooling Modes, Sizing and Transaction Compatibility

**Track:** PostgreSQL DBRE/SRE · **Baseline:** PostgreSQL 18 and PgBouncer with recorded version and effective settings · **Status:** [Partial PostgreSQL 18.7 results and remaining checks](../REVIEW-051-060.md)

## 1. Mission

Select the correct PgBouncer pooling mode for each application, calculate aggregate backend capacity, identify transaction-pooling incompatibilities, and prove that a proposed pool configuration meets availability and latency objectives. This chapter follows [Chapter 056 — Connection Management and PgBouncer Fundamentals](056-postgresql-connection-management-and-pgbouncer-fundamentals.md).

## 2. Pooling architecture and lifetime

Consider a checkout service with a request handler and a notification listener. The handler can release a backend after each short transaction. The listener depends on one persistent session. Route them through separate aliases with appropriate modes and count both aliases against the same primary if they share a destination.

PgBouncer multiplexes client connections onto a smaller number of PostgreSQL server connections. Pool identity depends on database/user mapping and configuration. More accepted client connections do not create more database execution capacity; saturated pools queue requests.

| Mode | Server released | Suitable for | Principal risk |
|---|---|---|---|
| Session | Client disconnect | Session-affine applications | Backend retained during client idle time |
| Transaction | Transaction completion | Short, independent transactions | Session state and backend affinity are not guaranteed |
| Statement | Statement completion | Simple autocommit statements | Multi-statement transactions are incompatible |

Transaction pooling **does not split a transaction** across servers; a transaction retains its backend until completion. A long transaction therefore monopolizes a server connection.

## 3. Transaction compatibility matrix

| Feature | Transaction pooling behavior | Safe approach |
|---|---|---|
| Session-level `SET` | Only supported tracked parameters such as application_name follow clients | `SET LOCAL` inside each explicit transaction |
| `SET ROLE` / `SET SESSION AUTHORIZATION` | Session affinity and identity risks | Authenticate with intended role; avoid session-level identity switching |
| Temporary tables | Persist on a particular backend; next transaction may use another | Use ON COMMIT DROP entirely within one transaction or choose session mode |
| SQL `PREPARE` / `EXECUTE` | Session-specific state | Use supported protocol prepared statements or session mode |
| Protocol prepared statements | Named statements require protocol tracking support and a nonzero tracking limit. This limit counts cached prepared statements per server connection | Verify `max_prepared_statements`, driver and installed version |
| Session-level advisory locks | Lock remains on original backend | Use transaction-level `pg_advisory_xact_lock` |
| `LISTEN` and `NOTIFY` | LISTEN needs a stable session. Sending NOTIFY works in transaction mode | Dedicated direct/session connection |
| Cursors | WITHOUT HOLD works inside a transaction. WITH HOLD needs affinity | Consume before commit or use session mode |
| Tenant GUC `app.tenant_id` | May be absent or stale | Trusted context + `SET LOCAL` per transaction; never treat client-writable GUC as identity proof |

**Key rule:** do not enable transaction pooling for a workload until the application has passed an explicit feature-by-feature compatibility test. PgBouncer normally skips server_reset_query in transaction mode. Enabling server_reset_query_always may discard state, but it cannot preserve session affinity. A successful test with application_name alone is weak evidence because PgBouncer tracks that parameter. Check an untracked local marker on the original backend after release and prove that the next transaction can run on another backend.

## 4. Aggregate sizing model

For one PostgreSQL destination, sum each distinct pool's effective normal size and reserve across all PgBouncer instances that can route there simultaneously. Include dormant aliases that may open under load, user and database overrides, sidecars and overlapping deployments. Count shared poolers once. Evaluate max_db_connections and max_user_connections within each instance. Database caps are keyed by PgBouncer database name, so aliases can have separate limits on the same destination.

Start with 220 PostgreSQL slots. Protect 3 superuser slots, 5 privileged slots and 32 additional operational slots. This leaves 180 ordinary slots for planned traffic. Reserve 25 of those for direct traffic outside the headroom allowance. The pooled budget is 155.

| Scenario | Pool calculation | Pooled bound | Margin against 155 |
|---|---|---:|---:|
| Normal fleet | 2 instances × 3 pools × (20 + 5) | 150 | +5 |
| One extra instance during rollout | 3 × 3 × (20 + 5) | 225 | −70 |
| Smaller candidate during rollout, all instances resized | 3 × 3 × (14 + 3) | 153 | +2 |
| Two old instances plus one smaller canary | 150 + 3 × (14 + 3) | 201 | −46 |

The mixed rollout still exceeds capacity. Plan a deployment sequence that fits at every step, including failover. A small positive margin warrants load testing and review of additional connections before deployment. The [Chapter 056 calculator](../scripts/056-connection-budget.py) accepts several pool groups for this purpose.

## 5. Queueing and saturation

`SHOW POOLS;` exposes client/server state such as `cl_active`, `cl_waiting`, `sv_active`, `sv_idle`, `sv_used` and waiting age where supported. `SHOW STATS;` provides throughput and timing counters; PgBouncer field names depend on version.

Treat SHOW POOLS as a current view per database alias and user. SHOW STATS aggregates by database on a single instance. Several user pools can contribute to one statistics row.

- cl_active includes idle clients. sv_active counts linked servers, including those held by idle transactions. Inspect transaction age and blockers before adding capacity.
- A rising cl_waiting and maxwait with idle servers elsewhere can indicate a hot pool, shared cap or failed server login. Idle servers in a different pool cannot necessarily absorb that queue.
- query_wait_timeout limits time awaiting assignment. Expiry disconnects the client. Coordinate the limit with application deadlines, execution time and bounded retries.

### Measure one interval

Take two cumulative samples from the same database, process generation and instance. Over 10 seconds, suppose 1,000 transactions account for 20,000,000 microseconds and 500 server assignments account for 1,500,000 microseconds of wait. That gives 100 transactions per second, 20 ms per transaction and 3 ms per assignment. A session can execute many transactions on one assignment.

The completed transactions consumed 20 backend-seconds in 10 seconds, roughly two busy backends on average under steady conditions. This includes time idle inside transactions. Transactions crossing sample boundaries can distort short windows. Never size to the mean alone. Wait totals update at assignment and can omit clients still queued or disconnected before service. Track live queue age, timeouts and application p95/p99 separately.

## 6. Production-oriented configuration

```ini
[databases]
appdb = host=db.internal port=5432 dbname=appdb pool_size=20 reserve_pool_size=5

[pgbouncer]
listen_addr = 127.0.0.1
listen_port = 6432
auth_type = scram-sha-256
auth_file = /etc/pgbouncer/userlist.txt
client_tls_sslmode = require
client_tls_cert_file = /etc/pgbouncer/pool.crt
client_tls_key_file = /etc/pgbouncer/pool.key
pool_mode = transaction
max_client_conn = 400
default_pool_size = 20
reserve_pool_size = 5
reserve_pool_timeout = 5
query_wait_timeout = 15
server_tls_sslmode = verify-full
server_tls_ca_file = /etc/pgbouncer/db-ca.crt
```

This illustrative excerpt uses local TCP and assumes protected credentials and matching certificates. Clients must verify the pooler hostname and CA with verify-full. Separately require upstream SCRAM and verify db.internal. Follow Chapter 056 for credential constraints and test both hops. Configure restricted administrative access and logging. Check installed PgBouncer documentation for parameter support. `pool_size` and `reserve_pool_size` can be overridden per database. `max_client_conn` is client capacity, not PostgreSQL server capacity.

## 7. Driver and ORM acceptance checklist

1. Inventory driver, ORM, migration tool and pooler versions.
2. Identify SQL-level PREPARE, named protocol prepared statements and automatic statement caching.
3. Detect temporary tables, session settings, advisory locks, `LISTEN`, cursors and multi-statement transactions.
4. Confirm transaction boundaries are explicit and short.
5. Test reconnects, timeouts and failover. If the connection drops during COMMIT, reconcile the outcome using the request identifier before retrying a write.
6. Test security context isolation between consecutive tenants/requests.
7. Exercise both normal load and server-side connection failures.

## 8. Operational runbook

**Preflight:** capture direct connection baseline, PostgreSQL max/reserved slots, per-pool budgets, PgBouncer `SHOW CONFIG`, `SHOW DATABASES`, `SHOW POOLS`, `SHOW STATS` and application SLOs.

**Canary:** route a small app cohort through PgBouncer; watch queue age, error rate, p95/p99 latency, PostgreSQL backends, long transactions and authentication failures. Increase traffic gradually only if gates pass.

**Rollback:** restore the previous routing or pool mode through an approved drain/reconnect procedure. Avoid killing active transactions unnecessarily. Reverify authentication, prepared statements and application behavior after rollback.

## 9. Troubleshooting decision tree

| Symptom | Verify first | Likely remediation |
|---|---|---|
| Waiting clients rise | Long transactions, backend slots, per-pool caps | Fix query/transaction duration or tune validated capacity |
| `prepared statement does not exist` | SQL vs protocol prepare, driver and `max_prepared_statements` | Compatible driver/config or session pooling |
| Temp table missing | Cross-transaction backend reassignment | Session pool or redesign |
| Tenant identity bleed | Session GUC/role changes | Trusted per-transaction context or dedicated identities |
| Admin cannot connect | Reserved headroom and direct clients | Preserve break-glass connections |
| Failover stalls | Endpoint changes and stale server connections | Controlled reconnect/drain with retry testing |

## 10. Lab and acceptance

[Chapter 057 lab](../labs/057-pgbouncer-pooling-modes-sizing-and-transaction-compatibility-lab.md) includes a read-only PostgreSQL capacity script, PgBouncer administrative probes, controlled transaction/session-state tests, and an aggregate pool-budget worksheet.

**Acceptance:** all transaction-compatibility tests pass, aggregate backend ceiling remains below approved budget, waiting time meets SLO and rollback is demonstrated.

## Official references

- [PgBouncer feature matrix](https://www.pgbouncer.org/features.html)
- [PostgreSQL transaction advisory locks](https://www.postgresql.org/docs/18/functions-admin.html)
- [PostgreSQL temporary tables](https://www.postgresql.org/docs/18/sql-createtable.html)
- [PostgreSQL activity monitoring](https://www.postgresql.org/docs/18/monitoring-stats.html)
- [PgBouncer configuration](https://www.pgbouncer.org/config.html)
- [PgBouncer usage and SHOW commands](https://www.pgbouncer.org/usage.html)
- [PostgreSQL connection settings](https://www.postgresql.org/docs/18/runtime-config-connection.html)
- [PostgreSQL SET LOCAL](https://www.postgresql.org/docs/18/sql-set.html)

[Previous · 056](056-postgresql-connection-management-and-pgbouncer-fundamentals.md) · [Course index](../README.md) · [Lab 057](../labs/057-pgbouncer-pooling-modes-sizing-and-transaction-compatibility-lab.md) · [Next · 058 — PostgreSQL Connection Pool Saturation, Timeouts and Recovery](058-postgresql-connection-pool-saturation-timeouts-and-recovery.md)
