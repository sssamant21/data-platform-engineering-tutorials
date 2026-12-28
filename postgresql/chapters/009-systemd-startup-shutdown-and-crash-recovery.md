# 009 — systemd, Startup, Shutdown and Crash Recovery

**Audience:** DBRE and SRE teams only. **Baseline:** PostgreSQL 18 on Linux.
**Time:** 60–90 minutes plus evidence review.
**Prerequisites:** Chapters 004, 006, 007 and 008.
**Status:** Selected shutdown and recovery checks passed on PostgreSQL 18.7. Full lab acceptance remains pending.

[Master plan](../MASTER-PLAN.md) · [Previous chapter](008-configuration-precedence-reloads-and-restarts.md) · [Hands-on lab](../labs/009-service-lifecycle-and-crash-recovery-lab.md) · [Inspection SQL](../scripts/009-lifecycle-inspection.sql) · [Guarded lifecycle controller](../scripts/004-operations-lab.sh)

## 1. Operational problem and objectives

An application reports connection failures after maintenance. The service wrapper says active, but the database is still recovering. Another operator starts PostgreSQL manually, while the supervisor is attempting a restart. A third operator deletes a PID file to get past an error. Each action can make an ordinary service incident harder to resolve.

By the end of this chapter, you can identify the owner of a PostgreSQL process, distinguish service state from database readiness, choose a shutdown mode deliberately, and follow crash recovery without repeatedly interrupting it. You can also collect evidence that clients reconnected, transactions behaved as expected and replication resumed.

The chapter covers self-managed Linux services. For managed databases, the provider controls the host lifecycle. For an HA deployment, the cluster manager may control PostgreSQL: follow its maintenance and fencing procedure before changing the service.

## 2. Establish one lifecycle owner

Use the package service manager for a packaged deployment, the cluster manager for an HA deployment, and the Chapter 004 script for its disposable instances. In HA, a cluster manager may itself delegate to systemd; the operator must use the designated top-level control path, including maintenance mode and fencing where applicable. Record the control path in the runbook. Mixing control paths can produce restart races and incorrect supervisor state.

The PostgreSQL server runs under its dedicated unprivileged operating-system identity. Root may administer systemd, but must not launch the database server as root. Verify the binary version, data directory, configuration path and process identity together; a port number alone is insufficient identification.

| Layer | Evidence | What it establishes |
|---|---|---|
| Service definition | Unit file, drop-ins, ExecStart and ExecStop | Intended binary, identity and lifecycle commands |
| Supervisor runtime | ActiveState, SubState, MainPID and Result | What the service manager believes happened |
| PostgreSQL process | Process command line and data directory | Which instance actually runs |
| Database connection | Server version, start time, role and settings | Whether the intended instance accepts SQL |
| Workload | Bounded representative transaction | Whether users can perform the required operation |
| Replication | Sender state and standby probe visibility | Whether downstream operation resumed |

A distribution may supply an umbrella unit whose active state does not describe an individual database instance. A unit enabled for boot may be stopped now; a running unit may be disabled for boot. For example, the Debian-family umbrella `postgresql.service` may show active/exited while the actual instance is represented by a separate version/cluster unit. Other packages use different service names. Record both properties, then test the database.

## 3. Inspect systemd without changing the service

This exercise is optional on a host without systemd. On a systemd host, discover units before selecting one:

~~~bash
systemctl --version
systemctl list-unit-files 'postgresql*' --no-pager
systemctl list-units --all 'postgresql*' --no-pager
~~~

Set the exact instance unit discovered on your host. The following name is an example, not a portable default:

~~~bash
PG_UNIT='postgresql@18-main.service'
systemctl show "$PG_UNIT" \
  -p Id -p LoadState -p UnitFileState -p FragmentPath -p DropInPaths \
  -p ActiveState -p SubState -p MainPID -p Type -p User \
  -p ExecStart -p ExecStop -p ExecReload -p Restart -p Result \
  -p TimeoutStartUSec -p TimeoutStopUSec -p KillMode -p KillSignal \
  -p SendSIGKILL -p RestartUSec -p StartLimitBurst -p StartLimitIntervalUSec
systemctl cat "$PG_UNIT"
journalctl -u "$PG_UNIT" --since '30 minutes ago' \
  --no-pager -n 100 -o short-iso
