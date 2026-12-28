# Chapter 047 — Replication slots and WAL retention lab

**PostgreSQL 18 · Linux · New disposable cluster only** · [Partial PostgreSQL 18.7 results and remaining checks](../REVIEW-041-050.md)

## 1. Choose the exercise

For an existing authorized PostgreSQL 18 instance, use only the [read-only investigation](sql/047-investigate.sql) in an established monitoring session. Check identity and permissions first. Record the server role, active PID, restart and acknowledgment positions, slot state, timeout settings and archiver reset time. Measure filesystem headroom separately.

For the hands-on exercise, use the [private cluster runner](../scripts/047-slot-lab.py). Chapter 004 sets max_replication_slots to zero. This exercise leaves that cluster untouched. It initializes a separate instance with two slot positions, a 128 MiB slot retention setting and a private Unix socket using local peer authentication by default. The default opens no TCP listener.

Run as a non-root Linux user with a matching OS account, Python 3.11 or later and PostgreSQL 18 initdb, pg_ctl, postgres and psql from one trusted installation on PATH. Use a disposable host with a private working environment. The runner checks for at least 1 GiB free in /tmp. Confirm sufficient disk, inodes and memory independently. This threshold cannot guarantee capacity.

## 2. Run once

From the repository root, run the following command and record the printed directory.

~~~bash
python3 postgresql/scripts/047-slot-lab.py --new-disposable-cluster
~~~

If the host prohibits Unix sockets, choose the following alternative **instead of** the default command. Use only a private single-operator network namespace with loopback port 55447 free.

~~~bash
python3 postgresql/scripts/047-slot-lab.py --new-disposable-cluster --loopback-scram
~~~

This creates a separate cluster listening only on 127.0.0.1, with Unix sockets disabled. It generates a one-run password, requires SCRAM and disables TLS and GSS for this disposable local connection. The runner removes the bootstrap password and passfile on normal and handled error paths. If interrupted, treat the whole directory as sensitive and verify shutdown before disposal. Never expose this port outside the lab.

The runner ignores ambient PostgreSQL connection settings. It takes the baseline, opens a single guarded slot session, then checks cleanup using fresh connections. Let it finish before inspecting the stopped cluster. Never run individual write scripts against another instance.

| Step | Evidence | Expected result |
|---|---|---|
| Baseline | before.out | No pre-existing slots, WAL level replica, archive mode off |
| [Create](sql/047-create-lab-slot.sql) | slot.out | Unique physical slot, temporary true and a non-null starting restart LSN |
| [Generate WAL](sql/047-generate-wal.sql) | slot.out | 2,000 logged rows, unchanged restart position and increased insertion position |
| [Check cleanup](sql/047-cleanup.sql) | Final check-N.out | True after disconnect, with neither a slot nor the ch047 schema remaining |
| Shutdown | after.out, stop.out, server.log and verified.json | Final diagnostics, stopped private server and recorded distances |

The second argument to pg_create_physical_replication_slot requests immediate reservation. The third makes the slot temporary. Both are true. Closing the creation session before the workload would remove the slot too early. The transaction uses a regular logged table because temporary table data would not demonstrate the same WAL behavior. Rollback removes the schema and rows. WAL already inserted remains in the stream.

## 3. Interpret the measurements

The receipt reports two byte distances.

- **insert_delta_bytes** measures the change in the cluster WAL insertion position during the workload. Other activity can contribute. It does not isolate the cost of individual rows.
- **restart_distance_bytes** measures the final insertion position minus the slot restart position. The restart position can precede the first observation, so this value can exceed the insertion delta.

Expect reserved or extended status with no invalidation reason. A physical slot has no logical confirmed flush position. The creating session can own a temporary slot without a streaming consumer. No consumer is attached in this drill. Do not infer a lag duration, prove disk retention across checkpoints or claim immediate space reclamation from these results.

## 4. Failure handling

On error, inspect the printed path and the matching .err and server.log files. A failed run earns no verified receipt. The runner attempts fast shutdown only for its own new data directory. If interrupted, confirm the exact path, owner and process before inspecting the private instance. Never use a guessed path or an unrelated PGDATA.

For an interrupted run only, replace the path with the printed directory and first inspect status.

~~~bash
pg_ctl -D "/tmp/pg047_REPLACE_WITH_RUN_SUFFIX/data" status
~~~

After independently confirming the running instance belongs to that run, stop it through its private directory.

~~~bash
pg_ctl -D "/tmp/pg047_REPLACE_WITH_RUN_SUFFIX/data" -m fast -w stop
~~~

Retain evidence according to your lab policy. The runner leaves the stopped private data directory and logs in /tmp for inspection. Retire only the confirmed lab directory after shutdown and review. No manual slot drop, schema cascade, slot advance or forced checkpoint is needed.

## 5. Offline tests and incident decisions

~~~bash
python3 -m unittest discover -s postgresql/tests -p test_047_slot.py
~~~

The tests use synthetic LSNs and mocked PostgreSQL commands. They do not execute SQL. Complete the [chapter incident exercise](../chapters/047-postgresql-replication-slots-wal-retention-and-failure-modes.md) using the following prompts.

| Evidence | Decision to explain |
|---|---|
| Consumer disconnected, restart LSN stationary | Who owns the consumer and how soon must it resume? |
| WAL grows while the slot advances | What evidence separates archive failure from slot pressure? |
| Unreserved slot | What could still recover before the next checkpoint? |
| Lost physical slot | Can archived WAL bridge the gap or is a rebuild required? |
| Invalidated logical slot | How will the CDC owner reconcile missing and duplicate changes? |

Live acceptance requires the reserved slot observation, rollback, confirmed session cleanup, shutdown and reviewed logs. Persistent-slot invalidation and real consumer catch-up remain tabletop scenarios.

[Return to Chapter 047](../chapters/047-postgresql-replication-slots-wal-retention-and-failure-modes.md) · [Course index](../README.md)
