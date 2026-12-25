# Chapter 048 — Replication lag, standby conflicts and recovery operations lab

**PostgreSQL 18 · Reserved Chapter 004 topology** · [Partial PostgreSQL 18.7 results and remaining checks](../REVIEW-041-050.md)

## 1. Establish a baseline

Use the non-root Chapter 004 owner on Linux with Python 3.11 or later, PostgreSQL 18 psql, PG_LAB_ROOT and protected lab_admin credentials. Require the primary on port 55432 and two direct asynchronous streaming standbys named standby1 and standby2 on ports 55433 and 55434. Reserve all three nodes against restarts, promotions, competing workloads and configuration changes. Check filesystem headroom. Never point the workload at a shared environment.

For observation alone, run the [primary diagnostics](sql/048-primary.sql) and [standby diagnostics](sql/048-standby.sql) in authorized sessions on the appropriate hosts. Collect at least two samples. Confirm identity, recovery state and visibility of statistics. The queries omit statement text. Protect operational identifiers and timestamps.

## 2. Observe a committed change

From the repository root, run the [replay drill](../scripts/048-replay-lab.py) once.

~~~bash
python3 postgresql/scripts/048-replay-lab.py --reserved-disposable-lab
~~~

Record the printed private evidence directory. The runner checks the Chapter 004 marker, local endpoints, primary identity, database, role, cluster identifier and replication state. It samples node start times and receiver timelines. A role change, missing stream, pause request or occupied ch048 namespace stops the exercise.

The [workload](sql/048-workload.sql) inserts 5,000 synthetic rows in a regular logged table and rolls back the transaction. This generates WAL without leaving a schema. A separate commit adds one random negative ID and matching token to public.lab_probe. Chapter 004 uses ID 1, which remains untouched.

The runner captures the primary flush position after the commit. This is a conservative boundary and can include concurrent WAL. Each standby must replay through the boundary and return the matching row in a subsequent statement. A connection reporting streaming alone cannot prove visibility.

Only after both copies pass does [cleanup](sql/048-cleanup.sql) delete the precise ID and token on the primary. It requires exactly one affected row. The runner records another flush boundary and verifies absence on all three nodes. It never pauses replay, forces a conflict, terminates sessions or promotes a node.

## 3. Read the evidence

| File | Review |
|---|---|
| attempt.json | Source identifier, primary start, probe ID and token |
| before-*.out and baseline.json | Initial sender and receiver state, conflicts and absence of the probe |
| workload.out and workload-N.json | First boundary, per-node positions and matching probe |
| cleanup.out and cleanup-N.json | Later boundary, per-node positions and absent probe |
| workload-observed-*.out and cleanup-observed-*.out | Diagnostic snapshots after each observation |
| verified.json | Both boundaries and elapsed observation times |

Each phase allows up to 60 polling rounds with half-second waits and rejects observations beyond 60 seconds. Commands have independent timeouts. Observation time includes connection setup and sequential polling. It cannot establish exact transaction latency. The snapshots can show zero backlog on a fast machine. Do not increase load just to force lag.

On failure, preserve diagnostics and the attempt record. A commit can succeed even if the client loses its response. A missing receipt leaves the drill unverified. Inspect the exact ID and token on all three nodes. Never delete by schema name, ID alone or a guessed token. If cleanup is uncertain, retire the reserved topology through Chapter 004 after evidence review. Repeating the drill uses a new ID and cannot clean up a previous attempt.

## 4. Classify an incident

| Observation | First investigation |
|---|---|
| Primary write position pulls away from sent position | Sender state, primary I/O and WAL generation |
| Send-to-write distance increases | Receiver progress, network, write latency and feedback age |
| Write-to-flush distance increases | Standby WAL storage and fsync latency |
| Flush-to-replay distance increases | Recovery pause, configured delay, startup waits, CPU and storage |
| Snapshot cancellations increase | Long snapshots, cleanup records and standby feedback tradeoffs |
| Old transaction timestamp with stable matching positions | Primary inactivity and clock alignment |

Use the [chapter example](../chapters/048-replication-lag-standby-conflicts-and-recovery-operations.md) to estimate catch-up. Explain why a growing byte backlog with unchanged conflict counts still warrants investigation. Document one action that protects read freshness and one that protects long-running analytics, including their costs.

## 5. Verify the checks

~~~bash
python3 -m unittest discover -s postgresql/tests -p test_048_replay.py
~~~

The offline suite uses mocked psql responses and synthetic positions. Live acceptance requires reviewed samples, the two-standby receipt and the incident analysis. Conflict injection, explicit replay pause and resume, failover and sustained-load benchmarking remain outside this exercise.

[Return to Chapter 048](../chapters/048-replication-lag-standby-conflicts-and-recovery-operations.md) · [Course index](../README.md)