~~~

Read-only inspection may still require journal permissions. Unit definitions, arguments and logs can contain sensitive information; redact evidence before sharing it. Database logs may be redirected to files or the logging collector rather than appearing fully in the journal.

Check the installed host manuals because properties and package integration depend on the systemd and distribution versions. Treat upstream systemd documentation as a reference, not proof of the installed unit's behavior.

Important distinctions:

- PostgreSQL configuration reload and systemd daemon reload affect different configuration layers. `systemctl daemon-reload` rereads systemd unit definitions and dependencies; `systemctl reload UNIT` requests the unit's supported service-specific reload behavior, typically a PostgreSQL configuration reload when properly configured. Editing a service drop-in requires the service manager to reread its unit definition; this does not apply PostgreSQL settings.
- A service restart includes a stop and a start. Determine the effective stop mode from the unit or wrapper, rather than assuming it is fast.
- When `postgres` itself sends the readiness notification for `Type=notify`, it must be built with systemd support. For a wrapper service, identify which process sends the notification. A copied unit can wait for a readiness notification that an incompatible binary never sends.
- Startup and stop timeouts, restart policy and kill behavior must accommodate the deployment. `TimeoutStartSec` and `TimeoutStopSec` govern supervisor waits; on failure systemd may terminate the service, including an eventual SIGKILL depending on its configured kill policy. `KillSignal`, `KillMode`, `SendSIGKILL`, `Restart` and start-rate limits must be reviewed together. Do not copy an upstream example's unlimited timeout or a distribution default without an operational decision. A recovery operation can exceed an ordinary startup duration. Evaluate measured recovery time and escalation needs before changing timeouts.
- Automatic restart is useful only with bounded retry and actionable alerting. Repeated recovery interruption can prolong an outage.

This chapter does not install a second supervisor around the Chapter 004 instances.

## 4. Startup is a sequence of operational checks

Before starting an instance, verify storage mounts, ownership, free space, configuration validity, expected binary and absence of a conflicting server. Reconcile an existing PID file with the actual process and its start time. PostgreSQL uses the PID file to protect its data directory; removing it is not a first-line repair.

Capture server output. In the manual lab, use the marked-root, lock- and process-checked Chapter 004 controller. From the repository root, after the linked lab has established identity and authorized the experiment:

~~~bash
bash postgresql/scripts/004-operations-lab.sh primary-status
~~~

Stop and read the output. Both RUNNING and STOPPED can return success. A successful status command alone cannot authorize startup. Continue only after a STOPPED result, a successful control-data check and shutdown evidence consistent with the planned experiment. A crash test can leave an unclean control state. Investigate any unexplained mismatch.

~~~bash
bash postgresql/scripts/004-operations-lab.sh start-primary
~~~

The controller rejects an existing PID entry, checks for untracked PostgreSQL processes and prospective startup paths, uses the matching server binary, and requires both existing standbys and the replicated probe to pass after startup. It never creates a new primary or starts/promotes a standby in this action. A wait timeout reports that the caller did not observe completion within its budget. It does not prove that the server has exited. Inspect status and logs before issuing another start.

The readiness chain is: process exists, PostgreSQL completes startup or recovery, a client authenticates to the intended endpoint, and a representative operation succeeds. A standby can be ready for permitted reads while still reporting recovery. For this lab, the primary must report pg_is_in_recovery() = false, and both standbys must report true.

`pg_isready` helps distinguish accepting (exit 0), rejecting (1), no response (2), and no attempt/invalid parameters (3). It does not require successful authentication to report the listener status. Use explicit endpoint options in a clean libpq environment. It is not an authenticated workload test, a durability test or proof that the endpoint is the expected primary.

## 5. Shutdown modes and transaction consequences

Choose the mode according to the maintenance objective and client impact. PostgreSQL handles these signals at the main server process (postmaster); systemd is a separate supervisor. Do not reproduce the modes by killing arbitrary backend processes. Use the controlling service/cluster manager's supported operation. The lab controller exposes explicit primary-only modes, requiring an additional confirmation variable for immediate shutdown.

