# Chapter 071 — PostgreSQL HA Automation, Leader Election and Failover Orchestration

**Track:** PostgreSQL DBRE/SRE | **Baseline:** PostgreSQL 18 | **Status:** [Partial PostgreSQL 18.7 evidence](../REVIEW-071-080.md)

## 1. Mission

Design and operate automated PostgreSQL HA using a tested orchestrator, quorum-backed leader selection, leader leases, fencing, routing and controlled rejoin. Validate failover behavior under node, network and coordination failures without split-brain. Builds on [Chapter 070](070-postgresql-planned-switchover-failover-and-split-brain-prevention.md).

## 2. Reference architecture

```text
                         Application / connection pool
                                     |
                         Writer routing / HAProxy
                                     |
                         Patroni GET /primary
                                     |
           +-------------------------+-------------------------+
           |                         |                         |
      PostgreSQL A              PostgreSQL B              PostgreSQL C
      Patroni agent             Patroni agent             Patroni agent
           |                         |                         |
           +-------------------------+-------------------------+
                                     |
                       DCS: etcd quorum (3 or 5 members)
                                     |
                        Monitoring + backup/PITR + fencing
```

**Patroni is an illustrative orchestrator, not built into PostgreSQL.** Its DCS (etcd/Consul/Kubernetes, as supported by the installed Patroni version) coordinates leadership. In this etcd design, a majority is required to commit a new leadership decision. Patroni can retain an existing primary under specific DCS failsafe conditions described below. Deploy DCS voters across failure domains; two voters do not tolerate one voter failure. Avoid co-locating all voters on the same host or AZ. HAProxy or another proxy can use an authenticated/restricted leader health endpoint; routing alone is not fencing.

## 3. Core concepts

| Concept | Meaning | Failure risk |
|---|---|---|
| Leader lease / lock | Time-bounded authority to serve as primary | Expiry/renewal failure |
| DCS quorum | Majority agrees on coordination state | Minority partition cannot elect safely |
| Patroni loop | Periodic health/leadership evaluation | Delayed response or stalled process |
| TTL, loop_wait, retry_timeout | Lease, polling and retry behavior | Poor tuning increases failover time or unsafe assumptions |
| Watchdog / STONITH | Independent enforcement of demotion or isolation | Old primary may remain writable if enforcement fails |
| Leader endpoint | Routes writes to confirmed leader | Stale proxy connections |
| Replica eligibility | Candidate replay position and health | Data loss or bad promotion |
| Reinitialization | Rewind/rebuild old leader as replica | Timeline divergence |

Do not treat DCS quorum as proof that an isolated former leader has already stopped writing. Validate actual watchdog/fencing guarantees, lease enforcement and fail-closed routing. In a DCS partition, the safe outcome may be **temporary write unavailability**, not promotion.

For N voting members the majority is floor(N/2) + 1. Three voters tolerate one failure and five tolerate two. Learners do not vote. The etcd Raft leader coordinates the key-value store. The Patroni leader lock identifies the database leader. PostgreSQL synchronous acknowledgments concern WAL durability. These three decisions can involve different nodes. For example, two healthy etcd voters out of three can update the lock even if no PostgreSQL replica has the latest commit.

## 4. Control plane and data plane

Patroni agents coordinate leader state via DCS and manage PostgreSQL start, stop, promotion and follow behavior. PostgreSQL streams WAL to replicas. A proxy queries leader state and routes writes only to the elected primary. The application must handle connection failures and ambiguous COMMIT outcomes with idempotency keys and reconciliation.

**Do not run two independent failover controllers against the same cluster.** Disable conflicting cloud, operator, script or manual promotion mechanisms unless explicitly coordinated.

## 5. HA policy and safety configuration

Define RPO, RTO, failover eligibility, maximum lag, synchronous mode, DCS availability, fencing mechanism, failover cooldown and operational approvals before deploying automation. Patroni supports options such as `maximum_lag_on_failover`, `synchronous_mode`, `synchronous_mode_strict` and `watchdog`; exact settings and safety depend on installed Patroni version. Do not blindly copy a sample configuration to production.

If a backend stops waiting for synchronous replication after local commit, other sessions may already see the change. A promotion can still lose it. Reconcile these requests separately even in strict mode.

