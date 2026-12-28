# 010 — Configuration Drift and Baseline Acceptance

**Audience:** DBRE and SRE teams only. **Baseline:** PostgreSQL 18, Linux.
**Time:** 90–120 minutes including the Module 02 acceptance exercise.
**Prerequisites:** Chapters 004 and 006–009.
**Status:** Selected baseline and drift checks passed on PostgreSQL 18.7. Full lab acceptance remains pending.

[Master plan](../MASTER-PLAN.md) · [Previous chapter](009-systemd-startup-shutdown-and-crash-recovery.md) · [Hands-on lab](../labs/010-configuration-drift-and-baseline-acceptance-lab.md) · [CSV capture](../scripts/010-capture-baseline.sql) · [Comparison helper](../scripts/010-compare-baseline.py) · [Diagnostic SQL](../scripts/010-drift-inspection.sql) · [Offline regression tests](../scripts/010-test-compare-baseline.py)

## 1. Operational problem and learning objectives

Two servers have the same configuration-management revision, but one behaves differently. An emergency ALTER SYSTEM change remains in place, a new application connection inherits a role override, or a restart-only setting has been edited without being activated. A file checksum cannot tell you which of these states exists.

This chapter turns installation and service-operation evidence into a reviewed baseline. You will define the comparison scope, detect drift across configuration layers, distinguish authorized exceptions from unexplained differences, and verify restoration with both configuration evidence and operational probes.

The practical outcome is a baseline acceptance report that another operator can reproduce. Matching a CSV is one gate; it does not establish security, recoverability or workload suitability on its own.

## 2. Define what “baseline” means

A baseline is an approved operational contract for a particular deployment class and instance. It includes intended values, their owner, how they take effect, and evidence that they support the workload.

| Baseline layer | Example evidence | Acceptance question |
|---|---|---|
| Build and platform | Package origin, binary/minor version, extensions, OS limits | Is this the approved and supported build? |
| Storage and initialization | Mounts, ownership, checksums, locale and encoding | Does this instance match its initialization contract? |
| Service ownership | Unit/drop-ins or cluster-manager policy | Is there one authorized lifecycle controller? |
| Cluster settings | Effective value, unit, source, restart status | Is the approved setting active through the intended layer? |
| Persistent overrides | Auto-conf entries and include files | Are emergency changes accounted for? |
| Role/database/session | Login defaults, client options and pool reset behavior | Do actual workload sessions see the approved behavior? |
| Connectivity and authentication | Endpoint, role, TLS and authentication probes | Can intended clients connect through the required controls? |
| Operational behavior | Restart, replication and representative workload evidence | Does the deployment work after a change? |

Create separate baselines for primary and standby roles, resource classes and provider tracks. Instance paths and ports may intentionally differ. Do not weaken every comparison to make those differences disappear; use an instance manifest or a reviewed template with explicit substitutions.

Each exception should name the parameter, node/role/database scope, reason, change reference, owner, expiration or review date, activation requirement and evidence. An exception without an owner becomes permanent drift.

## 3. Compare desired, persisted, active and session state

Keep four questions separate:

1. **Desired:** what does reviewed configuration management intend?
2. **Persisted:** what will the server read from files and startup arguments?
3. **Active:** what does the running instance expose?
4. **Session:** what does this particular client connection observe?

The Chapter 008 precedence rules explain why these can disagree. Start diagnosis with a fresh authenticated connection using a known client environment. Record the database, login role, endpoint and collection time separately.

Use `pg_settings` for effective values and provenance. An unprivileged role may not see certain rows at all. In this lab the observer inherits pg_read_all_settings through pg_monitor, while lab_app does not receive this privilege. Do not grant extra privileges simply to produce identical CSVs. Its unit column tells you how to interpret normalized numeric settings: shared_buffers expressed in 8kB units is not a number of megabytes. sourcefile visibility requires suitable privileges; missing visibility must not be treated as proof that no file contributed the value.

A `pending_restart` value identifies a startup-only setting changed in the file but not yet activated. An invisible setting is unknown, not `false`. The privileged all-settings pending-restart gate is required even when an application comparison passes. It deserves a separate acceptance gate even when the active value still matches the baseline.

