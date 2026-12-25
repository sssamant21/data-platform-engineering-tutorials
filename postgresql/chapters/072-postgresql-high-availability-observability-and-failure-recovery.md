# Chapter 072 — PostgreSQL High Availability Observability and Failure Recovery

**Track:** PostgreSQL DBRE/SRE | **Baseline:** PostgreSQL 18 | **Status:** [Partial PostgreSQL 18.7 evidence](../REVIEW-071-080.md)

## 1. Mission

Build actionable PostgreSQL HA observability and a safe post-failover recovery process. Detect primary/standby degradation, DCS quorum loss, fencing failure, replication lag, stale writer routing, failed application transactions and broken backup continuity. Verify application recovery and restore redundancy. Builds on [Chapter 071 — HA Automation](071-postgresql-ha-automation-leader-election-and-failover-orchestration.md).

## 2. Operational architecture

```text
PostgreSQL primary + standbys --- pg_stat_* / logs -----------+
Patroni agents + DCS --------- leader/quorum/fencing events ---+--> metrics/logs --> alerts --> on-call
HAProxy / PgBouncer ----------- writer route / sessions -------+
Application ------------------ success, errors, retries ------+
Backup / WAL archive --------- backup age, WAL continuity -----+
                                                                |
                                                     incident timeline + recovery gates
```

PostgreSQL exposes database state but does not expose authoritative Patroni/DCS quorum and fencing state by itself. Combine database, HA manager, proxy, infrastructure and application telemetry. No single metric proves failover safety.

## 3. Golden signals and SLOs

| Signal | Source | Operational question |
|---|---|---|
| Current writable leader count | PostgreSQL + HA manager + routing | Is there exactly one authoritative writer? |
| DCS quorum and lease renewal | etcd/Patroni | Can leadership be maintained safely? |
| Fencing/watchdog result | HA manager, infrastructure audit | Can the old leader still accept writes? |
| Replica receive/replay LSN | pg_stat_replication, pg_stat_wal_receiver | Is standby eligible and current? |
| WAL retention and archive failures | pg_replication_slots, pg_stat_archiver | Is recovery continuity at risk? |
| Sync commit waits | pg_stat_activity / pg_stat_replication | Are COMMITs blocked on standby acknowledgment? |
| Proxy writer backend | HAProxy/PgBouncer | Do client writes reach the elected primary? |
| Application success/error rate | APM and synthetic writes | Is the service actually available? |
| Backup restore freshness | Backup system and restore drills | Can the system recover historically? |

Suggested SLOs must be explicitly negotiated: successful write availability, p95/p99 transaction latency, recovery time, data-loss window, replica lag, backup freshness and alert delivery. Avoid arbitrary universal thresholds.

### Measure service and safety separately

At most one writer is safe. Zero writers is an availability incident when service is required. One reachable primary cannot exclude an isolated second writer. Check the full inventory and independent fencing evidence.

Divide successful logical writes completed within the agreed deadline by eligible logical writes in the same window. Deduplicate retries by request ID. Count unresolved outcomes separately and withhold success credit. For example, 9,970 timely successes across 10,000 requests yield 99.7%. A window with no requests has no measured success rate. Track synthetic traffic separately.

## 4. PostgreSQL diagnostic SQL

Run [072 HA observability SQL](../labs/sql/072-ha-observability-inspect.sql) on each node with role-appropriate monitoring privileges:

```sql
-- Recovery includes PITR. A false result alone cannot prove writer authority.
SELECT pg_is_in_recovery() AS in_recovery, clock_timestamp() AS inspected_at;

SELECT application_name,state,sync_state,
       sent_lsn,write_lsn,flush_lsn,replay_lsn,
       write_lag,flush_lag,replay_lag
FROM pg_stat_replication;

SELECT slot_name,slot_type,active,restart_lsn,wal_status,safe_wal_size
FROM pg_replication_slots;

SELECT pid,application_name,wait_event_type,wait_event
FROM pg_stat_activity
WHERE wait_event_type='IPC' AND wait_event='SyncRep';
```

`write_lag`, `flush_lag` and `replay_lag` are not continuously updated elapsed-time backlog measures. They may be NULL on idle systems. `pg_last_xact_replay_timestamp()` can look old when there are no new commits. Correlate byte LSN gap, change rate, replay progression and application freshness.

