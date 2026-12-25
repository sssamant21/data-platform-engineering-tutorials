# Chapter 100 — End-to-End Production Reliability and Recovery Final Capstone Lab

**PostgreSQL 18 · Approved isolated environment · Full acceptance pending**

## 1. Safety and scope

Build a disposable PostgreSQL 18 primary/standby topology, test application, backup/WAL destination and monitoring. A single-host topology is a simulation, not real regional resilience. Obtain change approval before any production-facing exercise. Establish incident commander, DBRE, SRE, application owner and independent observer.

## 2. Define acceptance

Record service SLO, p95/p99, throughput, RPO/RTO, critical transaction markers, backup policy, HA/fencing authority, failure injection scope, abort limits and rollback. Populate [100 exercise matrix](../labs/acceptance/100-final-capstone-exercise-matrix.csv).

## 3. Baseline

Run [100 preflight SQL](../labs/sql/100-final-capstone-preflight.sql) on each database node. From the repository root, use an approved node-specific service profile with verified identity, protected credentials and an authorized non-superuser with effective pg_monitor privileges. Substitute the profile name for each node and verify the actual target before sampling.

```sh
psql -X -w -v ON_ERROR_STOP=1 -d "service=cap100 connect_timeout=5" -f postgresql/labs/sql/100-final-capstone-preflight.sql
```

Require zero exit and PREFLIGHT_COMPLETE. Discard partial output. Set an external process deadline for network stalls. The read-only transaction uses UTC and timeouts. A sample shows up to 30 client lock waits. Blockers can change during collection. The recovery flag cannot establish exclusive write authority. Match server_ip, server_port and server_start to inventory and use the interval between wal_sample_utc values. Use separate samples of wal_bytes on the same node to calculate a rate, excluding resets, restarts and role changes. Restrict raw evidence and sanitize identifiers.

Collect application latency/errors, CPU, RAM, storage, IOPS, WAL generation, replication state, slots, archiving, backup status, connection pools and security configuration.

## 4. Recovery proof

Perform an approved isolated backup/PITR restore and verify durable transaction markers. Use a fresh test database and synthetic IDs. Create the marker table before starting the backup. Follow the [Chapter 092 boundary procedure](092-postgresql-cross-region-backup-restore-and-disaster-recovery-automation-lab.md) for the paused phase, using a unique run ID and a separate isolated working copy. Complete the physical base backup first. Commit marker 1, create a unique named restore point using the approved backup operator, then commit marker 2. Verify the source has both and the archive holds WAL through marker 2. Validate the backup manifest with pg_verifybackup where supported. A successful manifest check alone cannot prove recovery.

Restore into a separate directory with no route to clients or production archives for writes. Configure the intended timeline, restore command, named target and pause action with hot standby enabled. Confirm the target in the logs and require `pg_get_wal_replay_pause_state() = 'paused'` during recovery. Read only. Expect marker 1 present and marker 2 absent. Stop on mismatch. Chapter 092 ends with a paused, read-only check. This capstone adds a separate writable phase. Before that phase, confirm production routes, archive writes, background jobs and outbound integrations remain disabled. Only after approval to finish this isolated recovery, resume replay at the reached target and wait for `pg_is_in_recovery() = false`. Commit marker 3 and verify IDs 1 and 3 through a new connection. Excluding marker 2 here is deliberate and says nothing about acceptable business loss in DR.

Record exact UTC start/end, restore point, recovered transaction and application smoke test. Reject missing WAL or inaccessible encryption keys.

## 5. Fault and incident command

Inject one bounded fault in the disposable environment: blocking transaction, clean primary stop or replication interruption. Record alert, incident declaration, severity, impact, command roles and diagnostic evidence. If promotion is needed, STOP without independently verified old-writer fencing.

A lock drill covers incident response only. Separately execute the approved failover and regional recovery scenarios, or leave their gates unverified. Stop on scope drift, failed isolation or breached abort limits. Escalate to the incident commander and follow the approved recovery plan.

## 6. Mitigation and service acceptance

Execute only the approved scoped recovery. Validate exactly one authoritative writer, business transaction correctness, application read/write, p95/p99 and error rate. Use section 5 of the chapter to assess both objectives. Record UNKNOWN for insufficient evidence.

## 7. Protection and failback

Reestablish replicas, archiving, backups, alerts and operational ownership. Quarantine old writer and rejoin as standby only. Preserve evidence and do not attempt uncontrolled failback.

## 8. RCA and automation

Write a blameless RCA and assign corrective actions. Run Chapter 098 collector and negative tests. Verify fixes by repeat tests in disposable environment.

## 9. Independent review

Complete [100 evidence report](../labs/acceptance/100-final-capstone-evidence-report.md), [100 scorecard](../labs/acceptance/100-final-capstone-scorecard.csv) and [100 graduation decision](../labs/acceptance/100-final-capstone-graduation-decision.md). Exercise IDs EX01–EX12 map to gate IDs FINAL01–FINAL16 in the matrix. Record separate runs for different environments. Require current, scope-matched evidence for every mapped exercise. For EX12 review risks and secure independent signatures on the frozen evidence before issuing the decision. Apply section 6 of the chapter. Keep tabletop outcomes separate.

## 10. Cleanup and handoff

Stop synthetic traffic, restore disposable test resources, verify backup/replication protection, archive evidence in approved storage and schedule ongoing reliability drills.

**Earlier local verification** — The previous PostgreSQL 18.7 preflight succeeded on the source, at paused recovery and after recovery. Insufficient monitoring privileges stopped collection. A single-host physical backup, manifest verification, archived WAL restore and marker checks passed. Retest the revised login checks, endpoint identity and WAL timestamps at all three stages. Application, HA, regional and independent acceptance exercises remain pending.

[Return to Chapter 100](../chapters/100-postgresql-end-to-end-production-reliability-and-recovery-final-capstone.md) · [Course index](../README.md)
