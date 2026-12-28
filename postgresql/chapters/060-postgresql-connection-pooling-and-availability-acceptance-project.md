# Chapter 060 — PostgreSQL Connection Pooling and Availability Acceptance Project

**Track:** PostgreSQL DBRE/SRE · **Baseline:** PostgreSQL 18 and versioned PgBouncer · **Status:** [Partial PostgreSQL 18.7 results and remaining checks](../REVIEW-051-060.md)

## 1. Mission

Prove that an application's connection-pooling design meets availability, correctness, security and operational capacity requirements during normal traffic and controlled failure. This capstone integrates [Chapter 056 — Fundamentals](056-postgresql-connection-management-and-pgbouncer-fundamentals.md), [Chapter 057 — Pooling Compatibility](057-pgbouncer-pooling-modes-sizing-and-transaction-compatibility.md), [Chapter 058 — Saturation and Recovery](058-postgresql-connection-pool-saturation-timeouts-and-recovery.md), and [Chapter 059 — Monitoring and Alerting](059-postgresql-connection-pool-monitoring-capacity-and-alerting.md).

**Scope:** isolated PostgreSQL 18 + PgBouncer lab. Never run deliberate exhaustion or failover tests against production without a separately approved change window, workload impact analysis and rollback.

## 2. Reference topology

Route a bounded synthetic workload through the application's real driver and connection pool. A health-checked router distributes connections to independent PgBouncer instances A and B. Both use the same verified writer endpoint. Observe the application, each pooler and PostgreSQL separately. Keep a direct administrative connection independent of this route.

Removing A from rotation usually affects new connections first. Existing sockets may still reach A. Measure requests over both existing and newly established connections, and prove that the surviving instance can serve the offered load.

A pair of PgBouncer instances does **not** by itself provide high availability: test health checks, load balancer routing, DNS, credentials, backend reconnect, session draining and application retry semantics. If the lab has no HA PostgreSQL target, treat database failover as **not tested** rather than claiming success.

## 3. Acceptance contract

Capture baseline versions, architecture, client/driver pool settings, PostgreSQL max/reserved slots, PgBouncer pool mode and pool cardinality, approved connection budget, transaction behavior, TLS/auth configuration, traffic profile, SLOs and escalation contacts.

| Gate | Required proof | Mandatory |
|---|---|---|
| Connection budget | Aggregate backend ceiling below approved budget | Yes |
| Normal load | Throughput and p95/p99 within agreed SLO | Yes |
| Burst handling | Bounded queue age and error budget | Yes |
| Transaction correctness | No lost/duplicated committed operations | Yes |
| Session compatibility | Driver/ORM features verified | Yes |
| Security | SCRAM/TLS verified on both hops | Yes |
| Pooler disruption | Routing/recovery within recovery objective | Yes |
| PostgreSQL restart | Reconnect and reconcile after restart of the same primary | Yes |
| Database failover | Fence former writer, verify new writer and reconcile after role change | Conditional on HA scope |
| Observability | Pool queue, backend headroom, errors and alerts visible | Yes |
| Rollback | Safe reversion and post-rollback verification | Yes |

Freeze the acceptance contract before testing. Define a numeric throughput floor, latency and queue limits, maximum error fraction, minimum spare slots, maximum recovery time and required stable observation window. Count timeouts and failed checkouts against offered logical requests. Keep attempts and retries separate. Missing evidence leaves a gate unverified.

## 4. Connection-budget design

Calculate the pooled budget for each destination. Subtract superuser and privileged reserves, operational headroom and direct demand from max_connections. Keep direct demand disjoint from headroom. Sum each pool's effective normal and reserve sizes across simultaneously running instances and aliases. Evaluate user and database caps, dormant pools, canary overlap and failover routing using [Chapter 057](057-pgbouncer-pooling-modes-sizing-and-transaction-compatibility.md).

With 250 slots, 3 superuser and 5 privileged reserves, 25 held for operations and 17 direct clients, the pooled budget is 200. Suppose the contract requires at least ten unallocated pooled slots.

| Scenario | Backend ceiling | Spare slots | Decision |
|---|---:|---:|---|
| Two instances, four pools each, 20 normal plus 5 reserve | 200 | 0 | Fails the buffer requirement |
| Two instances, four pools each, 18 normal plus 4 reserve | 176 | 24 | Meets the arithmetic requirement |
| Third equally sized instance during rollout | 264 | −64 | Block this rollout |
| One surviving smaller instance | 88 | 112 | Verify throughput and queue limits with one pooler |