Use short autocommit samples. Match each expected direct connection by sender, application name and peer address. A primary sees only its own WAL senders. Monitor each cascading hop independently. A successful inventory query with a missing expected row indicates a missing connection. A failed query, stale scrape or hidden column leaves the corresponding signal unknown. Never fill missing LSNs with zero.

| Observation on a stable branch | Interpretation and next check |
|---|---|
| Primary flush, standby flush and replay equal and unchanged | No measured backlog. Confirm fresh observations and a live stream before treating an old replay timestamp as idle. |
| Primary flush advances while standby flush stays flat | Inspect sender progress, network, receiver write and storage flush. Check feedback age before diagnosing a stall. |
| Standby flush advances while replay stays flat | Look for paused recovery, conflicts, resource pressure or intentional delay. |
| Replay advances more slowly than new WAL | Compare sustained gap growth against the freshness budget. |
| IPC/SyncRep on a writer | Waiting for remote confirmation. LWLock/SyncRep concerns shared synchronization state. Transaction age includes earlier work. |

If the primary generates 600 MiB and replay advances 450 MiB over 60 seconds, the gap grows at 2.5 MiB/s. A 300 MiB gap drains in about 60 seconds only if replay subsequently exceeds generation by 5 MiB/s. Discard intervals across upstream changes, restarts or timeline switches. Resample out-of-order observations.

In the two-sample lab, use actual WAL positions from the same stream. A missing position or a 0/0 placeholder yields UNKNOWN. Substituting zeros for unavailable values could otherwise produce IDLE_ALIGNED during a monitoring outage.

## 5. HA control plane monitoring

Collect Patroni leader/replica status and failover history through the installed version's supported CLI or restricted API. Collect etcd member health, leader changes, quorum status, storage alarms and lease renewal failures using authenticated etcd telemetry. Collect watchdog/fencing outcomes from a **separate authority**, not solely the node being fenced. Track HA manager process restarts and DCS latency.

A lost majority prevents a new etcd-backed election. Distinguish a renewal failure from verified quorum loss. With Patroni failsafe mode an existing primary may continue under the peer acknowledgment conditions in Chapter 071. Capture that evidence and withhold promotion when authority is uncertain. For ordinary primary clusters use the restricted /primary endpoint alongside lock, role and proxy evidence.

## 6. Alerting strategy

| Alert | Trigger concept | Priority | Required action |
|---|---|---|---|
| Dual writer suspected | More than one writable primary / inconsistent leader identity | Critical | Freeze writes and initiate split-brain response |
| DCS quorum lost | Confirmed majority unavailable | Critical | Validate fencing, stop unsafe promotions |
| Writer endpoint wrong | Proxy backend disagrees with leader | Critical | Fail closed, drain stale sessions |
| No eligible standby | No healthy candidate for failover | High | Restore redundancy |
| WAL retention risk | Low safe_wal_size / disk time-to-full | High | Repair consumer, protect WAL and disk |
| Archive failures | Increasing failed_count / no valid WAL continuity | High | Repair archive and verify backup chain |
| SyncRep blocked | Persistent synchronous wait and write errors | High | Recover standby or invoke approved policy |
| HA application probe fails | Synthetic write/read unsuccessful | High | Trace routing, DB and application |
| Telemetry stale or missing | Expected series absent or older than the collection budget | High | Check collector health, permissions and independent observations |
| Replica backlog growing | Sustained gap growth threatens freshness | High | Isolate transport, flush or replay delay |

When `safe_wal_size` is NULL, check `wal_status`, `invalidation_reason` and `max_slot_wal_keep_size`. A lost slot and an unlimited retention setting can both yield NULL. In the latter case, estimate disk headroom independently. With 60 GiB of usable free space above the reserve and sustained net growth of 10 MiB/s, the reserve is about 102 minutes away. Recalculate after changes in generation or cleanup.

Page immediately on suspected dual writers. For performance signals define evaluation, persistence and recovery windows. Test firing and resolved notifications at a lab receiver. Capture the original sample, rule transition, notification receipt and acknowledgment times. Keep a separate heartbeat for the alert pipeline.

Route alerts to named owners with deduplication, inhibition and escalation. Use multiple observations and failure-domain context to avoid paging on idle replication timestamps. Alerts should link directly to runbooks.

## 7. Failure triage decision tree

