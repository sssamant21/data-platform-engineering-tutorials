# Chapter 048 — Replication Lag, Standby Conflicts and Recovery Operations

**Track:** PostgreSQL DBRE/SRE · **Baseline:** PostgreSQL 18 · **Status:** [Partial PostgreSQL 18.7 results and remaining checks](../REVIEW-041-050.md)

## 1. Mission

Diagnose PostgreSQL streaming replication lag across transport, write, flush and replay; understand hot-standby query conflicts; and recover a delayed replica without hiding data loss or disrupting production. This chapter follows [Chapter 047 — Replication Slots and WAL Retention](047-postgresql-replication-slots-wal-retention-and-failure-modes.md).

## 2. Replication data path

PostgreSQL generates WAL as changes occur. The sender streams WAL to a receiver, which writes and flushes it. The standby startup process replays the records. A committed change becomes visible to a fresh standby snapshot after replay reaches the commit. An older transaction snapshot can still see earlier data.

| Position | What it shows |
|---|---|
| Primary write LSN | WAL written on the sending primary |
| sent_lsn | WAL sent to the directly connected receiver |
| write_lsn | Last remote write position reported back |
| flush_lsn | Last remote durable position reported back |
| replay_lsn | Last remote applied position reported back |

These positions are sampled and reported asynchronously. Sender feedback can trail actual standby progress. In cascading replication, examine each hop separately. Confirm matching system identity and timeline history before comparing positions across hosts.

## 3. Primary-side metrics

```sql
WITH sample AS MATERIALIZED (SELECT pg_current_wal_lsn() AS pos)
SELECT pid,application_name,state,sync_state,reply_time,pos AS primary_write_lsn,
       sent_lsn,write_lsn,flush_lsn,replay_lsn,
       pg_wal_lsn_diff(pos,sent_lsn) AS unsent_bytes,
       pg_wal_lsn_diff(sent_lsn,write_lsn) AS send_write_bytes,
       pg_wal_lsn_diff(write_lsn,flush_lsn) AS unflushed_bytes,
       pg_wal_lsn_diff(flush_lsn,replay_lsn) AS replay_gap_bytes,
       write_lag,flush_lag,replay_lag
FROM pg_stat_replication CROSS JOIN sample;
```

The send-to-write gap includes transport, receiver writes and feedback delay. A growing gap alone cannot identify the network as the cause. Compare receiver statistics, reply timestamps and host metrics.

The interval fields measure how long recent WAL took to reach each stage and for the sender to learn about it. They overlap. Do not add them or use them as catch-up predictions. They can remain visible briefly on an idle, caught-up standby and then become null.

**Worked estimate.** At 10:00 UTC the primary write position is 900 MiB ahead of reported replay. Over 60 seconds the primary advances 300 MiB and replay advances 480 MiB. The gap shrinks by 180 MiB to 720 MiB. At a net catch-up rate of 3 MiB/s, clearing that remaining gap would take about four minutes. Recalculate across several intervals. If generation meets or exceeds replay throughput, the observed rates give no finite catch-up estimate.

## 4. Standby-side metrics

```sql
-- Recovery includes PITR. A false result alone cannot prove writer authority.
WITH sample AS MATERIALIZED (
  SELECT pg_is_in_recovery() AS in_recovery,
         pg_last_wal_receive_lsn() AS received_lsn,
         pg_last_wal_replay_lsn() AS replayed_lsn
)
SELECT in_recovery, received_lsn, replayed_lsn,
       pg_wal_lsn_diff(received_lsn,replayed_lsn) AS receive_minus_replay_bytes,
       pg_last_xact_replay_timestamp() AS last_replayed_xact_time
FROM sample;

SELECT status,receive_start_lsn,written_lsn,flushed_lsn,
       latest_end_lsn,latest_end_time,slot_name,sender_host,sender_port
FROM pg_stat_wal_receiver;

SELECT c.datid, c.datname, d.stats_reset, confl_tablespace,confl_lock,confl_snapshot,
       confl_bufferpin,confl_deadlock,confl_active_logicalslot
FROM pg_stat_database_conflicts c
JOIN pg_stat_database d ON d.datid=c.datid;
```

The [standby query](../labs/sql/048-standby.sql) checks recovery state, pause state and receiver activity without exporting SQL text. pg_last_wal_receive_lsn reports the most recent WAL received and synced through streaming. If streaming never started it can be null. It can remain unchanged while replay continues from the archive. The query reuses the displayed positions for subtraction. Receipt and replay are still sampled separately. A negative receive-minus-replay value calls for checking the WAL source and sample timing. Do not interpret it as a negative backlog.

pg_last_xact_replay_timestamp records when the last replayed commit **or abort** record was generated on the primary. Quiet periods and clock differences can make its age misleading. If the receiver is absent, investigate archive recovery, connectivity and upstream configuration. Check pg_get_wal_replay_pause_state before assuming slow apply. Never resume a paused recovery without establishing whether it is an intentional recovery target.

## 5. Hot standby conflicts

Read queries on a hot standby can conflict with recovery: vacuum cleanup records, DDL locks, dropped tablespaces, buffer pins and snapshot visibility can delay replay or force query cancellation. PostgreSQL records conflict counts in `pg_stat_database_conflicts`; these counters are cumulative and can reset.

For example, if confl_snapshot rises from 27 to 34 in five minutes with the same database identity and reset history, seven snapshot conflicts caused cancellations. A flat counter cannot exclude an ongoing wait. Correlate the startup process and active or idle-in-transaction sessions with recovery logs. Check log_recovery_conflict_waits and deadlock_timeout when evaluating log coverage. Treat counter decreases or known resets as a new baseline.

