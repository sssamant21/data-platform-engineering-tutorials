# Chapter 071 — HA Automation, Leader Election and Failover Orchestration Lab

**PostgreSQL 18 · Isolated Patroni and etcd lab · [Partial PostgreSQL 18.7 evidence](../REVIEW-071-080.md)**

## 1. Decide whether to inject failures

Use three disposable PostgreSQL nodes, three etcd voters across failure domains, one Patroni control plane and an isolated HAProxy writer address. Keep storage, credentials, DNS and member discovery separate from production. Require a verified backup, independent observation and recovery channels, tested fencing and automatic restoration of injected faults with a deadline. Record the owner, interruption limit, acceptable loss and stop conditions.

Without these controls use a tabletop exercise and record NOT VERIFIED. If two writers appear, block application traffic, preserve both histories and escalate. Stop further injections on uncertain fencing, unexpected membership, growing WAL pressure or loss of the recovery path. Never bypass Patroni to force a new primary.

## 2. Capture a healthy baseline

From the postgresql tutorial directory use the installed clients with protected TLS profiles. Set CONFIG and SCOPE to the verified Patroni lab configuration and scope, ENDPOINTS to all three verified etcd URLs and NODE_SERVICE to a direct monitoring service. Repeat the last two commands per database node, setting PRIMARY_CHECK to its HTTPS /primary URL. Use curl's protected client configuration if mutual TLS is required.

~~~bash
patronictl -c "${CONFIG:?}" list "${SCOPE:?}"
patronictl -c "$CONFIG" show-config "$SCOPE"
etcdctl --endpoints="${ENDPOINTS:?}" --write-out=table endpoint status
etcdctl --endpoints="$ENDPOINTS" --write-out=json endpoint status
etcdctl --endpoints="$ENDPOINTS" endpoint health
psql -X "service=${NODE_SERVICE:?}" -f labs/sql/071-ha-automation-inspect.sql
curl --silent --show-error --max-time 3 --output /dev/null --write-out '%{http_code}\n' "${PRIMARY_CHECK:?}"
~~~

Read the cluster and member IDs from each JSON response header. Preserve 64-bit integers when comparing them with inventory. Normalize hexadecimal and decimal representations before declaring a mismatch. Stop on an unexpected cluster ID.

Record versions, member IDs, etcd cluster ID, voter and learner roles, successful quorum operations, Patroni leader and lock revision, timeline ancestry, synchronous mode, maximum lag, check_timeline, nofailover, primary_start_timeout, failsafe_mode, peer membership and watchdog activation on every candidate. Keep credentials and raw configuration private. An endpoint status response alone does not prove a majority can commit. An etcd Raft term is separate from a Patroni lock revision.

Use the [inspection SQL](sql/071-ha-automation-inspect.sql) with access to statistics and control functions. The checkpoint timeline may trail a promotion. Match the actual server IP and port to inventory. Require one /primary HTTP 200 on the verified writer, two healthy replicas in recovery and the expected proxy backend. Investigate connection errors separately from role-based rejection. Verify archive, slot and disk health.

## 3. Record application outcomes

Use the [Chapter 070 marker workflow](070-postgresql-planned-switchover-failover-and-split-brain-prevention-lab.md) with a fresh fixture and external ledger for each run. Bind its lab070_writer service to this lab proxy and verify the actual backend inside the probe. Keep an existing application connection open across the transition and compare it with a fresh connection. Log unique request IDs, observed backend, client acknowledgment and timestamps. A rejected identity check is a stopped probe, not evidence of fencing.

## 4. Run one scenario at a time

Use the installed lab harness with a recovery observer outside the fault domain. Save the effective configuration and return to the verified baseline between cases. Do not stack faults except for the explicitly modeled partition. Observe beyond the configured retry and lease intervals within the approved deadline.

| Scenario | Evidence and decision |
|---|---|
| Primary database process crash | Distinguish recovery under the same lock from promotion. Record restart attempts and the configured grace period. |
| Primary host loss | Verify independent exclusion of the old host and prevention of a writable restart. Require an eligible replacement, exclusive authority and timeline continuity. |
| One etcd voter unavailable | Verify two voters still commit coordination updates. The etcd leader may change while the database leader stays put. |
| Majority of voters unavailable | Require no new database election. With failsafe disabled verify loss of write authority after renewal fails. With failsafe enabled check peer evidence below. |
| Primary cut off from etcd only | Under failsafe mode verify acknowledgments from every other member in the failsafe topology before accepting continued leadership. Confirm no competing promotion. |
| Primary loses etcd access and one required peer acknowledgment | Verify demotion or independent isolation before replacement. A reachable majority elsewhere alone cannot prove safety. |
| All replicas outside election policy | Verify alerting and no automatic promotion while candidates are ineligible. A period without a writer is an acceptable safety outcome. |
| Stale proxy session | Verify the old session is closed or cannot commit, then verify a new connection reaches the elected primary. A health-check transition alone is insufficient. |

Treat alternate failsafe configurations as separate isolated profiles. Never alter the live policy mid-fault. Record unexercised branches as NOT VERIFIED. Keep direct write probes away from isolated nodes. Verify exclusion through independent fencing records, server state, controller history and the client ledger.

## 5. Check replacement ordering

For a replacement only, export a CSV with the following synthetic example format. Use stable instance IDs and a single run ID. Normalize evidence to milliseconds from the same origin. Include clock error, sampling gaps and reporting uncertainty in each interval. Record effective exclusion of the former writer, acquisition of exclusive authority, actual promotion and admission of writer traffic. Never substitute a submitted fence request for completed exclusion.

~~~csv
run,event,node,earliest_ms,latest_ms
example,excluded,A,1010,1100
example,authority,B,1050,1120
example,promoted,B,1200,1250
example,routed,B,1400,1500
~~~

Run `python3 scripts/chronology_071.py events.csv` with the [offline ordering check](../scripts/chronology_071.py). ORDERED requires both prerequisites strictly before promotion and promotion strictly before routing. REVERSED indicates a contradictory sequence. Touching or overlapping required intervals are INCONCLUSIVE. Missing or inconsistent records and unterminated quoted fields are rejected. Preserve the original export and compare it with the independent observer record before accepting the ordering. Investigate all nonzero exits. This check cannot authenticate events, establish continuous exclusion or detect omitted leaders. Review all member histories independently.

## 6. Restore and assess

Remove the injected fault using the recovery channel. Restore original etcd membership and confirm quorum. During an uncertain promotion outcome keep traffic gated and check the original operation. Never repeat the request or redirect to the former leader on timeout. Preserve divergent data before managed rewind or rebuild. Verify the returning node follows the new leader in recovery, with working slots, archive retrieval and backup continuity.

Confirm one authorized writer and two healthy followers. Reconcile the ledger against the recovered database. Measure interruption from the first failed application request to sustained successful service and record time to restored redundancy separately. Compare missing acknowledged writes and unresolved outcomes with the approved recovery objectives. Unknown exposure remains unverified.

Complete the [scorecard](acceptance/071-ha-automation-scorecard.csv) with run IDs, evidence references, owners and decisions. Record separate evidence for each tested profile. All runtime gates begin pending.

[Return to Chapter 071](../chapters/071-postgresql-ha-automation-leader-election-and-failover-orchestration.md) · [Course index](../README.md)