| Mode | pg_ctl option | Server signal | Operational behavior | Next start |
|---|---|---|---|---|
| Smart | -m smart | SIGTERM | Rejects new connections and waits for existing sessions to end | Clean startup after shutdown finishes |
| Fast | -m fast | SIGINT | Disconnects sessions, aborts active transactions and shuts down cleanly | Clean startup |
| Immediate | -m immediate | SIGQUIT | Terminates without normal clean shutdown | Crash recovery required |

Fast is normally appropriate for a coordinated maintenance interruption when clients can reconnect and retry safely. Smart can be held open by an idle connection pool, so drain pools and bound the operator's wait. A timeout from pg_ctl does not withdraw a smart shutdown request: new connections remain rejected while existing sessions finish.

Immediate is deliberate failure injection in this disposable lab. PostgreSQL requests abrupt child-process termination and performs no normal database shutdown; pg_ctl returning success is confirmation of process stop, not a clean checkpoint. Normal startup must replay WAL as required. It is not a routine method to speed up maintenance. SIGKILL bypasses orderly PostgreSQL signal handling; do not use it as the default response to a slow stop. If a production process cannot stop, escalate with process, storage and supervisor evidence before taking exceptional action.

After any disconnect, clients need new sessions. An application that loses its connection around COMMIT may not know whether the transaction committed. Safe retries require application-specific idempotency or reconciliation; blindly resubmitting a payment or job is unsafe.

## 6. What crash recovery proves

PostgreSQL uses WAL to bring persistent database state to a consistent condition after an unclean shutdown. Recovery processes WAL as needed and resolves transaction visibility. A transaction that never committed must not become visible merely because some of its changes reached disk.

In the lab, commit one identifiable row with `synchronous_commit=on`, leave a second insert uncommitted, interrupt the primary, then check both rows after startup. Verify `fsync`, `full_page_writes` and asynchronous replication baseline; require a COMMIT acknowledgment before interruption and evidence of the separate open transaction (backend identity, transaction state and assigned transaction ID, plus its inserted row not visible to another session). Use a private per-run token to distinguish the exact test payloads. With the baseline durability settings and functioning storage, the acknowledged committed row should remain visible and the unfinished row should be absent. Recovery uses WAL records from the appropriate checkpoint redo position; row visibility is determined by transaction status rather than undoing every physical write. WAL replay can restore changes from an incomplete transaction physically without making those rows visible.

This is a process-crash experiment. It does not simulate power loss, damaged storage, lost WAL, point-in-time restore or host loss. On this asynchronous topology, `synchronous_commit=on` waits for the local flush under the durability settings; it does not prove that either standby has durably received that commit. It does not prove remote durability: the two lab standbys replicate asynchronously. Do not infer an HA RPO from recovery of the same primary.

Keep fsync and full_page_writes enabled. Disabling durability settings changes what the test can establish. Recovery duration depends on WAL work, checkpoint history and storage performance; the tiny lab is not a production RTO estimate. Separate stop request, actual stop, start request, accepting connections, authenticated workload and replication-probe timestamps. An elapsed interval encompassing all of these is an interruption/readiness measurement, not redo duration.

Log messages may include interrupted shutdown, recovery/redo work and readiness. Exact wording varies. A very small experiment may show little redo work. Record the messages actually observed rather than inventing expected log lines.

## 7. Production maintenance and incident procedure

1. Identify the instance, lifecycle owner, deployment topology and authorized change window. Confirm backup/recovery readiness and application retry behavior.
2. Record role, version, start time, replication state, client errors and current supervisor configuration. Establish an external application probe.
3. Drain or pause traffic as required. Confirm HA automation will not conflict with the maintenance operation.
4. Use the approved owner to request the planned shutdown mode. Watch client impact and the database log, not just the command's exit code.
5. Start through the same owner. If startup exceeds its budget, examine process state, recovery progress and storage evidence.
6. Verify authenticated SQL, intended primary/standby roles, representative transactions, replication and application reconnection.
7. End maintenance only after signals stabilize. Retain outage timestamps and unresolved differences.

**Stop conditions:** uncertain instance identity, unexpected writable node, missing data mount, storage errors, conflicting lifecycle owners, or repeated unexplained termination. Do not promote a standby or rebuild a node as an incidental “restart fix.”