A lower ceiling during disruption may protect the database while increasing checkout time. Test the remaining pooler's client socket limits, file descriptors and queue drain under the same offered load.

## 5. Workload and evidence design

Generate a unique run ID, one request ID per logical operation and a separate attempt ID for each submission. Preserve the request ID and payload on retries. Keep an independent, durable client journal and workload counts outside the database. Only record an acknowledgement after COMMIT succeeds. An insertion timestamp describes when a row was built. Use the client response and a later authoritative read to verify the outcome.

Check the setup role’s default privileges before creating the fixture. The application needs schema USAGE, table SELECT and INSERT on the three request fields. Setup rolls back if it detects extra rights such as MAINTAIN, column REFERENCES or permission to delegate those grants. Inspect all other grantees separately.

The fixture enforces a unique (run_id, request_id) pair. ON CONFLICT DO NOTHING suppresses a duplicate insert even when the submitted payload differs. The [request script](../labs/sql/060-request.sql) compares the payload in a subsequent READ COMMITTED statement, so it can see a concurrent winner that was invisible to the insertion snapshot. It rejects missing or mismatched rows. Keep the fixture append-only throughout the run.

A broken connection during COMMIT leaves the outcome unknown. Stop retries, drain in-flight work, identify the authoritative primary and compare the journal with a fresh export. A missing row after an uncertain attempt remains unresolved until independently investigated. A later rejected retry cannot settle that earlier attempt. Never replay a non-idempotent write blindly.

## 6. Test matrix

| Test | Injection | Expected result |
|---|---|---|
| T01 baseline | Stable low load | SLOs met, no sustained waiters |
| T02 burst | Bounded increase in clients | Queue drains, backends within budget |
| T03 long transaction | Bound a transaction advisory lock wait | Capture the blocking edge and verify rollback |
| T04 client pool leak simulation | Temporarily hold a fixed number of application checkouts | Acquisition delay visible at app layer |
| T05 PgBouncer restart | Restart one isolated pooler with traffic routed safely | Requests recover per agreed objective |
| T06 database restart | Restart the same disposable primary without changing writer identity | Connections reestablish, transactions reconciled |
| T06H HA only | Approved role transition with former writer fenced | Exactly one writer, recovery target met and journal reconciled |
| T07 TLS/auth error | Isolate wrong host, CA and credential cases on each hop | Secure rejection and separately replayed alert evidence |
| T08 compatibility | Session state, temp tables, prepared statements | Transaction mode approved only when compatible |
| T09 telemetry loss | Replay target loss and missing metrics | Distinct test notifications and resolutions |
| T10 rollback | Restore previous routing/config | Service and correctness verified |

T05, T06 and T06H may interrupt sessions and roll back open transactions. Run only after preserving a known-good state and informing lab participants. If a test cannot be safely executed, mark it NOT VERIFIED with a reason.

## 7. Phased execution

**Phase A — Preflight:** verify topology, backups, monitoring, credentials, break-glass access and stop conditions. Run [preflight SQL](../labs/sql/060-preflight.sql) and snapshot PgBouncer admin SHOW output.

**Phase B — Baseline:** capture 10–15 minutes of steady traffic with defined throughput and latency; ensure exporter/alert health.

**Phase C — Compatibility:** test protocol prepared statements, temporary tables, session GUCs, advisory locks and transaction boundaries under chosen pooling mode.

**Phase D — Controlled failures.** Change one variable at a time. Record disruption start using a monotonic clock. Report time to first success separately from recovery time. Measure recovery from disruption until the end of the first full predeclared window meeting throughput, latency, error and queue thresholds on the intended route. For example, if first success occurs at 8 seconds and the first qualifying 30-second window starts at 14 seconds, verified recovery takes 44 seconds. A 40-second objective fails. Restore baseline before the next trial.

**Phase E — Correctness:** reconcile request IDs and committed rows. Check duplicates, missing commits and application error semantics.

**Phase F — Rollback:** restore original routing and configuration; validate auth, TLS, connection counts, latency and transaction correctness.

## 8. Metrics and alert acceptance