Use pg_file_settings to inspect the current file contents and ordering. Its applied field does not certify that the running server has adopted a value: it describes whether that entry can contribute when the files are processed. Overridden entries, invalid entries and valid restart-only proposals that cannot yet be applied require different interpretations. An error for a planned startup-only change must be reconciled with the exact candidate, active value, context and logs; never suppress every error because a restart is pending. Check the error column, order, logs and active value together.

Role/database defaults are catalog state, not ordinary file entries. pg_db_role_setting exposes their scopes. A role-in-database exception can affect only one application path while an observer session appears normal. Inspect new application sessions as well as the administrative observer.

## 4. The bounded comparison helper

The accompanying capture SQL exports a deliberately small PostgreSQL 18 settings set:

- Identity: data_directory, port and listen_addresses.
- Capacity: shared_buffers, max_connections and work_mem.
- Durability/replication: fsync, full_page_writes, synchronous_commit, wal_level and synchronous_standby_names.
- Logging: log_min_duration_statement.

The CSV contains exactly 12 requested rows via a left join, including a visibility flag, normalized setting/unit, context, source, source-file status, pending-restart flag and repeated connection identity (major, recovery role, login and effective roles, database, TCP endpoint). A hidden `data_directory` row in the application profile contains no fabricated setting or pending-restart value; source paths may be unavailable for otherwise visible settings. The observer profile must expose every requested setting and file-backed provenance. This preserves least privilege while detecting unexpected changes or missing evidence. Each approved profile is compared only to fresh observations of that profile; retain the server build, verified data path, timestamp and start time separately. The CSV alone cannot establish that a process at a reused endpoint is the original cluster. It deliberately omits connection strings, passwords and broad dumps of every setting.

Run the capture through the linked lab's verified SQL session helper. The lab defines a private, no-overwrite capture function; after its preflight and explicit baseline approval:

~~~bash
capture_010 observer observed.csv &&
  compare_010 observer observed.csv 0
~~~

The `&&` prevents a failed capture from falling through to a comparison of a stale file. The lab’s `compare_010` checks capture status and stderr before calling the Python comparator. Its final argument is the expected comparator exit code. Use 0 here for an unchanged baseline. The table below lists the Python program’s codes. The wrapper reports whether the expected outcome occurred.

Reject a failed capture, an error on stderr or inconsistent identity. Preserve the original evidence and never approve a partial file.

The helper rejects malformed CSV, empty/duplicate or incomplete input, unsupported profiles/major version, inconsistent repeated session metadata and invalid normalized fields. It requires every allowlisted row; the application profile may have an explicitly hidden data-directory setting, not missing rows. A visible pending restart in the approved baseline invalidates it. The helper compares visibility, setting, unit, source, file status and identity exactly; it fails if the observed snapshot has any selected visible pending restart. The local reader limits file size and rejects symlinks/non-regular input, but is not a hostile-file race sandbox.

| Exit code | Meaning | Operator action |
|---|---|---|
| 0 | Selected visible fields, visibility and identity match; no selected visible pending restart | Continue privileged/all-settings and workload gates |
| 1 | Drift or pending restart detected | Diagnose and classify |
| 2 | Bad input or unapproved baseline structure | Fix collection or baseline review |

For the Chapter 004 profile, expect `work_mem` in kB and `shared_buffers` in blocks of 8kB. Confirm `SHOW block_size` returns 8192 before choosing this profile. A server compiled with another block size needs a separate reviewed profile. Unexpected units invalidate the comparison even when both files contain the same mistake.

The helper reads two local files and cannot change PostgreSQL. The examples specialize to the known Chapter 004 login profiles and do not auto-approve a desired state. A matching unprivileged profile cannot certify inaccessible values; cross-check its identity with the privileged observer. It is not a general configuration parser. It does not check every setting, persistent-but-inactive reloadable changes, invalid file entries, HBA behavior, credentials, role defaults outside the sampled login, minor versions, extensions or host state. Those remain explicit report items.

Run the synthetic comparator regression suite without a database from the repository root:

~~~bash
python3 -B postgresql/scripts/010-test-compare-baseline.py
~~~

