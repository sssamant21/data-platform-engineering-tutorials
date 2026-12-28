# Chapter 070 — PostgreSQL Planned Switchover, Failover and Split-Brain Prevention

**Track:** PostgreSQL DBRE/SRE | **Baseline:** PostgreSQL 18 | **Status:** [Partial PostgreSQL 18.7 results and remaining checks](../REVIEW-061-070.md)

## 1. Mission

Operate PostgreSQL high availability without dual writers or silent data loss. Execute a planned switchover with verified catch-up, rehearse an unplanned failover with explicit fencing, validate application routing and transaction outcomes, and safely rejoin the former primary. Integrates [Chapter 067](067-postgresql-streaming-replication-and-high-availability-architecture.md), [068](068-postgresql-replication-slots-wal-retention-and-lag-management.md) and [069](069-postgresql-synchronous-replication-and-commit-durability.md).

## 2. Architecture and ownership

```text
                  Application write endpoint / connection pool
                                  |
                         HA leader routing
                                  |
                 +----------------+----------------+
                 |                                 |
           Primary A                          Standby B
        WAL source + writes               WAL receive/replay
                 |                                 |
                 +---------- HA manager -----------+
                               |
                     DCS/quorum + fencing
                               |
                    backup/PITR + observability
```

PostgreSQL streaming replication does **not** supply automatic fencing, distributed leader election or writer endpoint updates. Use a supported HA manager and its documented failover API, or a managed service that supplies these controls. A load balancer health check alone cannot prove single-writer safety.

## 3. Planned switchover versus unplanned failover

| Aspect | Planned switchover | Unplanned failover |
|---|---|---|
| Primary state | Healthy and reachable | Failed or uncertain |
| Writes | Drain/freeze in controlled window | Must fence old primary before promotion |
| Standby selection | Verify fully caught up | Choose best eligible candidate within data-loss policy |
| Data-loss objective | Aim for zero acknowledged transaction loss | Depends on replication and last durable WAL |
| Cutover | Controlled routing and connection drain | Fenced promotion, route update, reconciliation |
| Rejoin | Former primary demoted/rebuilt | Must prove old leader fenced and timelines reconciled |

A standby with low replay lag is not automatically eligible. Check timeline, replication health, synchronous acknowledgment policy, hardware/zone placement, replay position, promotion permissions and application readiness.

## 4. Non-negotiable split-brain controls

1. **Single authoritative leader:** quorum-backed DCS or equivalent control plane with an explicit lease/term.
2. **Fencing:** prove old primary cannot accept writes (STONITH, cloud isolation, storage/network fencing or trusted HA mechanism) before another node is writable.
3. **Fail-closed routing:** writer endpoint must route only to verified leader; stale connections must be drained.
4. **Promotion discipline:** exactly one approved promotion, tracked by incident commander and automation logs.
5. **Timeline verification:** new primary creates a new WAL timeline; capture timeline history.
6. **Old-primary reintegration:** never restart the old primary as a writable node. Rewind or rebuild it after verifying compatibility and fencing.

**Never promote a standby solely because the primary is unreachable from one observer.** Network partition can make both nodes believe they are leader.

## 5. Preflight inspection

Use [Chapter 070 inspection SQL](../labs/sql/070-ha-preflight.sql). On primary:

```sql
-- Recovery includes PITR. A false result alone cannot prove writer authority.
SELECT pg_is_in_recovery() AS in_recovery,
       pg_current_wal_flush_lsn() AS durable_lsn;
SELECT application_name,state,sync_state,sent_lsn,write_lsn,flush_lsn,replay_lsn
FROM pg_stat_replication;
SELECT slot_name,slot_type,active,restart_lsn,wal_status
FROM pg_replication_slots;
```

On standby:

```sql
-- Recovery includes PITR. A false result alone cannot prove writer authority.
SELECT pg_is_in_recovery() AS in_recovery,
       pg_last_wal_receive_lsn() AS receive_lsn,
       pg_last_wal_replay_lsn() AS replay_lsn;
```