**Recovery boundary:** restore a known valid configuration for a configuration failure; investigate storage and recovery errors before another lifecycle request. Preserve logs and data. Do not remove WAL, delete control files or use pg_resetwal to force a normal startup. Such actions can destroy the basis for recovery and require a separate expert-led plan.

## 8. Diagnosis and observability

| Symptom | Evidence to collect | Next action |
|---|---|---|
| Wrapper active, connection fails | Instance unit, endpoint, MainPID, PostgreSQL log | Identify the actual instance and startup phase |
| Startup wait expires | Process status and timestamped recovery log | Determine whether startup continues; avoid overlapping starts |
| Port already occupied | Listener owner and command line | Resolve the conflicting instance |
| Smart stop waits | Existing sessions and connection-pool state | Drain clients; verify shutdown completion |
| Repeated recovery starts | Journal result, restart policy, OOM and storage evidence | Stabilize the termination cause |
| Primary returns, standby does not stream | Sender/receiver logs and retained WAL | Diagnose replication; do not promote reflexively |
| SQL accepts connections, app still fails | Pool reconnects, endpoint, auth and representative request | Repair the affected client dependency |

Alert on failed authenticated probes, unexpected role changes, restart frequency, recovery duration beyond the deployment's agreed budget and replication disruption. Correlate these with service-manager failures, kernel OOM events and storage errors. A green service state should never suppress a failing user-facing availability signal.

Use the accompanying bounded, read-only SQL snapshot before and after the exercise. `pg_stat_replication` sender state describes connections on the sending node, not full application recovery; WAL receiver metadata on a standby provides complementary evidence. Last replay timestamp can be old when no transactions occur, so do not label it replication lag without workload context. The controller verifies the exact expected streaming senders and designation of the replicated probe. Retain its timestamp, PostgreSQL start time and role together; uptime alone is not service availability.

## 9. Acceptance and official references

The chapter's lab passes only when evidence shows bounded smart shutdown, fast shutdown aborting an unfinished transaction, immediate shutdown followed by recovery, the committed fixture retained, unfinished fixtures absent, both standbys streaming and clients reconnecting. Restore the original topology and remove only the owned test fixtures. Runtime evidence remains pending until you execute the lab.

- [PostgreSQL 18: starting the server](https://www.postgresql.org/docs/18/server-start.html)
- [PostgreSQL 18: shutting down the server](https://www.postgresql.org/docs/18/server-shutdown.html)
- [PostgreSQL 18: pg_ctl](https://www.postgresql.org/docs/18/app-pg-ctl.html)
- [PostgreSQL 18: WAL introduction](https://www.postgresql.org/docs/18/wal-intro.html)
- [PostgreSQL 18: asynchronous commit](https://www.postgresql.org/docs/18/wal-async-commit.html)
- [systemd: systemctl](https://www.freedesktop.org/software/systemd/man/latest/systemctl.html)
- [systemd: systemd.service](https://www.freedesktop.org/software/systemd/man/latest/systemd.service.html)
- [systemd: systemd.kill](https://www.freedesktop.org/software/systemd/man/latest/systemd.kill.html)
- [systemd: journalctl](https://www.freedesktop.org/software/systemd/man/latest/journalctl.html)
- [PostgreSQL 18: pg_isready](https://www.postgresql.org/docs/18/app-pg-isready.html)
- [PostgreSQL 18: pg_controldata](https://www.postgresql.org/docs/18/app-pgcontroldata.html)
- [PostgreSQL 18: cumulative statistics](https://www.postgresql.org/docs/18/monitoring-stats.html)
- [PostgreSQL 18: WAL configuration](https://www.postgresql.org/docs/18/runtime-config-wal.html)
- [PostgreSQL 18: administrative functions](https://www.postgresql.org/docs/18/functions-admin.html)
- [PostgreSQL 18: system and transaction information functions](https://www.postgresql.org/docs/18/functions-info.html)

[Previous · 008](008-configuration-precedence-reloads-and-restarts.md) · [Course index](../README.md) · [Lab 009](../labs/009-service-lifecycle-and-crash-recovery-lab.md) · [Next · 010 — Configuration Drift and Baseline Acceptance](010-configuration-drift-and-baseline-acceptance.md)
