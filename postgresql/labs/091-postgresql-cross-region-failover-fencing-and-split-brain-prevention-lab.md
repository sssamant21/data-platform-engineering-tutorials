# Chapter 091 — Cross-Region Failover, Fencing and Split-Brain Prevention Lab

**PostgreSQL 18 · Isolated disposable environment · [Partial test results](../REVIEW-091-100.md) · Acceptance pending**

## 1. Lab topology and safety

Prepare two isolated PostgreSQL 18 instances with physical streaming replication, a test application and a separate controller/fencing simulation. Use a disposable environment only. Two containers on one host can rehearse logic but **cannot** prove regional failure isolation. Never issue promotion or fencing commands against production for this exercise.

## 2. Baseline

Run [091 preflight SQL](../labs/sql/091-failover-fencing-preflight.sql) on each node. Capture role, server identity, replication positions, slots, archive health, configuration and UTC time. Record test transaction IDs on the current writer and verify their visibility on the standby.

Match each endpoint to controller inventory and record system identifier, timeline history, resource identity and observation time. The receiver timeline identifies streamed WAL, not the complete ancestry. Match the sender PID, peer address and application name to the intended standby. Check reply_time against the observation window and clock uncertainty. Stale feedback cannot establish current durability. A missing receiver row can indicate disconnection. Recheck any role transition in a new sample. Never use the read-only inspection transaction as a write probe.

For a disposable physical pair only, create this fixture once on the verified original writer using a restricted lab owner. Use a dedicated database and confirm the table reaches the candidate. Keep a separate durable log outside both instances of acknowledged IDs and timestamps.

```sql
CREATE TABLE public.ch091_marker (
  operation_id text PRIMARY KEY,
  recorded_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
INSERT INTO public.ch091_marker(operation_id) VALUES ('drill01-before');
```

Use autocommit. Verify the row directly on a readable standby or through recovery validation if hot standby access is unavailable. A single fixture marker demonstrates visibility only. It cannot establish complete business recovery.

## 3. Failure scenarios

Complete [091 failure matrix](../labs/dr/091-failover-failure-matrix.csv). Treat the first three decision inputs as simulated facts. Record actual evidence separately. Work through every row, including these cases.

- Clean primary stop without restart protection requires STOP. Evaluate the verified fence case separately.
- Network partition: original writer status uncertain; **STOP**.
- Stalled standby: assess WAL backlog and RPO; reject if beyond approval.
- Fencing failure: **STOP**, even if primary is unreachable.
- Stale application pool: route remains blocked until verified.
- Old primary returns: quarantine, no writes, rebuild/rejoin as standby.

## 4. Controlled failover tabletop

Follow [091 runbook](../labs/dr/091-single-writer-failover-runbook.md). Only in an approved isolated setup, execute the provider/HA promotion after proving the old writer is fenced. Measure detection, fencing, promotion, routing and application recovery durations.

### Worked decision exercise

At 12:00 UTC the old instance is verified powered off. At 12:01 a replacement appears under a different resource ID. The original evidence no longer covers the writer set. Stop until the replacement is isolated and an independent verifier reconfirms all gates.

In a separate scenario a promotion request starts at 12:03:00 and the client times out at 12:04:00. At 12:04:15 the original controller reports completion. Record 75 seconds to observed completion and one request. Keep traffic blocked until role, timeline, authority and fencing agree. A 60-second client timeout alone establishes neither completion nor failure.

## 5. Validate the safety invariant

Confirm only the promoted instance can accept writes. Test application and direct connection paths, privileged bypass routes and pooler caches. After the designated controller confirms sole authority, keep general traffic blocked and run this canary through the isolated application route on the verified new writer. Use fresh operation IDs for each independent run.

```sql
SET lock_timeout = '2s';
SET statement_timeout = '10s';
INSERT INTO public.ch091_marker(operation_id) VALUES ('drill01-after');
```

Reconnect through the writer endpoint and check both IDs.

```sql
SELECT operation_id FROM public.ch091_marker
WHERE operation_id IN ('drill01-before','drill01-after') ORDER BY operation_id;
```

Expect exactly two rows for this lossless fixture. If the insert times out, reconcile by ID before retrying. Verify the former writer remains isolated through independent control evidence. Never lift the fence to attempt a write. If competing writes are suspected, stop and follow the containment procedure.

If a candidate cannot stream because the source has recycled a required WAL segment, stop the planned promotion. A running standby can still be missing acknowledged writes. Verify that a trusted archive contains the needed WAL for this cluster and timeline. Restore through the approved recovery mechanism or reseed from a suitable source. Recheck actual replay, ledger completeness, writer isolation and the approval window before reconsidering promotion. If the gap remains unresolved, keep the planned switch blocked.

## 6. Rejoin and failback

Preserve the old primary, inspect timeline divergence and choose a supported rewind or fresh base backup. Rejoin as a standby; do not enable old-primary writes. Plan a separate approved switchover only after replication catches up.

## 7. Acceptance

Complete [091 scorecard](../labs/acceptance/091-failover-fencing-scorecard.csv). A tabletop alone is NOT VERIFIED for actual fencing and single-writer enforcement.

**Full exercise acceptance remains pending.**

[Return to Chapter 091](../chapters/091-postgresql-cross-region-failover-fencing-and-split-brain-prevention.md) · [Course index](../README.md)
