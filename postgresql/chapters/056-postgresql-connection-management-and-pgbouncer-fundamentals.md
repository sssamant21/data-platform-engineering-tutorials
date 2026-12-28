# Chapter 056 — PostgreSQL Connection Management and PgBouncer Fundamentals

**Track:** PostgreSQL DBRE/SRE · **Baseline:** PostgreSQL 18 · **Status:** [Partial PostgreSQL 18.7 results and remaining checks](../REVIEW-051-060.md)

## 1. Mission

Understand PostgreSQL backend connection cost, design safe connection budgets and introduce PgBouncer as a lightweight connection pooler. Diagnose pool exhaustion without blindly increasing `max_connections`. This chapter follows [Chapter 055 — Security Acceptance](055-postgresql-security-hardening-and-access-control-acceptance-lab.md).

## 2. PostgreSQL connection lifecycle

A direct application connection occupies a PostgreSQL backend even while the client is idle. With PgBouncer, distinguish three quantities. The application owns client sockets, PgBouncer maintains server connections, and PostgreSQL executes work in backends. Transaction pooling can serve several clients in turn on one backend. While a transaction remains open, even an idle client can hold that backend and make the next client wait.

PostgreSQL normally uses a separate backend process for each client connection. Idle sessions still consume process slots and resources; active queries also compete for CPU, memory, locks and I/O. `max_connections` is a ceiling, **not** a throughput target. Raising it can worsen contention and increase memory exposure.

## 3. Capacity planning

Plan for one destination primary at a time. Include all routes that could converge on it after failover.

| Step | Worked example | Remaining capacity |
|---|---|---:|
| Start with max_connections | 300 | 300 |
| Protect final superuser slots and privileged reserve | 3 + 5 | 292 |
| Hold additional operational headroom | 32 | 260 |
| Account for simultaneous direct clients outside that headroom | 20 | 240 |

PostgreSQL reserves the final superuser_reserved_connections slots for superusers. Roles with pg_use_reserved_connections privileges can also use the preceding reserved_connections tier. Keep runtime roles out of both tiers. The extra 32 slots are a planning allowance that operators must enforce. Count each direct client once. Check role and database limits separately.

Twenty pods with 25 sockets each can demand 500 client connections. For two shared PgBouncer instances with four active database-alias/user combinations each, pool size 20 and reserve 5, the configured upper estimate is **2 × 4 × (20 + 5) = 200** backends. That leaves 40 of the 240 pooled slots. A third instance during rollout raises the estimate to 300, exceeding the budget by 60. Reserve pools consume ordinary backend capacity when they open.

Count shared poolers once. For a sidecar per pod, count each sidecar as an instance. Include aliases pointing to the same PostgreSQL database, effective user and database overrides, overlapping deployments and authentication or other auxiliary connections. A forced server user can collapse pools and change the identity visible to RLS. Validate that design against Chapter 053. Aggregate caps can lower the estimate. Measure peak usage, account for skew and test failover before choosing a limit.

## 4. PgBouncer pooling modes

| Mode | Server connection returned | Benefits | Compatibility risk |
|---|---|---|---|
| Session | After client disconnect | Most session features work | Less effective reuse for long-lived clients |
| Transaction | After transaction ends | High reuse for short transactions | Session state cannot be assumed |
| Statement | After statement completes | Aggressive pooling | Not suitable for multi-statement transactions |

### Transaction compatibility

| Requirement | Transaction pooling behavior |
|---|---|
| SET LOCAL, transaction advisory locks, cursors without HOLD | Keep all uses within the same explicit transaction. |
| Session SET, session advisory locks, WITH HOLD, LISTEN | Require stable backend affinity or a redesign. Sending NOTIFY works independently of listener affinity. |
| Temporary tables | Use ON COMMIT DROP in a single transaction. Avoid preserving state between transactions. |
| Prepared statements | SQL PREPARE across transactions needs affinity. Named protocol statements require a supporting PgBouncer version and nonzero max_prepared_statements. Test the actual driver. |

A single successful repeated query can reuse the same backend by chance. Force reassignment during compatibility testing. Never use persistent session state as proof of tenant identity.

## 5. Core configuration example

```ini
[databases]
appdb = host=db.lab.test port=5432 dbname=appdb

[pgbouncer]
listen_addr = 127.0.0.1
listen_port = 6432
auth_type = scram-sha-256
auth_file = /etc/pgbouncer/userlist.txt
stats_users = pool_observer
client_tls_sslmode = require
client_tls_cert_file = /etc/pgbouncer/pool.crt
client_tls_key_file = /etc/pgbouncer/pool.key
pool_mode = transaction
default_pool_size = 20
reserve_pool_size = 5
reserve_pool_timeout = 5
max_client_conn = 500
query_wait_timeout = 10
server_tls_sslmode = verify-full
server_tls_ca_file = /etc/pgbouncer/db-ca.crt
```

This example assumes a local TCP client, matching certificates, a protected authentication file and a dedicated statistics account. It illustrates sizing controls. Use the separate one-server profile in the lab.

- **Client to pooler.** The listener requires TLS. Configure the client with sslmode=verify-full, the pooler's CA and a matching host name. Requiring encryption on the listener alone cannot verify server identity for the client.
- **Pooler to PostgreSQL.** Verify db.lab.test against the database certificate and CA. Require SCRAM in the applicable PostgreSQL HBA rule. If reusing a stored SCRAM secret upstream, the client must authenticate with SCRAM, the database entry must have no forced user and both sides need the identical secret including salt and iterations. Independently hashing the same password can yield different secrets. Keep all secrets out of logs and worksheets.

## 6. Key tuning controls