A strict synchronous policy can block writes when no eligible synchronous replica exists. A non-strict policy may favor availability with data-loss exposure. Document this tradeoff with application owners.

### Lease timing and candidate eligibility

For the documented Patroni configuration, use seconds and check `loop_wait + 2 × retry_timeout ≤ ttl`. With 10, 10 and 30 seconds the full budget is consumed. Reducing ttl alone to 20 violates the relationship. Inspect the effective dynamic settings. Detection, local restart attempts controlled by primary_start_timeout, election, replay, promotion, proxy polling and client reconnection all affect the observed interruption.

In asynchronous mode, maximum_lag_on_failover is a byte threshold against a sampled position. For planning, add WAL generated during the last ttl interval. At 4 MiB/s for 30 seconds plus a 16 MiB threshold, exposure can reach roughly 136 MiB under those assumptions. A burst changes the estimate. Validate the actual acknowledged IDs separately. Review candidate health, nofailover tags, check_timeline, branch ancestry and synchronous eligibility. A higher LSN alone cannot establish ancestry. Session overrides such as synchronous_commit=local can bypass remote waits even under a strict policy.

### Coordination failure and enforcement

With failsafe_mode disabled, failure to renew the lock beyond the retry budget normally causes the primary to demote. A stalled agent may be unable to stop PostgreSQL. In watchdog required mode a candidate that cannot activate its watchdog must refuse leadership. Verify actual reset timing and restart isolation independently. A configured device alone proves neither. For example, a 30-second TTL with a five-second safety margin gives a 25-second watchdog timeout. Subtract a 10-second loop interval and 10 seconds of retries. Only five seconds remain for disconnecting clients under those timing assumptions. Capture actual reset and lease timestamps, including any delay between lock renewal and feeding the device.

With failsafe_mode enabled, a qualifying DCS communication failure can allow the **existing** primary to continue only if all other members recorded in the failsafe topology acknowledge it through Patroni REST. A conflicting lock value or version cannot be overridden this way. A missing acknowledgment requires demotion. This exception grants no authority to elect a replacement without the DCS. Distinguish a primary isolated from etcd but still connected to its peers from one isolated from both.

## 6. Health checks and routing

For a normal Patroni primary cluster, configure the writer check to require HTTP 200 from `GET /primary` or `GET /read-write` on the matching node. These checks require the primary role and leader lock. `/leader` can also identify a standby leader, `/readiness` may admit a healthy replica and `/health` checks PostgreSQL availability. A TCP connection alone establishes no role. Withdraw failed backends and explicitly drain existing sessions. Health polling affects new connections and may leave old ones open. Validate on **every** cutover: DCS leader identity, Patroni role, `pg_is_in_recovery()`, proxy backend selection, stale connections, write success and transaction reconciliation. Health endpoints must not expose administrative operations publicly.

Example read-only PostgreSQL verification:

```sql
-- Recovery includes PITR. A false result alone cannot prove writer authority.
SELECT pg_is_in_recovery() AS in_recovery, clock_timestamp() AS checked_at;
SELECT application_name,state,sync_state,flush_lsn,replay_lsn
FROM pg_stat_replication;
```

Use [071 HA inspection SQL](../labs/sql/071-ha-automation-inspect.sql) to collect PostgreSQL state. DCS and orchestrator status must also be collected from their **version-specific** CLIs/APIs.

Check routing and existing sessions separately. Record the endpoint response and the selected backend for a new connection. For a connection opened before the change, record whether it was drained or disconnected. An HTTP result cannot establish that an earlier session lost write access.

## 7. Failover state machine

Use these as safety conditions when interpreting the controller's logs. The internal ordering of candidacy and lock operations depends on the controller.

1. Identify the failed component. A local PostgreSQL restart may restore the same leader without election.
2. Determine whether the existing leader retains authority, including any verified failsafe acknowledgments. If it does, exclude replacement promotion.
3. Require eligible ancestry, exclusive new authority and independent proof the former writer cannot serve before promotion. Keep routing closed if evidence conflicts.
4. Verify the new timeline, primary role, lock owner and writer backend before admitting traffic. Reconcile commits and restore replicas.
5. If the outcome is uncertain, preserve isolation and query the original operation. A timeout cannot justify a second promotion.

