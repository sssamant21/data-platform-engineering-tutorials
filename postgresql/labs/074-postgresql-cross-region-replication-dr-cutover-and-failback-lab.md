# Chapter 074 — Cross-Region Replication, DR Cutover and Failback Lab

**PostgreSQL 18 · Isolated regional simulation · [Partial PostgreSQL 18.7 evidence](../REVIEW-071-080.md)**

## 1. Decide which drill is safe

Use two disposable regions with independent storage, access, routing, recovery channels and a lab-only writer service. A begins as the sole writer. B is a direct physical streaming standby for the planned exercise. Use fresh environments for each scenario. Label shared infrastructure as simulated. A backup-only recovery target belongs in the isolated restore exercise.

Assign the controller, incident commander and data-loss decision owner. Record the accepted loss, interruption, free-space reserve and restoration deadlines. Require tested exclusion of every old-region writer, including automatic replacements and restart paths. Without independent fencing use tabletop and isolated restore only. Stop on uncertain authority, unexpected topology or threatened storage. Never inject production faults.

## 2. Baseline and bounded interruption

From the postgresql directory use direct, TLS-verified monitoring profiles. Run [the inspection](sql/074-cross-region-dr-inspect.sql) on each member with control-function and statistics visibility.

~~~bash
psql -X "service=${NODE_SERVICE:?}" -f labs/sql/074-cross-region-dr-inspect.sql
~~~

Record membership, system identifier, source and target addresses, current timeline history, direct upstream, slot owner, archive destination, keys, proxy routing and actual application commit settings. The checkpoint timeline may lag promotion. Verify the current source timeline with independent controller and WAL history evidence. Check the roles of both regional controllers.

Use the [Chapter 070 fixture and ledger](070-postgresql-planned-switchover-failover-and-split-brain-prevention-lab.md) in lab070. Point its writer service only at this drill's proxy. Record unique UUIDs externally before each attempt. Reconcile any warning or timeout before proceeding.

For a separate degradation test interrupt only the simulated replication link with automatic restoration and independent observation. Monitor slot status, archive retrieval, free space and receive versus replay. Archive recovery may continue during a stream outage. Restore the link before either safety budget expires, then verify the expected stream and catch-up.

## 3. Planned A to B transfer

Freeze all application and background writers except the designated marker session. Resolve remaining transactions through their owners. Commit a fresh marker through the proxy using the Chapter 070 probe. Capture its returned UUID and post-commit flush position as EVENT_ID and BARRIER. Record CLUSTER_ID and the active source timeline as decimal SOURCE_TLI. Use the verified direct B profile, IP and port. Set UPSTREAM to the literal source hostname or IP configured in the receiver and UPSTREAM_PORT to its port.

~~~bash
psql -X "service=${TARGET_SERVICE:?}" -v cluster_id="${CLUSTER_ID:?}" \
  -v target_ip="${TARGET_IP:?}" -v target_port="${TARGET_PORT:?}" \
  -v upstream="${UPSTREAM:?}" -v upstream_port="${UPSTREAM_PORT:?}" \
  -v source_tli="${SOURCE_TLI:?}" -v barrier="${BARRIER:?}" \
  -v event_id="${EVENT_ID:?}" -f labs/sql/074-check-barrier.sql
~~~

After a receiver restart, a streaming connection can report a receive or flush position behind WAL already replayed from local storage. Inspect all three positions. A visible old marker is insufficient. If the approved topology or writer freeze has changed, discard the attempt and repeat the full planned procedure with a new final marker. Never lower the barrier to make the check pass.

Require a zero exit and the same UUID from the [standby check](sql/074-check-barrier.sql). Run it before isolating the upstream. It compares supplied evidence and cannot prove that the marker was final or that the source is fenced. Keep the freeze enforced. Invalidate the check on any intervening business write, upstream change, timeline change or incomplete evidence. A planned move requires full convergence through the agreed barrier.

## 4. Sudden source loss

Start from a separate healthy baseline and use the approved isolated failure harness. Record the first failed application request and preserve the external ledger. A final source sample may be impossible. Record the last trusted source observation, its age, candidate replay and recoverable archive history. Do not invent a final barrier or require a live receiver after disconnection. Document missing and uncertain transactions. Escalate unknown or out-of-policy exposure. Without a documented decision authorizing the assessed risk, keep routing closed.

## 5. Transfer controls for both scenarios

1. Verify independent exclusion of A and its local promotion paths. Record the effective fence time and target identities. A failed health check or DNS change is insufficient.
2. Require one authorized operation on B. On timeout preserve isolation and investigate the original request. Never submit a second promotion on an uncertain result.
3. Confirm authoritative leadership, expected timeline ancestry, recovery ended, usable synchronous policy and a viable archive destination. Recheck the planned marker where applicable.
4. Redirect the gated writer endpoint, recycle pools and verify a fresh UUID through a new application connection. Compare all recovered IDs with the ledger using Chapter 070. Record the first sustained service recovery and separately the time to restore redundancy. Reconcile downstream effects before restarting jobs.

## 6. Failback and restore evidence

Keep A isolated from application traffic. Preserve divergent evidence before managed rewind or rebuild from B. Verify A follows B in recovery and sees the B-only canary. Schedule a new planned operation. Reverse the roles in section 3, generate a new UUID and barrier on B, supply B's current timeline and upstream identity, and check A directly. Never reuse the original A barrier. Repeat section 5 with B fenced before A promotion. Verify both pre-cutover and B-era transactions after return.

Independently restore a pre-cutover backup copy into a fresh isolated target with no external jobs or live archive writes. Retrieve timeline history and required WAL through the known post-promotion marker. Verify that row and application consistency. Record the backup ID, recovery target, timeline, restored marker and elapsed time. Restore duration alone cannot establish application RTO.

Complete the [scorecard](acceptance/074-cross-region-dr-scorecard.csv) per scenario. Preserve timestamps, approvals and evidence references. Mark physical separation and unexecuted recovery gates NOT VERIFIED.

[Return to Chapter 074](../chapters/074-postgresql-cross-region-replication-dr-cutover-and-failback.md) · [Course index](../README.md)