The tests cover both visibility profiles, drift and restart flags, mismatched session identity, provenance, invalid CSV and input boundaries. They establish local comparator behavior, not that a live server emitted a particular snapshot.

Do not generate an “approved” file from an incident node simply because it is reachable. First reconcile it with the desired deployment contract and review its provenance. Updating the baseline is a controlled change, not a way to suppress a failing comparison.

## 5. Diagnose differences before remediation

Run the diagnostic SQL as the lab administrative role or an approved reader with explicit access to both file views. The standard Chapter 004 lab_observer can capture its CSV but cannot complete these file diagnostics with pg_monitor alone. It contains bounded metadata reads and no corrective SQL. File inspection views may require elevated privileges.

The report includes unrestricted counts of pending restarts, configuration/HBA file errors, and matching rows, together with bounded detail samples (50–100 rows) and selected role/database defaults relevant to the lab. A limited sample is not proof of zero errors; inspect the counts. `pg_hba_file_rules` describes the file as it exists now, not the currently loaded authentication rules. Verify authentication with representative fresh connections; a clean parse is not an authentication test. The all-settings pending-restart check complements the comparison helper's smaller scope.

| Difference | Likely explanation | Verification |
|---|---|---|
| Same effective value, different source | An override duplicates the desired value | Inspect source file/catalog and decide who owns it |
| Active value differs from desired file | Higher-precedence layer, no reload or session override | Check startup arguments, auto-conf and fresh-session source |
| Active value matches; pending_restart is true | A file change was detected at reload. Startup can still fail or use an override | Inspect current file entry and planned restart |
| Observer matches; application differs | Role/database/client/session settings | Reconnect as the actual login and inspect defaults |
| File entry exists but applied=false | Superseded entry or invalid setting | Read error and ordering; do not delete blindly |
| File parse errors but server healthy | Running state predates bad persisted contents | Repair files before risking restart |
| Everything matches but latency regresses | Workload, plan, storage or concurrency change | Use performance evidence; configuration equality is not causality |

A true pg_reload_conf() result confirms the reload signal was sent, not that every proposed setting became effective. Check fresh observations and logs. Reload delivery can be asynchronous; use a bounded observation window before deciding it failed.

## 6. Remediate the owning layer

Find the layer that introduced drift and reconcile it with the approved source of truth. If configuration management owns a file, correct its desired definition and deployment. If an emergency ALTER SYSTEM entry is no longer needed, remove that specific entry and verify the lower-precedence value. Do not reset every auto-conf setting to remove one exception.

ALTER SYSTEM changes a file outside transactional rollback and must not run inside a transaction block. A compensating reset is a new change. Preserve the old value and source before executing it.

For role/database drift, restore the exact affected scope and reconnect clients as required. A reset removes that scoped override; it does not restore an arbitrary previously overwritten value. Before resetting, establish whether an override originally existed.

For restart-only changes, choose between reverting the persisted proposal or activating it through the authorized lifecycle owner. Do not restart solely because a comparison script returned nonzero. Check topology, application impact, HA automation and the change window first.

After correction, collect new snapshots, inspect file errors and all pending-restart flags, reconnect workload sessions, and verify replication and application probes. The corrective command's successful exit is not the acceptance result.

## 7. Module 02 baseline acceptance

The lab introduces three independent drift cases and restores each: a reloadable logging override, a session-only memory override, and a restart-only proposal that is reverted without restart. It then checks an intentionally invalid command-line startup candidate using `postgres -C` without launching a postmaster or editing live configuration. A guarded clean primary restart and exact main-file checksum comparison demonstrate restoration of the original operational baseline. Candidate rejection is not evidence of a failed live startup or recovery from one; that failure-injection exercise remains deferred.

The final acceptance report brings together Chapters 006–010:

| Gate | Retained evidence | Pass condition |
|---|---|---|
| Installation/layout | Binary/version, package track, paths and service owner | Matches approved deployment contract |
| Initialization | Checksum state, locale, encoding and ownership | Matches the selected instance contract |
| Configuration | Desired definition, snapshots, diagnostic output | Explained provenance; no file errors or unresolved pending restart |
| Lifecycle | Invalid candidate preflight, original config hash and guarded clean restart evidence | Bad candidate rejected; correct instance returns without competing supervisors; actual failed-start recovery separately pending |
| Connectivity | Fresh observer and application logins | Correct endpoint, roles and bounded probe results |
| Replication | Two senders and probe replay in Chapter 004 lab | Expected primary/standby roles and replicated probe |
| Change hygiene | Exception register and restored baseline | Test changes removed; production exceptions owned |
| Evidence quality | Times, commands, actual output and reviewer | Reproducible; execution gaps explicitly recorded |

Mark a gate pending if no execution evidence exists. A skipped systemd host test is “not applicable” only for a manual-lab deployment; it is still required for a production systemd deployment's own acceptance.

## 8. Production rollout and stop conditions

Collect drift read-only before scheduling remediation. Compare nodes by deployment role, correlate with recent changes, and determine application impact. Review each correction with its owner and apply it to one appropriate canary or maintenance target first.

Stop if identity is uncertain, the baseline has not been approved, file errors remain unexplained, the topology differs from expectations, a critical durability setting changed, or multiple writers are modifying configuration concurrently. Preserve current and desired evidence. Avoid auto-remediation that races a cluster manager or undoes an active emergency mitigation.

Monitor unexpected value/source changes, overdue exceptions, restart-only proposals, file errors, restart frequency, authenticated probes and replication health. Route urgent durability or connectivity differences differently from harmless formatting differences. Frequency and thresholds should reflect the deployment's change cadence and SLOs.

Baseline revisions need the reason, owner, scope, version compatibility, rollback boundary and workload evidence. Keep sensitive snapshots in access-controlled storage; publish only reviewed, sanitized examples.

## 9. Official references and next chapter

This curriculum intentionally targets PostgreSQL 18; verify minor builds and provider restrictions against your actual deployment. Check version-specific fields and privileges for older versions and provider restrictions.

- [Setting parameters and configuration layers](https://www.postgresql.org/docs/18/config-setting.html)
- [pg_settings](https://www.postgresql.org/docs/18/view-pg-settings.html)
- [pg_file_settings](https://www.postgresql.org/docs/18/view-pg-file-settings.html)
- [pg_db_role_setting](https://www.postgresql.org/docs/18/catalog-pg-db-role-setting.html)
- [ALTER SYSTEM](https://www.postgresql.org/docs/18/sql-altersystem.html)
- [Authentication files](https://www.postgresql.org/docs/18/auth-pg-hba-conf.html)
- [pg_ctl](https://www.postgresql.org/docs/18/app-pg-ctl.html)
- [pg_hba_file_rules](https://www.postgresql.org/docs/18/view-pg-hba-file-rules.html)
- [Predefined monitoring roles](https://www.postgresql.org/docs/18/predefined-roles.html)
- [COPY](https://www.postgresql.org/docs/18/sql-copy.html)
- [psql](https://www.postgresql.org/docs/18/app-psql.html)
- [postgres — candidate configuration check](https://www.postgresql.org/docs/18/app-postgres.html)
- [SET session configuration](https://www.postgresql.org/docs/18/sql-set.html)
- [System information functions](https://www.postgresql.org/docs/18/functions-info.html)
- [PostgreSQL 18 · `log_min_duration_statement`](https://www.postgresql.org/docs/18/runtime-config-logging.html#GUC-LOG-MIN-DURATION-STATEMENT)
- [PostgreSQL 18 · `synchronous_commit`](https://www.postgresql.org/docs/18/runtime-config-wal.html#RUNTIME-CONFIG-WAL-SETTINGS)
- [PostgreSQL 18 · `synchronous_standby_names`](https://www.postgresql.org/docs/18/runtime-config-replication.html#GUC-SYNCHRONOUS-STANDBY-NAMES)

[Previous · 009](009-systemd-startup-shutdown-and-crash-recovery.md) · [Course index](../README.md) · [Lab 010](../labs/010-configuration-drift-and-baseline-acceptance-lab.md) · [Next · 011 — Roles, Ownership, Membership and Least Privilege](011-roles-ownership-membership-and-least-privilege.md)