- `default_pool_size`: default server connections per PgBouncer pool (commonly per database/user combination).
- `min_pool_size`: maintains a minimum up to the pool size only when a forced user is configured for the database or a client is connected to the pool. An empty pool without a forced user can still incur connection setup on first use.
- `reserve_pool_size` and `reserve_pool_timeout`: controlled burst capacity.
- `max_client_conn`: accepted client sessions, **not** PostgreSQL server backend cap.
- `max_db_connections` / `max_user_connections`: optional aggregate limits.
- `query_wait_timeout`: bound how long clients may wait for a server connection.
- `server_idle_timeout` and `server_lifetime`: lifecycle controls; tune with backend churn in mind.

Check process file descriptor limits for client and server sockets plus operational overhead. Size each instance for realistic skew. A query_wait_timeout expiry disconnects the waiting client. Bound retries and align the waiting budget with the request deadline. PostgreSQL statement_timeout cannot limit time spent waiting for PgBouncer to assign a backend.

## 7. Operational metrics

```sql
-- Run against PostgreSQL
SELECT state,count(*) FROM pg_stat_activity WHERE backend_type='client backend' GROUP BY state ORDER BY state;
SELECT application_name,usename,datname,state,count(*)
FROM pg_stat_activity WHERE backend_type='client backend' GROUP BY 1,2,3,4 ORDER BY 5 DESC;
SELECT current_setting('max_connections') AS max_connections,
 current_setting('superuser_reserved_connections') AS superuser_reserved,
 current_setting('reserved_connections') AS reserved;
```

Connect to PgBouncer's administrative database and run `SHOW POOLS;`, `SHOW STATS;`, `SHOW CLIENTS;`, `SHOW SERVERS;`, and `SHOW DATABASES;`. Track `cl_active`, `cl_waiting`, `sv_active`, `sv_idle`, queue age, average transaction/query time, login errors and disconnects. Record SHOW VERSION and the effective mode for each pool.

- cl_active includes idle clients without queued work. sv_active counts linked servers, which may include idle transactions. Neither is a count of executing SQL statements.
- cl_waiting counts clients waiting for a server. maxwait and maxwait_us describe the oldest current wait in seconds and the fractional microsecond component. They cannot provide a latency percentile.
- Compare per-pool observations with PostgreSQL transaction age, lock waits, application request latency and errors. A queued request may be invisible to PostgreSQL. Include idle and transitional server sockets in capacity checks.

## 8. Failure scenarios

| Symptom | Likely cause | First response |
|---|---|---|
| `too many clients already` | PostgreSQL backend ceiling | Inspect aggregate pools, direct clients, reserved headroom |
| PgBouncer `cl_waiting` grows | Pool saturation or slow transactions | Check server state, locks, long transactions and workload |
| Transaction pool breaks application | Session-affine features | Switch affected workload to session pooling or redesign |
| Authentication failures | SCRAM, auth_file, auth_query or TLS mismatch | Trace both client->pooler and pooler->server |
| High churn | Aggressive connection recycling | Check server lifetime, driver and pod restarts |
| Slow requests despite low backend count | Pool wait time | Compare pool queue latency with PostgreSQL execution |
| Failover causes stale routing | Pooler backend endpoint not updated | Verify DNS/reconnect/PAUSE/RECONNECT workflow |

## 9. Production runbook

1. Baseline peak clients, active queries, connection churn, transaction duration, backend memory and failure rate.
2. Inventory app pools, worker counts, PgBouncer replicas and all direct-to-DB clients.
3. Select pooling mode per application feature requirements; test prepared statements and session state.
4. Configure TLS verification and secret rotation for both connection hops.
5. Stage pool sizes using aggregate server capacity; preserve admin and replication headroom.
6. Roll out gradually; monitor queue time, error rate, PostgreSQL backend count and application latency.
7. If latency or errors exceed agreed thresholds, stop expansion and restore the previous pool configuration or capacity-tested route. Drain gradually and verify fresh connections. Direct fallback can overwhelm the database if every client reconnects at once.

## 10. Lab and acceptance

The [Chapter 056 lab](../labs/056-postgresql-connection-management-and-pgbouncer-fundamentals-lab.md) provides PostgreSQL diagnostics, PgBouncer administrative queries, a connection-budget worksheet and controlled load/compatibility tests. It intentionally does not deploy an unreviewed PgBouncer configuration to production.

**Acceptance:** total server connections stay within budget, queueing is bounded, authentication/TLS work end-to-end and application session semantics are verified.

## Official references

- [PostgreSQL connections and authentication settings](https://www.postgresql.org/docs/18/runtime-config-connection.html)
- [Monitoring pg_stat_activity](https://www.postgresql.org/docs/18/monitoring-stats.html)
- [PgBouncer configuration](https://www.pgbouncer.org/config.html)
- [PgBouncer feature compatibility](https://www.pgbouncer.org/features.html)
- [libpq connection options](https://www.postgresql.org/docs/18/libpq-connect.html)
- [PgBouncer usage](https://www.pgbouncer.org/usage.html)
- [PostgreSQL 18 · `current_setting`](https://www.postgresql.org/docs/18/functions-admin.html#FUNCTIONS-ADMIN-SET-TABLE)

[Previous · 055](055-postgresql-security-hardening-and-access-control-acceptance-lab.md) · [Course index](../README.md) · [Lab 056](../labs/056-postgresql-connection-management-and-pgbouncer-fundamentals-lab.md) · [Next · 057 — PgBouncer Pooling Modes, Sizing and Transaction Compatibility](057-pgbouncer-pooling-modes-sizing-and-transaction-compatibility.md)
