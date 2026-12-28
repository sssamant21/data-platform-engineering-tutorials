# Chapter 070 — Planned Switchover, Failover and Split-Brain Prevention Lab

**PostgreSQL 18 · Isolated HA environment** · [Partial PostgreSQL 18.7 results and remaining checks](../REVIEW-061-070.md)

## 1. Decide whether the drill can run

Use disposable nodes A and B on separate storage, a lab-only HA controller with quorum, independent fencing, a dedicated writer endpoint and verified recovery backup. Record the instance IDs, addresses, system identifier, current leader term, recovery objectives and service owner. Document the installed manager's switchover, status, fencing and abort procedures. Assign one operator and an independent observer. Use a separate fresh lab for each scenario.

If the controller cannot enforce fencing before promotion, run a tabletop only. Mark live gates NOT VERIFIED. Stop on lost quorum, uncertain fencing, identity drift, competing writers or a candidate outside the approved loss policy. Keep clients blocked and escalate. Do not try writing to the isolated node to prove the fence.

## 2. Build an external record

Run [preflight SQL](sql/070-ha-preflight.sql) on both direct endpoints in fresh monitoring sessions with access to control and statistics functions. Match both to inventory. The shared system identifier establishes cluster lineage only. Compare the receiver upstream, addresses and manager timeline history. The last checkpoint timeline can lag promotion. Require a healthy direct stream, unpaused replay, working archiving and adequate disk. Check the synchronous policy that would be effective on B if A were offline.

In a fresh lab070 database on the verified leader create the fixture once. Stop on any name collision.

~~~sql
CREATE TABLE public.ch070_marker (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
~~~

Use a TLS-verified psql service lab070_writer targeting the lab writer route with session affinity. Set CLUSTER_ID, LEADER_IP and LEADER_PORT independently from trusted inventory and current controller state. Use a new UUID for each intended transaction. Before submitting it, record the UUID as unknown in an external CSV named ledger.csv with header `id,outcome`. Keep timestamps, operation IDs, term and raw client output separately.

From the postgresql tutorial directory run the [marker probe](sql/070-marker.sql) for one recorded EVENT_ID. This script checks the backend identity inside the transaction. The controller must independently establish write authority.

~~~bash
psql -X "service=lab070_writer" -v confirm=isolated070 \
  -v cluster_id="${CLUSTER_ID:?}" -v leader_ip="${LEADER_IP:?}" \
  -v leader_port="${LEADER_PORT:?}" -v event_id="${EVENT_ID:?}" \
  -f labs/sql/070-marker.sql
~~~

Change that ledger entry to ack only on clean COMMIT acknowledgment. Preserve warnings, disconnects and ambiguous outcomes for investigation. Never retry an uncertain operation with another ID. If the barrier sample is missing, stop and reconcile before continuing. Record multiple acknowledged writes before each exercise.

## 3. Planned A to B switchover

1. Start the observer clock and freeze all writers except the designated marker session. Drain pools and jobs. Investigate every remaining transaction and prepared transaction. Keep the freeze enforced externally.
2. Commit one fresh final marker and record the returned barrier. In a new direct B session set psql variables id and barrier to the exact returned values and run the two statements below with autocommit enabled. Require all three position checks to be true before using the second result. The second statement takes a fresh snapshot after the replay check. Require both of its results to be true on the same verified branch. Missing values, paused replay or another business write invalidate the check.
3. Request one managed switchover. Capture the operation ID and ordered controller events for final catch-up, A fenced against writes and restart, then B promoted. Verify the fence independently against A's instance ID. A timeout means the operation may still be running. Keep routing closed, inspect its status and never issue a second request while uncertain.
4. Require one authorized writer, the expected new term and timeline ancestry, B out of recovery, and the final marker present on B. Verify A remains fenced or has rejoined safely in recovery. Confirm the effective synchronous policy has enough eligible responders before testing writes.
5. Recycle clients and check the writer route with traffic still gated. Update the expected leader address and port from the control plane. Commit a new canary through that route and read it back through a fresh application connection. Record elapsed time to restored service.

~~~sql
SELECT pg_is_in_recovery() AS standby,
       pg_last_wal_receive_lsn() >= :'barrier'::pg_lsn AS received,
       pg_last_wal_replay_lsn() >= :'barrier'::pg_lsn AS replayed;
SELECT pg_is_in_recovery() AS still_standby,
       EXISTS (SELECT FROM public.ch070_marker WHERE id = :'id'::uuid) AS visible;
~~~

## 4. Unplanned failure and partition

On a fresh baseline, log each attempted probe externally. Use only the controller's supported lab failure injection. Stop submissions on failure and record the first failed application request. Do not assume a final flush barrier is available. Require authoritative quorum, independent fencing evidence and candidate eligibility before promotion. Capture the operation record and repeat the leader, routing, canary and reconciliation checks above. Document any unknown exposure.

For a separate partition rehearsal require an independent recovery channel and automatic restoration of lab connectivity. Verify the minority loses write authority before a replacement serves traffic. If isolation cannot be proven, leave routing closed. Preserve evidence from both branches if divergence is suspected.

## 5. Reconcile and rejoin

After recovery has stabilized, export all rows from the verified leader in psql using the same working directory.

~~~sql
\copy (SELECT id FROM public.ch070_marker ORDER BY id) TO 'recovered.csv' WITH (FORMAT csv, HEADER true)
~~~

Run `python3 scripts/reconcile_070.py ledger.csv recovered.csv`. The [offline comparison](../scripts/reconcile_070.py) returns 1 for missing acknowledged IDs, uncertain outcomes or unexpected rows. It returns 2 for invalid input, including an unterminated quoted field. Stop on either result. A truncated file ending at a complete row may still parse. Compare the ledger with a separately retained list of attempted IDs and verify export completeness before relying on exit 0. Resolve every discrepancy against the application audit trail. A clean comparison covers only the recorded workload. Report the observed interruption separately from the time to restore redundancy.

Before promotion, abort only with controller confirmation that A remains sole leader and no operation is pending. After promotion keep B authoritative. Preserve A's divergent data and follow the [chapter rejoin checks](../chapters/070-postgresql-planned-switchover-failover-and-split-brain-prevention.md) before managed rewind or rebuild. Verify A in recovery, following B and replaying new writes. Test archive retrieval, backup continuity, slot consumers and monitoring. Returning to A requires another controlled switchover.

## 6. Acceptance

Complete the [scorecard](acceptance/070-ha-failover-scorecard.csv) with evidence references and owners. Record separate results for each scenario. Missing proof leaves the affected gate unverified. A comparison result alone cannot certify fencing, RPO or overall readiness.


[Return to Chapter 070](../chapters/070-postgresql-planned-switchover-failover-and-split-brain-prevention.md) · [Course index](../README.md)