Compare LSNs only within a compatible timeline and with the correct role context. Check synchronous policy, pending WAL, archive health, replication slots, disk headroom, client sessions and backups. Document source and destination system identifiers, timeline and endpoint ownership.

## 6. Planned switchover runbook

1. Agree on a recovery point objective (RPO, tolerated data loss) and recovery time objective (RTO, tolerated interruption). Verify the backup, archive and an independent path to fence A. Assign one controller to the change.
2. Freeze all writers including job runners, migrations, pool connections and direct clients. Resolve open and prepared transactions through their owners. Keep the freeze through verification. A quiet activity snapshot cannot prevent another write.
3. Commit a unique final marker on A with at least local flush. Sample `pg_current_wal_flush_lsn()` **after** successful commit. This barrier covers earlier WAL, including earlier asynchronous commits. Require B to have received and replayed through it on the verified branch and confirm the exact marker in a fresh snapshot. Repeat after any intervening business write. The barrier does not cover later shutdown WAL.
4. Use the manager's controlled switchover with a final catch-up check. Require evidence that A cannot resume writes **before B is promoted**. A lease alone, default read-only settings, DNS changes or one failed connection cannot fence a node. If the manager cannot enforce this ordering, stop before requesting the switch.
5. Confirm B owns the new term, is out of recovery and follows the expected timeline history. Verify A remains isolated or has safely entered standby recovery. Check the promotion record and final marker again.
6. Switch the writer route while general traffic is still frozen. Recycle pools, verify the actual server behind each connection path, check the new synchronous policy can be satisfied and commit a fresh canary through the application endpoint.
7. Restore service under the agreed redundancy policy. Verify followers, slots, backup and archive continuity. Record the first successful application transaction and sustained recovery.

### When a promotion request times out

A command can continue after its caller times out. Keep the freeze and fence in place. Query the operation ID, current term, role and timeline from independent sources. Never issue another promotion or point clients back to A while the result is uncertain. Before any promotion, abort only after the controller confirms no pending action and A is still the sole authorized writer. After promotion, recover forward on B. A return to A requires rejoin and a separate planned switchover.

## 7. Unplanned failover runbook

1. Declare incident and assess primary health from independent vantage points.
2. Stop unsafe automatic/manual promotion while fencing status is uncertain.
3. Establish quorum/leader authority; **fence the old primary** and capture evidence.
4. Compare candidate ancestry, durable receipt and replay with the last trusted writer evidence. WAL already flushed on a standby may still need replay. A larger numeric LSN on a divergent timeline does not establish eligibility. If the last acknowledged write is unknown, report the exposure as unknown and escalate under the approved loss policy.
5. Promote through the HA manager; capture promotion timestamp and timeline.
6. Verify the new leader, ancestry and continued fencing before updating routing. Drain stale sessions and test the endpoint before admitting traffic.
7. Reconcile application transactions: clients that timed out at COMMIT may have ambiguous outcomes; check idempotency keys before retrying.
8. Restore redundancy, backup/WAL archive continuity and monitoring; measure achieved RPO/RTO.

If fencing cannot be proven, **stop** and escalate rather than accepting split-brain risk.

## 8. pg_rewind and rejoin

`pg_rewind` may allow the former primary to rejoin by reconciling divergent data files, but only when the tool's prerequisites hold (data checksums or wal_log_hints, full_page_writes, required WAL, correct system ID and compatible versions). The old primary must be **stopped** and its data protected. Validate divergence, timeline history, archive availability and rollback. If prerequisites fail or confidence is low, rebuild the standby from a verified new base backup. Rewind is not a substitute for fencing.

Treat the current leader as the source and the isolated former leader as the target. Preserve divergent transactions for reconciliation before overwriting anything. Checksums or wal_log_hints must have protected the relevant history. Enabling them after divergence cannot supply missing records. Check target WAL back to the checkpoint preceding divergence and source WAL for recovery. Review copied configuration, standby.signal, upstream connection settings and slot assignments before starting under manager control. If rewind fails, keep the target isolated and rebuild from a fresh backup. Verify recovery, replay and read routing before removing isolation.