Collect PgBouncer `SHOW POOLS`, `SHOW STATS`, `SHOW DATABASES`, `SHOW SERVERS`; PostgreSQL `pg_stat_activity`, waits and backend limits; application acquisition p95/p99, timeouts, retries and transaction outcomes. Test alerts for sustained waiters, critical backend utilization, acquisition timeouts, exporter loss and repeated auth errors. Verify notification delivery and on-call ownership.

Use workload-specific thresholds. A transient queue is not necessarily a failure if latency and error objectives remain met; sustained wait plus customer-impacting errors is actionable.

## 9. Safe recovery ladder

1. Confirm the failure layer and preserve metrics/logs.
2. Stop new load and reduce retry fanout; protect administrative access.
3. Resolve blocking transactions or slow queries with application owner approval.
4. Use PgBouncer reconnect/drain/reload procedures appropriate to the installed version.
5. Verify endpoint routing and PostgreSQL primary identity before resuming writes. During HA tests confirm fencing through the platform control plane. A matching system identifier and pg_is_in_recovery() returning false cannot exclude another writable node. Never point rollback traffic at a former primary until it is safely rejoined and authorized.
6. Reconcile ambiguous commits using idempotency keys.
7. Roll back to the known-good topology if SLOs do not recover within the agreed objective.

Avoid indiscriminate `pg_terminate_backend`, unbounded connection storms, automatic promotion of an unverified standby, and increasing `max_connections` without memory analysis.

## 10. Acceptance scorecard

| Category | Weight |
|---|---:|
| Connection budgeting and capacity | 20 |
| Performance and burst behavior | 20 |
| Transaction and session correctness | 20 |
| Recovery, security and failover | 20 |
| Monitoring, alerting and rollback | 20 |

Award each category 20 points only after verifying all related evidence. An unresolved or skipped mandatory check blocks acceptance. Record the conditional HA scope before testing. If HA is required but unavailable, leave it pending.

**PASS requires 100/100 evidence points, all mandatory gates verified, no unresolved critical/high findings, and explicit signoff.** A skipped mandatory test is NOT ACCEPTED, not a partial PASS. Conditional HA tests must be documented as out of scope if no HA topology exists.

## 11. Deliverables

- Architecture and connection budget worksheet.
- Versioned PgBouncer/PostgreSQL configuration inventory (sanitized).
- Workload results and client request reconciliation.
- Failure-injection timeline with before/during/after metrics.
- Alert acceptance evidence and runbook links.
- Rollback proof, residual risks, owner approvals and retest date.

## 12. Hands-on lab

See [Chapter 060 lab](../labs/060-postgresql-connection-pooling-and-availability-acceptance-project-lab.md), [preflight SQL](../labs/sql/060-preflight.sql) [idempotency fixture SQL](../labs/sql/060-fixture.sql) and [reconciliation checker](../scripts/060-reconcile.py). These are safe starting materials, not an executed acceptance result.

## References

- [Default privileges](https://www.postgresql.org/docs/18/sql-alterdefaultprivileges.html)
- [PostgreSQL connection settings](https://www.postgresql.org/docs/18/runtime-config-connection.html)
- [PostgreSQL monitoring](https://www.postgresql.org/docs/18/monitoring-stats.html)
- [INSERT conflict handling](https://www.postgresql.org/docs/18/sql-insert.html)
- [Transaction isolation](https://www.postgresql.org/docs/18/transaction-iso.html)
- [Timestamp functions](https://www.postgresql.org/docs/18/functions-datetime.html)
- [Cluster information and privilege checks](https://www.postgresql.org/docs/18/functions-info.html)
- [Failover](https://www.postgresql.org/docs/18/warm-standby-failover.html)
- [COMMIT](https://www.postgresql.org/docs/18/sql-commit.html)
- [PgBouncer configuration](https://www.pgbouncer.org/config.html)
- [PgBouncer usage](https://www.pgbouncer.org/usage.html)

### Additional primary sources

- [PostgreSQL 18 · pg_is_in_recovery, pg_terminate_backend](https://www.postgresql.org/docs/18/functions-admin.html)

[Previous · 059](059-postgresql-connection-pool-monitoring-capacity-and-alerting.md) · [Course index](../README.md) · [Lab 060](../labs/060-postgresql-connection-pooling-and-availability-acceptance-project-lab.md) · [Next · 061 — PostgreSQL Backup Strategy, RPO and RTO Fundamentals](061-postgresql-backup-strategy-rpo-and-rto-fundamentals.md)
