# Chapter 073 — Multi-Zone High Availability and Disaster Recovery Design Lab

**PostgreSQL 18 · Simulated zones · [Partial PostgreSQL 18.7 evidence](../REVIEW-071-080.md)**

## 1. Establish scope and stop conditions

Use three disposable nodes under one HA controller, a dedicated three-voter DCS, private writer endpoint, independent observer and recovery channel. Start with primary A and direct replicas B and C. Keep the original region and the separate DR region distinct from these zone letters. Require verified backups, independent fencing, timed restoration of faults and a named recovery owner. Exclude production resources and traffic.

Record the approved loss, interruption, latency, disk and WAL budgets. Stop further injections if evidence conflicts, restoration fails or a budget is threatened. Freeze application traffic on suspected competing writers. If fencing or independent recovery is unavailable, use only the offline model and tabletop. Label a shared host or virtual network simulation explicitly. Physical independence requires verified infrastructure placement.

## 2. Compare designs offline

From the postgresql directory run the [zone model](../scripts/zone_073.py).

~~~bash
python3 scripts/zone_073.py --voters ABC --required 1
python3 scripts/zone_073.py --voters ABC --required 2
python3 scripts/zone_073.py --voters AAB --required 1
~~~

Each voter letter places one voter. Database nodes always occupy A, B and C. The first case leaves two voters and one possible remote acknowledgment after each loss. The second preserves the same voting majority but cannot provide two remote acknowledgments. In the third case, losing A leaves only one voter. The two hypothetical successor rows for A loss are mutually exclusive alternatives. Neither result authorizes a promotion. The model assumes reachable surviving nodes and valid candidate names after reconfiguration. It ignores actual WAL state, fencing, network paths and capacity.

## 3. Collect a baseline

Map instance IDs to zones, storage, power, network paths, voters, application pools, key access, proxy endpoints and backup locations. Record shared dependencies and their failure impact. Follow [Chapter 071](071-postgresql-ha-automation-leader-election-and-failover-orchestration-lab.md) for DCS, lock, watchdog and peer checks. Run [inspection SQL](sql/073-multi-zone-ha-inspect.sql) with a direct TLS monitoring service per node and permission to read control functions.

~~~bash
psql -X "service=${NODE_SERVICE:?}" -f labs/sql/073-multi-zone-ha-inspect.sql
~~~

Match server addresses and the shared system identifier to inventory. Confirm branch ancestry independently because checkpoint timeline can lag promotion. Verify the application transaction's actual commit mode separately from the monitor. Use the [Chapter 070 marker and ledger](070-postgresql-planned-switchover-failover-and-split-brain-prevention-lab.md) through the isolated proxy. Record application success, latency and acknowledged IDs externally.

## 4. Exercise failures separately

Return to the verified baseline between runs. Use the lab controller or approved simulation harness with timed recovery. Keep the observer outside the affected zone.

| Case | Required observations |
|---|---|
| Standby process only | Stop only standby C through the lab manager. Expect three healthy voters if the DCS is unaffected. Verify redundancy alert, actual commit behavior, slot retention and catch-up. |
| Standby zone | Simulate loss of C including its voter, proxy and local application paths. Verify the remaining two voters can commit updates. Check synchronous eligibility and application latency. Repeat independently for B. |
| Primary zone | Model loss of all A dependencies. Verify separate evidence of A's exclusion and restart inhibition before a replacement becomes writable. Confirm the controller selects one eligible successor, the new timeline descends from the expected branch and the remaining follower can satisfy policy. |
| DCS majority | In a separate fenced drill remove connectivity to two voters without deleting membership. Require no competing election. Check any continuing primary against the configured failsafe rules. Restore connectivity and verify quorum before resuming normal operation. |

Use a bounded canary and independent recovery channel for a blocked synchronous policy. Reconcile uncertain outcomes before retrying. Record zero writers as unavailable and any competing writers as a safety failure. If a controller restarts a process before the zone is isolated, record only the failure actually exercised.

Measure peak write and rerouted read demand with replay and catch-up active. Compare sustained throughput and tail latency with the agreed service target. Record first interruption, recovery of sustained application writes and restoration of full redundancy independently for each zone. Check the ledger for missing acknowledgments and unresolved attempts.

## 5. Regional tabletop and isolated recovery

Verify that Region B can obtain the backup, complete WAL chain, timeline history, encryption keys, secrets, DNS, certificates, deployment artifacts and monitoring independently of Region A. Record who can disable Region A writer access and prevent automatic restart. A DNS update alone cannot do this.

For an isolated restore, use copies on fresh storage with no production routes, outbound jobs or shared archive destination. Restore through a known marker using the [DR acceptance procedure](066-postgresql-backup-and-disaster-recovery-acceptance-lab.md). Verify the target and application data. Record restore duration and the last proven point. Keep regional cutover unverified unless authority transfer, fencing, actual routing, sustained service and reconciliation were exercised in an isolated two-region drill.

## 6. Restore and score

Rejoin former writers through managed rewind or rebuild only after preserving divergent data. Verify one writer, all voters, replica catch-up, pool reconnection, slots, archiving and backup continuity. Failback requires a separate controlled switchover. Complete the [scorecard](acceptance/073-multi-zone-dr-scorecard.csv) for each profile with run ID, evidence, owner and outcome. Keep physical zone independence and regional DR unverified when only simulated.

[Return to Chapter 073](../chapters/073-postgresql-multi-zone-high-availability-and-disaster-recovery-design.md) · [Course index](../README.md)