## 9. Observability and acceptance

| Signal | Why it matters |
|---|---|
| HA leader term and DCS quorum | Prevent conflicting leadership |
| Independent fence receipt, target identity and restart inhibition | Verify single-writer invariant |
| Standby receive/replay/flush LSN | Assess candidate currency |
| Writer endpoint target and pool connections | Detect stale routing |
| WAL timeline and replication slot health | Detect divergence and retention risks |
| Application idempotency reconciliation | Resolve ambiguous commits |
| Failover duration and achieved RPO | Validate SLO |
| Backup/archive health after cutover | Ensure historical recoverability |

The [Chapter 070 lab](../labs/070-postgresql-planned-switchover-failover-and-split-brain-prevention-lab.md) rehearses planned and unplanned paths using **isolated** nodes and explicit safety gates. Use [070 HA preflight SQL](../labs/sql/070-ha-preflight.sql) and [070 acceptance scorecard](../labs/acceptance/070-ha-failover-scorecard.csv).

## 10. Common failures

| Symptom | Likely cause | Safe response |
|---|---|---|
| Two writable nodes | Fencing/leadership failure | Halt writes, isolate nodes, incident escalation |
| Promotion blocked | Standby not eligible or HA lease active | Inspect HA manager and quorum |
| Stale application writes | Connection pool or DNS cache | Drain/terminate stale sessions and verify endpoint |
| Data absent after failover | Async WAL not durable on promoted standby | Quantify loss, reconcile and restore if needed |
| Old primary cannot rejoin | Divergent timeline or rewind prerequisites missing | Rebuild safely from verified backup |
| Failover succeeds but WAL grows | Broken slots or archiver | Restore archive/slot health promptly |

### Measuring the result

Use one observer clock for interruption and recovery. If writes stop at 10:00:00 and the application path resumes successfully at 10:01:15, the observed interruption is 75 seconds. Compare it with the RTO and report redundancy restoration separately. Reconcile externally acknowledged IDs against recovered rows, including gaps before the newest row. A missing acknowledgment makes that transaction uncertain. A missing **acknowledged row** is evidence of loss once the authoritative recovery state is established. Neither byte lag nor a single surviving marker proves an exact loss window.

## 11. Acceptance criteria

**PASS** requires: old primary fenced before promotion and kept isolated until safe rejoin, exactly one writable primary, documented promotion authority, verified endpoint switch, test transaction correctness, no unexplained WAL/timeline divergence, measured RPO/RTO, restored redundancy and successful rollback/rejoin rehearsal. If the lab lacks a real fencing/DCS implementation, mark automated failover and fencing **NOT VERIFIED**, not PASS.


## References

- <https://www.postgresql.org/docs/18/warm-standby-failover.html>
- <https://www.postgresql.org/docs/18/app-pg-ctl.html>
- <https://www.postgresql.org/docs/18/app-pgrewind.html>
- <https://www.postgresql.org/docs/18/monitoring-stats.html>

- <https://www.postgresql.org/docs/18/functions-admin.html>
- <https://www.postgresql.org/docs/18/functions-info.html>
- <https://www.postgresql.org/docs/18/runtime-config-wal.html>
- <https://www.postgresql.org/docs/18/view-pg-prepared-xacts.html>

### Additional primary sources

- [PostgreSQL 18 · pg_replication_slots](https://www.postgresql.org/docs/18/view-pg-replication-slots.html)

[Previous · 069](069-postgresql-synchronous-replication-and-commit-durability.md) · [Course index](../README.md) · [Lab 070](../labs/070-postgresql-planned-switchover-failover-and-split-brain-prevention-lab.md) · [Next · 071 — PostgreSQL HA Automation, Leader Election and Failover Orchestration](071-postgresql-ha-automation-leader-election-and-failover-orchestration.md)