Never promote solely because one monitoring agent cannot reach the leader. The old leader may be healthy in another partition. If fencing is uncertain, halt promotion.

## 8. Failure-injection matrix

| Test | Expected safe outcome |
|---|---|
| Primary PostgreSQL process crash | Local restart may recover service. Require all promotion gates if replacing the leader |
| Primary host loss | Replacement only with authority, fencing and an eligible replica. Measure recovery |
| DCS single voter loss | Majority remains, stable leadership |
| DCS quorum loss | No new election. Check existing leader against failsafe policy |
| Primary-to-DCS partition | Demotion or isolation unless the documented failsafe conditions hold |
| Replica network partition | Exclude ineligible candidates and verify recovery against policy |
| Proxy stale connection | Old writer disconnected; clients reconnect to leader |
| Former primary returns | Rewind/rebuild as replica, never independent writer |
| All replicas lag beyond policy | No unsafe automatic promotion; alert |

Simulate only in a disposable environment with independent fencing. A test that does not exercise a partition cannot validate split-brain prevention.

## 9. Observability and runbook

Monitor leader changes, DCS health/quorum, lease renewal failures, watchdog/fencing outcomes, promotion duration, eligible replicas, WAL receive/replay lag, replication slots, synchronous commit waits, proxy backend status, client reconnect/error rate, backup/archive health, and achieved RPO/RTO.

**Incident response:** freeze manual promotion; identify authoritative leader; verify fencing and quorum; capture timelines/LSNs; verify routing; reconcile ambiguous writes; rejoin former primary safely; restore HA redundancy and backups; document timeline and corrective actions.

## 10. Acceptance gates

- At most one writable primary at every instant. Zero is safe during uncertainty. Restored service requires exactly one verified writer.
- Record quorum, lock ownership and any failsafe decisions, including periods without a usable DCS.
- Fencing verified independently; partition test cannot create two writers.
- Only eligible replica promoted within signed data-loss policy.
- Application writer endpoint follows elected leader; stale sessions handled.
- Client transaction reconciliation and idempotency demonstrated.
- Failover RPO/RTO measured; former primary safely rejoined.
- DCS and backup/WAL archive availability restored after drill.

Use the [Chapter 071 lab](../labs/071-postgresql-ha-automation-leader-election-and-failover-orchestration-lab.md), [inspection SQL](../labs/sql/071-ha-automation-inspect.sql) and [HA acceptance scorecard](../labs/acceptance/071-ha-automation-scorecard.csv). **An untested fencing or quorum gate is NOT VERIFIED, not PASS.** Full acceptance remains pending.

## References

- <https://etcd.io/docs/v3.6/learning/api/>

- <https://www.postgresql.org/docs/18/warm-standby-failover.html>
- <https://www.postgresql.org/docs/18/app-pgrewind.html>
- <https://patroni.readthedocs.io/en/latest/rest_api.html>
- <https://patroni.readthedocs.io/en/latest/dcs_failsafe_mode.html>
- <https://patroni.readthedocs.io/en/latest/replication_modes.html>
- <https://patroni.readthedocs.io/en/latest/dynamic_configuration.html>
- <https://patroni.readthedocs.io/en/latest/watchdog.html>
- <https://patroni.readthedocs.io/en/latest/patronictl.html>
- <https://etcd.io/docs/v3.6/op-guide/failures/>
- <https://etcd.io/docs/v3.6/tasks/operator/how-to-check-cluster-status/>
- <https://www.postgresql.org/docs/18/monitoring-stats.html>

### Additional primary sources

- [PostgreSQL 18 · pg_is_in_recovery](https://www.postgresql.org/docs/18/functions-admin.html)
- [PostgreSQL 18 · `clock_timestamp`](https://www.postgresql.org/docs/18/functions-datetime.html#FUNCTIONS-DATETIME-TABLE)

[Previous · 070](070-postgresql-planned-switchover-failover-and-split-brain-prevention.md) · [Course index](../README.md) · [Lab 071](../labs/071-postgresql-ha-automation-leader-election-and-failover-orchestration-lab.md) · [Next · 072 — PostgreSQL High Availability Observability and Failure Recovery](072-postgresql-high-availability-observability-and-failure-recovery.md)