1. **Confirm impact:** app errors, failed synthetic writes, latency, active incidents and blast radius.
2. **Check single-writer invariant:** compare DCS leader, Patroni role, PostgreSQL `pg_is_in_recovery()` and proxy target. If inconsistent, stop writes.
3. **Check control plane:** DCS quorum, leader lease, watchdog/fencing and orchestration events.
4. **Check replication:** sender/receiver state, LSN progression, slot retention, synchronous commit waits and standby logs.
5. **Check routing:** DNS, proxy backend, connection pools, stale sessions and credential/TLS errors.
6. **Check recoverability:** backup freshness, archive status, storage, WAL continuity and latest recovery point.
7. **Restore safely:** fix cause, recover redundancy, reconcile ambiguous commits, verify application SLOs, then close incident.

## 8. Post-failover recovery checklist

- Prove exactly one writable leader and that old primary is fenced.
- Verify promotion timeline, DCS lease ownership, proxy routing and application reconnection.
- Reconcile timed-out transactions using idempotency keys; never assume a timeout means rollback.
- Safely rewind or rebuild the former primary; verify its new standby role and replay.
- Restore synchronous replica count, replication slots, WAL archive and backup schedules.
- Verify client latency/error rate and successful synthetic write/read checks.
- Record incident start, detection, fencing, promotion, routing, validation and redundancy restoration timestamps separately.
- Recalculate achieved RPO/RTO and capture follow-up action items.

Compare archive counters only across matching stats_reset values on the same instance. An archiver crash can bypass failed_count. Check logs, queued WAL, filesystem headroom and archive retrieval. The most recently archived filename does not establish an unbroken sequence. Verify recovery from a known backup through the promotion timeline and a known post-cutover marker in an isolated restore.

For an incident starting at 12:00:00 UTC, detected at 12:00:15, delivered at 12:00:22 and sustainably recovered at 12:02:00, detection took 15 seconds, notification transit took 7 seconds and service interruption lasted 120 seconds. If redundancy returned at 12:08:00, record that separate eight-minute interval. Compare measurements with objectives. Establish data loss through acknowledged transaction reconciliation and report unknown exposure explicitly.

## 9. Failure injection and acceptance

Use [Chapter 072 lab](../labs/072-postgresql-high-availability-observability-and-failure-recovery-lab.md), [SQL diagnostics](../labs/sql/072-ha-observability-inspect.sql) and [incident acceptance scorecard](../labs/acceptance/072-ha-observability-scorecard.csv).

| Scenario | Expected detection | Recovery evidence |
|---|---|---|
| Replica disconnect | Expected stream missing, lag may be unavailable | Standby reconnected and replay caught up |
| Synchronous standby unavailable | SyncRep waits and app write latency/errors | Eligible standby restored, policy unchanged or approved |
| DCS voter failure | Quorum/member health warning | Majority maintained and voter recovered |
| Quorum loss | Critical coordination alert | No unsafe second writer; quorum restored |
| Stale proxy backend | App probe failure / route mismatch | Endpoint corrected, stale connections drained |
| Primary failure | Restart or election evidence and client impact | If replaced, verify fencing. Confirm one writer and assess RPO/RTO |
| Backup/archive failure | Backup age/archive failure alert | Backup and WAL continuity revalidated |

A green database health check is not sufficient to pass. Mandatory gates include single-writer safety, alert delivery, transaction reconciliation, restored redundancy, application recovery and backup continuity. Unexecuted tests are **NOT VERIFIED**, not PASS.

## 10. References

- <https://www.postgresql.org/docs/18/monitoring-stats.html>
- <https://www.postgresql.org/docs/18/warm-standby.html>
- <https://www.postgresql.org/docs/18/functions-admin.html>
- <https://www.postgresql.org/docs/18/view-pg-replication-slots.html>
- <https://www.postgresql.org/docs/18/continuous-archiving.html>
- <https://patroni.readthedocs.io/en/latest/rest_api.html>
- <https://patroni.readthedocs.io/en/latest/dcs_failsafe_mode.html>
- <https://etcd.io/docs/v3.6/op-guide/failures/>
- [PostgreSQL 18 · `clock_timestamp`](https://www.postgresql.org/docs/18/functions-datetime.html#FUNCTIONS-DATETIME-TABLE)

[Previous · 071](071-postgresql-ha-automation-leader-election-and-failover-orchestration.md) · [Course index](../README.md) · [Lab 072](../labs/072-postgresql-high-availability-observability-and-failure-recovery-lab.md) · [Next · 073 — PostgreSQL Multi-Zone High Availability and Disaster Recovery Design](073-postgresql-multi-zone-high-availability-and-disaster-recovery-design.md)