The confl_active_logicalslot column counts canceled uses of logical slots caused by old snapshots or insufficient primary wal_level. Keep it separate from reporting-query cancellations.

### Settings and tradeoffs

- `max_standby_streaming_delay`: total delay budget for applying streamed WAL before conflicting standby queries may be canceled; **not** a per-query execution timeout.
- `max_standby_archive_delay`: delay budget for applying any one archived WAL segment. Earlier conflicts can leave little time for later queries. A value of -1 allows indefinite waits for either delay setting.
- `hot_standby_feedback`: standby informs upstream about snapshots to reduce some cleanup conflicts, but can increase dead tuples and table bloat on the primary. It does not eliminate all conflict types.
- `recovery_min_apply_delay`: delays transaction commit replay relative to the primary commit time. With synchronous remote_apply this can increase commit latency upstream.
- `statement_timeout` cancels an overlong statement, including time spent waiting for locks. The session can remain connected. In an explicit transaction, handle the error and roll back before reusing the connection.
- `idle_in_transaction_session_timeout` terminates a session waiting for the client to send another command inside an open transaction. It does not limit an active query. Check the session state and review client reconnection behavior before changing either setting.

**Tradeoff:** allowing long read queries on a standby may increase recovery lag; prioritizing replay may cancel reads. Set policies by workload and SLO.

## 6. Investigation workflow

1. Establish topology, PostgreSQL versions, primary/standby roles, replication mode and recent failovers.
2. On primary, capture `pg_stat_replication`, WAL generation, `pg_replication_slots`, archiver health and filesystem pressure.
3. On standby, capture `pg_stat_wal_receiver`, receive/replay LSNs, conflicts, active sessions, wait events, disk latency and CPU.
4. Compare repeated samples to determine whether **unsent**, **unflushed** or **unreplayed** bytes are growing. Avoid diagnosing from a single sample.
5. Inspect standby logs for recovery conflicts, canceled statements, missing WAL and receiver reconnections.
6. Identify root cause: network congestion, saturated storage, CPU contention, long queries, cleanup conflicts, intentional delay, missing WAL or consumer disconnect.
7. Choose the least disruptive corrective action; document recovery risks and validate catch-up.

## 7. Incident patterns

| Symptom | Likely cause | Response |
|---|---|---|
| Expected sender row absent | Network, credentials, upstream failure | Inspect receiver logs and connectivity |
| sent/write gap grows | Network or standby write bottleneck | Measure network, receiver and disk |
| write/flush gap grows | Standby disk flush pressure | Check fsync latency, IOPS and WAL storage |
| flush/replay gap grows | Slow apply, conflicts, CPU/I/O | Inspect standby waits, conflicts and queries |
| Conflict cancellations increase | Vacuum cleanup, DDL, buffer pins | Tune query workload and standby policy |
| WAL unavailable | Slot lost or archive gap | Check local and archived WAL on the correct timeline before rebuilding |
| Replica never catches up | Sustained WAL generation exceeds replay throughput | Capacity, workload and resync assessment |
| Standby stale after idle | No new commits | Compare LSNs; do not rely on timestamp alone |

## 8. Safe recovery operations

- Prefer resolving underlying network, I/O, query or resource constraints before changing recovery parameters.
- Consider canceling a problematic standby query only after verifying ownership and impact; avoid indiscriminate backend termination.
- Treat `hot_standby_feedback` as a primary-bloat tradeoff, not a universal performance fix.
- Do not manually delete WAL, blindly drop slots, change synchronous replication quorum, or promote a lagging standby without an approved failover decision.
- If no verified source can supply required WAL, rebuild from a verified physical backup. Document expected recovery objectives, downtime and resynchronization load.
- For a planned restart, verify replica catch-up and downstream application read routing before and after maintenance.

## 9. Monitoring and alerting

Track lag by stage (LSN bytes), WAL generation and replay rates, receiver connectivity, conflict deltas, standby query cancellations, primary WAL retention, archive failures, standby disk latency, CPU, replica restart age and achieved data freshness. Alert on sustained SLO violations and projected storage exhaustion, not on a single idle timestamp.

## 10. Lab and acceptance

[Chapter 048 lab](../labs/048-replication-lag-standby-conflicts-and-recovery-operations-lab.md) uses a bounded workload and a unique committed probe. Both Chapter 004 standbys must reach the recorded WAL positions and show the expected row presence and subsequent removal in fresh snapshots. The lab does not automate failover, termination or replication reconfiguration.

**Acceptance:** distinguish lag stages; interpret conflict counters; identify a safe intervention and validate catch-up; document primary bloat and data-loss tradeoffs.

## Official references

- [Streaming replication monitoring](https://www.postgresql.org/docs/18/warm-standby.html#STREAMING-REPLICATION-MONITORING)
- [WAL and recovery functions](https://www.postgresql.org/docs/18/functions-admin.html)
- [Monitoring statistics](https://www.postgresql.org/docs/18/monitoring-stats.html)
- [Hot standby](https://www.postgresql.org/docs/18/hot-standby.html)
- [Replication settings](https://www.postgresql.org/docs/18/runtime-config-replication.html)
- [PostgreSQL 18 · `statement_timeout`, `idle_in_transaction_session_timeout`](https://www.postgresql.org/docs/18/runtime-config-client.html#GUC-STATEMENT-TIMEOUT)

[Previous · 047](047-postgresql-replication-slots-wal-retention-and-failure-modes.md) · [Course index](../README.md) · [Lab 048](../labs/048-replication-lag-standby-conflicts-and-recovery-operations-lab.md) · [Next · 049 — Replication Failover, Rejoin and Timeline Recovery](049-replication-failover-rejoin-and-timeline-recovery.md)
