# Chapter 069 — Synchronous Replication and Commit Durability Lab

**PostgreSQL 18 · Disposable primary and two direct physical standbys** · [Partial PostgreSQL 18.7 results and remaining checks](../REVIEW-061-070.md)

## 1. Establish an independent recovery path

Extend [Chapter 067](067-postgresql-streaming-replication-and-high-availability-architecture-lab.md) with two separate standby hosts and fresh storage. Use unique primary_conninfo application names standby_a and standby_b. Require fsync on all nodes, a verified backup, monitored WAL capacity, no other workload and no automatic promotion. Keep a separate primary administrator connection and out-of-band service controls open. Never run this drill on shared infrastructure.

Use a fresh ch069_lab database on the primary with a trusted public schema and a direct, TLS-verified psql service named lab069. Use separate verified services for standby reads. From the provisioning inventory set LAB_ID, LAB_IP and LAB_PORT to the primary system identifier, literal IP and port. Confirm them against pg_control_system(), inet_server_addr() and inet_server_port(). Stop on a mismatch.

From the postgresql tutorial directory run [inspection SQL](sql/069-synchronous-replication-inspect.sql) with monitoring privileges.

~~~bash
psql -X "service=lab069" -f labs/sql/069-synchronous-replication-inspect.sql
~~~

Require two streaming rows with the expected names and addresses. Verify both receivers in recovery, caught up and reading from this primary. Confirm the initial synchronous_standby_names is empty. Record its source, file and effective value. Require an isolated, reloadable lab configuration file under your control. Save its exact original contents and rehearse restoration. Stop if another configuration source overrides it. ALTER SYSTEM RESET removes an override and cannot reconstruct its previous value.

## 2. Prepare and measure one commit

On the verified primary create a fresh fixture once. Stop if it already exists.

~~~sql
CREATE TABLE public.commit_probe (
  event_id uuid PRIMARY KEY,
  created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
~~~

Verify the fixture reaches both readers. In Bash set MODE=local and POLICY='' for the baseline. Reuse this [single-write command](sql/069-commit-probe.sql) with the mode and exact effective policy for each subsequent case. Save stdout and stderr including warnings.

~~~bash
psql -X "service=lab069" -v expected_id="${LAB_ID:?}" -v expected_ip="${LAB_IP:?}" \
  -v expected_port="${LAB_PORT:?}" -v confirm=isolated069 \
  -v mode="${MODE:?}" -v policy="${POLICY?}" -f labs/sql/069-commit-probe.sql
~~~

Record the writer PID, generated event_id and COMMIT timing in the [scorecard](monitoring/069-commit-durability-scorecard.csv). For healthy latency comparisons, keep topology and workload stable, warm up first, then collect equal sample counts per mode. Time only COMMIT. Sort successful timings and take the value at one-based rank ceil(p × count) for p = 0.50, 0.95 and 0.99. Report warnings, errors and timeouts separately. Small runs are smoke tests. Leave unreliable percentiles blank.

For one healthy mode at a time, put one reviewed successful COMMIT duration in milliseconds per line in timings.txt. Run the [percentile helper](../scripts/commit_latency_069.py) with `python3 scripts/commit_latency_069.py < timings.txt`. It computes ranks only. Keep raw logs and count failed attempts separately.

## 3. Select a standby and compare modes

In the lab primary configuration file set just this policy.

~~~conf
synchronous_standby_names = 'FIRST 1 (standby_a, standby_b)'
~~~

After each edit run `SELECT pg_reload_conf();` in the admin session. Inspect settings again. A reload request alone proves nothing about the effective value. Require standby_a streaming as sync and standby_b streaming as potential. Set `POLICY='FIRST 1 (standby_a, standby_b)'` in Bash.

Run the probe separately with MODE=remote_write, MODE=on and MODE=remote_apply. Record sender write, flush and replay positions before and after each test, keyed by standby. On each reader run the following in a fresh autocommit session with psql variable id set to the printed UUID.

~~~sql
SELECT pg_is_in_recovery(), pg_last_wal_receive_lsn(), pg_last_wal_replay_lsn(),
       EXISTS (SELECT FROM public.commit_probe WHERE event_id = :'id'::uuid) AS visible;
~~~

With stable selection and clean remote_apply success, require immediate visibility on A. B may lag. For on, durable flush suffices. For remote_write, an OS write suffices. Fast replay can make all three reads succeed. Record this as visibility evidence only. Invalidate comparisons if selection changed during a sample.

## 4. Exercise priority fallback and a missing acknowledgment

Stop A through its disposable service manager. Wait for B to become streaming and sync. Run one MODE=on probe and verify B receives the row. This is a change of acknowledgment source. The primary stays in place.

Before removing B, arrange independent automatic service restoration within 30 seconds and verify disk headroom. Skip the outage if either safeguard is unavailable. Run the inspection query repeatedly in a separate autocommit session. Stop B, confirm zero candidates and issue exactly one MODE=on probe. Match the writer PID to IPC/SyncRep. Restore B immediately after observation, then A. Verify both catch up. If the wait was missed, mark it unobserved.

The 10-second statement timeout is a cancellation request. A synchronous wait can end with a warning after local commit. A client disconnect also leaves the outcome uncertain. Retain the UUID and diagnostics. Reconnect to the verified primary and query the event_id in a new snapshot after the writer finishes. Check both readers again after catch-up. Local presence alone cannot prove remote acknowledgment. Never rerun the probe as a retry because it creates a new key. Reconcile the original business key before any retry.

## 5. Compare quorum behavior

With both standbys healthy, replace the policy with `synchronous_standby_names = 'ANY 2 (standby_a, standby_b)'`. Reload, verify both streaming as quorum and set `POLICY='ANY 2 (standby_a, standby_b)'`. Run a healthy MODE=on probe. Repeat the guarded outage procedure for A alone. B may still show quorum, yet one acknowledgment cannot satisfy two. Observe the waiting PID, restore A immediately and reconcile the UUID. Abort all further experiments on unexpected errors or capacity pressure.

## 6. Restore and verify even after an interrupted run

Restart both standbys. Restore the saved file exactly and reload. Verify the original effective setting and source, both streams, absence of blocked writers and reader catch-up. Releasing a wait by relaxing the policy does not prove the missing acknowledgment occurred. Run one final local probe with POLICY='' and verify both copies. Retain evidence before retiring the disposable cluster.

| Gate | Status |
|---|---|
| Identity, baseline, rollback and independent recovery controls | Pending |
| Effective modes, timings, LSN samples and fresh reads | Pending |
| FIRST fallback and zero-candidate wait | Pending |
| ANY 2 healthy and one-candidate wait | Pending |
| Original UUIDs reconciled and warnings reviewed | Pending |
| Configuration restored and write path healthy | Pending |

[Return to Chapter 069](../chapters/069-postgresql-synchronous-replication-and-commit-durability.md) · [Course index](../README.md)
